"""The verify runner: results, exit behaviour and robustness on broken directories."""

from __future__ import annotations

from pathlib import Path

import pytest

import docularity
from docularity.verify import checks
from docularity.verify.checks import Check, Outcome, all_checks
from docularity.verify.context import UnavailableError, VerifyContext
from docularity.verify.model import VerifyReport, summarize
from docularity.verify.run import CRASH_PREFIX, render_text, run_check, verify_run
from support.fake_runtime import FakeRuntime, ok_by_doc
from support.pipeline import make_scored_run


def test_checks_are_v1_to_v12_in_spec_order() -> None:
    assert [check.id for check in all_checks()] == [f"V{n}" for n in range(1, 13)]
    assert len({check.title for check in all_checks()}) == 12


#: The two checks whose healthy state a run built by :mod:`support.factories` reaches.
#: Tests of the runner itself use them alone, so that they say nothing about the
#: other checks, each of which has its own tests.
TWO_CHECKS = (
    ("V3", "Attempt completeness", "v03_attempts"),
    ("V4", "Denominator integrity", "v04_denominators"),
)


@pytest.fixture
def two_checks(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(checks, "_CHECKS", TWO_CHECKS)


@pytest.mark.usefixtures("two_checks")
def test_results_are_written_to_the_run_directory(tmp_path: Path) -> None:
    run = make_scored_run(tmp_path)
    report = verify_run(run.run_dir)
    stored = VerifyReport.model_validate_json(run.layout.verify_json.read_bytes())
    assert stored == report
    assert report.run_id is not None
    assert report.passed


def test_text_output_never_presents_an_unimplemented_check_as_a_pass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(checks, "_CHECKS", (*TWO_CHECKS, ("V99", "Not there", "v99_missing")))
    run = make_scored_run(tmp_path)
    report = verify_run(run.run_dir, write=False)
    text = render_text(report)
    assert "V3   PASS" in text
    assert "V4   PASS" in text
    assert "V99  NOT IMPLEMENTED" in text
    assert "2 of 3 checks ran, none failed" in text
    assert "these are NOT passes" in text
    assert report.passed, "passed means: no implemented check failed"
    assert [result.id for result in report.not_implemented] == ["V99"]


@pytest.mark.usefixtures("two_checks")
def test_a_failing_check_is_named_in_the_summary(tmp_path: Path) -> None:
    run = make_scored_run(tmp_path)
    run.layout.attempts.write_text("", encoding="utf-8")
    report = verify_run(run.run_dir, write=False)
    assert not report.passed
    assert "V3" in report.failed_ids
    assert "verify FAILED: V3" in render_text(report)


def test_a_directory_that_is_not_a_run_fails_every_check_instead_of_crashing(
    tmp_path: Path,
) -> None:
    """Nothing to look at is never a pass: every implemented check fails."""
    report = verify_run(tmp_path, write=False)
    assert report.run_id is None
    implemented = {check.id for check in all_checks() if check.run is not None}
    assert {"V3", "V4"} <= implemented
    assert set(report.failed_ids) == implemented
    assert not (tmp_path / "verify.json").exists()


def test_a_missing_directory_fails_every_check_instead_of_crashing(tmp_path: Path) -> None:
    report = verify_run(tmp_path / "nowhere")
    implemented = {check.id for check in all_checks() if check.run is not None}
    assert set(report.failed_ids) == implemented
    assert not (tmp_path / "nowhere").exists()


def test_a_run_without_receipt_fails_and_v3_still_judges_the_log(tmp_path: Path) -> None:
    run = make_scored_run(tmp_path)
    run.layout.receipt.unlink()
    lines = run.layout.attempts.read_text(encoding="utf-8").splitlines(keepends=True)
    run.layout.attempts.write_text("".join(lines[1:]), encoding="utf-8")
    report = verify_run(run.run_dir, write=False)
    assert [check_id for check_id in report.failed_ids if check_id in ("V3", "V4")] == ["V3", "V4"]
    v3 = " ".join(next(check for check in report.results if check.id == "V3").findings)
    assert "receipt.json is missing" in v3
    assert "1 attempt(s) missing: steady/default/alpha-doc-0#0" in v3


def test_long_lists_of_offenders_are_summarized() -> None:
    text = summarize("thing(s) wrong", [f"item{n}" for n in range(8)])
    assert text == "8 thing(s) wrong: item0, item1, item2, item3, item4, and 3 more"


# ---------------------------------------------------------------------------
# The harness around a run, and checks that break
# ---------------------------------------------------------------------------


def test_a_check_is_not_implemented_exactly_while_its_module_does_not_exist(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(checks, "_CHECKS", (("V3", "Attempt completeness", "v03_attempts"),))
    (implemented,) = checks.all_checks()
    assert implemented.run is not None
    monkeypatch.setattr(checks, "_CHECKS", (("V99", "No such check", "v99_does_not_exist"),))
    (missing,) = checks.all_checks()
    assert missing.run is None


def test_a_check_module_that_fails_to_import_is_a_defect_not_an_unimplemented_check(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    broken = tmp_path / "v98_broken.py"
    broken.write_text("import a_module_that_does_not_exist_anywhere\n", encoding="utf-8")
    monkeypatch.setattr(checks, "__path__", [*checks.__path__, str(tmp_path)])
    monkeypatch.setattr(checks, "_CHECKS", (("V98", "Broken", "v98_broken"),))
    with pytest.raises(ModuleNotFoundError, match="a_module_that_does_not_exist_anywhere"):
        checks.all_checks()


def _crashing(_context: VerifyContext) -> Outcome:
    raise RuntimeError("secret detail that must not be echoed")


def test_a_check_that_breaks_propagates_by_default(tmp_path: Path) -> None:
    context = VerifyContext(run_dir=tmp_path)
    with pytest.raises(RuntimeError):
        run_check(Check("V0", "Crashes", _crashing), context)


def test_a_contained_crash_is_a_failure_that_cannot_be_taken_for_a_finding(tmp_path: Path) -> None:
    context = VerifyContext(run_dir=tmp_path)
    result = run_check(Check("V0", "Crashes", _crashing), context, contain_crashes=True)
    assert result.status == "fail"
    (finding,) = result.findings
    assert finding.startswith(CRASH_PREFIX)
    assert "RuntimeError" in finding
    assert "secret detail" not in finding


def test_the_harness_locations_default_to_the_checkout(tmp_path: Path) -> None:
    context = VerifyContext(run_dir=tmp_path, repo=tmp_path / "checkout")
    assert context.adapters() == tmp_path / "checkout" / "adapters"
    assert context.scorer_fixtures() == tmp_path / "checkout" / "tests" / "fixtures" / "scorers"
    assert context.core() == Path(docularity.__file__).resolve().parent


def test_explicit_harness_locations_win(tmp_path: Path) -> None:
    context = VerifyContext(
        run_dir=tmp_path,
        repo=tmp_path / "checkout",
        adapters_dir=tmp_path / "a",
        fixtures_dir=tmp_path / "f",
        core_dir=tmp_path / "c",
    )
    assert context.adapters() == tmp_path / "a"
    assert context.scorer_fixtures() == tmp_path / "f"
    assert context.core() == tmp_path / "c"


def test_without_a_checkout_the_harness_locations_are_unavailable(tmp_path: Path) -> None:
    context = VerifyContext(run_dir=tmp_path)
    with pytest.raises(UnavailableError, match="does not run from a checkout"):
        context.adapters()
    with pytest.raises(UnavailableError, match="does not run from a checkout"):
        context.scorer_fixtures()
    with pytest.raises(UnavailableError, match="no container runtime"):
        context.container_runtime()


def test_a_given_runtime_is_handed_to_the_checks(tmp_path: Path) -> None:
    runtime = FakeRuntime(ok_by_doc)
    assert VerifyContext(run_dir=tmp_path, runtime=runtime).container_runtime() is runtime
