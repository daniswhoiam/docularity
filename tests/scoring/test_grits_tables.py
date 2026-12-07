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
from hypothesis import event, given, settings

from docularity.corpus.tree import DocTree, TableCell
from docularity.scoring import grits_tables
from docularity.scoring.candidate import project_markdown
from docularity.scoring.grits import Box
from docularity.scoring.grits_tables import (
    OutputGrids,
    TableScores,
    output_grids,
    reference_cell_text,
    reference_table_grids,
)
from docularity.scoring.html_dom import ProjectionError
from docularity.scoring.metrics import grits_con, grits_top
from docularity.scoring.reference import TableReference, build_table_reference
from docularity.scoring.reference_markdown import render_reference_markdown
from docularity.scoring.tables import compare_tables
from support.tables import Json, cell, document, html_table, paragraph, pipe_table, table, text
from support.trees import doc_trees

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
    tables = project_markdown(output).tables
    return (
        grits_con.score(reference, reference_grids, tables),
        grits_top.score(reference, reference_grids, tables),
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


def _grids(markdown: str, *, markers_possible: bool = False) -> tuple[OutputGrids, ...]:
    """The output's tables, as slice 1's table view holds them, read for GriTS."""
    return tuple(
        output_grids(layout, markers_possible=markers_possible)
        for layout in project_markdown(markdown).tables
    )


def _first_cell(markdown: str) -> str:
    return _grids(markdown)[0].content[0][0]


def test_an_output_cell_reads_line_breaks_and_blocks_as_spaces() -> None:
    assert _first_cell("<table><tr><td>a<br>b</td></tr></table>") == "a b"
    assert _first_cell("<table><tr><td><p>a</p><p>b</p></td></tr></table>") == "a b"
    assert _first_cell("<table><tr><td><ul><li>a</li><li>b</li></ul></td></tr></table>") == "a b"


def test_an_output_cell_drops_formatting_and_keeps_every_visible_character() -> None:
    assert _first_cell("| **Ort** *x* |\n|---|\n") == "Ort x"
    # No policy tolerance: a typed list label is text, and so is a marker-shaped element in a
    # document without footnotes.
    assert _first_cell("<table><tr><td>Ort<sup>1</sup></td></tr></table>") == "Ort1"
    assert _first_cell("<table><tr><td>- a<br>- b</td></tr></table>") == "- a - b"
    # What a browser does not show is not there.
    assert _first_cell('<table><tr><td>a<span hidden="">b</span></td></tr></table>') == "a"


def test_an_output_cell_carries_its_readings_where_markers_are_free() -> None:
    # The readings are docularity.scoring.cell_readings', everything kept first.
    (grid,) = _grids("<table><tr><td>Ort<sup>1</sup></td></tr></table>", markers_possible=True)
    assert grid.readings == ((("Ort1", "Ort"),),)
    assert grid.content == (("Ort1",),)
    (grid,) = _grids("<table><tr><td>Ort<sup>1</sup></td></tr></table>")
    assert grid.readings == ((("Ort1",),),)


# --------------------------------------------------------------------------- output tables


def test_a_nested_table_is_a_table_and_its_text_part_of_its_cell() -> None:
    markdown = (
        "<table><tr><td></td></tr></table>\n\n"  # holds no text: not a table to anyone
        "<table><tr><td>a<table><tr><td>n</td></tr></table></td><td>b</td></tr></table>\n\n"
        "| x |\n|---|\n"
    )
    grids = _grids(markdown)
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
    assert alignment.partners == (1, 0)


def test_readings_that_do_not_match_the_tables_are_refused() -> None:
    tree = DocTree.model_validate(TWO_TABLES.tree)
    reference = build_table_reference(tree)
    candidate = project_markdown(TWO_TABLES.output)
    with pytest.raises(ValueError, match="one reading per"):
        grits_con.score(reference, (), candidate.tables)


# --------------------------------------------------------------------------- markers (S15-Q14)

NOTE = {"type": "footnote_ref", "id": "n"}


def _with_note(cell: list[Json], *, more: tuple[Json, ...] = ()) -> DocTree:
    """A 2 x 2 table whose cell (1, 0) is ``cell``, and the footnote it may refer to."""
    return document(
        table(["Region", "Umsatz"], [{"inlines": cell}, "10"]),
        *more,
        footnotes=[{"type": "footnote", "id": "n", "blocks": [paragraph("Geschätzt.")]}],
    )


def _con(tree: DocTree, output: str) -> tuple[float, ...]:
    con, _ = _score_document(tree, output)
    assert con is not None
    return con.f


def test_a_footnote_marker_in_a_cell_is_free_in_a_document_with_footnotes() -> None:
    # The readings of "Nord<sup>1</sup>" are "Nord1" and "Nord"; the second is exact.
    tree = _with_note([*text("Nord"), NOTE])
    marked = pipe_table(["Region", "Umsatz"], ["Nord<sup>1</sup>", "10"]) + "\n1 Geschätzt.\n"
    assert _con(tree, marked) == (1.0,)
    assert _con(tree, render_reference_markdown(tree)) == (1.0,)
    # Without the marker the cell is right too: the marker is neither rewarded nor penalized.
    plain = pipe_table(["Region", "Umsatz"], ["Nord", "10"]) + "\nGeschätzt.\n"
    assert _con(tree, plain) == (1.0,)
    # A marker on a cell without a reference is free as well (Q80).
    elsewhere = pipe_table(["Region", "Umsatz<sup>1</sup>"], ["Nord", "10"]) + "\nGeschätzt.\n"
    assert _con(tree, elsewhere) == (1.0,)


def test_a_marker_is_text_in_a_document_without_footnotes() -> None:
    # s(Nord, Nord1) = 2 * 4 / 9 = 8/9; the other three positions 1, and the cross pairs too
    # small to move any row or column off the diagonal. (3 + 8/9) / 4 = 35/36.
    tree = document(table(["Region", "Umsatz"], ["Nord", "10"]))
    output = pipe_table(["Region", "Umsatz"], ["Nord<sup>1</sup>", "10"])
    assert _con(tree, output) == pytest.approx((35 / 36,), abs=1e-15)


def test_content_with_the_shape_of_a_marker_stays_in_a_document_with_footnotes() -> None:
    """The case that ruled out reading every marker-shaped element as a marker: "120 m²"
    keeps the reading with its superscript and scores 1 against itself."""
    tree = document(
        table(["Fläche", "Wohnung"], ["120 m²", "Nord"]),
        {"type": "paragraph", "inlines": [*text("Text"), NOTE]},
        footnotes=[{"type": "footnote", "id": "n", "blocks": [paragraph("Netto.")]}],
    )
    con, top = _score_document(tree, render_reference_markdown(tree))
    assert con is not None
    assert top is not None
    assert (con.f, top.f) == ((1.0,), (1.0,))
    # Written without the superscript the cell is wrong: s(120 m², 120 m) = 2 * 5 / 11.
    output = pipe_table(["Fläche", "Wohnung"], ["120 m", "Nord"]) + "\nText\n\nNetto.\n"
    assert _con(tree, output) == pytest.approx(((3 + 10 / 11) / 4,), abs=1e-15)


def test_a_marker_that_is_the_whole_cell() -> None:
    # The reference cell holds only a reference: its text is empty; so is the output's
    # reading with the marker set apart.
    tree = _with_note([NOTE])
    output = pipe_table(["Region", "Umsatz"], ["<sup>1</sup>", "10"]) + "\n1 Geschätzt.\n"
    assert _con(tree, output) == (1.0,)


def test_an_output_table_of_markers_only_is_not_counted_where_markers_are_free() -> None:
    """With footnotes in the ground truth, a table whose cells hold nothing but
    marker-shaped elements holds no text and is left out of the unpaired count, by the
    expression teds and teds_policy count with. The reference rendering writes a
    ground-truth table of references only as such a table."""
    tree = _with_note([*text("Nord")], more=(table([{"inlines": [NOTE]}]),))
    con, _ = _score_document(tree, render_reference_markdown(tree))
    assert con is not None
    assert (con.f, con.unpaired_output) == ((1.0,), 0)
    # Without footnotes in the ground truth the same table is text, and counted.
    plain = document(table(["Region", "Umsatz"], ["Nord", "10"]))
    output = (
        pipe_table(["Region", "Umsatz"], ["Nord", "10"])
        + "\n"
        + html_table("<td><sup>1</sup></td>")
    )
    con, _ = _score_document(plain, output)
    assert con is not None
    assert (con.f, con.unpaired_output) == ((1.0,), 1)


# --------------------------------------------------------------------------- the pair limit

PLAIN = document(table(["Region", "Umsatz"], ["Nord", "10"]))


def test_a_pair_of_tables_past_the_pair_limit_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    """S15-Q15 (a): the product of the two grids' positions is held to the published pair
    limit. Two grids of 2 x 2 are 16 pairs of positions."""
    changed = pipe_table(["Region", "Umsatz"], ["Nord", "11"])
    monkeypatch.setattr(grits_tables, "MAX_TABLE_NODE_PAIRS", 16)
    # At the limit the pair is compared: s(10, 11) = 2 * 1 / 4.
    con, top = _score_document(PLAIN, changed)
    assert con is not None
    assert top is not None
    assert con.f == pytest.approx((3.5 / 4,), abs=1e-15)
    assert top.f == (1.0,)
    monkeypatch.setattr(grits_tables, "MAX_TABLE_NODE_PAIRS", 15)
    with pytest.raises(ProjectionError, match="too large to compare"):
        _con(PLAIN, changed)
    # In topology the two are the same table, which scores 1 at any size.
    reference = build_table_reference(PLAIN)
    grids = reference_table_grids(PLAIN)
    again = grits_top.score(reference, grids, project_markdown(changed).tables)
    assert again == top
    # A column less is 2 positions: 8 pairs.
    narrower = project_markdown(pipe_table(["Region"], ["Nord"])).tables
    monkeypatch.setattr(grits_tables, "MAX_TABLE_NODE_PAIRS", 8)
    compared = grits_top.score(reference, grids, narrower)
    assert compared is not None
    assert compared.f == pytest.approx((2 * 2 / 6,), abs=1e-15)
    monkeypatch.setattr(grits_tables, "MAX_TABLE_NODE_PAIRS", 7)
    with pytest.raises(ProjectionError, match="too large to compare"):
        grits_top.score(reference, grids, narrower)


def test_the_same_table_scores_one_at_any_size(monkeypatch: pytest.MonkeyPatch) -> None:
    """The limit applies to a pair that differs. "The same" is the same shape and similarity
    1 at every position; every value of GriTS is then 1, as comparing the pair gives it."""
    wide = "Ein langer Zelltext mit vielen verschiedenen Wörtern und Zeichen. " * 4
    tree = document(
        table(
            [cell("Kopf", colspan=2), "Rand"],
            [cell("Seite", rowspan=2), "a", wide.strip()],
            ["b", ""],
        )
    )
    output = render_reference_markdown(tree)
    compared = _score_document(tree, output)
    monkeypatch.setattr(grits_tables, "MAX_TABLE_NODE_PAIRS", 0)
    assert _score_document(tree, output) == compared
    for scores in compared:
        assert scores is not None
        assert (scores.f, scores.precision, scores.recall, scores.upper_bound) == ((1.0,),) * 4
    # A marker in a document with footnotes: the reading with the marker set apart is exact.
    noted = _with_note([*text("Nord"), NOTE])
    assert _con(noted, render_reference_markdown(noted)) == (1.0,)


def test_a_table_without_partner_is_not_measured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(grits_tables, "MAX_TABLE_NODE_PAIRS", 0)
    assert _con(PLAIN, "Kein Tabellentext.") == (0.0,)
    other = pipe_table(["p", "q"], ["r", "s"])
    con, _ = _score_document(PLAIN, pipe_table(["Region", "Umsatz"], ["Nord", "10"]) + "\n" + other)
    assert con is not None
    assert (con.f, con.unpaired_output) == ((1.0,), 1)


@settings(max_examples=100, deadline=None)
@given(doc_trees())
def test_past_the_limit_a_pair_scores_what_the_comparison_gives_or_is_refused(
    tree: DocTree,
) -> None:
    """With the limit at 0 every pair is past it. A pair that is the same scores exactly what
    comparing it gives, and only a pair that scores below 1 is refused."""
    reference = build_table_reference(tree)
    grids = reference_table_grids(tree)
    output = project_markdown(render_reference_markdown(tree)).tables
    for metric in (grits_con, grits_top):
        compared = metric.score(reference, grids, output)
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(grits_tables, "MAX_TABLE_NODE_PAIRS", 0)
            try:
                got = metric.score(reference, grids, output)
            except ProjectionError:
                event("refused")
                assert compared is not None
                assert min(compared.f) < 1.0
                continue
        assert got == compared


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
        assert metric.score(reference, (), ()) is None


def test_the_metric_modules_name_themselves() -> None:
    assert (grits_con.NAME, grits_con.VERSION) == ("grits_con", "1.0.0")
    assert (grits_top.NAME, grits_top.VERSION) == ("grits_top", "1.0.0")
