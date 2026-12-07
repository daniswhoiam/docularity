"""``teds_policy``: the published measure on canonical grids, with policy 4.1 made equivalent."""

from __future__ import annotations

import time

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from docularity.corpus.tree import DocTree
from docularity.scoring.candidate import project_markdown
from docularity.scoring.grid import Grid, GridCell, Layout
from docularity.scoring.html_dom import ProjectionError
from docularity.scoring.metrics import teds_policy
from docularity.scoring.pieces import UnitText
from docularity.scoring.records import MetricScore
from docularity.scoring.reference import build_table_reference
from docularity.scoring.tree_edit import size
from support.tables import cell, document, html_table, paragraph, pipe_table, table, text


def score(tree: DocTree, markdown: str) -> MetricScore:
    return teds_policy.score(build_table_reference(tree), project_markdown(markdown).tables)


def value(tree: DocTree, markdown: str) -> float:
    result = score(tree, markdown)
    assert result.value is not None
    assert result.precision is None
    assert result.recall is None
    return result.value


SIMPLE = document(table(["Region", "Umsatz"], ["Nord", "10"], ["Süd", "20"]))
#: The tree of SIMPLE: a table node, three rows and six cells.
SIMPLE_NODES = 10

# ---------------------------------------------------------------------------
# The definition
# ---------------------------------------------------------------------------


def test_the_tree_of_a_table() -> None:
    (grid,) = build_table_reference(SIMPLE).tables
    tree = teds_policy.table_tree(grid)
    assert size(tree) == SIMPLE_NODES
    assert tree.label == "table"
    assert [row.label for row in tree.children] == ["tr", "tr", "tr"]
    assert [cell.label for cell in tree.children[1].children] == [
        teds_policy.CellLabel(rowspan=1, colspan=1, index=2),
        teds_policy.CellLabel(rowspan=1, colspan=1, index=3),
    ]


def test_the_same_table_scores_one() -> None:
    result = score(SIMPLE, pipe_table(["Region", "Umsatz"], ["Nord", "10"], ["Süd", "20"]))
    assert result.value == 1.0
    assert result.counts == {"tables_reference": 1, "tables_output": 1, "tables_paired": 1}


def test_header_cells_and_row_groups_do_not_matter() -> None:
    markup = (
        "<table><thead><tr><th>Region</th><th>Umsatz</th></tr></thead><tbody>"
        "<tr><th>Nord</th><td>10</td></tr><tr><th>Süd</th><td>20</td></tr></tbody></table>"
    )
    assert value(SIMPLE, markup) == 1.0


def test_a_missing_cell_and_an_empty_cell_are_the_same() -> None:
    tree = document(table(["a", "b"], ["c", ""]))
    assert value(tree, html_table("<td>a</td><td>b</td>", "<td>c</td>")) == 1.0
    assert value(tree, html_table("<td>a</td><td>b</td>", "<td>c</td><td></td>")) == 1.0


def test_a_cell_with_other_text_costs_one_rename() -> None:
    markdown = pipe_table(["Region", "Umsatz"], ["Nord", "10"], ["Süd", "99"])
    assert value(SIMPLE, markdown) == 1 - 1 / SIMPLE_NODES


def test_text_that_is_partly_right_costs_part_of_a_rename() -> None:
    """One of three tokens differs: the rename costs 1/3."""
    tree = document(table(["Umsatz netto 2024", "x"]))
    markdown = pipe_table(["Umsatz brutto 2024", "x"])
    assert value(tree, markdown) == pytest.approx(1 - (1 / 3) / 4)
    # Token order matters: this is an edit distance, not a multiset.
    assert value(tree, pipe_table(["2024 netto Umsatz", "x"])) == pytest.approx(1 - (2 / 3) / 4)


def test_an_emptied_cell_costs_one_rename() -> None:
    markdown = pipe_table(["Region", "Umsatz"], ["Nord", "10"], ["Süd", ""])
    assert value(SIMPLE, markdown) == 1 - 1 / SIMPLE_NODES


def test_a_missing_row_costs_the_row_and_its_cells() -> None:
    markdown = pipe_table(["Region", "Umsatz"], ["Süd", "20"])
    assert value(SIMPLE, markdown) == 1 - 3 / SIMPLE_NODES


def test_an_added_row_is_measured_against_the_larger_tree() -> None:
    markdown = pipe_table(["Region", "Umsatz"], ["Nord", "10"], ["Süd", "20"], ["West", "30"])
    assert value(SIMPLE, markdown) == 1 - 3 / (SIMPLE_NODES + 3)


def test_an_added_column_costs_one_cell_per_row() -> None:
    markdown = pipe_table(["Region", "Umsatz", "x"], ["Nord", "10", "y"], ["Süd", "20", "z"])
    assert value(SIMPLE, markdown) == 1 - 3 / (SIMPLE_NODES + 3)


def test_a_table_of_the_same_shape_with_other_text_keeps_the_structure_credit() -> None:
    """As a pair, every cell is renamed at cost 1; the table node and the rows are free."""
    markdown = pipe_table(["a", "b"], ["c", "d"], ["e", "f"])
    (reference,) = build_table_reference(SIMPLE).tables
    (layout,) = project_markdown(markdown).tables
    similarity = teds_policy.table_similarity(reference, layout.grid, markers_possible=False)
    assert similarity == 1 - 6 / SIMPLE_NODES


def test_a_table_with_nothing_in_common_is_not_paired() -> None:
    """B3 (ADR 0022): tables that share no content stay unpaired, so the
    structure credit above is never given in a document: the ground-truth table
    is missed and the output table is extra."""
    markdown = pipe_table(["a", "b"], ["c", "d"], ["e", "f"])
    assert value(SIMPLE, markdown) == 0.0
    shared = pipe_table(["a", "b"], ["c", "d"], ["e", "20"])
    assert value(SIMPLE, shared) > 0.0


def test_the_value_never_falls_below_zero() -> None:
    """One row of seven cells against four rows of one cell, nothing in common:
    9 nodes each, and the cheapest edit script costs 12 (delete the row, insert
    four rows, rename four cells, delete three). The published formula gives -1/3."""
    wide = document(table([f"a{index}" for index in range(7)]))
    tall = pipe_table(["b0"], ["b1"], ["b2"], ["b3"])
    (reference,) = build_table_reference(wide).tables
    (layout,) = project_markdown(tall).tables
    assert size(teds_policy.table_tree(reference)) == size(teds_policy.table_tree(layout.grid)) == 9
    assert teds_policy.table_similarity(reference, layout.grid, markers_possible=False) == 0.0


def test_flattened_text_and_empty_output_score_zero() -> None:
    assert value(SIMPLE, "Region Umsatz Nord 10 Süd 20\n") == 0.0
    assert value(SIMPLE, "") == 0.0


def test_the_metric_does_not_apply_without_a_table_that_holds_text() -> None:
    for tree in (document(paragraph("Nur Text.")), document(table(["", ""]))):
        assert score(tree, pipe_table(["a", "b"])) == MetricScore(value=None)


# ---------------------------------------------------------------------------
# Merged cells (policy 4.1)
# ---------------------------------------------------------------------------

MERGED = document(
    table(
        [cell("Region", rowspan=2, header=True), cell("Umsatz", colspan=2, header=True)],
        ["2024", "2025"],
        ["Nord", "10", "12"],
    )
)
#: table + 3 rows + 7 cells
MERGED_NODES = 11


@pytest.mark.parametrize(
    "markdown",
    [
        html_table(
            '<th rowspan="2">Region</th><th colspan="2">Umsatz</th>',
            "<td>2024</td><td>2025</td>",
            "<td>Nord</td><td>10</td><td>12</td>",
        ),
        pipe_table(["Region", "Umsatz", ""], ["", "2024", "2025"], ["Nord", "10", "12"]),
        pipe_table(
            ["Region", "Umsatz", "Umsatz"], ["Region", "2024", "2025"], ["Nord", "10", "12"]
        ),
        pipe_table(["Region", "Umsatz", ""], ["Region", "2024", "2025"], ["Nord", "10", "12"]),
        html_table(
            '<th rowspan="2">Region</th><th>Umsatz</th><th>Umsatz</th>',
            "<td>2024</td><td>2025</td>",
            "<td>Nord</td><td>10</td><td>12</td>",
        ),
    ],
    ids=["spans", "anchor-only", "duplicated", "mixed", "span-and-duplicate"],
)
def test_every_accepted_form_of_a_merged_cell_scores_one(markdown: str) -> None:
    assert value(MERGED, markdown) == 1.0


def test_a_covered_cell_with_a_different_value_keeps_the_area_as_written() -> None:
    """The output's first row has three cells where the document has two: the
    merged cell is renamed (its spans differ, cost 1) and one cell is added."""
    markdown = pipe_table(
        ["Region", "Umsatz", "Gewinn"], ["", "2024", "2025"], ["Nord", "10", "12"]
    )
    assert value(MERGED, markdown) == 1 - 2 / (MERGED_NODES + 1)


def test_the_value_missing_from_the_anchor_keeps_the_area_as_written() -> None:
    markdown = pipe_table(["Region", "", "Umsatz"], ["", "2024", "2025"], ["Nord", "10", "12"])
    assert value(MERGED, markdown) == 1 - 2 / (MERGED_NODES + 1)


def test_a_span_the_document_does_not_have_costs_a_rename() -> None:
    markup = html_table(
        '<td colspan="2">Region</td>', "<td>Nord</td><td>10</td>", "<td>Süd</td><td>20</td>"
    )
    # "Region" has other spans (1), "Umsatz" is gone (1).
    assert value(SIMPLE, markup) == 1 - 2 / SIMPLE_NODES


def test_a_cell_reaching_across_the_edge_of_a_merged_area_blocks_the_rewrite() -> None:
    tree = document(table([cell("A", colspan=2), "b"], ["c", "d", "e"]))
    exact = html_table('<td colspan="2">A</td><td>b</td>', "<td>c</td><td>d</td><td>e</td>")
    assert value(tree, exact) == 1.0
    across = html_table('<td>A</td><td colspan="2"></td>', "<td>c</td><td>d</td><td>e</td>")
    assert value(tree, across) < 1.0


def test_an_empty_merged_cell_may_be_written_as_empty_cells() -> None:
    tree = document(table([cell("", colspan=2), "b"], ["c", "d", "e"]))
    assert value(tree, pipe_table(["", "", "b"], ["c", "d", "e"])) == 1.0
    assert value(tree, pipe_table(["", "x", "b"], ["c", "d", "e"])) < 1.0


ALL_MERGED_DOWN = document(table([cell("A", rowspan=2), cell("B", rowspan=2)], [], ["c", "d"]))


@pytest.mark.parametrize(
    "markdown",
    [
        html_table('<td rowspan="2">A</td><td rowspan="2">B</td>', "", "<td>c</td><td>d</td>"),
        pipe_table(["A", "B"], ["", ""], ["c", "d"]),
        pipe_table(["A", "B"], ["A", "B"], ["c", "d"]),
        pipe_table(["A", "B"], ["A", ""], ["c", "d"]),
    ],
    ids=["spans", "anchor-only", "duplicated", "mixed"],
)
def test_a_row_made_only_of_spans_from_above_can_be_written_all_three_ways(markdown: str) -> None:
    assert value(ALL_MERGED_DOWN, markdown) == 1.0


def test_rewriting_keeps_every_position_covered_once() -> None:
    (reference,) = build_table_reference(MERGED).tables
    (layout,) = project_markdown(
        pipe_table(["Region", "Umsatz", "Umsatz"], ["Region", "2024", "2025"], ["Nord", "10", "12"])
    ).tables
    rewritten = teds_policy.with_reference_spans(reference, layout.grid, markers_possible=False)
    assert teds_policy.same_table(reference, rewritten, markers_possible=False)
    assert [(item.anchor, item.rowspan, item.colspan) for item in rewritten.cells] == [
        (item.anchor, item.rowspan, item.colspan) for item in reference.cells
    ]
    covered = [position for item in rewritten.cells for position in item.positions()]
    assert len(covered) == len(set(covered)) == rewritten.n_rows * rewritten.n_cols


# ---------------------------------------------------------------------------
# Footnote markers
# ---------------------------------------------------------------------------

NOTED = document(
    table(["Wert", {"inlines": [*text("12"), {"type": "footnote_ref", "id": "n"}]}]),
    footnotes=[{"type": "footnote", "id": "n", "blocks": [paragraph("Geschätzt.")]}],
)


def test_a_footnote_marker_in_a_cell_is_optional() -> None:
    assert value(NOTED, pipe_table(["Wert", "12"])) == 1.0
    assert value(NOTED, pipe_table(["Wert", "12<sup>1</sup>"])) == 1.0
    assert value(NOTED, pipe_table(["Wert", "12\u00b9"])) == 1.0


def test_footnote_text_placed_inline_in_the_cell_is_accepted() -> None:
    """Policy section 2: "Inline placement of the footnote text is also accepted"."""
    assert value(NOTED, pipe_table(["Wert", "12 Geschätzt."])) == 1.0
    # A cell that holds something else is compared with the closest accepted text:
    # "12 Geschätzt" against "12 Geschätzt ." is one of three tokens off.
    assert value(NOTED, pipe_table(["Wert", "12 Geschätzt"])) == pytest.approx(1 - (1 / 3) / 4)


def test_a_cell_that_matches_in_no_reading_is_compared_in_the_closer_one() -> None:
    """With the marker set apart, "13" is one token off "12"; kept, "131" is as far."""
    assert value(NOTED, pipe_table(["Wert", "13<sup>1</sup>"])) == 1 - 1 / 4


def test_without_footnotes_a_marker_shaped_element_is_part_of_the_cell() -> None:
    tree = document(table(["Wert", "12"]))
    assert value(tree, pipe_table(["Wert", "12<sup>1</sup>"])) == 1 - 1 / 4


# ---------------------------------------------------------------------------
# Several tables
# ---------------------------------------------------------------------------

NUMBERS_MD = pipe_table(["Jahr", "Wert"], ["2024", "10"])
WORDS_MD = pipe_table(["Stadt", "Land"], ["Köln", "NRW"])
TWO = document(
    table(["Jahr", "Wert"], ["2024", "10"]),
    paragraph("Dazwischen."),
    table(["Stadt", "Land"], ["Köln", "NRW"]),
)


def test_tables_are_paired_by_content() -> None:
    assert value(TWO, f"{WORDS_MD}\n{NUMBERS_MD}") == 1.0


def test_a_missing_table_contributes_zero() -> None:
    result = score(TWO, NUMBERS_MD)
    assert result.value == 0.5
    assert result.counts == {"tables_reference": 2, "tables_output": 1, "tables_paired": 1}


def test_an_added_table_contributes_zero() -> None:
    extra = pipe_table(["x", "y"])
    assert value(TWO, f"{NUMBERS_MD}\n{WORDS_MD}\n{extra}") == pytest.approx(2 / 3)


# ---------------------------------------------------------------------------
# Limits and properties
# ---------------------------------------------------------------------------


def test_a_pair_of_tables_too_large_to_compare_is_refused() -> None:
    def big(rows: int) -> Grid:
        cells = tuple(
            GridCell(row, col, 1, 1, UnitText.plain((f"r{row}c{col}",)))
            for row in range(rows)
            for col in range(9)
        )
        return Grid(n_rows=rows, n_cols=9, cells=cells)

    side = int(teds_policy.MAX_TABLE_NODE_PAIRS**0.5) // 10 + 2
    large = big(side)
    changed = Grid(
        n_rows=large.n_rows,
        n_cols=large.n_cols,
        cells=(GridCell(0, 0, 1, 1, UnitText.plain(("anders",))), *large.cells[1:]),
    )
    with pytest.raises(ProjectionError, match="too large to compare"):
        teds_policy.table_similarity(large, changed, markers_possible=False)


def test_the_same_table_scores_one_at_any_size() -> None:
    """The reviewer's case: a valid table of 300 rows and 6 columns, rendered
    faithfully. Two tables that are the same need no edit distance."""
    rows = [[f"r{row}c{col}" for col in range(6)] for row in range(300)]
    tree = document(table(*rows))
    started = time.process_time()
    assert value(tree, pipe_table(*rows)) == 1.0
    assert time.process_time() - started < 20.0


def test_many_marker_shaped_elements_do_not_multiply_the_work() -> None:
    """The reviewer's case: every cell with six superscripts, in a document with footnotes."""
    rows = [[f"w{row}x{col}" for col in range(6)] for row in range(40)]
    noted = document(
        table(*rows),
        {"type": "paragraph", "inlines": [*text("Text"), {"type": "footnote_ref", "id": "n"}]},
        footnotes=[{"type": "footnote", "id": "n", "blocks": [paragraph("Anm.")]}],
    )
    marked = [[f"{value_}" + "<sup>1</sup>" * 6 for value_ in row] for row in rows]
    marked[3][2] = "anders"  # so that a distance has to be computed
    started = time.process_time()
    result = value(noted, pipe_table(*marked) + "\nText\n\nAnm.\n")
    assert time.process_time() - started < 20.0
    assert result == pytest.approx(1 - 1 / 281)


_cell_texts = st.sampled_from(["", "a", "b", "a b", "c d e"])


@st.composite
def plain_grids(draw: st.DrawFn) -> Grid:
    """A small table without merged cells, in canonical form."""
    n_rows = draw(st.integers(1, 3))
    n_cols = draw(st.integers(1, 3))
    cells = tuple(
        GridCell(row, col, 1, 1, UnitText.plain(tuple(draw(_cell_texts).split())))
        for row in range(n_rows)
        for col in range(n_cols)
    )
    return Layout(n_rows=n_rows, n_cols=n_cols, cells=cells).grid


@settings(max_examples=300, deadline=None)
@given(plain_grids(), plain_grids())
def test_similarity_is_symmetric_and_in_the_unit_interval(a: Grid, b: Grid) -> None:
    if a.blank or b.blank:
        return
    forth = teds_policy.table_similarity(a, b, markers_possible=False)
    back = teds_policy.table_similarity(b, a, markers_possible=False)
    assert forth == pytest.approx(back)
    assert 0.0 <= forth <= 1.0
    assert (forth == 1.0) == (a == b)


@settings(max_examples=200, deadline=None)
@given(plain_grids())
def test_a_table_is_as_similar_to_itself_as_can_be(grid: Grid) -> None:
    if not grid.blank:
        assert teds_policy.table_similarity(grid, grid, markers_possible=False) == 1.0
