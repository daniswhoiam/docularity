"""Tests for the corpus pseudo-random generator.

The generator's output is part of the benchmark (a corpus is defined by its
seed), so the core sequence is pinned with known-answer vectors and must never
change without a GENERATOR_VERSION bump.
"""

from __future__ import annotations

import ast
from collections import Counter
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from docularity.rng import Rng

_MASK = (1 << 64) - 1


def _reference_splitmix64(seed: int, count: int) -> list[int]:
    """SplitMix64 written out from the published reference algorithm."""
    state = seed
    out: list[int] = []
    for _ in range(count):
        state = (state + 0x9E3779B97F4A7C15) & _MASK
        z = state
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & _MASK
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & _MASK
        out.append(z ^ (z >> 31))
    return out


def test_known_answer_vectors_for_seed_zero() -> None:
    rng = Rng(0)
    assert [rng.next_u64() for _ in range(3)] == [
        0xE220A8397B1DCDAF,
        0x6E789E6AA1B965F4,
        0x06C45D188009454F,
    ]


@given(st.integers(min_value=0, max_value=_MASK))
def test_matches_reference_algorithm(seed: int) -> None:
    rng = Rng(seed)
    assert [rng.next_u64() for _ in range(5)] == _reference_splitmix64(seed, 5)


def test_from_labels_is_pinned() -> None:
    # Pinned so that a change to the label encoding cannot slip through: it
    # would silently change every generated corpus.
    rng = Rng.from_labels("docularity-corpus", 42, "prose", 0)
    assert rng.seed == Rng.from_labels("docularity-corpus", 42, "prose", 0).seed
    assert rng.seed == 0x90FBC58BE6F1FFCD


def test_from_labels_distinguishes_types_and_boundaries() -> None:
    seeds = {
        Rng.from_labels("1").seed,
        Rng.from_labels(1).seed,
        Rng.from_labels("ab", "c").seed,
        Rng.from_labels("a", "bc").seed,
        Rng.from_labels("abc").seed,
        Rng.from_labels("a", "b", "c").seed,
        Rng.from_labels(-1).seed,
        Rng.from_labels("-1").seed,
    }
    assert len(seeds) == 8


def test_from_labels_rejects_bad_labels() -> None:
    with pytest.raises(ValueError, match="at least one label"):
        Rng.from_labels()
    with pytest.raises(TypeError, match="str or int"):
        Rng.from_labels(True)
    with pytest.raises(TypeError, match="str or int"):
        Rng.from_labels(1.5)  # pyright: ignore[reportArgumentType]


def test_seed_must_be_a_64_bit_unsigned_int() -> None:
    with pytest.raises(ValueError, match="64-bit"):
        Rng(-1)
    with pytest.raises(ValueError, match="64-bit"):
        Rng(1 << 64)
    with pytest.raises(TypeError):
        Rng(True)


def test_derive_ignores_parent_consumption() -> None:
    fresh = Rng(7)
    used = Rng(7)
    for _ in range(100):
        used.next_u64()
    assert fresh.derive("child").next_u64() == used.derive("child").next_u64()
    assert fresh.derive("child").seed != fresh.derive("other").seed
    assert fresh.derive("child").seed != Rng(8).derive("child").seed
    assert fresh.derive("a", "b").seed != fresh.derive("a").derive("b").seed
    with pytest.raises(ValueError, match="at least one label"):
        fresh.derive()


def test_below_bounds_and_errors() -> None:
    rng = Rng(1)
    assert all(rng.below(1) == 0 for _ in range(20))
    values = {rng.below(3) for _ in range(300)}
    assert values == {0, 1, 2}
    assert 0 <= rng.below(1 << 64) <= _MASK
    for bad in (0, -5, (1 << 64) + 1):
        with pytest.raises(ValueError, match="below"):
            rng.below(bad)


def test_below_is_unbiased_enough() -> None:
    rng = Rng(2)
    counts = Counter(rng.below(6) for _ in range(60_000))
    for value in range(6):
        assert 9_400 < counts[value] < 10_600


def test_below_rejection_sampling_rejects_the_biased_tail() -> None:
    # For n = 2**63 + 1 the accepted range is [0, 2**63 + 1); anything above is
    # redrawn. Find a seed whose first output falls in the rejected tail and
    # check that the result comes from the second output instead.
    n = (1 << 63) + 1
    for seed in range(1000):
        first, second = _reference_splitmix64(seed, 2)
        if first >= n and second < n:
            assert Rng(seed).below(n) == second
            return
    pytest.fail("no seed with a rejected first draw found")


def test_randint_is_inclusive() -> None:
    rng = Rng(3)
    values = {rng.randint(-2, 2) for _ in range(500)}
    assert values == {-2, -1, 0, 1, 2}
    assert rng.randint(5, 5) == 5
    with pytest.raises(ValueError, match="randint"):
        rng.randint(3, 2)


def test_random_is_in_unit_interval_with_53_bits() -> None:
    rng = Rng(4)
    samples = [rng.random() for _ in range(1000)]
    assert all(0.0 <= value < 1.0 for value in samples)
    reference = _reference_splitmix64(4, 1)[0]
    assert Rng(4).random() == (reference >> 11) / float(1 << 53)


def test_chance() -> None:
    rng = Rng(5)
    assert not any(rng.chance(0.0) for _ in range(100))
    assert all(rng.chance(1.0) for _ in range(100))
    hits = sum(rng.chance(0.25) for _ in range(20_000))
    assert 4_600 < hits < 5_400
    for bad in (-0.1, 1.1, float("nan")):
        with pytest.raises(ValueError, match="chance"):
            rng.chance(bad)


def test_chance_always_consumes_one_draw() -> None:
    a, b = Rng(6), Rng(6)
    a.chance(0.0)
    a.chance(1.0)
    b.next_u64()
    b.next_u64()
    assert a.next_u64() == b.next_u64()


def test_choice_and_errors() -> None:
    rng = Rng(7)
    assert {rng.choice("abc") for _ in range(200)} == {"a", "b", "c"}
    with pytest.raises(ValueError, match="empty"):
        rng.choice([])


def test_weighted_choice() -> None:
    rng = Rng(8)
    counts = Counter(rng.weighted_choice([("a", 1), ("b", 3)]) for _ in range(20_000))
    assert 4_500 < counts["a"] < 5_500
    assert set(counts) == {"a", "b"}
    with pytest.raises(ValueError, match="empty"):
        rng.weighted_choice([])
    for weight in (0, -1):
        with pytest.raises(ValueError, match="positive"):
            rng.weighted_choice([("a", weight)])
    with pytest.raises(ValueError, match="positive"):
        rng.weighted_choice([("a", True)])


def test_non_integer_bounds_and_weights_are_rejected() -> None:
    """Untyped callers must not get floats back from integer draws."""
    rng = Rng(8)
    for bad in (2.5, 3.0, True):
        with pytest.raises(TypeError, match="below"):
            rng.below(bad)  # pyright: ignore[reportArgumentType]
    with pytest.raises(TypeError, match="randint"):
        rng.randint(0.5, 3)  # pyright: ignore[reportArgumentType]
    for weight in (1.5, 2.0):
        with pytest.raises(ValueError, match="positive integers"):
            rng.weighted_choice([("a", weight), ("b", 1)])  # pyright: ignore[reportArgumentType]


def test_shuffled_is_a_permutation_and_leaves_input_alone() -> None:
    rng = Rng(9)
    items = list(range(20))
    shuffled = rng.shuffled(items)
    assert items == list(range(20))
    assert sorted(shuffled) == items
    assert shuffled != items
    assert rng.shuffled([]) == []


def test_shuffled_reaches_every_permutation() -> None:
    rng = Rng(10)
    seen = {tuple(rng.shuffled("abc")) for _ in range(600)}
    assert len(seen) == 6


def test_sample() -> None:
    rng = Rng(11)
    picked = rng.sample(range(10), 4)
    assert len(picked) == 4
    assert len(set(picked)) == 4
    assert all(0 <= value < 10 for value in picked)
    assert rng.sample([], 0) == []
    assert sorted(rng.sample("xyz", 3)) == ["x", "y", "z"]
    for k in (-1, 4):
        with pytest.raises(ValueError, match="sample"):
            rng.sample("abc", k)


def test_same_seed_same_stream() -> None:
    a, b = Rng(12), Rng(12)
    assert [a.randint(0, 1000) for _ in range(50)] == [b.randint(0, 1000) for _ in range(50)]


def test_generator_code_never_imports_stdlib_random() -> None:
    """The corpus must not depend on the Python version's ``random`` module."""
    root = Path(__file__).resolve().parents[1] / "src" / "docularity"
    sources = [root / "rng.py", *sorted((root / "corpus").rglob("*.py"))]
    offenders: list[str] = []
    for source in sources:
        tree = ast.parse(source.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            else:
                continue
            if any(name == "random" or name.startswith("random.") for name in names):
                offenders.append(str(source.relative_to(root)))
    assert offenders == []
