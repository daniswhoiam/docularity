"""Properties of GriTS, on grids and on whole documents (S1.5 WP4; ADR 0040).

* Every value is in [0, 1].
* Identical tables score 1 on both metrics: as grids, and as a document whose tables are
  written exactly (the harness's reference rendering, which writes spans as spans).
* F never exceeds the upper bound. Both are computed from sums over different orders of the
  same terms, so the comparison allows 1e-12.
"""

from __future__ import annotations

import pytest
from hypothesis import event, given, settings
from hypothesis import strategies as st

from docularity.corpus.tree import DocTree
from docularity.scoring.candidate import project_markdown
from docularity.scoring.cell_readings import MAX_ELEMENTS_ONE_BY_ONE, marker_elements
from docularity.scoring.grits import Box, GritsResult, grits_con, grits_top
from docularity.scoring.grits_tables import TableScores, reference_table_grids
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
    con = con_metric.score(reference, reference_grids, layouts)
    top = top_metric.score(reference, reference_grids, layouts)
    if con is None or top is None:
        assert con is None
        assert top is None
        return None
    return con, top


@settings(max_examples=150)
@given(doc_trees())
def test_a_document_whose_tables_are_written_exactly_scores_one(tree: DocTree) -> None:
    """The reference rendering scores 1 on every table of every generated tree. The trees
    hold every hostile shape, footnote references in cells and text with the shape of a
    marker among them (support.trees). The one exception is the stated limit of the shared
    readings (S15-Q16, ADR 0040): where a cell of the rendering holds more than three
    marker-shaped elements in a document with footnotes, only all kept and all set apart are
    tried, and a cell that mixes markers and marker-shaped content can be neither. There
    GriTS-Con is only bounded; GriTS-Top reads no text and is 1 everywhere."""
    reference = build_table_reference(tree)
    rendering = render_reference_markdown(tree)
    beyond = reference.n_footnotes > 0 and any(
        len(marker_elements(cell.text)) > MAX_ELEMENTS_ONE_BY_ONE
        for layout in project_markdown(rendering).tables
        for cell in layout.cells
    )
    event(f"a cell beyond {MAX_ELEMENTS_ONE_BY_ONE} marker-shaped elements: {beyond}")
    scores = _document_scores(tree, rendering)
    if scores is None:
        return
    con, top = scores
    assert top.f == (1.0,) * len(top.f)
    for metric in scores:
        assert metric.unpaired_output == 0
    if not beyond:
        assert con.f == (1.0,) * len(con.f)
    else:
        assert all(0.0 <= value <= 1.0 for value in con.f)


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


def test_the_limit_of_the_readings_beyond_three_marker_shaped_elements() -> None:
    """S15-Q16 (deferred), with the case ADR 0039 states: the cell "120 m²" with three
    references, written by the reference rendering as 120 m²<sup>1</sup><sup>2</sup>
    <sup>3</sup>. Four marker-shaped elements (the superscript two among them), so the only
    readings are all kept, "120 m²123", and all set apart, "120 m"; neither is the reference
    text "120 m²". The closer: s(120 m², 120 m) = 2 * 5 / 11 = 10/11, against
    s(120 m², 120 m²123) = 2 * 6 / 15 = 4/5. Over the 2 x 2 table: (3 + 10/11) / 4.
    GriTS-Top reads no text."""
    notes = [
        {"type": "footnote", "id": f"n{k}", "blocks": [paragraph(f"Anm. {k}")]} for k in (1, 2, 3)
    ]
    references = [{"type": "footnote_ref", "id": f"n{k}"} for k in (1, 2, 3)]
    mixed = {"inlines": [*text("120 m²"), *references]}
    tree = document(table([mixed, cell("y")], [cell("z"), cell("w")]), footnotes=notes)
    rendering = render_reference_markdown(tree)
    (layout,) = project_markdown(rendering).tables
    assert max(len(marker_elements(c.text)) for c in layout.cells) > MAX_ELEMENTS_ONE_BY_ONE
    scores = _document_scores(tree, rendering)
    assert scores is not None
    con, top = scores
    assert con.f[0] == pytest.approx((3 + 10 / 11) / 4, abs=1e-15)
    assert top.f == (1.0,)
