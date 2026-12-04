"""Every attempt outcome maps to exactly one recorded status, and nothing is dropped."""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path

import pytest

from docularity.adapters.runtime import ContainerRequest
from docularity.canonical import sha256_text
from docularity.runner import execute
from docularity.runner.attempts import AttemptRecord, read_attempts, read_evidence
from docularity.runner.execute import MAX_RESULT_BYTES, attempt_from_evidence, classify_result
from docularity.runner.layout import RunLayout
from support.factories import attempt_keys, make_run_env, write_adapter
from support.fake_runtime import (
    FakeBehavior,
    FakeRuntime,
    always,
    doc_of,
    engine_of,
    error_result,
    garbage_bytes,
    markdown_for,
    no_result,
    ok_by_doc,
    ok_markdown,
    result_bytes,
    result_document,
    timeout,
    unsupported_result,
)

_NOT_REGULAR = "result.json is not a regular file"


_TIMEOUT_NOTE = "no result within the 60 s timeout; the harness killed the container"


def _single(tmp_path: Path, behavior: FakeBehavior) -> tuple[AttemptRecord, str | None]:
    """Run one attempt with ``behavior``; return its record and the harness note."""
    env = make_run_env(tmp_path, docs=1)
    outcome = env.execute(FakeRuntime(always(behavior)))
    layout = RunLayout(outcome.run_dir)
    (attempt,) = read_attempts(layout.attempts)
    (evidence,) = read_evidence(layout.evidence)
    assert evidence.key == attempt.key
    # What a resumed run relies on to adopt an attempt instead of running it again.
    assert attempt == attempt_from_evidence(evidence, layout.result_file(attempt.key))
    return attempt, evidence.harness_note


def test_ok_records_the_hash_of_the_markdown(tmp_path: Path) -> None:
    attempt, note = _single(tmp_path, ok_markdown("# Hällo\n\nWörld ✓\n"))
    assert attempt.status == "ok"
    assert attempt.output_sha256 == sha256_text("# Hällo\n\nWörld ✓\n")
    assert attempt.exit_code == 0
    assert note is None


@pytest.mark.parametrize(
    ("behavior", "status", "note_contains"),
    [
        pytest.param(error_result("ConversionError", "boom"), "error", None, id="error"),
        pytest.param(unsupported_result(), "unsupported", None, id="unsupported"),
        pytest.param(timeout(), "timeout", _TIMEOUT_NOTE, id="timeout"),
        pytest.param(
            FakeBehavior(result=result_document("ok", content="late"), timed_out=True),
            "timeout",
            _TIMEOUT_NOTE,
            id="timeout-even-with-a-result",
        ),
        pytest.param(no_result(0), "malformed", "without writing result.json", id="missing"),
        pytest.param(garbage_bytes(), "malformed", "invalid", id="invalid-json"),
        pytest.param(
            FakeBehavior(result={**result_document("ok", content="x"), "schema_version": "2"}),
            "malformed",
            "schema_version",
            id="schema-invalid",
        ),
        pytest.param(
            FakeBehavior(result={**result_document("ok", content="x"), "extra": True}),
            "malformed",
            "extra",
            id="unknown-field",
        ),
        pytest.param(
            FakeBehavior(result=result_document("ok")),
            "malformed",
            "requires 'output'",
            id="ok-without-output",
        ),
        pytest.param(
            FakeBehavior(result={**result_document("timeout"), "status": "timeout"}),
            "malformed",
            "status",
            id="adapter-claims-a-harness-status",
        ),
        pytest.param(
            FakeBehavior(result=b'{"schema_version": "1"'),
            "malformed",
            "invalid",
            id="truncated-json",
        ),
    ],
)
def test_status_paths(
    tmp_path: Path, behavior: FakeBehavior, status: str, note_contains: str | None
) -> None:
    attempt, note = _single(tmp_path, behavior)
    assert attempt.status == status
    assert attempt.output_sha256 is None
    if note_contains is None:
        assert note is None
    else:
        assert note is not None
        assert note_contains in note
        assert "\n" not in note


def test_timeout_records_no_exit_code_and_keeps_stderr(tmp_path: Path) -> None:
    attempt, _ = _single(tmp_path, timeout())
    assert attempt.exit_code is None
    assert attempt.stderr_tail == "still working...\n"


def test_result_limit_is_64_mib() -> None:
    assert MAX_RESULT_BYTES == 64 * 1024 * 1024


def test_oversize_result_is_malformed_even_if_valid(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(execute, "MAX_RESULT_BYTES", 1024)
    behavior = ok_markdown("x" * 4096)
    size = len(result_bytes(behavior) or b"")
    attempt, note = _single(tmp_path, behavior)
    assert attempt.status == "malformed"
    assert note == f"result.json is {size} bytes, more than the 1024-byte limit"


@pytest.mark.parametrize(("slack", "status"), [(0, "ok"), (-1, "malformed")])
def test_the_limit_is_inclusive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, slack: int, status: str
) -> None:
    """A result of exactly the limit is read; one byte more is not."""
    behavior = ok_markdown("x" * 4096)
    size = len(result_bytes(behavior) or b"")
    monkeypatch.setattr(execute, "MAX_RESULT_BYTES", size + slack)
    attempt, _ = _single(tmp_path, behavior)
    assert attempt.status == status


def test_the_read_stops_at_the_limit_whatever_size_the_file_reports(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The size check before reading is a shortcut; the read itself is bounded too, so a
    file that is larger than it claims (or grows) cannot exhaust harness memory."""
    path = tmp_path / "result.json"
    path.write_bytes(result_bytes(ok_markdown("x" * 4096)) or b"")
    real_fstat = os.fstat

    def understated(fd: int) -> os.stat_result:
        fields = list(real_fstat(fd))
        fields[6] = 0  # st_size
        return os.stat_result(fields)

    real_read = os.read
    sizes: list[int] = []

    def counted(fd: int, size: int) -> bytes:
        chunk = real_read(fd, size)
        sizes.append(len(chunk))
        return chunk

    monkeypatch.setattr(execute, "MAX_RESULT_BYTES", 1024)
    monkeypatch.setattr(execute.os, "fstat", understated)
    monkeypatch.setattr(execute.os, "read", counted)
    assert classify_result(path) == (
        "malformed",
        None,
        "result.json is more than the 1024-byte limit",
    )
    assert sum(sizes) <= 1024 + 1 < path.stat().st_size


class _FifoWatchdog:
    """Opens a FIFO for writing every ``delay_s`` until stopped.

    A reader blocked on the FIFO (an open without ``O_NONBLOCK``) is released by
    such an open. A missing guard therefore shows up as ``fired`` instead of a
    suite that hangs.
    """

    def __init__(self, path: Path, delay_s: float = 3.0) -> None:
        self.fired = False
        self._path = path
        self._delay_s = delay_s
        self._done = threading.Event()
        self._thread = threading.Thread(target=self._watch, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._done.set()
        self._thread.join()

    def _watch(self) -> None:
        while not self._done.wait(self._delay_s):
            try:
                fd = os.open(self._path, os.O_WRONLY | os.O_NONBLOCK)
            except OSError:  # ENXIO: nobody is waiting to read
                continue
            os.close(fd)
            self.fired = True


@pytest.mark.parametrize(
    ("kind", "expected_note"),
    [
        ("symlink", "result.json is a symbolic link"),
        ("directory", _NOT_REGULAR),
        ("fifo", _NOT_REGULAR),
    ],
)
def test_result_that_is_not_a_regular_file_is_malformed(
    tmp_path: Path, kind: str, expected_note: str
) -> None:
    """Each case fails if its guard goes: following the link would read a valid ok
    result, reading the directory or FIFO as a file would give another note, and
    opening the FIFO without O_NONBLOCK would block until the watchdog fires."""
    stolen = tmp_path / "stolen-result.json"
    stolen.write_text(json.dumps(result_document("ok", content="stolen")), encoding="utf-8")
    assert classify_result(stolen)[0] == "ok"
    watchdogs: list[_FifoWatchdog] = []

    def plant(request: ContainerRequest) -> FakeBehavior:
        target = request.output_dir / "result.json"
        if kind == "symlink":
            target.symlink_to(stolen)
        elif kind == "directory":
            target.mkdir()
        else:
            os.mkfifo(target)
            watchdogs.append(_FifoWatchdog(target))
        return no_result(0)

    env = make_run_env(tmp_path / "env", docs=1)
    try:
        outcome = env.execute(FakeRuntime(plant))
    finally:
        for watchdog in watchdogs:
            watchdog.stop()
    assert not any(watchdog.fired for watchdog in watchdogs)
    (attempt,) = read_attempts(RunLayout(outcome.run_dir).attempts)
    (evidence,) = read_evidence(RunLayout(outcome.run_dir).evidence)
    assert (attempt.status, attempt.output_sha256) == ("malformed", None)
    assert evidence.harness_note == expected_note


def test_an_adapter_cannot_submit_another_attempts_output_through_a_link(tmp_path: Path) -> None:
    """``/out`` is a writable bind mount: a relative link written inside the container
    resolves, on the host, into a sibling attempt's output directory."""
    env = make_run_env(tmp_path, docs=2, engines=("honest", "copycat"))

    def behavior(request: ContainerRequest) -> FakeBehavior:
        if engine_of(request) == "honest":
            return ok_by_doc(request)
        sibling = Path("../../../../honest/default") / doc_of(request) / "rep-0" / "result.json"
        (request.output_dir / "result.json").symlink_to(sibling)
        assert (request.output_dir / "result.json").resolve().is_file()
        return no_result(0)

    outcome = env.execute(FakeRuntime(behavior))
    layout = RunLayout(outcome.run_dir)
    attempts = read_attempts(layout.attempts)
    notes = {e.key: e.harness_note for e in read_evidence(layout.evidence)}
    honest = {a.output_sha256 for a in attempts if a.engine == "honest"}
    copycat = [a for a in attempts if a.engine == "copycat"]
    assert len(copycat) == 2
    for attempt in copycat:
        link = layout.result_file(attempt.key)
        assert classify_result(link.resolve())[1] in honest  # following it would succeed
        assert (attempt.status, attempt.output_sha256) == ("malformed", None)
        assert notes[attempt.key] == "result.json is a symbolic link"


@pytest.mark.parametrize(
    ("behavior", "status", "exit_code"),
    [
        pytest.param(FakeBehavior(result=result_document("ok", content="x"), exit_code=3), "ok", 3),
        pytest.param(no_result(0), "malformed", 0),
        pytest.param(
            FakeBehavior(result=result_document("unsupported"), exit_code=1), "unsupported", 1
        ),
        pytest.param(error_result("E", "m"), "error", 1),
        pytest.param(FakeBehavior(result=result_document("error", error=("E", "m"))), "error", 0),
    ],
)
def test_exit_code_is_recorded_and_never_changes_the_status(
    tmp_path: Path, behavior: FakeBehavior, status: str, exit_code: int
) -> None:
    attempt, _ = _single(tmp_path, behavior)
    assert attempt.status == status
    assert attempt.exit_code == exit_code


def test_the_runtimes_measurements_are_recorded_verbatim(tmp_path: Path) -> None:
    """The runtime bounds the stderr tail to the last 4 KiB (tests/adapters/test_docker.py)
    and measures the wall time; the runner records what it got, in the evidence and in
    the attempt record (SPEC 3.3: the harness's own measurement is authoritative)."""
    stderr = "Fehler: Datei „input.docx“ ist beschädigt ✗\n\tat line 3\n"
    env = make_run_env(tmp_path, docs=1)
    behavior = FakeBehavior(result=None, exit_code=2, stderr=stderr.encode(), wall_ms=40.25)
    layout = RunLayout(env.execute(FakeRuntime(always(behavior))).run_dir)
    (attempt,) = read_attempts(layout.attempts)
    (evidence,) = read_evidence(layout.evidence)
    assert attempt.stderr_tail == evidence.stderr_tail == stderr
    assert attempt.wall_ms == evidence.wall_ms == 40.25


def test_failures_are_recorded_and_never_dropped(tmp_path: Path) -> None:
    env = make_run_env(tmp_path, docs=4, engines=("alpha", "beta"))
    plan = {
        "doc-000": ok_markdown(markdown_for("doc-000")),
        "doc-001": no_result(139),
        "doc-002": timeout(),
        "doc-003": error_result("Crash", "segfault"),
    }

    def behavior(request: ContainerRequest) -> FakeBehavior:
        if engine_of(request) == "beta":
            return garbage_bytes()
        return plan[doc_of(request)]

    outcome = env.execute(FakeRuntime(behavior))
    layout = RunLayout(outcome.run_dir)
    attempts = read_attempts(layout.attempts)
    assert outcome.total == outcome.executed == len(attempts) == 8
    statuses = {(a.engine, a.doc_id): a.status for a in attempts}
    assert statuses == {
        ("alpha", "doc-000"): "ok",
        ("alpha", "doc-001"): "malformed",
        ("alpha", "doc-002"): "timeout",
        ("alpha", "doc-003"): "error",
        ("beta", "doc-000"): "malformed",
        ("beta", "doc-001"): "malformed",
        ("beta", "doc-002"): "malformed",
        ("beta", "doc-003"): "malformed",
    }
    assert [e.key for e in read_evidence(layout.evidence)] == attempt_keys(attempts)


def test_documents_are_not_filtered_by_the_supports_list(tmp_path: Path) -> None:
    """Every document goes to the engine; only the engine may answer 'unsupported'."""
    env = make_run_env(tmp_path, docs=2)
    write_adapter(env.adapters_dir, "alpha", supports=("pdf",))
    runtime = FakeRuntime(ok_by_doc)
    outcome = env.execute(runtime)
    attempts = read_attempts(RunLayout(outcome.run_dir).attempts)
    assert [doc_of(request) for request in runtime.requests] == ["doc-000", "doc-001"]
    assert [a.status for a in attempts] == ["ok", "ok"]


def test_ok_by_doc_hashes_differ_per_document(tmp_path: Path) -> None:
    env = make_run_env(tmp_path, docs=3)
    outcome = env.execute(FakeRuntime(ok_by_doc))
    attempts = read_attempts(RunLayout(outcome.run_dir).attempts)
    assert [a.output_sha256 for a in attempts] == [
        sha256_text(markdown_for(doc_id)) for doc_id in ("doc-000", "doc-001", "doc-002")
    ]
