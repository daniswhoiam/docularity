"""``ned``: the normalized edit distance of a document's body text (S1.5; ADR 0038).

Definition (scorer version 1.0.0)
---------------------------------
Decided by the maintainer on 2026-12-05 as questions S15-Q2 (a), S15-Q3 (a) and S15-Q4 (a)::

    ned = Levenshtein(reference text, output text) / max(len(reference text), len(output text))

and 0 when both texts are empty. The distance counts single-character insertions, deletions and
substitutions, each costing 1 (:func:`docularity.scoring.edit_distance.levenshtein_distance`); a
character is a code point. ``ned`` is a distance: 0 is the best value and 1 the worst.

* **The reference text** is the body in reading order: headings, paragraphs and list items,
  joined by single spaces. Tables are left out; the table metrics score them. Headers, footers
  and footnotes are not part of it (policy 0.2, section 2.1).
* **The output text** is what the engine's Markdown renders as text, in output order, outside
  tables, with the text that the allocation of ADR 0028 reads as a header, a footer or a
  footnote set aside as ``text_f1`` sets it aside (S15-Q3 (a)). Whatever the policy makes free
  for the body in ``text_f1`` (Markdown list markers, a typed list label, an optional footnote
  marker) is free here; whatever counts there counts here (a label typed at the start of a
  plain paragraph, Q115).
* **Both texts are normalized** as policy section 5 says, up to and including the collapsing of
  whitespace, and compared character by character.

:mod:`docularity.scoring.body_text` makes the two texts. Unlike ``text_f1``, the distance sees
order: a block moved elsewhere costs about twice its length.

The metric applies to every document whose reference text has a character: decided by the
ground truth alone (ADR 0007). The record holds the distance and the two lengths, in
characters.

A variant with another normalization or unit is another metric under its own name (S15-Q2): a
:class:`TextDistance` with another ``symbols`` function, on the same two texts.
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Sequence
from dataclasses import dataclass
from typing import Final

from docularity.scoring.allocation_reference import AllocationReference
from docularity.scoring.body_text import body_texts, reference_text
from docularity.scoring.edit_distance import levenshtein_distance
from docularity.scoring.pieces import OutputBlock
from docularity.scoring.records import MetricScore

NAME: Final = "ned"
#: Bump on any change to the definition above, to docularity.scoring.body_text, or to
#: docularity.scoring.allocation.
VERSION: Final = "1.0.0"


def characters(text: str) -> Sequence[Hashable]:
    """The unit of ``ned``: one symbol per code point of the normalized text."""
    return text


@dataclass(frozen=True)
class TextDistance:
    """A normalized edit distance over the body texts: its name, version and unit."""

    name: str
    version: str
    symbols: Callable[[str], Sequence[Hashable]]
    """Turns a normalized body text into the sequence the distance is taken over."""

    def applies(self, reference: AllocationReference) -> bool:
        return len(self.symbols(reference_text(reference))) > 0

    def compare(self, reference: str, output: str) -> MetricScore:
        """The distance of two texts over the longer length, with the raw counts."""
        wanted, got = self.symbols(reference), self.symbols(output)
        distance = levenshtein_distance(wanted, got)
        longer = max(len(wanted), len(got))
        return MetricScore(
            value=distance / longer if longer else 0.0,
            counts={"distance": distance, "reference": len(wanted), "output": len(got)},
        )

    def score(self, reference: AllocationReference, output: Sequence[OutputBlock]) -> MetricScore:
        if not self.applies(reference):
            return MetricScore(value=None)
        texts = body_texts(reference, output)
        return self.compare(texts.reference, texts.output)


NED: Final = TextDistance(name=NAME, version=VERSION, symbols=characters)


def applies(reference: AllocationReference) -> bool:
    """``ned`` applies to every document whose body, tables aside, has a character."""
    return NED.applies(reference)


def score(reference: AllocationReference, output: Sequence[OutputBlock]) -> MetricScore:
    """``ned`` of an output's blocks (:attr:`docularity.scoring.candidate.Candidate.blocks`)."""
    return NED.score(reference, output)
