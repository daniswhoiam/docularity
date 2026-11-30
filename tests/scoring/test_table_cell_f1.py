"""``table_cell_f1``: definition, merged cells (policy 4.1), and pairing of tables."""

from __future__ import annotations

from fractions import Fraction

import pytest

from docularity.corpus.tree import DocTree
from docularity.scoring.candidate import project_markdown
from docularity.scoring.metrics import table_cell_f1
from docularity.scoring.records import MetricScore
from docularity.scoring.reference import build_table_reference
from docularity.scoring.tables import align, similarity_matrix
from support.tables import cell, document, html_table, paragraph, pipe_table, table, text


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


def test_the_pairing_maximizes_total_similarity() -> None:
    reference = build_table_reference(TWO).tables
    output = project_markdown(f"{WORDS_MD}\n{NUMBERS_MD}").tables
    assert similarity_matrix(reference, output, markers_possible=False) == [[0, 1], [1, 0]]
    alignment = align(reference, output, markers_possible=False)
    assert [(pair.reference, pair.output) for pair in alignment.pairs] == [
        (reference[0], output[1].grid),
        (reference[1], output[0].grid),
    ]
    assert alignment.missing == alignment.extra == ()


def test_similarity_is_the_dice_coefficient_of_the_token_multisets() -> None:
    reference = build_table_reference(document(table(["a", "b b"], ["c", "d"]))).tables
    output = project_markdown(pipe_table(["a", "b"], ["x y", "b"])).tables
    # Reference tokens a b b c d, output tokens a b x y b: a and two b in common.
    assert similarity_matrix(reference, output, markers_possible=False) == [[Fraction(6, 10)]]


def test_equally_similar_tables_are_paired_in_order() -> None:
    twins = document(table(["a", "b"]), table(["a", "b"]))
    reference = build_table_reference(twins).tables
    output = project_markdown(pipe_table(["a", "b"]) + "\n" + pipe_table(["a", "b"])).tables
    alignment = align(reference, output, markers_possible=False)
    assert [pair.output for pair in alignment.pairs] == [output[0].grid, output[1].grid]


def test_similarity_reads_marker_shaped_text_whichever_way_is_closer() -> None:
    reference = build_table_reference(document(table(["m2", "x"]))).tables
    superscript = project_markdown(pipe_table(["m<sup>2</sup>", "x"])).tables
    assert similarity_matrix(reference, superscript, markers_possible=True) == [[1]]
    assert similarity_matrix(reference, superscript, markers_possible=False) == [[1]]
    marked = project_markdown(pipe_table(["m2<sup>1</sup>", "x"])).tables
    assert similarity_matrix(reference, marked, markers_possible=True) == [[1]]
    assert similarity_matrix(reference, marked, markers_possible=False) == [[Fraction(1, 2)]]


def test_no_tables_on_one_side() -> None:
    reference = build_table_reference(TWO).tables
    assert align(reference, (), markers_possible=False).missing == reference
    output = project_markdown(NUMBERS_MD).tables
    assert align((), output, markers_possible=False).extra == (output[0].grid,)
