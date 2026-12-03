"""Reports: deterministic, complete, and without a winner (SPEC 3.9, principle 7)."""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path

import pytest

from docularity.adapters.runtime import ContainerRequest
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
from support.fake_runtime import FakeBehavior, engine_of, timeout
from support.pipeline import (
    ALL_METRICS,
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
    assert (
        "| steady-engine | 1.0 | steady (default) | 0.0% (0/6) | 0.0% (0/6) "
        "| 1.0000 [1.000, 1.000] |" in markdown
    )
    assert "66.7% (4/6)" in markdown
    assert "| shaky (default) | 6 | 2 | 1 | 1 | 1 | 1 |" in markdown


def tables_by_section(markdown: str) -> dict[str, list[str]]:
    """The first cell of every data row of each table, by the heading above the table."""
    tables: dict[str, list[str]] = {}
    heading = ""
    for line in markdown.splitlines():
        if line.startswith("#"):
            heading = line.lstrip("#").strip()
        elif line.startswith("| ") and heading:
            tables.setdefault(heading, []).append(line[2:].split(" | ", 1)[0])
    # Drop each table's header row; the separator row starts with "|-", not "| ".
    return {name: rows[1:] for name, rows in tables.items()}


def assert_every_engine_table_in_order(markdown: str, adapters: list[str]) -> None:
    tables = tables_by_section(markdown)
    per_engine = [
        name for name in tables if name not in ("Engines", "Pairwise differences", "Baselines")
    ]
    assert "Engines" in tables
    assert {"Attempt outcomes", "Receipt"} <= set(per_engine)
    assert any(name.endswith("documents)") for name in per_engine)
    assert tables["Engines"] == [f"{adapter}-engine" for adapter in adapters]
    for name in per_engine:
        assert tables[name] == [f"{adapter} (default)" for adapter in adapters], name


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


def test_report_has_no_composite_score_and_names_no_winner(run: ScoredRun) -> None:
    markdown = run.layout.report_md.read_text(encoding="utf-8").lower()
    for word in ("winner", "best", "rank #", "leaderboard", "overall score", "composite score:"):
        assert word not in markdown
    assert "no composite score and no ranking" in markdown
    assert "**" not in markdown  # nothing is highlighted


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
        "(missing: region_recall, footnote_recall, heading_f1, table_cell_f1, teds_policy). "
        "What they would show"
    ) in limitations
    # Nothing is said about metrics the report does not show.
    assert "compares cells at fixed positions" not in limitations
    assert "secondary metric" not in limitations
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


def test_a_baseline_that_failed_is_not_shown_as_vouching_for_the_scorers(tmp_path: Path) -> None:
    """Failed attempts score 0, which is inside every "at most" bound of the empty baseline."""
    run = make_scored_run(
        tmp_path, engines=WITH_BASELINES, behavior=failing_empty_baseline, metrics=ALL_METRICS
    )
    report = report_of(run)
    empty = report.baselines[0]
    assert empty.adapter == "empty"
    assert all(check.within is not False for check in empty.checks)
    said = (
        "`empty` failed on 6 of its 6 attempts. A failed attempt scores 0 without any scorer "
        "running, so the rows above say nothing about the scorers."
    )
    assert said in run.layout.report_md.read_text(encoding="utf-8")
    limitations = " ".join(report.known_limitations)
    assert "The baseline `empty` failed on 6 of its 6 attempts." in limitations
    assert "The baseline `raw-text` failed" not in limitations


def test_a_baseline_without_failures_gets_no_such_note(with_baselines: ScoredRun) -> None:
    markdown = with_baselines.layout.report_md.read_text(encoding="utf-8")
    assert "A failed attempt scores 0 without any scorer running" not in markdown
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
    assert format_difference(PairwiseMetric(n_docs=3, difference=difference)) == (
        "+0.0000 [-0.100, +0.100]"
    )
    assert format_difference(PairwiseMetric(n_docs=0, difference=None)) == "n/a"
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
        "- Confidence intervals: percentile bootstrap, 10000 resamples of documents, "
        "seed 20260101, 95 % (bootstrap version 1)"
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
    assert tables_by_section(markdown)["Pairwise differences"] == [
        "shaky (default) - steady (default)",
        "shaky (default) - steady (fast)",
        "steady (default) - steady (fast)",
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
    ]
    assert [(c.metric, c.kind, c.limit, c.observed, c.within) for c in raw_text.checks] == [
        ("text_f1", "at least", 0.9, 1.0, True),
        ("heading_f1", "at most", 0.1, 0.0, True),
        ("table_cell_f1", "at most", 0.0, None, None),
    ]
    markdown = with_baselines.layout.report_md.read_text(encoding="utf-8")
    assert "| empty (default) | text_f1 | at most 0.01 | 0.0000 | yes |" in markdown
    assert "| raw-text (default) | text_f1 | at least 0.9 | 1.0000 | yes |" in markdown
    assert "| raw-text (default) | heading_f1 | at most 0.1 | 0.0000 | yes |" in markdown
    assert (
        "| raw-text (default) | table_cell_f1 | at most 0 | n/a | "
        "not applicable (the metric applies to no document) |"
    ) in markdown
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
    assert "| raw-text (default) | heading_f1 | at most 0.1 | 1.0000 | NO |" in markdown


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
        "| steady-engine | 1.0 | steady (default) | 0.0% (0/6) | 0.0% (0/6) "
        "| 1.0000 [1.000, 1.000] | " in (markdown)
    )
    assert "| n/a | n/a |" in markdown
    assert "`teds_policy` is a secondary metric" in markdown
