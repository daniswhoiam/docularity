"""The generator's own pseudo-random number generator.

A generated corpus is defined by its seed, so the random stream behind it is
part of the benchmark. The stdlib ``random`` module may change its algorithms
between Python versions; this module pins everything instead:

* the core is SplitMix64, a tiny, published 64-bit generator whose output is
  fixed by known-answer vectors in the tests;
* seeds for independent streams are derived from labels via SHA-256, so the
  content of one document depends only on its own labels (never on how many
  other documents were generated before it);
* every derived operation (bounded integers, floats, choices, shuffles) is
  implemented here with integer arithmetic, so results do not depend on the
  platform or the Python version.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Sequence
from typing import Final

_MASK: Final = (1 << 64) - 1
_GOLDEN_GAMMA: Final = 0x9E3779B97F4A7C15
_MIX1: Final = 0xBF58476D1CE4E5B9
_MIX2: Final = 0x94D049BB133111EB

_DOMAIN_ROOT: Final = b"docularity.rng.v1/root"
_DOMAIN_CHILD: Final = b"docularity.rng.v1/child"


def _is_plain_int(value: object) -> bool:
    """True for an ``int`` that is not a ``bool``.

    Runtime guard for untyped callers: a corpus is defined by the numbers
    that go in here, so ``2.5`` or ``True`` must fail loudly instead of being
    silently accepted (a float bound would make ``below`` return floats, a
    bool label would collide with an int label).
    """
    return isinstance(value, int) and not isinstance(value, bool)


def _encode_labels(labels: tuple[str | int, ...]) -> bytes:
    """Encode labels so that distinct label tuples never collide.

    Each label is type-tagged and length-prefixed: ``("ab", "c")`` and
    ``("a", "bc")`` differ, as do ``"1"`` and ``1``.
    """
    if not labels:
        raise ValueError("at least one label is required")
    parts: list[bytes] = []
    for label in labels:
        if isinstance(label, str):
            tag, payload = b"s", label.encode("utf-8")
        elif _is_plain_int(label):
            tag, payload = b"i", str(label).encode("ascii")
        else:
            raise TypeError(f"labels must be str or int, got {type(label).__name__}")
        parts.append(tag + len(payload).to_bytes(8, "big") + payload)
    return b"".join(parts)


def _seed_from(domain: bytes, payload: bytes) -> int:
    digest = hashlib.sha256(domain + b"\x00" + payload).digest()
    return int.from_bytes(digest[:8], "big")


class Rng:
    """A seeded SplitMix64 stream with the helpers the generator needs."""

    __slots__ = ("_seed", "_state")

    def __init__(self, seed: int) -> None:
        if not _is_plain_int(seed):
            raise TypeError(f"seed must be an int, got {type(seed).__name__}")
        if not 0 <= seed <= _MASK:
            raise ValueError(f"seed must be a 64-bit unsigned integer, got {seed}")
        self._seed = seed
        self._state = seed

    @classmethod
    def from_labels(cls, *labels: str | int) -> Rng:
        """A stream whose seed is derived from ``labels`` alone."""
        return cls(_seed_from(_DOMAIN_ROOT, _encode_labels(labels)))

    @property
    def seed(self) -> int:
        """The seed this stream started from (unaffected by consumption)."""
        return self._seed

    def derive(self, *labels: str | int) -> Rng:
        """An independent child stream.

        The child depends only on this stream's original seed and ``labels``,
        never on how much of this stream has been consumed, so adding a draw
        to one part of the generator cannot shift the content of another.
        """
        payload = self._seed.to_bytes(8, "big") + _encode_labels(labels)
        return Rng(_seed_from(_DOMAIN_CHILD, payload))

    def next_u64(self) -> int:
        self._state = (self._state + _GOLDEN_GAMMA) & _MASK
        z = self._state
        z = ((z ^ (z >> 30)) * _MIX1) & _MASK
        z = ((z ^ (z >> 27)) * _MIX2) & _MASK
        return z ^ (z >> 31)

    def below(self, n: int) -> int:
        """A uniform integer in ``[0, n)``, without modulo bias.

        Draws that fall into the incomplete last block of ``2**64`` are
        rejected and redrawn.
        """
        if not _is_plain_int(n):
            raise TypeError(f"below(n) needs an int, got {type(n).__name__}")
        if not 1 <= n <= 1 << 64:
            raise ValueError(f"below(n) needs 1 <= n <= 2**64, got {n}")
        limit = ((1 << 64) // n) * n
        while True:
            value = self.next_u64()
            if value < limit:
                return value % n

    def randint(self, lo: int, hi: int) -> int:
        """A uniform integer in ``[lo, hi]`` (both ends inclusive)."""
        if not (_is_plain_int(lo) and _is_plain_int(hi)):
            raise TypeError(f"randint needs ints, got {type(lo).__name__} and {type(hi).__name__}")
        if lo > hi:
            raise ValueError(f"randint needs lo <= hi, got {lo} > {hi}")
        return lo + self.below(hi - lo + 1)

    def random(self) -> float:
        """A uniform float in ``[0, 1)`` with 53 random bits."""
        return (self.next_u64() >> 11) / float(1 << 53)

    def chance(self, p: float) -> bool:
        """True with probability ``p``. Always consumes exactly one draw."""
        if math.isnan(p) or not 0.0 <= p <= 1.0:
            raise ValueError(f"chance needs 0 <= p <= 1, got {p}")
        return self.random() < p

    def choice[T](self, seq: Sequence[T]) -> T:
        if not seq:
            raise ValueError("cannot choose from an empty sequence")
        return seq[self.below(len(seq))]

    def weighted_choice[T](self, pairs: Sequence[tuple[T, int]]) -> T:
        """Pick an item with probability proportional to its integer weight."""
        if not pairs:
            raise ValueError("cannot choose from an empty sequence")
        total = 0
        for _, weight in pairs:
            if not _is_plain_int(weight) or weight <= 0:
                raise ValueError(f"weights must be positive integers, got {weight!r}")
            total += weight
        point = self.below(total)
        for item, weight in pairs:
            if point < weight:
                return item
            point -= weight
        raise AssertionError("unreachable: point is below the total weight")

    def shuffled[T](self, seq: Sequence[T]) -> list[T]:
        """A new list with the items of ``seq`` in random order (Fisher-Yates)."""
        items = list(seq)
        for i in range(len(items) - 1, 0, -1):
            j = self.below(i + 1)
            items[i], items[j] = items[j], items[i]
        return items

    def sample[T](self, seq: Sequence[T], k: int) -> list[T]:
        """``k`` distinct positions of ``seq`` in random order, without replacement."""
        if not 0 <= k <= len(seq):
            raise ValueError(f"sample needs 0 <= k <= len(seq) = {len(seq)}, got {k}")
        items = list(seq)
        for i in range(k):
            j = i + self.below(len(items) - i)
            items[i], items[j] = items[j], items[i]
        return items[:k]
