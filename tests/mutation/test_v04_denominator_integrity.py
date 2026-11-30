"""Mutation tests for V4: each one breaks a healthy run and expects V4 to fire.

V4: "Denominator integrity: recomputing aggregates from attempts.jsonl plus
scores reproduces the report, failures included."
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from support.pipeline import Json, ScoredRun, edit_json, edit_jsonl, is_attempt, make_scored_run


@pytest.fixture
def run(tmp_path: Path) -> ScoredRun:
    healthy = make_scored_run(tmp_path)
    assert healthy.verify().failed == ()
    return healthy


def findings(run: ScoredRun) -> str:
    result = run.verify()
    assert "V4" in result.failed_ids, f"V4 did not fire; failed: {result.failed_ids}"
    return " ".join(next(check for check in result.results if check.id == "V4").findings)


def shaky(report: Json) -> Json:
    return next(engine for engine in report["engines"] if engine["adapter"] == "shaky")


# ---------------------------------------------------------------------------
# The report misstates the aggregates
# ---------------------------------------------------------------------------


def test_a_mean_computed_over_successful_attempts_only_is_caught(run: ScoredRun) -> None:
    """The dropped-failure report: same scores, smaller denominator."""

    def exclude_failures(report: Json) -> None:
        group = shaky(report)["overall"]
        ok = group["n_attempts"] - group["n_failed"]
        group["metrics"]["text_f1"]["mean"] *= group["n_attempts"] / ok
        group["metrics"]["text_f1"]["n_docs"] = ok

    edit_json(run.layout.report_json, exclude_failures)
    text = findings(run)
    assert "recomputation does not reproduce" in text
    assert "text_f1 averaged over 2 documents, recomputed 6" in text


def test_a_nudged_mean_is_caught(run: ScoredRun) -> None:
    def nudge(report: Json) -> None:
        metric = shaky(report)["overall"]["metrics"]["text_f1"]
        metric["mean"] = math.nextafter(metric["mean"], 1.0)

    edit_json(run.layout.report_json, nudge)
    assert "text_f1 mean" in findings(run)


def test_an_understated_failure_count_is_caught(run: ScoredRun) -> None:
    def hide(report: Json) -> None:
        group = shaky(report)["overall"]
        group["n_failed"] -= 1
        group["failure_rate"] = group["n_failed"] / group["n_attempts"]

    edit_json(run.layout.report_json, hide)
    assert "n_failed 3, recomputed 4" in findings(run)


def test_an_understated_failure_rate_is_caught(run: ScoredRun) -> None:
    edit_json(
        run.layout.report_json, lambda report: shaky(report)["overall"].update(failure_rate=0.0)
    )
    assert "failure rate" in findings(run)


def test_a_shrunken_denominator_is_caught(run: ScoredRun) -> None:
    def shrink(report: Json) -> None:
        group = shaky(report)["overall"]
        group["n_attempts"] = group["n_attempts"] - group["n_failed"]
        group["n_docs"] = group["n_attempts"]
        group["n_failed"] = 0
        group["failure_rate"] = 0.0

    edit_json(run.layout.report_json, shrink)
    assert "n_attempts 2, recomputed 6" in findings(run)


def test_relabelled_failure_statuses_are_caught(run: ScoredRun) -> None:
    def relabel(report: Json) -> None:
        counts = shaky(report)["overall"]["status_counts"]
        counts["error"] += counts["timeout"]
        counts["timeout"] = 0

    edit_json(run.layout.report_json, relabel)
    assert "status counts differ" in findings(run)


def test_a_category_dropped_from_the_report_is_caught(run: ScoredRun) -> None:
    edit_json(
        run.layout.report_json, lambda report: shaky(report)["by_category"].pop("tables-simple")
    )
    assert "tables-simple" in findings(run)


def test_a_misstated_category_mean_is_caught(run: ScoredRun) -> None:
    def polish(report: Json) -> None:
        shaky(report)["by_category"]["tables-simple"]["metrics"]["text_f1"]["mean"] = 0.5

    edit_json(run.layout.report_json, polish)
    assert "shaky/default tables-simple: text_f1 mean" in findings(run)


def test_an_engine_dropped_from_the_report_is_caught(run: ScoredRun) -> None:
    edit_json(
        run.layout.report_json,
        lambda report: report.update(
            engines=[engine for engine in report["engines"] if engine["adapter"] != "shaky"]
        ),
    )
    assert "does not list exactly the engines" in findings(run)


def test_a_missing_report_is_caught(run: ScoredRun) -> None:
    run.layout.report_json.unlink()
    assert "report.json is missing" in findings(run)


# ---------------------------------------------------------------------------
# The scores do not follow from the stored outputs
# ---------------------------------------------------------------------------


def test_a_failed_attempt_given_a_score_is_caught(run: ScoredRun) -> None:
    """A failure that 'scores' something. The score record itself is invalid."""

    def credit(records: list[Json]) -> list[Json]:
        target = next(r for r in records if is_attempt(r, "shaky", "beta-doc-0"))
        target["metrics"]["text_f1"]["value"] = 0.9
        return records

    edit_jsonl(run.layout.scores, credit)
    assert "non-zero text_f1 score" in findings(run)


def test_an_inflated_score_is_caught(run: ScoredRun) -> None:
    def inflate(records: list[Json]) -> list[Json]:
        target = next(r for r in records if is_attempt(r, "shaky", "alpha-doc-1"))
        target["metrics"]["text_f1"].update(value=1.0, precision=1.0, recall=1.0)
        return records

    edit_jsonl(run.layout.scores, inflate)
    assert "differing from a fresh scoring" in findings(run)


def test_an_inflated_score_with_a_consistent_report_is_still_caught(run: ScoredRun) -> None:
    """Regenerating the report from doctored scores does not launder them."""

    def inflate(records: list[Json]) -> list[Json]:
        target = next(r for r in records if is_attempt(r, "shaky", "alpha-doc-1"))
        target["metrics"]["text_f1"].update(value=1.0, precision=1.0, recall=1.0)
        return records

    edit_jsonl(run.layout.scores, inflate)
    run.rereport()
    assert "differing from a fresh scoring" in findings(run)


def test_a_failure_turned_not_applicable_is_caught(run: ScoredRun) -> None:
    """Marking a metric as not applicable would take the document out of the mean."""

    def excuse(records: list[Json]) -> list[Json]:
        target = next(r for r in records if is_attempt(r, "shaky", "beta-doc-1"))
        target["metrics"]["text_f1"]["value"] = None
        return records

    edit_jsonl(run.layout.scores, excuse)
    assert "differing from a fresh scoring" in findings(run)


def test_a_dropped_score_record_is_caught(run: ScoredRun) -> None:
    edit_jsonl(
        run.layout.scores,
        lambda records: [r for r in records if not is_attempt(r, "shaky", "beta-doc-2")],
    )
    assert "without a score record: shaky/default/beta-doc-2#0" in findings(run)


def test_a_duplicated_score_record_is_caught(run: ScoredRun) -> None:
    edit_jsonl(run.layout.scores, lambda records: [*records, dict(records[0])])
    assert "more than one score record" in findings(run)


def test_a_score_record_for_a_phantom_attempt_is_caught(run: ScoredRun) -> None:
    edit_jsonl(run.layout.scores, lambda records: [*records, {**records[0], "doc_id": "ghost"}])
    assert "matching no attempt" in findings(run)


def test_missing_scores_are_caught(run: ScoredRun) -> None:
    run.layout.scores.unlink()
    assert "scores.jsonl is missing" in findings(run)


# ---------------------------------------------------------------------------
# The stored outputs are not what the attempts produced
# ---------------------------------------------------------------------------


def _result_file(run: ScoredRun, engine: str, doc_id: str) -> Path:
    return run.layout.outputs / engine / "default" / doc_id / "rep-0" / "result.json"


def test_an_edited_output_is_caught(run: ScoredRun) -> None:
    path = _result_file(run, "shaky", "alpha-doc-1")
    result = json.loads(path.read_text(encoding="utf-8"))
    result["output"]["content"] += "\nSecond paragraph of alpha-doc-1.\n"
    path.write_text(json.dumps(result), encoding="utf-8")
    assert "does not match the hash in its attempt record" in findings(run)


def test_an_output_swapped_in_from_another_engine_is_caught(run: ScoredRun) -> None:
    good = _result_file(run, "steady", "alpha-doc-1").read_bytes()
    _result_file(run, "shaky", "alpha-doc-1").write_bytes(good)
    assert "does not match the hash in its attempt record" in findings(run)


def test_a_deleted_output_is_caught(run: ScoredRun) -> None:
    _result_file(run, "steady", "beta-doc-0").unlink()
    assert "stored output" in findings(run)


def test_a_failure_rewritten_as_success_without_an_output_is_caught(run: ScoredRun) -> None:
    """Flipping a status in the attempt log needs an output that hashes right."""

    def flip(records: list[Json]) -> list[Json]:
        target = next(r for r in records if is_attempt(r, "shaky", "beta-doc-0"))
        target["status"] = "ok"
        target["output_sha256"] = "0" * 64
        return records

    edit_jsonl(run.layout.attempts, flip)
    assert "V4" in run.verify().failed_ids


# ---------------------------------------------------------------------------
# The ground truth or the pins moved
# ---------------------------------------------------------------------------


def test_edited_ground_truth_is_caught(run: ScoredRun) -> None:
    entry = run.env.corpus.manifest.documents[0]
    path = run.env.corpus.gt_path(entry)
    path.write_text(path.read_text(encoding="utf-8").replace("Title", "Titel"), encoding="utf-8")
    assert "does not match its manifest hash" in findings(run)


def test_a_scorer_version_that_differs_from_the_receipt_is_caught(run: ScoredRun) -> None:
    edit_json(
        run.layout.receipt,
        lambda receipt: receipt["scoring"]["scorer_versions"].update(text_f1="0.0.1"),
    )
    assert "cannot be reproduced" in findings(run)


def test_an_unscored_run_is_caught(run: ScoredRun) -> None:
    edit_json(run.layout.receipt, lambda receipt: receipt.update(scoring=None))
    assert "not scored" in findings(run)
