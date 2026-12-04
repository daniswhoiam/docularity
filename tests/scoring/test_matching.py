"""Maximum matching with capacities: checked against exhaustive search."""

from __future__ import annotations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from docularity.scoring.matching import best_placement, max_matching


def brute_force(options: list[list[int]], capacity: list[int]) -> int:
    """The best placement found by trying every choice for every item."""

    def best(item: int, left: tuple[int, ...]) -> int:
        if item == len(options):
            return 0
        result = best(item + 1, left)  # leave the item out
        for kind in set(options[item]):
            if left[kind] > 0:
                remaining = (*left[:kind], left[kind] - 1, *left[kind + 1 :])
                result = max(result, 1 + best(item + 1, remaining))
        return result

    return best(0, tuple(capacity))


def test_nothing_to_place() -> None:
    assert max_matching([], []) == 0
    assert max_matching([], [3]) == 0
    assert max_matching([[], []], [1]) == 0


def test_every_item_placed_when_there_is_room() -> None:
    assert max_matching([[0], [0], [1]], [2, 1]) == 3


def test_capacity_limits_the_number_placed() -> None:
    assert max_matching([[0], [0], [0]], [2]) == 2
    assert max_matching([[0], [0]], [0]) == 0


def test_an_earlier_item_moves_to_make_room() -> None:
    """Item 0 takes kind 0 first; item 1 can only use kind 0, so item 0 must move on."""
    assert max_matching([[0, 1], [0]], [1, 1]) == 2


def test_a_chain_of_items_moves() -> None:
    assert max_matching([[0, 1], [1, 2], [0]], [1, 1, 1]) == 3
    assert max_matching([[0, 1], [1, 2], [2, 3], [0]], [1, 1, 1, 1]) == 4


def test_no_room_even_after_moving() -> None:
    assert max_matching([[0, 1], [0, 1], [0, 1]], [1, 1]) == 2


def test_repeated_options_count_once() -> None:
    assert max_matching([[0, 0, 0]], [1]) == 1


def test_many_items_for_one_kind_stay_fast() -> None:
    assert max_matching([[0]] * 20_000, [3]) == 3
    assert max_matching([[0, 1]] * 20_000, [3, 4]) == 7


def test_bad_input_is_refused() -> None:
    with pytest.raises(ValueError, match="unknown kind"):
        max_matching([[1]], [1])
    with pytest.raises(ValueError, match="unknown kind"):
        max_matching([[-1]], [1])
    with pytest.raises(ValueError, match="negative"):
        max_matching([[0]], [-1])


@st.composite
def problems(draw: st.DrawFn) -> tuple[list[list[int]], list[int]]:
    n_kinds = draw(st.integers(1, 4))
    capacity = draw(st.lists(st.integers(0, 2), min_size=n_kinds, max_size=n_kinds))
    options = draw(
        st.lists(st.lists(st.integers(0, n_kinds - 1), max_size=3), max_size=7),
    )
    return options, capacity


@settings(max_examples=500, deadline=None)
@given(problems())
def test_agrees_with_exhaustive_search(problem: tuple[list[list[int]], list[int]]) -> None:
    options, capacity = problem
    assert max_matching(options, capacity) == brute_force(options, capacity)


@settings(max_examples=200, deadline=None)
@given(problems(), st.randoms(use_true_random=False))
def test_the_order_of_items_does_not_matter(
    problem: tuple[list[list[int]], list[int]], random: object
) -> None:
    import random as random_module

    assert isinstance(random, random_module.Random)
    options, capacity = problem
    shuffled = list(options)
    random.shuffle(shuffled)
    assert max_matching(shuffled, capacity) == max_matching(options, capacity)


# ---------------------------------------------------------------------------
# The weighted placement
# ---------------------------------------------------------------------------


def best_total(options: list[list[tuple[int, int]]], capacity: list[int]) -> int:
    """The largest total profit, found by trying every choice for every item."""

    def best(item: int, left: tuple[int, ...]) -> int:
        if item == len(options):
            return 0
        result = best(item + 1, left)
        for kind, profit in options[item]:
            if left[kind] > 0:
                remaining = (*left[:kind], left[kind] - 1, *left[kind + 1 :])
                result = max(result, profit + best(item + 1, remaining))
        return result

    return best(0, tuple(capacity))


def total(options: list[list[tuple[int, int]]], placed: list[int]) -> int:
    return sum(
        max(profit for option, profit in kinds if option == kind)
        for kinds, kind in zip(options, placed, strict=True)
        if kind >= 0
    )


@st.composite
def weighted(draw: st.DrawFn) -> tuple[list[list[tuple[int, int]]], list[int]]:
    n_kinds = draw(st.integers(1, 4))
    capacity = draw(st.lists(st.integers(0, 2), min_size=n_kinds, max_size=n_kinds))
    options = draw(
        st.lists(
            st.lists(st.tuples(st.integers(0, n_kinds - 1), st.integers(1, 9)), max_size=3),
            max_size=7,
        )
    )
    return options, capacity


@settings(max_examples=1500, deadline=None)
@given(weighted())
def test_the_placement_is_the_most_profitable(
    problem: tuple[list[list[tuple[int, int]]], list[int]],
) -> None:
    options, capacity = problem
    placed = best_placement(options, capacity)
    assert len(placed) == len(options)
    for kind, kinds in zip(placed, options, strict=True):
        assert kind == -1 or kind in {option for option, _ in kinds}
    for kind, amount in enumerate(capacity):
        assert placed.count(kind) <= amount
    assert total(options, placed) == best_total(options, capacity)


def test_an_earlier_item_keeps_its_kind_unless_moving_it_gains() -> None:
    """Two words that each spell "00" (keeping more) or "0": the first keeps "00"."""
    options = [[(0, 11), (1, 10)], [(0, 11), (1, 10)]]
    assert best_placement(options, [1, 1]) == [0, 1]


def test_priorities_by_profit_size() -> None:
    """A large profit (a word with text of its own) wins the last place."""
    assert best_placement([[(0, 5)], [(0, 100)]], [1]) == [-1, 0]


def test_placement_refuses_bad_input() -> None:
    with pytest.raises(ValueError, match="unknown kind"):
        best_placement([[(1, 1)]], [1])
    with pytest.raises(ValueError, match="positive"):
        best_placement([[(0, 0)]], [1])
    with pytest.raises(ValueError, match="negative"):
        best_placement([[(0, 1)]], [-1])


def test_many_items_on_one_kind_stay_fast() -> None:
    import time

    started = time.process_time()
    placed = best_placement([[(0, 3), (1, 2)]] * 20_000, [3, 4])
    assert time.process_time() - started < 10.0
    assert placed.count(0) == 3
    assert placed.count(1) == 4
