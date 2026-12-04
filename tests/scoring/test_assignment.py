"""The optimal assignment behind table alignment (SPEC 3.5), against independent references.

Two references, both written here from the definition and both in exact
rational arithmetic: enumeration of every assignment (all shapes up to 5x5),
and a dynamic program over subsets of columns (shapes up to 9x9, and tall
shapes up to 14x6). Both pick,
among the optimal assignments, the lexicographically smallest list of pairs
sorted by row, which is the rule the module documents.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Sequence
from fractions import Fraction
from functools import cache

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from docularity.scoring.assignment import max_similarity_assignment, solve_assignment

Pairs = list[tuple[int, int]]

_VALUES = st.one_of(
    st.integers(-3, 3).map(float),
    st.sampled_from([0.0, -0.0, 0.1, 0.2, 0.3, 0.5, 1.0, 1e16]),
    st.floats(-1e6, 1e6, allow_nan=False, allow_infinity=False),
)
# Mostly-tied matrices reach the tie-breaking branches that mixed values rarely do: a row
# left unused by the first phase but usable, and searches that run into fixed vertices.
_DENSE_TIES = st.integers(0, 2).map(float)


@st.composite
def _matrices(
    draw: st.DrawFn, rows: int, columns: int, values: st.SearchStrategy[float] = _VALUES
) -> list[list[float]]:
    """Matrices with many ties: small integers, rounding traps, and repeated rows."""
    matrix = [[draw(values) for _ in range(columns)] for _ in range(rows)]
    for index in range(1, rows):
        if draw(st.booleans()):
            matrix[index] = list(matrix[draw(st.integers(0, index - 1))])
    return matrix


def _exact(matrix: Sequence[Sequence[float]]) -> list[list[Fraction]]:
    return [[Fraction(value) for value in row] for row in matrix]


def _cost(matrix: Sequence[Sequence[float]], pairs: Pairs) -> Fraction:
    return _exact_cost(_exact(matrix), pairs)


def _exact_cost(exact: list[list[Fraction]], pairs: Pairs) -> Fraction:
    return sum((exact[row][column] for row, column in pairs), Fraction(0))


def _all_assignments(rows: int, columns: int) -> list[Pairs]:
    if rows <= columns:
        return [list(enumerate(chosen)) for chosen in itertools.permutations(range(columns), rows)]
    return [
        sorted((row, column) for column, row in enumerate(chosen))
        for chosen in itertools.permutations(range(rows), columns)
    ]


def _brute_force(matrix: Sequence[Sequence[float]], *, maximize: bool = False) -> Pairs:
    if not matrix or not matrix[0]:
        return []
    sign = -1 if maximize else 1
    exact = _exact(matrix)
    return min(
        _all_assignments(len(matrix), len(matrix[0])),
        key=lambda pairs: (sign * _exact_cost(exact, pairs), pairs),
    )


def _subset_dp(matrix: Sequence[Sequence[float]]) -> Pairs:
    """Minimum cost by dynamic programming over (next row, set of used columns)."""
    exact = _exact(matrix)
    rows, columns = len(exact), len(exact[0])
    wanted = min(rows, columns)

    @cache
    def best(row: int, used: int) -> Fraction | None:
        if used.bit_count() == wanted:
            return Fraction(0)
        if rows - row < wanted - used.bit_count():
            return None
        options = [best(row + 1, used)]
        for column in range(columns):
            if not used & (1 << column):
                rest = best(row + 1, used | (1 << column))
                options.append(None if rest is None else exact[row][column] + rest)
        feasible = [option for option in options if option is not None]
        return min(feasible) if feasible else None

    pairs: Pairs = []
    used = 0
    for row in range(rows):
        if used.bit_count() == wanted:
            break
        target = best(row, used)
        for column in range(columns):
            if used & (1 << column):
                continue
            rest = best(row + 1, used | (1 << column))
            if rest is not None and exact[row][column] + rest == target:
                pairs.append((row, column))
                used |= 1 << column
                break
    return pairs


def _is_assignment(pairs: Pairs, rows: int, columns: int) -> bool:
    used_rows = [row for row, _ in pairs]
    used_columns = [column for _, column in pairs]
    return (
        len(pairs) == min(rows, columns)
        and used_rows == sorted(set(used_rows))
        and len(set(used_columns)) == len(used_columns)
        and all(0 <= row < rows and 0 <= column < columns for row, column in pairs)
    )


_SHAPES = [(rows, columns) for rows in range(1, 6) for columns in range(1, 6)]


@pytest.mark.parametrize(("rows", "columns"), _SHAPES)
@settings(max_examples=60)
@given(data=st.data())
def test_matches_brute_force_on_every_shape_up_to_5x5(
    rows: int, columns: int, data: st.DataObject
) -> None:
    matrix = data.draw(_matrices(rows, columns))
    result = solve_assignment(matrix)
    assert _is_assignment(result, rows, columns)
    assert result == _brute_force(matrix)


@pytest.mark.parametrize(("rows", "columns"), _SHAPES)
@settings(max_examples=30)
@given(data=st.data())
def test_max_similarity_matches_brute_force_on_every_shape_up_to_5x5(
    rows: int, columns: int, data: st.DataObject
) -> None:
    matrix = data.draw(_matrices(rows, columns))
    result = max_similarity_assignment(matrix)
    assert _is_assignment(result, rows, columns)
    assert result == _brute_force(matrix, maximize=True)


@pytest.mark.parametrize(("rows", "columns"), _SHAPES)
@settings(max_examples=60)
@given(data=st.data())
def test_dense_ties_match_brute_force_on_every_shape_up_to_5x5(
    rows: int, columns: int, data: st.DataObject
) -> None:
    matrix = data.draw(_matrices(rows, columns, _DENSE_TIES))
    assert solve_assignment(matrix) == _brute_force(matrix)


@settings(max_examples=150)
@given(rows=st.integers(1, 14), columns=st.integers(1, 6), data=st.data())
def test_tall_matrices_with_dense_ties_match_the_subset_dynamic_program(
    rows: int, columns: int, data: st.DataObject
) -> None:
    matrix = data.draw(_matrices(rows, columns, _DENSE_TIES))
    assert solve_assignment(matrix) == _subset_dp(matrix)


@given(rows=st.integers(1, 5), columns=st.integers(1, 5), data=st.data())
def test_optimal_cost_equals_brute_force_even_when_the_choice_differs(
    rows: int, columns: int, data: st.DataObject
) -> None:
    matrix = data.draw(_matrices(rows, columns))
    exact = _exact(matrix)
    largest_optimum = max(
        _all_assignments(rows, columns),
        key=lambda pairs: (-_exact_cost(exact, pairs), pairs),
    )
    assert _cost(matrix, solve_assignment(matrix)) == _cost(matrix, largest_optimum)


@settings(max_examples=40)
@given(rows=st.integers(1, 9), columns=st.integers(1, 9), data=st.data())
def test_matches_a_subset_dynamic_program_up_to_9x9(
    rows: int, columns: int, data: st.DataObject
) -> None:
    matrix = data.draw(_matrices(rows, columns))
    assert solve_assignment(matrix) == _subset_dp(matrix)


@pytest.mark.parametrize(
    ("matrix", "expected"),
    [
        ([[4.0, 1.0, 3.0], [2.0, 0.0, 5.0], [3.0, 2.0, 2.0]], [(0, 1), (1, 0), (2, 2)]),
        ([[7.0]], [(0, 0)]),
        ([[1.0, 2.0], [2.0, 4.0]], [(0, 1), (1, 0)]),
        ([[9.0, 2.0, 7.0, 8.0], [6.0, 4.0, 3.0, 7.0], [5.0, 8.0, 1.0, 8.0], [7.0, 6.0, 9.0, 4.0]],
         [(0, 1), (1, 0), (2, 2), (3, 3)]),
        ([[3.0, 1.0, 2.0]], [(0, 1)]),
        ([[3.0], [1.0], [2.0]], [(1, 0)]),
        ([[5.0, 1.0, 9.0], [1.0, 5.0, 9.0]], [(0, 1), (1, 0)]),
        ([[5.0, 1.0], [1.0, 5.0], [0.0, 0.0]], [(0, 1), (2, 0)]),
        ([[-1.0, -5.0], [-5.0, -1.0]], [(0, 1), (1, 0)]),
    ],
)  # fmt: skip
def test_known_examples(matrix: list[list[float]], expected: Pairs) -> None:
    assert solve_assignment(matrix) == expected


@pytest.mark.parametrize(
    ("matrix", "expected"),
    [
        ([[0.0, 0.0], [0.0, 0.0]], [(0, 0), (1, 1)]),
        ([[1.0, 1.0, 1.0]], [(0, 0)]),
        ([[1.0], [1.0], [1.0]], [(0, 0)]),
        ([[0.0, 0.0, 0.0], [0.0, 0.0, 0.0]], [(0, 0), (1, 1)]),
        ([[0.0, 0.0], [0.0, 0.0], [0.0, 0.0]], [(0, 0), (1, 1)]),
        ([[2.0, 1.0, 1.0], [1.0, 1.0, 2.0]], [(0, 1), (1, 0)]),
        ([[1.0, 0.0], [0.0, 1.0], [0.0, 0.0]], [(0, 1), (1, 0)]),
        ([[1.0, 1.0], [0.0, 0.0], [0.0, 0.0]], [(1, 0), (2, 1)]),
        # Row 1 is unused when its turn comes, yet an optimum keeping (0, 0) uses it.
        ([[0.0, 0.0, 0.0], [0.0, 0.0, 1.0], [1.0, 0.0, 1.0], [1.0, 1.0, 0.0]],
         [(0, 0), (1, 1), (3, 2)]),
        # A later row's search can reach row 0; rotating there would undo (0, 0).
        ([[1.0, 1.0, 0.0], [1.0, 1.0, 0.0], [1.0, 1.0, 1.0], [0.0, 0.0, 1.0]],
         [(0, 0), (1, 2), (3, 1)]),
    ],
)  # fmt: skip
def test_ties_go_to_the_lexicographically_smallest_pairs(
    matrix: list[list[float]], expected: Pairs
) -> None:
    assert _brute_force(matrix) == expected
    assert solve_assignment(matrix) == expected


def test_max_similarity_examples() -> None:
    similarity = [[0.9, 0.1, 0.0], [0.8, 0.85, 0.0]]
    assert max_similarity_assignment(similarity) == [(0, 0), (1, 1)]
    assert max_similarity_assignment([[0.0, 1.0], [1.0, 0.0], [0.5, 0.5]]) == [(0, 1), (1, 0)]
    assert max_similarity_assignment([[0.2], [0.7], [0.7]]) == [(1, 0)]


def test_optimality_is_exact_not_up_to_rounding() -> None:
    # In floating point both assignments sum to 1e16; exactly, the second one is cheaper.
    matrix = [[1e16, 1e16], [0.5, 1.0]]
    assert 1e16 + 1.0 == 1e16 + 0.5
    assert solve_assignment(matrix) == [(0, 1), (1, 0)]
    # 0.1 + 0.2 is not 0.3, exactly or in floating point.
    assert solve_assignment([[0.1, 0.3], [0.0, 0.2]]) == [(0, 1), (1, 0)]
    assert max_similarity_assignment([[0.1, 0.3], [0.0, 0.2]]) == [(0, 0), (1, 1)]


def test_entries_far_apart_in_magnitude() -> None:
    matrix = [[1e300, 1e-300, 1.0], [5e-324, 1e300, 1.0], [1.0, 1.0, -1e300]]
    assert solve_assignment(matrix) == [(0, 1), (1, 0), (2, 2)]


@pytest.mark.parametrize("matrix", [[], [[]], [[], []], (), ((),)])
def test_empty_matrices_give_no_pairs(matrix: Sequence[Sequence[float]]) -> None:
    assert solve_assignment(matrix) == []
    assert max_similarity_assignment(matrix) == []


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
def test_non_finite_entries_are_rejected(bad: float) -> None:
    with pytest.raises(ValueError, match=r"\(1, 0\)"):
        solve_assignment([[0.0, 1.0], [bad, 2.0]])
    with pytest.raises(ValueError, match="not finite"):
        max_similarity_assignment([[bad]])


@pytest.mark.parametrize(
    "matrix",
    [[[1.0, 2.0], [3.0]], [[1.0], [2.0, 3.0]], [[], [1.0]], [[1.0], []]],
)
def test_ragged_matrices_are_rejected(matrix: list[list[float]]) -> None:
    with pytest.raises(ValueError, match="ragged"):
        solve_assignment(matrix)


@given(rows=st.integers(1, 6), columns=st.integers(1, 6), data=st.data())
def test_result_depends_on_the_values_only(rows: int, columns: int, data: st.DataObject) -> None:
    matrix = data.draw(_matrices(rows, columns))
    result = solve_assignment(matrix)
    assert solve_assignment(matrix) == result
    assert solve_assignment(tuple(tuple(row) for row in matrix)) == result
    assert solve_assignment([[value + 0.0 for value in row] for row in matrix]) == result


@given(rows=st.integers(1, 6), columns=st.integers(1, 6), data=st.data())
def test_integer_and_float_entries_are_the_same_values(
    rows: int, columns: int, data: st.DataObject
) -> None:
    integers = data.draw(
        st.lists(
            st.lists(st.integers(-4, 4), min_size=columns, max_size=columns),
            min_size=rows,
            max_size=rows,
        )
    )
    floats = [[float(value) for value in row] for row in integers]
    assert solve_assignment(integers) == solve_assignment(floats)


@given(size=st.integers(1, 6), data=st.data())
def test_shifting_a_row_or_column_keeps_the_canonical_choice(
    size: int, data: st.DataObject
) -> None:
    # Every square assignment uses each row and each column once, so adding a constant
    # to one of them shifts every assignment's cost equally and the optimum set is unchanged.
    matrix = [
        [float(value) for value in row]
        for row in data.draw(
            st.lists(
                st.lists(st.integers(-3, 3), min_size=size, max_size=size),
                min_size=size,
                max_size=size,
            )
        )
    ]
    index = data.draw(st.integers(0, size - 1))
    shift = float(data.draw(st.integers(-100, 100)))
    row_shifted = [
        [value + shift if r == index else value for value in row] for r, row in enumerate(matrix)
    ]
    column_shifted = [
        [value + shift if c == index else value for c, value in enumerate(row)] for row in matrix
    ]
    result = solve_assignment(matrix)
    assert solve_assignment(row_shifted) == result
    assert solve_assignment(column_shifted) == result


@given(rows=st.integers(1, 6), columns=st.integers(1, 6), data=st.data())
def test_transposing_keeps_the_optimal_cost(rows: int, columns: int, data: st.DataObject) -> None:
    matrix = data.draw(_matrices(rows, columns))
    transposed = [list(column) for column in zip(*matrix, strict=True)]
    flipped = [(row, column) for column, row in solve_assignment(transposed)]
    assert _cost(matrix, sorted(flipped)) == _cost(matrix, solve_assignment(matrix))


@given(rows=st.integers(1, 6), columns=st.integers(1, 6), data=st.data())
def test_max_similarity_is_min_cost_of_the_negation(
    rows: int, columns: int, data: st.DataObject
) -> None:
    matrix = data.draw(_matrices(rows, columns))
    negated = [[-value for value in row] for row in matrix]
    assert max_similarity_assignment(matrix) == solve_assignment(negated)


@pytest.mark.parametrize(("rows", "columns"), [(40, 40), (12, 60), (60, 12)])
def test_larger_matrices_give_valid_assignments_no_worse_than_the_diagonal(
    rows: int, columns: int
) -> None:
    matrix = [[float((r * 7919 + c * 104729) % 23) for c in range(columns)] for r in range(rows)]
    result = solve_assignment(matrix)
    assert _is_assignment(result, rows, columns)
    diagonal = [(index, index) for index in range(min(rows, columns))]
    assert _cost(matrix, result) <= _cost(matrix, diagonal)
    assert solve_assignment(matrix) == result
