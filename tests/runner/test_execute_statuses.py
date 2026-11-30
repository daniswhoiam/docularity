"""Every attempt outcome maps to exactly one recorded status, and nothing is dropped."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from docularity.adapters.runtime import ContainerRequest
from docularity.canonical import sha256_text
from docularity.runner import execute
from docularity.runner.attempts import AttemptRecord, read_attempts, read_evidence
from docularity.runner.execute import MAX_RESULT_BYTES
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
    result_document,
    timeout,
    unsupported_result,
)


def _single(tmp_path: Path, behavior: FakeBehavior) -> tuple[AttemptRecord, str | None]:
    """Run one attempt with ``behavior``; return its record and the harness note."""
    env = make_run_env(tmp_path, docs=1)
    outcome = env.execute(FakeRuntime(always(behavior)))
    layout = RunLayout(outcome.run_dir)
    (attempt,) = read_attempts(layout.attempts)
    (evidence,) = read_evidence(layout.evidence)
    assert evidence.key == attempt.key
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
        pytest.param(timeout(), "timeout", "timeout", id="timeout"),
        pytest.param(
            FakeBehavior(result=result_document("ok", content="late"), timed_out=True),
            "timeout",
            "timeout",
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
    attempt, note = _single(tmp_path, ok_markdown("x" * 4096))
    assert attempt.status == "malformed"
    assert note is not None
    assert "1024-byte limit" in note


def test_result_at_the_limit_is_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(execute, "MAX_RESULT_BYTES", 1 << 20)
    attempt, _ = _single(tmp_path, ok_markdown("x" * 4096))
    assert attempt.status == "ok"


@pytest.mark.parametrize("kind", ["symlink", "directory", "fifo"])
def test_result_that_is_not_a_regular_file_is_malformed(tmp_path: Path, kind: str) -> None:
    secret = tmp_path / "host-secret.json"
    secret.write_text('{"schema_version": "1"}', encoding="utf-8")

    def plant(request: ContainerRequest) -> FakeBehavior:
        target = request.output_dir / "result.json"
        if kind == "symlink":
            target.symlink_to(secret)
        elif kind == "directory":
            target.mkdir()
        else:
            os.mkfifo(target)
        return no_result(0)

    env = make_run_env(tmp_path / "env", docs=1)
    outcome = env.execute(FakeRuntime(plant))
    (attempt,) = read_attempts(RunLayout(outcome.run_dir).attempts)
    (evidence,) = read_evidence(RunLayout(outcome.run_dir).evidence)
    assert attempt.status == "malformed"
    assert evidence.harness_note is not None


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


def test_stderr_tail_keeps_the_last_4_kib(tmp_path: Path) -> None:
    stderr = b"a" * 5000 + b"END"
    attempt, _ = _single(tmp_path, FakeBehavior(result=None, stderr=stderr))
    assert len(attempt.stderr_tail.encode()) == 4096
    assert attempt.stderr_tail.endswith("END")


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
    env = make_run_env(tmp_path, docs=2)
    write_adapter(env.adapters_dir, "alpha", supports=("pdf",))
    outcome = env.execute(FakeRuntime(always(unsupported_result())))
    attempts = read_attempts(RunLayout(outcome.run_dir).attempts)
    assert [a.status for a in attempts] == ["unsupported", "unsupported"]


def test_ok_by_doc_hashes_differ_per_document(tmp_path: Path) -> None:
    env = make_run_env(tmp_path, docs=3)
    outcome = env.execute(FakeRuntime(ok_by_doc))
    attempts = read_attempts(RunLayout(outcome.run_dir).attempts)
    assert [a.output_sha256 for a in attempts] == [
        sha256_text(markdown_for(doc_id)) for doc_id in ("doc-000", "doc-001", "doc-002")
    ]
