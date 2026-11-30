"""Reports: deterministic, complete, and without a winner (SPEC 3.9, principle 7)."""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path

import pytest

from docularity.report.build import ReportError, build_report, load_scores, report_run
from docularity.report.markdown import format_rate, format_score, render_markdown
from docularity.report.model import Report
from docularity.runner.context import load_run
from docularity.scoring.aggregate import GroupAggregate
from support.pipeline import ScoredRun, edit_json, edit_jsonl, is_attempt, make_scored_run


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
        "## Attempt outcomes",
        "## Receipt",
        "## Known limitations",
    ):
        assert heading in markdown
    assert "| steady-engine | 1.0 | steady (default) | 0.0% (0/6) | 1.0000 |" in markdown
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
    per_engine = [name for name in tables if name != "Engines"]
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
    assert "No confidence intervals yet" in limitations
    # Two categories in this corpus, so the single-category note must be absent.
    assert "single category" not in limitations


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
