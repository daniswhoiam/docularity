"""``teds`` and ``teds_s`` on documents: docularity's reading of a table (layer 2, ADR 0039).

A table of the ground truth or of the output becomes a ``table`` node over its rows in
order, each row over its cells in order: no header or body section (S15-Q5 (b)), a header
cell a cell like any other, a missing span 1, rows and cells as written (nothing dropped,
merged, padded or made canonical). A cell's content is its text normalized as policy
section 5 says up to the collapsing of whitespace, as characters; formatting inside a cell
is dropped on both sides. ``n`` = rows + cells. Tables are paired as slice 1 pairs them
(S15-Q6 (a)): every reference table is a sample, one without a partner scores 0, and an
output table without a partner is counted, not scored.

Expected values are derived by hand; the arithmetic is in the comments.
"""

from __future__ import annotations

import html

import pytest
from hypothesis import event, given, settings
from hypothesis import strategies as st

from docularity.corpus.tree import DocTree, Table
from docularity.scoring import teds_reading
from docularity.scoring.candidate import project_markdown
from docularity.scoring.cell_readings import MAX_ELEMENTS_ONE_BY_ONE, marker_elements
from docularity.scoring.grid import Layout
from docularity.scoring.html_dom import ProjectionError
from docularity.scoring.metrics import teds, teds_s
from docularity.scoring.reference import build_table_reference, written_tables
from docularity.scoring.reference_markdown import render_reference_markdown
from docularity.scoring.tables import compare_tables
from docularity.scoring.teds_core import CELL
from docularity.scoring.teds_core import teds as teds_value
from docularity.scoring.teds_reading import (
    TableValues,
    output_tree,
    reference_cell_text,
    reference_tree,
)
from support.tables import Json, cell, document, html_table, paragraph, pipe_table, table, text
from support.trees import doc_trees


def values(tree: DocTree, markdown: str) -> TableValues:
    result = teds.score(build_table_reference(tree), written_tables(tree), tables_of(markdown))
    assert result is not None
    return result


def structure(tree: DocTree, markdown: str) -> TableValues:
    result = teds_s.score(build_table_reference(tree), written_tables(tree), tables_of(markdown))
    assert result is not None
    return result


def tables_of(markdown: str) -> tuple[Layout, ...]:
    return project_markdown(markdown).tables


def close(got: TableValues, expected: tuple[float, ...], unpaired: int = 0) -> None:
    assert got.unpaired_output == unpaired
    assert len(got.values) == len(expected)
    for value, wanted in zip(got.values, expected, strict=True):
        assert value == pytest.approx(wanted, abs=1e-12)


#: 3 rows of 2 cells: n = 3 + 6 = 9.
SIMPLE = document(table(["Region", "Umsatz"], ["Nord", "10"], ["Süd", "20"]))
SIMPLE_PIPE = pipe_table(["Region", "Umsatz"], ["Nord", "10"], ["Süd", "20"])

# ---------------------------------------------------------------------------
# The reading of one table
# ---------------------------------------------------------------------------


def test_a_reference_table_as_a_tree() -> None:
    (written,) = written_tables(SIMPLE)
    tree = reference_tree(written)
    assert tree.elements == 9
    assert tree.root.tag == "table"
    assert [row.tag for row in tree.root.children] == ["tr", "tr", "tr"]
    first = tree.root.children[0].children[0]
    assert (first.tag, first.colspan, first.rowspan) == (CELL, 1, 1)
    assert first.content == tuple("Region")


def test_an_output_table_as_a_tree() -> None:
    (layout,) = tables_of(SIMPLE_PIPE)
    tree = output_tree(layout, False)
    assert tree.elements == 9
    # The pipe table's header row stands in a thead, its other rows in a tbody: neither
    # section is a node.
    assert [row.tag for row in tree.root.children] == ["tr", "tr", "tr"]
    assert tree.root.children[2].children[0].content == tuple("Süd")


def test_written_tables_are_the_reference_views_tables_in_order() -> None:
    tree = document(
        table(["a"]),
        table([""]),  # no text: not a table of the table view
        paragraph("x"),
        table(["b", "c"]),
    )
    written = written_tables(tree)
    assert [len(item.rows[0].cells) for item in written] == [1, 2]
    assert len(written) == len(build_table_reference(tree).tables)


def test_the_metrics_do_not_apply_without_tables() -> None:
    tree = document(paragraph("Kein Tisch."))
    reference = build_table_reference(tree)
    assert not teds.applies(reference)
    assert not teds_s.applies(reference)
    assert teds.score(reference, written_tables(tree), tables_of("| a |\n|---|\n")) is None
    assert teds_s.score(reference, written_tables(tree), ()) is None


def test_names_and_versions() -> None:
    assert (teds.NAME, teds.VERSION) == ("teds", "1.0.0")
    assert (teds_s.NAME, teds_s.VERSION) == ("teds_s", "1.0.0")


# ---------------------------------------------------------------------------
# Perfect outputs
# ---------------------------------------------------------------------------


def test_a_perfect_pipe_table() -> None:
    close(values(SIMPLE, SIMPLE_PIPE), (1.0,))
    close(structure(SIMPLE, SIMPLE_PIPE), (1.0,))


def test_a_perfect_html_table() -> None:
    markup = html_table(
        "<td>Region</td><td>Umsatz</td>", "<td>Nord</td><td>10</td>", "<td>Süd</td><td>20</td>"
    )
    close(values(SIMPLE, markup), (1.0,))


def test_a_header_row_in_a_header_section_with_header_cells() -> None:
    # Sections are not nodes and th counts as a cell: as if written plainly.
    markup = (
        "<table><thead><tr><th>Region</th><th>Umsatz</th></tr></thead>"
        "<tbody><tr><td>Nord</td><td>10</td></tr><tr><td>Süd</td><td>20</td></tr></tbody>"
        "</table>\n"
    )
    close(values(SIMPLE, markup), (1.0,))
    # And a ground truth that marks its first row as header cells reads the same.
    headed = document(
        table(
            [cell("Region", header=True), cell("Umsatz", header=True)],
            ["Nord", "10"],
            ["Süd", "20"],
        )
    )
    close(values(headed, SIMPLE_PIPE), (1.0,))
    close(values(headed, markup), (1.0,))


def test_formatting_inside_a_cell_has_no_effect() -> None:
    markup = pipe_table(
        ["**Region**", "*Umsatz*"], ["[Nord](https://example.org)", "<sup>10</sup>"], ["Süd", "20"]
    )
    close(values(SIMPLE, markup), (1.0,))
    close(structure(SIMPLE, markup), (1.0,))


def test_text_is_normalized_as_policy_section_5_says() -> None:
    # Typographic quotes map to ASCII, a no-break space is a space, spaces collapse.
    quoted = document(table(["„Nord“", "10 %"], ["Süd", "20"]))
    output = pipe_table(['"Nord"', "10\u00a0  %"], ["Süd", "20"])
    close(values(quoted, output), (1.0,))


# ---------------------------------------------------------------------------
# Defects, by hand
# ---------------------------------------------------------------------------


def test_one_character_changed_in_one_cell() -> None:
    # "Nord" -> "Nort": 1 substitution of 4 characters, 1/4; d = 1/4, n = 9.
    output = pipe_table(["Region", "Umsatz"], ["Nort", "10"], ["Süd", "20"])
    close(values(SIMPLE, output), (1 - (1 / 4) / 9,))
    close(structure(SIMPLE, output), (1.0,))


def test_a_cell_replaced() -> None:
    # "10" -> "99": 2 substitutions of 2 characters, 1; d = 1, n = 9.
    output = pipe_table(["Region", "Umsatz"], ["Nord", "99"], ["Süd", "20"])
    close(values(SIMPLE, output), (1 - 1 / 9,))
    close(structure(SIMPLE, output), (1.0,))


def test_a_row_dropped() -> None:
    # A row and its 2 cells deleted: d = 3, n = max(9, 6) = 9.
    output = pipe_table(["Region", "Umsatz"], ["Nord", "10"])
    close(values(SIMPLE, output), (1 - 3 / 9,))
    close(structure(SIMPLE, output), (1 - 3 / 9,))


def test_a_missing_table_scores_zero() -> None:
    output = "Region Umsatz\n\nNord 10\n\nSüd 20\n"
    close(values(SIMPLE, output), (0.0,))
    close(structure(SIMPLE, output), (0.0,))
    close(values(SIMPLE, ""), (0.0,))


def test_an_extra_table_is_counted_and_leaves_the_mean() -> None:
    output = SIMPLE_PIPE + "\n" + pipe_table(["Foo", "Bar"], ["1", "2"])
    got = values(SIMPLE, output)
    close(got, (1.0,), unpaired=1)
    assert got.mean == 1.0
    close(structure(SIMPLE, output), (1.0,), unpaired=1)


def test_values_follow_the_reference_order_whatever_the_output_order() -> None:
    tree = document(
        table(["Jahr", "Wert"], ["2024", "10"]),
        paragraph("Orte:"),
        table(["Stadt", "Land"], ["Köln", "NRW"]),
    )
    # The two tables written in the opposite order, the first with one cell changed:
    # "NRW" -> "NRX", 1/3 of 7 elements.
    output = (
        pipe_table(["Stadt", "Land"], ["Köln", "NRX"])
        + "\nOrte:\n\n"
        + pipe_table(["Jahr", "Wert"], ["2024", "10"])
    )
    got = values(tree, output)
    close(got, (1.0, 1 - (1 / 3) / 6))
    assert got.mean == pytest.approx((1.0 + 1 - (1 / 3) / 6) / 2, abs=1e-12)


def test_a_second_reference_table_without_partner() -> None:
    tree = document(table(["Jahr", "Wert"], ["2024", "10"]), table(["Stadt"], ["Köln"]))
    got = values(tree, pipe_table(["Jahr", "Wert"], ["2024", "10"]))
    close(got, (1.0, 0.0))
    assert got.mean == 0.5


# ---------------------------------------------------------------------------
# Merged cells: no policy tolerance
# ---------------------------------------------------------------------------

#: A cell over two columns above two cells: 2 rows + 3 cells = 5.
MERGED = document(table([cell("Gesamt", colspan=2)], ["a", "b"]))


def test_a_merged_cell_written_with_its_span() -> None:
    output = html_table('<td colspan="2">Gesamt</td>', "<td>a</td><td>b</td>")
    close(values(MERGED, output), (1.0,))
    close(structure(MERGED, output), (1.0,))


def test_a_merged_cell_written_anchor_only_is_a_difference() -> None:
    # The output's first row has two cells of span 1: renaming "Gesamt" (span 2 -> 1)
    # costs 1 and the empty cell is inserted, 1: d = 2. n = max(5, 2 + 4) = 6.
    output = pipe_table(["Gesamt", " "], ["a", "b"])
    close(values(MERGED, output), (1 - 2 / 6,))
    close(structure(MERGED, output), (1 - 2 / 6,))


def test_a_merged_cell_written_duplicated_is_a_difference() -> None:
    # As anchor-only, the inserted cell holding "Gesamt" instead of nothing: d = 2, n = 6.
    output = pipe_table(["Gesamt", "Gesamt"], ["a", "b"])
    close(values(MERGED, output), (1 - 2 / 6,))
    close(structure(MERGED, output), (1 - 2 / 6,))


def test_a_row_span_written_anchor_only() -> None:
    # X spans two rows: rows (X, a) and (b); 2 + 3 = 5. Anchor-only: (X, a) and ("", b);
    # rename X (span 2 -> 1) 1, insert the empty cell 1: d = 2, n = 6.
    tree = document(table([cell("X", rowspan=2), "a"], ["b"]))
    output = html_table("<td>X</td><td>a</td>", "<td></td><td>b</td>")
    close(values(tree, output), (1 - 2 / 6,))


# ---------------------------------------------------------------------------
# Rows and cells as written
# ---------------------------------------------------------------------------


def test_a_blank_row_of_the_reference_stays() -> None:
    # 3 rows and 6 cells, n = 9. Without the blank row: delete it and its 2 cells, d = 3.
    tree = document(table(["a", "b"], ["", ""], ["c", "d"]))
    close(values(tree, pipe_table(["a", "b"], ["c", "d"])), (1 - 3 / 9,))
    close(values(tree, pipe_table(["a", "b"], [" ", " "], ["c", "d"])), (1.0,))


def test_a_row_without_cells_in_the_output_is_a_row() -> None:
    # 2 rows and 4 cells, n = 6. The output adds an empty <tr>: insert 1, n = 7.
    tree = document(table(["a", "b"], ["c", "d"]))
    output = html_table("<td>a</td><td>b</td>", "", "<td>c</td><td>d</td>")
    close(values(tree, output), (1 - 1 / 7,))


def test_a_cell_missing_from_a_short_row_is_not_padded() -> None:
    # The output's second row has one cell: delete the other, d = 1, n = max(6, 5).
    tree = document(table(["a", "b"], ["c", "d"]))
    output = html_table("<td>a</td><td>b</td>", "<td>c</td>")
    close(values(tree, output), (1 - 1 / 6,))


# ---------------------------------------------------------------------------
# Cell text
# ---------------------------------------------------------------------------


def test_block_content_in_a_cell_is_joined_with_a_space() -> None:
    # Two paragraphs in one cell read "eins zwei": 1 row + 2 cells, n = 3.
    tree = document(
        {
            "type": "table",
            "rows": [
                {
                    "cells": [
                        {
                            "blocks": [
                                {"type": "paragraph", "inlines": text("eins")},
                                {"type": "paragraph", "inlines": text("zwei")},
                            ]
                        },
                        cell("x"),
                    ]
                }
            ],
        }
    )
    (written,) = written_tables(tree)
    assert reference_cell_text(written.rows[0].cells[0]) == "eins zwei"
    for same in ("<td><p>eins</p><p>zwei</p></td>", "<td>eins<br>zwei</td>", "<td>eins zwei</td>"):
        close(values(tree, html_table(same + "<td>x</td>")), (1.0,))
    # Run together, a character is missing: Levenshtein 1 of 9, over n = 3.
    close(values(tree, html_table("<td>einszwei</td><td>x</td>")), (1 - (1 / 9) / 3,))


def test_a_list_in_a_cell_reads_its_items() -> None:
    tree = document(
        {
            "type": "table",
            "rows": [
                {
                    "cells": [
                        {
                            "blocks": [
                                {
                                    "type": "list",
                                    "ordered": True,
                                    "items": [{"inlines": text("rot")}, {"inlines": text("blau")}],
                                }
                            ]
                        }
                    ]
                }
            ],
        }
    )
    close(values(tree, html_table("<td><ol><li>rot</li><li>blau</li></ol></td>")), (1.0,))
    # A typed label is text here (no policy tolerance): "1. rot 2. blau" against
    # "rot blau": 6 insertions of 14 characters, over n = 2.
    typed = html_table("<td>1. rot<br>2. blau</td>")
    close(values(tree, typed), (1 - (6 / 14) / 2,))


def _noted(cell_inlines: list[Json]) -> DocTree:
    """A 2x2 table whose first body cell holds ``cell_inlines``, and one footnote."""
    return document(
        table(["Region", "Umsatz"], [{"inlines": cell_inlines}, "10"]),
        footnotes=[{"type": "footnote", "id": "n", "blocks": [paragraph("Geschätzt.")]}],
    )


NOTE = {"type": "footnote_ref", "id": "n"}


def test_a_footnote_marker_in_a_cell_is_free_in_a_document_with_footnotes() -> None:
    """S15-Q14 (b): the cell's readings are "Nord1" and "Nord"; the second is exact."""
    tree = _noted([*text("Nord"), NOTE])
    with_marker = pipe_table(["Region", "Umsatz"], ["Nord<sup>1</sup>", "10"]) + "\n1 Geschätzt.\n"
    close(values(tree, with_marker), (1.0,))
    close(structure(tree, with_marker), (1.0,))
    close(values(tree, render_reference_markdown(tree)), (1.0,))
    # Without the marker the cell is right too: the marker is neither rewarded nor penalized.
    plain = pipe_table(["Region", "Umsatz"], ["Nord", "10"]) + "\nGeschätzt.\n"
    close(values(tree, plain), (1.0,))
    # A marker on a cell without a reference is free as well (Q80).
    elsewhere = pipe_table(["Region", "Umsatz<sup>1</sup>"], ["Nord", "10"]) + "\nGeschätzt.\n"
    close(values(tree, elsewhere), (1.0,))


def test_a_marker_is_text_in_a_document_without_footnotes() -> None:
    # No footnote in the ground truth: "Nord1" against "Nord", 1 insertion of 5; n = 6.
    tree = document(table(["Region", "Umsatz"], ["Nord", "10"]))
    output = pipe_table(["Region", "Umsatz"], ["Nord<sup>1</sup>", "10"])
    close(values(tree, output), (1 - (1 / 5) / 6,))
    assert pytest.approx(29 / 30, abs=1e-15) == 1 - (1 / 5) / 6
    close(structure(tree, output), (1.0,))


def test_content_with_the_shape_of_a_marker_stays_in_a_document_with_footnotes() -> None:
    """The case that ruled out reading every marker-shaped element as a marker: a cell
    "120 m²" keeps the reading with its superscript."""
    tree = document(
        table(["Fläche", "Wohnung"], ["120 m²", "Nord"]),
        {"type": "paragraph", "inlines": [*text("Text"), NOTE]},
        footnotes=[{"type": "footnote", "id": "n", "blocks": [paragraph("Netto.")]}],
    )
    close(values(tree, render_reference_markdown(tree)), (1.0,))
    # Written without the superscript the cell is wrong: "120 m" against "120 m²",
    # 1 deletion of 6, over n = 2 + 4 = 6.
    output = pipe_table(["Fläche", "Wohnung"], ["120 m", "Nord"]) + "\nText\n\nNetto.\n"
    close(values(tree, output), (1 - (1 / 6) / 6,))


def test_a_marker_that_is_the_whole_cell() -> None:
    # The reference cell holds only a reference: its text is empty. The output writes the
    # marker alone; the reading with it set apart is empty too.
    tree = _noted([NOTE])
    output = pipe_table(["Region", "Umsatz"], ["<sup>1</sup>", "10"]) + "\n1 Geschätzt.\n"
    close(values(tree, output), (1.0,))


def test_four_markers_in_one_cell_are_all_kept_or_all_set_apart() -> None:
    # Four references in one cell: beyond three, the readings are all kept and all set
    # apart, and the second is exact.
    tree = document(
        table(
            ["Region", "Umsatz"],
            [
                {
                    "inlines": [
                        *text("Nord"),
                        *[{"type": "footnote_ref", "id": f"n{k}"} for k in range(4)],
                    ]
                },
                "10",
            ],
        ),
        footnotes=[
            {"type": "footnote", "id": f"n{k}", "blocks": [paragraph(f"Anm. {k}")]}
            for k in range(4)
        ],
    )
    close(values(tree, render_reference_markdown(tree)), (1.0,))
    # Four marker-shaped elements, one of them content ("120 m²" and three references):
    # neither all kept ("120 m²123") nor all set apart ("120 m") is the text, so the cell
    # costs the closer of the two, 1/6 ("120 m", one deletion of 6), over n = 6. A stated
    # limit of the rule (ADR 0039).
    mixed = document(
        table(
            ["Fläche", "Wohnung"],
            [
                {
                    "inlines": [
                        *text("120 m²"),
                        *[{"type": "footnote_ref", "id": f"n{k}"} for k in range(3)],
                    ]
                },
                "Nord",
            ],
        ),
        footnotes=[
            {"type": "footnote", "id": f"n{k}", "blocks": [paragraph(f"Anm. {k}")]}
            for k in range(3)
        ],
    )
    close(values(mixed, render_reference_markdown(mixed)), (1 - (1 / 6) / 6,))


def test_a_nested_table_is_text_of_its_cell_and_a_table_of_its_own() -> None:
    """A limit of ADR 0039, kept as built: the outer cell reads "Region x", and the
    nested table is an output table of its own, here without a partner."""
    output = html_table(
        "<td>Region<table><tr><td>x</td></tr></table></td><td>Umsatz</td>",
        "<td>Nord</td><td>10</td>",
        "<td>Süd</td><td>20</td>",
    )
    # "Region" against "Region x": 2 insertions of 8; n = 9.
    close(values(SIMPLE, output), (1 - (2 / 8) / 9,), unpaired=1)


def test_spans_are_read_as_laid_out() -> None:
    """A limit of ADR 0039, kept as built: a row span reaching past the table is cut where
    the table ends, as a browser draws it (the official code reads the attribute)."""
    tree = document(table([cell("X", rowspan=2), "a"], ["b"]))
    output = html_table('<td rowspan="3">X</td><td>a</td>', "<td>b</td>")
    close(values(tree, output), (1.0,))


def test_a_value_below_zero_is_clamped_at_zero() -> None:
    """S15-Q13: one row of seven cells against a column of four that shares one cell is
    paired (one matched cell), with 8 elements on each side. Delete the row (1), insert four
    rows (4), map "a" (0) and three more cells (1 each), delete three cells (3): 11. The
    official TEDS is 1 - 11/8 = -0.375 (layer 1 gives it, see test_teds_core.py); a document
    reads it as 0, the worst value, which a failed attempt gets."""
    tree = document(table(list("abcdefg")))
    output = pipe_table(["a"], ["p"], ["q"], ["r"])
    (written,) = written_tables(tree)
    (layout,) = tables_of(output)
    assert teds_value(reference_tree(written), output_tree(layout, False)) == 1 - 11 / 8
    close(values(tree, output), (0.0,))
    # Structure only: the same edits, the four mapped cells at 0: 8, so exactly 0.
    close(structure(tree, output), (0.0,))


# ---------------------------------------------------------------------------
# The limit on a pair of tables (S15-Q15)
# ---------------------------------------------------------------------------


def test_a_pair_of_tables_past_the_pair_limit_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    """S15-Q15 (a): the product of the two trees' node counts, the table node included, is
    held to the published pair limit. SIMPLE has 1 + 3 + 6 = 10 nodes on each side."""
    changed = pipe_table(["Region", "Umsatz"], ["Nord", "10"], ["Süd", "21"])
    monkeypatch.setattr(teds_reading, "MAX_TABLE_NODE_PAIRS", 100)
    # At the limit the pair is compared: "20" against "21", 1 substitution of 2; n = 9.
    close(values(SIMPLE, changed), (1 - (1 / 2) / 9,))
    monkeypatch.setattr(teds_reading, "MAX_TABLE_NODE_PAIRS", 99)
    with pytest.raises(ProjectionError, match="too large to compare"):
        values(SIMPLE, changed)
    # In structure the two are the same table, which scores 1 at any size.
    close(structure(SIMPLE, changed), (1.0,))
    # A row less is 1 + 2 + 4 = 7 nodes: 70 pairs.
    shorter = pipe_table(["Region", "Umsatz"], ["Nord", "10"])
    monkeypatch.setattr(teds_reading, "MAX_TABLE_NODE_PAIRS", 70)
    close(structure(SIMPLE, shorter), (1 - 3 / 9,))
    monkeypatch.setattr(teds_reading, "MAX_TABLE_NODE_PAIRS", 69)
    with pytest.raises(ProjectionError, match="too large to compare"):
        structure(SIMPLE, shorter)


def test_the_same_table_scores_one_at_any_size(monkeypatch: pytest.MonkeyPatch) -> None:
    """The limit applies to a pair that differs. "The same" is the same shape and no cost at
    any node: equal spans, and the reference cell's text among the output cell's readings."""
    monkeypatch.setattr(teds_reading, "MAX_TABLE_NODE_PAIRS", 0)
    close(values(SIMPLE, SIMPLE_PIPE), (1.0,))
    close(structure(SIMPLE, SIMPLE_PIPE), (1.0,))
    # A marker in a document with footnotes: the reading with the marker set apart is exact.
    tree = _noted([*text("Nord"), NOTE])
    with_marker = pipe_table(["Region", "Umsatz"], ["Nord<sup>1</sup>", "10"]) + "\n1 Geschätzt.\n"
    close(values(tree, with_marker), (1.0,))
    close(values(tree, render_reference_markdown(tree)), (1.0,))
    # A span written differently is a difference, whatever the text.
    merged = document(table([cell("X", colspan=2)], ["a", "b"]))
    with pytest.raises(ProjectionError, match="too large to compare"):
        values(merged, pipe_table(["X", ""], ["a", "b"]))


def test_a_table_without_partner_is_not_measured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(teds_reading, "MAX_TABLE_NODE_PAIRS", 0)
    close(values(SIMPLE, "Kein Tabellentext."), (0.0,))
    other = pipe_table(["p", "q"], ["r", "s"])
    close(values(SIMPLE, SIMPLE_PIPE + "\n" + other), (1.0,), unpaired=1)


@settings(max_examples=100, deadline=None)
@given(doc_trees())
def test_past_the_limit_a_pair_scores_what_the_comparison_gives_or_is_refused(
    tree: DocTree,
) -> None:
    """With the limit at 0 every pair is past it. A pair that is the same scores exactly what
    comparing it gives, and only a pair that scores below 1 is refused."""
    reference = build_table_reference(tree)
    written = written_tables(tree)
    output = tables_of(render_reference_markdown(tree))
    for metric in (teds, teds_s):
        compared = metric.score(reference, written, output)
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(teds_reading, "MAX_TABLE_NODE_PAIRS", 0)
            try:
                got = metric.score(reference, written, output)
            except ProjectionError:
                event("refused")
                assert compared is not None
                assert min(compared.values) < 1.0
                continue
        assert got == compared


# ---------------------------------------------------------------------------
# Properties
# ---------------------------------------------------------------------------


@settings(max_examples=150, deadline=None)
@given(doc_trees())
def test_the_reference_rendering_scores_one(tree: DocTree) -> None:
    """The generated trees hold every hostile shape, footnote references in cells and text
    with the shape of a marker among them (support.trees). The reference rendering scores 1
    on every table, except where a cell of the rendering holds more than three marker-shaped
    elements in a document with footnotes: there only all kept and all set apart are tried
    (docularity.scoring.cell_readings), and a cell that mixes markers and marker-shaped
    content can be neither (the stated limit; see
    test_four_markers_in_one_cell_are_all_kept_or_all_set_apart)."""
    reference = build_table_reference(tree)
    output = tables_of(render_reference_markdown(tree))
    beyond = reference.n_footnotes > 0 and any(
        len(marker_elements(item.text)) > MAX_ELEMENTS_ONE_BY_ONE
        for layout in output
        for item in layout.cells
    )
    event(f"a cell beyond {MAX_ELEMENTS_ONE_BY_ONE} marker-shaped elements: {beyond}")
    for metric in (teds, teds_s):
        got = metric.score(reference, written_tables(tree), output)
        if not reference.tables:
            assert got is None
            continue
        assert got is not None
        assert got.unpaired_output == 0
        if metric is teds_s or not beyond:
            assert got.values == (1.0,) * len(reference.tables)
        else:
            assert all(0.0 <= value <= 1.0 for value in got.values)


_WORDS = ("Nord", "Süd", "10", "20", "x y", "")
#: The text of the last cell of every generated reference table, never changed, so that an
#: output with other text elsewhere stays paired with it.
_ANCHOR = "Anker"


@st.composite
def plain_tables(draw: st.DrawFn) -> DocTree:
    """One table of 1-3 rows of 1-3 cells holding words, its last cell "Anker"; in a table
    of two columns or more, the first cell may span two rows."""
    n_rows, n_cols = draw(st.integers(1, 3)), draw(st.integers(1, 3))
    spans = n_rows > 1 and n_cols > 1 and draw(st.booleans())
    rows: list[list[Json | str]] = []
    for row in range(n_rows):
        line: list[Json | str] = []
        for col in range(n_cols):
            if spans and (row, col) == (0, 0):
                line.append(cell(draw(st.sampled_from(_WORDS)), rowspan=2))
            elif not (spans and (row, col) == (1, 0)):
                line.append(draw(st.sampled_from(_WORDS)))
        rows.append(line)
    rows[-1][-1] = _ANCHOR
    return document(table(*rows))


def _html(item: Table, changes: dict[int, str]) -> str:
    """``item`` as an HTML table with its spans, the text of cell k replaced by changes[k]."""
    rows: list[str] = []
    number = 0
    for row in item.rows:
        cells: list[str] = []
        for written in row.cells:
            content = html.escape(changes.get(number, reference_cell_text(written)), quote=False)
            attributes = f' rowspan="{written.rowspan}"' if written.rowspan > 1 else ""
            cells.append(f"<td{attributes}>{content}</td>")
            number += 1
        rows.append("".join(cells))
    return html_table(*rows)


@settings(max_examples=200, deadline=None)
@given(plain_tables(), st.data())
def test_structure_only_ignores_every_text_change(tree: DocTree, data: st.DataObject) -> None:
    (item,) = written_tables(tree)
    last = sum(len(row.cells) for row in item.rows) - 1
    changes = {
        number: data.draw(st.sampled_from(("Ost", "99", "", "Summe!")))
        for number in range(last)
        if data.draw(st.booleans())
    }
    reference = build_table_reference(tree)
    output = tables_of(_html(item, changes))
    got = teds_s.score(reference, written_tables(tree), output)
    assert got is not None
    assert got.values == (1.0,)
    content = teds.score(reference, written_tables(tree), output)
    assert content is not None
    assert 0.0 <= content.values[0] <= 1.0
    if not changes:
        assert content.values == (1.0,)


@settings(max_examples=200, deadline=None)
@given(plain_tables(), st.data())
def test_structure_only_is_never_below_the_full_value(tree: DocTree, data: st.DataObject) -> None:
    """Per reference table, teds_s >= teds: both use the same pairing (an unpaired table is 0
    in both), and for a pair the structure-only distance is never larger with the same
    divisor (tests/scoring/test_teds_core.py gives the proof)."""
    output = data.draw(other_tables())
    reference = build_table_reference(tree)
    tables = tables_of(output)
    full = teds.score(reference, written_tables(tree), tables)
    shape = teds_s.score(reference, written_tables(tree), tables)
    assert full is not None
    assert shape is not None
    assert all(s >= f for s, f in zip(shape.values, full.values, strict=True))


@st.composite
def other_tables(draw: st.DrawFn) -> str:
    """Any HTML table of 1-4 rows of 0-4 cells over the same words, spans 1-2."""
    rows: list[str] = []
    for _ in range(draw(st.integers(1, 4))):
        cells: list[str] = []
        for _ in range(draw(st.integers(0, 4))):
            word = draw(st.sampled_from((*_WORDS, _ANCHOR)))
            span = draw(st.integers(1, 2))
            attributes = f' colspan="{span}"' if span > 1 else ""
            cells.append(f"<td{attributes}>{word}</td>")
        rows.append("".join(cells))
    return html_table(*rows)


@settings(max_examples=300, deadline=None)
@given(plain_tables(), other_tables())
def test_every_value_lies_between_zero_and_one(tree: DocTree, output: str) -> None:
    reference = build_table_reference(tree)
    tables = tables_of(output)
    paired = len(compare_tables(reference.tables, tables, markers_possible=False).pairs)
    for metric in (teds, teds_s):
        got = metric.score(reference, written_tables(tree), tables)
        assert got is not None
        (value,) = got.values
        assert 0.0 <= value <= 1.0
        assert got.unpaired_output == len(tables) - paired
        if not paired:
            assert value == 0.0


def test_an_output_table_of_markers_only_is_not_counted_where_markers_are_free() -> None:
    """With footnotes in the ground truth, a table whose cells hold nothing but
    marker-shaped elements holds no text (S15-Q14) and is left out of the unpaired count,
    as teds_policy leaves it out of its count. The reference rendering writes a ground-truth
    table of references only (not a table of the reference view) as such a table."""
    tree = document(
        table(["Region", "Umsatz"], ["Nord", "10"]),
        table([{"inlines": [NOTE]}]),
        footnotes=[{"type": "footnote", "id": "n", "blocks": [paragraph("Geschätzt.")]}],
    )
    close(values(tree, render_reference_markdown(tree)), (1.0,), unpaired=0)
    # Without footnotes in the ground truth the same table is text, and counted.
    plain = document(table(["Region", "Umsatz"], ["Nord", "10"]))
    output = (
        pipe_table(["Region", "Umsatz"], ["Nord", "10"])
        + "\n"
        + html_table("<td><sup>1</sup></td>")
    )
    close(values(plain, output), (1.0,), unpaired=1)
