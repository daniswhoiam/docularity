"""Ground-truth text with its footnote references (policy section 2).

"Inline placement of the footnote text is also accepted": wherever the ground
truth refers to a footnote, an output may write the footnote's text in place of
the marker. A :class:`NotedText` is the text of one unit of the ground truth (a
heading, a table cell) together with the notes it refers to, and its
:attr:`NotedText.lattice` holds every way of reading it: each note placed inline
at its reference or not, each reference decided on its own, any number of them.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from functools import cached_property
from typing import Final

from docularity.scoring.lattice import Lattice, Part, build_lattice
from docularity.scoring.normalize import normalize_text
from docularity.scoring.tokens import tokenize

#: How many references of a unit are tried in every combination of notes placed
#: inline when a text is compared by distance rather than exactly (see
#: :meth:`NotedText.variants`). Exact comparison has no such bound.
MAX_DISTANCE_NOTES: Final = 3


@dataclass(frozen=True)
class NotedRun:
    """One run of text: ``texts[0]``, the reference to ``notes[0]``, ``texts[1]``, and so on."""

    texts: tuple[str, ...]
    notes: tuple[str, ...] = ()
    """The text of each note referred to, in order; one fewer than ``texts``."""

    def text(self, inline: frozenset[int] = frozenset()) -> str:
        """The run with the notes numbered in ``inline`` written out at their references.

        Spaces keep a note's first and last word from running into the run's own.
        """
        pieces = [self.texts[0]]
        for index, (note, text) in enumerate(zip(self.notes, self.texts[1:], strict=True)):
            if index in inline:
                pieces.append(f" {note} ")
            pieces.append(text)
        return "".join(pieces)


@dataclass(frozen=True)
class NotedText:
    """The text of a ground-truth unit: one or more runs, tokenized one by one."""

    runs: tuple[NotedRun, ...]

    @classmethod
    def plain(cls, tokens: tuple[str, ...]) -> NotedText:
        """A text without references."""
        return cls(runs=(NotedRun(texts=(" ".join(tokens),)),) if tokens else ())

    @cached_property
    def tokens(self) -> tuple[str, ...]:
        """The text itself: references contribute nothing."""
        return tuple(token for run in self.runs for token in tokenize(normalize_text(run.text())))

    @property
    def n_references(self) -> int:
        return sum(len(run.notes) for run in self.runs)

    @cached_property
    def lattice(self) -> Lattice:
        """Every reading: each note inline at its reference or not."""
        parts: list[Part] = []
        for index, run in enumerate(self.runs):
            if index:
                parts.append(Part(" "))
            parts.append(Part(run.texts[0]))
            for note, text in zip(run.notes, run.texts[1:], strict=True):
                parts.append(Part(f" {note} ", optional=True))
                parts.append(Part(text))
        return build_lattice(parts)

    def _with_notes(self, inline: frozenset[tuple[int, int]]) -> tuple[str, ...]:
        return tuple(
            token
            for number, run in enumerate(self.runs)
            for token in tokenize(
                normalize_text(
                    run.text(frozenset(index for owner, index in inline if owner == number))
                )
            )
        )

    def _references(self) -> Iterator[tuple[int, int]]:
        for number, run in enumerate(self.runs):
            for index in range(len(run.notes)):
                yield number, index

    def variants(self) -> tuple[tuple[str, ...], ...]:
        """Token sequences of this text for comparison by distance: the text itself
        first, then with notes placed inline, in every combination if the unit
        holds at most :data:`MAX_DISTANCE_NOTES` references, otherwise with all of
        them. Exact comparison uses :attr:`lattice` instead, which has no bound."""
        references = list(self._references())
        if len(references) <= MAX_DISTANCE_NOTES:
            choices = [
                frozenset(reference for bit, reference in enumerate(references) if mask >> bit & 1)
                for mask in _masks_by_size(len(references))
            ]
        else:
            choices = [frozenset[tuple[int, int]](), frozenset(references)]
        found: dict[tuple[str, ...], None] = {}
        for choice in choices:
            found.setdefault(self._with_notes(choice))
        return tuple(found)


def _masks_by_size(count: int) -> list[int]:
    """Every subset of ``count`` items as a bit mask: fewest items first, then in
    the order :func:`itertools.combinations` lists them."""
    return sorted(range(1 << count), key=lambda mask: (bin(mask).count("1"), _rank(mask, count)))


def _rank(mask: int, count: int) -> tuple[int, ...]:
    return tuple(bit for bit in range(count) if mask >> bit & 1)
