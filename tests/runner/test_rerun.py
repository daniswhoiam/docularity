"""Re-running one attempt outside a run: the same invocation, the same outcome rules."""

from __future__ import annotations

from pathlib import Path

import pytest

from docularity.adapters.runtime import IN_MOUNT, ContainerRequest, adapter_args
from docularity.canonical import sha256_bytes, sha256_text
from docularity.runner.attempts import AttemptKey
from docularity.runner.execute import RERUN_LABEL, RunError, attempt_labels, rerun_attempt
from support.fake_runtime import (
    FakeBehavior,
    FakeRuntime,
    error_result,
    garbage_bytes,
    no_result,
    ok_markdown,
    timeout,
    unsupported_result,
)

DOCUMENT = b"not really a docx\n"
IMAGE = "example/adapter@sha256:" + "a" * 64
RUN_ID = "20261130T120000Z-0123abcd"
KEY = AttemptKey("alpha", "default", "doc-7", 0)


def rerun(
    tmp_path: Path, behavior: FakeBehavior, *, sha256: str | None = None
) -> tuple[tuple[str, str | None], FakeRuntime]:
    document = tmp_path / "corpus" / "doc-7.docx"
    document.parent.mkdir(exist_ok=True)
    document.write_bytes(DOCUMENT)
    runtime = FakeRuntime(lambda _request: behavior)
    result = rerun_attempt(
        run_id=RUN_ID,
        key=KEY,
        image_ref=IMAGE,
        document=document,
        sha256=sha256 if sha256 is not None else sha256_bytes(DOCUMENT),
        fmt="docx",
        timeout_s=30.0,
        runtime=runtime,
        work_dir=tmp_path / "work",
        name="docularity.verify.sample",
    )
    return result, runtime


def test_a_successful_rerun_gives_the_status_and_hash_of_an_attempt_record(tmp_path: Path) -> None:
    result, _ = rerun(tmp_path, ok_markdown("# Title\n"))
    assert result == ("ok", sha256_text("# Title\n"))


def test_the_container_is_asked_for_exactly_as_the_runner_asks(tmp_path: Path) -> None:
    _, runtime = rerun(tmp_path, ok_markdown("x"))
    (request,) = runtime.requests
    assert isinstance(request, ContainerRequest)
    assert request.image_ref == IMAGE
    assert request.args == adapter_args("default", "input.docx")
    assert request.args[2] == f"{IN_MOUNT}/input.docx"
    assert request.timeout_s == 30.0
    assert request.name == "docularity.verify.sample"
    # The labels say which attempt is repeated, and that this is not that attempt.
    assert request.labels == {**attempt_labels(RUN_ID, KEY), RERUN_LABEL: "1"}
    # The document is alone in its input directory, under the neutral name.
    assert [path.name for path in request.input_dir.iterdir()] == ["input.docx"]
    assert (request.input_dir / "input.docx").read_bytes() == DOCUMENT
    assert request.input_dir != request.output_dir
    assert request.input_dir.parent == request.output_dir.parent == tmp_path / "work"


@pytest.mark.parametrize(
    ("behavior", "status"),
    [
        (error_result("Crash", "it crashed"), "error"),
        (unsupported_result(), "unsupported"),
        (garbage_bytes(), "malformed"),
        (no_result(), "malformed"),
        (timeout(), "timeout"),
    ],
)
def test_failures_are_classified_by_the_runners_rules(
    tmp_path: Path, behavior: FakeBehavior, status: str
) -> None:
    result, _ = rerun(tmp_path, behavior)
    assert result == (status, None)


def test_a_result_written_before_a_timeout_is_still_a_timeout(tmp_path: Path) -> None:
    late = FakeBehavior(result=ok_markdown("x").result, timed_out=True)
    result, _ = rerun(tmp_path, late)
    assert result == ("timeout", None)


def test_a_document_that_is_not_the_pinned_one_is_refused(tmp_path: Path) -> None:
    with pytest.raises(RunError, match="does not match its manifest SHA-256"):
        rerun(tmp_path, ok_markdown("x"), sha256="0" * 64)


def test_a_work_directory_that_is_not_empty_is_refused(tmp_path: Path) -> None:
    (tmp_path / "work").mkdir()
    (tmp_path / "work" / "left-over").write_text("x", encoding="utf-8")
    with pytest.raises(ValueError, match="not empty"):
        rerun(tmp_path, ok_markdown("x"))
