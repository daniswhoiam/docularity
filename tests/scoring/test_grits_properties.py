"""Properties of GriTS, on grids and on whole documents (S1.5 WP4; ADR 0040).

* Every value is in [0, 1].
* Identical tables score 1 on both metrics: as grids, and as a document whose tables are
  written exactly (the harness's reference rendering, which writes spans as spans).
* F never exceeds the upper bound. Both are computed from sums over different orders of the
  same terms, so the comparison allows 1e-12.
"""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from docularity.corpus.tree import DocTree
from docularity.scoring.candidate import project_markdown
from docularity.scoring.grits import Box, GritsResult, grits_con, grits_top
from docularity.scoring.grits_tables import TableScores, output_table_grids, reference_table_grids
from docularity.scoring.html_dom import parse_markdown
from docularity.scoring.metrics import grits_con as con_metric
from docularity.scoring.metrics import grits_top as top_metric
from docularity.scoring.reference import build_table_reference
from docularity.scoring.reference_markdown import render_reference_markdown
from support.tables import cell, document, paragraph, table, text
from support.trees import doc_trees

TOLERANCE = 1e-12
TEXTS = ("", "a", "ab", "abc", "b", "xyz", "Nord", "Nort", "12", "1")


@st.composite
def _text_grids(draw: st.DrawFn) -> list[list[str]]:
    rows, cols = draw(st.integers(0, 4)), draw(st.integers(0, 4))
    return [[draw(st.sampled_from(TEXTS)) for _ in range(cols)] for _ in range(rows)]


@st.composite
def _box_grids(draw: st.DrawFn) -> list[list[Box]]:
    rows, cols = draw(st.integers(0, 4)), draw(st.integers(0, 4))
    box = st.tuples(st.integers(-3, 0), st.integers(-3, 0), st.integers(1, 4), st.integers(1, 4))
    return [[draw(box) for _ in range(cols)] for _ in range(rows)]


def _in_bounds(result: GritsResult) -> None:
    for value in (result.f, result.precision, result.recall, result.upper_bound):
        assert 0.0 <= value <= 1.0
    assert result.f <= result.upper_bound + TOLERANCE


@settings(max_examples=300)
@given(_text_grids(), _text_grids())
def test_grits_con_of_any_two_grids_is_bounded(
    reference: list[list[str]], output: list[list[str]]
) -> None:
    _in_bounds(grits_con(reference, output))


@settings(max_examples=300)
@given(_box_grids(), _box_grids())
def test_grits_top_of_any_two_grids_is_bounded(
    reference: list[list[Box]], output: list[list[Box]]
) -> None:
    _in_bounds(grits_top(reference, output))


@settings(max_examples=200)
@given(_text_grids(), _box_grids())
def test_identical_grids_score_one(texts: list[list[str]], boxes: list[list[Box]]) -> None:
    for result in (grits_con(texts, texts), grits_top(boxes, boxes)):
        assert (result.f, result.precision, result.recall, result.upper_bound) == (1, 1, 1, 1)


def _document_scores(tree: DocTree, markdown: str) -> tuple[TableScores, TableScores] | None:
    reference = build_table_reference(tree)
    reference_grids = reference_table_grids(tree)
    layouts = project_markdown(markdown).tables
    output_grids = output_table_grids(parse_markdown(markdown))
    con = con_metric.score(reference, reference_grids, layouts, output_grids)
    top = top_metric.score(reference, reference_grids, layouts, output_grids)
    if con is None or top is None:
        assert con is None
        assert top is None
        return None
    return con, top


@settings(max_examples=150)
@given(doc_trees(with_footnotes=False))
def test_a_document_whose_tables_are_written_exactly_scores_one(tree: DocTree) -> None:
    scores = _document_scores(tree, render_reference_markdown(tree))
    if scores is None:
        return
    for metric in scores:
        assert all(value == 1.0 for value in metric.f), metric
        assert metric.unpaired_output == 0


@settings(max_examples=150)
@given(doc_trees(), doc_trees())
def test_document_values_are_bounded_whatever_the_output(tree: DocTree, other: DocTree) -> None:
    for markdown in (
        render_reference_markdown(tree),
        render_reference_markdown(other),
        render_reference_markdown(other) + "\n\n" + render_reference_markdown(tree),
    ):
        scores = _document_scores(tree, markdown)
        if scores is None:
            continue
        for metric in scores:
            for f, precision, recall, bound in zip(
                metric.f, metric.precision, metric.recall, metric.upper_bound, strict=True
            ):
                assert all(0.0 <= value <= 1.0 for value in (f, precision, recall, bound))
                assert f <= bound + TOLERANCE


def test_a_footnote_marker_in_a_cell_is_text_to_grits() -> None:
    # The reference cell "Ort" holds a footnote reference; the ground truth has no text for
    # it. The reference rendering writes the marker as <sup>1</sup>, which GriTS reads as
    # text (no policy tolerance): s(Ort, Ort1) = 2 * 3 / (3 + 4) = 6/7 at the one position.
    # Topology is untouched. (ADR 0040: an open point.)
    noted = {"inlines": [*text("Ort"), {"type": "footnote_ref", "id": "n1"}]}
    note = {"type": "footnote", "id": "n1", "blocks": [paragraph("Note")]}
    tree = document(table([noted, cell("y")], [cell("z"), cell("w")]), footnotes=[note])
    scores = _document_scores(tree, render_reference_markdown(tree))
    assert scores is not None
    con, top = scores
    # 4 positions: Ort-Ort1 6/7, the other three 1: sum 3 + 6/7 over 4.
    assert con.f[0] == (3 + 6 / 7) / 4
    assert top.f == (1.0,)
