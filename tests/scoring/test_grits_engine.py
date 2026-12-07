"""The GriTS engine on two grids (S1.5 WP4, layer 1; ADR 0040).

Every expected value is derived by hand in the comments, from the definition the decision
record states: what the official code computes (github.com/microsoft/table-transformer at
16d124f, ``src/grits.py``). Notation: ``s(x, y)`` is the similarity of a reference entry
``x`` and an output entry ``y``; ``S(i, k)`` the score of the best alignment of reference
row ``i`` with output row ``k`` (skipping free); ``C(j, l)`` the same for columns.
P = sum / output positions, R = sum / reference positions, F = 2PR / (P + R).
"""

from __future__ import annotations

import pytest

from docularity.scoring.grits import (
    Box,
    GritsResult,
    align_grids,
    box_similarity,
    fscore,
    grits_con,
    grits_top,
    relative_box,
    text_similarity,
)

ONE: Box = (0, 0, 1, 1)


def _close(result: GritsResult, f: float, precision: float, recall: float, bound: float) -> None:
    assert result.f == pytest.approx(f, abs=1e-12)
    assert result.precision == pytest.approx(precision, abs=1e-12)
    assert result.recall == pytest.approx(recall, abs=1e-12)
    assert result.upper_bound == pytest.approx(bound, abs=1e-12)


# --------------------------------------------------------------------------- the similarities


def test_two_empty_texts_are_the_same() -> None:
    # The official code returns 1 before it asks the matcher anything.
    assert text_similarity("", "") == 1.0


def test_an_empty_text_against_a_non_empty_one_is_zero() -> None:
    # No matching block: 2 * 0 / (0 + 1) = 0, in either order.
    assert text_similarity("", "a") == 0.0
    assert text_similarity("a", "") == 0.0


def test_text_similarity_is_twice_the_matched_characters_over_both_lengths() -> None:
    # "Nord" and "Nort" share the block "Nor": 2 * 3 / (4 + 4) = 0.75.
    assert text_similarity("Nord", "Nort") == 0.75
    # "abcd" and "acbd": the matcher takes the longest block first. Every block is one
    # character long; the first longest it finds is "a" at (0, 0), then it recurses on
    # "bcd"/"cbd": the first longest is "b" at (1, 2), leaving "cd"/"d" on the right:
    # "d". Three characters: 2 * 3 / 8 = 0.75 (the longest common subsequence is 3, too).
    assert text_similarity("abcd", "acbd") == 0.75


def test_a_long_output_makes_its_common_characters_junk() -> None:
    # difflib's default "autojunk": in a second sequence of 200 characters or more, a
    # character occurring more than 200 // 100 + 1 = 3 times cannot start a match.
    # "abcd" * 50 has each character 50 times, so all four are such characters. The
    # reference differs only in its first character, so no match can start anywhere and
    # the extension at the start fails ('X' != 'a'): 0 matched characters, similarity 0.
    output = "abcd" * 50
    reference = "X" + output[1:]
    assert len(output) == 200
    assert text_similarity(reference, output) == 0.0


def test_one_character_shorter_the_same_texts_match_almost_wholly() -> None:
    # 199 characters: autojunk does not apply. The longest block is everything after the
    # first character, 198 characters, and nothing is left to match on either side of it:
    # 2 * 198 / (199 + 199) = 198 / 199.
    output = ("abcd" * 50)[:199]
    reference = "X" + output[1:]
    assert text_similarity(reference, output) == 2 * 198 / 398


def test_the_text_similarity_keeps_the_official_argument_order() -> None:
    # The reference is the matcher's first sequence and the output its second, as in the
    # official code; only the second is subject to autojunk.
    # Output "abcd" * 50 (200 characters, all four characters junk), reference "zabcd":
    # no match can start, and 'z' != 'a' at the start: 0.
    # The other way round, the second sequence "zabcd" is short, so the block "abcd" is
    # found: 2 * 4 / (200 + 5) = 8 / 205.
    assert text_similarity("zabcd", "abcd" * 50) == 0.0
    assert text_similarity("abcd" * 50, "zabcd") == 8 / 205


def test_a_box_is_relative_to_its_position() -> None:
    # A cell anchored at (row 2, column 1), 2 rows by 3 columns, seen from position
    # (row 3, column 2): [1 - 2, 2 - 3, 1 + 3 - 2, 2 + 2 - 3] = [-1, -1, 2, 1].
    assert relative_box(row=3, col=2, top=2, left=1, rowspan=2, colspan=3) == (-1, -1, 2, 1)
    assert relative_box(row=0, col=0, top=0, left=0, rowspan=1, colspan=1) == ONE


def test_box_similarity_divides_by_the_enclosing_box_not_the_union() -> None:
    # A colspan of 2 seen from its anchor, [0, 0, 2, 1], against a rowspan of 2 seen from
    # its anchor, [0, 0, 1, 2]: intersection [0, 0, 1, 1], area 1; the smallest box
    # enclosing both is [0, 0, 2, 2], area 4: 1/4. Intersection over union would be
    # 1 / (2 + 2 - 1) = 1/3.
    assert box_similarity((0, 0, 2, 1), (0, 0, 1, 2)) == 0.25
    # A colspan of 2 against a single cell: intersection 1, enclosing [0, 0, 2, 1], area 2.
    assert box_similarity((0, 0, 2, 1), ONE) == 0.5
    assert box_similarity(ONE, ONE) == 1.0


def test_box_similarity_is_zero_when_the_enclosing_box_has_no_area() -> None:
    assert box_similarity((0, 0, 0, 0), (0, 0, 0, 0)) == 0.0


def test_the_fscore_conventions_of_the_official_code() -> None:
    # (score, reference positions, output positions) -> (F, precision, recall)
    assert fscore(3.0, 4, 6) == pytest.approx((0.6, 0.5, 0.75))  # 2 * .5 * .75 / 1.25
    assert fscore(0.0, 4, 0) == (0.0, 1.0, 0.0)  # no output positions: precision 1
    assert fscore(0.0, 0, 4) == (0.0, 0.0, 1.0)  # no reference positions: recall 1
    assert fscore(0.0, 0, 0) == (1.0, 1.0, 1.0)
    assert fscore(0.0, 4, 6) == (0.0, 0.0, 0.0)  # precision + recall = 0: F is 0


# --------------------------------------------------------------------------- whole grids


def test_identical_grids_score_one() -> None:
    # Every reference row aligns with its own output row (S = 2 each), every column with
    # its own; the sum over the 2 x 2 aligned positions is 4 = both sizes.
    grid = [["a", "b"], ["c", "d"]]
    _close(grits_con(grid, grid), 1.0, 1.0, 1.0, 1.0)
    boxes = [[(0, 0, 2, 1), (-1, 0, 1, 1)], [ONE, ONE]]
    _close(grits_top(boxes, boxes), 1.0, 1.0, 1.0, 1.0)


def test_one_cell_changed() -> None:
    # One row; s(Nord, Nort) = 0.75, s(10, 10) = 1, the cross pairs 0 (no common
    # character). Rows: the inner alignment pairs Nord-Nort and 10-10: S(0, 0) = 1.75.
    # Columns: C(0, 0) = 0.75, C(1, 1) = 1, C(0, 1) = C(1, 0) = 0, so both are kept.
    # Sum 1.75 over 2 positions: P = R = F = 0.875.
    reference = [["Nord", "10"]]
    output = [["Nort", "10"]]
    _close(grits_con(reference, output), 0.875, 0.875, 0.875, 0.875)


def test_a_row_deleted_lowers_recall_and_keeps_precision() -> None:
    # Reference rows ab / cd / ef, output ab / ef (single letters, all distinct).
    # Rows: ref 0 with out 0 (S = 2) and ref 2 with out 1 (S = 2): 4. Columns: each column
    # aligns with its own (C = 2 each): 4. Sum over {0,2}x{0,1} rows by both columns = 4.
    # P = 4 / 4 = 1, R = 4 / 6 = 2/3, F = 2 * 1 * 2/3 / (5/3) = 0.8.
    reference = [["a", "b"], ["c", "d"], ["e", "f"]]
    output = [["a", "b"], ["e", "f"]]
    _close(grits_con(reference, output), 0.8, 1.0, 2 / 3, 0.8)


def test_a_column_added_lowers_precision_and_keeps_recall() -> None:
    # Reference ab / cd, output axb / cyd. Rows: S(0, 0) = 2 (a-a, b-b), S(1, 1) = 2.
    # Columns: C(0, 0) = 2 and C(1, 2) = 2, the middle output column is skipped. Sum 4.
    # P = 4 / 6, R = 4 / 4: F = 2 * 2/3 / (5/3) = 0.8.
    reference = [["a", "b"], ["c", "d"]]
    output = [["a", "x", "b"], ["c", "y", "d"]]
    _close(grits_con(reference, output), 0.8, 2 / 3, 1.0, 0.8)


def test_a_cell_spanning_two_columns_against_two_single_cells() -> None:
    # Topology: the reference cell spanning both columns is [0, 0, 2, 1] at column 0 and
    # [-1, 0, 1, 1] at column 1; the output's two cells are [0, 0, 1, 1] each. Every pair
    # scores 1/2 (intersection 1, enclosing box 2). The one row pair: 1/2 + 1/2 = 1.
    # Columns: every C is 1/2; ties go to the diagonal, so column 0 with 0 and 1 with 1.
    # Sum 1 over 2 positions: P = R = F = 0.5.
    reference_top = [[(0, 0, 2, 1), (-1, 0, 1, 1)]]
    output_top = [[ONE, ONE]]
    _close(grits_top(reference_top, output_top), 0.5, 0.5, 0.5, 0.5)
    # Content: the spanning cell's text is at both positions. Written twice ("duplicated"),
    # the output grid is the same: GriTS-Con 1 while GriTS-Top is 0.5.
    _close(grits_con([["x", "x"]], [["x", "x"]]), 1.0, 1.0, 1.0, 1.0)
    # Written once ("anchor-only"): s(x, x) = 1, s(x, "") = 0. The row pair: 1. Columns:
    # C(0, 0) = C(1, 0) = 1, C(0, 1) = C(1, 1) = 0; the outer table is 1 at (1, 1),
    # (1, 2) by skipping, (2, 1) by the diagonal (a tie with skipping, the diagonal wins),
    # and (2, 2) = max(1 + 0, 1, 1) by the diagonal again: columns 0-0 and 1-1.
    # Sum s(x, x) + s(x, "") = 1 over 2 positions: P = R = F = 0.5.
    _close(grits_con([["x", "x"]], [["x", ""]]), 0.5, 0.5, 0.5, 0.5)


def test_a_colspan_against_a_rowspan() -> None:
    # Reference: one row, one cell spanning two columns: [0, 0, 2, 1], [-1, 0, 1, 1].
    # Output: one column, one cell spanning two rows: [0, 0, 1, 2] above [0, -1, 1, 1].
    # Each of the four pairs: intersection [0, 0, 1, 1] (area 1), enclosing box 2 x 2
    # (area 4): 1/4 (by intersection over union it would be 1/3).
    # Rows (1 reference row, 2 output rows): S = 1/4 for either output row. Outer table:
    # (1, 1) = 1/4 by the diagonal; (1, 2): diagonal 0 + 1/4 ties skipping (1/4), the
    # diagonal wins: reference row 0 with output row 1.
    # Columns (2 reference columns, 1 output column): C = 1/4 for either; (2, 1): the
    # diagonal ties the skip of reference column 0 and wins: reference column 1 with
    # output column 0. Sum s(ref(0, 1), out(1, 0)) = 1/4.
    # P = 1/4 / 2 = 1/8, R = 1/4 / 2 = 1/8, F = 1/8. Bound: min(1/4, 1/4): the same.
    reference = [[(0, 0, 2, 1), (-1, 0, 1, 1)]]
    output = [[(0, 0, 1, 2)], [(0, -1, 1, 1)]]
    _close(grits_top(reference, output), 0.125, 0.125, 0.125, 0.125)
    alignment = align_grids(reference, output, box_similarity)
    assert alignment.rows == ((0, 1),)
    assert alignment.cols == ((1, 0),)


def test_two_empty_cells_score_one() -> None:
    _close(grits_con([[""]], [[""]]), 1.0, 1.0, 1.0, 1.0)


def test_an_empty_cell_against_a_non_empty_one_scores_zero() -> None:
    # The only pair scores 0: sum 0, P = R = 0, F = 0 by convention.
    _close(grits_con([["a"]], [[""]]), 0.0, 0.0, 0.0, 0.0)


def test_an_empty_output_grid() -> None:
    # No output positions: precision is 1 by convention, recall 0 / 1 = 0, F = 0.
    _close(grits_con([["a"]], []), 0.0, 1.0, 0.0, 0.0)
    # The official code's own empty grid has one row of no columns: the same values.
    _close(grits_con([["a"]], [[]]), 0.0, 1.0, 0.0, 0.0)
    _close(grits_top([[ONE]], []), 0.0, 1.0, 0.0, 0.0)


def test_both_grids_empty_score_one() -> None:
    _close(grits_con([], []), 1.0, 1.0, 1.0, 1.0)


def test_an_empty_reference_grid() -> None:
    # No reference positions: recall 1 by convention, precision 0 / 1 = 0, F = 0.
    _close(grits_con([], [["a"]]), 0.0, 0.0, 1.0, 0.0)


def test_a_ragged_grid_is_refused() -> None:
    with pytest.raises(ValueError, match="rectangular"):
        grits_con([["a", "b"], ["c"]], [["a"]])


# --------------------------------------------------------------------------- tie-breaking


def test_a_tie_between_the_diagonal_and_skipping_goes_to_the_diagonal() -> None:
    # Reference rows [a, x] and [y, a]; one output row [a, z]. All letters distinct.
    # Rows: S(0, 0) = 1 (a-a) and S(1, 0) = 1 (a at reference column 1 with a at output
    # column 0). Outer table (2 reference rows, 1 output row): (1, 1) = 1 by the diagonal;
    # (2, 1): diagonal 0 + 1 = 1 ties skipping reference row 1 (1); the diagonal wins, so
    # reference row 1 is aligned with the output row.
    # Columns: C(0, 0) = max(s(a, a), s(y, a)) = 1, C(1, 0) = max(s(x, a), s(a, a)) = 1,
    # C(0, 1) = C(1, 1) = 0 (z matches nothing). Outer table: (1, 1) = 1 diagonal;
    # (1, 2) = 1 by skipping the output column; (2, 1): diagonal 0 + 1 ties skipping
    # reference column 1, diagonal; (2, 2): diagonal 1 + 0 ties both skips, diagonal.
    # Traceback: columns 1-1, then 0-0.
    # Sum over reference row 1 x columns {0-0, 1-1}: s(y, a) + s(a, z) = 0. F = 0.
    # (Had skipping won the tie, row 0 would be aligned and the sum would be s(a, a) +
    # s(x, z) = 1: P = 1/2, R = 1/4, F = 1/3.)
    # Bound: row score 1, column score 1: P = 1/2, R = 1/4, F = 1/3.
    reference = [["a", "x"], ["y", "a"]]
    output = [["a", "z"]]
    alignment = align_grids(reference, output, text_similarity)
    assert alignment.rows == ((1, 0),)
    assert alignment.cols == ((0, 0), (1, 1))
    _close(grits_con(reference, output), 0.0, 0.0, 0.0, 1 / 3)


def test_a_tie_between_the_two_skips_goes_to_skipping_a_reference_line() -> None:
    # Reference rows [a, x] and [z, c]; output rows [c, w] and [a, y]. Letters distinct.
    # Rows: S(0, 1) = 1 (a-a), S(1, 0) = 1 (c at reference column 1 with c at output
    # column 0), S(0, 0) = S(1, 1) = 0. Outer table: (1, 1) = 0; (1, 2) = 1 and (2, 1) = 1
    # by the diagonal; (2, 2): diagonal 0 + 0 = 0, skipping reference row 2 gives (1, 2) =
    # 1, skipping output row 2 gives (2, 1) = 1. The official order prefers skipping the
    # reference line: back to (1, 2), whose diagonal aligns reference row 0 with output
    # row 1.
    # Columns: C(0, 0) = 1 (a), C(1, 0) = 1 (c), C(0, 1) = C(1, 1) = 0: columns 0-0, 1-1
    # (as in the test above).
    # Sum over reference row 0 with output row 1: s(a, a) + s(x, y) = 1. P = 1/4, R = 1/4,
    # F = 1/4. (Skipping the output line first would align reference row 1 with output
    # row 0: s(z, c) + s(c, w) = 0.)
    reference = [["a", "x"], ["z", "c"]]
    output = [["c", "w"], ["a", "y"]]
    alignment = align_grids(reference, output, text_similarity)
    assert alignment.rows == ((0, 1),)
    assert alignment.cols == ((0, 0), (1, 1))
    _close(grits_con(reference, output), 0.25, 0.25, 0.25, 0.25)


def test_the_upper_bound_is_the_lower_of_the_two_alignment_scores() -> None:
    # From the first tie test: rows score 1, columns score 1, the sum 0.
    alignment = align_grids([["a", "x"], ["y", "a"]], [["a", "z"]], text_similarity)
    assert (alignment.row_score, alignment.col_score, alignment.score) == (1.0, 1.0, 0.0)
