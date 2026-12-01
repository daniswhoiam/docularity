"""Tests for dealing texts per document (ADR 0024, finding 1 of ADR 0021)."""

from __future__ import annotations

import math
from collections import Counter

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from docularity.corpus.content.deal import Dealer, Decks
from docularity.rng import Rng

POOL = tuple(f"t{number}" for number in range(7))


def test_every_entry_comes_once_per_round() -> None:
    dealer = Dealer(Rng(1), POOL)
    for _ in range(5):
        assert sorted(dealer.draw() for _ in range(len(POOL))) == sorted(POOL)


@settings(max_examples=100, deadline=None)
@given(
    seed=st.integers(min_value=0, max_value=2**64 - 1),
    size=st.integers(min_value=1, max_value=30),
    draws=st.integers(min_value=0, max_value=200),
)
def test_no_entry_is_dealt_more_than_its_share(seed: int, size: int, draws: int) -> None:
    pool = tuple(range(size))
    dealer = Dealer(Rng(seed), pool)
    counts = Counter(dealer.draw() for _ in range(draws))
    assert max(counts.values(), default=0) <= math.ceil(draws / size)
    assert min(counts[entry] for entry in pool) >= draws // size


def test_the_same_stream_deals_the_same_order() -> None:
    first = Dealer(Rng(5), POOL)
    again = Dealer(Rng(5), POOL)
    assert [first.draw() for _ in range(20)] == [again.draw() for _ in range(20)]


def test_rounds_are_shuffled_differently() -> None:
    dealer = Dealer(Rng(9), tuple(range(20)))
    rounds = [tuple(dealer.draw() for _ in range(20)) for _ in range(4)]
    assert len(set(rounds)) == 4


def test_a_refused_entry_stays_for_a_later_draw() -> None:
    dealer = Dealer(Rng(3), POOL)
    refused = dealer.draw(accept=lambda entry: entry != "t0")
    assert refused != "t0"
    rest = [dealer.draw() for _ in range(len(POOL) - 1)]
    assert sorted([refused, *rest]) == sorted(POOL)


def test_when_nothing_in_the_round_is_acceptable_the_next_round_opens() -> None:
    dealer = Dealer(Rng(4), ("a", "b"))
    first = dealer.draw()
    other = "b" if first == "a" else "a"
    assert dealer.draw(accept=lambda entry: entry == first) == first
    assert dealer.draw() == other


def test_when_nothing_is_acceptable_at_all_the_next_entry_comes_anyway() -> None:
    dealer = Dealer(Rng(4), ("a", "b"))
    assert dealer.draw(accept=lambda entry: False) in ("a", "b")


def test_an_empty_pool_is_refused() -> None:
    with pytest.raises(ValueError, match="empty"):
        Dealer(Rng(1), ())


def test_decks_keep_one_dealer_per_key_and_keys_are_independent() -> None:
    decks = Decks(Rng(2))
    first = [decks.draw(("a",), POOL) for _ in range(len(POOL))]
    assert sorted(first) == sorted(POOL)
    other = Decks(Rng(2))
    other.draw(("b",), POOL)
    assert [other.draw(("a",), POOL) for _ in range(len(POOL))] == first
    assert decks.dealer(("a",), POOL) is decks.dealer(("a",), POOL)
