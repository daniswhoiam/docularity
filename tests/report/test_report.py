"""Reports: deterministic, complete, and without a winner (SPEC 3.9, principle 7)."""

from __future__ import annotations

import json
import math
import re
import shutil
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from docularity.adapters.runtime import ContainerRequest
from docularity.corpus.tree import DocTree
from docularity.report.build import ReportError, build_report, load_scores, report_run
from docularity.report.markdown import (
    format_difference,
    format_interval,
    format_rate,
    format_score,
    render_markdown,
)
from docularity.report.model import Report
from docularity.runner.context import load_run
from docularity.runner.layout import RunLayout
from docularity.scoring.aggregate import GroupAggregate, PairwiseMetric
from docularity.scoring.bootstrap import (
    BOOTSTRAP_RESAMPLES,
    BOOTSTRAP_SEED,
    BOOTSTRAP_VERSION,
    Interval,
    PairedDifference,
    mean_interval,
    paired_difference,
)
from docularity.scoring.records import read_scores
from docularity.scoring.reference_markdown import render_reference_markdown
from docularity.scoring.registry import SCORERS, Direction, Family
from docularity.scoring.run import score_run
from support.factories import make_run_env
from support.fake_runtime import FakeBehavior, FakeRuntime, doc_of, engine_of, ok_markdown, timeout
from support.generated_run import entry_of, make_paired_run, pin_ground_truth, repin_manifest
from support.pipeline import (
    ALL_METRICS,
    FIELD_METRICS,
    SLICE_ONE_METRICS,
    WITH_BASELINES,
    ScoredRun,
    assert_passes,
    baseline_behavior,
    edit_json,
    edit_jsonl,
    is_attempt,
    make_scored_run,
    structured_baseline_behavior,
)
from support.tables import document, paragraph, pipe_table, table


@pytest.fixture
def run(tmp_path: Path) -> ScoredRun:
    return make_scored_run(tmp_path)


def report_of(run: ScoredRun) -> Report:
    return Report.model_validate_json(run.layout.report_json.read_bytes())


def test_markdown_is_rendered_from_the_report_model_alone(run: ScoredRun) -> None:
    assert render_markdown(report_of(run)) == run.layout.report_md.read_text(encoding="utf-8")


def test_report_lists_every_engine_metric_and_failure(run: ScoredRun) -> None:
    markdown = run.layout.report_md.read_text(encoding="utf-8")
    for heading in (
        "## Engines",
        "## By category",
        "### prose (3 documents)",
        "### tables-simple (3 documents)",
        "## Pairwise differences",
        "## Baselines",
        "## Attempt outcomes",
        "## Receipt",
        "## Known limitations",
    ):
        assert heading in markdown
    # The Engines table leads with the adapter and its config (question S15-Q7).
    assert (
        "| steady (default) | steady-engine | 1.0 | 0.0% (0/6) | 0.0% (0/6) "
        "| 1.0000 [1.000, 1.000] |" in markdown
    )
    assert "66.7% (4/6)" in markdown
    assert "| shaky (default) | 6 | 2 | 1 | 1 | 1 | 1 |" in markdown


def tables_by_section(markdown: str) -> dict[str, list[list[str]]]:
    """The first cell of every data row of each table, by the heading above the tables.

    A section can hold more than one table: one per family of metrics (question S15-Q7). Each
    table is one list, in the order the tables stand; its header row is left out.
    """
    tables: dict[str, list[list[str]]] = {}
    heading = ""
    in_table = False
    for line in markdown.splitlines():
        if line.startswith("#"):
            heading = line.lstrip("#").strip()
            in_table = False
        elif line.startswith("|") and heading:
            if not in_table:
                # The header row opens a table; it is not a data row.
                tables.setdefault(heading, []).append([])
                in_table = True
            elif line.startswith("| "):  # the separator row starts with "|-", not "| "
                tables[heading][-1].append(line[2:].split(" | ", 1)[0])
        else:
            in_table = False
    return tables


def assert_every_engine_table_in_order(markdown: str, adapters: list[str]) -> None:
    tables = tables_by_section(markdown)
    per_engine = [
        name for name in tables if name not in ("Pairwise differences", "Baselines", "Oracle")
    ]
    assert {"Engines", "Attempt outcomes", "Receipt"} <= set(per_engine)
    assert any(name.endswith("documents)") for name in per_engine)
    for name in per_engine:
        assert tables[name], name
        for rows in tables[name]:
            assert rows == [f"{adapter} (default)" for adapter in adapters], name


@pytest.mark.parametrize("order", [("shaky", "steady"), ("steady", "shaky")])
def test_engines_appear_in_run_spec_order_not_by_score(
    tmp_path: Path, order: tuple[str, str]
) -> None:
    run = make_scored_run(tmp_path, engines=order)
    assert [engine.adapter for engine in report_of(run).engines] == list(order)
    assert_every_engine_table_in_order(run.layout.report_md.read_text(encoding="utf-8"), [*order])


def test_scores_that_are_not_monotonic_in_spec_order_keep_spec_order(run: ScoredRun) -> None:
    """Middle engine best, last engine worst: no sort by score in either direction fits."""
    base = report_of(run)
    template = base.engines[0]
    receipt_template = base.receipt.engines[0]
    adapters = ["middling", "best", "worst"]
    means = {"middling": 0.5, "best": 1.0, "worst": 0.0}

    def scored(group: GroupAggregate, mean: float) -> GroupAggregate:
        metrics = {
            name: aggregate.model_copy(update={"mean": mean})
            for name, aggregate in group.metrics.items()
        }
        return group.model_copy(update={"metrics": metrics})

    engines = tuple(
        template.model_copy(
            update={
                "adapter": adapter,
                "engine": f"{adapter}-engine",
                "overall": scored(template.overall, means[adapter]),
                "by_category": {
                    category: scored(group, means[adapter])
                    for category, group in template.by_category.items()
                },
            }
        )
        for adapter in adapters
    )
    receipt = base.receipt.model_copy(
        update={
            "engines": tuple(
                receipt_template.model_copy(update={"adapter": adapter, "engine": f"{adapter}"})
                for adapter in adapters
            )
        }
    )
    report = base.model_copy(update={"engines": engines, "receipt": receipt})
    assert_every_engine_table_in_order(render_markdown(report), adapters)


#: The titles of the two families' tables (question S15-Q7): the only bold text of a report.
FAMILY_TITLES = ("docularity metrics", "Field-standard metrics")


def test_report_has_no_composite_score_and_names_no_winner(
    run: ScoredRun, with_baselines: ScoredRun
) -> None:
    """Both families of metrics, in the second run, are held to it alike."""
    for scored in (run, with_baselines):
        markdown = scored.layout.report_md.read_text(encoding="utf-8").lower()
        for word in ("winner", "rank #", "leaderboard", "overall score", "composite score:"):
            assert word not in markdown
        # "best" names a metric's best value only (the oracle's bound, S15-Q4), never an engine.
        assert "best value" in markdown
        assert "best" not in markdown.replace("best value", "")
        assert "no composite score and no ranking" in markdown
        # Nothing is highlighted: the only bold text is the title above each family's table.
        unbolded = markdown
        for title in FAMILY_TITLES:
            unbolded = unbolded.replace(f"**{title.lower()}**", "")
        assert "**" not in unbolded


def test_report_contains_no_host_paths_or_generation_time(run: ScoredRun, tmp_path: Path) -> None:
    for path in (run.layout.report_md, run.layout.report_json):
        text = path.read_text(encoding="utf-8")
        assert str(tmp_path) not in text
        assert str(Path.home()) not in text


def test_known_limitations_follow_the_run(run: ScoredRun) -> None:
    limitations = " ".join(report_of(run).known_limitations)
    assert "single producer (test-factory)" in limitations
    assert "did not run from a git checkout" in limitations
    assert "No confidence intervals yet" not in limitations
    assert "Confidence intervals describe one thing" in limitations
    assert "does not include every baseline adapter (missing: empty, raw-text)" in limitations
    # Two categories in this corpus, so the single-category note must be absent.
    assert "single category" not in limitations


def test_a_run_that_leaves_metrics_out_says_which(run: ScoredRun) -> None:
    """The run of this fixture computes text_f1 only."""
    limitations = " ".join(report_of(run).known_limitations)
    assert (
        "does not compute every metric of this version of the harness "
        "(missing: region_recall, footnote_recall, heading_f1, table_cell_f1, teds_policy, "
        "ned, teds, teds_s, grits_con, grits_top). "
        "What they would show"
    ) in limitations
    # Nothing is said about metrics the report does not show.
    assert "compares cells at fixed positions" not in limitations
    assert "secondary metric" not in limitations
    assert "field-standard metrics (" not in limitations
    assert "averaged over reference tables" not in limitations
    assert "`ned` compares" not in limitations
    markdown = run.layout.report_md.read_text(encoding="utf-8")
    assert "every engine of the run, every metric the run computed and every failure" in markdown


def test_a_run_with_every_metric_explains_the_table_metrics(with_baselines: ScoredRun) -> None:
    limitations = " ".join(report_of(with_baselines).known_limitations)
    assert "does not compute every metric" not in limitations
    assert "`table_cell_f1` compares cells at fixed positions" in limitations
    assert "`teds_policy` measures tables by edit distance. It is a secondary metric" in limitations


def failing_empty_baseline(request: ContainerRequest) -> FakeBehavior:
    """Everything as SPEC 3.7 expects, except that the empty baseline times out everywhere."""
    if engine_of(request) == "empty":
        return timeout()
    return baseline_behavior(request)


#: What the report says a failed attempt of a baseline scores (question S15-Q4).
FAILED_BASELINE_NOTE = (
    "A failed attempt scores the worst value of every metric without any scorer running"
)


def test_a_baseline_that_failed_is_not_shown_as_vouching_for_the_scorers(tmp_path: Path) -> None:
    """Failed attempts score each metric's worst value (S15-Q4), which is inside every bound of
    the empty baseline: at most 0.01 where higher is better, at least 0.99 where lower is."""
    run = make_scored_run(
        tmp_path, engines=WITH_BASELINES, behavior=failing_empty_baseline, metrics=ALL_METRICS
    )
    report = report_of(run)
    empty = report.baselines[0]
    assert empty.adapter == "empty"
    assert all(check.within is not False for check in empty.checks)
    said = (
        f"`empty` failed on 6 of its 6 attempts. {FAILED_BASELINE_NOTE}, so the rows above say "
        "nothing about the scorers."
    )
    assert said in run.layout.report_md.read_text(encoding="utf-8")
    limitations = " ".join(report.known_limitations)
    assert "The baseline `empty` failed on 6 of its 6 attempts." in limitations
    assert "The baseline `raw-text` failed" not in limitations


def test_a_baseline_without_failures_gets_no_such_note(with_baselines: ScoredRun) -> None:
    markdown = with_baselines.layout.report_md.read_text(encoding="utf-8")
    assert FAILED_BASELINE_NOTE not in markdown
    assert "failed on" not in " ".join(report_of(with_baselines).known_limitations)


def test_default_configurations_are_stated_only_when_every_engine_ran_one(run: ScoredRun) -> None:
    limitations = report_of(run).known_limitations
    assert (
        "Engines run with their documented default configuration only. No engine was tuned."
        in limitations
    )


def test_a_non_default_configuration_is_named_and_nothing_claims_otherwise(
    tmp_path: Path,
) -> None:
    run = make_scored_run(tmp_path, engines=("steady", ("shaky", "tuned"), ("steady", "fast")))
    limitations = report_of(run).known_limitations
    text = " ".join(limitations)
    assert "No engine was tuned" not in text
    assert "default configuration only" not in text
    assert (
        "Not every engine ran its documented default configuration: shaky ran config 'tuned', "
        "steady ran config 'fast'. Their results describe that configuration, not the "
        "engine's defaults."
    ) in limitations
    assert "shaky (tuned)" in run.layout.report_md.read_text(encoding="utf-8")


def test_number_formats_are_fixed() -> None:
    assert format_interval(Interval(low=0.12345, high=0.98765)) == "[0.123, 0.988]"
    assert format_interval(Interval(low=-0.00001, high=0.0), signed=True) == "[+0.000, +0.000]"
    assert format_interval(Interval(low=-0.25, high=0.5), signed=True) == "[-0.250, +0.500]"
    difference = PairedDifference(mean=-0.00001, interval=Interval(low=-0.1, high=0.1))
    assert format_difference(PairwiseMetric(n_docs=3, n_samples=3, difference=difference)) == (
        "+0.0000 [-0.100, +0.100]"
    )
    assert format_difference(PairwiseMetric(n_docs=0, n_samples=0, difference=None)) == "n/a"
    assert format_score(1.0) == "1.0000"
    assert format_score(0.123456) == "0.1235"
    assert format_score(None) == "n/a"
    assert format_rate(0, 6) == "0.0% (0/6)"
    assert format_rate(4, 6) == "66.7% (4/6)"
    assert format_rate(0, 0) == "n/a"


def test_report_json_round_trips(run: ScoredRun) -> None:
    report = report_of(run)
    assert Report.model_validate(report.model_dump(mode="json")) == report
    assert report.corpus.categories == {"prose": 3, "tables-simple": 3}
    assert report.receipt.scoring is not None
    assert re.fullmatch(r"\d{8}T\d{6}Z-[0-9a-f]{8}", report.run_id)


# ---------------------------------------------------------------------------
# Refusals: a report is never built from inconsistent inputs
# ---------------------------------------------------------------------------


def test_an_unscored_run_cannot_be_reported(run: ScoredRun) -> None:
    run.layout.scores.unlink()
    with pytest.raises(ReportError, match="has not been scored"):
        report_run(run.run_dir)


def test_a_receipt_without_scoring_part_cannot_be_reported(run: ScoredRun) -> None:
    edit_json(run.layout.receipt, lambda receipt: receipt.update(scoring=None))
    with pytest.raises(ReportError, match="has not been scored"):
        report_run(run.run_dir)


def test_a_missing_score_record_is_refused(run: ScoredRun) -> None:
    edit_jsonl(
        run.layout.scores,
        lambda records: [r for r in records if not is_attempt(r, "shaky", "beta-doc-0")],
    )
    with pytest.raises(ReportError, match="has 0 score records"):
        report_run(run.run_dir)


def test_a_score_record_contradicting_the_attempt_log_is_refused(run: ScoredRun) -> None:
    def relabel(records: list[dict[str, object]]) -> list[dict[str, object]]:
        target = next(r for r in records if is_attempt(r, "shaky", "beta-doc-0"))
        target["status"] = "error"
        return records

    edit_jsonl(run.layout.scores, relabel)
    with pytest.raises(ReportError, match="says 'error' but the attempt log says 'timeout'"):
        report_run(run.run_dir)


def test_a_score_record_of_another_run_is_refused(run: ScoredRun) -> None:
    def foreign(records: list[dict[str, object]]) -> list[dict[str, object]]:
        target = next(r for r in records if is_attempt(r, "shaky", "alpha-doc-1"))
        target["run_id"] = "20000101T000000Z-deadbeef"
        return records

    edit_jsonl(run.layout.scores, foreign)
    with pytest.raises(ReportError, match="belongs to another run"):
        report_run(run.run_dir)


def _directory(path: Path) -> None:
    path.unlink()
    path.mkdir()


def _undecodable(path: Path) -> None:
    path.write_bytes(b'{"run_id": "\xff"}\n')


@pytest.mark.parametrize("damage", [_directory, _undecodable], ids=["directory", "undecodable"])
def test_damaged_scores_are_refused_cleanly(run: ScoredRun, damage: Callable[[Path], None]) -> None:
    damage(run.layout.scores)
    with pytest.raises(ReportError):
        report_run(run.run_dir)


def test_build_report_is_a_pure_function_of_its_inputs(run: ScoredRun) -> None:
    context = load_run(run.run_dir)
    scores = load_scores(context)
    assert build_report(context, scores) == build_report(context, list(reversed(scores)))


# ---------------------------------------------------------------------------
# Confidence intervals and pairwise differences (SPEC 3.5, 3.9)
# ---------------------------------------------------------------------------


def document_values(run: ScoredRun, engine: str, metric: str = "text_f1") -> list[float]:
    """One engine's stored scores, one per document in manifest order (one repetition)."""
    values: list[float] = []
    for record in read_scores(run.layout.scores):
        value = record.metrics[metric].value
        if record.engine == engine and value is not None:
            values.append(value)
    return values


def test_every_mean_in_the_report_carries_its_interval(run: ScoredRun) -> None:
    report = report_of(run)
    shaky = report.engines[1]
    # shaky: one perfect document, one half document, four failures.
    values = document_values(run, "shaky")
    assert values[0] == 1.0
    assert 0.0 < values[1] < 1.0
    assert values[2:] == [0.0, 0.0, 0.0, 0.0]
    shown = shaky.overall.metrics["text_f1"]
    assert shown.interval == mean_interval(values)
    assert shaky.by_category["prose"].metrics["text_f1"].interval == mean_interval(values[:3])
    for engine in report.engines:
        for group in (engine.overall, *engine.by_category.values()):
            for aggregate in group.metrics.values():
                assert (aggregate.interval is None) == (aggregate.mean is None)


def test_the_report_states_how_its_intervals_were_computed(run: ScoredRun) -> None:
    report = report_of(run)
    assert report.bootstrap.version == BOOTSTRAP_VERSION
    assert (report.bootstrap.resamples, report.bootstrap.seed) == (10_000, 20260101)
    assert (BOOTSTRAP_RESAMPLES, BOOTSTRAP_SEED) == (10_000, 20260101)
    assert report.bootstrap.confidence == 0.95
    markdown = run.layout.report_md.read_text(encoding="utf-8")
    assert (
        "- Confidence intervals: percentile bootstrap, 10000 resamples of trees, "
        "seed 20260101, 95 % (bootstrap version 2)"
    ) in markdown
    assert "95 % confidence interval of the mean" in markdown


def test_pairwise_differences_are_reported_for_every_pair_in_run_spec_order(
    tmp_path: Path,
) -> None:
    run = make_scored_run(tmp_path, engines=("shaky", "steady", ("steady", "fast")))
    report = report_of(run)
    assert [
        (pair.engine, pair.config, pair.other_engine, pair.other_config) for pair in report.pairwise
    ] == [
        ("shaky", "default", "steady", "default"),
        ("shaky", "default", "steady", "fast"),
        ("steady", "default", "steady", "fast"),
    ]
    markdown = run.layout.report_md.read_text(encoding="utf-8")
    # The run computes text_f1 only: one family, one table.
    assert tables_by_section(markdown)["Pairwise differences"] == [
        [
            "shaky (default) - steady (default)",
            "shaky (default) - steady (fast)",
            "steady (default) - steady (fast)",
        ]
    ]
    # Two engines that convert everything alike differ by exactly nothing.
    assert "| steady (default) - steady (fast) | +0.0000 [+0.000, +0.000] |" in markdown


def test_a_pairwise_difference_is_paired_over_the_same_documents(run: ScoredRun) -> None:
    (pair,) = report_of(run).pairwise
    steady = document_values(run, "steady")
    assert steady == [1.0] * 6
    assert pair.metrics["text_f1"].n_docs == 6
    assert pair.metrics["text_f1"].difference == paired_difference(
        steady, document_values(run, "shaky")
    )


def test_a_single_engine_has_nothing_to_compare(tmp_path: Path) -> None:
    run = make_scored_run(tmp_path, engines=("steady",))
    assert report_of(run).pairwise == ()
    markdown = run.layout.report_md.read_text(encoding="utf-8")
    assert "The run has a single engine, so there is nothing to compare." in markdown


# ---------------------------------------------------------------------------
# Baseline rows (SPEC 3.7, 3.9)
# ---------------------------------------------------------------------------


@pytest.fixture
def with_baselines(tmp_path: Path) -> ScoredRun:
    return make_scored_run(
        tmp_path, engines=WITH_BASELINES, behavior=baseline_behavior, metrics=ALL_METRICS
    )


def test_baselines_are_shown_next_to_their_bounds(with_baselines: ScoredRun) -> None:
    report = report_of(with_baselines)
    assert [baseline.adapter for baseline in report.baselines] == ["empty", "raw-text"]
    empty, raw_text = report.baselines
    assert [(c.metric, c.kind, c.limit, c.observed, c.within) for c in empty.checks] == [
        ("text_f1", "at most", 0.01, 0.0, True),
        # the documents of this run have no header, footer or footnote
        ("region_recall", "at most", 0.01, None, None),
        ("footnote_recall", "at most", 0.01, None, None),
        ("heading_f1", "at most", 0.01, 0.0, True),
        ("table_cell_f1", "at most", 0.01, None, None),
        ("teds_policy", "at most", 0.01, None, None),
        # question S15-Q8: ned is a distance, so empty is bounded from below on it
        ("ned", "at least", 0.99, 1.0, True),
        # ... and the documents of this run have no table
        ("teds", "at most", 0.01, None, None),
        ("teds_s", "at most", 0.01, None, None),
        ("grits_con", "at most", 0.01, None, None),
        ("grits_top", "at most", 0.01, None, None),
    ]
    assert [(c.metric, c.kind, c.limit, c.observed, c.within) for c in raw_text.checks] == [
        ("text_f1", "at least", 0.9, 1.0, True),
        # decision D2: at least 0.9 on the two recall metrics, which apply to no document here
        ("region_recall", "at least", 0.9, None, None),
        ("footnote_recall", "at least", 0.9, None, None),
        ("heading_f1", "at most", 0.1, 0.0, True),
        ("table_cell_f1", "at most", 0.0, None, None),
        # question S15-Q8: at most 0.01 on the four table metrics, and no bound on ned
        ("teds", "at most", 0.01, None, None),
        ("teds_s", "at most", 0.01, None, None),
        ("grits_con", "at most", 0.01, None, None),
        ("grits_top", "at most", 0.01, None, None),
    ]
    for check in (*empty.checks, *raw_text.checks):
        assert check.n_samples == check.n_docs, check  # no table: one value per document
    markdown = with_baselines.layout.report_md.read_text(encoding="utf-8")
    assert "| empty (default) | text_f1 ↑ | at most 0.01 | 0.0000 | yes |" in markdown
    assert "| empty (default) | ned ↓ | at least 0.99 | 1.0000 | yes |" in markdown
    assert "| raw-text (default) | text_f1 ↑ | at least 0.9 | 1.0000 | yes |" in markdown
    assert "| raw-text (default) | heading_f1 ↑ | at most 0.1 | 0.0000 | yes |" in markdown
    assert (
        "| raw-text (default) | table_cell_f1 ↑ | at most 0 | n/a | "
        "not applicable (the metric applies to no document) |"
    ) in markdown
    assert "| raw-text (default) | ned" not in markdown
    assert "Not part of this run" not in markdown
    assert "baseline adapter" not in " ".join(report.known_limitations)
    assert_passes(with_baselines.verify(), "V3", "V4")


def test_a_baseline_outside_its_bounds_is_shown_as_such(tmp_path: Path) -> None:
    run = make_scored_run(
        tmp_path,
        engines=WITH_BASELINES,
        behavior=structured_baseline_behavior,
        metrics=ALL_METRICS,
    )
    raw_text = report_of(run).baselines[1]
    heading = next(check for check in raw_text.checks if check.metric == "heading_f1")
    assert (heading.observed, heading.within) == (1.0, False)
    markdown = run.layout.report_md.read_text(encoding="utf-8")
    assert "| raw-text (default) | heading_f1 ↑ | at most 0.1 | 1.0000 | NO |" in markdown


def test_a_run_with_one_baseline_names_the_missing_one(tmp_path: Path) -> None:
    run = make_scored_run(tmp_path, engines=("steady", "empty"), behavior=baseline_behavior)
    markdown = run.layout.report_md.read_text(encoding="utf-8")
    assert "Not part of this run: `raw-text`. The scorers were not checked against it." in markdown
    assert "(missing: raw-text)" in " ".join(report_of(run).known_limitations)


def test_baselines_are_engines_of_the_run_like_any_other(with_baselines: ScoredRun) -> None:
    """They appear in every table, in run-spec order, and in the pairwise comparison."""
    report = report_of(with_baselines)
    assert [engine.adapter for engine in report.engines] == list(WITH_BASELINES)
    assert len(report.pairwise) == 3
    markdown = with_baselines.layout.report_md.read_text(encoding="utf-8")
    assert "| steady (default) - empty (default) | +1.0000 [+1.000, +1.000] |" in markdown
    # Metrics that apply to no document of this corpus are shown as such, not as 0.
    assert (
        "| steady (default) | steady-engine | 1.0 | 0.0% (0/6) | 0.0% (0/6) "
        "| 1.0000 [1.000, 1.000] | " in (markdown)
    )
    assert "| n/a | n/a |" in markdown
    assert "`teds_policy` is a secondary metric" in markdown


# ---------------------------------------------------------------------------
# Producers and trees (S1 remainder spec, WP5; decision D4)
# ---------------------------------------------------------------------------


@pytest.fixture
def paired(tmp_path: Path) -> ScoredRun:
    """Every tree rendered by both producers, the LibreOffice container pretended."""
    return make_paired_run(tmp_path / "work", size=4)


def test_the_report_breaks_every_engine_down_by_producer(paired: ScoredRun) -> None:
    report = report_of(paired)
    assert report.corpus.producers == {"libreoffice": 4, "python-docx": 4}
    for engine in report.engines:
        assert sorted(engine.by_producer) == ["libreoffice", "python-docx"]
        assert all(group.n_docs == 4 for group in engine.by_producer.values())
    markdown = paired.layout.report_md.read_text(encoding="utf-8")
    assert markdown.index("## By category") < markdown.index("## By producer")
    assert markdown.index("## By producer") < markdown.index("## Pairwise differences")
    assert "### libreoffice (4 documents)" in markdown
    assert "### python-docx (4 documents)" in markdown
    assert_every_engine_table_in_order(markdown, ["steady", "shaky"])


def test_the_producer_breakdown_names_libreoffices_heading_numbering(paired: ScoredRun) -> None:
    """Question Q70: named in the breakdown by producer, under the producer it concerns."""
    markdown = paired.layout.report_md.read_text(encoding="utf-8")
    section = markdown[markdown.index("### libreoffice") : markdown.index("### python-docx")]
    assert 'LibreOffice writes every heading with outline numbering of format "none"' in section
    assert "outline numbering" not in markdown[markdown.index("### python-docx") :]


def test_a_corpus_with_libreoffice_documents_states_their_architecture(paired: ScoredRun) -> None:
    """Question Q69: the slice-1 corpus hash is the arm64 one."""
    limitations = " ".join(report_of(paired).known_limitations)
    assert (
        "The slice-1 corpus manifest hash is the one of the arm64 documents, so a slice-1 run "
        "cannot be reproduced byte for byte on amd64."
    ) in limitations


def test_a_corpus_without_libreoffice_documents_says_nothing_of_it(run: ScoredRun) -> None:
    report = report_of(run)
    assert "arm64" not in " ".join(report.known_limitations)
    markdown = run.layout.report_md.read_text(encoding="utf-8")
    assert "### test-factory (6 documents)" in markdown
    assert "outline numbering" not in markdown


def test_the_standing_limitations_of_slice_1_are_stated(run: ScoredRun) -> None:
    """WP5's four items, and the sentence Q118 owes the report.

    WP5's item "No field-standard metric yet." stopped being true with slice 1.5, which
    registers them: a run that leaves them out names them among the metrics it does not
    compute, and a run that computes them states what they are (see
    :func:`test_the_known_limitations_follow_the_families_of_the_run`).
    """
    limitations = report_of(run).known_limitations
    text = " ".join(limitations)
    assert "No field-standard metric yet." not in text
    (missing,) = (item for item in limitations if item.startswith("The run does not compute"))
    for metric in FIELD_METRICS:
        assert f" {metric}," in missing or f" {metric})" in missing, metric
    assert "Adapter images are built locally and pinned to the digest" in text
    assert "One language pair: the documents mix German and English text" in text
    assert "Generated documents only." in text
    assert "The scorers have named limits: shapes of output, listed in ADR 0028 section 8" in text
    assert "None of them occurs in the slice-1 corpus" in text


def test_the_intervals_of_a_paired_corpus_resample_trees(paired: ScoredRun) -> None:
    """Decision D4: the documents of a tree are drawn together; the means do not change."""
    report = report_of(paired)
    shaky = report.engines[1]
    values = document_values(paired, "shaky")
    trees = [
        entry.id.removesuffix(f"-{entry.provenance.producer}")
        for entry in paired.env.corpus.manifest.documents
    ]
    assert trees[:4] == ["prose-000", "prose-000", "prose-001", "prose-001"]
    shown = shaky.overall.metrics["text_f1"]
    assert shown.mean == math.fsum(values) / len(values)
    assert shown.interval == mean_interval(values, trees)
    assert shown.interval != mean_interval(values)
    (pair,) = report.pairwise
    assert pair.metrics["text_f1"].difference == paired_difference(
        document_values(paired, "steady"), values, trees
    )


def test_two_renderings_of_a_tree_with_different_ground_truths_cannot_be_reported(
    paired: ScoredRun,
) -> None:
    """Decision D4 pairs the renderings of a tree by its name; their ground truth must agree.

    The refusal is the report step's (and so V9's, which regenerates the report).
    """
    doc_id = "prose-001-libreoffice"
    path = paired.env.corpus.gt_path(entry_of(paired, doc_id))
    path.write_text(path.read_text(encoding="utf-8").replace("1", "2", 1), encoding="utf-8")
    pin_ground_truth(paired, doc_id)
    repin_manifest(paired)
    with pytest.raises(
        ReportError,
        match=(
            "documents prose-001-python-docx and prose-001-libreoffice are renderings of tree "
            "prose-001, but their ground truths differ"
        ),
    ):
        paired.rereport()


# ---------------------------------------------------------------------------
# Two families of metrics (slice 1.5; questions S15-Q4, S15-Q6 and S15-Q7)
# ---------------------------------------------------------------------------

#: The arrow a column head shows for each direction (S15-Q7): "↑ higher, ↓ lower".
ARROWS = {Direction.HIGHER_IS_BETTER: "↑", Direction.LOWER_IS_BETTER: "↓"}

#: Ground truths with no table, one table and three tables: the four field-standard table
#: metrics apply to two documents and four reference tables. No two tables share a word.
TABLE_DOCS: dict[str, tuple[str, tuple[dict[str, Any], ...]]] = {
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

#: An output table that shares no content with any reference table: it has no partner.
FOREIGN_TABLE = pipe_table(["zzqx", "qqzx"], ["xqzz", "zxqq"])

#: ``steady`` writes every reference rendering; ``partial`` writes the first table of each
#: document only; ``adder`` writes the reference rendering and a table of its own after it.
TABLE_ENGINES = ("steady", "partial", "adder")


def table_tree(doc_id: str) -> DocTree:
    return document(*TABLE_DOCS[doc_id][1])


def first_table_only(doc_id: str) -> DocTree:
    """The document with every table after its first left out."""
    blocks = TABLE_DOCS[doc_id][1]
    tables = [index for index, block in enumerate(blocks) if block["type"] == "table"]
    return document(*(block for index, block in enumerate(blocks) if index not in tables[1:]))


def table_behavior(request: ContainerRequest) -> FakeBehavior:
    doc_id, engine = doc_of(request), engine_of(request)
    if engine == "partial":
        return ok_markdown(render_reference_markdown(first_table_only(doc_id)))
    rendering = render_reference_markdown(table_tree(doc_id))
    if engine == "adder" and doc_id != "no-table":
        rendering += "\n" + FOREIGN_TABLE
    return ok_markdown(rendering)


def make_table_run(root: Path, metrics: Sequence[str] = ALL_METRICS) -> ScoredRun:
    """Run, score and report :data:`TABLE_ENGINES` on :data:`TABLE_DOCS`."""
    env = make_run_env(
        root,
        docs=[(doc_id, category) for doc_id, (category, _) in TABLE_DOCS.items()],
        engines=TABLE_ENGINES,
        metrics=metrics,
        trees=table_tree,
    )
    outcome = env.execute(FakeRuntime(table_behavior))
    assert outcome.complete
    score_run(outcome.run_dir)
    report_run(outcome.run_dir)
    return ScoredRun(env=env, layout=RunLayout(outcome.run_dir), behavior=table_behavior)


@pytest.fixture(scope="module")
def table_run(tmp_path_factory: pytest.TempPathFactory) -> Iterator[ScoredRun]:
    root = tmp_path_factory.mktemp("table-run")
    yield make_table_run(root)
    shutil.rmtree(root, ignore_errors=True)


@dataclass(frozen=True)
class FamilyTable:
    """A table of the Markdown report that stands under the bold title of a family."""

    section: str
    """The heading above it, without its ``#``."""
    title: str
    head: list[str]
    rows: list[list[str]]


def cells(line: str) -> list[str]:
    return line.removeprefix("| ").removesuffix(" |").split(" | ")


def family_tables(markdown: str) -> list[FamilyTable]:
    """Every table of the report that stands under a bold title, in the order they stand.

    The report writes a blank line between blocks, so each block is a heading, a paragraph,
    a bold title or a whole table.
    """
    tables: list[FamilyTable] = []
    section = title = ""
    for block in markdown.split("\n\n"):
        if block.startswith("#"):
            section, title = block.lstrip("#").strip(), ""
        elif block.startswith("**") and block.endswith("**"):
            title = block.removeprefix("**").removesuffix("**")
        elif block.startswith("|") and title:
            head, separator, *rows = block.splitlines()
            assert separator.startswith("|-"), block
            tables.append(FamilyTable(section, title, cells(head), [cells(row) for row in rows]))
            title = ""
    return tables


def metric_of_head(head: str, metrics: Sequence[str]) -> str | None:
    """The metric a column head names, or None for a head that names none."""
    name = head.split(" ", 1)[0]
    return name if name in metrics else None


def family_of(metric: str) -> str:
    """The title of the table the scorer registry's family of ``metric`` puts it in."""
    docularity, field_standard = FAMILY_TITLES
    return docularity if SCORERS[metric].family is Family.DOCULARITY else field_standard


def test_the_report_json_names_each_metrics_family_direction_and_unit(
    with_baselines: ScoredRun,
) -> None:
    """Schema 5 (S15-Q7): ``metric_details`` states what the scorer registry states."""
    data: dict[str, Any] = json.loads(with_baselines.layout.report_json.read_bytes())
    assert data["schema_version"] == "5"
    assert data["metrics"] == list(ALL_METRICS)
    # report.json writes its keys sorted; the run spec's order is that of ``metrics``.
    assert sorted(data["metric_details"]) == sorted(ALL_METRICS)
    for metric, detail in data["metric_details"].items():
        scorer = SCORERS[metric]
        assert detail == {
            "family": scorer.family.value,
            "direction": scorer.direction.value,
            "per": "table" if scorer.per_table else "document",
        }, metric
    # Both families and both directions are there to be named.
    assert {detail["family"] for detail in data["metric_details"].values()} == {
        "docularity",
        "field-standard",
    }
    assert {detail["direction"] for detail in data["metric_details"].values()} == {
        "higher is better",
        "lower is better",
    }


def test_every_section_shows_one_table_per_family_with_the_same_rows(table_run: ScoredRun) -> None:
    report = report_of(table_run)
    tables = family_tables(table_run.layout.report_md.read_text(encoding="utf-8"))
    sections: dict[str, list[FamilyTable]] = {}
    for item in tables:
        sections.setdefault(item.section, []).append(item)
    assert list(sections) == [
        "Engines",
        "prose (1 documents)",
        "tables (2 documents)",
        "test-factory (3 documents)",
        "Pairwise differences",
        "Baselines",
        "Oracle",
    ]
    by_family = {
        title: [metric for metric in report.metrics if family_of(metric) == title]
        for title in FAMILY_TITLES
    }
    labels = [f"{engine} (default)" for engine in TABLE_ENGINES]
    for section, group in sections.items():
        # Two tables, the docularity metrics first.
        assert [item.title for item in group] == list(FAMILY_TITLES), section
        first, second = group
        for item in group:
            named = [metric_of_head(head, report.metrics) for head in item.head]
            if section == "Baselines":
                # One row per bound: the metric stands in its own column.
                metric_column = item.head.index("Metric")
                assert named == [None] * len(item.head), section
                assert item.rows, section
                for row in item.rows:
                    metric = metric_of_head(row[metric_column], report.metrics)
                    assert metric is not None, row
                    assert family_of(metric) == item.title, (section, row)
            else:
                # Every metric of the family has its column, in run-spec order, and no other.
                assert [m for m in named if m is not None] == by_family[item.title], section
        if section != "Baselines":
            # The same rows in the same order: the cells that name the row agree.
            assert len(first.rows) == len(second.rows), section
            n_identifying = 2 if section == "Oracle" else 1
            assert [row[:n_identifying] for row in first.rows] == [
                row[:n_identifying] for row in second.rows
            ], section
    assert [row[0] for row in sections["Engines"][0].rows] == labels


def test_each_column_head_carries_the_arrow_of_its_metrics_direction(
    table_run: ScoredRun,
) -> None:
    report = report_of(table_run)
    seen: set[str] = set()
    for item in family_tables(table_run.layout.report_md.read_text(encoding="utf-8")):
        shown = [*item.head]
        if item.section == "Baselines":
            metric_column = item.head.index("Metric")
            shown += [row[metric_column] for row in item.rows]
        for text in shown:
            metric = metric_of_head(text, report.metrics)
            if metric is not None:
                assert text == f"{metric} {ARROWS[SCORERS[metric].direction]}", (item, text)
                seen.add(metric)
    assert seen == set(ALL_METRICS)
    assert SCORERS["ned"].direction is Direction.LOWER_IS_BETTER  # one of each is shown


def test_a_metric_scored_per_table_is_averaged_over_reference_tables(table_run: ScoredRun) -> None:
    """S15-Q6: a mean over the four reference tables of two documents, not over documents.

    ``partial`` writes the first table of each document: one table of one, one of three. Its
    mean over tables is 2/4; a mean over documents would be (1 + 1/3) / 2.
    """
    report = report_of(table_run)
    partial = report.engines[TABLE_ENGINES.index("partial")]
    records = read_scores(table_run.layout.scores)
    markdown = table_run.layout.report_md.read_text(encoding="utf-8")
    engines_field = next(
        item
        for item in family_tables(markdown)
        if item.section == "Engines" and item.title == "Field-standard metrics"
    )
    for metric in ("teds", "teds_s", "grits_con", "grits_top"):
        assert SCORERS[metric].per_table
        mine = [r.metrics[metric] for r in records if r.engine == "partial"]
        per_table = [value for score in mine for value in score.per_table or ()]
        per_document = [score.value for score in mine if score.value is not None]
        assert per_table == [1.0, 1.0, 0.0, 0.0], metric
        shown = partial.overall.metrics[metric]
        assert (shown.n_docs, shown.n_samples) == (2, 4), metric
        assert shown.mean == math.fsum(per_table) / len(per_table) == 0.5, metric
        assert shown.mean != math.fsum(per_document) / len(per_document), metric
        assert shown.interval == mean_interval(per_table, ["one-table", *["three-tables"] * 3])
        assert partial.by_category["tables"].metrics[metric].n_samples == 4, metric
        assert partial.by_category["prose"].metrics[metric].mean is None, metric
        # The cell shows the documents and the tables the mean is taken over.
        column = engines_field.head.index(f"{metric} ↑")
        cell = engines_field.rows[TABLE_ENGINES.index("partial")][column]
        assert re.fullmatch(r"0\.5000 \[\d\.\d{3}, \d\.\d{3}\] \(n=2, 4 tables\)", cell), cell
    # A metric with one value per document says nothing of tables, and nothing of n where it
    # applies to every document of the group.
    ned = engines_field.rows[0][engines_field.head.index("ned ↓")]
    assert ned == "0.0000 [0.000, 0.000]"
    for check in report.oracle.checks:
        expected = 4 if SCORERS[check.metric].per_table else check.n_docs
        assert check.n_samples == expected, check


def test_output_tables_without_a_partner_are_counted_in_a_column_of_their_own(
    table_run: ScoredRun,
) -> None:
    """S15-Q6: ``adder`` adds a table to each of the two documents that have tables. They are
    counted beside the mean and not charged: its table metrics stay at their best value."""
    report = report_of(table_run)
    adder = report.engines[TABLE_ENGINES.index("adder")]
    for metric in ("teds", "teds_s", "grits_con", "grits_top"):
        assert adder.overall.metrics[metric].unpaired_output_tables == 2, metric
        assert adder.overall.metrics[metric].mean == SCORERS[metric].best, metric
    assert adder.overall.metrics["ned"].unpaired_output_tables is None
    head = "Output tables without a partner"
    tables = family_tables(table_run.layout.report_md.read_text(encoding="utf-8"))
    engines = {item.title: item for item in tables if item.section == "Engines"}
    field, docularity = engines["Field-standard metrics"], engines["docularity metrics"]
    assert field.head[-1] == head
    assert [row[-1] for row in field.rows] == ["0", "0", "2"]
    assert head not in docularity.head
    by_category = {item.section: item for item in tables if item.title == "Field-standard metrics"}
    assert [row[-1] for row in by_category["tables (2 documents)"].rows] == ["0", "0", "2"]
    assert [row[-1] for row in by_category["prose (1 documents)"].rows] == ["n/a"] * 3


def test_a_run_of_docularity_metrics_only_has_no_field_standard_table(tmp_path: Path) -> None:
    run = make_scored_run(tmp_path, metrics=SLICE_ONE_METRICS)
    markdown = run.layout.report_md.read_text(encoding="utf-8")
    assert "**docularity metrics**" in markdown
    assert "Field-standard metrics" not in markdown
    assert "Output tables without a partner" not in markdown
    assert "scored per reference table" not in markdown
    tables = family_tables(markdown)
    assert tables
    assert {item.title for item in tables} == {"docularity metrics"}


def test_the_known_limitations_follow_the_families_of_the_run(
    with_baselines: ScoredRun, run: ScoredRun, tmp_path: Path
) -> None:
    """The field-standard metrics are explained where the run computes them; "Reading order is
    not scored" stands wherever the run has no ``ned``, the one metric that scores it."""
    not_scored = "Reading order is not scored. Text is compared as a multiset of tokens."
    every = " ".join(report_of(with_baselines).known_limitations)
    assert (
        "The field-standard metrics (`ned`, `teds`, `teds_s`, `grits_con`, `grits_top`) follow "
        "the field's definitions"
    ) in every
    assert "`teds`, `teds_s`, `grits_con`, `grits_top` are averaged over reference tables" in every
    assert "`ned` compares the body text as one sequence of characters" in every
    assert "it is the one metric here that scores reading order" in every
    assert not_scored not in every

    without_ned = " ".join(
        report_of(make_scored_run(tmp_path, metrics=("text_f1", "teds"))).known_limitations
    )
    assert "The field-standard metrics (`teds`) follow the field's definitions" in without_ned
    assert "`teds` are averaged over reference tables" in without_ned
    assert not_scored in without_ned
    assert "`ned` compares" not in without_ned

    docularity_only = " ".join(report_of(run).known_limitations)
    assert not_scored in docularity_only
    assert "field-standard metrics (" not in docularity_only
