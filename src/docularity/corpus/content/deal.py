"""Dealing texts per document: a template comes back only once its pool is used up.

A document drawn from a pool with replacement repeats its templates long
before it has used them all: forty draws from forty templates leave about
fifteen unused and say others two or three times. Real documents do not read
like that. So every pool a document draws from many times is dealt like a deck
of cards (:class:`Dealer`): shuffled, dealt to the end, then shuffled again.
Within one round every entry comes up once, so a document that draws ``n``
times from a pool of ``k`` entries says each entry at most ``ceil(n / k)``
times.

A draw may refuse entries (an item its list already has, a sentence that would
open like the one before it). A refused entry stays in the round for a later
draw; only when nothing left in the round is acceptable is the next round
opened early.

Every round is shuffled by its own child stream of the dealer's :class:`Rng`,
so a dealer depends on nothing but its stream and its pool.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from docularity.rng import Rng

__all__ = ["Dealer", "Decks"]


class Dealer[T]:
    """Deals the entries of one pool in shuffled rounds."""

    __slots__ = ("_pool", "_queue", "_rng", "_rounds")

    def __init__(self, rng: Rng, pool: Sequence[T]) -> None:
        if not pool:
            raise ValueError("cannot deal from an empty pool")
        self._rng = rng
        self._pool = tuple(pool)
        self._queue: list[T] = []
        self._rounds = 0

    def __len__(self) -> int:
        return len(self._pool)

    def _next_round(self) -> list[T]:
        shuffled = self._rng.derive("round", self._rounds).shuffled(self._pool)
        self._rounds += 1
        return shuffled

    def draw(self, accept: Callable[[T], bool] | None = None) -> T:
        """The next entry of the round that ``accept`` takes (any entry without ``accept``).

        Refused entries stay in the round. If nothing left in the round is
        acceptable, the next round is opened and searched as well; if nothing
        there is acceptable either, the next entry is dealt regardless.
        """
        if not self._queue:
            self._queue = self._next_round()
        if accept is not None:
            for position, entry in enumerate(self._queue):
                if accept(entry):
                    return self._queue.pop(position)
            searched = len(self._queue)
            self._queue.extend(self._next_round())
            for position in range(searched, len(self._queue)):
                if accept(self._queue[position]):
                    return self._queue.pop(position)
        return self._queue.pop(0)


class Decks:
    """The dealers of one document, one per pool, created on first use.

    A pool is named by a key of labels (``("outline", "de", "manual")``); the
    dealer of a key draws from its own child stream of the document's stream,
    so adding a pool to a document never changes how another pool is dealt.
    """

    __slots__ = ("_dealers", "_rng")

    def __init__(self, rng: Rng) -> None:
        self._rng = rng
        self._dealers: dict[tuple[str | int, ...], Dealer[Any]] = {}

    def dealer[T](self, key: tuple[str | int, ...], pool: Sequence[T]) -> Dealer[T]:
        """The dealer of the pool named ``key``; ``pool`` is used when it is created."""
        found: Dealer[T] | None = self._dealers.get(key)
        if found is None:
            found = Dealer(self._rng.derive(*key), pool)
            self._dealers[key] = found
        return found

    def draw[T](
        self,
        key: tuple[str | int, ...],
        pool: Sequence[T],
        accept: Callable[[T], bool] | None = None,
    ) -> T:
        """The next entry of the pool named ``key`` (see :meth:`Dealer.draw`)."""
        return self.dealer(key, pool).draw(accept)
