"""Paired bootstrap confidence intervals over trees (SPEC 3.5, 3.9; decision D4).

Known answers were computed once with the straightforward reference below (explicit loops over
the same ``Rng`` draws, exact rational means) and are pinned as literals, so a change to the index
stream, the statistic or the percentile positions cannot slip through unnoticed: any such change
must bump ``BOOTSTRAP_VERSION``.
"""

from __future__ import annotations

import ast
import math
import os
import subprocess
import sys
from collections.abc import Sequence
from fractions import Fraction
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from docularity.rng import Rng
from docularity.scoring import bootstrap
from docularity.scoring.bootstrap import (
    BOOTSTRAP_RESAMPLES,
    BOOTSTRAP_SEED,
    BOOTSTRAP_VERSION,
    CONFIDENCE,
    Interval,
    PairedDifference,
    mean_interval,
    paired_difference,
    percentile_interval,
    resample_indexes,
    resampled_means,
    resampled_tree_means,
    tree_members,
)

_MODULE_PATH = Path(bootstrap.__file__).resolve()
_SRC_ROOT = _MODULE_PATH.parents[2]


def _reference_draws(n: int) -> list[list[int]]:
    """The index stream written out: ``n`` draws per resample, resample after resample."""
    rng = Rng.from_labels("docularity-bootstrap", BOOTSTRAP_SEED, n)
    return [[rng.below(n) for _ in range(n)] for _ in range(BOOTSTRAP_RESAMPLES)]


def _exact_means(values: Sequence[float], draws: list[list[int]]) -> list[Fraction]:
    n = len(values)
    return [sum((Fraction(values[i]) for i in drawn), Fraction(0)) / n for drawn in draws]


def _reference_interval(statistics: Sequence[float]) -> tuple[float, float]:
    """The 2.5th and 97.5th percentile as positions 250 and 9749 of 10,000 sorted values."""
    ordered = sorted(statistics)
    return ordered[250], ordered[9749]


# -- constants --------------------------------------------------------------------------------


def test_constants_are_the_spec_values() -> None:
    assert BOOTSTRAP_RESAMPLES == 10_000
    assert BOOTSTRAP_SEED == 20260101
    assert CONFIDENCE == 0.95
    assert BOOTSTRAP_VERSION == "2"  # 2: trees are the unit (decision D4)


def test_the_module_uses_the_project_generator_only() -> None:
    """The stdlib ``random`` module and numpy streams may change between versions (ADR 0001)."""
    tree = ast.parse(_MODULE_PATH.read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.add((node.module or "").split(".")[0])
    assert imported.isdisjoint({"random", "numpy", "scipy", "secrets"})


# -- the index stream -------------------------------------------------------------------------


def test_index_stream_is_pinned() -> None:
    assert resample_indexes(5)[:3] == ((0, 1, 3, 2, 0), (3, 4, 2, 4, 0), (3, 4, 1, 0, 1))
    assert resample_indexes(1)[:2] == ((0,), (0,))


@pytest.mark.parametrize("n", [1, 2, 5, 13])
def test_index_stream_is_the_reference_draws(n: int) -> None:
    expected = tuple(tuple(drawn) for drawn in _reference_draws(n))
    assert resample_indexes(n) == expected


@given(st.integers(min_value=1, max_value=40), st.integers(min_value=1, max_value=30))
def test_every_resample_draws_n_positions_from_range_n(n: int, resamples: int) -> None:
    indexes = resample_indexes(n, resamples=resamples)
    assert len(indexes) == resamples
    assert all(len(drawn) == n for drawn in indexes)
    assert all(0 <= index < n for drawn in indexes for index in drawn)


def test_the_stream_depends_on_seed_and_n_only() -> None:
    # The number of resamples is not part of the stream: fewer resamples are a prefix.
    assert resample_indexes(7, resamples=25) == resample_indexes(7)[:25]
    assert resample_indexes(7, seed=BOOTSTRAP_SEED + 1)[:25] != resample_indexes(7)[:25]
    assert resample_indexes(6)[0] != resample_indexes(7)[0][:6]


def test_indexes_are_generated_once_per_n_resamples_and_seed() -> None:
    first = resample_indexes(9)
    assert resample_indexes(9) is first
    assert resample_indexes(9, resamples=BOOTSTRAP_RESAMPLES, seed=BOOTSTRAP_SEED) is first


def test_cache_lookalikes_are_refused_whatever_was_computed_before() -> None:
    # 2.0 == 2 and True == 1 as dictionary keys: without a type check, a cached result for the
    # int would make the float or bool succeed, and only after the int had been used.
    resample_indexes(2)
    resample_indexes(1)
    with pytest.raises(TypeError, match="n must be an int"):
        resample_indexes(2.0)  # pyright: ignore[reportArgumentType]
    with pytest.raises(TypeError, match="n must be an int"):
        resample_indexes(True)
    with pytest.raises(TypeError, match="resamples must be an int"):
        resample_indexes(2, resamples=True)
    with pytest.raises(TypeError, match="seed must be an int"):
        resample_indexes(2, seed=float(BOOTSTRAP_SEED))  # pyright: ignore[reportArgumentType]


@pytest.mark.parametrize(("n", "resamples"), [(0, 10), (-3, 10), (4, 0), (4, -1)])
def test_resample_indexes_rejects_empty_shapes(n: int, resamples: int) -> None:
    with pytest.raises(ValueError, match="at least 1"):
        resample_indexes(n, resamples=resamples)


# -- resample means ---------------------------------------------------------------------------


def test_resample_means_do_not_depend_on_summation_order() -> None:
    # Left to right, 0.1 + 0.2 + 0.7 and 0.7 + 0.2 + 0.1 give different floats; fsum does not.
    assert (0.1 + 0.2) + 0.7 != (0.7 + 0.2) + 0.1
    means = resampled_means((0.1, 0.2, 0.7), [(0, 1, 2), (2, 1, 0), (1, 2, 0)])
    assert means == [1.0 / 3, 1.0 / 3, 1.0 / 3]


def test_resample_means_are_exactly_rounded_sums() -> None:
    # Cancelling magnitudes defeat a running sum, compensated or not (the builtin ``sum`` gives
    # 0.0 here, and its float algorithm is build-dependent); fsum returns the exact 1e-100.
    values = (1e100, 1.0, -1e100, 1e-100, 1e50, -1.0, -1e50)
    forward = tuple(range(7))
    assert resampled_means(values, [forward, forward[::-1]]) == [1e-100 / 7, 1e-100 / 7]


def test_resample_means_pick_the_drawn_documents() -> None:
    assert resampled_means((0.0, 0.5, 1.0), [(2, 2, 2), (0, 0, 1), (1, 2, 0)]) == [1.0, 1 / 6, 0.5]


@pytest.mark.parametrize(
    ("values", "indexes", "message"),
    [
        ((), [()], "at least one value"),
        ((0.5, 0.5), [(0, 1), (0,)], "2 positions"),
        ((0.5, math.nan), [(0, 1)], "finite"),
        ((0.5, math.inf), [(0, 1)], "finite"),
    ],
)
def test_resample_means_reject_bad_input(
    values: tuple[float, ...], indexes: list[tuple[int, ...]], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        resampled_means(values, indexes)


# -- the percentile definition ----------------------------------------------------------------


def test_ten_thousand_samples_give_positions_250_and_9749() -> None:
    samples = Rng(3).shuffled([float(value) for value in range(10_000)])
    assert percentile_interval(samples) == Interval(low=250.0, high=9749.0)


@pytest.mark.parametrize(
    ("count", "confidence", "positions"),
    [
        (1, 0.95, (0, 0)),  # floor(0.025) = 0, ceil(0.975) - 1 = 0
        (20, 0.95, (0, 19)),  # floor(0.5) = 0, ceil(19.5) - 1 = 19
        (40, 0.95, (1, 38)),  # floor(1) = 1, ceil(39) - 1 = 38
        (4, 0.5, (1, 2)),  # floor(1) = 1, ceil(3) - 1 = 2
        (3, 0.5, (0, 2)),  # floor(0.75) = 0, ceil(2.25) - 1 = 2
        (40, 0.9, (2, 37)),  # floor(2) = 2, ceil(38) - 1 = 37
        (1000, 0.9, (50, 949)),
        (10_000, 0.99, (50, 9949)),
    ],
)
def test_percentile_positions(count: int, confidence: float, positions: tuple[int, int]) -> None:
    samples = [float(value) for value in reversed(range(count))]
    low, high = positions
    assert percentile_interval(samples, confidence) == Interval(low=float(low), high=float(high))


def test_percentile_positions_are_computed_in_exact_arithmetic() -> None:
    # In binary floating point 40 * (1 - 0.9) / 2 is 1.9999999999999996, which would move the
    # lower bound down by one sample. The confidence is read as the decimal it prints as.
    assert math.floor(40 * (1 - 0.9) / 2) == 1
    samples = [float(value) for value in range(40)]
    assert percentile_interval(samples, 0.9) == Interval(low=2.0, high=37.0)


def test_percentile_interval_sorts_a_copy() -> None:
    samples = [3.0, 1.0, 2.0]
    assert percentile_interval(samples, 0.5) == Interval(low=1.0, high=3.0)
    assert samples == [3.0, 1.0, 2.0]


@pytest.mark.parametrize("confidence", [0.0, 1.0, -0.5, 1.5, math.nan, math.inf])
def test_percentile_interval_needs_a_confidence_strictly_between_0_and_1(
    confidence: float,
) -> None:
    with pytest.raises(ValueError, match="confidence"):
        percentile_interval([1.0, 2.0], confidence)


@pytest.mark.parametrize(
    ("samples", "message"), [([], "at least one value"), ([1.0, math.nan], "finite")]
)
def test_percentile_interval_rejects_bad_samples(samples: list[float], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        percentile_interval(samples)


# -- known answers ----------------------------------------------------------------------------


def test_mean_interval_known_answer() -> None:
    values = (0.0, 0.25, 0.5, 1.0)
    # Quarters averaged over four documents are exact in binary, so the exact reference applies.
    reference = _reference_interval(
        [float(mean) for mean in _exact_means(values, _reference_draws(4))]
    )
    assert reference == (0.125, 0.8125)
    assert mean_interval(values) == Interval(low=0.125, high=0.8125)


def test_paired_difference_known_answer() -> None:
    a = (1.0, 0.5, 0.75, 0.0)
    b = (0.5, 0.5, 0.25, 0.25)
    draws = _reference_draws(4)
    statistics = [
        float(mean_a - mean_b)
        for mean_a, mean_b in zip(_exact_means(a, draws), _exact_means(b, draws), strict=True)
    ]
    assert _reference_interval(statistics) == (-0.125, 0.5)
    assert paired_difference(a, b) == PairedDifference(
        mean=0.1875, interval=Interval(low=-0.125, high=0.5)
    )


def test_known_answer_with_inexact_means() -> None:
    values = (0.1, 0.2, 0.7)
    statistics = [math.fsum(values[i] for i in drawn) / 3 for drawn in _reference_draws(3)]
    expected = Interval(
        low=float.fromhex("0x1.999999999999bp-4"), high=float.fromhex("0x1.6666666666665p-1")
    )
    assert _reference_interval(statistics) == (expected.low, expected.high)
    interval = mean_interval(values)
    assert interval == expected
    # The resample of three copies of 0.1 averages to a float just above 0.1: a bound can sit an
    # ulp outside [min, max] of the values (see the bounds property below for what does hold).
    assert interval.low > min(values)


# -- behaviour on constructed series ----------------------------------------------------------


@pytest.mark.parametrize("constant", [0.0, 0.375, 1.0])
def test_a_constant_series_gives_a_zero_width_interval_at_the_constant(constant: float) -> None:
    assert mean_interval([constant] * 12) == Interval(low=constant, high=constant)


def test_a_constant_series_is_zero_width_even_where_its_mean_is_inexact() -> None:
    interval = mean_interval([0.1] * 3)
    assert interval.low == interval.high == math.fsum([0.1] * 3) / 3


def test_the_observed_difference_is_the_difference_of_the_two_means() -> None:
    # fsum(a) / n - fsum(b) / n, not the mean of per-document differences: here the two means are
    # the same float (0.325), while fsum of the differences (0.05 and -0.05 as rounded) is not 0.
    a, b = [0.5, 0.15], [0.45, 0.2]
    assert math.fsum(x - y for x, y in zip(a, b, strict=True)) / 2 != 0.0
    assert paired_difference(a, b).mean == 0.0


def test_identical_series_differ_by_exactly_zero() -> None:
    values = [((i * 7) % 11) / 11 for i in range(23)]
    assert paired_difference(values, list(values)) == PairedDifference(
        mean=0.0, interval=Interval(low=0.0, high=0.0)
    )


def test_pairing_removes_the_variation_both_series_share() -> None:
    b = tuple(((i * 7) % 16) / 16 * 0.875 for i in range(16))
    a = tuple(value + 0.125 for value in b)
    paired = paired_difference(a, b)
    assert paired == PairedDifference(mean=0.125, interval=Interval(low=0.125, high=0.125))

    # Each series on its own varies widely ...
    own = mean_interval(a)
    assert own.high - own.low > 0.2
    # ... and resampling the two series with independent draws (an unpaired bootstrap) does not
    # cancel that variation.
    means_a = resampled_means(a, resample_indexes(16))
    means_b = resampled_means(b, resample_indexes(16, seed=BOOTSTRAP_SEED + 1))
    unpaired = percentile_interval([x - y for x, y in zip(means_a, means_b, strict=True)])
    assert unpaired.high - unpaired.low > 0.2
    assert unpaired.low < 0.125 < unpaired.high


def test_one_document_gives_a_degenerate_interval() -> None:
    assert mean_interval([0.3]) == Interval(low=0.3, high=0.3)
    assert paired_difference([0.75], [0.25]) == PairedDifference(
        mean=0.5, interval=Interval(low=0.5, high=0.5)
    )


def test_permuting_documents_consistently_keeps_the_mean_but_not_the_exact_interval() -> None:
    a = tuple(((i * 7) % 16) / 16 for i in range(16))
    b = tuple(((i * 5 + 3) % 16) / 16 for i in range(16))
    original = paired_difference(a, b)
    assert original == PairedDifference(mean=0.0, interval=Interval(low=-0.203125, high=0.2109375))
    # The index stream is fixed for n = 16, so the same draws now land on other documents: a
    # different Monte Carlo realisation of the same bootstrap distribution.
    permuted = paired_difference(a[::-1], b[::-1])
    assert permuted == PairedDifference(mean=0.0, interval=Interval(low=-0.1953125, high=0.2109375))
    # Permuting one series only breaks the pairing: a different, wider distribution.
    unpaired = paired_difference(a[::-1], b)
    assert unpaired == PairedDifference(mean=0.0, interval=Interval(low=-0.234375, high=0.234375))


def test_results_do_not_depend_on_what_was_computed_before() -> None:
    values = [((i * 13) % 29) / 29 for i in range(17)]
    first = mean_interval(values)
    mean_interval([((i * 3) % 7) / 7 for i in range(17)])
    mean_interval([0.5, 0.25])
    paired_difference(values[::-1], values)
    assert mean_interval(values) == first


_FRESH_PROCESS = """
import sys
from docularity.scoring.bootstrap import mean_interval, paired_difference
order, a, b = sys.argv[1], sys.argv[2], sys.argv[3]
a = [float.fromhex(value) for value in a.split(",")]
b = [float.fromhex(value) for value in b.split(",")]
if order == "others-first":
    mean_interval([0.5, 0.25, 1.0])
    mean_interval([value / 2 for value in a])
    paired_difference(b[:7], a[:7])
interval = mean_interval(a)
difference = paired_difference(a, b)
numbers = (
    interval.low, interval.high, difference.mean, difference.interval.low, difference.interval.high
)
print(" ".join(number.hex() for number in numbers))
"""


def test_results_are_identical_across_processes_hash_seeds_and_call_order(
    tmp_path: Path,
) -> None:
    a = [((i * 37) % 23) / 23 for i in range(30)]
    b = [((i * 11) % 17) / 17 for i in range(30)]
    interval = mean_interval(a)
    difference = paired_difference(a, b)
    in_process = " ".join(
        number.hex()
        for number in (
            interval.low,
            interval.high,
            difference.mean,
            difference.interval.low,
            difference.interval.high,
        )
    )
    outputs: set[str] = set()
    for order, hash_seed in (("fresh", "0"), ("fresh", "4242"), ("others-first", "17")):
        completed = subprocess.run(
            [
                sys.executable,
                "-c",
                _FRESH_PROCESS,
                order,
                ",".join(value.hex() for value in a),
                ",".join(value.hex() for value in b),
            ],
            capture_output=True,
            text=True,
            check=True,
            cwd=tmp_path,
            env={**os.environ, "PYTHONHASHSEED": hash_seed, "PYTHONPATH": str(_SRC_ROOT)},
            timeout=120,
        )
        outputs.add(completed.stdout.strip())
    assert outputs == {in_process}


# -- input validation -------------------------------------------------------------------------


def test_no_documents_is_an_error_for_the_caller_to_handle() -> None:
    with pytest.raises(ValueError, match="at least one value"):
        mean_interval([])
    with pytest.raises(ValueError, match="at least one value"):
        paired_difference([], [])


def test_paired_series_must_have_the_same_length() -> None:
    with pytest.raises(ValueError, match="same documents"):
        paired_difference([0.5, 0.5], [0.5])


def test_non_finite_document_scores_are_refused() -> None:
    with pytest.raises(ValueError, match="finite"):
        mean_interval([0.5, math.nan])
    with pytest.raises(ValueError, match="finite"):
        paired_difference([0.5, 0.5], [0.5, math.inf])


def test_interval_model_is_frozen_ordered_and_finite() -> None:
    interval = Interval(low=0.25, high=0.75)
    with pytest.raises(ValidationError):
        interval.low = 0.5
    with pytest.raises(ValidationError, match="low"):
        Interval(low=0.75, high=0.25)
    with pytest.raises(ValidationError):
        Interval(low=0.0, high=math.inf)
    with pytest.raises(ValidationError):
        Interval.model_validate({"low": 0.0, "high": 1.0, "width": 1.0})


# -- properties -------------------------------------------------------------------------------

_SCORES = st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False)
_SERIES = st.lists(_SCORES, min_size=1, max_size=10)


@st.composite
def _paired_series(draw: st.DrawFn) -> tuple[list[float], list[float]]:
    pairs = draw(st.lists(st.tuples(_SCORES, _SCORES), min_size=1, max_size=10))
    return [a for a, _ in pairs], [b for _, b in pairs]


@given(_SERIES)
def test_interval_bounds_are_ordered_and_bounded_by_the_values(values: list[float]) -> None:
    """``low <= high``, and both lie within the extreme possible resample means.

    The bound is not ``[min, max]`` itself: a resample mean is a rounded sum divided with rounding,
    so a resample of copies of the minimum can average to a float just below or above it (see the
    inexact known answer). Both roundings are monotone, so every resample mean lies between the
    means of ``n`` copies of the minimum and of the maximum, computed the same way.
    """
    n = len(values)
    interval = mean_interval(values)
    assert interval.low <= interval.high
    assert math.fsum([min(values)] * n) / n <= interval.low
    assert interval.high <= math.fsum([max(values)] * n) / n


@given(st.lists(_SCORES, min_size=1, max_size=8))
def test_interval_contains_the_mean_of_symmetric_data(half: list[float]) -> None:
    values = half + [1.0 - value for value in half]
    interval = mean_interval(values)
    mean = math.fsum(values) / len(values)
    assert interval.low <= mean <= interval.high


_SIXTY_FOURTHS = st.integers(min_value=0, max_value=64).map(lambda k: k / 64)


@given(
    st.sampled_from([1, 2, 4, 8, 16]).flatmap(
        lambda n: st.lists(_SIXTY_FOURTHS, min_size=n, max_size=n)
    ),
    st.integers(min_value=-64, max_value=64).map(lambda k: k / 64),
)
def test_shifting_every_value_shifts_the_interval(values: list[float], shift: float) -> None:
    """Exact here because every sum of sixty-fourths and every division by a power of two is exact.

    For other values and document counts the shift holds only up to rounding of the means.
    """
    original = mean_interval(values)
    shifted = mean_interval([value + shift for value in values])
    assert shifted == Interval(low=original.low + shift, high=original.high + shift)


@given(_paired_series())
def test_swapping_the_engines_negates_the_difference(pair: tuple[list[float], list[float]]) -> None:
    """Exact: ``x - y == -(y - x)`` in IEEE arithmetic, and the two percentile positions are
    mirror images (``floor(B * alpha / 2) + ceil(B * (1 - alpha / 2)) - 1 == B - 1``)."""
    a, b = pair
    forward = paired_difference(a, b)
    backward = paired_difference(b, a)
    assert backward.mean == -forward.mean
    assert backward.interval == Interval(low=-forward.interval.high, high=-forward.interval.low)
    assert forward.interval.low <= forward.interval.high


@given(_SERIES)
def test_the_difference_to_an_all_zero_engine_is_the_mean_interval(values: list[float]) -> None:
    difference = paired_difference(values, [0.0] * len(values))
    assert difference.interval == mean_interval(values)
    assert difference.mean == math.fsum(values) / len(values)


@st.composite
def _permuted_pair(draw: st.DrawFn) -> tuple[list[float], list[float], list[int]]:
    a, b = draw(_paired_series())
    return a, b, draw(st.permutations(range(len(a))))


@given(_permuted_pair())
def test_permuting_documents_consistently_keeps_the_mean(
    case: tuple[list[float], list[float], list[int]],
) -> None:
    """The mean is exactly invariant (fsum is order-independent); the interval is not.

    The index stream belongs to ``n``, not to particular documents, so a permutation moves the
    same draws onto other documents: the bootstrap distribution is the same, its Monte Carlo
    realisation is not (see the permutation example above). The interval stays a valid one.
    """
    a, b, order = case
    forward = paired_difference(a, b)
    permuted = paired_difference([a[i] for i in order], [b[i] for i in order])
    assert permuted.mean == forward.mean
    assert permuted.interval.low <= permuted.interval.high


# -- trees as the unit of resampling (decision D4) ----------------------------------------------


def _reference_tree_means(values: Sequence[float], trees: Sequence[str]) -> list[Fraction]:
    """D4 written out: draw trees from the stream of their count, carry every document of a
    drawn tree, and divide the exact sum by the number of documents carried."""
    order: list[str] = []
    for tree in trees:
        if tree not in order:
            order.append(tree)
    members = [[i for i, name in enumerate(trees) if name == tree] for tree in order]
    m = len(members)
    rng = Rng.from_labels("docularity-bootstrap", BOOTSTRAP_SEED, m)
    means: list[Fraction] = []
    for _ in range(BOOTSTRAP_RESAMPLES):
        drawn = [members[rng.below(m)] for _ in range(m)]
        carried = [i for positions in drawn for i in positions]
        means.append(sum((Fraction(values[i]) for i in carried), Fraction(0)) / len(carried))
    return means


def test_tree_members_number_trees_in_order_of_first_appearance() -> None:
    assert tree_members(["b", "a", "b", "c", "a"]) == ((0, 2), (1, 4), (3,))
    assert tree_members([]) == ()


def test_one_document_per_tree_is_exactly_the_document_bootstrap() -> None:
    """With a single producer every tree has one rendering: version 1's numbers, unchanged."""
    values = [((i * 37) % 23) / 23 for i in range(30)]
    other = [((i * 11) % 17) / 17 for i in range(30)]
    names = [f"tree-{i}" for i in range(30)]
    assert mean_interval(values, names) == mean_interval(values)
    assert paired_difference(values, other, names) == paired_difference(values, other)
    assert resampled_tree_means(values, tree_members(names), resample_indexes(30)) == (
        resampled_means(values, resample_indexes(30))
    )


def test_tree_bootstrap_known_answer() -> None:
    """Two renderings of each of four trees: four trees are drawn, eight documents carried."""
    values = (0.0, 0.25, 0.5, 0.5, 1.0, 0.75, 0.25, 0.25)
    trees = ("t0", "t0", "t1", "t1", "t2", "t2", "t3", "t3")
    reference = _reference_interval([float(mean) for mean in _reference_tree_means(values, trees)])
    assert reference == (0.1875, 0.71875)
    assert mean_interval(values, trees) == Interval(low=0.1875, high=0.71875)
    # Documents as the unit give another, narrower interval for the same scores.
    assert mean_interval(values) == Interval(low=0.25, high=0.65625)


def test_trees_of_unequal_size_divide_by_the_documents_carried() -> None:
    values = (1.0, 1.0, 1.0, 0.0)
    trees = ("big", "big", "big", "small")
    means = resampled_tree_means(values, tree_members(trees), [(0, 0), (0, 1), (1, 1)])
    assert means == [1.0, 0.75, 0.0]


def test_documents_of_a_tree_need_not_be_adjacent() -> None:
    """Manifest order lists documents tree by tree, but the definition does not rely on it."""
    adjacent = mean_interval((0.0, 0.25, 0.5, 1.0), ("a", "a", "b", "b"))
    interleaved = mean_interval((0.0, 0.5, 0.25, 1.0), ("a", "b", "a", "b"))
    assert adjacent == interleaved


def test_the_tree_bootstrap_widens_the_interval_of_correlated_renderings() -> None:
    """Both renderings of a tree score alike: drawing them apart counts each tree twice and
    makes the interval too narrow. Drawing trees gives the honest width (Miller 2024)."""
    per_tree = [((i * 7) % 16) / 16 for i in range(20)]
    values = [score for score in per_tree for _ in range(2)]
    trees = [f"t{i}" for i in range(20) for _ in range(2)]
    by_tree = mean_interval(values, trees)
    by_document = mean_interval(values)
    assert by_tree.high - by_tree.low > by_document.high - by_document.low
    # The tree interval of the doubled corpus is the document interval of the trees alone.
    assert by_tree == mean_interval(per_tree)


def test_a_paired_difference_draws_the_same_trees_for_both_engines() -> None:
    a = (1.0, 0.75, 0.5, 0.5, 0.25, 0.0)
    b = (0.75, 0.5, 0.25, 0.25, 0.0, 0.0)
    trees = ("x", "x", "y", "y", "z", "z")
    expected = [
        float(mean_a - mean_b)
        for mean_a, mean_b in zip(
            _reference_tree_means(a, trees), _reference_tree_means(b, trees), strict=True
        )
    ]
    low, high = _reference_interval(expected)
    difference = paired_difference(a, b, trees)
    assert difference == PairedDifference(
        mean=math.fsum(a) / 6 - math.fsum(b) / 6, interval=Interval(low=low, high=high)
    )
    # The same difference on every tree: pairing cancels everything else.
    shifted = [value - 0.25 for value in a]
    assert paired_difference(a, shifted, trees).interval == Interval(low=0.25, high=0.25)


def test_resampled_tree_means_refuse_trees_that_do_not_cover_the_documents() -> None:
    with pytest.raises(ValueError, match="exactly once"):
        resampled_tree_means((0.5, 0.5, 0.5), ((0, 0), (2,)), [(0, 1)])
    with pytest.raises(ValueError, match="exactly once"):
        resampled_tree_means((0.5, 0.5, 0.5), ((0,), (1,)), [(0, 1)])


def test_resampled_tree_means_refuse_a_resample_of_another_size() -> None:
    with pytest.raises(ValueError, match="draw 2 trees"):
        resampled_tree_means((0.5, 0.5, 0.5), ((0, 1), (2,)), [(0, 1, 1)])


def test_one_tree_name_per_value_is_required() -> None:
    with pytest.raises(ValueError, match="one tree per value"):
        mean_interval([0.5, 0.5], ["a"])
    with pytest.raises(ValueError, match="one tree per value"):
        paired_difference([0.5, 0.5], [0.5, 0.5], ["a", "a", "b"])


@given(st.lists(st.tuples(_SCORES, st.integers(min_value=0, max_value=4)), min_size=1, max_size=10))
def test_tree_interval_is_ordered_and_within_the_extreme_resample_means(
    scored: list[tuple[float, int]],
) -> None:
    values = [score for score, _ in scored]
    trees = [f"t{tree}" for _, tree in scored]
    interval = mean_interval(values, trees)
    assert interval.low <= interval.high
    assert min(values) - 1e-12 <= interval.low
    assert interval.high <= max(values) + 1e-12
