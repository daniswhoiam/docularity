"""Interrupted runs resume without duplicating, dropping or rewriting attempts."""

from __future__ import annotations

import itertools
from pathlib import Path

import pytest

from docularity.adapters.runtime import ContainerRequest
from docularity.canonical import canonical_json
from docularity.runner.attempts import AttemptKey, read_attempts, read_evidence
from docularity.runner.execute import RunError
from docularity.runner.layout import RunLayout
from support.factories import RunEnv, attempt_keys, lines, make_run_env
from support.fake_runtime import (
    FakeBehavior,
    FakeRuntime,
    always,
    doc_of,
    no_result,
    ok_by_doc,
    ok_markdown,
    raising,
    runtime_failure,
)


def _interrupt_at(k: int, failure: FakeBehavior) -> FakeRuntime:
    """A runtime whose k-th container (1-based) fails with ``failure``; the rest succeed."""
    counter = itertools.count(1)

    def behavior(request: ContainerRequest) -> FakeBehavior:
        return failure if next(counter) == k else ok_by_doc(request)

    return FakeRuntime(behavior)


def _expected_keys(env: RunEnv, repetitions: int) -> list[AttemptKey]:
    return [
        AttemptKey(engine if isinstance(engine, str) else engine[0], "default", doc.id, rep)
        for engine in env.engines
        for doc in env.corpus.manifest.documents
        for rep in range(repetitions)
    ]


@pytest.mark.parametrize("k", [1, 5, 12])
def test_resume_after_interruption_on_the_kth_attempt(tmp_path: Path, k: int) -> None:
    env = make_run_env(tmp_path, engines=("alpha", "beta"), repetitions=2)
    with pytest.raises(KeyboardInterrupt):
        env.execute(_interrupt_at(k, raising(KeyboardInterrupt)))
    layout = RunLayout(env.only_run_dir())
    attempts_before = layout.attempts.read_bytes() if layout.attempts.exists() else b""
    evidence_before = layout.evidence.read_bytes() if layout.evidence.exists() else b""
    assert len(lines(layout.attempts)) == k - 1
    assert len(lines(layout.evidence)) == k - 1
    assert not layout.receipt.exists()

    outcome = env.execute(FakeRuntime(ok_by_doc), run_dir=layout.root)

    assert (outcome.total, outcome.skipped, outcome.executed) == (12, k - 1, 12 - (k - 1))
    assert outcome.complete
    attempts = read_attempts(layout.attempts)
    assert attempt_keys(attempts) == _expected_keys(env, repetitions=2)
    assert layout.attempts.read_bytes().startswith(attempts_before)
    assert layout.evidence.read_bytes().startswith(evidence_before)
    evidence = read_evidence(layout.evidence)
    assert [e.key for e in evidence] == attempt_keys(attempts)
    assert len({e.container_id for e in evidence}) == 12
    assert layout.receipt.exists()


def test_runtime_failure_records_nothing_for_that_attempt_and_is_resumable(
    tmp_path: Path,
) -> None:
    env = make_run_env(tmp_path, docs=3)
    with pytest.raises(RunError, match="container runtime failed"):
        env.execute(_interrupt_at(2, runtime_failure("daemon went away")))
    layout = RunLayout(env.only_run_dir())
    assert [a.doc_id for a in read_attempts(layout.attempts)] == ["doc-000"]
    assert not layout.receipt.exists()

    outcome = env.execute(FakeRuntime(ok_by_doc), run_dir=layout.root)
    assert (outcome.skipped, outcome.executed) == (1, 2)
    assert [a.doc_id for a in read_attempts(layout.attempts)] == ["doc-000", "doc-001", "doc-002"]


def test_lock_is_released_after_an_interruption(tmp_path: Path) -> None:
    env = make_run_env(tmp_path, docs=2)
    with pytest.raises(KeyboardInterrupt):
        env.execute(_interrupt_at(1, raising(KeyboardInterrupt)))
    outcome = env.execute(FakeRuntime(ok_by_doc), run_dir=env.only_run_dir())
    assert outcome.complete


def _interrupted_after_two(env: RunEnv) -> RunLayout:
    with pytest.raises(KeyboardInterrupt):
        env.execute(_interrupt_at(3, raising(KeyboardInterrupt)))
    layout = RunLayout(env.only_run_dir())
    assert len(read_attempts(layout.attempts)) == 2
    return layout


def test_torn_attempt_tail_is_dropped_and_the_attempt_rerun(tmp_path: Path) -> None:
    env = make_run_env(tmp_path, docs=3)
    layout = _interrupted_after_two(env)
    intact = layout.attempts.read_bytes()
    with layout.attempts.open("ab") as handle:
        handle.write(b'{"config":"default","doc_id":"doc-002","engine":"alpha","exit_')

    outcome = env.execute(FakeRuntime(ok_by_doc), run_dir=layout.root)

    assert (outcome.skipped, outcome.executed) == (2, 1)
    assert layout.attempts.read_bytes().startswith(intact)
    assert [a.doc_id for a in read_attempts(layout.attempts)] == ["doc-000", "doc-001", "doc-002"]


def test_torn_evidence_tail_is_dropped(tmp_path: Path) -> None:
    env = make_run_env(tmp_path, docs=3)
    layout = _interrupted_after_two(env)
    with layout.evidence.open("ab") as handle:
        handle.write(b'{"argv":["--config"')

    env.execute(FakeRuntime(ok_by_doc), run_dir=layout.root)

    evidence = read_evidence(layout.evidence)
    assert [e.doc_id for e in evidence] == ["doc-000", "doc-001", "doc-002"]


def test_orphan_evidence_is_pruned_before_the_attempt_reruns(tmp_path: Path) -> None:
    env = make_run_env(tmp_path, docs=3)
    layout = _interrupted_after_two(env)
    recorded = read_evidence(layout.evidence)
    recorded_bytes = layout.evidence.read_bytes()
    orphan = recorded[-1].model_copy(update={"doc_id": "doc-002", "container_id": "f" * 64})
    with layout.evidence.open("ab") as handle:
        handle.write((canonical_json(orphan) + "\n").encode())
    # The attempt record of the orphan was being written when the process died.
    with layout.attempts.open("ab") as handle:
        handle.write(b'{"config":"default","doc_id":"doc-002"')

    env.execute(FakeRuntime(ok_by_doc), run_dir=layout.root)

    evidence = read_evidence(layout.evidence)
    attempts = read_attempts(layout.attempts)
    assert [e.key for e in evidence] == attempt_keys(attempts)
    assert "f" * 64 not in {e.container_id for e in evidence}
    assert evidence[:2] == recorded
    assert layout.evidence.read_bytes().startswith(recorded_bytes)


def test_leftover_output_directory_is_recreated_fresh(tmp_path: Path) -> None:
    env = make_run_env(tmp_path, docs=3)
    layout = _interrupted_after_two(env)
    pending = AttemptKey("alpha", "default", "doc-002", 0)
    leftover = layout.output_dir(pending)
    assert leftover.is_dir()  # the interrupted attempt had created it
    (leftover / "stale.txt").write_text("from the interrupted attempt", encoding="utf-8")
    (leftover / "result.json").write_text(
        '{"schema_version":"1","status":"ok","output":{"format":"markdown","content":"stale"},'
        '"engine":{"name":"x","version":"1"}}',
        encoding="utf-8",
    )
    seen: list[list[str]] = []

    def behavior(request: ContainerRequest) -> FakeBehavior:
        seen.append(sorted(path.name for path in request.output_dir.iterdir()))
        return no_result(0) if doc_of(request) == "doc-002" else ok_by_doc(request)

    env.execute(FakeRuntime(behavior), run_dir=layout.root)

    assert seen == [[]]
    assert not (leftover / "stale.txt").exists()
    last = read_attempts(layout.attempts)[-1]
    assert (last.doc_id, last.status) == ("doc-002", "malformed")
    assert read_evidence(layout.evidence)[-1].output_dir_fresh


def test_leftover_input_files_are_restaged(tmp_path: Path) -> None:
    env = make_run_env(tmp_path, docs=3)
    layout = _interrupted_after_two(env)
    pending_input = layout.input_dir("doc-002")
    (pending_input / "junk.bin").write_bytes(b"junk")
    (pending_input / "input.docx").chmod(0o644)
    (pending_input / "input.docx").write_bytes(b"tampered")
    staging = layout.inputs / ".staging-doc-002"
    staging.mkdir()
    (staging / "partial").write_bytes(b"half a copy")

    env.execute(FakeRuntime(ok_by_doc), run_dir=layout.root)

    assert sorted(p.name for p in pending_input.iterdir()) == ["input.docx"]
    source = env.corpus.doc_path(env.corpus.manifest.by_id()["doc-002"])
    assert (pending_input / "input.docx").read_bytes() == source.read_bytes()
    assert not staging.exists()


def test_completed_run_resumes_as_a_no_op(tmp_path: Path) -> None:
    env = make_run_env(tmp_path, docs=2)
    first = env.execute(FakeRuntime(ok_by_doc))
    layout = RunLayout(first.run_dir)
    attempts = layout.attempts.read_bytes()
    evidence = layout.evidence.read_bytes()
    runtime = FakeRuntime(always(ok_markdown("never used")))

    second = env.execute(runtime, run_dir=first.run_dir)

    assert (second.run_id, second.executed, second.skipped) == (first.run_id, 0, 2)
    assert runtime.requests == []
    assert layout.attempts.read_bytes() == attempts
    assert layout.evidence.read_bytes() == evidence
