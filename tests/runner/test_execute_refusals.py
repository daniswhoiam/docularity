"""Every condition under which results would not mean what they claim is a refusal."""

from __future__ import annotations

import fcntl
import itertools
import json
from pathlib import Path

import pytest

from docularity.adapters.runtime import ContainerRequest, ImageInfo
from docularity.canonical import canonical_json
from docularity.runner.attempts import read_attempts, read_evidence
from docularity.runner.execute import RunError
from docularity.runner.layout import RunLayout
from support.factories import (
    RunEnv,
    lines,
    make_run_env,
    pinned_reference,
    write_adapter,
    write_run_spec,
)
from support.fake_runtime import (
    FakeBehavior,
    FakeRuntime,
    doc_of,
    fake_image,
    ok_by_doc,
    raising,
    timeout,
)

_OTHER_ID = "sha256:" + "1" * 64


def _complete(env: RunEnv) -> RunLayout:
    return RunLayout(env.execute(FakeRuntime(ok_by_doc)).run_dir)


def _interrupted_after_one(env: RunEnv) -> RunLayout:
    counter = itertools.count(1)

    def behavior(request: ContainerRequest) -> FakeBehavior:
        return raising(KeyboardInterrupt) if next(counter) == 2 else ok_by_doc(request)

    with pytest.raises(KeyboardInterrupt):
        env.execute(FakeRuntime(behavior))
    return RunLayout(env.only_run_dir())


def _assert_nothing_ran(env: RunEnv, runtime: FakeRuntime) -> None:
    assert runtime.requests == []
    assert not env.runs_root.exists()


# --------------------------------------------------------------------------
# Before anything runs
# --------------------------------------------------------------------------


def test_refuses_a_manifest_that_differs_from_the_pin(tmp_path: Path) -> None:
    env = make_run_env(tmp_path)
    write_run_spec(env.spec_path, env.corpus, ["alpha"], corpus_sha256="0" * 64)
    runtime = FakeRuntime(ok_by_doc)
    with pytest.raises(RunError, match="pins 0000"):
        env.execute(runtime)
    _assert_nothing_ran(env, runtime)


def test_refuses_a_changed_document(tmp_path: Path) -> None:
    env = make_run_env(tmp_path)
    entry = env.corpus.manifest.by_id()["doc-001"]
    env.corpus.doc_path(entry).write_bytes(b"edited after the manifest was written")
    runtime = FakeRuntime(ok_by_doc)
    with pytest.raises(RunError, match=r"doc-001: .* does not match its manifest SHA-256"):
        env.execute(runtime)
    _assert_nothing_ran(env, runtime)


def test_refuses_a_missing_document(tmp_path: Path) -> None:
    env = make_run_env(tmp_path)
    env.corpus.doc_path(env.corpus.manifest.by_id()["doc-002"]).unlink()
    runtime = FakeRuntime(ok_by_doc)
    with pytest.raises(RunError, match=r"doc-002: .* is missing"):
        env.execute(runtime)
    _assert_nothing_ran(env, runtime)


def test_refuses_an_unpinned_image(tmp_path: Path) -> None:
    env = make_run_env(tmp_path)
    write_adapter(env.adapters_dir, "alpha", image="docularity-test/alpha:1.0")
    runtime = FakeRuntime(ok_by_doc)
    with pytest.raises(RunError, match="'alpha' is not pinned by digest"):
        env.execute(runtime)
    assert runtime.resolved == []
    _assert_nothing_ran(env, runtime)


def test_refuses_an_image_that_cannot_be_resolved(tmp_path: Path) -> None:
    env = make_run_env(tmp_path)
    runtime = FakeRuntime(ok_by_doc, images={})
    with pytest.raises(RunError, match="cannot be found"):
        env.execute(runtime)
    _assert_nothing_ran(env, runtime)


def test_refuses_an_image_that_resolves_to_something_else(tmp_path: Path) -> None:
    env = make_run_env(tmp_path)
    reference = pinned_reference("alpha")
    impostor = ImageInfo(reference, _OTHER_ID, ("docularity-test/alpha@sha256:" + "2" * 64,))
    runtime = FakeRuntime(ok_by_doc, images={reference: impostor})
    with pytest.raises(RunError, match="not the pinned"):
        env.execute(runtime)
    _assert_nothing_ran(env, runtime)


def test_accepts_an_image_whose_id_is_the_pinned_digest(tmp_path: Path) -> None:
    env = make_run_env(tmp_path, docs=1)
    reference = pinned_reference("alpha")
    digest = reference.split("@", 1)[1]
    labels = fake_image(reference).labels  # built from the adapter's files (Q104)
    runtime = FakeRuntime(
        ok_by_doc, images={reference: ImageInfo(reference, digest, (), labels=labels)}
    )
    assert env.execute(runtime).complete


def test_refuses_an_unknown_adapter(tmp_path: Path) -> None:
    env = make_run_env(tmp_path)
    write_run_spec(env.spec_path, env.corpus, ["alpha", "gamma"])
    runtime = FakeRuntime(ok_by_doc)
    with pytest.raises(RunError, match="unknown adapter 'gamma'"):
        env.execute(runtime)
    _assert_nothing_ran(env, runtime)


def test_refuses_an_undeclared_config(tmp_path: Path) -> None:
    env = make_run_env(tmp_path)
    write_run_spec(env.spec_path, env.corpus, [("alpha", "fast")])
    runtime = FakeRuntime(ok_by_doc)
    with pytest.raises(RunError, match="declares no config 'fast'"):
        env.execute(runtime)
    _assert_nothing_ran(env, runtime)


def test_refuses_an_invalid_run_spec(tmp_path: Path) -> None:
    env = make_run_env(tmp_path)
    env.spec_path.write_text("spec_version: '9'\n", encoding="utf-8")
    runtime = FakeRuntime(ok_by_doc)
    with pytest.raises(RunError, match="not a valid run spec"):
        env.execute(runtime)
    _assert_nothing_ran(env, runtime)


@pytest.mark.parametrize(
    ("field", "value"),
    [("timeout_s", ".inf"), ("timeout_s", "1e400"), ("repetitions", "101")],
)
def test_refuses_a_run_spec_outside_the_bounds(tmp_path: Path, field: str, value: str) -> None:
    """Refused while the spec is read, before the attempt keys are expanded. (A huge
    repetition count is tested on the parser alone: without the bound, this test
    would expand it into attempt keys until memory runs out.)"""
    env = make_run_env(tmp_path)
    text = env.spec_path.read_text(encoding="utf-8")
    lines_before = text.splitlines()
    patched = [
        f"{field}: {value}" if line.startswith(f"{field}:") else line for line in lines_before
    ]
    assert patched != lines_before
    env.spec_path.write_text("\n".join(patched) + "\n", encoding="utf-8")
    runtime = FakeRuntime(ok_by_doc)
    with pytest.raises(RunError, match=field):
        env.execute(runtime)
    assert runtime.resolved == []
    _assert_nothing_ran(env, runtime)


def test_refuses_an_adapter_description_that_is_not_utf8(tmp_path: Path) -> None:
    """Finding 27 of the M0 review: a refusal, not a traceback."""
    env = make_run_env(tmp_path)
    path = env.adapters_dir / "alpha" / "adapter.yaml"
    path.write_bytes(path.read_bytes().replace(b"description", b"descr\xe9ption", 1))
    runtime = FakeRuntime(ok_by_doc)
    with pytest.raises(RunError, match="not a valid adapter description"):
        env.execute(runtime)
    _assert_nothing_ran(env, runtime)


def test_refuses_jobs_below_one(tmp_path: Path) -> None:
    env = make_run_env(tmp_path)
    with pytest.raises(RunError, match="jobs"):
        env.execute(FakeRuntime(ok_by_doc), jobs=0)


# --------------------------------------------------------------------------
# The run directory
# --------------------------------------------------------------------------


def test_refuses_a_different_spec_for_an_existing_run_directory(tmp_path: Path) -> None:
    env = make_run_env(tmp_path)
    layout = _complete(env)
    write_run_spec(env.spec_path, env.corpus, ["alpha"], timeout_s=30)
    with pytest.raises(RunError, match="different run spec"):
        env.execute(FakeRuntime(ok_by_doc), run_dir=layout.root)


def test_refuses_while_another_process_holds_the_lock(tmp_path: Path) -> None:
    env = make_run_env(tmp_path)
    layout = _interrupted_after_one(env)
    runtime = FakeRuntime(ok_by_doc)
    with layout.lock.open("ab") as holder:
        fcntl.flock(holder.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(RunError, match="in use"):
            env.execute(runtime, run_dir=layout.root)
    assert runtime.requests == []
    assert env.execute(runtime, run_dir=layout.root).complete


def test_refuses_a_non_empty_directory_that_is_not_a_run(tmp_path: Path) -> None:
    env = make_run_env(tmp_path)
    target = tmp_path / "somewhere"
    target.mkdir()
    (target / "notes.txt").write_text("mine", encoding="utf-8")
    with pytest.raises(RunError, match="not a run directory"):
        env.execute(FakeRuntime(ok_by_doc), run_dir=target)
    assert sorted(p.name for p in target.iterdir()) == [".lock", "notes.txt"]


def test_new_run_never_reuses_an_existing_directory(tmp_path: Path) -> None:
    env = make_run_env(tmp_path)
    _complete(env)
    with pytest.raises(RunError, match="already exists"):
        env.execute(FakeRuntime(ok_by_doc))


def test_refuses_a_receipt_without_every_attempt(tmp_path: Path) -> None:
    env = make_run_env(tmp_path)
    layout = _complete(env)
    layout.attempts.write_bytes(b"".join(lines(layout.attempts)[:-1]))
    layout.evidence.write_bytes(b"".join(lines(layout.evidence)[:-1]))
    with pytest.raises(RunError, match="only 2 of 3"):
        env.execute(FakeRuntime(ok_by_doc), run_dir=layout.root)


@pytest.mark.parametrize("damage", ["attempt-line-removed", "torn-tail"])
def test_a_sealed_run_is_refused_without_being_repaired(tmp_path: Path, damage: str) -> None:
    """Nothing is appended after the receipt, so nothing in a sealed run is half-done."""
    env = make_run_env(tmp_path)
    layout = _complete(env)
    if damage == "attempt-line-removed":
        layout.attempts.write_bytes(b"".join(lines(layout.attempts)[:-1]))
        match = "only 2 of 3"
    else:
        with layout.attempts.open("ab") as handle:
            handle.write(b'{"config":"default"')
        match = "incomplete"
    files = (layout.attempts, layout.evidence, layout.receipt)
    before = [path.read_bytes() for path in files]
    runtime = FakeRuntime(ok_by_doc)
    with pytest.raises(RunError, match=match):
        env.execute(runtime, run_dir=layout.root)
    assert [path.read_bytes() for path in files] == before
    assert runtime.requests == []


def test_refuses_to_rerun_an_attempt_whose_record_was_lost(tmp_path: Path) -> None:
    """Evidence without an attempt record is only an interrupted append if it is the last record.

    Anywhere else it means a recorded attempt was removed from the log; re-running it
    would replace the recorded outcome (here a timeout) and erase its evidence.
    """
    env = make_run_env(tmp_path)

    def first(request: ContainerRequest) -> FakeBehavior:
        doc = doc_of(request)
        if doc == "doc-000":
            return timeout()
        return raising(KeyboardInterrupt) if doc == "doc-002" else ok_by_doc(request)

    with pytest.raises(KeyboardInterrupt):
        env.execute(FakeRuntime(first))
    layout = RunLayout(env.only_run_dir())
    assert [a.status for a in read_attempts(layout.attempts)] == ["timeout", "ok"]
    layout.attempts.write_bytes(b"".join(lines(layout.attempts)[1:]))
    attempts, evidence = layout.attempts.read_bytes(), layout.evidence.read_bytes()

    runtime = FakeRuntime(ok_by_doc)
    with pytest.raises(RunError, match=r"alpha/default/doc-000/rep-0 has no attempt record"):
        env.execute(runtime, run_dir=layout.root)
    assert runtime.requests == []
    assert (layout.attempts.read_bytes(), layout.evidence.read_bytes()) == (attempts, evidence)


@pytest.mark.parametrize("position", [0, 1])
def test_refuses_to_rerun_a_finished_attempt_of_an_unsealed_run(
    tmp_path: Path, position: int
) -> None:
    """Without the receipt the run is open again, but an attempt record that is
    missing anywhere except at the end was removed, not interrupted."""
    env = make_run_env(tmp_path)

    def first(request: ContainerRequest) -> FakeBehavior:
        return timeout() if doc_of(request) == f"doc-00{position}" else ok_by_doc(request)

    layout = RunLayout(env.execute(FakeRuntime(first)).run_dir)
    layout.receipt.unlink()
    kept = lines(layout.attempts)
    del kept[position]
    layout.attempts.write_bytes(b"".join(kept))
    attempts, evidence = layout.attempts.read_bytes(), layout.evidence.read_bytes()

    runtime = FakeRuntime(ok_by_doc)
    with pytest.raises(
        RunError,
        match=rf"alpha/default/doc-00{position}/rep-0 has no attempt record and is not the last",
    ):
        env.execute(runtime, run_dir=layout.root)
    assert runtime.requests == []
    assert (layout.attempts.read_bytes(), layout.evidence.read_bytes()) == (attempts, evidence)
    assert not layout.receipt.exists()


def test_names_that_differ_only_in_where_the_dashes_fall_get_distinct_containers(
    tmp_path: Path,
) -> None:
    """Adapter 'alpha-fast' with config 'default' and adapter 'alpha' with config
    'fast-default' are different attempts and must never share a container name:
    the runtime removes any container that already carries an attempt's name."""
    env = make_run_env(tmp_path, docs=1, engines=("alpha-fast", ("alpha", "fast-default")))
    runtime = FakeRuntime(ok_by_doc)
    env.execute(runtime)
    names = [request.name for request in runtime.requests]
    assert len(names) == len(set(names)) == 2


def test_resuming_with_another_harness_version_is_refused(tmp_path: Path) -> None:
    """A run is executed by exactly one version of the harness."""
    env = make_run_env(tmp_path, docs=2)
    outcome = env.execute(FakeRuntime(ok_by_doc))
    layout = RunLayout(outcome.run_dir)
    state = json.loads(layout.state.read_text(encoding="utf-8"))
    state["harness"]["git_sha"] = "0" * 40
    state["harness"]["dirty"] = False
    layout.state.write_text(json.dumps(state), encoding="utf-8")
    with pytest.raises(RunError, match="another version of the harness"):
        env.execute(FakeRuntime(ok_by_doc), run_dir=outcome.run_dir)


# --------------------------------------------------------------------------
# The attempt log is never repaired by deleting records
# --------------------------------------------------------------------------


def _rewrite_first_attempt(layout: RunLayout, **update: object) -> None:
    records = read_attempts(layout.attempts)
    changed = records[0].model_copy(update=update)
    rest = lines(layout.attempts)[1:]
    layout.attempts.write_bytes((canonical_json(changed) + "\n").encode() + b"".join(rest))


def test_refuses_foreign_attempt_records(tmp_path: Path) -> None:
    env = make_run_env(tmp_path)
    layout = _complete(env)
    _rewrite_first_attempt(layout, run_id="20200101T000000Z-deadbeef")
    before = layout.attempts.read_bytes()
    with pytest.raises(RunError, match="record of run '20200101T000000Z-deadbeef'"):
        env.execute(FakeRuntime(ok_by_doc), run_dir=layout.root)
    assert layout.attempts.read_bytes() == before


def test_refuses_attempt_records_outside_the_spec(tmp_path: Path) -> None:
    env = make_run_env(tmp_path)
    layout = _complete(env)
    _rewrite_first_attempt(layout, doc_id="doc-999")
    with pytest.raises(RunError, match="doc-999/rep-0 is not part of the run spec"):
        env.execute(FakeRuntime(ok_by_doc), run_dir=layout.root)


def test_refuses_duplicate_attempt_records(tmp_path: Path) -> None:
    env = make_run_env(tmp_path)
    layout = _interrupted_after_one(env)
    first = lines(layout.attempts)[0]
    with layout.attempts.open("ab") as handle:
        handle.write(first)
    before = layout.attempts.read_bytes()
    with pytest.raises(RunError, match="recorded twice"):
        env.execute(FakeRuntime(ok_by_doc), run_dir=layout.root)
    assert layout.attempts.read_bytes() == before


def test_refuses_duplicate_evidence_records(tmp_path: Path) -> None:
    env = make_run_env(tmp_path)
    layout = _interrupted_after_one(env)
    with layout.evidence.open("ab") as handle:
        handle.write(lines(layout.evidence)[0])
    with pytest.raises(RunError, match=r"evidence for .* is recorded twice"):
        env.execute(FakeRuntime(ok_by_doc), run_dir=layout.root)


def test_refuses_attempt_records_without_evidence(tmp_path: Path) -> None:
    env = make_run_env(tmp_path)
    layout = _interrupted_after_one(env)
    layout.evidence.write_bytes(b"")
    with pytest.raises(RunError, match="no evidence for 1 recorded attempt"):
        env.execute(FakeRuntime(ok_by_doc), run_dir=layout.root)


def test_refuses_foreign_evidence_records(tmp_path: Path) -> None:
    env = make_run_env(tmp_path)
    layout = _interrupted_after_one(env)
    (record,) = read_evidence(layout.evidence)
    foreign = record.model_copy(update={"run_id": "someone-else"})
    layout.evidence.write_bytes((canonical_json(foreign) + "\n").encode())
    with pytest.raises(RunError, match="record of run 'someone-else'"):
        env.execute(FakeRuntime(ok_by_doc), run_dir=layout.root)


def test_refuses_an_image_that_changed_mid_run(tmp_path: Path) -> None:
    env = make_run_env(tmp_path)
    layout = _interrupted_after_one(env)
    reference = pinned_reference("alpha")
    original = fake_image(reference)
    rebuilt = ImageInfo(reference, _OTHER_ID, original.repo_digests, labels=original.labels)
    runtime = FakeRuntime(ok_by_doc, images={reference: rebuilt})
    with pytest.raises(RunError, match="changed during the run"):
        env.execute(runtime, run_dir=layout.root)
    assert runtime.requests == []
