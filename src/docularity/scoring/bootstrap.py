"""Paired bootstrap confidence intervals over documents (SPEC 3.5, 3.9).

The numbers this module returns are part of the report, so the procedure is a definition, not an
implementation detail (ADR 0012). Changing any number it returns for the same input means bumping
``BOOTSTRAP_VERSION``.

Definition
----------
* **Resamples.** A mean over ``n`` documents is resampled ``B`` times. Resample ``r`` is a list of
  ``n`` document positions drawn uniformly with replacement from ``range(n)``: one stream,
  ``Rng.from_labels("docularity-bootstrap", seed, n)``, is consumed by ``below(n)``, ``n`` draws
  for resample 0, then ``n`` for resample 1, and so on.
* **Pairing.** The stream depends on ``(seed, n)`` alone. Every engine and every metric averaged
  over the same number of documents is resampled with the same draws, so a pairwise difference
  compares the two engines on the same documents in every resample.
* **Statistic.** The mean of a resample is ``fsum(values at its positions) / n``. A pairwise
  difference ``a - b`` has the statistic ``mean(a resampled) - mean(b resampled)``, both resampled
  with the same positions.
* **Interval.** The percentile method: see :func:`percentile_interval`.

The intervals describe how a mean varies when documents are drawn again from the same
distribution. Nothing else (in particular not engine nondeterminism) enters them; ADR 0012 lists
what they do and do not mean.
"""

from __future__ import annotations

import math
import operator
from collections.abc import Sequence
from fractions import Fraction
from functools import cache
from typing import Final

from pydantic import BaseModel, ConfigDict, FiniteFloat, model_validator

from docularity.rng import Rng

#: Bumped whenever any number this module returns for the same input would change.
BOOTSTRAP_VERSION: Final = "1"
BOOTSTRAP_RESAMPLES: Final = 10_000
BOOTSTRAP_SEED: Final = 20260101
CONFIDENCE: Final = 0.95

_STREAM_LABEL: Final = "docularity-bootstrap"

#: For each resample, the ``n`` drawn document positions.
type Resamples = tuple[tuple[int, ...], ...]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Interval(_Model):
    """A closed interval ``[low, high]``."""

    low: FiniteFloat
    high: FiniteFloat

    @model_validator(mode="after")
    def _ordered(self) -> Interval:
        if self.low > self.high:
            raise ValueError(f"interval low {self.low} is above high {self.high}")
        return self


class PairedDifference(_Model):
    """The difference of two engines' means over the same documents, with its interval."""

    mean: FiniteFloat
    """``fsum(a) / n - fsum(b) / n``: the observed difference, not a bootstrap estimate."""
    interval: Interval


def _require_int(name: str, value: object, minimum: int | None = None) -> None:
    """Refuse anything but a plain ``int`` before it reaches the cache.

    ``2.0 == 2`` and ``True == 1`` as cache keys: without this check a float or bool would succeed
    or fail depending on whether the equal int had been used before.
    """
    if not isinstance(value, int) or isinstance(value, bool):
        raise TypeError(f"{name} must be an int, got {type(value).__name__}")
    if minimum is not None and value < minimum:
        raise ValueError(f"{name} must be at least {minimum}, got {value}")


def _finite_values(values: Sequence[float], what: str) -> tuple[float, ...]:
    result = tuple(values)
    if not result:
        raise ValueError(f"{what} needs at least one value")
    if not all(map(math.isfinite, result)):
        raise ValueError(f"{what} needs finite values")
    return result


def resample_indexes(
    n: int, *, resamples: int = BOOTSTRAP_RESAMPLES, seed: int = BOOTSTRAP_SEED
) -> Resamples:
    """The drawn document positions of every resample of ``n`` documents.

    Generated once per ``(n, resamples, seed)`` in a process and shared: the result is a pure
    function of those three numbers, so the cache never changes a result. Because the stream
    depends on ``(seed, n)`` only, fewer resamples are a prefix of more.
    """
    _require_int("n", n, minimum=1)
    _require_int("resamples", resamples, minimum=1)
    _require_int("seed", seed)
    return _draw_indexes(n, resamples, seed)


@cache
def _draw_indexes(n: int, resamples: int, seed: int) -> Resamples:
    below = Rng.from_labels(_STREAM_LABEL, seed, n).below
    positions = range(n)
    return tuple(tuple([below(n) for _ in positions]) for _ in range(resamples))


def resampled_means(values: Sequence[float], indexes: Sequence[Sequence[int]]) -> list[float]:
    """The mean of each resample: ``fsum`` of the drawn values divided by ``n``.

    ``indexes`` are the resamples of ``len(values)`` documents, as :func:`resample_indexes`
    returns them. ``fsum`` is exactly rounded, so a mean does not depend on the order in which the
    drawn values are added.
    """
    scores = _finite_values(values, "resampled_means")
    n = len(scores)
    for drawn in indexes:
        if len(drawn) != n:
            raise ValueError(
                f"every resample must draw {n} positions, one per value, got {len(drawn)}"
            )
    pick = scores.__getitem__
    fsum = math.fsum
    return [fsum(map(pick, drawn)) / n for drawn in indexes]


def _percentile_positions(count: int, confidence: float) -> tuple[int, int]:
    alpha = 1 - Fraction(repr(confidence))
    return math.floor(count * alpha / 2), math.ceil(count * (1 - alpha / 2)) - 1


def percentile_interval(samples: Sequence[float], confidence: float = CONFIDENCE) -> Interval:
    """The percentile interval of ``samples`` (bootstrap statistics) at ``confidence``.

    With ``B`` samples sorted ascending and ``alpha = 1 - confidence``::

        low  = sorted[floor(B * alpha / 2)]
        high = sorted[ceil(B * (1 - alpha / 2)) - 1]

    For ``B = 10,000`` and 95 % these are ``sorted[250]`` and ``sorted[9749]``: 250 sorted positions
    precede the low bound and 250 follow the high bound (with ties, some of those statistics equal
    a bound, so fewer than 250 lie strictly outside). Both bounds are observed statistics, never
    interpolated.
    The positions are computed in exact rational arithmetic, with the confidence read as the
    decimal it prints as: in binary floating point ``40 * (1 - 0.9) / 2`` is
    ``1.9999999999999996``, which would move the lower bound by one sample. The two positions
    mirror each other (they add up to ``B - 1``), so negating every sample negates the interval.
    """
    if not 0.0 < confidence < 1.0:
        raise ValueError(f"confidence must lie strictly between 0 and 1, got {confidence}")
    ordered = sorted(_finite_values(samples, "percentile_interval"))
    low, high = _percentile_positions(len(ordered), confidence)
    return Interval(low=ordered[low], high=ordered[high])


def mean_interval(values: Sequence[float]) -> Interval:
    """The 95 % interval of the mean of one engine's document scores on one metric.

    ``values`` are the scores of the documents the metric applies to, in manifest order. An empty
    sequence is an error: what "no applicable documents" means is the caller's decision. One
    document gives a degenerate interval at its score.
    """
    scores = _finite_values(values, "mean_interval")
    return percentile_interval(resampled_means(scores, resample_indexes(len(scores))))


def paired_difference(a: Sequence[float], b: Sequence[float]) -> PairedDifference:
    """The difference ``a - b`` of two engines' means, with its paired 95 % interval.

    ``a`` and ``b`` are the two engines' scores for the same documents in the same order. Every
    resample draws the same documents for both, so variation the engines share (a document that
    is hard for both) cancels instead of widening the interval.
    """
    first = _finite_values(a, "paired_difference")
    second = _finite_values(b, "paired_difference")
    n = len(first)
    if len(second) != n:
        raise ValueError(
            f"paired_difference needs scores for the same documents, got {n} and {len(second)}"
        )
    indexes = resample_indexes(n)
    differences = list(
        map(operator.sub, resampled_means(first, indexes), resampled_means(second, indexes))
    )
    return PairedDifference(
        mean=math.fsum(first) / n - math.fsum(second) / n,
        interval=percentile_interval(differences),
    )
