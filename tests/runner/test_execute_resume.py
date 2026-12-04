"""Interrupted runs resume without duplicating, dropping or rewriting attempts.

An attempt whose container finished is never executed again. If the process died
between the attempt's evidence record and its attempt record, the resumed run
adopts the attempt: it writes the attempt record from the evidence and the stored
result, exactly as the uninterrupted run would have.
"""

from __future__ import annotations

import itertools
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import pytest
from pydantic import BaseModel

from docularity.adapters.runtime import ContainerRequest, ImageInfo
from docularity.canonical import canonical_json, sha256_text
from docularity.jsonl import has_torn_tail
from docularity.runner import execute
from docularity.runner.attempts import AttemptKey, AttemptRecord, read_attempts, read_evidence
from docularity.runner.execute import RunError, classify_result
from docularity.runner.layout import RunLayout
from support.factories import RunEnv, attempt_keys, lines, make_run_env, pinned_reference
from support.fake_runtime import (
    FakeBehavior,
    FakeRuntime,
    always,
    doc_of,
    engine_of,
    fake_image,
    key_of,
    markdown_for,
    no_result,
    ok_by_doc,
    ok_markdown,
    raising,
    result_document,
    runtime_failure,
    ticking_clock,
    unsupported_result,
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
    assert outcome.adopted == 0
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


def test_torn_attempt_tail_without_evidence_is_dropped_and_the_attempt_run(
    tmp_path: Path,
) -> None:
    """Without evidence nothing shows that a container of the attempt finished, so the
    attempt is executed (with evidence, it would be adopted instead)."""
    env = make_run_env(tmp_path, docs=3)
    layout = _interrupted_after_two(env)
    intact = layout.attempts.read_bytes()
    with layout.attempts.open("ab") as handle:
        handle.write(b'{"config":"default","doc_id":"doc-002","engine":"alpha","exit_')

    outcome = env.execute(FakeRuntime(ok_by_doc), run_dir=layout.root)

    assert (outcome.skipped, outcome.executed, outcome.adopted) == (2, 1, 0)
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

    assert (second.run_id, second.executed, second.skipped, second.adopted) == (
        first.run_id,
        0,
        2,
        0,
    )
    assert runtime.requests == []
    assert layout.attempts.read_bytes() == attempts
    assert layout.evidence.read_bytes() == evidence


# --------------------------------------------------------------------------
# Adoption: a finished container is never run again
# --------------------------------------------------------------------------

#: Six attempts (alpha and beta on three documents) covering every outcome. The
#: last one in execution order timed out although it left a valid result behind.
_OUTCOMES: dict[tuple[str, str], FakeBehavior] = {
    ("alpha", "doc-000"): ok_markdown(markdown_for("doc-000")),
    ("alpha", "doc-001"): FakeBehavior(
        result=result_document("error", error=("Crash", "could not parse")),
        exit_code=1,
        stderr=b"Traceback: could not parse\n",
        wall_ms=40.25,
    ),
    ("alpha", "doc-002"): ok_markdown("# Überschrift ✓\n\nText.\n"),
    ("beta", "doc-000"): FakeBehavior(
        result=None, exit_code=139, stderr=b"Segfault\n", wall_ms=3.5
    ),
    ("beta", "doc-001"): unsupported_result(),
    ("beta", "doc-002"): FakeBehavior(
        result=result_document("ok", content="finished too late"),
        timed_out=True,
        stderr=b"still working...\n",
        wall_ms=60_000.0,
    ),
}


def _varied(request: ContainerRequest) -> FakeBehavior:
    return _OUTCOMES[(engine_of(request), doc_of(request))]


def _varied_env(root: Path) -> RunEnv:
    return make_run_env(root, docs=3, engines=("alpha", "beta"))


def _die_between_the_appends(
    patch: pytest.MonkeyPatch, layout: RunLayout, key: AttemptKey, *, torn: bool
) -> None:
    """Kill the run right after ``key``'s evidence record was appended.

    With ``torn`` the attempt record is half written when the process dies;
    otherwise none of it is.
    """
    real = execute.append_record

    def append(path: Path, record: BaseModel) -> None:
        if path == layout.attempts and isinstance(record, AttemptRecord) and record.key == key:
            if torn:
                line = (canonical_json(record) + "\n").encode()
                with path.open("ab") as handle:
                    handle.write(line[: len(line) // 2])
            raise KeyboardInterrupt
        real(path, record)

    patch.setattr(execute, "append_record", append)


def _interrupted_between_the_appends(
    env: RunEnv, run_dir: Path, k: int, *, torn: bool, clock: Callable[[], datetime]
) -> tuple[RunLayout, AttemptKey]:
    """Run ``_varied`` until the k-th attempt (1-based) dies between its two appends."""
    layout = RunLayout(run_dir.resolve())
    key = _expected_keys(env, repetitions=1)[k - 1]
    with pytest.MonkeyPatch.context() as patch:
        _die_between_the_appends(patch, layout, key, torn=torn)
        with pytest.raises(KeyboardInterrupt):
            env.execute(FakeRuntime(_varied, now=clock), run_dir=layout.root)
    assert len(lines(layout.evidence)) == k
    assert read_evidence(layout.evidence)[-1].key == key
    assert len(lines(layout.attempts)) == (k if torn else k - 1)
    assert has_torn_tail(layout.attempts) == torn
    return layout, key


type _Snapshot = tuple[int, dict[str, tuple[bytes, int, int]]]


def _snapshot(directory: Path) -> _Snapshot:
    """A directory's inode and, per file, its bytes, inode and modification time."""
    files = {
        path.name: (path.read_bytes(), path.stat().st_ino, path.stat().st_mtime_ns)
        for path in sorted(directory.iterdir())
    }
    return directory.stat().st_ino, files


@pytest.mark.parametrize("torn", [False, True], ids=["record-missing", "record-torn"])
@pytest.mark.parametrize("k", range(1, 7))
def test_an_interruption_between_the_two_appends_is_adopted(
    tmp_path: Path, k: int, torn: bool
) -> None:
    env = _varied_env(tmp_path)
    control = env.execute(FakeRuntime(_varied, now=ticking_clock()), run_dir=tmp_path / "control")
    clock = ticking_clock()
    layout, adopted_key = _interrupted_between_the_appends(
        env, tmp_path / "resumed", k, torn=torn, clock=clock
    )
    evidence_before = layout.evidence.read_bytes()
    output_before = _snapshot(layout.output_dir(adopted_key))
    progress: list[tuple[AttemptKey, int, int]] = []
    runtime = FakeRuntime(_varied, now=clock)

    outcome = env.execute(
        runtime,
        run_dir=layout.root,
        progress=lambda record, done, total: progress.append((record.key, done, total)),
    )

    expected = _expected_keys(env, repetitions=1)
    assert [key_of(request) for request in runtime.requests] == expected[k:]
    assert (outcome.executed, outcome.skipped, outcome.adopted) == (6 - k, k, 1)
    assert outcome.complete
    assert progress[0] == (adopted_key, k, 6)
    control_layout = RunLayout(control.run_dir)
    (adopted,) = [a for a in read_attempts(layout.attempts) if a.key == adopted_key]
    (uninterrupted,) = [a for a in read_attempts(control_layout.attempts) if a.key == adopted_key]
    assert adopted.model_dump() == uninterrupted.model_dump()
    assert layout.attempts.read_bytes() == control_layout.attempts.read_bytes()
    assert layout.evidence.read_bytes().startswith(evidence_before)
    evidence = read_evidence(layout.evidence)
    assert [e.key for e in evidence] == attempt_keys(read_attempts(layout.attempts))
    assert _snapshot(layout.output_dir(adopted_key)) == output_before
    assert layout.receipt.exists()


def test_an_adopted_timeout_stays_a_timeout_even_with_a_valid_result_file(tmp_path: Path) -> None:
    env = _varied_env(tmp_path)
    layout, key = _interrupted_between_the_appends(
        env, tmp_path / "run", 6, torn=False, clock=ticking_clock()
    )
    result_file = layout.result_file(key)
    assert classify_result(result_file) == ("ok", sha256_text("finished too late"), None)
    runtime = FakeRuntime(always(ok_markdown("never used")))

    outcome = env.execute(runtime, run_dir=layout.root)

    assert (outcome.executed, outcome.adopted, runtime.requests) == (0, 1, [])
    last = read_attempts(layout.attempts)[-1]
    assert (last.key, last.status, last.output_sha256, last.exit_code) == (
        key,
        "timeout",
        None,
        None,
    )
    assert last.stderr_tail == "still working...\n"
    assert result_file.is_file()


def _by_key(record: AttemptRecord) -> AttemptKey:
    return record.key


def _parse_attempts(raw_lines: list[bytes]) -> list[AttemptRecord]:
    return [AttemptRecord.model_validate_json(line) for line in raw_lines]


@pytest.mark.parametrize(
    "damage",
    [
        "last-record-removed",
        "last-newline-removed",
        "last-record-cut-in-half",
        "failure-moved-to-the-end",
    ],
)
def test_a_recorded_failure_cannot_be_turned_into_a_retry(tmp_path: Path, damage: str) -> None:
    """Finding 7 of the M0 review: remove the receipt, then remove or tear the attempt
    record of a failure. The resume reproduces the failure from its evidence and
    executes nothing."""
    env = _varied_env(tmp_path)
    layout = RunLayout(env.execute(FakeRuntime(_varied)).run_dir)
    original = read_attempts(layout.attempts)
    layout.receipt.unlink()
    attempt_lines, evidence_lines = lines(layout.attempts), lines(layout.evidence)
    if damage == "failure-moved-to-the-end":
        assert original[1].status == "error"
        attempt_lines.append(attempt_lines.pop(1))
        evidence_lines.append(evidence_lines.pop(1))
        layout.evidence.write_bytes(b"".join(evidence_lines))
    assert _parse_attempts(attempt_lines)[-1].failed
    expected_attempts = b"".join(attempt_lines)
    last = attempt_lines.pop()
    if damage in ("last-newline-removed", "failure-moved-to-the-end"):
        attempt_lines.append(last.rstrip(b"\n"))
    elif damage == "last-record-cut-in-half":
        attempt_lines.append(last[: len(last) // 2])
    layout.attempts.write_bytes(b"".join(attempt_lines))
    evidence_before = layout.evidence.read_bytes()
    retry = FakeRuntime(always(ok_markdown("a better outcome")))

    outcome = env.execute(retry, run_dir=layout.root)

    assert retry.requests == []
    assert (outcome.executed, outcome.skipped, outcome.adopted) == (0, 6, 1)
    assert layout.attempts.read_bytes() == expected_attempts
    assert layout.evidence.read_bytes() == evidence_before
    assert sorted(read_attempts(layout.attempts), key=_by_key) == sorted(original, key=_by_key)
    assert layout.receipt.exists()


def test_adoption_waits_until_every_check_passed(tmp_path: Path) -> None:
    """The adopted attempt's own evidence is checked like any other: here its image."""
    env = _varied_env(tmp_path)
    layout, _ = _interrupted_between_the_appends(
        env, tmp_path / "run", 1, torn=False, clock=ticking_clock()
    )
    assert not layout.attempts.exists()
    evidence = layout.evidence.read_bytes()
    reference = pinned_reference("alpha")
    original = fake_image(reference)
    rebuilt = ImageInfo(
        reference, "sha256:" + "1" * 64, original.repo_digests, labels=original.labels
    )
    beta = pinned_reference("beta")
    runtime = FakeRuntime(ok_by_doc, images={reference: rebuilt, beta: fake_image(beta)})

    with pytest.raises(RunError, match="changed during the run"):
        env.execute(runtime, run_dir=layout.root)

    assert runtime.requests == []
    assert not layout.attempts.exists()
    assert layout.evidence.read_bytes() == evidence
