"""Docularity's reading of a document's tables for GriTS (S1.5 WP4, layer 2; ADR 0040).

The fixtures under ``tests/fixtures/grits/`` hold documents, outputs and the per-table values
derived by hand; the tests below hold the reading itself: how a cell's text is read on both
sides, how an output table is laid out, which tables are read, how the pairing of slice 1 is
reused, and when the metrics apply.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Any, cast

import pytest
import yaml

from docularity.corpus.tree import DocTree, TableCell
from docularity.scoring.candidate import project_markdown
from docularity.scoring.grits import Box
from docularity.scoring.grits_tables import (
    TableGrids,
    TableScores,
    output_cell_text,
    output_table_grids,
    reference_cell_text,
    reference_table_grids,
    table_partners,
)
from docularity.scoring.html_dom import parse_markdown
from docularity.scoring.metrics import grits_con, grits_top
from docularity.scoring.reference import TableReference, build_table_reference
from docularity.scoring.tables import compare_tables

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "grits"
ONE: Box = (0, 0, 1, 1)


@dataclass(frozen=True)
class _Case:
    label: str
    tree: dict[str, Any]
    output: str
    expect: dict[str, Any]


def _cases() -> list[_Case]:
    cases: list[_Case] = []
    for path in sorted(FIXTURES.glob("*.yaml")):
        document = cast("dict[str, Any]", yaml.safe_load(path.read_text(encoding="utf-8")))
        for case in cast("list[dict[str, Any]]", document["cases"]):
            cases.append(
                _Case(
                    label=f"{path.stem}/{case['id']}",
                    tree=cast("dict[str, Any]", document["tree"]),
                    output=cast("str", case["output"]),
                    expect=cast("dict[str, Any]", case["expect"]),
                )
            )
    return cases


def _number(value: object) -> float:
    return float(Fraction(str(value)))


def _score_document(tree: DocTree, output: str) -> tuple[TableScores | None, TableScores | None]:
    reference = build_table_reference(tree)
    reference_grids = reference_table_grids(tree)
    candidate = project_markdown(output)
    output_grids = output_table_grids(parse_markdown(output))
    return (
        grits_con.score(reference, reference_grids, candidate.tables, output_grids),
        grits_top.score(reference, reference_grids, candidate.tables, output_grids),
    )


CASES = _cases()


def test_there_are_fixtures() -> None:
    assert len(CASES) >= 15


@pytest.mark.parametrize("case", CASES, ids=[case.label for case in CASES])
def test_fixture_values_hold(case: _Case) -> None:
    con, top = _score_document(DocTree.model_validate(case.tree), case.output)
    for name, scores in (("grits_con", con), ("grits_top", top)):
        assert scores is not None, name
        wanted = cast("dict[str, list[object]]", case.expect[name])
        for field in ("f", "precision", "recall", "upper_bound"):
            got = cast("tuple[float, ...]", getattr(scores, field))
            expected = [_number(value) for value in wanted[field]]
            assert len(got) == len(expected), (name, field)
            for actual, value in zip(got, expected, strict=True):
                assert actual == pytest.approx(value, abs=1e-12), (name, field, got)
        assert scores.unpaired_output == case.expect["unpaired_output"], name


# --------------------------------------------------------------------------- cell texts


def _cell(data: dict[str, Any]) -> TableCell:
    return TableCell.model_validate(data)


def test_a_reference_cell_is_its_text_normalized_without_formatting() -> None:
    cell = _cell(
        {
            "inlines": [
                {"type": "strong", "inlines": [{"type": "text", "text": "\u201eNord\u201c"}]},
                {"type": "text", "text": "\u00a0 S\u00fcd\u200b"},
            ]
        }
    )
    assert reference_cell_text(cell) == '"Nord" S\u00fcd'


def test_a_reference_cell_of_several_blocks_joins_them_with_a_space() -> None:
    cell = _cell(
        {
            "blocks": [
                {"type": "paragraph", "inlines": [{"type": "text", "text": "a"}]},
                {
                    "type": "list",
                    "ordered": False,
                    "items": [
                        {"inlines": [{"type": "text", "text": "b"}]},
                        {"inlines": [{"type": "text", "text": "c"}]},
                    ],
                },
            ]
        }
    )
    assert reference_cell_text(cell) == "a b c"


def test_a_footnote_reference_adds_nothing_to_a_reference_cell() -> None:
    cell = _cell(
        {"inlines": [{"type": "text", "text": "Ort"}, {"type": "footnote_ref", "id": "n1"}]}
    )
    assert reference_cell_text(cell) == "Ort"
    assert reference_cell_text(_cell({"inlines": []})) == ""


def _first_cell(markdown: str) -> str:
    body = parse_markdown(markdown)
    cell = next(element for element in body.iter() if element.tag in ("td", "th"))
    return output_cell_text(cell)


def test_an_output_cell_reads_line_breaks_and_blocks_as_spaces() -> None:
    assert _first_cell("<table><tr><td>a<br>b</td></tr></table>") == "a b"
    assert _first_cell("<table><tr><td><p>a</p><p>b</p></td></tr></table>") == "a b"
    assert _first_cell("<table><tr><td><ul><li>a</li><li>b</li></ul></td></tr></table>") == "a b"


def test_an_output_cell_drops_formatting_and_keeps_every_visible_character() -> None:
    assert _first_cell("| **Ort** *x* |\n|---|\n") == "Ort x"
    # No policy tolerance: a marker-shaped element and a typed list label are text here.
    assert _first_cell("<table><tr><td>Ort<sup>1</sup></td></tr></table>") == "Ort1"
    assert _first_cell("<table><tr><td>- a<br>- b</td></tr></table>") == "- a - b"
    # What a browser does not show is not there.
    assert _first_cell('<table><tr><td>a<span hidden="">b</span></td></tr></table>') == "a"


# --------------------------------------------------------------------------- output tables


def _grids(markdown: str) -> tuple[TableGrids, ...]:
    return output_table_grids(parse_markdown(markdown))


def test_the_output_tables_are_the_tables_slice_1_reads_in_the_same_order() -> None:
    markdown = (
        "<table><tr><td></td></tr></table>\n\n"  # holds no text: not a table to anyone
        "<table><tr><td>a<table><tr><td>n</td></tr></table></td><td>b</td></tr></table>\n\n"
        "| x |\n|---|\n"
    )
    grids = _grids(markdown)
    assert len(grids) == len(project_markdown(markdown).tables) == 3
    # A nested table is a table of its own, and its text is part of the cell it stands in.
    assert [grid.content for grid in grids] == [(("a n", "b"),), (("n",),), (("x",),)]


def test_row_groups_are_read_in_the_order_a_browser_shows_them() -> None:
    markdown = (
        "<table><tfoot><tr><td>f</td></tr></tfoot><tbody><tr><td>b</td></tr></tbody>"
        "<thead><tr><td>h</td></tr></thead></table>"
    )
    assert _grids(markdown)[0].content == (("h",), ("b",), ("f",))


def test_a_position_no_cell_covers_is_an_empty_cell_without_spans() -> None:
    (grid,) = _grids("<table><tr><td>a</td><td>b</td></tr><tr><td>c</td></tr></table>")
    assert grid.content == (("a", "b"), ("c", ""))
    assert grid.topology == ((ONE, ONE), (ONE, ONE))


def test_spans_are_repeated_with_their_relative_boxes() -> None:
    (grid,) = _grids(
        '<table><tr><td rowspan="2">R</td><td colspan="2">C</td></tr>'
        "<tr><td>x</td><td>y</td></tr></table>"
    )
    assert grid.content == (("R", "C", "C"), ("R", "x", "y"))
    assert grid.topology == (
        ((0, 0, 1, 2), (0, 0, 2, 1), (-1, 0, 1, 1)),
        ((0, -1, 1, 1), ONE, ONE),
    )


def test_a_row_span_past_the_last_row_is_cut_where_the_table_ends() -> None:
    # As a browser draws it and as slice 1 lays it out (ADR 0040, open point).
    (grid,) = _grids('<table><tr><td rowspan="3">a</td><td>b</td></tr><tr><td>c</td></tr></table>')
    assert grid.content == (("a", "b"), ("a", "c"))
    assert grid.topology == (((0, 0, 1, 2), ONE), ((0, -1, 1, 1), ONE))


def test_overlapping_cells_keep_the_earlier_one_and_cut_the_later_one() -> None:
    # As slice 1 lays it out (ADR 0040, open point): c starts in column 0 and its column span
    # stops before (1, 1), which b holds.
    (grid,) = _grids(
        '<table><tr><td>a</td><td rowspan="2">b</td></tr><tr><td colspan="2">c</td></tr></table>'
    )
    assert grid.content == (("a", "b"), ("c", "b"))
    assert grid.topology == ((ONE, (0, 0, 1, 2)), (ONE, (0, -1, 1, 1)))


# --------------------------------------------------------------------------- reference tables


def test_the_reference_tables_are_those_of_the_table_view() -> None:
    tree = DocTree.model_validate(
        {
            "schema_version": "1",
            "blocks": [
                {"type": "table", "rows": [{"cells": [{"inlines": []}]}]},
                {
                    "type": "table",
                    "rows": [
                        {"cells": [{"inlines": [{"type": "text", "text": "a"}]}, {"inlines": []}]},
                        {"cells": [{"inlines": []}, {"inlines": []}]},
                    ],
                },
            ],
        }
    )
    grids = reference_table_grids(tree)
    assert len(grids) == len(build_table_reference(tree).tables) == 1
    # Nothing is dropped: the empty row and the empty column stay.
    assert grids[0].content == (("a", ""), ("", ""))


# --------------------------------------------------------------------------- pairing


TWO_TABLES = next(case for case in CASES if case.label == "two-tables/swapped-anchor-only")


def test_partners_are_found_where_the_fitted_form_is_not_the_table_itself() -> None:
    tree = DocTree.model_validate(TWO_TABLES.tree)
    reference = build_table_reference(tree)
    layouts = project_markdown(TWO_TABLES.output).tables
    alignment = compare_tables(reference.tables, layouts, markers_possible=False)
    # The second reference table's pair keeps the output's empty row, so its output grid is
    # a form made for the pair, not the output table's own grid object.
    assert all(alignment.pairs[1].output is not layout.grid for layout in layouts)
    assert table_partners(alignment, reference.tables, layouts, markers_possible=False) == (1, 0)


def test_readings_that_do_not_match_the_tables_are_refused() -> None:
    tree = DocTree.model_validate(TWO_TABLES.tree)
    reference = build_table_reference(tree)
    candidate = project_markdown(TWO_TABLES.output)
    with pytest.raises(ValueError, match="one reading per"):
        grits_con.score(reference, (), candidate.tables, ())


# --------------------------------------------------------------------------- applicability


def test_the_metrics_apply_where_the_ground_truth_has_a_table_cell_with_text() -> None:
    without = DocTree.model_validate(
        {
            "schema_version": "1",
            "blocks": [
                {"type": "paragraph", "inlines": [{"type": "text", "text": "a"}]},
                {"type": "table", "rows": [{"cells": [{"inlines": []}]}]},
            ],
        }
    )
    reference = build_table_reference(without)
    assert reference == TableReference(tables=(), n_footnotes=0)
    for metric in (grits_con, grits_top):
        assert not metric.applies(reference)
        assert metric.score(reference, (), (), ()) is None


def test_the_metric_modules_name_themselves() -> None:
    assert (grits_con.NAME, grits_con.VERSION) == ("grits_con", "1.0.0")
    assert (grits_top.NAME, grits_top.VERSION) == ("grits_top", "1.0.0")
