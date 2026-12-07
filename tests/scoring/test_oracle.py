"""The oracle row (decision D3; question Q119): every document's reference rendering, scored.

The oracle is computed by ``docularity score``, kept in ``oracle.jsonl`` and never in
``attempts.jsonl`` or ``scores.jsonl``; the report shows it next to the baselines.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from docularity.adapters.contract import parse_result
from docularity.corpus.tree import DocTree
from docularity.jsonl import JsonlError
from docularity.report.build import ReportError
from docularity.runner.attempts import read_attempts
from docularity.runner.layout import RunLayout
from docularity.scoring import pool
from docularity.scoring.aggregate import DocRef
from docularity.scoring.oracle import (
    ORACLE,
    OracleError,
    compute_oracle,
    oracle_result,
    oracle_text,
    read_oracle,
    read_oracle_output,
)
from docularity.scoring.records import read_scores
from docularity.scoring.reference_markdown import render_reference_markdown
from docularity.scoring.registry import SCORERS, Direction
from support.factories import doc_tree
from support.generated_run import make_paired_run
from support.pipeline import ALL_METRICS, ScoredRun, edit_jsonl, make_scored_run

#: A tree with a header, a footer, a footnote and a merged table cell: every metric applies.
FULL_TREE = DocTree.model_validate(
    {
        "schema_version": "1",
        "blocks": [
            {"type": "heading", "level": 1, "inlines": [{"type": "text", "text": "Annual Report"}]},
            {
                "type": "paragraph",
                "inlines": [
                    {"type": "text", "text": "Revenue grew"},
                    {"type": "footnote_ref", "id": "n1"},
                    {"type": "text", "text": " in every quarter."},
                ],
            },
            {
                "type": "table",
                "rows": [
                    {
                        "cells": [
                            {"inlines": [{"type": "text", "text": "Region"}], "is_header": True},
                            {"inlines": [{"type": "text", "text": "Share"}], "is_header": True},
                        ]
                    },
                    {
                        "cells": [
                            {"inlines": [{"type": "text", "text": "North"}], "rowspan": 2},
                            {"inlines": [{"type": "text", "text": "41 %"}]},
                        ]
                    },
                    {"cells": [{"inlines": [{"type": "text", "text": "38 %"}]}]},
                ],
            },
        ],
        "footnotes": [
            {
                "type": "footnote",
                "id": "n1",
                "blocks": [
                    {"type": "paragraph", "inlines": [{"type": "text", "text": "Audited."}]}
                ],
            }
        ],
        "regions": [
            {
                "type": "region",
                "kind": "header",
                "blocks": [{"type": "paragraph", "inlines": [{"type": "text", "text": "Draft"}]}],
            },
            {
                "type": "region",
                "kind": "footer",
                "blocks": [
                    {"type": "paragraph", "inlines": [{"type": "text", "text": "Page one"}]}
                ],
            },
        ],
    }
)


def test_the_oracle_result_is_a_valid_result_json_holding_the_reference_rendering() -> None:
    data = oracle_result(FULL_TREE)
    result = parse_result(data)
    assert result.status == "ok"
    assert result.output is not None
    assert result.output.content == render_reference_markdown(FULL_TREE)
    assert result.engine.name == "docularity oracle"
    assert data == oracle_result(FULL_TREE)  # deterministic


def test_the_runner_reads_the_oracle_result_like_an_attempts(tmp_path: Path) -> None:
    path = tmp_path / "result.json"
    path.write_bytes(oracle_result(FULL_TREE))
    assert read_oracle_output(path) == render_reference_markdown(FULL_TREE)


def test_a_result_the_runner_reads_as_malformed_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "result.json"
    path.write_bytes(b'{"schema_version": "1", "status": "ok"}')
    with pytest.raises(OracleError, match=r"reads the oracle's result\.json as 'malformed'"):
        read_oracle_output(path)


def best(metric: str) -> float:
    """The best value of ``metric``, as the scorer registry gives its direction (S15-Q4)."""
    return SCORERS[metric].best


def test_the_oracle_scores_one_on_every_metric_of_a_full_tree() -> None:
    """Each metric's best value: 1 where higher is better, 0 for ``ned``, a distance."""
    docs = (DocRef("full", "mixed-long", "p"),)
    (record,) = compute_oracle("run", docs, {"full": FULL_TREE}, ALL_METRICS)
    assert (record.engine, record.config, record.repetition, record.status) == (
        ORACLE,
        "default",
        0,
        "ok",
    )
    assert {name: score.value for name, score in record.metrics.items()} == {
        metric: best(metric) for metric in ALL_METRICS
    }
    # The metrics scored per table: the best value for the tree's one table.
    for metric in ALL_METRICS:
        expected = (best(metric),) if SCORERS[metric].per_table else None
        assert record.metrics[metric].per_table == expected, metric


def test_a_metric_that_does_not_apply_stays_null() -> None:
    docs = (DocRef("plain", "prose", "p"),)
    (record,) = compute_oracle("run", docs, {"plain": doc_tree("plain")}, ALL_METRICS)
    values = {name: score.value for name, score in record.metrics.items()}
    assert values == {
        "text_f1": best("text_f1"),
        "region_recall": None,
        "footnote_recall": None,
        "heading_f1": best("heading_f1"),
        "table_cell_f1": None,
        "teds_policy": None,
        "ned": best("ned"),
        # the tree has no table
        "teds": None,
        "teds_s": None,
        "grits_con": None,
        "grits_top": None,
    }


def test_renderings_of_one_tree_are_scored_once(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    original = pool.project_markdown

    def counting(content: str) -> object:
        calls.append(content)
        return original(content)

    monkeypatch.setattr(pool, "project_markdown", counting)
    docs = (
        DocRef("t-000-a", "prose", "a", "t-000"),
        DocRef("t-000-b", "prose", "b", "t-000"),
    )
    tree = doc_tree("t")
    records = compute_oracle("run", docs, {doc.doc_id: tree for doc in docs}, ("text_f1",))
    assert [record.doc_id for record in records] == ["t-000-a", "t-000-b"]
    assert len(calls) == 1


def test_a_reference_rendering_past_an_output_limit_is_unscorable_and_kept(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Kept at 0, so that V6's bound fails rather than the row going missing."""

    def too_deep(_content: str) -> object:
        raise pool.ProjectionError("tables are nested more than 8 deep")

    monkeypatch.setattr(pool, "project_markdown", too_deep)
    docs = (DocRef("plain", "prose", "p"),)
    (record,) = compute_oracle("run", docs, {"plain": doc_tree("plain")}, ("text_f1",))
    assert record.status == "unscorable"
    assert record.metrics["text_f1"].value == 0.0


# ---------------------------------------------------------------------------
# Where the oracle lives: oracle.jsonl, never the attempt or score logs (Q119)
# ---------------------------------------------------------------------------


@pytest.fixture
def run(tmp_path: Path) -> ScoredRun:
    return make_scored_run(tmp_path, metrics=ALL_METRICS)


def test_score_writes_one_oracle_record_per_document_in_manifest_order(run: ScoredRun) -> None:
    records = read_oracle(run.layout)
    documents = [entry.id for entry in run.env.corpus.manifest.documents]
    assert [record.doc_id for record in records] == documents
    assert all(record.key == (ORACLE, "default", record.doc_id, 0) for record in records)
    assert run.layout.oracle.read_text(encoding="utf-8") == oracle_text(records)


def test_the_oracle_never_enters_the_attempt_or_score_logs(run: ScoredRun) -> None:
    assert all(attempt.engine != ORACLE for attempt in read_attempts(run.layout.attempts))
    assert all(record.engine != ORACLE for record in read_scores(run.layout.scores))
    assert ORACLE not in run.layout.attempts.read_text(encoding="utf-8")


def test_the_oracle_scores_one_on_every_applicable_metric_of_the_run(run: ScoredRun) -> None:
    """Each metric's best value (S15-Q4): 1 where higher is better, 0 where lower is."""
    for record in read_oracle(run.layout):
        for name, score in record.metrics.items():
            assert score.value in (None, best(name)), (record.doc_id, name)


def test_rescoring_writes_the_same_oracle_byte_for_byte(run: ScoredRun) -> None:
    first = run.layout.oracle.read_bytes()
    run.rescore()
    assert run.layout.oracle.read_bytes() == first


def test_a_run_without_oracle_scores_cannot_be_reported(run: ScoredRun) -> None:
    run.layout.oracle.unlink()
    with pytest.raises(ReportError, match=r"no oracle scores \(oracle.jsonl\)"):
        run.rereport()


def test_an_oracle_without_a_document_cannot_be_reported(run: ScoredRun) -> None:
    edit_jsonl(run.layout.oracle, lambda records: records[1:])
    with pytest.raises(ReportError, match=r"oracle\.jsonl does not hold one record per document"):
        run.rereport()


def test_an_oracle_of_another_run_cannot_be_reported(run: ScoredRun) -> None:
    edit_jsonl(run.layout.oracle, lambda records: [{**r, "run_id": "other"} for r in records])
    with pytest.raises(ReportError, match="belongs to another run"):
        run.rereport()


def test_a_damaged_oracle_file_is_refused(run: ScoredRun) -> None:
    run.layout.oracle.write_text("not json\n", encoding="utf-8")
    with pytest.raises(JsonlError):
        read_oracle(run.layout)
    with pytest.raises(ReportError):
        run.rereport()


def test_the_report_shows_the_oracle_row_next_to_the_baselines(run: ScoredRun) -> None:
    report = json.loads(run.layout.report_json.read_text(encoding="utf-8"))
    checks = report["oracle"]["checks"]
    assert [check["metric"] for check in checks] == list(ALL_METRICS)
    # Decision D3 in each metric's direction (S15-Q4): within 0.01 of its best value.
    for check in checks:
        higher = SCORERS[check["metric"]].direction is Direction.HIGHER_IS_BETTER
        assert (check["kind"], check["limit"]) == (
            ("at least", 0.99) if higher else ("at most", 0.01)
        ), check
    applicable = [check for check in checks if check["n_docs"]]
    assert [check["metric"] for check in applicable] == ["text_f1", "heading_f1", "ned"]
    assert all(
        check["observed"] == best(check["metric"]) and check["within"] for check in applicable
    )
    markdown = run.layout.report_md.read_text(encoding="utf-8")
    assert "| oracle (reference rendering) | text_f1 ↑ | at least 0.99 | 1.0000 | yes |" in markdown
    assert "| oracle (reference rendering) | ned ↓ | at most 0.01 | 0.0000 | yes |" in markdown
    assert markdown.index("## Baselines") < markdown.index("## Oracle")
    assert "| all documents | 6 | 1.0000 [1.000, 1.000] | n/a | n/a |" in markdown
    assert "| all documents | 6 | 0.0000 [0.000, 0.000] | n/a | n/a | n/a | n/a | n/a |" in markdown


def test_the_oracle_row_is_broken_down_by_category_and_producer(tmp_path: Path) -> None:
    paired = make_paired_run(tmp_path / "work", size=3)
    report = json.loads(paired.layout.report_json.read_text(encoding="utf-8"))
    assert sorted(report["oracle"]["by_producer"]) == ["libreoffice", "python-docx"]
    assert sorted(report["oracle"]["by_category"]) == ["prose"]
    layout = RunLayout(paired.run_dir)
    assert len(read_oracle(layout)) == 6
