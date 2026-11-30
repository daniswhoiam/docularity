"""The verify runner: results, exit behaviour and robustness on broken directories."""

from __future__ import annotations

from pathlib import Path

from docularity.verify.checks import all_checks
from docularity.verify.model import VerifyReport, summarize
from docularity.verify.run import render_text, verify_run
from support.pipeline import make_scored_run


def test_checks_are_v1_to_v12_in_spec_order() -> None:
    assert [check.id for check in all_checks()] == [f"V{n}" for n in range(1, 13)]
    assert len({check.title for check in all_checks()}) == 12


def test_results_are_written_to_the_run_directory(tmp_path: Path) -> None:
    run = make_scored_run(tmp_path)
    report = verify_run(run.run_dir)
    stored = VerifyReport.model_validate_json(run.layout.verify_json.read_bytes())
    assert stored == report
    assert report.run_id is not None
    assert report.passed


def test_text_output_never_presents_an_unimplemented_check_as_a_pass(tmp_path: Path) -> None:
    run = make_scored_run(tmp_path)
    text = render_text(verify_run(run.run_dir, write=False))
    assert "V3   PASS" in text
    assert "V4   PASS" in text
    assert "V1   NOT IMPLEMENTED" in text
    assert "2 of 12 checks ran, none failed" in text
    assert "these are NOT passes" in text


def test_a_failing_check_is_named_in_the_summary(tmp_path: Path) -> None:
    run = make_scored_run(tmp_path)
    run.layout.attempts.write_text("", encoding="utf-8")
    report = verify_run(run.run_dir, write=False)
    assert not report.passed
    assert "V3" in report.failed_ids
    assert "verify FAILED: V3" in render_text(report)


def test_a_directory_that_is_not_a_run_fails_instead_of_crashing(tmp_path: Path) -> None:
    report = verify_run(tmp_path, write=False)
    assert report.run_id is None
    assert set(report.failed_ids) == {"V3", "V4"}
    assert not (tmp_path / "verify.json").exists()


def test_a_missing_directory_fails_instead_of_crashing(tmp_path: Path) -> None:
    report = verify_run(tmp_path / "nowhere")
    assert set(report.failed_ids) == {"V3", "V4"}
    assert not (tmp_path / "nowhere").exists()


def test_a_run_without_receipt_fails_and_v3_still_judges_the_log(tmp_path: Path) -> None:
    run = make_scored_run(tmp_path)
    run.layout.receipt.unlink()
    lines = run.layout.attempts.read_text(encoding="utf-8").splitlines(keepends=True)
    run.layout.attempts.write_text("".join(lines[1:]), encoding="utf-8")
    report = verify_run(run.run_dir, write=False)
    assert report.failed_ids == ("V3", "V4")
    v3 = " ".join(next(check for check in report.results if check.id == "V3").findings)
    assert "receipt.json is missing" in v3
    assert "1 attempt(s) missing: steady/default/alpha-doc-0#0" in v3


def test_long_lists_of_offenders_are_summarized() -> None:
    text = summarize("thing(s) wrong", [f"item{n}" for n in range(8)])
    assert text == "8 thing(s) wrong: item0, item1, item2, item3, item4, and 3 more"
