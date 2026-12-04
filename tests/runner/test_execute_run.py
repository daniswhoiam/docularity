"""A run's identity, what each container is asked to do, and what gets recorded."""

from __future__ import annotations

import json
import re
import shutil
import threading
import time
from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import jsonschema
import pytest

import docularity
from docularity.adapters.runtime import ContainerRequest, ImageInfo
from docularity.canonical import sha256_bytes, sha256_text
from docularity.runner.attempts import AttemptRecord, read_attempts, read_evidence
from docularity.runner.execute import (
    RunError,
    container_name,
    execute_run,
    format_timestamp,
    new_run_id,
    new_run_token,
)
from docularity.runner.host import harness_version
from docularity.runner.layout import RunLayout, RunState
from docularity.runner.receipt import read_receipt
from docularity.schemas import schema_for
from docularity.versions import POLICY_VERSION
from support.factories import (
    FIXED_START,
    RunEnv,
    attempt_keys,
    fixed_clock,
    make_run_env,
    pinned_reference,
)
from support.fake_runtime import (
    FAKE_RUNTIME_INFO,
    FakeBehavior,
    FakeRuntime,
    doc_of,
    engine_of,
    error_result,
    fake_image,
    garbage_bytes,
    markdown_for,
    no_result,
    ok_by_doc,
    runtime_failure,
    timeout,
)

# --------------------------------------------------------------------------
# Identity
# --------------------------------------------------------------------------


def test_timestamps_are_utc_with_milliseconds() -> None:
    moment = datetime(2026, 1, 2, 3, 4, 5, 678901, tzinfo=UTC)
    assert format_timestamp(moment) == "2026-01-02T03:04:05.678Z"
    shifted = moment.astimezone(timezone(timedelta(hours=2)))
    assert format_timestamp(shifted) == "2026-01-02T03:04:05.678Z"
    with pytest.raises(ValueError, match="timezone-aware"):
        format_timestamp(datetime(2026, 1, 2))


def test_run_id_is_start_time_plus_spec_hash_prefix() -> None:
    assert new_run_id(FIXED_START, "abcdef0123" + "0" * 54) == "20261130T120000Z-abcdef01"


def test_new_run_directory_holds_the_spec_and_the_run_state(tmp_path: Path) -> None:
    env = make_run_env(tmp_path)
    outcome = env.execute(FakeRuntime(ok_by_doc), token=lambda: "0123abcd")
    spec_bytes = env.spec_path.read_bytes()
    run_id = f"20261130T120000Z-{sha256_bytes(spec_bytes)[:8]}"

    assert outcome.run_id == run_id
    assert outcome.run_dir == (env.runs_root / run_id).resolve()
    assert (outcome.total, outcome.executed, outcome.skipped, outcome.complete) == (3, 3, 0, True)
    layout = RunLayout(outcome.run_dir)
    assert layout.spec.read_bytes() == spec_bytes
    state = RunState.model_validate_json(layout.state.read_bytes())
    assert state == RunState(
        run_id=run_id,
        token="0123abcd",
        corpus_manifest="../../corpus/corpus.json",
        adapters_dir="../../adapters",
        created_at="2026-11-30T12:00:00.000Z",
        harness=harness_version(None),
    )


def test_a_token_is_eight_random_hex_characters() -> None:
    tokens = {new_run_token() for _ in range(64)}
    assert all(re.fullmatch("[0-9a-f]{8}", token) for token in tokens)
    assert len(tokens) == 64


def test_two_executions_in_one_place_at_one_moment_get_different_tokens(tmp_path: Path) -> None:
    """WP10 audit, finding F14: where and when a run started do not tell two executions apart.

    Both executions run the same spec in the same directory with the same clock, so they
    share their run id and their start; only the token, drawn when each starts, differs.
    """
    env = make_run_env(tmp_path, docs=1)
    place, aside = tmp_path / "runs" / "the-run", tmp_path / "runs" / "aside"
    first = env.execute(FakeRuntime(ok_by_doc), run_dir=place)
    place.rename(aside)
    second = env.execute(FakeRuntime(ok_by_doc), run_dir=place)
    assert first.run_dir == second.run_dir
    states = [
        RunState.model_validate_json((root / "run.json").read_bytes()) for root in (aside, place)
    ]
    assert states[0].run_id == states[1].run_id
    assert states[0].created_at == states[1].created_at
    assert states[0].token != states[1].token


def test_the_token_is_drawn_once_when_the_run_starts_and_kept_on_resume(tmp_path: Path) -> None:
    env = make_run_env(tmp_path, docs=2, engines=("alpha",))
    drawn: list[str] = []

    def token() -> str:
        drawn.append(f"{len(drawn) + 1:08x}")
        return drawn[-1]

    seen = 0

    def interrupted(request: ContainerRequest) -> FakeBehavior:
        nonlocal seen
        seen += 1
        return runtime_failure() if seen == 2 else ok_by_doc(request)

    with pytest.raises(RunError):
        env.execute(FakeRuntime(interrupted), run_dir=tmp_path / "run", token=token)
    runtime = FakeRuntime(ok_by_doc)
    outcome = env.execute(runtime, run_dir=tmp_path / "run", token=token)
    assert outcome.complete
    assert drawn == ["00000001"]
    state = RunState.model_validate_json(RunLayout(outcome.run_dir).state.read_bytes())
    assert state.token == "00000001"
    assert [request.name.split(".")[2] for request in runtime.requests] == ["00000001"]


def test_default_runs_root_is_next_to_the_spec(tmp_path: Path) -> None:
    env = make_run_env(tmp_path, docs=1)
    outcome = execute_run(
        env.spec_path, adapters_dir=env.adapters_dir, runtime=FakeRuntime(ok_by_doc)
    )
    assert outcome.run_dir.parent == (tmp_path / "runs").resolve()


def test_explicit_empty_run_directory_starts_a_new_run(tmp_path: Path) -> None:
    env = make_run_env(tmp_path, docs=1)
    target = tmp_path / "elsewhere" / "my-run"
    outcome = env.execute(FakeRuntime(ok_by_doc), run_dir=target)
    assert outcome.run_dir == target.resolve()
    assert outcome.complete
    assert not env.runs_root.exists()


# --------------------------------------------------------------------------
# What each container is asked to do
# --------------------------------------------------------------------------


def test_container_requests(tmp_path: Path) -> None:
    env = make_run_env(tmp_path, docs=2, engines=("alpha",), timeout_s=7.5)
    runtime = FakeRuntime(ok_by_doc)
    outcome = env.execute(runtime)
    layout = RunLayout(outcome.run_dir)

    first = runtime.requests[0]
    assert first.image_ref == pinned_reference("alpha")
    assert first.args == ("--config", "default", "/in/input.docx", "/out/result.json")
    assert first.timeout_s == 7.5
    token = RunState.model_validate_json(layout.state.read_bytes()).token
    assert first.name == f"docularity.{outcome.run_id}.{token}.alpha.default.doc-000.r0"
    assert first.name == container_name(
        outcome.run_id, token, read_attempts(layout.attempts)[0].key
    )
    assert dict(first.labels) == {
        "docularity.run_id": outcome.run_id,
        "docularity.engine": "alpha",
        "docularity.config": "default",
        "docularity.doc_id": "doc-000",
        "docularity.repetition": "0",
    }
    assert first.input_dir == layout.input_dir("doc-000")
    assert first.output_dir == layout.output_dir(read_attempts(layout.attempts)[0].key)
    assert first.input_dir.is_absolute()
    assert [doc_of(request) for request in runtime.requests] == ["doc-000", "doc-001"]


def test_staged_inputs_hold_exactly_the_document(tmp_path: Path) -> None:
    env = make_run_env(tmp_path, docs=2)
    layout = RunLayout(env.execute(FakeRuntime(ok_by_doc)).run_dir)
    for entry in env.corpus.manifest.documents:
        staged = sorted(layout.input_dir(entry.id).iterdir())
        assert [path.name for path in staged] == ["input.docx"]
        assert staged[0].read_bytes() == env.corpus.doc_path(entry).read_bytes()
    assert sorted(path.name for path in layout.inputs.iterdir()) == ["doc-000", "doc-001"]


def test_each_document_is_staged_once_and_each_attempt_gets_its_own_output(
    tmp_path: Path,
) -> None:
    """A marker left in an input directory by its first attempt is still there for the
    later attempts of that document: the directory was not staged again."""
    env = make_run_env(tmp_path, docs=2, engines=("alpha", "beta"), repetitions=2)
    markers: list[bool] = []
    outputs: list[Path] = []

    def behavior(request: ContainerRequest) -> FakeBehavior:
        marker = request.input_dir / "staged-once.marker"
        markers.append(marker.exists())
        marker.touch()
        assert list(request.output_dir.iterdir()) == []
        outputs.append(request.output_dir)
        return ok_by_doc(request)

    outcome = env.execute(FakeRuntime(behavior))
    first_of_each_doc = [index in (0, 2) for index in range(8)]
    assert markers == [not first for first in first_of_each_doc]
    assert len(set(outputs)) == len(outputs) == outcome.total == 8
    assert sorted(path.name for path in outputs[0].parent.iterdir()) == ["rep-0", "rep-1"]


# --------------------------------------------------------------------------
# What gets recorded
# --------------------------------------------------------------------------


def test_attempt_and_evidence_records(tmp_path: Path) -> None:
    env = make_run_env(tmp_path, docs=1)
    runtime = FakeRuntime(ok_by_doc)
    outcome = env.execute(runtime)
    layout = RunLayout(outcome.run_dir)
    (attempt,) = read_attempts(layout.attempts)
    (evidence,) = read_evidence(layout.evidence)
    (request,) = runtime.requests

    assert attempt.run_id == evidence.run_id == outcome.run_id
    assert attempt.key == evidence.key
    assert attempt.model_dump() == {
        "run_id": outcome.run_id,
        "engine": "alpha",
        "config": "default",
        "doc_id": "doc-000",
        "repetition": 0,
        "status": "ok",
        "output_sha256": sha256_text(markdown_for("doc-000")),
        "wall_ms": 12.5,
        "exit_code": 0,
        "stderr_tail": "",
        "started_at": "2026-01-01T00:00:00.000Z",
        "finished_at": "2026-01-01T00:00:00.001Z",
    }
    # The harness's own measurements are in the evidence too, so that the attempt
    # record can be rebuilt from the evidence and the stored result.
    assert evidence.timed_out is False
    assert (evidence.exit_code, evidence.wall_ms, evidence.stderr_tail) == (0, 12.5, "")
    assert (evidence.started_at, evidence.finished_at) == (attempt.started_at, attempt.finished_at)

    assert evidence.container_name == request.name
    assert len(evidence.container_id) == 64
    assert evidence.image_ref == pinned_reference("alpha")
    assert evidence.image_id == fake_image(pinned_reference("alpha")).image_id
    assert evidence.argv == request.args
    assert (evidence.network_mode, evidence.networks) == ("none", ("none",))
    assert evidence.readonly_rootfs
    assert evidence.tmpfs == ("/tmp",)
    assert [(m.destination, m.read_write, m.type) for m in evidence.mounts] == [
        ("/in", False, "bind"),
        ("/out", True, "bind"),
    ]
    assert evidence.mounts[0].source == str(request.input_dir)
    assert evidence.mounts[1].source == str(request.output_dir)
    assert evidence.input_dir == "inputs/doc-000"
    assert evidence.output_dir == "outputs/alpha/default/doc-000/rep-0"
    assert evidence.output_dir_fresh
    assert evidence.removed
    assert evidence.oom_killed is False
    assert evidence.harness_note is None


def test_evidence_reports_what_the_runtime_reported(tmp_path: Path) -> None:
    env = make_run_env(tmp_path, docs=1)
    runtime = FakeRuntime(
        ok_by_doc,
        facts_override=lambda _request, facts: replace(
            facts, network_mode="bridge", networks=("bridge",), removed=False
        ),
    )
    layout = RunLayout(env.execute(runtime).run_dir)
    (evidence,) = read_evidence(layout.evidence)
    assert (evidence.network_mode, evidence.networks, evidence.removed) == (
        "bridge",
        ("bridge",),
        False,
    )


def test_receipt(tmp_path: Path) -> None:
    env = make_run_env(tmp_path, docs=2, engines=("alpha", ("beta", "fast")))
    finish = FIXED_START + timedelta(minutes=5, milliseconds=250)
    times = iter([FIXED_START, finish])
    outcome = env.execute(FakeRuntime(ok_by_doc), now=lambda: next(times))
    layout = RunLayout(outcome.run_dir)
    receipt = read_receipt(layout.receipt)

    raw: Any = json.loads(layout.receipt.read_bytes())
    jsonschema.validate(raw, schema_for("receipt.v1.json"))
    assert receipt.schema_version == "1"
    assert receipt.run_id == outcome.run_id
    assert receipt.spec_version == "0.2"
    assert receipt.run_spec_sha256 == sha256_bytes(env.spec_path.read_bytes())
    assert receipt.corpus_manifest_sha256 == env.corpus.sha256
    assert receipt.policy_version == POLICY_VERSION
    assert receipt.started_at == "2026-11-30T12:00:00.000Z"
    assert receipt.finished_at == "2026-11-30T12:05:00.250Z"
    assert receipt.scoring is None
    assert receipt.harness.version == docularity.__version__
    assert (receipt.harness.git_sha, receipt.harness.dirty) == (None, None)
    assert receipt.host.container_runtime == FAKE_RUNTIME_INFO.runtime
    assert receipt.host.container_mem_bytes == FAKE_RUNTIME_INFO.mem_bytes

    alpha, beta = receipt.engines
    assert (alpha.adapter, alpha.config, beta.adapter, beta.config) == (
        "alpha",
        "default",
        "beta",
        "fast",
    )
    assert alpha.engine == "alpha-engine"
    assert alpha.engine_version == "1.0"
    assert alpha.license == "MIT"
    assert alpha.nondeterministic is False
    assert alpha.image_declared == pinned_reference("alpha")
    assert alpha.image_digest == pinned_reference("alpha").split("@", 1)[1]
    assert alpha.image_id == fake_image(pinned_reference("alpha")).image_id
    # What the runtime itself called the image when the run started.
    assert alpha.image_repo_digests == fake_image(pinned_reference("alpha")).repo_digests


def test_the_receipt_keeps_every_name_the_runtime_knew_an_image_by(tmp_path: Path) -> None:
    env = make_run_env(tmp_path, docs=1)
    reference = pinned_reference("alpha")
    known = ImageInfo(
        reference=reference,
        image_id="sha256:" + "c" * 64,
        repo_digests=(
            "zeta/mirror@sha256:" + "b" * 64,
            reference,
            "alias/alpha@sha256:" + "a" * 64,
        ),
        labels=fake_image(reference).labels,
    )
    outcome = env.execute(FakeRuntime(ok_by_doc, images={reference: known}))
    (alpha,) = read_receipt(RunLayout(outcome.run_dir).receipt).engines
    assert alpha.image_repo_digests == tuple(sorted(known.repo_digests))
    assert alpha.image_id == known.image_id


def test_an_existing_receipt_is_left_untouched(tmp_path: Path) -> None:
    env = make_run_env(tmp_path)
    layout = RunLayout(env.execute(FakeRuntime(ok_by_doc)).run_dir)
    before = layout.receipt.read_bytes()
    stamp = layout.receipt.stat().st_mtime_ns

    later = fixed_clock(FIXED_START + timedelta(days=3))
    outcome = env.execute(FakeRuntime(ok_by_doc), run_dir=layout.root, now=later)

    assert outcome.executed == 0
    assert layout.receipt.read_bytes() == before
    assert layout.receipt.stat().st_mtime_ns == stamp


def test_receipt_waits_for_a_reachable_runtime(tmp_path: Path) -> None:
    env = make_run_env(tmp_path, docs=1)
    runtime = FakeRuntime(ok_by_doc, info_error="daemon unreachable")
    with pytest.raises(RunError, match="daemon unreachable"):
        env.execute(runtime)
    layout = RunLayout(env.only_run_dir())
    assert len(read_attempts(layout.attempts)) == 1
    assert not layout.receipt.exists()

    outcome = env.execute(FakeRuntime(ok_by_doc), run_dir=layout.root)
    assert (outcome.executed, outcome.complete) == (0, True)
    assert layout.receipt.exists()


def test_the_runner_never_needs_ground_truth(tmp_path: Path) -> None:
    env = make_run_env(tmp_path)
    shutil.rmtree(env.corpus.root / "ground-truth")
    outcome = env.execute(FakeRuntime(ok_by_doc))
    assert outcome.complete


def test_progress_reports_each_record_on_the_calling_thread(tmp_path: Path) -> None:
    env = make_run_env(tmp_path, docs=3)
    calls: list[tuple[str, int, int, str]] = []

    def progress(record: AttemptRecord, done: int, total: int) -> None:
        calls.append((record.doc_id, done, total, threading.current_thread().name))

    env.execute(FakeRuntime(ok_by_doc), progress=progress, jobs=2)
    assert sorted(call[1] for call in calls) == [1, 2, 3]
    assert {call[2] for call in calls} == {3}
    assert {call[3] for call in calls} == {threading.current_thread().name}


# --------------------------------------------------------------------------
# Parallel execution
# --------------------------------------------------------------------------


def _mixed(request: ContainerRequest) -> FakeBehavior:
    time.sleep(0.02)
    doc = doc_of(request)
    if engine_of(request) == "beta" and doc == "doc-001":
        return timeout()
    if doc == "doc-002":
        return garbage_bytes()
    if doc == "doc-003":
        return error_result("Boom", "no")
    if doc == "doc-004":
        return no_result(9)
    return ok_by_doc(request)


def _projection(env: RunEnv, run_dir: Path) -> tuple[set[str], set[str]]:
    """Records minus what legitimately differs between two runs (ids, times)."""
    layout = RunLayout(run_dir)
    attempts = {
        json.dumps(
            record.model_dump(mode="json", exclude={"run_id", "started_at", "finished_at"}),
            sort_keys=True,
        )
        for record in read_attempts(layout.attempts)
    }
    evidence = {
        json.dumps(
            record.model_dump(
                mode="json",
                exclude={
                    "run_id",
                    "container_id",
                    "container_name",
                    "mounts",
                    "started_at",
                    "finished_at",
                },
            ),
            sort_keys=True,
        )
        for record in read_evidence(layout.evidence)
    }
    return attempts, evidence


def test_parallel_jobs_record_the_same_attempts_as_one_job(tmp_path: Path) -> None:
    env = make_run_env(tmp_path, docs=6, engines=("alpha", "beta"), repetitions=2)
    in_flight = 0
    peak = 0
    lock = threading.Lock()

    def counting(request: ContainerRequest) -> FakeBehavior:
        nonlocal in_flight, peak
        with lock:
            in_flight += 1
            peak = max(peak, in_flight)
        try:
            return _mixed(request)
        finally:
            with lock:
                in_flight -= 1

    serial = env.execute(FakeRuntime(_mixed), run_dir=tmp_path / "serial")
    parallel = env.execute(FakeRuntime(counting), run_dir=tmp_path / "parallel", jobs=4)

    assert peak > 1
    assert serial.total == parallel.total == parallel.executed == 24
    assert _projection(env, serial.run_dir) == _projection(env, parallel.run_dir)
    parallel_layout = RunLayout(parallel.run_dir)
    attempts = read_attempts(parallel_layout.attempts)
    assert len(set(attempt_keys(attempts))) == 24
    assert {e.key for e in read_evidence(parallel_layout.evidence)} == set(attempt_keys(attempts))


def test_parallel_failure_stops_new_attempts_and_keeps_finished_ones(tmp_path: Path) -> None:
    env = make_run_env(tmp_path, docs=8)

    def behavior(request: ContainerRequest) -> FakeBehavior:
        if doc_of(request) == "doc-002":
            return runtime_failure("lost the daemon")
        time.sleep(0.1)
        return ok_by_doc(request)

    failing = FakeRuntime(behavior)
    with pytest.raises(RunError, match="lost the daemon"):
        env.execute(failing, jobs=3)
    assert len(failing.requests) < 8  # the attempts still queued were never started
    layout = RunLayout(env.only_run_dir())
    recorded = {a.doc_id for a in read_attempts(layout.attempts)}
    assert "doc-002" not in recorded
    assert recorded == {doc_of(request) for request in failing.requests} - {"doc-002"}
    assert {e.doc_id for e in read_evidence(layout.evidence)} == recorded
    assert not layout.receipt.exists()

    outcome = env.execute(FakeRuntime(ok_by_doc), run_dir=layout.root, jobs=3)
    assert outcome.complete
    assert outcome.skipped == len(recorded)
    assert len(read_attempts(layout.attempts)) == 8
