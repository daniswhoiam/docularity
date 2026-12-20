"""Mutation tests for V6: each one breaks a healthy run with both baselines and expects V6 to
fire.

V6: "Baselines are within their bounds." SPEC 3.7: "If a baseline leaves its
bounds, the scorers are suspect and verify fails."

V6 judges the scores as they are stored. Whether they are the right scores is
V4's question (it scores the stored outputs again); where a test edits the
scores, its docstring says which check is responsible for what.
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import Any

import pytest

from docularity.adapters.runtime import ContainerRequest
from docularity.corpus.tree import DocTree
from docularity.report.build import report_run
from docularity.report.model import Report
from docularity.runner.execute import RunError
from docularity.runner.layout import RunLayout
from docularity.scoring import oracle as oracle_module
from docularity.scoring.metrics import text_f1
from docularity.scoring.oracle import ORACLE
from docularity.scoring.records import MetricScore
from docularity.scoring.run import score_run
from docularity.verify.model import CheckResult, VerifyReport
from support import factories
from support.directions import BACKWARDS_SCORER, DISTANCE, register
from support.factories import EngineSpec, make_run_env
from support.fake_runtime import (
    Behavior,
    FakeBehavior,
    FakeRuntime,
    doc_of,
    engine_of,
    error_result,
    markdown_for,
    runtime_failure,
    timeout,
)
from support.fake_runtime import ok_markdown as ok
from support.pipeline import (
    ALL_METRICS,
    DOCS,
    TOO_DEEP_TABLES,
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
    mixed_behavior,
    read_jsonl,
    repetition_of,
    rewrite_run_spec,
    structured_baseline_behavior,
    text_dump,
)
from support.templates import Template

#: The documents the corpora of these tests hold, before :func:`with_a_table` adds a table.
plain_doc_tree = factories.doc_tree

SENTINEL = "SENTINEL-ba5e11ne-b0und"

SUSPECT = "the scorers are suspect"
FAILED = (
    "failed attempts score the worst value of every metric without any scorer running, so its "
    "bounds say nothing about the scorers"
)


def scored(
    root: Path,
    behavior: Behavior = baseline_behavior,
    *,
    engines: Sequence[EngineSpec] = WITH_BASELINES,
    metrics: Sequence[str] = ALL_METRICS,
    repetitions: int = 1,
    docs: int | Sequence[tuple[str, str]] = DOCS,
) -> ScoredRun:
    return make_scored_run(
        root / "work",
        docs=docs,
        engines=engines,
        behavior=behavior,
        metrics=metrics,
        repetitions=repetitions,
    )


@pytest.fixture(scope="session")
def template(tmp_path_factory: pytest.TempPathFactory) -> Template:
    """A faithful engine next to the two baselines, behaving as SPEC 3.7 expects."""
    healthy = scored(tmp_path_factory.mktemp("v06"))
    assert_passes(healthy.verify(), "V6")
    return Template.of(healthy)


@pytest.fixture
def run(template: Template, tmp_path: Path) -> Iterator[ScoredRun]:
    yield from template.lend(tmp_path / "work")


@pytest.fixture
def suspect(tmp_path: Path) -> ScoredRun:
    """A run whose raw-text baseline writes headings, so that it leaves its heading_f1 bound."""
    return scored(tmp_path, structured_baseline_behavior)


def v6(report: VerifyReport) -> CheckResult:
    return next(result for result in report.results if result.id == "V6")


def findings(run: ScoredRun, **overrides: Any) -> str:
    report = run.verify(**overrides)
    assert "V6" in report.failed_ids, f"V6 did not fire; failed: {report.failed_ids}"
    text = " ".join(v6(report).findings)
    assert SENTINEL not in text
    return text


def except_for(engine: str, outcome: Callable[[ContainerRequest], FakeBehavior | None]) -> Behavior:
    """The baselines' expected behaviour, except where ``outcome`` gives ``engine`` another."""

    def behavior(request: ContainerRequest) -> FakeBehavior:
        special = outcome(request) if engine_of(request) == engine else None
        return special if special is not None else baseline_behavior(request)

    return behavior


def on_docs(
    behavior: FakeBehavior, *doc_ids: str, repetition: int | None = None
) -> Callable[[ContainerRequest], FakeBehavior | None]:
    """``behavior`` for the named documents (in one repetition, if given), None elsewhere."""

    def outcome(request: ContainerRequest) -> FakeBehavior | None:
        if doc_of(request) not in doc_ids:
            return None
        if repetition is not None and repetition_of(request) != repetition:
            return None
        return behavior

    return outcome


def everywhere(behavior: FakeBehavior) -> Callable[[ContainerRequest], FakeBehavior]:
    return lambda _request: behavior


def not_applicable() -> Json:
    return {"value": None, "precision": None, "recall": None, "counts": {}}


# ---------------------------------------------------------------------------
# Rule 5: a baseline out of its bounds means the scorers are suspect
# ---------------------------------------------------------------------------


def test_a_raw_text_baseline_that_writes_headings_leaves_its_bound(suspect: ScoredRun) -> None:
    assert (
        "the baseline raw-text/default leaves its bound on heading_f1: its mean over 6 "
        f"document(s) is 1.0, SPEC 3.7 requires at most 0.1: {SUSPECT}"
    ) in findings(suspect)


def test_a_lenient_scorer_lets_the_empty_baseline_leave_its_bound(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The scorer gives full marks to an empty output, from scoring on and during verify.

    V4's recomputation agrees with such scores, because it uses the same
    scorer: the baseline is what shows that the scorer is lenient.
    """
    original = text_f1.score_body

    def generous(reference: Any, allocation: Any) -> MetricScore:
        # the entry point since ADR 0028: text_f1 scores the body from the allocation
        if not sum(allocation.running.values()) and text_f1.applies_to_body(reference):
            return MetricScore(value=1.0, precision=1.0, recall=1.0)
        return original(reference, allocation)

    monkeypatch.setattr(text_f1, "score_body", generous)
    lenient = scored(tmp_path)
    assert (
        "the baseline empty/default leaves its bound on text_f1: its mean over 6 document(s) "
        f"is 1.0, SPEC 3.7 requires at most 0.01: {SUSPECT}"
    ) in findings(lenient)


def test_a_raw_text_baseline_that_drops_a_document_leaves_its_bound(tmp_path: Path) -> None:
    dropping = scored(tmp_path, except_for("raw-text", on_docs(ok(""), "alpha-doc-0")))
    assert (
        "the baseline raw-text/default leaves its bound on text_f1: its mean over 6 document(s) "
        "is 0.8333333333333334, SPEC 3.7 requires at least 0.9"
    ) in findings(dropping)


def test_a_failed_repetition_counts_as_zero_in_the_mean(tmp_path: Path) -> None:
    """Two documents lose one of two repetitions: (4 + 0.5 + 0.5) / 6 is below 0.9.

    Over the successful repetitions only, the mean would be 1.0.
    """
    flaky = scored(
        tmp_path,
        except_for("raw-text", on_docs(timeout(), "alpha-doc-0", "beta-doc-2", repetition=1)),
        repetitions=2,
    )
    text = findings(flaky)
    assert (
        "the baseline raw-text/default leaves its bound on text_f1: its mean over 6 document(s) "
        "is 0.8333333333333334"
    ) in text
    assert "2 failed attempt(s) of the baseline raw-text/default" in text


def test_one_failed_repetition_is_a_finding_although_the_bound_holds(tmp_path: Path) -> None:
    """(5 + 0.5) / 6 is still at least 0.9; the failed attempt alone fails V6."""
    flaky = scored(
        tmp_path,
        except_for("raw-text", on_docs(timeout(), "alpha-doc-0", repetition=1)),
        repetitions=2,
    )
    text = findings(flaky)
    assert "leaves its bound" not in text
    assert (
        "1 failed attempt(s) of the baseline raw-text/default: raw-text/default/alpha-doc-0#1 "
        f"(timeout): {FAILED}"
    ) in text


def test_a_document_the_metric_does_not_apply_to_is_left_out_of_the_mean(tmp_path: Path) -> None:
    """Every record of alpha-doc-0 says text_f1 does not apply: the mean is over 5 documents.

    The raw-text baseline wrote nothing for alpha-doc-0; without that document
    its text_f1 mean is 1.0. That every record says so is a forgery V4 catches,
    by scoring the stored outputs again; V6 judges the records as they are.
    """
    dropping = scored(tmp_path, except_for("raw-text", on_docs(ok(""), "alpha-doc-0")))

    def inapplicable(records: list[Json]) -> list[Json]:
        for record in records:
            if record["doc_id"] == "alpha-doc-0":
                record["metrics"]["text_f1"] = not_applicable()
        return records

    edit_jsonl(dropping.layout.scores, inapplicable)
    assert "V6" not in dropping.verify().failed_ids


def test_one_record_cannot_take_a_document_out_of_the_mean(tmp_path: Path) -> None:
    """Only the baseline's own record says text_f1 does not apply; the others disagree."""
    dropping = scored(tmp_path, except_for("raw-text", on_docs(ok(""), "alpha-doc-0")))
    edit_jsonl(
        dropping.layout.scores,
        lambda records: [
            {**record, "metrics": {**record["metrics"], "text_f1": not_applicable()}}
            if is_attempt(record, "raw-text", "alpha-doc-0")
            else record
            for record in records
        ],
    )
    text = findings(dropping)
    assert (
        "1 document(s) on which the score records disagree whether a bounded metric applies "
        "(counted as applying): alpha-doc-0 (text_f1)"
    ) in text
    assert "leaves its bound on text_f1: its mean over 6 document(s) is 0.8333333333333334" in text


def test_scores_polished_back_under_the_bound_are_judged_as_stored(suspect: ScoredRun) -> None:
    """V6 judges the scores it reads: edited back under its bound, the baseline passes here.

    The report is left alone and still says the bound is broken. Catching the
    edit is V4's job: it scores the stored outputs again and finds the records
    differ.
    """

    def polish(records: list[Json]) -> list[Json]:
        for record in records:
            if record["engine"] == "raw-text":
                record["metrics"]["heading_f1"].update(value=0.0, precision=0.0, recall=0.0)
        return records

    edit_jsonl(suspect.layout.scores, polish)
    assert "V6" not in suspect.verify().failed_ids


def test_a_bound_on_a_metric_that_applies_to_no_document_is_not_judged(run: ScoredRun) -> None:
    """The corpus has no table: there is nothing to judge the table bounds on. Judged are
    text_f1 and heading_f1 for both baselines and ned for empty (S15-Q8: raw-text has no bound
    on ned); the oracle on those three."""
    report = run.verify()
    assert_passes(report, "V6")
    assert v6(report).checked == (
        "baselines in the run: empty/default, raw-text/default; 5 bound(s) judged on 6 "
        "document(s) x 1 repetition(s); the oracle row: 3 bound(s) judged; nothing to judge "
        "(the metric applies to no document) for empty/default region_recall, "
        "empty/default footnote_recall, empty/default table_cell_f1, empty/default teds_policy, "
        "empty/default teds, empty/default teds_s, empty/default grits_con, "
        "empty/default grits_top, "
        "raw-text/default region_recall, raw-text/default footnote_recall, "
        "raw-text/default table_cell_f1, raw-text/default teds, raw-text/default teds_s, "
        "raw-text/default grits_con, raw-text/default grits_top"
    )


# ---------------------------------------------------------------------------
# Rule 6: the report does not call a violated bound kept
# ---------------------------------------------------------------------------


def heading_check(report: Json) -> Json:
    row = next(row for row in report["baselines"] if row["adapter"] == "raw-text")
    check: Json = next(check for check in row["checks"] if check["metric"] == "heading_f1")
    return check


def test_a_report_that_calls_a_violated_bound_kept_is_caught(suspect: ScoredRun) -> None:
    edit_json(suspect.layout.report_json, lambda report: heading_check(report).update(within=True))
    assert (
        "report.json says the baseline raw-text/default keeps its bound on heading_f1, but its "
        "scores give a mean of 1.0, which leaves it"
    ) in findings(suspect)


def config_of(request: ContainerRequest) -> str:
    return request.labels["docularity.config"]


def test_a_kept_bound_of_another_config_is_no_contradiction(tmp_path: Path) -> None:
    """raw-text/default leaves its heading bound and the report says so; raw-text/fast keeps it."""

    def behavior(request: ContainerRequest) -> FakeBehavior:
        if config_of(request) == "default":
            return structured_baseline_behavior(request)
        return baseline_behavior(request)

    engines: tuple[EngineSpec, ...] = (*WITH_BASELINES, ("raw-text", "fast"))
    text = findings(scored(tmp_path, behavior, engines=engines))
    assert "the baseline raw-text/default leaves its bound on heading_f1" in text
    assert "raw-text/fast leaves" not in text
    assert "report.json says" not in text


def test_a_report_that_agrees_with_the_scores_is_no_contradiction(
    suspect: ScoredRun,
) -> None:
    text = findings(suspect)
    assert "report.json says" not in text


# ---------------------------------------------------------------------------
# Rule 1: both baselines ran
# ---------------------------------------------------------------------------

NO_EMPTY = (
    "the run has no empty baseline (adapter empty, config default): it outputs nothing, and "
    "would have shown whether the scorers keep such output within text_f1 at most 0.01, "
    "region_recall at most 0.01, footnote_recall at most 0.01, heading_f1 at most 0.01, "
    "table_cell_f1 at most 0.01, teds_policy at most 0.01, ned at least 0.99, teds at most 0.01, "
    "teds_s at most 0.01, grits_con at most 0.01, grits_top at most 0.01 (SPEC 3.7)"
)
NO_RAW_TEXT = (
    "the run has no raw-text baseline (adapter raw-text, config default): it dumps the plain "
    "text without any structure, and would have shown whether the scorers keep such output "
    "within text_f1 at least 0.9, region_recall at least 0.9, footnote_recall at least 0.9, "
    "heading_f1 at most 0.1, table_cell_f1 at most 0, teds at most 0.01, teds_s at most 0.01, "
    "grits_con at most 0.01, grits_top at most 0.01 (SPEC 3.7)"
)


def test_a_run_without_baselines_is_caught(tmp_path: Path) -> None:
    without = scored(tmp_path, mixed_behavior, engines=("steady", "shaky"))
    text = findings(without)
    assert NO_EMPTY in text
    assert NO_RAW_TEXT in text


def test_a_run_without_the_raw_text_baseline_is_caught(tmp_path: Path) -> None:
    text = findings(scored(tmp_path, engines=("steady", "empty")))
    assert NO_RAW_TEXT in text
    assert "no empty baseline" not in text


def test_a_run_without_the_empty_baseline_is_caught(tmp_path: Path) -> None:
    text = findings(scored(tmp_path, engines=("steady", "raw-text")))
    assert NO_EMPTY in text
    assert "no raw-text baseline" not in text


def test_a_baseline_in_another_config_does_not_stand_in_for_the_default(tmp_path: Path) -> None:
    """SPEC 3.3: slice 1 runs only default configs; empty/fast is judged, but is not empty."""
    report = scored(tmp_path, engines=("steady", ("empty", "fast"), "raw-text")).verify()
    assert "V6" in report.failed_ids
    assert v6(report).findings == (NO_EMPTY,)
    assert "baselines in the run: empty/fast, raw-text/default" in v6(report).checked


# ---------------------------------------------------------------------------
# Rule 2: every bound can be measured
# ---------------------------------------------------------------------------


def test_a_run_spec_without_the_secondary_metric_is_caught(tmp_path: Path) -> None:
    """SPEC 3.7 bounds empty on every metric, teds_policy included; raw-text has no
    teds_policy bound."""
    every_but_teds = tuple(metric for metric in ALL_METRICS if metric != "teds_policy")
    text = findings(scored(tmp_path, metrics=every_but_teds))
    assert (
        "the run spec leaves out teds_policy, on which SPEC 3.7 bounds the empty baseline: "
        "those bounds cannot be judged"
    ) in text
    assert "bounds the raw-text baseline" not in text


def test_a_run_spec_with_text_f1_only_is_caught(tmp_path: Path) -> None:
    text = findings(scored(tmp_path, metrics=("text_f1",)))
    assert (
        "the run spec leaves out region_recall, footnote_recall, heading_f1, table_cell_f1, "
        "teds_policy, ned, teds, teds_s, grits_con, grits_top, on which SPEC 3.7 bounds the "
        "empty baseline: those bounds cannot be judged"
    ) in text
    assert (
        "the run spec leaves out region_recall, footnote_recall, heading_f1, table_cell_f1, "
        "teds, teds_s, grits_con, grits_top, on which SPEC 3.7 bounds the raw-text baseline: "
        "those bounds cannot be judged"
    ) in text


# ---------------------------------------------------------------------------
# Rule 3: the baselines ran cleanly
# ---------------------------------------------------------------------------


def test_one_failed_attempt_of_a_baseline_is_caught(tmp_path: Path) -> None:
    flaky = scored(tmp_path, except_for("empty", on_docs(timeout(), "alpha-doc-1")))
    assert (
        "1 failed attempt(s) of the baseline empty/default: empty/default/alpha-doc-1#0 "
        f"(timeout): {FAILED}"
    ) in findings(flaky)


def test_an_empty_baseline_that_always_fails_is_caught_although_it_scores_zero(
    tmp_path: Path,
) -> None:
    """Failures score 0, which is inside every bound of empty: only rule 3 catches this."""
    failing = scored(tmp_path, except_for("empty", everywhere(timeout())))
    text = findings(failing)
    assert "6 failed attempt(s) of the baseline empty/default: " in text
    assert FAILED in text
    assert "leaves its bound" not in text


def test_a_raw_text_baseline_that_always_fails_is_caught(tmp_path: Path) -> None:
    failing = scored(tmp_path, except_for("raw-text", everywhere(timeout())))
    text = findings(failing)
    assert "6 failed attempt(s) of the baseline raw-text/default: " in text
    assert "leaves its bound on text_f1: its mean over 6 document(s) is 0.0" in text


def test_an_empty_baseline_that_outputs_a_word_is_caught(tmp_path: Path) -> None:
    """The word is in no document, so every score stays 0: only the output hash shows it."""
    talkative = scored(tmp_path, except_for("empty", on_docs(ok("Nichts"), "beta-doc-1")))
    text = findings(talkative)
    assert (
        "1 attempt(s) of the baseline empty/default with an output that is not empty: "
        "empty/default/beta-doc-1#0: SPEC 3.7 says it outputs nothing"
    ) in text
    assert "leaves its bound" not in text


def test_an_empty_baseline_in_another_config_that_outputs_a_word_is_caught(tmp_path: Path) -> None:
    """Every engine whose adapter is a baseline is judged, whatever its config."""

    def behavior(request: ContainerRequest) -> FakeBehavior:
        if engine_of(request) == "empty" and config_of(request) == "fast":
            return ok("Nichts")
        return baseline_behavior(request)

    engines: tuple[EngineSpec, ...] = (*WITH_BASELINES, ("empty", "fast"))
    text = findings(scored(tmp_path, behavior, engines=engines))
    assert (
        "6 attempt(s) of the baseline empty/fast with an output that is not empty: "
        "empty/fast/alpha-doc-0#0"
    ) in text
    assert "empty/default with an output" not in text


def test_an_empty_baseline_that_outputs_whitespace_is_caught(tmp_path: Path) -> None:
    talkative = scored(tmp_path, except_for("empty", everywhere(ok("\n"))))
    assert "6 attempt(s) of the baseline empty/default with an output that is not empty" in (
        findings(talkative)
    )


# Question Q114, decided (b) on 2026-12-04 (audit finding 9): an unscorable attempt of a
# baseline is treated as a failed one. Its output passed beyond a published output limit, so
# it scores 0 without being compared with the ground truth, as a failure does.

UNSCORABLE = (
    "unscorable attempts score the worst value of every metric without their output being "
    "compared, so its bounds say nothing about the scorers"
)

#: Ten documents, as in the auditor's scenario: one in ten is exactly raw-text's heading bound,
#: and nine in ten exactly its text_f1 floor.
TEN_DOCS = 10

#: The documents on which raw-text writes the faithful rendering, headings included.
STRUCTURED = ("doc-003", "doc-007")

#: The one of them whose output is made unscorable, or fails.
HIDDEN = "doc-003"


def headings_on_two_documents(hidden: FakeBehavior | None = None) -> Behavior:
    """raw-text writes headings on the two :data:`STRUCTURED` documents: its heading_f1 mean
    over ten is 0.2, above its bound of 0.1. With ``hidden``, :data:`HIDDEN` ends that way
    instead, so it scores 0: the mean falls to 0.1, within the bound, and text_f1 to 0.9,
    exactly its floor."""

    def outcome(request: ContainerRequest) -> FakeBehavior | None:
        if doc_of(request) not in STRUCTURED:
            return None
        if hidden is not None and doc_of(request) == HIDDEN:
            return hidden
        return ok(markdown_for(doc_of(request)))

    return except_for("raw-text", outcome)


#: The faithful rendering of :data:`HIDDEN` and tables nested nine deep, past a published
#: output limit: ``ok`` in the attempt log, ``unscorable`` in the scores.
PAST_A_LIMIT = ok(markdown_for(HIDDEN) + "\n\n" + TOO_DEEP_TABLES)


def status_of(run: ScoredRun, engine: str, doc_id: str) -> str:
    return next(r for r in read_jsonl(run.layout.scores) if is_attempt(r, engine, doc_id))["status"]


def test_a_bound_violation_hidden_by_an_unscorable_baseline_attempt_is_caught(
    tmp_path: Path,
) -> None:
    """Audit finding 9. Visible, the headings leave raw-text's heading_f1 bound. With one of
    the two outputs unscorable, it scores 0 and every bound holds: only the unscorable
    attempt shows that the baseline did not do its job there. As an error, the same document
    fails V6 as a failed attempt, which is how the unscorable one is now treated."""
    visible = scored(tmp_path / "visible", headings_on_two_documents(), docs=TEN_DOCS)
    assert (
        "the baseline raw-text/default leaves its bound on heading_f1: its mean over 10 "
        "document(s) is 0.2"
    ) in findings(visible)

    hidden = scored(tmp_path / "hidden", headings_on_two_documents(PAST_A_LIMIT), docs=TEN_DOCS)
    assert status_of(hidden, "raw-text", HIDDEN) == "unscorable"
    text = findings(hidden)
    assert (
        f"1 unscorable attempt(s) of the baseline raw-text/default: "
        f"raw-text/default/{HIDDEN}#0: {UNSCORABLE}"
    ) in text
    assert "leaves its bound" not in text, "every bound holds; the new rule alone catches it"

    crash = error_result("ConversionError", "could not read the document")
    failed = scored(tmp_path / "failed", headings_on_two_documents(crash), docs=TEN_DOCS)
    assert (
        f"1 failed attempt(s) of the baseline raw-text/default: raw-text/default/{HIDDEN}#0 "
        f"(error): {FAILED}"
    ) in findings(failed)


def test_an_unscorable_attempt_of_the_empty_baseline_is_caught(tmp_path: Path) -> None:
    """An empty output cannot pass beyond an output limit, so the output is forged: the
    pretend container of empty writes tables nested nine deep on one document. That output
    is not empty, which is a finding of its own; the unscorable attempt is another."""
    forged = scored(tmp_path, except_for("empty", on_docs(ok(TOO_DEEP_TABLES), "alpha-doc-1")))
    assert status_of(forged, "empty", "alpha-doc-1") == "unscorable"
    text = findings(forged)
    assert (
        f"1 unscorable attempt(s) of the baseline empty/default: empty/default/alpha-doc-1#0: "
        f"{UNSCORABLE}"
    ) in text
    assert "1 attempt(s) of the baseline empty/default with an output that is not empty" in text


def test_an_unscorable_status_hidden_in_the_scores_is_left_to_v4(tmp_path: Path) -> None:
    """scores.jsonl edited to call the unscorable attempt ``ok`` (its scores stay 0): V6 judges
    the records as stored and sees a clean success, so V4, which scores the stored outputs
    again, is the check that catches it."""
    hidden = scored(tmp_path, headings_on_two_documents(PAST_A_LIMIT), docs=TEN_DOCS)

    def as_ok(records: list[Json]) -> list[Json]:
        for record in records:
            if is_attempt(record, "raw-text", HIDDEN):
                record["status"] = "ok"
        return records

    edit_jsonl(hidden.layout.scores, as_ok)
    report = hidden.verify()
    assert_passes(report, "V6")
    assert "V4" in report.failed_ids, f"V4 did not fire; failed: {report.failed_ids}"
    v4 = next(result for result in report.results if result.id == "V4")
    assert (
        "1 score record(s) differing from a fresh scoring of the stored output: "
        f"raw-text/default/{HIDDEN}#0"
    ) in " ".join(v4.findings)


# ---------------------------------------------------------------------------
# Rules 3 and 4: every attempt recorded and scored exactly once
# ---------------------------------------------------------------------------


def without(engine: str, doc_id: str) -> Callable[[list[Json]], list[Json]]:
    return lambda records: [r for r in records if not is_attempt(r, engine, doc_id)]


def doubled(engine: str, doc_id: str) -> Callable[[list[Json]], list[Json]]:
    return lambda records: [*records, *[r for r in records if is_attempt(r, engine, doc_id)]]


def test_a_baseline_attempt_without_a_score_record_is_caught(run: ScoredRun) -> None:
    edit_jsonl(run.layout.scores, without("empty", "alpha-doc-0"))
    assert (
        "1 attempt(s) of the baseline empty/default without a score record: "
        "empty/default/alpha-doc-0#0"
    ) in findings(run)


def test_a_baseline_attempt_scored_twice_is_caught(run: ScoredRun) -> None:
    edit_jsonl(run.layout.scores, doubled("raw-text", "beta-doc-0"))
    assert (
        "1 attempt(s) of the baseline raw-text/default with more than one score record: "
        "raw-text/default/beta-doc-0#0"
    ) in findings(run)


def test_a_score_record_without_a_bounded_metric_is_caught(run: ScoredRun) -> None:
    def drop_teds_policy(records: list[Json]) -> list[Json]:
        for record in records:
            if is_attempt(record, "empty", "alpha-doc-2"):
                del record["metrics"]["teds_policy"]
        return records

    edit_jsonl(run.layout.scores, drop_teds_policy)
    assert (
        "1 score record(s) of the baseline empty/default without a score for a bounded metric: "
        "empty/default/alpha-doc-2#0 (teds_policy)"
    ) in findings(run)


def test_a_baseline_attempt_dropped_from_the_log_is_caught(run: ScoredRun) -> None:
    edit_jsonl(run.layout.attempts, without("raw-text", "alpha-doc-1"))
    assert (
        "1 attempt(s) of the baseline raw-text/default never recorded: "
        "raw-text/default/alpha-doc-1#0"
    ) in findings(run)


def test_a_failed_attempt_counts_as_zero_whatever_its_score_record_says(run: ScoredRun) -> None:
    """The attempt log says raw-text timed out on alpha-doc-0; its score record kept full marks.

    SPEC principle 2: a failed attempt scores 0. The mean is (5 + 0) / 6, not 1.0.
    That the two files disagree is V4's finding as well.
    """
    edit_attempt(
        run.layout.attempts, "raw-text", "alpha-doc-0", status="timeout", output_sha256=None
    )
    text = findings(run)
    assert (
        "1 failed attempt(s) of the baseline raw-text/default: raw-text/default/alpha-doc-0#0 "
        f"(timeout): {FAILED}"
    ) in text
    assert (
        "the baseline raw-text/default leaves its bound on text_f1: its mean over 6 document(s) "
        "is 0.8333333333333334"
    ) in text


def test_a_baseline_attempt_recorded_twice_is_caught(run: ScoredRun) -> None:
    edit_jsonl(run.layout.attempts, doubled("empty", "beta-doc-2"))
    assert (
        "1 attempt(s) of the baseline empty/default recorded more than once: "
        "empty/default/beta-doc-2#0"
    ) in findings(run)


# ---------------------------------------------------------------------------
# Healthy runs that must not fire
# ---------------------------------------------------------------------------


def test_failures_of_an_engine_that_is_no_baseline_do_not_matter(tmp_path: Path) -> None:
    def shaky_and_baselines(request: ContainerRequest) -> FakeBehavior:
        if engine_of(request) == "shaky":
            return mixed_behavior(request)
        return baseline_behavior(request)

    mixed = scored(tmp_path, shaky_and_baselines, engines=("shaky", "empty", "raw-text"))
    assert_passes(mixed.verify(), "V6")


def test_an_unscorable_attempt_of_an_engine_that_is_no_baseline_does_not_matter(
    tmp_path: Path,
) -> None:
    """It stays what it is: scored 0, kept and counted in the engine's own rate (ADR 0022 B4)."""
    run = scored(tmp_path, except_for("steady", on_docs(ok(TOO_DEEP_TABLES), "alpha-doc-1")))
    assert status_of(run, "steady", "alpha-doc-1") == "unscorable"
    assert_passes(run.verify(), "V6")


def test_a_run_with_several_repetitions_passes(tmp_path: Path) -> None:
    report = scored(tmp_path, repetitions=3).verify()
    assert_passes(report, "V6")
    assert "on 6 document(s) x 3 repetition(s)" in v6(report).checked


def test_a_moved_run_directory_passes(run: ScoredRun) -> None:
    moved = run.run_dir.with_name("moved")
    run.run_dir.rename(moved)
    relocated = ScoredRun(env=run.env, layout=RunLayout(moved), behavior=run.behavior)
    assert_passes(relocated.verify(), "V6")


def test_a_run_moved_away_from_its_corpus_passes_with_the_corpus_named(
    run: ScoredRun, tmp_path: Path
) -> None:
    moved = tmp_path / "elsewhere" / "deeper" / "run"
    moved.parent.mkdir(parents=True)
    run.run_dir.rename(moved)
    relocated = ScoredRun(env=run.env, layout=RunLayout(moved), behavior=run.behavior)
    assert_passes(relocated.verify(corpus_manifest=run.env.corpus.path), "V6")


def test_a_run_of_the_baselines_alone_passes(tmp_path: Path) -> None:
    assert_passes(scored(tmp_path, engines=("empty", "raw-text")).verify(), "V6")


def test_a_corpus_of_one_document_passes(tmp_path: Path) -> None:
    report = make_scored_run(
        tmp_path, docs=1, engines=WITH_BASELINES, behavior=baseline_behavior, metrics=ALL_METRICS
    ).verify()
    assert_passes(report, "V6")
    assert "5 bound(s) judged on 1 document(s) x 1 repetition(s)" in v6(report).checked


def with_a_table(doc_id: str) -> DocTree:
    """The document of :func:`support.factories.doc_tree`, followed by a table of two rows."""
    tree = plain_doc_tree(doc_id).model_dump(mode="json")
    tree["blocks"].append(
        {
            "type": "table",
            "rows": [
                {
                    "cells": [
                        {
                            "inlines": [{"type": "text", "text": f"Item of {doc_id}"}],
                            "is_header": True,
                        },
                        {"inlines": [{"type": "text", "text": "Count"}], "is_header": True},
                    ]
                },
                {
                    "cells": [
                        {"inlines": [{"type": "text", "text": "Apples"}]},
                        {"inlines": [{"type": "text", "text": "3"}]},
                    ]
                },
            ],
        }
    )
    return DocTree.model_validate(tree)


def table_outputs(raw_text_table: bool) -> Behavior:
    """Faithful conversions of :func:`with_a_table` next to the baselines.

    raw-text dumps the cells as paragraphs; with ``raw_text_table`` it writes
    the table as a pipe table instead, which a text dump cannot do.
    """

    def behavior(request: ContainerRequest) -> FakeBehavior:
        doc_id = doc_of(request)
        table = f"| Item of {doc_id} | Count |\n|---|---|\n| Apples | 3 |\n"
        cells = f"Item of {doc_id}\n\nCount\n\nApples\n\n3\n"
        outputs = {
            "empty": "",
            "raw-text": text_dump(doc_id) + "\n" + (table if raw_text_table else cells),
        }
        return ok(outputs.get(engine_of(request), markdown_for(doc_id) + "\n" + table))

    return behavior


@pytest.fixture
def tables(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every document of the corpora written from here on ends with a table."""
    monkeypatch.setattr(factories, "doc_tree", with_a_table)


@pytest.mark.usefixtures("tables")
def test_a_corpus_with_tables_passes_with_every_bound_judged(tmp_path: Path) -> None:
    report = scored(tmp_path, table_outputs(raw_text_table=False), repetitions=2).verify()
    assert_passes(report, "V6")
    # empty: every metric but the two recalls, 9; raw-text: text_f1, heading_f1,
    # table_cell_f1 and the four field-standard table metrics, 7; the oracle like empty.
    assert v6(report).checked == (
        "baselines in the run: empty/default, raw-text/default; 16 bound(s) judged on 6 "
        "document(s) x 2 repetition(s); the oracle row: 9 bound(s) judged; nothing to judge (the "
        "metric applies to no document) for empty/default region_recall, "
        "empty/default footnote_recall, raw-text/default region_recall, "
        "raw-text/default footnote_recall"
    )


@pytest.mark.usefixtures("tables")
def test_a_raw_text_baseline_that_writes_tables_leaves_its_bound(tmp_path: Path) -> None:
    text = findings(scored(tmp_path, table_outputs(raw_text_table=True)))
    assert (
        "the baseline raw-text/default leaves its bound on table_cell_f1: its mean over 6 "
        f"document(s) is 1.0, SPEC 3.7 requires at most 0: {SUSPECT}"
    ) in text


def test_a_metric_without_a_scorer_is_left_to_v5_and_not_quoted(run: ScoredRun) -> None:
    """No scorer can have scored it, so no bound on it can be judged (V5 fails such a run)."""
    rewrite_run_spec(
        run, lambda spec: spec.replace("  - teds_policy\n", f"  - teds_policy\n  - {SENTINEL}\n")
    )
    report = run.verify()
    assert_passes(report, "V6")
    assert SENTINEL not in v6(report).checked


def test_a_resumed_run_passes(tmp_path: Path) -> None:
    env = make_run_env(tmp_path, docs=DOCS, engines=WITH_BASELINES, metrics=ALL_METRICS)
    seen = 0

    def interrupted(request: ContainerRequest) -> FakeBehavior:
        nonlocal seen
        seen += 1
        return runtime_failure() if seen == 9 else baseline_behavior(request)

    run_dir = tmp_path / "runs" / "resumed"
    with pytest.raises(RunError):
        env.execute(FakeRuntime(interrupted), run_dir=run_dir)
    outcome = env.execute(FakeRuntime(baseline_behavior), run_dir=run_dir)
    assert outcome.complete
    assert outcome.skipped == 8
    score_run(run_dir)
    report_run(run_dir)
    resumed = ScoredRun(env=env, layout=RunLayout(run_dir), behavior=baseline_behavior)
    assert_passes(resumed.verify(), "V6")


# ---------------------------------------------------------------------------
# Damaged files: V6 fails, never raises, never hangs, never quotes
# ---------------------------------------------------------------------------

#: Eight tebibytes: under the 16 TiB at which ext4 refuses a file. As a sparse file it takes no
#: space and would take hours to read.
HUGE = 1 << 43

SECONDS = 10.0


def _missing(path: Path) -> None:
    path.unlink()


def _directory(path: Path) -> None:
    path.unlink()
    (path / "inside").mkdir(parents=True)


def _garbage(path: Path) -> None:
    path.write_bytes(b"\xff\xfe{" + SENTINEL.encode() + b": [" + SENTINEL.encode())


def _wrong_shape(path: Path) -> None:
    path.write_text(f'{{"api_token": ["{SENTINEL}"]}}\n', encoding="utf-8")


def _fifo(path: Path) -> None:
    path.unlink()
    os.mkfifo(path)


def _huge(path: Path) -> None:
    path.unlink()
    with path.open("wb") as handle:
        handle.truncate(HUGE)


DAMAGE: dict[str, Callable[[Path], None]] = {
    "missing": _missing,
    "directory": _directory,
    "garbage": _garbage,
    "wrong-shape": _wrong_shape,
    "fifo": _fifo,
    "huge": _huge,
}


def timed(run: ScoredRun) -> VerifyReport:
    started = time.process_time()
    report = run.verify()
    elapsed = time.process_time() - started
    assert elapsed < SECONDS, f"verify took {elapsed:.1f} s"
    assert SENTINEL not in " ".join(v6(report).findings)
    return report


@pytest.mark.parametrize("damage", sorted(DAMAGE))
@pytest.mark.parametrize("name", ["run.yaml", "run.json", "attempts.jsonl", "scores.jsonl"])
def test_a_damaged_run_file_fails_without_echo(run: ScoredRun, name: str, damage: str) -> None:
    DAMAGE[damage](run.run_dir / name)
    report = timed(run)
    assert "V6" in report.failed_ids
    assert "cannot judge the baselines: " in " ".join(v6(report).findings)


@pytest.mark.parametrize("damage", ["missing", "garbage"])
def test_a_damaged_corpus_manifest_fails_without_echo(run: ScoredRun, damage: str) -> None:
    DAMAGE[damage](run.env.corpus.path)
    report = timed(run)
    assert "V6" in report.failed_ids
    assert "cannot judge the baselines: corpus manifest" in " ".join(v6(report).findings)


@pytest.mark.parametrize("damage", sorted(DAMAGE))
def test_an_unreadable_report_is_not_a_finding_of_v6(run: ScoredRun, damage: str) -> None:
    """Rule 6 compares the report only where it can be read; V4 requires the report."""
    DAMAGE[damage](run.layout.report_json)
    assert_passes(timed(run), "V6")


def test_an_unreadable_report_does_not_hide_a_bound_that_is_left(suspect: ScoredRun) -> None:
    suspect.layout.report_json.unlink()
    text = findings(suspect)
    assert "leaves its bound on heading_f1" in text
    assert "report.json" not in text


@pytest.mark.parametrize("damage", sorted(DAMAGE))
def test_a_damaged_oracle_file_fails_without_echo(run: ScoredRun, damage: str) -> None:
    """Rule 7 (decision D3): an oracle row that cannot be read is no oracle row."""
    DAMAGE[damage](run.layout.oracle)
    report = timed(run)
    assert "V6" in report.failed_ids
    assert "the run has no oracle row: " in " ".join(v6(report).findings)


# ---------------------------------------------------------------------------
# Decision D2: raw-text's bounds on the two recall metrics
# ---------------------------------------------------------------------------


def with_furniture(doc_id: str) -> DocTree:
    """The document of :func:`support.factories.doc_tree` with a header, a footer and a note."""
    tree = plain_doc_tree(doc_id).model_dump(mode="json")
    tree["blocks"][1]["inlines"].append({"type": "footnote_ref", "id": "n1"})
    note = {"type": "text", "text": f"Note on {doc_id}."}
    tree["footnotes"] = [
        {"type": "footnote", "id": "n1", "blocks": [{"type": "paragraph", "inlines": [note]}]}
    ]
    tree["regions"] = [
        {
            "type": "region",
            "kind": kind,
            "blocks": [
                {"type": "paragraph", "inlines": [{"type": "text", "text": f"{kind} of {doc_id}"}]}
            ],
        }
        for kind in ("header", "footer")
    ]
    return DocTree.model_validate(tree)


def furniture_outputs(raw_text_furniture: bool) -> Behavior:
    """Faithful conversions of :func:`with_furniture` next to the baselines.

    raw-text dumps the body, then the note, then the header and footer texts, as its
    definition says (ADR 0009); without ``raw_text_furniture`` it leaves them out.
    """

    def behavior(request: ContainerRequest) -> FakeBehavior:
        doc_id = doc_of(request)
        furniture = f"Note on {doc_id}.\n\nheader of {doc_id}\n\nfooter of {doc_id}\n"
        faithful = (
            f"header of {doc_id}\n\n# Title of {doc_id}\n\nFirst paragraph of {doc_id}.[^n1]\n\n"
            f"Second paragraph of {doc_id}.\n\nfooter of {doc_id}\n\n[^n1]: Note on {doc_id}.\n"
        )
        dump = text_dump(doc_id) + ("\n" + furniture if raw_text_furniture else "")
        return ok({"empty": "", "raw-text": dump}.get(engine_of(request), faithful))

    return behavior


@pytest.fixture
def furniture(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every document of the corpora written from here on has a header, a footer and a note."""
    monkeypatch.setattr(factories, "doc_tree", with_furniture)


@pytest.mark.usefixtures("furniture")
def test_a_raw_text_dump_with_every_header_footer_and_note_keeps_its_recall_bounds(
    tmp_path: Path,
) -> None:
    """Decision D2: the control for the test below."""
    report = scored(tmp_path, furniture_outputs(raw_text_furniture=True)).verify()
    assert_passes(report, "V6")
    assert v6(report).checked == (
        "baselines in the run: empty/default, raw-text/default; 9 bound(s) judged on 6 "
        "document(s) x 1 repetition(s); the oracle row: 5 bound(s) judged; nothing to judge "
        "(the metric applies to no document) for empty/default table_cell_f1, "
        "empty/default teds_policy, empty/default teds, empty/default teds_s, "
        "empty/default grits_con, empty/default grits_top, raw-text/default table_cell_f1, "
        "raw-text/default teds, raw-text/default teds_s, raw-text/default grits_con, "
        "raw-text/default grits_top"
    )


@pytest.mark.usefixtures("furniture")
def test_a_raw_text_baseline_that_drops_headers_footers_and_notes_leaves_its_bounds(
    tmp_path: Path,
) -> None:
    """Decision D2: raw-text must find at least 0.9 of the header, footer and note texts."""
    text = findings(scored(tmp_path, furniture_outputs(raw_text_furniture=False)))
    for metric in ("region_recall", "footnote_recall"):
        assert (
            f"the baseline raw-text/default leaves its bound on {metric}: its mean over 6 "
            f"document(s) is 0.0, SPEC 3.7 requires at least 0.9: {SUSPECT}"
        ) in text


# ---------------------------------------------------------------------------
# The oracle row (decision D3; question Q119: oracle.jsonl)
# ---------------------------------------------------------------------------


def test_a_healthy_run_judges_the_oracles_bounds(run: ScoredRun) -> None:
    report = run.verify()
    assert_passes(report, "V6")
    assert "; the oracle row: 3 bound(s) judged" in v6(report).checked


def test_an_oracle_row_at_0_98_fails_v6(run: ScoredRun) -> None:
    """Rule 9: the bound of decision D3 is at least 0.99. Rule 8 sees the edit as well."""

    def lower(records: list[Json]) -> list[Json]:
        for record in records:
            record["metrics"]["text_f1"].update(value=0.98)
        return records

    edit_jsonl(run.layout.oracle, lower)
    text = findings(run)
    assert (
        "the oracle row leaves its bound on text_f1: its mean over 6 document(s) is 0.98, "
        "decision D3 requires at least 0.99: the scorers are suspect"
    ) in text
    assert "oracle.jsonl is not what scoring every document's reference rendering" in text


def test_a_rendering_the_scorers_mark_down_fails_v6_although_the_file_is_honest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Rule 9 alone: the oracle falls below its bound when scoring and again when verifying,
    so the stored row is what the scorers give and only the bound shows the defect."""
    original = oracle_module.render_reference_markdown

    def lossy(tree: DocTree) -> str:
        return original(tree).replace("Second paragraph", "")

    monkeypatch.setattr(oracle_module, "render_reference_markdown", lossy)
    text = findings(scored(tmp_path))
    assert "the oracle row leaves its bound on text_f1: its mean over 6 document(s) is 0." in text
    assert "oracle.jsonl is not what scoring" not in text


def test_a_missing_oracle_row_fails_v6(run: ScoredRun) -> None:
    run.layout.oracle.unlink()
    assert (
        "the run has no oracle row: oracle.jsonl is missing: run `docularity score`. Without it "
        "the scorers are not shown to give the ground truth's own rendering its full score "
        "(decision D3)"
    ) in findings(run)


def test_an_oracle_record_too_few_fails_v6(run: ScoredRun) -> None:
    edit_jsonl(run.layout.oracle, lambda records: records[:-1])
    assert "1 document(s) without an oracle record: oracle/default/beta-doc-2#0" in findings(run)


def test_an_oracle_record_repeated_fails_v6(run: ScoredRun) -> None:
    edit_jsonl(run.layout.oracle, lambda records: [*records, records[0]])
    assert (
        "1 document(s) with more than one oracle record: oracle/default/alpha-doc-0#0"
    ) in findings(run)


def test_an_oracle_record_for_no_document_fails_v6(run: ScoredRun) -> None:
    edit_jsonl(
        run.layout.oracle, lambda records: [*records, {**records[0], "doc_id": "phantom-doc"}]
    )
    assert (
        "1 oracle record(s) that match no document of the manifest: oracle/default/phantom-doc#0"
    ) in findings(run)


def test_an_oracle_that_differs_from_the_recomputation_within_its_bound_fails_v6(
    run: ScoredRun,
) -> None:
    """Rule 8 alone: one document nudged to 0.995 keeps the mean above 0.99."""

    def nudge(records: list[Json]) -> list[Json]:
        records[0]["metrics"]["text_f1"].update(value=0.995)
        return records

    edit_jsonl(run.layout.oracle, nudge)
    text = findings(run)
    assert "oracle.jsonl is not what scoring every document's reference rendering again" in text
    assert "leaves its bound" not in text


def test_a_report_that_calls_a_violated_oracle_bound_kept_is_caught(run: ScoredRun) -> None:
    """Rule 10: the oracle row is edited down, the report still says it keeps its bound."""

    def lower(records: list[Json]) -> list[Json]:
        for record in records:
            record["metrics"]["text_f1"].update(value=0.5)
        return records

    edit_jsonl(run.layout.oracle, lower)
    assert (
        "report.json says the oracle row keeps its bound on text_f1, but its scores give a "
        "mean of 0.5, which leaves it"
    ) in findings(run)


# ---------------------------------------------------------------------------
# A metric where lower is better (question S15-Q4, decided (a) on 2026-12-05)
#
# SPEC 3.7 bounds `empty` on every metric and the oracle on every metric. Read in a metric's
# direction, `empty` stays within 0.01 of the worst value and the oracle within 0.01 of the
# best: for a distance, at least 0.99 and at most 0.01.
# ---------------------------------------------------------------------------

WITH_A_DISTANCE = (*ALL_METRICS, DISTANCE)


@pytest.fixture
def distance_run(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> ScoredRun:
    register(monkeypatch)
    healthy = scored(tmp_path, metrics=WITH_A_DISTANCE)
    assert_passes(healthy.verify(), "V6")
    return healthy


type _Shown = tuple[str, float, float | None, bool | None]


def _checks(run: ScoredRun, adapter: str) -> dict[str, _Shown]:
    """The bound checks the report shows for a baseline or the oracle: kind, limit, observed,
    within."""
    report = Report.model_validate_json(run.layout.report_json.read_bytes())
    rows = {row.adapter: row.checks for row in report.baselines}
    checks = report.oracle.checks if adapter == ORACLE else rows[adapter]
    return {c.metric: (c.kind, c.limit, c.observed, c.within) for c in checks}


def test_the_bounds_on_a_distance_are_read_in_its_direction(distance_run: ScoredRun) -> None:
    report = distance_run.verify()
    assert "; the oracle row: 4 bound(s) judged" in v6(report).checked
    assert _checks(distance_run, "empty")[DISTANCE] == ("at least", 0.99, 1.0, True)
    assert _checks(distance_run, "empty")["text_f1"] == ("at most", 0.01, 0.0, True)
    assert _checks(distance_run, ORACLE)[DISTANCE] == ("at most", 0.01, 0.0, True)
    assert _checks(distance_run, ORACLE)["text_f1"] == ("at least", 0.99, 1.0, True)
    # raw-text is bounded on the metrics SPEC 3.7 and decision D2 name, and on no other.
    assert DISTANCE not in _checks(distance_run, "raw-text")


def test_a_distance_registered_the_wrong_way_round_leaves_both_bounds(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A similarity under a name that says lower is better: the empty output scores its best
    value and the reference rendering its worst. Read in the registered direction, both the
    floor and the ceiling are left."""
    register(monkeypatch, BACKWARDS_SCORER)
    text = findings(scored(tmp_path, metrics=WITH_A_DISTANCE))
    assert (
        f"the baseline empty/default leaves its bound on {DISTANCE}: its mean over 6 "
        f"document(s) is 0.0, SPEC 3.7 requires at least 0.99: {SUSPECT}"
    ) in text
    assert (
        f"the oracle row leaves its bound on {DISTANCE}: its mean over 6 document(s) is 1.0, "
        f"decision D3 requires at most 0.01: {SUSPECT}"
    ) in text


def test_a_document_without_an_oracle_record_counts_at_the_distances_worst_value(
    distance_run: ScoredRun,
) -> None:
    """Rule 9 counts a document without a usable oracle record at the metric's worst value. At
    0 it would count as a perfect distance and keep the bound; at 1 it leaves it."""
    edit_jsonl(
        distance_run.layout.oracle,
        lambda records: [r for r in records if r["doc_id"] != "alpha-doc-0"],
    )
    text = findings(distance_run)
    for metric, mean, bound in (
        (DISTANCE, "0.16666666666666666", "at most 0.01"),
        ("text_f1", "0.8333333333333334", "at least 0.99"),
    ):
        assert (
            f"the oracle row leaves its bound on {metric}: its mean over 6 document(s) is "
            f"{mean}, decision D3 requires {bound}: {SUSPECT}"
        ) in text


def test_a_failed_empty_attempt_counts_at_each_metrics_worst_value(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A failure of `empty` keeps both its bounds, the distance's and text_f1's alike, since it
    scores the worst value of each: rule 3 catches it, never a bound read in one direction."""
    register(monkeypatch)
    failing = scored(
        tmp_path, except_for("empty", on_docs(timeout(), "beta-doc-1")), metrics=WITH_A_DISTANCE
    )
    text = findings(failing)
    assert "1 failed attempt(s) of the baseline empty/default: " in text
    assert FAILED in text
    assert "leaves its bound" not in text
