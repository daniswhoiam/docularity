"""``unscorable``: a valid output beyond a published output limit scores 0 and stays counted.

SPEC 3.3; ADR 0022, decision B4; S1 remainder spec, WP3 and decision D8.
``docularity score`` assigns the status and records it in the score record; the
attempt record stays as the runner wrote it (``ok``). The attempt scores 0 on
every metric that applies to its document and stays in every denominator, and
the report gives it a rate of its own next to the failure rate.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path

import pytest

from docularity.adapters import limits
from docularity.corpus.tree import DocTree
from docularity.report.build import report_run
from docularity.runner.attempts import read_attempts
from docularity.runner.layout import RunLayout
from docularity.scoring.records import read_scores
from docularity.scoring.run import ScoreError, score_run
from support.factories import doc_tree, make_run_env
from support.fake_runtime import FakeBehavior, FakeRuntime, doc_of, markdown_for, ok_markdown
from support.tables import document, paragraph, pipe_table, table

#: A table of 350 rows and 6 columns: 2,100 grid positions and a tree of 2,451
#: nodes, so it and a slightly different copy are past MAX_TABLE_NODE_PAIRS as a
#: pair in every metric's measure (S15-Q15: nodes for TEDS, positions for GriTS).
_ROWS = [[f"r{row}c{col}" for col in range(6)] for row in range(350)]
_CHANGED_ROWS = [["anders", *_ROWS[0][1:]], *_ROWS[1:]]


def _table_tree(doc_id: str) -> DocTree:
    return document(paragraph(f"Text of {doc_id}."), table(*_ROWS))


#: One output per unscorable limit, each just past it.
OVER_THE_LIMIT: dict[str, str] = {
    "MAX_BLOCK_NESTING": "> " * limits.MAX_BLOCK_NESTING + "quoted",
    "MAX_HTML_NESTING": "<div>" * (limits.MAX_HTML_NESTING + 1) + "word",
    "MAX_NESTING_WORK": "<div>" * 400 + "<p>x</p>" * 100_000,
    "MAX_TABLE_NESTING": "<table><tr><td>" * (limits.MAX_TABLE_NESTING + 1) + "word",
    "MAX_GRID_POSITIONS": "<table>"
    + '<tr><td colspan="1000">x</td></tr>' * (limits.MAX_GRID_POSITIONS // 1000 + 1)
    + "</table>",
    "MAX_TABLE_NODE_PAIRS": "Text of doc-000.\n\n" + pipe_table(*_CHANGED_ROWS),
}

#: The metrics that compare a pair of tables, each in its own reading of the pair.
PAIR_METRICS = ("teds_policy", "teds", "teds_s", "grits_con", "grits_top")

#: The metrics and ground truth each case needs: the pair limit applies only where
#: a metric compares two different tables.
_SETUP: dict[str, tuple[tuple[str, ...], Callable[[str], DocTree]]] = {
    "MAX_TABLE_NODE_PAIRS": (("text_f1", "teds_policy"), _table_tree),
}


def _scored(
    tmp_path: Path,
    output: Callable[[str], str],
    *,
    metrics: Sequence[str] = ("text_f1",),
    trees: Callable[[str], DocTree] = doc_tree,
    docs: int = 2,
) -> RunLayout:
    env = make_run_env(tmp_path, docs=docs, metrics=metrics, trees=trees)

    def behavior(request: object) -> FakeBehavior:
        return ok_markdown(output(doc_of(request)))  # type: ignore[arg-type]

    outcome = env.execute(FakeRuntime(behavior))
    score_run(outcome.run_dir)
    return RunLayout(outcome.run_dir)


def test_every_unscorable_limit_has_a_case_here() -> None:
    published = {limit.name for limit in limits.OUTPUT_LIMITS if limit.consequence == "unscorable"}
    assert set(OVER_THE_LIMIT) == published


@pytest.mark.parametrize("limit", sorted(OVER_THE_LIMIT))
def test_an_output_past_a_published_limit_is_scored_unscorable(tmp_path: Path, limit: str) -> None:
    metrics, trees = _SETUP.get(limit, (("text_f1",), doc_tree))
    layout = _scored(
        tmp_path,
        lambda doc_id: OVER_THE_LIMIT[limit] if doc_id == "doc-000" else markdown_for(doc_id),
        metrics=metrics,
        trees=trees,
    )
    over, within = read_scores(layout.scores)
    assert over.status == "unscorable"
    assert {name: score.value for name, score in over.metrics.items()} == dict.fromkeys(
        metrics, 0.0
    )
    assert within.status == "ok"
    # The attempt record stays as the runner wrote it.
    assert [attempt.status for attempt in read_attempts(layout.attempts)] == ["ok", "ok"]


@pytest.mark.parametrize("metric", PAIR_METRICS)
def test_the_pair_limit_holds_for_every_metric_that_compares_tables(
    tmp_path: Path, metric: str
) -> None:
    """S15-Q15 (a): ``teds``, ``teds_s``, ``grits_con`` and ``grits_top`` refuse a pair of
    different tables past the limit as ``teds_policy`` does, each on its own."""
    layout = _scored(
        tmp_path,
        lambda _doc_id: OVER_THE_LIMIT["MAX_TABLE_NODE_PAIRS"],
        metrics=("text_f1", metric),
        trees=_table_tree,
        docs=1,
    )
    (record,) = read_scores(layout.scores)
    if metric in ("teds_s", "grits_top"):
        # One cell's text differs: in structure the two tables are the same.
        assert record.status == "ok"
        assert record.metrics[metric].value == 1.0
    else:
        assert record.status == "unscorable"
        assert record.metrics[metric].value == 0.0
        assert record.metrics["text_f1"].value == 0.0


@pytest.mark.parametrize("metric", ["teds_s", "grits_top"])
def test_the_pair_limit_holds_for_structure(tmp_path: Path, metric: str) -> None:
    """A seventh column: 2,450 positions against 2,100, and a tree of 2,801 nodes."""
    layout = _scored(
        tmp_path,
        lambda _doc_id: "Text of doc-000.\n\n" + pipe_table(*([*row, "x"] for row in _ROWS)),
        metrics=("text_f1", metric),
        trees=_table_tree,
        docs=1,
    )
    (record,) = read_scores(layout.scores)
    assert record.status == "unscorable"


@pytest.mark.parametrize("metric", PAIR_METRICS)
def test_the_same_table_is_scored_at_any_size(tmp_path: Path, metric: str) -> None:
    """The limit applies to a pair that differs: a table written as the ground truth holds
    it scores 1 whatever its size, so the reference rendering of a long table is scorable."""
    layout = _scored(
        tmp_path,
        lambda _doc_id: "Text of doc-000.\n\n" + pipe_table(*_ROWS),
        metrics=("text_f1", metric),
        trees=_table_tree,
        docs=1,
    )
    (record,) = read_scores(layout.scores)
    assert record.status == "ok"
    assert record.metrics[metric].value == 1.0


def test_the_pair_limit_applies_only_to_a_run_that_compares_pairs_of_tables(
    tmp_path: Path,
) -> None:
    layout = _scored(
        tmp_path,
        lambda _doc_id: OVER_THE_LIMIT["MAX_TABLE_NODE_PAIRS"],
        metrics=("text_f1", "table_cell_f1"),
        trees=_table_tree,
        docs=1,
    )
    (record,) = read_scores(layout.scores)
    assert record.status == "ok"


def test_an_output_within_the_limits_is_scored_as_usual(tmp_path: Path) -> None:
    deepest = "<table><tr><td>" * limits.MAX_TABLE_NESTING + "Title of doc-000"
    layout = _scored(tmp_path, lambda _doc_id: deepest, docs=1)
    (record,) = read_scores(layout.scores)
    assert record.status == "ok"
    assert record.metrics["text_f1"].value is not None
    assert record.metrics["text_f1"].value > 0.0


def test_a_metric_that_does_not_apply_stays_not_applicable(tmp_path: Path) -> None:
    """Applicability comes from the ground truth alone (ADR 0007), unscorable or not."""
    layout = _scored(
        tmp_path,
        lambda _doc_id: OVER_THE_LIMIT["MAX_HTML_NESTING"],
        metrics=("text_f1", "table_cell_f1"),
        docs=1,
    )
    (record,) = read_scores(layout.scores)
    assert record.status == "unscorable"
    assert record.metrics["text_f1"].value == 0.0
    assert record.metrics["table_cell_f1"].value is None


def test_the_score_step_counts_and_names_what_it_could_not_score(tmp_path: Path) -> None:
    env = make_run_env(tmp_path, docs=3)
    too_deep = OVER_THE_LIMIT["MAX_TABLE_NESTING"]
    outcome = env.execute(
        FakeRuntime(
            lambda request: ok_markdown(
                too_deep if doc_of(request) != "doc-001" else markdown_for("doc-001")
            )
        )
    )
    scored = score_run(outcome.run_dir)
    assert (scored.n_records, scored.n_failed, scored.n_unscorable) == (3, 0, 2)
    assert [(tuple(item.key), item.limit) for item in scored.unscorable] == [
        (("alpha", "default", "doc-000", 0), "tables nest deeper than 8 levels inside one another"),
        (("alpha", "default", "doc-002", 0), "tables nest deeper than 8 levels inside one another"),
    ]


def test_a_defect_of_the_scorers_still_stops_scoring(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only a published limit makes an output unscorable; anything else the scorers
    raise is a defect of docularity and is never charged to the engine."""
    from docularity.scoring import pool as scoring_pool

    def broken(_markdown: str) -> object:
        raise ValueError("a defect")

    env = make_run_env(tmp_path, docs=1)
    outcome = env.execute(FakeRuntime(lambda _request: ok_markdown("text")))
    monkeypatch.setattr(scoring_pool, "project_markdown", broken)
    with pytest.raises(ScoreError, match="defect in docularity, not in the engine"):
        score_run(outcome.run_dir)


def test_the_report_counts_unscorable_in_its_own_rate_and_in_every_mean(tmp_path: Path) -> None:
    """Decision D8: a column of its own, next to the failure rate; both count as scored 0."""
    layout = _scored(
        tmp_path,
        lambda doc_id: (
            OVER_THE_LIMIT["MAX_TABLE_NESTING"] if doc_id == "doc-000" else markdown_for(doc_id)
        ),
        docs=4,
    )
    report = report_run(layout.root).report
    (engine,) = report.engines
    overall = engine.overall
    assert (overall.n_attempts, overall.n_failed, overall.n_unscorable) == (4, 0, 1)
    assert (overall.failure_rate, overall.unscorable_rate) == (0.0, 0.25)
    assert overall.status_counts == {
        "ok": 3,
        "error": 0,
        "unsupported": 0,
        "timeout": 0,
        "malformed": 0,
        "unscorable": 1,
    }
    text_f1 = overall.metrics["text_f1"]
    assert (text_f1.n_docs, text_f1.mean) == (4, 0.75)

    markdown = layout.report_md.read_text(encoding="utf-8")
    assert "| Failure rate | Unscorable rate |" in markdown
    assert "| 0.0% (0/4) | 25.0% (1/4) |" in markdown
