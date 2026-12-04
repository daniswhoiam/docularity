"""The stretch search of C2 (ADR 0028): the fast search finds what the definition says.

C2 gives partial credit to a header, footer or footnote line that the output holds only in
part: among all stretches of the body stream of at most ``2n - 1`` tokens (``n`` the line's
length), those with the lowest normalized edit distance to the line, if that distance is below
0.5. The definition is a search over every start and every length. The scorer does not run it
that way, because it is too slow on a long document whose engine dropped the footnotes; it
skips starts and lengths that cannot come below 0.5. These tests hold the scorer's search to the
definition, written out here without any shortcut.
"""

from __future__ import annotations

from collections.abc import Sequence
from fractions import Fraction

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from docularity.scoring.allocation import (
    _closest_stretches,  # pyright: ignore[reportPrivateUsage]
)

Stretch = tuple[int, int, int, list[str]]
"""Length, the run's order, the start in the run, the tokens."""


def _edit_distance(one: Sequence[str], other: Sequence[str]) -> int:
    """Levenshtein distance by the textbook recurrence, one full table per call."""
    table = [[0] * (len(other) + 1) for _ in range(len(one) + 1)]
    for i in range(len(one) + 1):
        table[i][0] = i
    for j in range(len(other) + 1):
        table[0][j] = j
    for i in range(1, len(one) + 1):
        for j in range(1, len(other) + 1):
            table[i][j] = min(
                table[i - 1][j] + 1,
                table[i][j - 1] + 1,
                table[i - 1][j - 1] + (one[i - 1] != other[j - 1]),
            )
    return table[-1][-1]


def _by_definition(
    usable: Sequence[tuple[int, Sequence[str]]], line: Sequence[str]
) -> tuple[Fraction, list[Stretch]] | None:
    """Every start and every length, in the order of the runs; no stretch is skipped."""
    lowest: Fraction | None = None
    tied: list[Stretch] = []
    for order, tokens in usable:
        for start in range(len(tokens)):
            for length in range(1, min(2 * len(line) - 1, len(tokens) - start) + 1):
                stretch = list(tokens[start : start + length])
                distance = Fraction(_edit_distance(stretch, line), max(len(stretch), len(line)))
                if lowest is None or distance < lowest:
                    lowest, tied = distance, []
                if distance == lowest:
                    tied.append((length, order, start, stretch))
    if lowest is None or lowest >= Fraction(1, 2):
        return None
    return lowest, tied


# A small alphabet, so that near copies, repeats and ties are common.
_TOKEN = st.sampled_from(["a", "b", "c", "d", "e"])
_LINE = st.lists(_TOKEN, min_size=0, max_size=7)
_RUN = st.lists(_TOKEN, min_size=0, max_size=24)


@st.composite
def _runs_holding_a_damaged_copy(draw: st.DrawFn) -> tuple[list[tuple[int, list[str]]], list[str]]:
    """Runs of which one holds the line with a few tokens changed, dropped or added."""
    line = draw(st.lists(_TOKEN, min_size=1, max_size=9))
    copy = list(line)
    for _ in range(draw(st.integers(0, 3))):
        action = draw(st.sampled_from(["change", "drop", "add"]))
        position = draw(st.integers(0, max(0, len(copy) - 1)))
        if action == "change" and copy:
            copy[position] = draw(st.sampled_from(["a", "b", "x", "y"]))
        elif action == "drop" and copy:
            del copy[position]
        elif action == "add":
            copy.insert(position, draw(st.sampled_from(["a", "x"])))
    filler = st.lists(st.sampled_from(["a", "b", "x", "y", "z"]), max_size=10)
    runs = [draw(filler) + copy + draw(filler)]
    runs.extend(draw(st.lists(filler, max_size=2)))
    order = draw(st.permutations(range(len(runs))))
    # the orders need not be consecutive: the scorer leaves runs inside table cells out
    return [(2 * index, runs[index]) for index in sorted(order)], line


@settings(max_examples=400, deadline=None)
@given(runs=st.lists(_RUN, max_size=3), line=_LINE)
def test_the_search_finds_what_the_definition_says(runs: list[list[str]], line: list[str]) -> None:
    usable = list(enumerate(runs))
    assert _closest_stretches(usable, line) == _by_definition(usable, line)


@settings(max_examples=400, deadline=None)
@given(case=_runs_holding_a_damaged_copy())
def test_the_search_finds_a_damaged_copy_as_the_definition_does(
    case: tuple[list[tuple[int, list[str]]], list[str]],
) -> None:
    usable, line = case
    assert _closest_stretches(usable, line) == _by_definition(usable, line)


_NO_TOKENS: list[str] = []


@pytest.mark.parametrize(
    ("runs", "line", "expected"),
    [
        pytest.param([], ["a", "b"], None, id="no-run"),
        pytest.param([["a", "b"]], [], None, id="empty-line"),
        pytest.param([_NO_TOKENS], ["a"], None, id="empty-run"),
        pytest.param([["x", "y", "z"]], ["a", "b"], None, id="nothing-in-common"),
        pytest.param(
            [["a", "b", "c", "d"]],
            ["a", "b", "c", "d"],
            (Fraction(0), [(4, 0, 0, ["a", "b", "c", "d"])]),
            id="exact-copy",
        ),
        pytest.param(
            # 1 of 2 tokens is exactly 0.5, which is not below the threshold
            [["a", "x"]],
            ["a", "b"],
            None,
            id="exactly-half-is-no-credit",
        ),
        pytest.param(
            [["x", "a", "b", "c", "x"]],
            ["a", "b", "c", "d"],
            (Fraction(1, 4), [(3, 0, 1, ["a", "b", "c"]), (4, 0, 1, ["a", "b", "c", "x"])]),
            id="ties-are-kept-in-order-of-start-then-length",
        ),
        pytest.param(
            [["a", "b", "c"], ["a", "b", "c"]],
            ["a", "b", "c"],
            (Fraction(0), [(3, 0, 0, ["a", "b", "c"]), (3, 1, 0, ["a", "b", "c"])]),
            id="ties-across-runs-are-kept-in-order-of-the-runs",
        ),
    ],
)
def test_fixed_cases(
    runs: list[list[str]], line: list[str], expected: tuple[Fraction, list[Stretch]] | None
) -> None:
    usable = list(enumerate(runs))
    assert _by_definition(usable, line) == expected
    assert _closest_stretches(usable, line) == expected


def test_a_long_run_far_from_the_line_is_searched_quickly() -> None:
    """A body of 20,000 tokens and a 30-token line it does not hold: the definition needs
    about a million edit distances, the search needs none."""
    run = [f"w{index % 997}" for index in range(20_000)]
    line = [f"n{index}" for index in range(30)]
    assert _closest_stretches([(0, run)], line) is None
