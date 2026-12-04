"""The table view: layouts from output, canonical grids, and ground-truth grids."""

from __future__ import annotations

import time

import pytest

from docularity.corpus.tree import DocTree
from docularity.scoring.candidate import project_markdown
from docularity.scoring.grid import (
    MAX_GRID_POSITIONS,
    MAX_TABLE_NESTING,
    Grid,
    Layout,
    LineKind,
)
from docularity.scoring.html_dom import ProjectionError
from docularity.scoring.reference import build_table_reference
from docularity.scoring.tables import TablePair, fit

type Cell = tuple[int, int, int, int, str]


def layouts(markdown: str) -> tuple[Layout, ...]:
    return project_markdown(markdown).tables


def cells(grid: Grid) -> list[Cell]:
    """(row, column, rowspan, colspan, text) of every cell that holds text."""
    return [
        (cell.row, cell.col, cell.rowspan, cell.colspan, " ".join(cell.text.tokens))
        for cell in grid.cells
        if not cell.text.blank
    ]


def blanks(grid: Grid) -> list[tuple[int, int]]:
    return [cell.anchor for cell in grid.cells if cell.text.blank]


def grid_of(markdown: str) -> Grid:
    (layout,) = layouts(markdown)
    return layout.grid


def shape(grid: Grid) -> tuple[int, int]:
    return grid.n_rows, grid.n_cols


def html(*rows: str) -> str:
    return "<table>" + "".join(f"<tr>{row}</tr>" for row in rows) + "</table>"


# ---------------------------------------------------------------------------
# Pipe tables and HTML tables are the same thing
# ---------------------------------------------------------------------------

PIPE = "| a | b |\n|---|---|\n| 1 | 2 |\n"


def test_a_pipe_table_is_a_grid() -> None:
    grid = grid_of(PIPE)
    assert shape(grid) == (2, 2)
    assert cells(grid) == [
        (0, 0, 1, 1, "a"),
        (0, 1, 1, 1, "b"),
        (1, 0, 1, 1, "1"),
        (1, 1, 1, 1, "2"),
    ]


@pytest.mark.parametrize(
    "markup",
    [
        html("<td>a</td><td>b</td>", "<td>1</td><td>2</td>"),
        html("<th>a</th><th>b</th>", "<td>1</td><td>2</td>"),
        html("<th>a</th><th>b</th>", "<th>1</th><th>2</th>"),
        "<table><thead><tr><th>a<th>b</thead><tbody><tr><td>1<td>2</tbody></table>",
        "<table>\n<tr>\n<td>a</td>\n<td>b</td>\n</tr>\n<tr>\n<td>1</td>\n<td>2</td>\n</tr>\n</table>",
    ],
)
def test_an_html_table_gives_the_same_grid_and_header_cells_are_cells(markup: str) -> None:
    assert grid_of(markup) == grid_of(PIPE)


def test_cell_text_is_normalized_and_line_breaks_are_whitespace() -> None:
    grid = grid_of(
        html("<td>erste<br>Zeile</td><td><p>ein</p><p>Absatz</p></td>", "<td>**x**</td>")
    )
    assert cells(grid)[:2] == [(0, 0, 1, 1, "erste Zeile"), (0, 1, 1, 1, "ein Absatz")]
    grid = grid_of("| a |\n|---|\n| **fett** und *kursiv* |\n")
    assert cells(grid)[1] == (1, 0, 1, 1, "fett und kursiv")


def test_text_outside_cells_is_not_part_of_the_grid() -> None:
    markup = "<table><caption>Tabelle 1</caption><tr><td>a</td></tr></table>"
    assert cells(grid_of(markup)) == [(0, 0, 1, 1, "a")]


# ---------------------------------------------------------------------------
# Blank rows and columns
# ---------------------------------------------------------------------------


def test_a_blank_header_row_is_not_a_row() -> None:
    """GFM cannot write a table without a header row, so a headerless table gets a blank one."""
    grid = grid_of("|   |   |\n|---|---|\n| 1 | 2 |\n| 3 | 4 |\n")
    assert shape(grid) == (2, 2)
    assert cells(grid)[0] == (0, 0, 1, 1, "1")


def test_blank_rows_and_columns_are_removed_wherever_they_stand() -> None:
    grid = grid_of(
        html(
            "<td></td><td></td><td></td>",
            "<td>a</td><td> </td><td>b</td>",
            "<td></td><td>&nbsp;</td><td></td>",
            "<td>c</td><td></td><td>d</td>",
        )
    )
    assert shape(grid) == (2, 2)
    assert cells(grid) == [
        (0, 0, 1, 1, "a"),
        (0, 1, 1, 1, "b"),
        (1, 0, 1, 1, "c"),
        (1, 1, 1, 1, "d"),
    ]


def test_an_empty_cell_in_a_row_with_text_stays() -> None:
    grid = grid_of(html("<td>a</td><td></td>", "<td></td><td>b</td>"))
    assert shape(grid) == (2, 2)
    assert blanks(grid) == [(0, 1), (1, 0)]


def test_a_table_without_text_is_not_a_table() -> None:
    assert layouts(html("<td></td><td> </td>", "<td></td>")) == ()
    assert layouts("|  |  |\n|---|---|\n|  |  |\n") == ()
    assert layouts("<table></table>") == ()


def test_a_position_no_cell_covers_is_an_empty_cell() -> None:
    ragged = grid_of(html("<td>a</td><td>b</td><td>c</td>", "<td>d</td>"))
    padded = grid_of(html("<td>a</td><td>b</td><td>c</td>", "<td>d</td><td></td><td></td>"))
    assert ragged == padded
    assert blanks(ragged) == [(1, 1), (1, 2)]


# ---------------------------------------------------------------------------
# Spans, laid out as the HTML table model does
# ---------------------------------------------------------------------------


def test_rowspan_and_colspan() -> None:
    grid = grid_of(
        html(
            '<td rowspan="2">A</td><td colspan="2">B</td>',
            "<td>c</td><td>d</td>",
            "<td>e</td><td>f</td><td>g</td>",
        )
    )
    assert shape(grid) == (3, 3)
    assert cells(grid) == [
        (0, 0, 2, 1, "A"),
        (0, 1, 1, 2, "B"),
        (1, 1, 1, 1, "c"),
        (1, 2, 1, 1, "d"),
        (2, 0, 1, 1, "e"),
        (2, 1, 1, 1, "f"),
        (2, 2, 1, 1, "g"),
    ]
    assert blanks(grid) == []


def test_a_row_that_holds_text_only_through_a_span_is_a_row() -> None:
    grid = grid_of(html('<td rowspan="2">A</td><td rowspan="2">B</td>', ""))
    assert shape(grid) == (2, 2)
    assert cells(grid) == [(0, 0, 2, 1, "A"), (0, 1, 2, 1, "B")]
    assert grid.rows_without_own_text() == {1}
    assert grid.rows()[1] == []


def test_the_span_of_an_empty_cell_shrinks_with_the_blank_rows_it_crossed() -> None:
    grid = grid_of(html('<td>A</td><td rowspan="2" colspan="2"></td>', "<td></td>", "<td>B</td>"))
    assert shape(grid) == (2, 1)
    assert cells(grid) == [(0, 0, 1, 1, "A"), (1, 0, 1, 1, "B")]


@pytest.mark.parametrize(
    ("attribute", "expected"),
    [
        ('colspan="2"', 2),
        ('colspan=" 2 "', 2),
        ('colspan="02"', 2),
        ('colspan="+2"', 2),
        ('colspan="2.5"', 2),
        ('colspan="2px"', 2),
        ('colspan="2;3"', 2),
        ('colspan="0"', 1),
        ('colspan="-2"', 1),
        ('colspan="-0"', 1),
        ('colspan="zwei"', 1),
        ('colspan=""', 1),
        ('colspan="."', 1),
        ('colspan="²"', 1),
        ('colspan="99999"', 1000),
    ],
)
def test_span_attributes_are_read_the_way_html_reads_them(attribute: str, expected: int) -> None:
    grid = grid_of(html(f"<td {attribute}>A</td>", "<td>b</td>"))
    assert cells(grid)[0] == (0, 0, 1, expected, "A")


def test_a_rowspan_stops_at_the_last_row() -> None:
    grid = grid_of(html('<td rowspan="9">A</td><td>b</td>', "<td>c</td>"))
    assert cells(grid) == [(0, 0, 2, 1, "A"), (0, 1, 1, 1, "b"), (1, 1, 1, 1, "c")]


def test_a_rowspan_stops_at_the_end_of_its_row_group() -> None:
    markup = (
        '<table><thead><tr><th rowspan="3">H</th><th>X</th></tr></thead>'
        "<tbody><tr><td>a</td><td>b</td></tr><tr><td>c</td><td>d</td></tr></tbody></table>"
    )
    assert cells(grid_of(markup)) == [
        (0, 0, 1, 1, "H"),
        (0, 1, 1, 1, "X"),
        (1, 0, 1, 1, "a"),
        (1, 1, 1, 1, "b"),
        (2, 0, 1, 1, "c"),
        (2, 1, 1, 1, "d"),
    ]


def test_rowspan_zero_reaches_the_end_of_the_row_group() -> None:
    markup = (
        '<table><tbody><tr><td rowspan="0">A</td><td>b</td></tr><tr><td>c</td></tr>'
        "<tr><td>d</td></tr></tbody><tbody><tr><td>e</td><td>f</td></tr></tbody></table>"
    )
    assert cells(grid_of(markup)) == [
        (0, 0, 3, 1, "A"),
        (0, 1, 1, 1, "b"),
        (1, 1, 1, 1, "c"),
        (2, 1, 1, 1, "d"),
        (3, 0, 1, 1, "e"),
        (3, 1, 1, 1, "f"),
    ]


def test_row_groups_come_in_the_order_a_browser_shows_them() -> None:
    markup = (
        "<table><tfoot><tr><td>Summe</td></tr></tfoot><tbody><tr><td>Wert</td></tr></tbody>"
        "<thead><tr><th>Kopf</th></tr></thead></table>"
    )
    assert [text for *_, text in cells(grid_of(markup))] == ["Kopf", "Wert", "Summe"]


def test_a_later_cell_is_cut_short_where_an_earlier_one_stands() -> None:
    grid = grid_of(html('<td>x</td><td rowspan="2">A</td>', '<td colspan="2">B</td><td>c</td>'))
    assert cells(grid) == [
        (0, 0, 1, 1, "x"),
        (0, 1, 2, 1, "A"),
        (1, 0, 1, 1, "B"),
        (1, 2, 1, 1, "c"),
    ]
    assert len(grid.covering()) == sum(cell.rowspan * cell.colspan for cell in grid.cells)


def test_a_rowspan_is_cut_short_too() -> None:
    grid = grid_of(
        html('<td>x</td><td rowspan="3">A</td>', '<td rowspan="2" colspan="1">B</td>', "")
    )
    assert cells(grid) == [(0, 0, 1, 1, "x"), (0, 1, 3, 1, "A"), (1, 0, 2, 1, "B")]


def test_every_position_belongs_to_exactly_one_cell() -> None:
    grid = grid_of(
        html(
            '<td rowspan="2" colspan="2">A</td><td>b</td>',
            '<td rowspan="3">c</td>',
            '<td colspan="5">d</td>',
            "<td>e</td>",
        )
    )
    covered = [position for cell in grid.cells for position in cell.positions()]
    assert len(covered) == len(set(covered)) == grid.n_rows * grid.n_cols


def test_a_table_declaring_too_many_positions_is_refused() -> None:
    rows = MAX_GRID_POSITIONS // 1000 + 1
    with pytest.raises(ProjectionError, match="grid positions"):
        layouts(html(*['<td colspan="1000">x</td>'] * rows))
    assert len(layouts(html(*['<td colspan="1000">x</td>'] * 3))) == 1


# ---------------------------------------------------------------------------
# Which elements are tables and cells
# ---------------------------------------------------------------------------


def test_every_table_with_text_is_found_in_document_order() -> None:
    found = layouts(f"{PIPE}\ntext\n\n{html('<td>x</td>')}\n\n> | q |\n> |---|\n> | r |\n")
    assert [[text for *_, text in cells(layout.grid)] for layout in found] == [
        ["a", "b", "1", "2"],
        ["x"],
        ["q", "r"],
    ]


def test_a_nested_table_is_a_table_and_part_of_the_cell_it_stands_in() -> None:
    inner = html("<td>i</td><td>j</td>")
    outer, nested = layouts(html(f"<td>vor {inner} nach</td><td>b</td>"))
    assert cells(outer.grid) == [(0, 0, 1, 1, "vor i j nach"), (0, 1, 1, 1, "b")]
    assert cells(nested.grid) == [(0, 0, 1, 1, "i"), (0, 1, 1, 1, "j")]


def test_what_a_browser_hides_is_not_in_the_grid() -> None:
    assert layouts("<table hidden><tr><td>x</td></tr></table>") == ()
    grid = grid_of(
        "<table><tr><td>a</td><td hidden>geheim</td><td>b</td></tr>"
        "<tr hidden><td>geheim</td></tr><tr><td>c</td></tr></table>"
    )
    assert cells(grid) == [(0, 0, 1, 1, "a"), (0, 1, 1, 1, "b"), (1, 0, 1, 1, "c")]


def test_a_cell_with_a_marker_shaped_element_has_two_readings() -> None:
    grid = grid_of(html("<td>12<sup>a</sup></td><td>b</td>"))
    marked = grid.cells[0].text
    assert (marked.tokens, marked.inline_tokens) == (("12",), ("12a",))
    assert marked.matches(("12",), markers_possible=True)
    assert marked.matches(("12a",), markers_possible=True)
    assert not marked.matches(("12",), markers_possible=False)
    plain = grid.cells[1].text
    assert plain.tokens == plain.inline_tokens == ("b",)


def test_tables_nested_too_deeply_are_refused() -> None:
    """Each level reads the text of everything inside it again."""

    def nested(depth: int) -> str:
        return "<table><tr><td>" * depth + "x" + "</td></tr></table>" * depth

    assert len(layouts(nested(MAX_TABLE_NESTING))) == MAX_TABLE_NESTING
    with pytest.raises(ProjectionError, match="tables nest deeper"):
        layouts(nested(MAX_TABLE_NESTING + 1))


def test_pipe_table_rows_longer_than_the_header_keep_their_cells() -> None:
    grid = grid_of("| a |\n|---|\n| 1 | 2 |\n")
    assert shape(grid) == (2, 2)
    assert cells(grid) == [(0, 0, 1, 1, "a"), (1, 0, 1, 1, "1"), (1, 1, 1, 1, "2")]


# ---------------------------------------------------------------------------
# The canonical forms of an output table against a ground-truth table
# ---------------------------------------------------------------------------

SPANNED_DOWN = html('<td rowspan="2">A</td><td rowspan="2">B</td>', "", "<td>c</td><td>d</td>")


def fitted(reference: Grid, markdown: str) -> TablePair:
    (layout,) = layouts(markdown)
    return fit(reference, layout, markers_possible=False)


def test_a_blank_row_may_stay_where_the_reference_has_a_row_without_own_text() -> None:
    """Anchor-only form of two cells merged down: the second row is blank in the
    output, but it is a row of the document (policy 4.1)."""
    reference = grid_of(SPANNED_DOWN)
    assert reference.rows_without_own_text() == {1}
    assert reference.row_kinds == (LineKind.HARD, LineKind.SPANNED, LineKind.HARD)
    pair = fitted(reference, "| A | B |\n|---|---|\n|   |   |\n| c | d |\n")
    assert shape(pair.output) == (3, 2)
    assert cells(pair.output) == [
        (0, 0, 1, 1, "A"),
        (0, 1, 1, 1, "B"),
        (2, 0, 1, 1, "c"),
        (2, 1, 1, 1, "d"),
    ]
    assert pair.tally.matched == 4


def test_a_blank_column_may_stay_where_the_reference_has_a_column_without_own_text() -> None:
    reference = grid_of(
        html('<td colspan="2">A</td><td>x</td>', '<td colspan="2">B</td><td>y</td>')
    )
    assert reference.cols_without_own_text() == {1}
    pair = fitted(reference, "| A |  | x |\n|---|---|---|\n| B |  | y |\n")
    assert shape(pair.output) == (2, 3)
    assert pair.tally.matched == 4


def test_any_one_of_several_blank_rows_may_fill_such_a_row() -> None:
    reference = grid_of(SPANNED_DOWN)
    pair = fitted(reference, "|  |  |\n|---|---|\n| A | B |\n|  |  |\n|  |  |\n| c | d |\n")
    # One of the two blank rows that land on index 1 stays; the leading blank row
    # can never stay.
    assert shape(pair.output) == (3, 2)
    assert [cell[:2] for cell in cells(pair.output)] == [(0, 0), (0, 1), (2, 0), (2, 1)]


def test_an_ordinary_reference_gives_the_canonical_form() -> None:
    reference = grid_of(PIPE)
    (output,) = layouts("|  |  |\n|---|---|\n| a | b |\n|  |  |\n| 1 | 2 |\n")
    pair = fit(reference, output, markers_possible=False)
    assert pair.output == output.grid == reference
    assert pair.forms == ((reference, output.grid),)


def test_thousands_of_blank_rows_are_fitted_without_a_cap() -> None:
    """1.1.0 tried at most 16 forms; the fitting now has no cap and stays linear."""
    reference = grid_of(SPANNED_DOWN)
    blank_rows = "|  |  |\n" * 2000
    started = time.process_time()
    pair = fitted(reference, f"| A | B |\n|---|---|\n{blank_rows}| c | d |\n")
    assert time.process_time() - started < 10.0
    assert shape(pair.output) == (3, 2)
    assert pair.tally.matched == 4


# ---------------------------------------------------------------------------
# Ground truth
# ---------------------------------------------------------------------------


def text(value: str) -> list[dict[str, object]]:
    return [{"type": "text", "text": value}]


def reference_grids(*tables: list[list[dict[str, object]]]) -> tuple[Grid, ...]:
    tree = DocTree.model_validate(
        {
            "schema_version": "1",
            "blocks": [
                {"type": "table", "rows": [{"cells": row} for row in table]} for table in tables
            ],
        }
    )
    return build_table_reference(tree).tables


def test_a_ground_truth_table_is_the_same_grid_as_its_html() -> None:
    (grid,) = reference_grids(
        [
            [
                {"inlines": text("A"), "rowspan": 2, "is_header": True},
                {"inlines": text("B"), "colspan": 2},
            ],
            [{"inlines": text("c")}, {"inlines": text("d")}],
            [{"inlines": text("e")}, {"inlines": []}, {"inlines": text("g")}],
        ]
    )
    same = grid_of(
        html(
            '<th rowspan="2">A</th><td colspan="2">B</td>',
            "<td>c</td><td>d</td>",
            "<td>e</td><td></td><td>g</td>",
        )
    )
    assert shape(grid) == shape(same)
    assert cells(grid) == cells(same)
    assert blanks(grid) == blanks(same)
    # A ground-truth cell also says which texts it accepts.
    assert grid.cells[0].accepted == (("A",),)
    assert same.cells[0].variants == ()


def test_cell_blocks_are_one_text() -> None:
    (grid,) = reference_grids(
        [
            [
                {
                    "blocks": [
                        {"type": "paragraph", "inlines": text("erster Absatz")},
                        {
                            "type": "list",
                            "ordered": False,
                            "items": [{"inlines": text("Punkt eins")}, {"inlines": text("zwei")}],
                        },
                    ]
                }
            ]
        ]
    )
    assert cells(grid) == [(0, 0, 1, 1, "erster Absatz Punkt eins zwei")]


def test_blank_ground_truth_rows_and_tables_are_removed_too() -> None:
    grids = reference_grids(
        [[{"inlines": []}, {"inlines": []}], [{"inlines": text("a")}, {"inlines": text("b")}]],
        [[{"inlines": []}]],
    )
    assert len(grids) == 1
    assert shape(grids[0]) == (1, 2)


def test_a_footnote_reference_in_a_cell_is_not_cell_text() -> None:
    tree = DocTree.model_validate(
        {
            "schema_version": "1",
            "blocks": [
                {
                    "type": "table",
                    "rows": [
                        {"cells": [{"inlines": [*text("12"), {"type": "footnote_ref", "id": "n"}]}]}
                    ],
                }
            ],
            "footnotes": [
                {
                    "type": "footnote",
                    "id": "n",
                    "blocks": [{"type": "paragraph", "inlines": text("Anm.")}],
                }
            ],
        }
    )
    reference = build_table_reference(tree)
    assert cells(reference.tables[0]) == [(0, 0, 1, 1, "12")]
    assert reference.n_footnotes == 1
    assert reference.n_cells == 1
