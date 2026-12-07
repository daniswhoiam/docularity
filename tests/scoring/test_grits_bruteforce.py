"""The GriTS alignment against a brute-force search (S1.5 WP4; ADR 0040, "Validation").

This needs none of the official code. For small random grids it enumerates every alignment
there is (every pair of equally long increasing index sequences) and checks the engine
against the objective the official code's factored dynamic programme optimizes.

What it checks:

1. **Each level finds its optimum.** The inner score of a row pair is the best sum over
   every alignment of the two rows' entries; the outer score of the rows is the best sum of
   those inner scores over every alignment of the rows. The engine's row score must equal
   that optimum, and its column score the same optimum for the columns.
2. **The traceback agrees with the scores.** The row pairs the engine returns are a valid
   alignment (increasing in both grids) and their inner scores add up to the optimum; the
   same for the columns.
3. **The bounds hold.** The final score, summed over the chosen rows crossed with the chosen
   columns, is at most the true optimum of aligning rows and columns jointly (found by brute
   force too), and that optimum is at most the smaller of the row and the column score: the
   lower bound and the upper bound of the paper's section 3.5.

What it cannot check:

* **Which of several optimal alignments is chosen.** Any tie-breaking passes (1) to (3);
  the official order is held by the hand-derived tie tests in ``test_grits_engine.py`` and
  by the official values of WP1.
* **That the objective is the official one.** It is the objective of the paper and of the
  code as read; an engine that optimized something else consistently in both places would
  pass only if the brute force made the same mistake, which shares no code with it.
* **The exact float value.** Sums over different orders of the same terms are compared
  within 1e-9; exact agreement is for the official values.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from itertools import combinations, pairwise

from hypothesis import given, settings
from hypothesis import strategies as st

from docularity.scoring.grits import Box, align_grids, box_similarity, text_similarity

EPSILON = 1e-9
TEXTS = ("", "a", "b", "ab", "ba", "abc", "ca")


def _matchings(n: int, m: int) -> Iterator[tuple[tuple[int, int], ...]]:
    """Every alignment of n with m elements: equally long increasing index sequences."""
    for size in range(min(n, m) + 1):
        for first in combinations(range(n), size):
            for second in combinations(range(m), size):
                yield tuple(zip(first, second, strict=True))


def _best[T](
    reference: Sequence[T], output: Sequence[T], similarity: Callable[[T, T], float]
) -> float:
    return max(
        sum((similarity(reference[a], output[b]) for a, b in pairs), 0.0)
        for pairs in _matchings(len(reference), len(output))
    )


def _increasing(pairs: Sequence[tuple[int, int]]) -> bool:
    return all(a[0] < b[0] and a[1] < b[1] for a, b in pairwise(pairs))


def _columns[T](grid: Sequence[Sequence[T]]) -> list[list[T]]:
    width = len(grid[0]) if grid else 0
    return [[row[col] for row in grid] for col in range(width)]


def _check[T](
    reference: Sequence[Sequence[T]],
    output: Sequence[Sequence[T]],
    similarity: Callable[[T, T], float],
) -> None:
    alignment = align_grids(reference, output, similarity)
    ref_cols, out_cols = _columns(reference), _columns(output)

    def inner_rows(i: int, k: int) -> float:
        return _best(reference[i], output[k], similarity)

    def inner_cols(j: int, q: int) -> float:
        return _best(ref_cols[j], out_cols[q], similarity)

    row_optimum = max(
        sum((inner_rows(i, k) for i, k in pairs), 0.0)
        for pairs in _matchings(len(reference), len(output))
    )
    col_optimum = max(
        sum((inner_cols(j, q) for j, q in pairs), 0.0)
        for pairs in _matchings(len(ref_cols), len(out_cols))
    )
    # (1) each level reaches its optimum
    assert abs(alignment.row_score - row_optimum) < EPSILON
    assert abs(alignment.col_score - col_optimum) < EPSILON
    # (2) the traceback is a valid alignment that attains it
    assert _increasing(alignment.rows)
    assert _increasing(alignment.cols)
    assert abs(sum((inner_rows(i, k) for i, k in alignment.rows), 0.0) - row_optimum) < EPSILON
    assert abs(sum((inner_cols(j, q) for j, q in alignment.cols), 0.0) - col_optimum) < EPSILON
    # (3) the final score is the sum over the chosen substructure, and the bounds hold
    chosen = sum(
        similarity(reference[i][j], output[k][q])
        for i, k in alignment.rows
        for j, q in alignment.cols
    )
    assert abs(alignment.score - chosen) < EPSILON
    joint = max(
        sum(similarity(reference[i][j], output[k][q]) for i, k in rows for j, q in cols)
        for rows in _matchings(len(reference), len(output))
        for cols in _matchings(len(ref_cols), len(out_cols))
    )
    assert alignment.score <= joint + EPSILON
    assert joint <= min(alignment.row_score, alignment.col_score) + EPSILON


def _grids[T](entries: st.SearchStrategy[T]) -> st.SearchStrategy[list[list[T]]]:
    @st.composite
    def build(draw: st.DrawFn) -> list[list[T]]:
        rows = draw(st.integers(min_value=0, max_value=3))
        cols = draw(st.integers(min_value=0, max_value=3))
        return [[draw(entries) for _ in range(cols)] for _ in range(rows)]

    return build()


_BOXES: st.SearchStrategy[Box] = st.tuples(
    st.integers(-2, 0), st.integers(-2, 0), st.integers(1, 3), st.integers(1, 3)
)


@settings(max_examples=300, deadline=None)
@given(_grids(st.sampled_from(TEXTS)), _grids(st.sampled_from(TEXTS)))
def test_the_text_alignment_is_optimal_at_both_levels(
    reference: list[list[str]], output: list[list[str]]
) -> None:
    _check(reference, output, text_similarity)


@settings(max_examples=300, deadline=None)
@given(_grids(_BOXES), _grids(_BOXES))
def test_the_box_alignment_is_optimal_at_both_levels(
    reference: list[list[Box]], output: list[list[Box]]
) -> None:
    _check(reference, output, box_similarity)


def test_the_factored_score_can_fall_short_of_the_joint_optimum() -> None:
    # The brute force is not vacuous: the first tie test of test_grits_engine.py is a case
    # where the factored alignment sums 0 while aligning rows and columns jointly reaches 1.
    reference, output = [["a", "x"], ["y", "a"]], [["a", "z"]]
    alignment = align_grids(reference, output, text_similarity)
    joint = max(
        sum(text_similarity(reference[i][j], output[k][q]) for i, k in rows for j, q in cols)
        for rows in _matchings(2, 1)
        for cols in _matchings(2, 2)
    )
    assert (alignment.score, joint) == (0.0, 1.0)
