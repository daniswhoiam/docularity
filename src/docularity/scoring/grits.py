"""GriTS, grid table similarity, computed on two grids (S1.5 WP4, layer 1; ADR 0040).

GriTS (Smock, Pesala and Abraham, arXiv 2203.12555 v3, section 3) compares two tables as
grids of positions. This module computes what the official implementation computes, so that
its values can be held against that code's: github.com/microsoft/table-transformer at commit
16d124f616109746b7785f03085100f1f6247575, ``src/grits.py``, read on 2026-12-05 under ADR 0037.
Nothing of it was copied. Where the code and the paper differ, the code is followed
(S15-Q10 (a)); ADR 0040 lists every difference. How a document's tables become grids is not
this module's business (:mod:`docularity.scoring.grits_tables`).

Grids
-----
A grid is a sequence of rows of equal length; it has ``rows x columns`` positions, and a
grid without rows, or with rows of no positions, is empty. GriTS-Con puts at each position
the text of the cell that covers it, GriTS-Top the cell's box relative to the position
(:func:`relative_box`); a cell that spans several positions is repeated at each.

Definition
----------
* **Similarity of two entries,** a reference entry first and an output entry second (the
  order matters for text): :func:`text_similarity` and :func:`box_similarity`.
* **Alignment.** The rows of the two grids are aligned by an outer dynamic programme over
  the sequences of rows, in which pairing reference row ``i`` with output row ``k`` is worth
  the score of the best alignment of the two rows' entries (an inner dynamic programme), and
  leaving a row or an entry out costs nothing. The columns are aligned the same way, the
  columns taking the place of the rows. Ties are broken as the official code breaks them:
  pairing first, then leaving out a reference line, then leaving out an output line; the
  alignment is read back from the last cell of the outer table.
* **Score.** The similarity is summed over every aligned row pair crossed with every aligned
  column pair. Precision is that sum over the output's positions, recall the sum over the
  reference's, and F their harmonic mean (:func:`fscore`, with the official code's
  conventions for no positions). The upper bound is the F of the smaller of the row and the
  column alignment's own scores: each optimizes rows (or columns) alone, so neither can be
  beaten by an alignment of both.

The float operations are those of the official code, in its order, so that the values agree
exactly and not only within a tolerance.
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Final

#: A cell's box relative to a position: (left, top, right, bottom) in grid units, the
#: position being the unit square (0, 0, 1, 1). The column comes first, as in the paper.
type Box = tuple[int, int, int, int]

#: The moves of the outer alignment, in the order in which they win a tie.
_PAIR: Final = 0
_SKIP_REFERENCE: Final = 1
_SKIP_OUTPUT: Final = 2


@dataclass(frozen=True)
class GritsResult:
    """GriTS of one pair of grids."""

    f: float
    precision: float
    recall: float
    upper_bound: float
    """The F of the upper bound on the similarity an alignment of both grids can reach."""


@dataclass(frozen=True)
class GridAlignment:
    """The rows and columns the alignment keeps, and its scores."""

    rows: tuple[tuple[int, int], ...]
    """(reference row, output row) pairs, in order."""
    cols: tuple[tuple[int, int], ...]
    """(reference column, output column) pairs, in order."""
    row_score: float
    """What the outer alignment of the rows reaches: the sum of its row pairs' inner scores."""
    col_score: float
    """The same for the columns."""
    score: float
    """The similarity summed over every aligned row pair crossed with every aligned column pair."""


def text_similarity(reference: str, output: str) -> float:
    """``2m / (len(reference) + len(output))``, where m is the size of the matching blocks of
    :class:`difflib.SequenceMatcher` with its defaults, the reference its first sequence.

    Two empty texts are the same (1). With the matcher's default "autojunk", a character that
    occurs more than ``len(output) // 100 + 1`` times in an output of 200 characters or more
    cannot start a match, so m can be much smaller than the longest common subsequence.
    """
    if not reference and not output:
        return 1.0
    matcher = SequenceMatcher(None, reference, output)
    matched = sum(block.size for block in matcher.get_matching_blocks())
    return 2 * matched / (len(reference) + len(output))


def box_similarity(reference: Box, output: Box) -> float:
    """The area of the intersection of two boxes over the area of the smallest box enclosing
    both, 0 where that area is 0.

    Every box of a grid contains its own position, the unit square, so two boxes of grids
    always overlap.
    """
    enclosing = (max(reference[2], output[2]) - min(reference[0], output[0])) * (
        max(reference[3], output[3]) - min(reference[1], output[1])
    )
    if enclosing <= 0:
        return 0.0
    width = min(reference[2], output[2]) - max(reference[0], output[0])
    height = min(reference[3], output[3]) - max(reference[1], output[1])
    intersection = width * height if width > 0 and height > 0 else 0
    return intersection / enclosing


def relative_box(row: int, col: int, *, top: int, left: int, rowspan: int, colspan: int) -> Box:
    """The box of the cell anchored at (``top``, ``left``) with these spans, seen from the
    position (``row``, ``col``) it covers. A cell without spans gives (0, 0, 1, 1)."""
    return (left - col, top - row, left + colspan - col, top + rowspan - row)


def fscore(score: float, n_reference: int, n_output: int) -> tuple[float, float, float]:
    """(F, precision, recall) of a similarity sum.

    Precision is 1 where the output has no positions and recall 1 where the reference has
    none; F is 0 where precision and recall are both 0.
    """
    precision = score / n_output if n_output > 0 else 1.0
    recall = score / n_reference if n_reference > 0 else 1.0
    if precision + recall > 0:
        return 2 * precision * recall / (precision + recall), precision, recall
    return 0.0, precision, recall


def _shape[T](grid: Sequence[Sequence[T]]) -> tuple[int, int]:
    width = len(grid[0]) if grid else 0
    if any(len(row) != width for row in grid):
        raise ValueError("a grid must be rectangular: every row as long as the first")
    return len(grid), width


def _best_line_score(
    reference: Sequence[int], output: Sequence[int], table: Sequence[Sequence[float]]
) -> float:
    """The inner alignment: the best sum of ``table[a][b]`` over pairs of entries taken in
    order from both lines, leaving entries out at no cost."""
    previous = [0.0] * (len(output) + 1)
    for entry in reference:
        similarities = table[entry]
        current = [0.0]
        for position, other in enumerate(output):
            paired = previous[position] + similarities[other]
            best = max(paired, previous[position + 1], current[position])
            current.append(best)
        previous = current
    return previous[-1]


def _align_lines(
    rewards: Sequence[Sequence[float]], n_reference: int, n_output: int
) -> tuple[tuple[tuple[int, int], ...], float]:
    """The outer alignment of two sequences of lines, worth ``rewards[i][k]`` for pairing
    reference line ``i`` with output line ``k``: the pairs kept, and their score."""
    scores = [[0.0] * (n_output + 1) for _ in range(n_reference + 1)]
    moves = [[_PAIR] * (n_output + 1) for _ in range(n_reference + 1)]
    for i in range(1, n_reference + 1):
        moves[i][0] = _SKIP_REFERENCE
    for k in range(1, n_output + 1):
        moves[0][k] = _SKIP_OUTPUT
    for i in range(1, n_reference + 1):
        line = rewards[i - 1]
        above, here = scores[i - 1], scores[i]
        for k in range(1, n_output + 1):
            paired = above[k - 1] + line[k - 1]
            skip_reference = above[k]
            skip_output = here[k - 1]
            best = max(paired, skip_reference, skip_output)
            here[k] = best
            if paired == best:
                moves[i][k] = _PAIR
            elif skip_reference == best:
                moves[i][k] = _SKIP_REFERENCE
            else:
                moves[i][k] = _SKIP_OUTPUT
    pairs: list[tuple[int, int]] = []
    i, k = n_reference, n_output
    while i or k:
        move = moves[i][k]
        if move == _SKIP_REFERENCE:
            i -= 1
        elif move == _SKIP_OUTPUT:
            k -= 1
        else:
            i, k = i - 1, k - 1
            pairs.append((i, k))
    pairs.reverse()
    return tuple(pairs), scores[n_reference][n_output]


def _numbered[T: Hashable](grid: Sequence[Sequence[T]]) -> tuple[list[list[int]], list[T]]:
    """The grid with each distinct entry replaced by its number, and the entries by number."""
    numbers: dict[T, int] = {}
    numbered = [[numbers.setdefault(entry, len(numbers)) for entry in row] for row in grid]
    return numbered, list(numbers)


def align_grids[R: Hashable, O: Hashable](
    reference: Sequence[Sequence[R]],
    output: Sequence[Sequence[O]],
    similarity: Callable[[R, O], float],
) -> GridAlignment:
    """Align the rows and the columns of two grids (see the module docstring)."""
    n_ref_rows, n_ref_cols = _shape(reference)
    n_out_rows, n_out_cols = _shape(output)
    ref_rows, ref_values = _numbered(reference)
    out_rows, out_values = _numbered(output)
    # The similarity of every distinct pair of entries, computed once: the same pair of
    # values always has the same similarity, so this changes no value.
    table = [[similarity(value, other) for other in out_values] for value in ref_values]

    row_rewards = [
        [_best_line_score(line, other, table) for other in out_rows] for line in ref_rows
    ]
    rows, row_score = _align_lines(row_rewards, n_ref_rows, n_out_rows)

    ref_cols = [[row[col] for row in ref_rows] for col in range(n_ref_cols)]
    out_cols = [[row[col] for row in out_rows] for col in range(n_out_cols)]
    col_rewards = [
        [_best_line_score(line, other, table) for other in out_cols] for line in ref_cols
    ]
    cols, col_score = _align_lines(col_rewards, n_ref_cols, n_out_cols)

    score = 0.0
    for ref_row, out_row in rows:
        reference_line, output_line = ref_rows[ref_row], out_rows[out_row]
        for ref_col, out_col in cols:
            score += table[reference_line[ref_col]][output_line[out_col]]
    return GridAlignment(
        rows=rows, cols=cols, row_score=row_score, col_score=col_score, score=score
    )


def grits[R: Hashable, O: Hashable](
    reference: Sequence[Sequence[R]],
    output: Sequence[Sequence[O]],
    similarity: Callable[[R, O], float],
) -> GritsResult:
    """GriTS of two grids under ``similarity`` (see the module docstring)."""
    alignment = align_grids(reference, output, similarity)
    n_reference = len(reference) * (len(reference[0]) if reference else 0)
    n_output = len(output) * (len(output[0]) if output else 0)
    f, precision, recall = fscore(alignment.score, n_reference, n_output)
    # The official code passes the two counts the other way round for the bound; F does not
    # depend on their order, and the call is made the same way here all the same.
    bound, _, _ = fscore(min(alignment.row_score, alignment.col_score), n_output, n_reference)
    return GritsResult(f=f, precision=precision, recall=recall, upper_bound=bound)


def grits_con(reference: Sequence[Sequence[str]], output: Sequence[Sequence[str]]) -> GritsResult:
    """GriTS-Con: grids of cell texts."""
    return grits(reference, output, text_similarity)


def grits_top(reference: Sequence[Sequence[Box]], output: Sequence[Sequence[Box]]) -> GritsResult:
    """GriTS-Top: grids of relative cell boxes (:func:`relative_box`)."""
    return grits(reference, output, box_similarity)
