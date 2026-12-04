"""Paired bootstrap confidence intervals over trees (SPEC 3.5, 3.9; decision D4).

The numbers this module returns are part of the report, so the procedure is a definition, not an
implementation detail (ADR 0012, ADR 0031). Changing any number it returns for the same input means
bumping ``BOOTSTRAP_VERSION``.

Definition
----------
* **Unit: the tree** (decision D4 of the S1 remainder spec). Every ground-truth tree is rendered
  by each producer, so the documents of a mean come in groups that share their content: the
  renderings of one tree. A resample draws trees and carries every document of a drawn tree.
  The caller names each document's tree (``trees``, one name per value); documents with the same
  name are one tree. Without names every document is a tree of its own. Trees are numbered in
  the order in which their first document appears.
* **Resamples.** A mean over ``n`` documents of ``m`` trees is resampled ``B`` times. Resample
  ``r`` is a list of ``m`` tree positions drawn uniformly with replacement from ``range(m)``: one
  stream, ``Rng.from_labels("docularity-bootstrap", seed, m)``, is consumed by ``below(m)``, ``m``
  draws for resample 0, then ``m`` for resample 1, and so on.
* **Statistic.** The mean of a resample is the ``fsum`` of the values of every document of every
  drawn tree (a tree drawn twice counts twice), divided by the number of those documents. When
  every tree holds the same number of documents this is the mean of the drawn trees' means. The
  observed mean is unchanged: ``fsum(values) / n`` over the documents.
* **Pairing.** The stream depends on ``(seed, m)`` alone. Every engine and every metric averaged
  over the same trees is resampled with the same draws, so a pairwise difference compares the two
  engines on the same trees in every resample. A pairwise difference ``a - b`` has the statistic
  ``mean(a resampled) - mean(b resampled)``, both resampled with the same trees.
* **Interval.** The percentile method: see :func:`percentile_interval`.

When every document is a tree of its own (one producer), the trees are the documents, ``m = n``,
and every number is the one version 1 gave: the same stream, the same draws, the same sums.

The intervals describe how a mean varies when trees are drawn again from the same distribution.
Nothing else (in particular not engine nondeterminism) enters them; ADR 0012 lists what they do
and do not mean, and ADR 0031 why the unit is the tree.
"""

from __future__ import annotations

import math
import operator
from collections.abc import Sequence
from fractions import Fraction
from functools import cache
from itertools import chain
from typing import Final

from pydantic import BaseModel, ConfigDict, FiniteFloat, model_validator

from docularity.rng import Rng

#: Bumped whenever any number this module returns for the same input would change.
BOOTSTRAP_VERSION: Final = "2"
"""2: the tree is the unit of resampling (decision D4); 1 resampled documents."""
BOOTSTRAP_RESAMPLES: Final = 10_000
BOOTSTRAP_SEED: Final = 20260101
CONFIDENCE: Final = 0.95

_STREAM_LABEL: Final = "docularity-bootstrap"

#: For each resample, the ``n`` drawn positions (of documents, or of trees).
type Resamples = tuple[tuple[int, ...], ...]

#: For each tree, in order of first appearance, the positions of its documents.
type Trees = tuple[tuple[int, ...], ...]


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
    """The drawn positions of every resample of ``n`` units (documents, or trees).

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


def tree_members(trees: Sequence[str]) -> Trees:
    """The positions of each tree's documents, the trees in order of first appearance.

    ``trees`` names the tree of each document (decision D4): equal names are one tree.
    """
    members: dict[str, list[int]] = {}
    for position, tree in enumerate(trees):
        members.setdefault(tree, []).append(position)
    return tuple(tuple(positions) for positions in members.values())


def _members(trees: Sequence[str] | None, n: int, what: str) -> Trees:
    """The trees of ``n`` documents: each document its own tree when ``trees`` is None."""
    if trees is None:
        return tuple((position,) for position in range(n))
    names = tuple(trees)
    if len(names) != n:
        raise ValueError(f"{what} needs one tree per value: {n} values, {len(names)} trees")
    return tree_members(names)


def resampled_tree_means(
    values: Sequence[float], trees: Trees, indexes: Sequence[Sequence[int]]
) -> list[float]:
    """The mean of each resample of trees (decision D4).

    ``trees`` gives the positions of each tree's documents in ``values`` and must cover every
    position exactly once; ``indexes`` are the resamples of ``len(trees)`` trees, as
    :func:`resample_indexes` returns them. A resample's mean is the ``fsum`` of the values of
    every document of every drawn tree, divided by the number of those documents.
    """
    scores = _finite_values(values, "resampled_tree_means")
    n = len(scores)
    if sorted(chain.from_iterable(trees)) != list(range(n)):
        raise ValueError(f"the trees must hold each of the {n} positions exactly once")
    if all(positions == (index,) for index, positions in enumerate(trees)):
        # Every document a tree of its own, in order: the documents are drawn. The same sums.
        return resampled_means(scores, indexes)
    m = len(trees)
    for drawn in indexes:
        if len(drawn) != m:
            raise ValueError(f"every resample must draw {m} trees, one per tree, got {len(drawn)}")
    tree_values = tuple(tuple(scores[position] for position in positions) for positions in trees)
    sizes = tuple(len(positions) for positions in trees)
    pick_values = tree_values.__getitem__
    pick_size = sizes.__getitem__
    fsum = math.fsum
    return [
        fsum(chain.from_iterable(map(pick_values, drawn))) / sum(map(pick_size, drawn))
        for drawn in indexes
    ]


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


def mean_interval(values: Sequence[float], trees: Sequence[str] | None = None) -> Interval:
    """The 95 % interval of the mean of one engine's document scores on one metric.

    ``values`` are the scores of the documents the metric applies to, in manifest order, and
    ``trees`` names the tree each of them was rendered from (decision D4; None: each document is
    a tree of its own). An empty sequence is an error: what "no applicable documents" means is
    the caller's decision. One tree gives a degenerate interval at its mean.
    """
    scores = _finite_values(values, "mean_interval")
    members = _members(trees, len(scores), "mean_interval")
    return percentile_interval(
        resampled_tree_means(scores, members, resample_indexes(len(members)))
    )


def paired_difference(
    a: Sequence[float], b: Sequence[float], trees: Sequence[str] | None = None
) -> PairedDifference:
    """The difference ``a - b`` of two engines' means, with its paired 95 % interval.

    ``a`` and ``b`` are the two engines' scores for the same documents in the same order, and
    ``trees`` names each document's tree as for :func:`mean_interval`. Every resample draws the
    same trees for both, so variation the engines share (a tree that is hard for both) cancels
    instead of widening the interval.
    """
    first = _finite_values(a, "paired_difference")
    second = _finite_values(b, "paired_difference")
    n = len(first)
    if len(second) != n:
        raise ValueError(
            f"paired_difference needs scores for the same documents, got {n} and {len(second)}"
        )
    members = _members(trees, n, "paired_difference")
    indexes = resample_indexes(len(members))
    differences = list(
        map(
            operator.sub,
            resampled_tree_means(first, members, indexes),
            resampled_tree_means(second, members, indexes),
        )
    )
    return PairedDifference(
        mean=math.fsum(first) / n - math.fsum(second) / n,
        interval=percentile_interval(differences),
    )
