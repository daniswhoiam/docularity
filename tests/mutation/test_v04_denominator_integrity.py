"""Mutation tests for V4: each one breaks a healthy run and expects V4 to fire.

V4: "Denominator integrity: recomputing aggregates from attempts.jsonl plus
scores reproduces the report, failures included."
"""

from __future__ import annotations

import json
import math
import tracemalloc
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path

import pytest

from docularity.adapters.runtime import ContainerRequest
from docularity.baselines import Bound
from docularity.canonical import pretty_json
from docularity.corpus.tree import DocTree
from docularity.jsonl import write_records
from docularity.report import build as report_build
from docularity.report.build import report_run
from docularity.report.model import Report
from docularity.runner.context import load_run
from docularity.runner.layout import RunLayout
from docularity.scoring import aggregate as aggregate_module
from docularity.scoring import bootstrap
from docularity.scoring.aggregate import (
    DocRef,
    EngineAggregate,
    EngineKey,
    GroupAggregate,
    MetricAggregate,
)
from docularity.scoring.bootstrap import Interval, PairedDifference
from docularity.scoring.oracle import ORACLE_ROW
from docularity.scoring.records import MetricScore, ScoreRecord, read_scores
from docularity.scoring.reference_markdown import render_reference_markdown
from docularity.scoring.run import score_run
from docularity.verify import checks
from docularity.verify.checks import v04_denominators as v04
from docularity.verify.context import VerifyContext
from support.checkouts import make_checkout, needs_git
from support.directions import DISTANCE, register
from support.factories import make_run_env
from support.fake_runtime import FakeBehavior, FakeRuntime, doc_of, engine_of, ok_markdown, timeout
from support.generated_run import make_paired_run
from support.pipeline import (
    ALL_METRICS,
    WITH_BASELINES,
    Json,
    ScoredRun,
    assert_passes,
    baseline_behavior,
    edit_attempt,
    edit_json,
    edit_jsonl,
    is_attempt,
    make_scored_run,
    one_repetition_fails,
    read_jsonl,
    rewrite_run_spec,
    structured_baseline_behavior,
    unscorable_behavior,
)
from support.tables import document, paragraph, table
from support.templates import Template, alone


@pytest.fixture(autouse=True)
def v3_and_v4_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    """verify runs V3 and V4 alone, found through the registry as always.

    The two are tested together because each reports what the other also
    notices from its side. The other checks have tests of their own; here they
    would only cost time and make these tests depend on code they do not test.
    """
    monkeypatch.setattr(
        checks,
        "_CHECKS",
        (
            ("V3", "Attempt completeness", "v03_attempts"),
            ("V4", "Denominator integrity", "v04_denominators"),
        ),
    )


@pytest.fixture(scope="session")
def template(tmp_path_factory: pytest.TempPathFactory) -> Template:
    healthy = make_scored_run(tmp_path_factory.mktemp("v04"))
    with alone("V3", "V4"):
        assert_passes(healthy.verify(), "V3", "V4")
    return Template.of(healthy)


@pytest.fixture
def run(template: Template, tmp_path: Path) -> Iterator[ScoredRun]:
    yield from template.lend(tmp_path)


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


def test_an_overstated_document_count_of_a_group_is_caught(run: ScoredRun) -> None:
    """Only n_docs changes, so no other comparison can stand in for this one."""
    edit_json(run.layout.report_json, lambda report: shaky(report)["overall"].update(n_docs=600))
    assert "shaky/default overall: n_docs 600, recomputed 6" in findings(run)


def test_a_misstated_document_count_of_a_category_is_caught(run: ScoredRun) -> None:
    edit_json(
        run.layout.report_json,
        lambda report: shaky(report)["by_category"]["prose"].update(n_docs=1),
    )
    assert "shaky/default prose: n_docs 1, recomputed 3" in findings(run)


def test_a_misstated_corpus_size_is_caught(run: ScoredRun) -> None:
    edit_json(run.layout.report_json, lambda report: report["corpus"].update(n_documents=200))
    assert "the report counts 200 documents, the manifest has 6" in findings(run)


@pytest.mark.parametrize("metrics", [["text_f1", "heading_f1"], []])
def test_a_misstated_metric_list_is_caught(run: ScoredRun, metrics: list[str]) -> None:
    """An emptied list would hide every metric column of report.md."""
    edit_json(run.layout.report_json, lambda report: report.update(metrics=metrics))
    assert "does not list exactly the metrics" in findings(run)


# ---------------------------------------------------------------------------
# The report misstates what its numbers mean
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("field", "value", "expected"),
    [
        ("run_id", "20000101T000000Z-deadbeef", "run_id '20000101T000000Z-deadbeef'"),
        ("spec_version", "9", "spec_version '9'"),
        ("policy_version", "9.9", "policy_version '9.9'"),
        ("repetitions", 5, "repetitions 5"),
        ("timeout_s", 5.0, "timeout_s 5.0"),
    ],
)
def test_a_misstated_run_parameter_is_caught(
    run: ScoredRun, field: str, value: object, expected: str
) -> None:
    edit_json(run.layout.report_json, lambda report: report.update({field: value}))
    assert f"report.json says {expected}" in findings(run)


def test_misstated_repetitions_are_caught_in_a_run_with_several(tmp_path: Path) -> None:
    run = make_scored_run(tmp_path, repetitions=2)
    assert_passes(run.verify(), "V3", "V4")
    edit_json(run.layout.report_json, lambda report: report.update(repetitions=5))
    assert "report.json says repetitions 5, the run has 2" in findings(run)


def _other_manifest(corpus: Json) -> None:
    corpus["manifest_sha256"] = "0" * 64


def _inflated_category(corpus: Json) -> None:
    corpus["categories"]["prose"] = 25


def _dropped_category(corpus: Json) -> None:
    del corpus["categories"]["tables-simple"]


def _second_producer(corpus: Json) -> None:
    corpus["producers"] = {"test-factory": 3, "another-producer": 3}


@pytest.mark.parametrize(
    ("edit", "expected"),
    [
        (_other_manifest, "corpus.manifest_sha256"),
        (_inflated_category, "corpus.categories"),
        (_dropped_category, "corpus.categories"),
        (_second_producer, "corpus.producers"),
    ],
    ids=["manifest-hash", "category-count", "category-dropped", "second-producer"],
)
def test_a_misstated_corpus_summary_is_caught(
    run: ScoredRun, edit: Callable[[Json], None], expected: str
) -> None:
    edit_json(run.layout.report_json, lambda report: edit(report["corpus"]))
    assert f"report.json says {expected}" in findings(run)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("engine", "another-engine"),
        ("engine_version", "2.0-fixed"),
        ("license", "Proprietary"),
        ("nondeterministic", True),
        ("image_digest", "sha256:" + "1" * 64),
    ],
)
def test_a_misstated_engine_identity_is_caught(run: ScoredRun, field: str, value: object) -> None:
    edit_json(run.layout.report_json, lambda report: shaky(report).update({field: value}))
    assert f"shaky/default: report.json says {field} {value!r}" in findings(run)


def _other_host(receipt: Json) -> None:
    receipt["host"]["cpu"] = "An imaginary CPU"


def _other_engine_version(receipt: Json) -> None:
    receipt["engines"][1]["engine_version"] = "2.0-fixed"


def _clean_harness(receipt: Json) -> None:
    receipt["harness"].update(git_sha="0" * 40, dirty=False)


@pytest.mark.parametrize(
    "edit",
    [_other_host, _other_engine_version, _clean_harness],
    ids=["host", "engine-version", "harness"],
)
def test_an_embedded_receipt_that_differs_from_the_receipt_is_caught(
    run: ScoredRun, edit: Callable[[Json], None]
) -> None:
    edit_json(run.layout.report_json, lambda report: edit(report["receipt"]))
    assert "the receipt embedded in report.json differs from receipt.json" in findings(run)


# ---------------------------------------------------------------------------
# Repetitions: a failed repetition stays in its document's mean
# ---------------------------------------------------------------------------


@pytest.fixture
def repeated(tmp_path: Path) -> ScoredRun:
    healthy = make_scored_run(tmp_path, repetitions=2, behavior=one_repetition_fails)
    assert_passes(healthy.verify(), "V3", "V4")
    return healthy


def test_a_failed_repetition_is_averaged_in(repeated: ScoredRun) -> None:
    """The honest report: alpha-doc-1 scores (1 + 0) / 2, the other five documents 1."""
    report = Report.model_validate_json(repeated.layout.report_json.read_bytes())
    overall = next(engine for engine in report.engines if engine.adapter == "shaky").overall
    assert overall.metrics["text_f1"].mean == pytest.approx(11 / 12)
    assert (overall.n_attempts, overall.n_failed) == (12, 1)


def test_a_mean_over_successful_repetitions_only_is_caught(repeated: ScoredRun) -> None:
    def success_only(report: Json) -> None:
        engine = shaky(report)
        engine["overall"]["metrics"]["text_f1"]["mean"] = 1.0
        engine["by_category"]["prose"]["metrics"]["text_f1"]["mean"] = 1.0

    edit_json(repeated.layout.report_json, success_only)
    text = findings(repeated)
    assert "shaky/default overall: text_f1 mean 1.0, recomputed 0.9166666666666666" in text
    assert "shaky/default prose: text_f1 mean 1.0, recomputed 0.8333333333333334" in text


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
    assert "failed attempt has a text_f1 score other than the worst value" in findings(run)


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
# A status in the attempt log is not what happened
#
# Each attack relabels one attempt and then runs the ordinary `score` and
# `report`, so scores and report agree with the doctored log.
# ---------------------------------------------------------------------------


def _relabel_and_launder(run: ScoredRun, engine: str, doc_id: str, **fields: object) -> None:
    edit_attempt(run.layout.attempts, engine, doc_id, **fields)
    run.rescore()
    run.rereport()


@pytest.mark.parametrize("status", ["error", "unsupported"])
def test_a_success_relabelled_as_an_adapter_failure_is_caught(run: ScoredRun, status: str) -> None:
    _relabel_and_launder(run, "steady", "alpha-doc-0", status=status, output_sha256=None)
    assert f"steady/default/alpha-doc-0#0 (attempt log: {status}, result.json: ok)" in findings(run)


def test_a_success_relabelled_as_malformed_with_its_result_deleted_is_caught(
    run: ScoredRun,
) -> None:
    """The deleted file classifies as malformed, but no harness note says why."""
    (run.layout.outputs / "steady" / "default" / "alpha-doc-0" / "rep-0" / "result.json").unlink()
    _relabel_and_launder(run, "steady", "alpha-doc-0", status="malformed", output_sha256=None)
    assert "assigned by the harness without a harness note" in findings(run)


def test_a_success_relabelled_as_a_timeout_is_caught(run: ScoredRun) -> None:
    _relabel_and_launder(
        run, "steady", "alpha-doc-0", status="timeout", output_sha256=None, exit_code=None
    )
    text = findings(run)
    assert "assigned by the harness without a harness note" in text
    assert "steady/default/alpha-doc-0#0" in text


@pytest.mark.parametrize(
    ("doc_id", "recorded", "relabelled"),
    [
        ("alpha-doc-2", "error", "unsupported"),
        ("beta-doc-2", "unsupported", "error"),
        ("beta-doc-1", "malformed", "error"),
        ("beta-doc-0", "timeout", "error"),
    ],
)
def test_a_failure_relabelled_as_another_failure_is_caught(
    run: ScoredRun, doc_id: str, recorded: str, relabelled: str
) -> None:
    def relabel(records: list[Json]) -> list[Json]:
        target = next(r for r in records if is_attempt(r, "shaky", doc_id))
        assert target["status"] == recorded, "the fixture changed"
        target["status"] = relabelled
        return records

    edit_jsonl(run.layout.attempts, relabel)
    run.rescore()
    run.rereport()
    assert f"shaky/default/{doc_id}#0" in findings(run)


def test_a_forged_evidence_record_cannot_vouch_for_a_relabelled_timeout(run: ScoredRun) -> None:
    """A second evidence record with a harness note, ahead of the real one, confirms nothing."""
    _relabel_and_launder(
        run, "steady", "alpha-doc-0", status="timeout", output_sha256=None, exit_code=None
    )

    def forge(records: list[Json]) -> list[Json]:
        real = next(r for r in records if is_attempt(r, "steady", "alpha-doc-0"))
        return [{**real, "harness_note": "killed"}, *records]

    edit_jsonl(run.layout.evidence, forge)
    assert (
        "1 attempt(s) whose status cannot be confirmed: not exactly one evidence record: "
        "steady/default/alpha-doc-0#0"
    ) in findings(run)


def test_an_attempt_without_evidence_is_unconfirmed(run: ScoredRun) -> None:
    edit_jsonl(
        run.layout.evidence,
        lambda records: [r for r in records if not is_attempt(r, "shaky", "alpha-doc-2")],
    )
    assert (
        "1 attempt(s) whose status cannot be confirmed: not exactly one evidence record: "
        "shaky/default/alpha-doc-2#0"
    ) in findings(run)


def test_a_harness_note_removed_from_the_evidence_is_caught(run: ScoredRun) -> None:
    edit_attempt(run.layout.evidence, "shaky", "beta-doc-0", harness_note=None)
    assert "assigned by the harness without a harness note" in findings(run)


def test_a_harness_note_added_to_an_adapter_outcome_is_caught(run: ScoredRun) -> None:
    edit_attempt(run.layout.evidence, "shaky", "alpha-doc-2", harness_note="killed")
    assert "reported by the adapter but with a harness note" in findings(run)


def test_a_missing_evidence_log_is_caught(run: ScoredRun) -> None:
    run.layout.evidence.unlink()
    assert "evidence.jsonl is missing" in findings(run)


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


def test_a_re_pinned_repetition_count_is_caught_before_recomputing(run: ScoredRun) -> None:
    """With the receipt forged to match the spec, V4's own count is what stops it."""
    rewrite_run_spec(run, lambda spec: spec.replace("repetitions: 1", "repetitions: 2"))
    assert "the attempt log holds 12 attempt records, the run calls for 24" in findings(run)


def test_a_re_pinned_huge_repetition_count_costs_no_memory(run: ScoredRun) -> None:
    rewrite_run_spec(run, lambda spec: spec.replace("repetitions: 1", "repetitions: 100000"))
    tracemalloc.start()
    try:
        result = run.verify()
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert "V4" in result.failed_ids
    assert peak < 32 * 1024**2, f"verify peaked at {peak} bytes"


# ---------------------------------------------------------------------------
# An attempt record is a function of its evidence and its stored result
#
# The harness's own measurements are in the evidence (ADR 0004, rule 11), so
# every field of an attempt record can be recomputed.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("doc_id", "recorded", "relabelled"),
    [("beta-doc-0", "timeout", "malformed"), ("beta-doc-1", "malformed", "timeout")],
)
def test_a_harness_failure_relabelled_as_the_other_harness_failure_is_caught(
    run: ScoredRun, doc_id: str, recorded: str, relabelled: str
) -> None:
    """Both carry a harness note and both score 0, so only the whole record tells them apart."""

    def relabel(records: list[Json]) -> list[Json]:
        target = next(r for r in records if is_attempt(r, "shaky", doc_id))
        assert target["status"] == recorded, "the fixture changed"
        target["status"] = relabelled
        return records

    edit_jsonl(run.layout.attempts, relabel)
    run.rescore()
    run.rereport()
    text = findings(run)
    assert "do not follow from their evidence and stored result" in text
    assert f"shaky/default/{doc_id}#0 (status)" in text


def test_a_success_relabelled_as_a_timeout_with_a_forged_note_is_caught(run: ScoredRun) -> None:
    """The note is forged, but the evidence still says the container was not killed."""
    _relabel_and_launder(
        run, "steady", "alpha-doc-0", status="timeout", output_sha256=None, exit_code=None
    )
    edit_attempt(run.layout.evidence, "steady", "alpha-doc-0", harness_note="timed out")
    text = findings(run)
    assert "do not follow from their evidence and stored result" in text
    assert "steady/default/alpha-doc-0#0 (status, output_sha256, exit_code)" in text


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("wall_ms", 1.0),
        ("exit_code", 3),
        ("stderr_tail", "nothing to see"),
        ("started_at", "2020-01-01T00:00:00Z"),
        ("finished_at", "2020-01-01T00:00:01Z"),
    ],
)
def test_a_measurement_changed_in_the_attempt_log_is_caught(
    run: ScoredRun, field: str, value: object
) -> None:
    """SPEC 3.3: "The harness's own measurement is authoritative"."""
    edit_attempt(run.layout.attempts, "steady", "alpha-doc-0", **{field: value})
    assert f"steady/default/alpha-doc-0#0 ({field})" in findings(run)


def test_a_measurement_changed_in_the_evidence_is_caught(run: ScoredRun) -> None:
    edit_attempt(run.layout.evidence, "steady", "alpha-doc-0", wall_ms=0.5)
    assert "steady/default/alpha-doc-0#0 (wall_ms)" in findings(run)


# ---------------------------------------------------------------------------
# Confidence intervals, pairwise differences and baseline rows
# ---------------------------------------------------------------------------


def test_a_narrowed_interval_is_caught(run: ScoredRun) -> None:
    """An interval made to look more certain than the scores allow."""

    def narrow(report: Json) -> None:
        interval = shaky(report)["overall"]["metrics"]["text_f1"]["interval"]
        assert interval["low"] < interval["high"]
        interval["low"] = interval["high"] = (interval["low"] + interval["high"]) / 2

    edit_json(run.layout.report_json, narrow)
    assert "shaky/default overall: text_f1 interval" in findings(run)


def test_a_nudged_interval_bound_of_a_category_is_caught(run: ScoredRun) -> None:
    def nudge(report: Json) -> None:
        interval = shaky(report)["by_category"]["prose"]["metrics"]["text_f1"]["interval"]
        interval["high"] = math.nextafter(interval["high"], 0.0)

    edit_json(run.layout.report_json, nudge)
    assert "shaky/default prose: text_f1 interval" in findings(run)


def test_a_removed_interval_is_caught(run: ScoredRun) -> None:
    edit_json(
        run.layout.report_json,
        lambda report: shaky(report)["overall"]["metrics"]["text_f1"].update(interval=None),
    )
    assert "text_f1 interval none, recomputed" in findings(run)


def test_a_flattered_pairwise_difference_is_caught(run: ScoredRun) -> None:
    def flatter(report: Json) -> None:
        difference = report["pairwise"][0]["metrics"]["text_f1"]["difference"]
        difference["mean"] = 0.0
        difference["interval"] = {"low": -0.5, "high": 0.5}

    edit_json(run.layout.report_json, flatter)
    assert "steady/default - shaky/default: text_f1 difference" in findings(run)


def test_a_nudged_pairwise_interval_is_caught(run: ScoredRun) -> None:
    def nudge(report: Json) -> None:
        interval = report["pairwise"][0]["metrics"]["text_f1"]["difference"]["interval"]
        interval["low"] = math.nextafter(interval["low"], -1.0)

    edit_json(run.layout.report_json, nudge)
    assert "steady/default - shaky/default: text_f1 difference" in findings(run)


def test_a_dropped_pair_is_caught(run: ScoredRun) -> None:
    edit_json(run.layout.report_json, lambda report: report.update(pairwise=[]))
    assert "pairwise table does not list exactly the pairs of the run spec" in findings(run)


def test_a_pair_listed_the_other_way_round_is_caught(run: ScoredRun) -> None:
    def swap(report: Json) -> None:
        pair = report["pairwise"][0]
        pair["engine"], pair["other_engine"] = pair["other_engine"], pair["engine"]

    edit_json(run.layout.report_json, swap)
    assert "pairwise table does not list exactly the pairs of the run spec" in findings(run)


def test_a_misstated_number_of_compared_documents_is_caught(run: ScoredRun) -> None:
    edit_json(
        run.layout.report_json,
        lambda report: report["pairwise"][0]["metrics"]["text_f1"].update(n_docs=2),
    )
    assert "text_f1 compared over 2 documents, recomputed 6" in findings(run)


@pytest.fixture(scope="session")
def paired_template(tmp_path_factory: pytest.TempPathFactory) -> Template:
    """A run whose every tree is rendered by both producers (decision D4, question Q120)."""
    healthy = make_paired_run(tmp_path_factory.mktemp("v04-paired") / "work", size=4)
    with alone("V3", "V4"):
        assert_passes(healthy.verify(), "V3", "V4")
    return Template.of(healthy)


@pytest.fixture
def paired(paired_template: Template, tmp_path: Path) -> Iterator[ScoredRun]:
    yield from paired_template.lend(tmp_path / "work")


def test_a_report_computed_with_documents_as_the_unit_is_caught(
    paired: ScoredRun, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Decision D4 and question Q120: V4 resamples trees, so a report whose intervals draw the
    two renderings of a tree apart (documents as the unit, bootstrap version 1's way) differs
    from the recomputation, although every mean and count in it is right."""

    def by_documents(values: Sequence[float], trees: Sequence[str] | None = None) -> Interval:
        del trees
        return bootstrap.mean_interval(values)

    def paired_by_documents(
        a: Sequence[float], b: Sequence[float], trees: Sequence[str] | None = None
    ) -> PairedDifference:
        del trees
        return bootstrap.paired_difference(a, b)

    with monkeypatch.context() as patch:
        patch.setattr(aggregate_module, "mean_interval", by_documents)
        patch.setattr(aggregate_module, "paired_difference", paired_by_documents)
        paired.rereport()
    text = findings(paired)
    assert "shaky/default overall: text_f1 interval" in text
    assert "steady/default - shaky/default: text_f1 difference" in text
    assert " mean " not in text  # the means are the same either way


def test_a_misdescribed_bootstrap_is_caught(run: ScoredRun) -> None:
    edit_json(run.layout.report_json, lambda report: report["bootstrap"].update(resamples=100))
    assert "the report describes its intervals as" in findings(run)


def test_scores_made_with_other_component_versions_are_caught(run: ScoredRun) -> None:
    """The bootstrap and the projections are versioned like the scorers."""

    def older(receipt: Json) -> None:
        receipt["scoring"]["component_versions"]["bootstrap"] = "0"

    edit_json(run.layout.receipt, older)
    run.rereport()
    assert "component versions" in findings(run)


@pytest.fixture
def with_baselines(tmp_path: Path) -> ScoredRun:
    healthy = make_scored_run(
        tmp_path, engines=WITH_BASELINES, behavior=baseline_behavior, metrics=ALL_METRICS
    )
    assert_passes(healthy.verify(), "V3", "V4")
    return healthy


def raw_text_row(report: Json) -> Json:
    return next(row for row in report["baselines"] if row["adapter"] == "raw-text")


def heading_check(report: Json) -> Json:
    return next(
        check for check in raw_text_row(report)["checks"] if check["metric"] == "heading_f1"
    )


def test_a_baseline_verdict_turned_to_yes_is_caught(tmp_path: Path) -> None:
    """The scorers are suspect, and the report says they are fine."""
    broken = make_scored_run(
        tmp_path,
        engines=WITH_BASELINES,
        behavior=structured_baseline_behavior,
        metrics=ALL_METRICS,
    )
    assert_passes(broken.verify(), "V3", "V4")
    edit_json(broken.layout.report_json, lambda report: heading_check(report).update(within=True))
    assert "raw-text/default: the report's baseline row differs" in findings(broken)


def test_a_loosened_baseline_bound_is_caught(with_baselines: ScoredRun) -> None:
    edit_json(
        with_baselines.layout.report_json, lambda report: heading_check(report).update(limit=1.0)
    )
    assert "raw-text/default: the report's baseline row differs" in findings(with_baselines)


def test_a_misstated_baseline_score_is_caught(with_baselines: ScoredRun) -> None:
    def polish(report: Json) -> None:
        check = next(c for c in raw_text_row(report)["checks"] if c["metric"] == "text_f1")
        check["observed"] = 0.95

    edit_json(with_baselines.layout.report_json, polish)
    assert "raw-text/default: the report's baseline row differs" in findings(with_baselines)


def test_a_dropped_baseline_bound_is_caught(with_baselines: ScoredRun) -> None:
    edit_json(
        with_baselines.layout.report_json,
        lambda report: raw_text_row(report).update(checks=raw_text_row(report)["checks"][:1]),
    )
    assert "raw-text/default: the report's baseline row differs" in findings(with_baselines)


def test_a_dropped_baseline_row_is_caught(with_baselines: ScoredRun) -> None:
    edit_json(with_baselines.layout.report_json, lambda report: report.update(baselines=[]))
    assert "baseline rows do not list exactly the baselines of the run spec" in findings(
        with_baselines
    )


# ---------------------------------------------------------------------------
# The form of report.json: one report for every reader
# ---------------------------------------------------------------------------

FORM = "report.json is not written the way the report step writes it"


def broken_baseline_run(root: Path) -> ScoredRun:
    """A run whose raw-text baseline writes headings: its heading_f1 verdict is false."""
    broken = make_scored_run(
        root, engines=WITH_BASELINES, behavior=structured_baseline_behavior, metrics=ALL_METRICS
    )
    assert_passes(broken.verify(), "V3", "V4")
    return broken


def edit_report_text(run: ScoredRun, old: str, new: str) -> None:
    """Change the text of report.json in exactly one place, without re-writing the rest."""
    text = run.layout.report_json.read_text(encoding="utf-8")
    assert text.count(old) == 1, f"{old!r} occurs {text.count(old)} times"
    run.layout.report_json.write_text(text.replace(old, new), encoding="utf-8")


def test_a_verdict_written_as_text_is_caught(tmp_path: Path) -> None:
    """The text "false" is false to this harness and true to nearly every other reader."""
    broken = broken_baseline_run(tmp_path)
    edit_report_text(broken, '"within": false', '"within": "false"')
    shown = heading_check(json.loads(broken.layout.report_json.read_text(encoding="utf-8")))
    assert bool(shown["within"]) is True
    assert FORM in findings(broken)


def test_a_number_written_as_text_is_caught(run: ScoredRun) -> None:
    report = json.loads(run.layout.report_json.read_text(encoding="utf-8"))
    rate = shaky(report)["overall"]["failure_rate"]
    # The producer breakdown of a one-producer corpus repeats the overall rate: one of its
    # occurrences written as text is enough.
    text = run.layout.report_json.read_text(encoding="utf-8")
    old = f'"failure_rate": {rate}'
    assert text.count(old) >= 1
    run.layout.report_json.write_text(
        text.replace(old, f'"failure_rate": "{rate}"', 1), encoding="utf-8"
    )
    assert FORM in findings(run)


def test_a_repeated_key_is_caught(run: ScoredRun) -> None:
    """Of two entries with one key, this harness reads the last and some readers the first."""
    edit_report_text(run, '"repetitions": 1', '"repetitions": 7, "repetitions": 1')
    assert FORM in findings(run)


def test_a_report_in_another_layout_is_caught(run: ScoredRun) -> None:
    """The same values, written compactly: nothing else about the report differs."""
    document = json.loads(run.layout.report_json.read_text(encoding="utf-8"))
    run.layout.report_json.write_text(json.dumps(document), encoding="utf-8")
    result = run.verify()
    (v4,) = (check for check in result.results if check.id == "V4")
    assert [finding for finding in v4.findings if FORM not in finding] == []
    assert FORM in " ".join(v4.findings)


def test_an_escape_in_place_of_a_character_is_caught(run: ScoredRun) -> None:
    """The same string, spelled with an escape: equal once parsed, another text in the file."""
    backslash = chr(92)
    edit_report_text(run, '"schema_version": "5"', f'"schema_version": "{backslash}u0035"')
    result = run.verify()
    (v4,) = (check for check in result.results if check.id == "V4")
    assert len(v4.findings) == 1
    assert FORM in v4.findings[0]


LOG_FORM = "holds records that are not written the way the harness writes them"


def edit_log_text(path: Path, old: str, new: str) -> None:
    """Change the text of a log in exactly one place, without re-writing the rest."""
    text = path.read_text(encoding="utf-8")
    assert text.count(old) >= 1, f"{old!r} does not occur"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def test_a_score_written_twice_under_one_key_is_caught(run: ScoredRun) -> None:
    """The last value is the honest one, so every recomputation agrees. A reader that
    takes the first sees full marks for a failed attempt."""
    edit_log_text(run.layout.scores, '"value":0.0', '"value":1.0,"value":0.0')
    text = findings(run)
    assert f"scores.jsonl {LOG_FORM}" in text
    assert "1 line(s)" in text


def test_a_status_under_a_repeated_key_in_the_attempt_log_is_caught(run: ScoredRun) -> None:
    edit_log_text(run.layout.attempts, '"status":"error"', '"status":"ok","status":"error"')
    assert f"attempts.jsonl {LOG_FORM}" in findings(run)


def test_a_number_written_as_text_in_the_evidence_is_caught(run: ScoredRun) -> None:
    edit_log_text(run.layout.evidence, '"repetition":0', '"repetition":"0"')
    assert f"evidence.jsonl {LOG_FORM}" in findings(run)


def test_a_log_in_another_layout_is_caught_and_nothing_else_is_said(run: ScoredRun) -> None:
    """The same records with a space after every comma: nothing about the run differs."""
    path = run.layout.attempts
    records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    path.write_text(
        "".join(
            json.dumps(record, sort_keys=True, ensure_ascii=False) + "\n" for record in records
        ),
        encoding="utf-8",
    )
    result = run.verify()
    (v4,) = (check for check in result.results if check.id == "V4")
    assert len(v4.findings) == 1
    assert f"attempts.jsonl {LOG_FORM} (12 line(s)" in v4.findings[0]


# ---------------------------------------------------------------------------
# unscorable: a scored 0 in every denominator. ADR 0022, decision B4; decision
# D8 of the S1 remainder spec; the change to V4 approved in its section 4
# ("Counts unscorable as a scored 0 in every denominator").
# ---------------------------------------------------------------------------

#: The unscorable attempt of :func:`support.pipeline.unscorable_behavior`.
UNSCORABLE = ("shaky", "alpha-doc-1")


@pytest.fixture
def unscorable_run(tmp_path: Path) -> ScoredRun:
    healthy = make_scored_run(tmp_path, behavior=unscorable_behavior)
    assert_passes(healthy.verify(), "V3", "V4")
    return healthy


def test_an_honest_run_counts_its_unscorable_attempt_as_a_scored_zero(
    unscorable_run: ScoredRun,
) -> None:
    report = Report.model_validate_json(unscorable_run.layout.report_json.read_bytes())
    overall = next(engine for engine in report.engines if engine.adapter == "shaky").overall
    assert (overall.n_attempts, overall.n_failed, overall.n_unscorable) == (6, 1, 1)
    assert (overall.metrics["text_f1"].n_docs, overall.metrics["text_f1"].mean) == (6, 4 / 6)
    attempts = read_jsonl(unscorable_run.layout.attempts)
    scores = read_jsonl(unscorable_run.layout.scores)
    assert [r["status"] for r in attempts if is_attempt(r, *UNSCORABLE)] == ["ok"]
    assert [r["status"] for r in scores if is_attempt(r, *UNSCORABLE)] == ["unscorable"]


def _without_the_unscorable_attempt(report: Json) -> None:
    """The report as a harness writes it that leaves scorer refusals out of its means
    (what Inspect does with scorer errors, ADR 0022 B4): shaky over five documents."""
    engine = shaky(report)
    for group, mean, n_docs in (
        (engine["overall"], 4 / 5, 5),
        (engine["by_category"]["prose"], 1 / 2, 2),
    ):
        group["n_attempts"] = n_docs
        group["n_unscorable"] = 0
        group["unscorable_rate"] = 0.0
        group["failure_rate"] = group["n_failed"] / n_docs
        group["status_counts"]["unscorable"] = 0
        group["metrics"]["text_f1"].update(mean=mean, n_docs=n_docs)


def _drop_from_the_means(run: ScoredRun) -> None:
    edit_json(run.layout.report_json, _without_the_unscorable_attempt)


def _drop_its_score_record(run: ScoredRun) -> None:
    edit_jsonl(
        run.layout.scores, lambda records: [r for r in records if not is_attempt(r, *UNSCORABLE)]
    )
    edit_json(run.layout.report_json, _without_the_unscorable_attempt)


def _drop_every_record_of_it(run: ScoredRun) -> None:
    for path in (run.layout.attempts, run.layout.evidence, run.layout.scores):
        edit_jsonl(path, lambda records: [r for r in records if not is_attempt(r, *UNSCORABLE)])
    edit_json(run.layout.report_json, _without_the_unscorable_attempt)


@pytest.mark.parametrize(
    ("drop", "expected"),
    [
        (_drop_from_the_means, "shaky/default overall: n_attempts 5, recomputed 6"),
        (_drop_its_score_record, "attempt(s) without a score record"),
        (
            _drop_every_record_of_it,
            "the attempt log holds 11 attempt records, the run calls for 12",
        ),
    ],
    ids=["from-the-means", "its-score-record", "every-record-of-it"],
)
def test_a_run_that_drops_an_unscorable_attempt_fails_v4(
    unscorable_run: ScoredRun, drop: Callable[[ScoredRun], None], expected: str
) -> None:
    """The mutation test WP3 asks for: an unscorable attempt left out anywhere fails V4."""
    drop(unscorable_run)
    assert expected in findings(unscorable_run)


def test_a_mean_that_leaves_out_the_unscorable_attempt_is_caught(
    unscorable_run: ScoredRun,
) -> None:
    """Only the mean and its denominator change: the counts cannot stand in for them."""
    edit_json(
        unscorable_run.layout.report_json,
        lambda report: shaky(report)["overall"]["metrics"]["text_f1"].update(mean=0.8, n_docs=5),
    )
    text = findings(unscorable_run)
    assert "shaky/default overall: text_f1 averaged over 5 documents, recomputed 6" in text
    assert "shaky/default overall: text_f1 mean 0.8, recomputed 0.6666666666666666" in text


def test_an_unscorable_attempt_counted_as_a_failure_is_caught(unscorable_run: ScoredRun) -> None:
    """D8: a column of its own. Merging it into the failure rate misstates both rates."""

    def as_failure(report: Json) -> None:
        group = shaky(report)["overall"]
        group["n_failed"] += group["n_unscorable"]
        group["failure_rate"] = group["n_failed"] / group["n_attempts"]
        group["n_unscorable"] = 0
        group["unscorable_rate"] = 0.0

    edit_json(unscorable_run.layout.report_json, as_failure)
    text = findings(unscorable_run)
    assert "shaky/default overall: n_failed 2, recomputed 1" in text
    assert "shaky/default overall: n_unscorable 0, recomputed 1" in text


def test_a_misstated_unscorable_rate_is_caught(unscorable_run: ScoredRun) -> None:
    edit_json(
        unscorable_run.layout.report_json,
        lambda report: shaky(report)["overall"].update(unscorable_rate=0.0),
    )
    assert "unscorable rate 0.0, recomputed 0.16666666666666666" in findings(unscorable_run)


def test_unscorable_counted_as_ok_in_the_status_counts_is_caught(
    unscorable_run: ScoredRun,
) -> None:
    def as_ok(report: Json) -> None:
        counts = shaky(report)["overall"]["status_counts"]
        counts["ok"] += counts["unscorable"]
        counts["unscorable"] = 0

    edit_json(unscorable_run.layout.report_json, as_ok)
    assert "shaky/default overall: status counts differ" in findings(unscorable_run)


def test_an_unscorable_attempt_relabelled_as_a_success_is_caught(
    unscorable_run: ScoredRun,
) -> None:
    """The score record says ok, still at 0, and the report is regenerated to match."""
    edit_jsonl(
        unscorable_run.layout.scores,
        lambda records: [
            {**r, "status": "ok"} if is_attempt(r, *UNSCORABLE) else r for r in records
        ],
    )
    unscorable_run.rereport()
    assert "score record(s) differing from a fresh scoring" in findings(unscorable_run)


@pytest.mark.parametrize(
    "target",
    [("steady", "alpha-doc-0"), ("shaky", "alpha-doc-2")],
    ids=["a-faithful-output", "a-failure"],
)
def test_unscorable_claimed_for_another_attempt_is_caught(
    unscorable_run: ScoredRun, target: tuple[str, str]
) -> None:
    """No engine is charged an unscorable it did not earn, and no failure is relabelled."""

    def claim(records: list[Json]) -> list[Json]:
        for record in records:
            if is_attempt(record, *target):
                record["status"] = "unscorable"
                record["metrics"] = {
                    name: {**score, "value": None if score["value"] is None else 0.0}
                    for name, score in record["metrics"].items()
                }
        return records

    edit_jsonl(unscorable_run.layout.scores, claim)
    assert "score record(s) differing from a fresh scoring" in findings(unscorable_run)


# ---------------------------------------------------------------------------
# The producer groups and the oracle row (question Q121, decided (a) on 2026-12-04)
# ---------------------------------------------------------------------------


def oracle(report: Json) -> Json:
    return report["oracle"]


def as_shown(run: ScoredRun) -> Report:
    return Report.model_validate_json(run.layout.report_json.read_bytes())


def test_two_producers_with_failures_pass_and_the_oracle_row_is_recomputed(
    paired: ScoredRun,
) -> None:
    report = as_shown(paired)
    groups = next(engine for engine in report.engines if engine.adapter == "shaky").by_producer
    assert sorted(groups) == ["libreoffice", "python-docx"]
    assert all(group.n_failed > 0 for group in groups.values())
    assert sorted(report.oracle.by_producer) == ["libreoffice", "python-docx"]
    result = paired.verify()
    v4 = next(check for check in result.results if check.id == "V4")
    assert v4.status == "pass"
    assert "the oracle row from 8 record(s)" in v4.checked


def test_one_producer_with_failures_and_an_unscorable_attempt_passes(
    unscorable_run: ScoredRun,
) -> None:
    groups = as_shown(unscorable_run).engines[1].by_producer
    assert sorted(groups) == ["test-factory"]
    assert (groups["test-factory"].n_failed, groups["test-factory"].n_unscorable) == (1, 1)
    assert sorted(as_shown(unscorable_run).oracle.by_producer) == ["test-factory"]
    assert_passes(unscorable_run.verify(), "V4")


# A defect in the report step's own aggregation. V9 regenerates the report with the same code,
# so only V4, which aggregates on its own, can see it (audit finding 10, part B).

type Aggregate = Callable[
    [Sequence[DocRef], Sequence[EngineKey], int, Sequence[str], Sequence[ScoreRecord]],
    tuple[EngineAggregate, ...],
]


def report_with(run: ScoredRun, monkeypatch: pytest.MonkeyPatch, defective: Aggregate) -> None:
    """Report ``run`` again with the report step's aggregation replaced by ``defective``."""
    with monkeypatch.context() as patch:
        patch.setattr(report_build, "aggregate", defective)
        run.rereport()


def successes_only(group: GroupAggregate) -> GroupAggregate:
    """``group`` as an aggregation that leaves failed attempts out of its means shows it."""
    ok = group.n_attempts - group.n_failed - group.n_unscorable
    scale = group.n_attempts / ok if ok else 1.0
    metrics = {
        name: metric
        if metric.mean is None
        else MetricAggregate(
            mean=min(1.0, metric.mean * scale),
            n_docs=metric.n_docs,
            n_samples=metric.n_samples,
            interval=metric.interval,
            unpaired_output_tables=metric.unpaired_output_tables,
        )
        for name, metric in group.metrics.items()
    }
    return group.model_copy(update={"metrics": metrics, "n_failed": 0, "failure_rate": 0.0})


def without_failures_by_producer(
    docs: Sequence[DocRef],
    engines: Sequence[EngineKey],
    repetitions: int,
    metrics: Sequence[str],
    scores: Sequence[ScoreRecord],
) -> tuple[EngineAggregate, ...]:
    """The aggregation, except that the engines' producer groups lose their failures."""
    result = aggregate_module.aggregate(docs, engines, repetitions, metrics, scores)
    if tuple(engines) == (ORACLE_ROW,):
        return result
    return tuple(
        item.model_copy(
            update={"by_producer": {k: successes_only(g) for k, g in item.by_producer.items()}}
        )
        for item in result
    )


def test_a_report_that_drops_failures_from_the_producer_groups_is_caught(
    paired: ScoredRun, monkeypatch: pytest.MonkeyPatch
) -> None:
    report_with(paired, monkeypatch, without_failures_by_producer)
    text = findings(paired)
    for producer in ("libreoffice", "python-docx"):
        assert f"shaky/default producer {producer}: n_failed 0, recomputed " in text
        assert f"shaky/default producer {producer}: failure rate 0.0, recomputed " in text
    assert "shaky/default producer libreoffice: text_f1 mean " in text
    assert "overall" not in text
    assert "the oracle row" not in text


def every_oracle_group_as_overall(table: str) -> Aggregate:
    """The aggregation, except that each group of the oracle row's ``table`` (``by_category``
    or ``by_producer``) holds the numbers of every document: a grouping defect. A defect that
    drops failures would not show in the oracle row, which has none."""

    def defective(
        docs: Sequence[DocRef],
        engines: Sequence[EngineKey],
        repetitions: int,
        metrics: Sequence[str],
        scores: Sequence[ScoreRecord],
    ) -> tuple[EngineAggregate, ...]:
        result = aggregate_module.aggregate(docs, engines, repetitions, metrics, scores)
        if tuple(engines) != (ORACLE_ROW,):
            return result
        return tuple(
            item.model_copy(update={table: dict.fromkeys(getattr(item, table), item.overall)})
            for item in result
        )

    return defective


def test_a_report_whose_oracle_producer_groups_ignore_the_producer_is_caught(
    paired: ScoredRun, monkeypatch: pytest.MonkeyPatch
) -> None:
    report_with(paired, monkeypatch, every_oracle_group_as_overall("by_producer"))
    text = findings(paired)
    assert text.startswith("8 number(s) in the report that recomputation does not reproduce")
    for producer in ("libreoffice", "python-docx"):
        assert f"the oracle row producer {producer}: n_docs 8, recomputed 4" in text
    assert "the oracle row producer libreoffice: text_f1 averaged over 8 documents" in text
    assert "shaky" not in text
    assert "steady" not in text


def test_a_report_whose_oracle_category_groups_ignore_the_category_is_caught(
    run: ScoredRun, monkeypatch: pytest.MonkeyPatch
) -> None:
    report_with(run, monkeypatch, every_oracle_group_as_overall("by_category"))
    text = findings(run)
    for category in ("prose", "tables-simple"):
        assert f"the oracle row {category}: n_docs 6, recomputed 3" in text
    assert "shaky" not in text


def test_a_report_whose_own_code_misstates_the_oracle_bound_is_caught(
    paired: ScoredRun, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The report step judges the oracle against a looser bound. V6 judges the row with its
    own bounds and finds it kept; V9 regenerates the report with the same defect."""

    def looser(metrics: Sequence[str]) -> tuple[Bound, ...]:
        return tuple(Bound(metric=metric, kind="at least", limit=0.5) for metric in metrics)

    with monkeypatch.context() as patch:
        patch.setattr(report_build, "oracle_bounds", looser)
        paired.rereport()
    assert (
        "the oracle row: its check on text_f1 says at least 0.5, observed 1.0 over 8 "
        "documents, within True; recomputed at least 0.99, observed 1.0 over 8 documents, "
        "within True"
    ) in findings(paired)


def test_an_oracle_record_left_out_still_counts_its_document(run: ScoredRun) -> None:
    """V4 takes the oracle's records as V6 leaves them (V6 rules 7 and 8 judge the file) and
    aggregates over the manifest's documents, so a document without a record is not dropped."""
    edit_jsonl(
        run.layout.oracle, lambda records: [r for r in records if r["doc_id"] != "beta-doc-0"]
    )
    text = findings(run)
    assert "the oracle row overall: n_failed 0, recomputed 1" in text
    assert "the oracle row overall: text_f1 mean 1.0, recomputed 0.8333333333333334" in text


def test_a_missing_oracle_row_fails_v4(run: ScoredRun) -> None:
    run.layout.oracle.unlink()
    assert "cannot check the oracle row's aggregates: oracle.jsonl is missing" in findings(run)


# The report's numbers edited, and report.json written again in its canonical form, so that
# no check of the file's form stands in for the comparison. V9 regenerates the report and
# fails as well (audit finding 10, part A).

V4_AND_V9 = (
    ("V4", "Denominator integrity", "v04_denominators"),
    ("V9", "Receipt is complete and the report regenerates byte-identically", "v09_receipt"),
)


@pytest.fixture
def pinned(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ScoredRun:
    """A healthy run pinned to a clean commit, so that V9 passes on it; V4 and V9 run."""
    monkeypatch.setattr(checks, "_CHECKS", V4_AND_V9)
    healthy = make_scored_run(
        tmp_path / "work", behavior=unscorable_behavior, repo=make_checkout(tmp_path / "checkout")
    )
    assert_passes(healthy.verify(), "V4", "V9")
    return healthy


def edit_report_canonically(run: ScoredRun, edit: Callable[[Json], None]) -> None:
    edit_json(run.layout.report_json, edit)
    canonical = pretty_json(Report.model_validate_json(run.layout.report_json.read_bytes()))
    run.layout.report_json.write_text(canonical, encoding="utf-8")


def _producer_failure_rate(report: Json) -> None:
    shaky(report)["by_producer"]["test-factory"]["failure_rate"] = 0.0


def _oracle_overall_mean(report: Json) -> None:
    oracle(report)["overall"]["metrics"]["text_f1"]["mean"] = 0.995


def _oracle_category_documents(report: Json) -> None:
    oracle(report)["by_category"]["prose"]["n_docs"] = 4


def _oracle_producer_documents(report: Json) -> None:
    oracle(report)["by_producer"]["test-factory"]["metrics"]["text_f1"]["n_docs"] = 5


def _oracle_check(report: Json) -> None:
    oracle(report)["checks"][0]["observed"] = 0.995


@needs_git
@pytest.mark.parametrize(
    ("edit", "expected"),
    [
        (
            _producer_failure_rate,
            "shaky/default producer test-factory: failure rate 0.0, recomputed 0.16666666666666666",
        ),
        (_oracle_overall_mean, "the oracle row overall: text_f1 mean 0.995, recomputed 1.0"),
        (_oracle_category_documents, "the oracle row prose: n_docs 4, recomputed 3"),
        (
            _oracle_producer_documents,
            "the oracle row producer test-factory: text_f1 averaged over 5 documents, recomputed 6",
        ),
        (
            _oracle_check,
            "the oracle row: its check on text_f1 says at least 0.99, observed 0.995 over 6 "
            "documents, within True; recomputed at least 0.99, observed 1.0",
        ),
    ],
    ids=["by-producer", "oracle-overall", "oracle-by-category", "oracle-by-producer", "checks"],
)
def test_an_edited_producer_or_oracle_number_fails_v4_and_v9(
    pinned: ScoredRun, edit: Callable[[Json], None], expected: str
) -> None:
    edit_report_canonically(pinned, edit)
    result = pinned.verify()
    assert {"V4", "V9"} <= set(result.failed_ids), result.failed_ids
    assert expected in " ".join(next(c for c in result.results if c.id == "V4").findings)


# ---------------------------------------------------------------------------
# A metric where lower is better (question S15-Q4, decided (a) on 2026-12-05)
# ---------------------------------------------------------------------------

#: shaky's failed attempt in :func:`support.pipeline.unscorable_behavior`.
FAILED = ("shaky", "alpha-doc-2")


@pytest.fixture
def distance_run(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> ScoredRun:
    """text_f1 and a distance on the run of the unscorable tests: one unscorable attempt, one
    failure, the rest faithful. Both score the distance's worst value, 1."""
    register(monkeypatch)
    healthy = make_scored_run(tmp_path, behavior=unscorable_behavior, metrics=("text_f1", DISTANCE))
    assert_passes(healthy.verify(), "V3", "V4")
    return healthy


@pytest.mark.parametrize("target", [FAILED, UNSCORABLE], ids=["failed", "unscorable"])
def test_a_failed_attempt_given_a_better_distance_is_caught(
    distance_run: ScoredRun, target: tuple[str, str]
) -> None:
    """0 is the best value of a distance: a failure that "scores" it is the dropped failure."""

    def credit(records: list[Json]) -> list[Json]:
        record = next(r for r in records if is_attempt(r, *target))
        assert record["metrics"][DISTANCE]["value"] == 1.0
        record["metrics"][DISTANCE]["value"] = 0.0
        return records

    edit_jsonl(distance_run.layout.scores, credit)
    assert f"failed attempt has a {DISTANCE} score other than the worst value" in findings(
        distance_run
    )


def _count_a_missing_distance_as_zero(run: ScoredRun) -> None:
    """The forger's run: the failed attempt's distance is left out of its score record, and the
    report counts the attempt at 0, the best value, as a recomputation that took 0 for the worst
    value of every metric would. Every file is written the way the harness writes it."""
    context = load_run(run.run_dir)
    credited: list[ScoreRecord] = []
    stripped: list[ScoreRecord] = []
    for record in read_scores(run.layout.scores):
        if (record.engine, record.doc_id) == FAILED:
            # model_copy does not validate: the record a forger would hold in memory.
            credited.append(
                record.model_copy(
                    update={"metrics": {**record.metrics, DISTANCE: MetricScore(value=0.0)}}
                )
            )
            stripped.append(
                record.model_copy(update={"metrics": {"text_f1": record.metrics["text_f1"]}})
            )
        else:
            credited.append(record)
            stripped.append(record)
    write_records(run.layout.scores, stripped)
    forged = report_build.build_report(context, credited)
    run.layout.report_json.write_text(pretty_json(forged), encoding="utf-8")


def test_a_missing_distance_is_recomputed_at_its_worst_value(distance_run: ScoredRun) -> None:
    """V4's own aggregation counts a repetition without a usable score at its metric's worst
    value. Were it 0, this run would pass link 3: the report and the recomputation would agree."""
    _count_a_missing_distance_as_zero(distance_run)
    expected = (
        f"shaky/default overall: {DISTANCE} mean 0.16666666666666666, recomputed 0.3333333333333333"
    )
    assert expected in findings(distance_run)
    partial = v04.check_without_outputs(VerifyContext(run_dir=distance_run.run_dir)).findings
    assert any(expected in finding for finding in partial), partial


# ---------------------------------------------------------------------------
# Metrics scored per reference table (slice 1.5; the audit of 2026-12-05, finding 1)
# ---------------------------------------------------------------------------

TABLE_METRICS = ("teds", "teds_s", "grits_con", "grits_top")

#: Documents of no, one and three tables: a mean over tables is not a mean over documents.
_TABLE_DOCS: dict[str, tuple[str, tuple[Json, ...]]] = {
    "no-table": ("prose", (paragraph("Ein Absatz ohne jede Tabelle."),)),
    "one-table": ("tables", (paragraph("Bestand"), table(["Ort", "Menge"], ["Ulm", "12"]))),
    "three-tables": (
        "tables",
        (
            paragraph("Preise"),
            table(["Ware", "Preis"], ["Brot", "3"]),
            paragraph("Lager"),
            table(["Halle", "Raum"], ["Nord", "400"]),
            paragraph("Personal"),
            table(["Name", "Rolle"], ["Ada", "Leitung"]),
        ),
    ),
}


def _table_tree(doc_id: str) -> DocTree:
    return document(*_TABLE_DOCS[doc_id][1])


def _table_behavior(request: ContainerRequest) -> FakeBehavior:
    """steady is faithful, shaky times out on the document of three tables, empty writes
    nothing and raw-text writes the first paragraph only."""
    doc_id, engine = doc_of(request), engine_of(request)
    if engine == "shaky" and doc_id == "three-tables":
        return timeout()
    if engine == "empty":
        return ok_markdown("")
    if engine == "raw-text":
        return ok_markdown("Preise\n")
    return ok_markdown(render_reference_markdown(_table_tree(doc_id)))


@pytest.fixture
def tabled(tmp_path: Path) -> ScoredRun:
    """A healthy run of all eleven metrics on documents with different numbers of tables."""
    repo = make_checkout(tmp_path / "checkout")
    env = make_run_env(
        tmp_path / "work",
        docs=[(doc_id, category) for doc_id, (category, _) in _TABLE_DOCS.items()],
        engines=("steady", "shaky", "empty", "raw-text"),
        metrics=ALL_METRICS,
        trees=_table_tree,
    )
    outcome = env.execute(FakeRuntime(_table_behavior), repo=repo)
    score_run(outcome.run_dir, repo=repo)
    report_run(outcome.run_dir)
    healthy = ScoredRun(
        env=env, layout=RunLayout(outcome.run_dir), behavior=_table_behavior, repo=repo
    )
    assert_passes(healthy.verify(), "V3", "V4")
    return healthy


def _set_tables(record: Json, values: list[float]) -> None:
    """Give a score record ``values`` as the tables of every table metric, consistently."""
    for metric in TABLE_METRICS:
        score = record["metrics"][metric]
        score["per_table"] = values
        score["value"] = math.fsum(values) / len(values)
        if score["counts"]:
            score["counts"]["reference_tables"] = len(values)


def test_a_mean_over_tables_is_recomputed_from_the_ground_truths_tables(tabled: ScoredRun) -> None:
    """The healthy run: steady has four reference tables at 1, shaky one at 1 and three at 0."""
    report = Report.model_validate_json(tabled.layout.report_json.read_bytes())
    by_engine = {engine.adapter: engine.overall.metrics["teds"] for engine in report.engines}
    assert (by_engine["steady"].mean, by_engine["steady"].n_docs) == (1.0, 2)
    assert by_engine["steady"].n_samples == 4
    assert by_engine["shaky"].mean == 0.25  # not 0.5, the mean over its two documents


@needs_git
def test_a_failed_record_that_claims_more_tables_is_caught_without_recomputing_over_them(
    tabled: ScoredRun, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Audit finding 1 (a): a failed attempt's record may hold any number of worst values, and
    every one of them is valid. V4 must name the record and must not bootstrap over a number
    of tables the run directory states: the number of tables is the ground truth's."""
    claimed = 20_000  # four metrics of it stay under the limit on a record's size

    def claim(records: list[Json]) -> list[Json]:
        (record,) = [r for r in records if (r["engine"], r["doc_id"]) == ("shaky", "three-tables")]
        _set_tables(record, [0.0] * claimed)
        return records

    edit_jsonl(tabled.layout.scores, claim)
    largest = 0
    real = v04.mean_interval

    def watched(values: Sequence[float], trees: Sequence[str] | None = None) -> Interval:
        nonlocal largest
        largest = max(largest, len(values))
        return real(values, trees)

    monkeypatch.setattr(v04, "mean_interval", watched)
    text = findings(tabled)
    assert "another number of tables than the ground truth" in text
    assert "shaky/default/three-tables#0 (teds: 20000, the ground truth has 3)" in text
    assert largest <= 4, f"V4 recomputed a mean over {largest} values; the corpus has 4 tables"


@needs_git
def test_a_table_dropped_from_every_engines_record_is_caught_without_the_stored_outputs(
    tabled: ScoredRun,
) -> None:
    """Audit finding 1 (b): every engine's record of one document holds two of its three
    tables, consistently, and the report is rebuilt from them. The document then weighs two
    tables in every mean. Without the stored outputs nothing re-scores the records, so V4 has
    to know the number of tables from the ground truth."""

    def shorten(records: list[Json]) -> list[Json]:
        for record in records:
            if record["doc_id"] == "three-tables":
                _set_tables(record, record["metrics"]["teds"]["per_table"][:2])
        return records

    edit_jsonl(tabled.layout.scores, shorten)
    tabled.rereport()
    partial = v04.check_without_outputs(VerifyContext(run_dir=tabled.run_dir)).findings
    joined = " ".join(partial)
    assert "another number of tables than the ground truth" in joined, partial
    assert "steady/default/three-tables#0 (teds: 2, the ground truth has 3)" in joined
    # The recomputation counts the document with its three tables, the missing one at 0.
    assert "steady/default overall: teds averaged over 3 values, recomputed 4" in joined
    assert "another number of tables than the ground truth" in findings(tabled)


@needs_git
def test_an_oracle_record_with_another_number_of_tables_is_caught(tabled: ScoredRun) -> None:
    def shorten(records: list[Json]) -> list[Json]:
        for record in records:
            if record["doc_id"] == "three-tables":
                _set_tables(record, [1.0, 1.0])
        return records

    edit_jsonl(tabled.layout.oracle, shorten)
    text = findings(tabled)
    assert "oracle/default/three-tables#0 (teds: 2, the ground truth has 3)" in text


@needs_git
def test_ground_truth_that_cannot_be_read_leaves_the_table_means_unrecomputed(
    tabled: ScoredRun,
) -> None:
    """Without the ground truth V4 does not know how many tables a document has. It says so
    and does not fall back on what the records claim."""
    entry = tabled.env.corpus.manifest.documents[0]
    tabled.env.corpus.gt_path(entry).write_text("{}", encoding="utf-8")
    partial = " ".join(v04.check_without_outputs(VerifyContext(run_dir=tabled.run_dir)).findings)
    assert "the number of reference tables of each document is not known" in partial
