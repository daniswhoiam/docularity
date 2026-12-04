"""``table_cell_f1``: definition, merged cells (policy 4.1), and pairing of tables."""

from __future__ import annotations

from fractions import Fraction

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from docularity.corpus.tree import DocTree
from docularity.scoring.candidate import project_markdown
from docularity.scoring.metrics import table_cell_f1
from docularity.scoring.records import MetricScore
from docularity.scoring.reference import build_table_reference
from docularity.scoring.reference_markdown import render_reference_markdown
from docularity.scoring.tables import align, fit, judge_cells, token_similarity
from support.tables import cell, document, html_table, paragraph, pipe_table, table, text
from support.trees import doc_trees


def score(tree: DocTree, markdown: str) -> MetricScore:
    return table_cell_f1.score(build_table_reference(tree), project_markdown(markdown).tables)


def prf(result: MetricScore) -> tuple[float, float, float]:
    assert result.value is not None
    assert result.precision is not None
    assert result.recall is not None
    return result.precision, result.recall, result.value


SIMPLE = document(table(["Region", "Umsatz"], ["Nord", "10"], ["Süd", "20"]))

# ---------------------------------------------------------------------------
# The definition
# ---------------------------------------------------------------------------


def test_the_same_table_scores_one() -> None:
    result = score(SIMPLE, pipe_table(["Region", "Umsatz"], ["Nord", "10"], ["Süd", "20"]))
    assert prf(result) == (1.0, 1.0, 1.0)
    assert result.counts == {
        "matched": 6,
        "reference": 6,
        "output": 6,
        "repeated": 0,
        "tables_reference": 1,
        "tables_output": 1,
        "tables_paired": 1,
    }


def test_an_html_table_scores_the_same_as_a_pipe_table() -> None:
    markup = html_table(
        "<th>Region</th><th>Umsatz</th>", "<td>Nord</td><td>10</td>", "<td>Süd</td><td>20</td>"
    )
    assert prf(score(SIMPLE, markup)) == (1.0, 1.0, 1.0)


def test_a_headerless_pipe_table_with_a_blank_header_row_scores_one() -> None:
    markdown = pipe_table(["", ""], ["Region", "Umsatz"], ["Nord", "10"], ["Süd", "20"])
    assert prf(score(SIMPLE, markdown)) == (1.0, 1.0, 1.0)


def test_a_wrong_value_is_a_miss_and_an_addition() -> None:
    result = score(SIMPLE, pipe_table(["Region", "Umsatz"], ["Nord", "10"], ["Süd", "99"]))
    assert prf(result) == (5 / 6, 5 / 6, 5 / 6)


def test_an_emptied_cell_costs_recall_only() -> None:
    result = score(SIMPLE, pipe_table(["Region", "Umsatz"], ["Nord", "10"], ["Süd", ""]))
    assert prf(result) == (1.0, 5 / 6, 10 / 11)


def test_an_added_column_costs_precision_only() -> None:
    markdown = pipe_table(["Region", "Umsatz", "Neu"], ["Nord", "10", "x"], ["Süd", "20", "y"])
    assert prf(score(SIMPLE, markdown)) == (6 / 9, 1.0, 0.8)


def test_an_added_row_costs_precision_only() -> None:
    markdown = pipe_table(["Region", "Umsatz"], ["Nord", "10"], ["Süd", "20"], ["West", "30"])
    assert prf(score(SIMPLE, markdown)) == (0.75, 1.0, 6 / 7)


def test_text_in_a_cell_the_document_leaves_empty_is_added() -> None:
    tree = document(table(["a", ""], ["c", "d"]))
    assert prf(score(tree, pipe_table(["a", ""], ["c", "d"]))) == (1.0, 1.0, 1.0)
    assert prf(score(tree, pipe_table(["a", "neu"], ["c", "d"]))) == (0.75, 1.0, 6 / 7)


def test_positions_are_compared_as_they_are() -> None:
    """A row dropped from the middle moves the rows below it."""
    result = score(SIMPLE, pipe_table(["Region", "Umsatz"], ["Süd", "20"]))
    assert prf(result) == (0.5, 2 / 6, 0.4)


def test_swapped_columns_match_nothing() -> None:
    result = score(SIMPLE, pipe_table(["Umsatz", "Region"], ["10", "Nord"], ["20", "Süd"]))
    assert prf(result) == (0.0, 0.0, 0.0)


def test_cell_text_is_compared_whole_and_case_sensitively() -> None:
    assert prf(score(SIMPLE, pipe_table(["Region", "Umsatz"], ["nord", "10"], ["Süd", "20"])))[
        2
    ] == pytest.approx(10 / 12)
    result = score(SIMPLE, pipe_table(["Region", "Umsatz netto"], ["Nord", "10"], ["Süd", "20"]))
    assert prf(result) == (5 / 6, 5 / 6, 5 / 6)


def test_cell_text_is_normalized() -> None:
    tree = document(table(["„Region“ – Nord", "1\u00a0000 €"]))
    markdown = pipe_table(['"Region" - **Nord**', "1 000 €"])
    assert prf(score(tree, markdown)) == (1.0, 1.0, 1.0)


def test_flattened_text_has_no_cells() -> None:
    """The value SPEC 3.7 asks for: a plain text dump holds no table, so it scores 0."""
    result = score(SIMPLE, "Region Umsatz\n\nNord 10\n\nSüd 20\n")
    assert prf(result) == (0.0, 0.0, 0.0)
    assert result.counts["tables_output"] == 0
    assert prf(score(SIMPLE, "")) == (0.0, 0.0, 0.0)


def test_the_metric_does_not_apply_without_table_cells_with_text() -> None:
    for tree in (document(paragraph("Nur Text.")), document(table(["", ""], ["", ""]))):
        result = score(tree, pipe_table(["a", "b"], ["c", "d"]))
        assert result == MetricScore(value=None)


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

WITH_SPANS = html_table(
    '<th rowspan="2">Region</th><th colspan="2">Umsatz</th>',
    "<td>2024</td><td>2025</td>",
    "<td>Nord</td><td>10</td><td>12</td>",
)
ANCHOR_ONLY = pipe_table(["Region", "Umsatz", ""], ["", "2024", "2025"], ["Nord", "10", "12"])
DUPLICATED = pipe_table(
    ["Region", "Umsatz", "Umsatz"], ["Region", "2024", "2025"], ["Nord", "10", "12"]
)
MIXED = pipe_table(["Region", "Umsatz", ""], ["Region", "2024", "2025"], ["Nord", "10", "12"])


@pytest.mark.parametrize(
    ("markdown", "repeated"),
    [(WITH_SPANS, 0), (ANCHOR_ONLY, 0), (DUPLICATED, 2), (MIXED, 1)],
    ids=["spans", "anchor-only", "duplicated", "mixed"],
)
def test_every_accepted_form_of_a_merged_cell_scores_one(markdown: str, repeated: int) -> None:
    result = score(MERGED, markdown)
    assert prf(result) == (1.0, 1.0, 1.0)
    assert result.counts["matched"] == result.counts["reference"] == result.counts["output"] == 7
    assert result.counts["repeated"] == repeated


def test_a_merged_cell_is_one_unit() -> None:
    assert build_table_reference(MERGED).n_cells == 7


def test_a_covered_cell_with_a_different_value_is_an_error() -> None:
    markdown = pipe_table(
        ["Region", "Umsatz", "Gewinn"], ["", "2024", "2025"], ["Nord", "10", "12"]
    )
    assert prf(score(MERGED, markdown)) == (7 / 8, 1.0, 14 / 15)


def test_part_of_the_value_in_a_covered_cell_is_a_different_value() -> None:
    tree = document(table([cell("Umsatz netto", colspan=2)], ["2024", "2025"]))
    markdown = pipe_table(["Umsatz netto", "netto"], ["2024", "2025"])
    assert prf(score(tree, markdown)) == (0.75, 1.0, 6 / 7)


def test_the_anchor_cell_must_contain_the_value() -> None:
    """The value only in a covered cell: the unit is missed, the cell itself is no error."""
    markdown = pipe_table(["Region", "", "Umsatz"], ["", "2024", "2025"], ["Nord", "10", "12"])
    result = score(MERGED, markdown)
    assert prf(result) == (1.0, 6 / 7, 12 / 13)
    assert result.counts["repeated"] == 1


def test_an_output_span_that_swallows_other_cells_misses_them() -> None:
    markup = html_table(
        '<th colspan="3">Region</th>',
        "<td></td><td>2024</td><td>2025</td>",
        "<td>Nord</td><td>10</td><td>12</td>",
    )
    assert prf(score(MERGED, markup)) == (1.0, 6 / 7, 12 / 13)


def test_spans_the_document_does_not_have_change_nothing_by_themselves() -> None:
    """Only anchors are compared: a cell written with a span still sits at its anchor."""
    markup = html_table(
        '<td colspan="2">Region</td>', "<td>Nord</td><td>10</td>", "<td>Süd</td><td>20</td>"
    )
    assert prf(score(SIMPLE, markup)) == (1.0, 5 / 6, 10 / 11)


ALL_MERGED_DOWN = document(
    table([cell("A", rowspan=2), cell("B", rowspan=2)], [], ["c", "d"]),
)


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
    assert prf(score(ALL_MERGED_DOWN, markdown)) == (1.0, 1.0, 1.0)


# ---------------------------------------------------------------------------
# Footnote markers in cells
# ---------------------------------------------------------------------------

NOTED = document(
    table(
        ["Wert", "Quelle"],
        [{"inlines": [*text("12"), {"type": "footnote_ref", "id": "n"}]}, ""],
    ),
    footnotes=[{"type": "footnote", "id": "n", "blocks": [paragraph("Geschätzt.")]}],
)


@pytest.mark.parametrize(
    "markdown",
    [
        pipe_table(["Wert", "Quelle"], ["12", ""]),
        pipe_table(["Wert", "Quelle"], ["12<sup>1</sup>", ""]),
        pipe_table(["Wert", "Quelle"], ["12[^1]", ""]) + "\n[^1]: Geschätzt.\n",
        pipe_table(["Wert", "Quelle"], ["12<sup>1</sup>", "<sup>*</sup>"]),
    ],
)
def test_a_footnote_marker_in_a_cell_is_optional(markdown: str) -> None:
    assert prf(score(NOTED, markdown)) == (1.0, 1.0, 1.0)


def test_a_marker_typed_as_text_is_part_of_the_cell() -> None:
    assert prf(score(NOTED, pipe_table(["Wert", "Quelle"], ["121", ""]))) == (2 / 3, 2 / 3, 2 / 3)


def test_without_footnotes_a_lone_marker_shaped_cell_is_content() -> None:
    tree = document(table(["Wert", "Quelle"], ["12", ""]))
    markdown = pipe_table(["Wert", "Quelle"], ["12", "<sup>*</sup>"])
    assert prf(score(tree, markdown)) == (0.75, 1.0, 6 / 7)


def test_a_superscript_that_is_content_matches_as_content() -> None:
    tree = document(table(["Fläche", "m2"]))
    assert prf(score(tree, pipe_table(["Fläche", "m<sup>2</sup>"]))) == (1.0, 1.0, 1.0)
    with_note = document(
        table(["Fläche", "m2"]),
        {"type": "paragraph", "inlines": [*text("Text"), {"type": "footnote_ref", "id": "n"}]},
        footnotes=[{"type": "footnote", "id": "n", "blocks": [paragraph("Anm.")]}],
    )
    assert prf(score(with_note, pipe_table(["Fläche", "m<sup>2</sup>"]))) == (1.0, 1.0, 1.0)


def test_without_footnotes_a_marker_shaped_element_is_part_of_the_cell() -> None:
    """There is no marker it could be, so it is not read away."""
    tree = document(table(["Wert", "12"]))
    assert prf(score(tree, pipe_table(["Wert", "12<sup>1</sup>"]))) == (0.5, 0.5, 0.5)


# ---------------------------------------------------------------------------
# Several tables
# ---------------------------------------------------------------------------

NUMBERS = table(["Jahr", "Wert"], ["2024", "10"], ["2025", "12"])
WORDS = table(["Stadt", "Land"], ["Köln", "NRW"])
TWO = document(NUMBERS, paragraph("Dazwischen."), WORDS)

NUMBERS_MD = pipe_table(["Jahr", "Wert"], ["2024", "10"], ["2025", "12"])
WORDS_MD = pipe_table(["Stadt", "Land"], ["Köln", "NRW"])


def test_tables_are_paired_by_content_not_by_position() -> None:
    result = score(TWO, f"{WORDS_MD}\nDazwischen.\n\n{NUMBERS_MD}")
    assert prf(result) == (1.0, 1.0, 1.0)
    assert result.counts["tables_paired"] == 2


def test_a_missing_table_counts_fully_as_missed() -> None:
    result = score(TWO, f"{WORDS_MD}\nDazwischen.\n")
    assert prf(result) == (1.0, 0.4, 8 / 14)
    assert result.counts["tables_paired"] == 1


def test_an_unmatched_output_table_counts_fully_as_added() -> None:
    extra = pipe_table(["x", "y"], ["z", ""])
    result = score(TWO, f"{NUMBERS_MD}\n{WORDS_MD}\n{extra}")
    assert prf(result) == (10 / 13, 1.0, 20 / 23)
    assert result.counts["tables_output"] == 3


def test_two_tables_run_together_are_paired_with_one_of_them() -> None:
    joined = pipe_table(
        ["Jahr", "Wert"], ["2024", "10"], ["2025", "12"], ["Stadt", "Land"], ["Köln", "NRW"]
    )
    result = score(TWO, joined)
    # Paired with the first table: its 6 cells match, the other 4 output cells
    # are added, and the second table's 4 cells are missed.
    assert prf(result) == (0.6, 0.6, 0.6)


def test_tables_in_another_order_are_paired_by_their_cells() -> None:
    reference = build_table_reference(TWO).tables
    output = project_markdown(f"{WORDS_MD}\n{NUMBERS_MD}").tables
    assert token_similarity(reference, output, markers_possible=False) == [[0, 1], [1, 0]]
    alignment = align(reference, output, markers_possible=False)
    assert [(pair.reference, pair.output) for pair in alignment.pairs] == [
        (reference[0], output[1].grid),
        (reference[1], output[0].grid),
    ]
    assert [pair.tally.matched for pair in alignment.pairs] == [6, 4]
    assert alignment.missing == alignment.extra == ()


def test_similarity_is_the_dice_coefficient_of_the_token_multisets() -> None:
    reference = build_table_reference(document(table(["a", "b b"], ["c", "d"]))).tables
    output = project_markdown(pipe_table(["a", "b"], ["x y", "b"])).tables
    # Reference tokens a b b c d, output tokens a b x y b: a and two b in common.
    assert token_similarity(reference, output, markers_possible=False) == [[Fraction(6, 10)]]


def test_equally_similar_tables_are_paired_in_order() -> None:
    twins = document(table(["a", "b"]), table(["a", "b"]))
    reference = build_table_reference(twins).tables
    output = project_markdown(pipe_table(["a", "b"]) + "\n" + pipe_table(["a", "b"])).tables
    alignment = align(reference, output, markers_possible=False)
    assert [pair.output for pair in alignment.pairs] == [output[0].grid, output[1].grid]


def test_similarity_reads_marker_shaped_text_whichever_way_is_closer() -> None:
    reference = build_table_reference(document(table(["m2", "x"]))).tables
    superscript = project_markdown(pipe_table(["m<sup>2</sup>", "x"])).tables
    assert token_similarity(reference, superscript, markers_possible=True) == [[1]]
    assert token_similarity(reference, superscript, markers_possible=False) == [[1]]
    marked = project_markdown(pipe_table(["m2<sup>1</sup>", "x"])).tables
    assert token_similarity(reference, marked, markers_possible=True) == [[1]]
    assert token_similarity(reference, marked, markers_possible=False) == [[Fraction(1, 2)]]


def test_no_tables_on_one_side() -> None:
    reference = build_table_reference(TWO).tables
    assert align(reference, (), markers_possible=False).missing == reference
    output = project_markdown(NUMBERS_MD).tables
    assert align((), output, markers_possible=False).extra == (output[0].grid,)


# ---------------------------------------------------------------------------
# Pairing: matched cells first, then sanctioned repetitions, then tokens
# ---------------------------------------------------------------------------

#: Two tables with merged cells, built so that the duplicated form of each has
#: more tokens in common with the other table than with its own.
CROSSED = document(
    table(["offen", cell("nein", colspan=2)], [cell("nein", colspan=2), "ja"]),
    table([cell("nein", rowspan=2), "offen"], ["ja"]),
)


@pytest.mark.parametrize(
    "markdown",
    [
        html_table(
            '<td>offen</td><td colspan="2">nein</td>', '<td colspan="2">nein</td><td>ja</td>'
        )
        + "\n"
        + html_table('<td rowspan="2">nein</td><td>offen</td>', "<td>ja</td>"),
        pipe_table(["offen", "nein", ""], ["nein", "", "ja"])
        + "\n"
        + pipe_table(["nein", "offen"], ["", "ja"]),
        pipe_table(["offen", "nein", "nein"], ["nein", "nein", "ja"])
        + "\n"
        + pipe_table(["nein", "offen"], ["nein", "ja"]),
    ],
    ids=["spans", "anchor-only", "duplicated"],
)
def test_the_form_of_a_merged_cell_does_not_change_which_tables_are_paired(markdown: str) -> None:
    """Counting tokens alone, the duplicated form pairs each table with the other one."""
    result = score(CROSSED, markdown)
    assert prf(result) == (1.0, 1.0, 1.0)
    assert result.counts["matched"] == 7


def test_token_similarity_alone_would_pair_the_duplicated_form_wrongly() -> None:
    reference = build_table_reference(CROSSED).tables
    duplicated = project_markdown(
        pipe_table(["offen", "nein", "nein"], ["nein", "nein", "ja"])
        + "\n"
        + pipe_table(["nein", "offen"], ["nein", "ja"])
    ).tables
    similarity = token_similarity(reference, duplicated, markers_possible=False)
    assert similarity == [[Fraction(8, 10), 1], [Fraction(6, 9), Fraction(6, 7)]]
    assert similarity[0][1] + similarity[1][0] > similarity[0][0] + similarity[1][1]
    alignment = align(reference, duplicated, markers_possible=False)
    assert [pair.output for pair in alignment.pairs] == [duplicated[0].grid, duplicated[1].grid]


def test_repeated_cells_decide_between_pairings_with_the_same_matches() -> None:
    """The reviewer's case: a banner table (one value merged over eight columns)
    written in the duplicated form, next to a table that lost a cell. Both
    pairings match two cells; only the right one explains the repetitions."""
    banner = "Hinweis zu allen Angaben hier"
    tree = document(
        table([cell(banner, colspan=8)]),
        table([banner, "Stand Januar"]),
    )
    with_spans = html_table(f'<td colspan="8">{banner}</td>') + "\n" + pipe_table([banner])
    duplicated = pipe_table([banner] * 8) + "\n" + pipe_table([banner])
    for markdown in (with_spans, duplicated):
        result = score(tree, markdown)
        assert prf(result) == (1.0, 2 / 3, 0.8), markdown
    assert score(tree, duplicated).counts["repeated"] == 7


def test_removing_an_output_table_never_raises_recall() -> None:
    """The reviewer's case: a decoy with the right words in the wrong cells,
    followed by a partial table. Paired by tokens, the decoy took the partner."""
    tree = document(table(["a", "b"], ["c", "d"], ["e", "f"]))
    decoy = pipe_table(["f", "e"], ["d", "c"], ["b", "a"])
    partial = pipe_table(["a", "b"], ["c", "d"])
    both = score(tree, f"{decoy}\n{partial}")
    alone = score(tree, partial)
    assert both.recall == alone.recall == 2 / 3
    assert both.counts["matched"] == 4
    assert prf(alone) == (1.0, 2 / 3, 0.8)
    assert both.precision == 0.4


# ---------------------------------------------------------------------------
# Blank rows next to rows that hold text only through spans
# ---------------------------------------------------------------------------

GROUPED = document(
    table(
        ["Name", "Wert"],
        [cell("Gruppe A", rowspan=2), cell("offen", rowspan=2)],
        [],
        ["Gruppe B", "fertig"],
    )
)


@pytest.mark.parametrize(
    "rows",
    [
        [["Name", "Wert"], ["Gruppe A", "offen"], ["Gruppe A", "offen"], ["Gruppe B", "fertig"]],
        [
            ["Name", "Wert"],
            ["", ""],
            ["Gruppe A", "offen"],
            ["Gruppe A", "offen"],
            ["Gruppe B", "fertig"],
        ],
        [
            ["Name", "Wert"],
            ["Gruppe A", "offen"],
            ["", ""],
            ["Gruppe A", "offen"],
            ["Gruppe B", "fertig"],
        ],
        [
            ["Name", "Wert"],
            ["Gruppe A", "offen"],
            ["Gruppe A", "offen"],
            ["Gruppe B", "fertig"],
            ["", ""],
        ],
        [["Name", "Wert"], ["Gruppe A", "offen"], ["", ""], ["Gruppe B", "fertig"]],
        [
            ["Name", "Wert"],
            ["", ""],
            ["Gruppe A", "offen"],
            ["", ""],
            ["", ""],
            ["Gruppe B", "fertig"],
        ],
    ],
    ids=[
        "duplicated",
        "stray-first",
        "stray-middle",
        "stray-last",
        "anchor-only",
        "anchor-only-strays",
    ],
)
def test_a_stray_blank_row_is_ignored_wherever_it_stands(rows: list[list[str]]) -> None:
    """A blank row is kept only where that makes the table agree better with the
    document (the anchor-only form of a span-only row); a stray one never shifts
    anything, also not directly above a duplicated row."""
    assert prf(score(GROUPED, pipe_table(*rows))) == (1.0, 1.0, 1.0)


# ---------------------------------------------------------------------------
# Footnote text placed inline in a cell (policy section 2)
# ---------------------------------------------------------------------------


def test_footnote_text_placed_inline_in_the_cell_is_accepted() -> None:
    tree = document(
        table(
            ["Posten", "Betrag"],
            [{"inlines": [*text("Miete"), {"type": "footnote_ref", "id": "n"}]}, "800"],
        ),
        footnotes=[{"type": "footnote", "id": "n", "blocks": [paragraph("Ohne Nebenkosten.")]}],
    )
    reference = build_table_reference(tree).tables[0]
    assert reference.cells[2].accepted == (("Miete",), ("Miete", "Ohne", "Nebenkosten", "."))
    at_the_end = pipe_table(["Posten", "Betrag"], ["Miete", "800"]) + "\nOhne Nebenkosten.\n"
    inline = pipe_table(["Posten", "Betrag"], ["Miete Ohne Nebenkosten.", "800"])
    broken = pipe_table(["Posten", "Betrag"], ["Miete<br>Ohne Nebenkosten.", "800"])
    for markdown in (at_the_end, inline, broken):
        assert prf(score(tree, markdown)) == (1.0, 1.0, 1.0), markdown
    # The note of another cell, or only part of it, is not this cell's text.
    elsewhere = pipe_table(["Posten", "Betrag"], ["Miete", "800 Ohne Nebenkosten."])
    assert prf(score(tree, elsewhere)) == (0.75, 0.75, 0.75)
    partly = pipe_table(["Posten", "Betrag"], ["Miete Ohne", "800"])
    assert prf(score(tree, partly)) == (0.75, 0.75, 0.75)


# ---------------------------------------------------------------------------
# Span attributes are read the way HTML reads integers
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("value", ["2", " 2", "+2", "2.0", "2px", "2;", "02"])
def test_a_span_written_with_trailing_text_is_still_that_span(value: str) -> None:
    tree = document(table([cell("A", colspan=2), "b"], ["c", "d", "e"]))
    markup = html_table(f'<td colspan="{value}">A</td><td>b</td>', "<td>c</td><td>d</td><td>e</td>")
    assert prf(score(tree, markup)) == (1.0, 1.0, 1.0)


# ---------------------------------------------------------------------------
# The fitting judges each cell where its form puts it
# ---------------------------------------------------------------------------

_values = st.sampled_from(["", "", "a", "b", "a b", "<sup>1</sup>", "x<sup>2</sup>"])


@settings(max_examples=300, deadline=None)
@given(doc_trees(), st.lists(st.lists(_values, min_size=1, max_size=4), min_size=1, max_size=5))
def test_the_tally_of_a_fit_is_the_tally_of_its_forms(tree: DocTree, rows: list[list[str]]) -> None:
    """The fitting counts matched, repeated and wrong cells without building the
    forms; they must be what judging the forms gives."""
    reference = build_table_reference(tree)
    markers_possible = reference.n_footnotes > 0
    outputs = project_markdown(
        render_reference_markdown(tree)
        + "\n"
        + html_table(*("".join(f"<td>{value}</td>" for value in row) for row in rows))
    ).tables
    for grid in reference.tables:
        for layout in outputs:
            pair = fit(grid, layout, markers_possible=markers_possible)
            for form_reference, form_output in pair.forms:
                assert (
                    judge_cells(form_reference, form_output, markers_possible=markers_possible)
                    == pair.tally
                )
