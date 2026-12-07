"""The test-side loader that reads a table as the official GriTS code reads it (ADR 0040).

WP1 commits table pairs, written as strict-XML HTML strings, with their official GriTS
values. ``support.grits_official`` turns such a string into grids as the official code
builds them, so that docularity's engine can be run on those pairs unchanged. These tests
hold the loader to that reading on examples of our own; the expected grids are written out
by hand.
"""

from __future__ import annotations

import pytest

from docularity.scoring.grits import Box, grits_con, grits_top
from support.grits_official import OfficialCell, official_cells, official_grids

ONE: Box = (0, 0, 1, 1)


def test_header_and_body_cells_are_cells_alike() -> None:
    html = (
        "<table><thead><tr><th>A</th><th>B</th></tr></thead>"
        "<tbody><tr><td>1</td><td>2</td></tr></tbody></table>"
    )
    content, topology = official_grids(html)
    assert content == [["A", "B"], ["1", "2"]]
    assert topology == [[ONE, ONE], [ONE, ONE]]


def test_spans_repeat_the_text_and_give_relative_boxes() -> None:
    # R covers (0, 0) and (1, 0); C covers (0, 1) and (0, 2). Row 1 starts at the first
    # column R leaves free, column 1.
    html = (
        '<table><tr><td rowspan="2">R</td><td colspan="2">C</td></tr>'
        "<tr><td>x</td><td>y</td></tr></table>"
    )
    content, topology = official_grids(html)
    assert content == [["R", "C", "C"], ["R", "x", "y"]]
    assert topology == [
        [(0, 0, 1, 2), (0, 0, 2, 1), (-1, 0, 1, 1)],
        [(0, -1, 1, 1), ONE, ONE],
    ]
    assert official_cells(html) == [
        OfficialCell(rows=(0, 1), cols=(0,), text="R"),
        OfficialCell(rows=(0,), cols=(1, 2), text="C"),
        OfficialCell(rows=(1,), cols=(1,), text="x"),
        OfficialCell(rows=(1,), cols=(2,), text="y"),
    ]


def test_text_is_the_fragments_joined_by_one_space_and_not_stripped() -> None:
    html = "<table><tr><td>a<b>b</b>c</td><td> x </td><td/><td><i>only</i></td></tr></table>"
    content, _ = official_grids(html)
    assert content == [["a b c", " x ", "", "only"]]


def test_an_empty_row_in_the_middle_leaves_positions_no_cell_covers() -> None:
    # Every tr advances the row index, so row 1 has no cell; the official code fails there.
    html = "<table><tr><td>a</td></tr><tr></tr><tr><td>b</td></tr></table>"
    with pytest.raises(ValueError, match="no cell covers"):
        official_grids(html)


def test_a_trailing_empty_row_adds_nothing() -> None:
    # The grid is as tall as the cells reach.
    html = "<table><tr><td>a</td></tr><tr></tr></table>"
    assert official_grids(html) == ([["a"]], [[ONE]])


def test_overlapping_cells_are_not_cut_and_the_later_one_wins() -> None:
    # b spans rows 0 and 1 in column 1. c, in row 1, starts at the first free column, 0, and
    # spans two columns: it covers (1, 1) as well, and being later, it is what (1, 1) holds.
    html = '<table><tr><td>a</td><td rowspan="2">b</td></tr><tr><td colspan="2">c</td></tr></table>'
    content, topology = official_grids(html)
    assert content == [["a", "b"], ["c", "c"]]
    assert topology == [[ONE, (0, 0, 1, 2)], [(0, 0, 2, 1), (-1, 0, 1, 1)]]


def test_a_cell_takes_the_first_free_column_of_its_row() -> None:
    # A row span from row 0 occupies column 1 of row 1; row 1's cells take columns 0 and 2.
    html = (
        '<table><tr><td>a</td><td rowspan="2">b</td><td>c</td></tr>'
        "<tr><td>d</td><td>e</td></tr></table>"
    )
    content, _ = official_grids(html)
    assert content == [["a", "b", "c"], ["d", "b", "e"]]


def test_a_nested_table_is_read_into_the_outer_one() -> None:
    # As in the official code: the nested table's rows advance the same row index, its
    # cells are cells of the grid, and the outer cell's text includes the nested text.
    html = "<table><tr><td>a<table><tr><td>n</td></tr></table></td><td>b</td></tr></table>"
    cells = official_cells(html)
    assert cells == [
        OfficialCell(rows=(0,), cols=(0,), text="a n"),
        OfficialCell(rows=(1,), cols=(0,), text="n"),
        OfficialCell(rows=(1,), cols=(1,), text="b"),
    ]


def test_a_table_without_cells_is_the_official_empty_grid() -> None:
    assert official_grids("<table><tr></tr></table>") == ([[]], [[]])


def test_a_string_that_is_not_strict_xml_is_refused() -> None:
    with pytest.raises(ValueError, match="XML"):
        official_grids("<table><tr><td>a</td></table>")


def test_the_engine_runs_on_what_the_loader_gives() -> None:
    # Reference: R spanning two rows beside x / y. Output: the same written without the span
    # (anchor-only). Content: s = 1 for equal texts, 0 otherwise (no common characters), so
    # the identity alignment sums R-R, x-x, y-y = 3 of 4 positions: F = 3/4. Topology: the
    # output is all unit boxes; R's two boxes score 1/2 against them, the rest 1: rows and
    # columns align as they stand, sum 1/2 + 1/2 + 1 + 1 = 3: F = 3/4.
    reference = '<table><tr><td rowspan="2">R</td><td>x</td></tr><tr><td>y</td></tr></table>'
    output = "<table><tr><td>R</td><td>x</td></tr><tr><td></td><td>y</td></tr></table>"
    ref_content, ref_top = official_grids(reference)
    out_content, out_top = official_grids(output)
    assert grits_con(ref_content, out_content).f == pytest.approx(0.75)
    assert grits_top(ref_top, out_top).f == pytest.approx(0.75)
