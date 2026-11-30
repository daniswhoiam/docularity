"""``text_f1``: token-level precision, recall and F1 over the multiset of tokens (SPEC 3.5).

Definition (scorer version 1.1.0)
---------------------------------
Let R be the multiset of reference tokens. The output's visible text arrives as
pieces (:class:`docularity.scoring.candidate.TextPiece`). A piece containing
marker-shaped elements (elements with the markup and text of a footnote marker)
can be read in more than one way; once a reading is fixed, the output is a
sequence C of running-text tokens plus the marker-shaped elements that were set
apart from it, in output order.

**Scoring a reading.**

1. *Matching.* ``matched = sum over tokens t of min(C[t], R[t])``. Only running
   text can match. Text set apart as a marker never does.

2. *Markers* (policy section 2: "The reference marker in the body is optional
   and neither rewarded nor penalized"). A document with n footnotes can carry
   up to three marker elements per footnote: the reference in the body, the
   label in front of the note, and a link back. The first ``3 * n`` elements set
   apart, in output order, are ignored. Every further one counts as added
   content, token by token. In a document without footnotes there is no marker
   an element could be, so all of them count.

3. *Sanctioned repetition* in the running text is absorbed: it counts neither
   as correct nor as wrong. The reference names the texts an output may repeat
   as a whole (:class:`docularity.scoring.reference.Repeatable`):

   * a header or footer text, any number of times (policy section 2: it "counts
     once, even if the engine repeats it");
   * the value of a merged cell covering k grid positions, up to k - 1 more
     times (policy 4.1, "duplicated").

   Occurrences of such a text's whole token sequence in C beyond the number of
   its occurrences in the reference, up to its allowance, add the sequence's
   tokens to a budget; longer texts are considered first and their surplus
   occurrences are masked. ``absorbed = sum over t of min(C[t] - min(C[t], R[t]),
   budget[t])``. A fragment of such a text is not a repetition of it.

4. With ``n_output = |C| - absorbed + counted marker tokens``::

       precision = matched / n_output        recall = matched / |R|
       F1        = 2 * matched / (n_output + |R|)

   which is the harmonic mean of precision and recall. Precision is 0 when
   there is no output to judge.

**Choosing the reading.** Markup alone cannot tell a footnote marker from
content: a table of contents links its page numbers exactly the way footnote
markers are linked. So the output gets the benefit of the doubt, with the
ground truth in hand: the reading with the higher F1 is used. The search is
deterministic and local:

* it starts from "every marker-shaped element is a marker" (set apart), visits
  the pieces once in output order, and gives each piece the reading that scores
  best with all other pieces as they currently are. All readings of a piece are
  tried if it has at most six marker-shaped elements, otherwise its elements are
  flipped one at a time. A reading replaces the current one only if it is
  strictly better;
* it does the same from "every marker-shaped element is content" (kept in
  place);
* the better of the two results is used; on a tie, the one from the marker start.

Absorbing and ignoring never create a match: they only shrink the precision
denominator. For a fixed reading, deleting output never raises recall and adding
output the reference lacks never raises precision.

The metric applies to every document that has at least one reference token.
Order does not matter: reading order is out of scope for slice 1.
"""

from __future__ import annotations

import itertools
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Final

from docularity.scoring.candidate import Reading, TextPiece
from docularity.scoring.records import MetricScore
from docularity.scoring.reference import TextReference

NAME: Final = "text_f1"
#: Bump on any change to the definition above.
VERSION: Final = "1.1.0"

#: Marker elements a footnote can come with: the reference in the body, the
#: label in front of the note, and a link back from the note.
MARKERS_PER_FOOTNOTE: Final = 3

#: A piece with at most this many marker-shaped elements has all its readings tried.
MAX_EXHAUSTIVE_MARKERS: Final = 6


def find_occurrences(tokens: list[str | None], pattern: Sequence[str]) -> list[int]:
    """Start indexes of the non-overlapping occurrences of ``pattern``, left to right.

    ``None`` entries in ``tokens`` are masked positions and match nothing.
    """
    size = len(pattern)
    if size == 0 or size > len(tokens):
        return []
    wanted = list(pattern)
    first = wanted[0]
    starts: list[int] = []
    index = 0
    last = len(tokens) - size
    while index <= last:
        try:
            index = tokens.index(first, index)
        except ValueError:
            break
        if index > last:
            break
        if size == 1 or tokens[index : index + size] == wanted:
            starts.append(index)
            index += size
        else:
            index += 1
    return starts


def surplus_budget(text_tokens: Sequence[str], reference: TextReference) -> Counter[str]:
    """Tokens of sanctioned repetitions: whole repeatable texts beyond the reference's own.

    Longer texts come first (the reference lists them that way) and the
    positions of their surplus occurrences are masked, so a short text contained
    in a longer one is not budgeted twice.
    """
    budget: Counter[str] = Counter()
    if not reference.repeatable:
        return budget
    masked: list[str | None] = list(text_tokens)
    for item in reference.repeatable:
        surplus = find_occurrences(masked, item.tokens)[item.in_reference :]
        if item.extra is not None:
            surplus = surplus[: item.extra]
        for start in surplus:
            budget.update(item.tokens)
            masked[start : start + len(item.tokens)] = [None] * len(item.tokens)
    return budget


def count_markers(elements: Iterable[Sequence[str]], cap: int) -> tuple[int, int]:
    """Tokens of marker elements that are ignored, and tokens that count as added content.

    The first ``cap`` non-empty elements in output order are ignored.
    """
    ignored = counted = 0
    for element in elements:
        if not element:
            continue
        if cap > 0:
            cap -= 1
            ignored += len(element)
        else:
            counted += len(element)
    return ignored, counted


@dataclass(frozen=True)
class Tally:
    """The counts behind the score of one reading."""

    matched: int
    n_output: int
    """The precision denominator: running text minus absorbed, plus counted markers."""
    absorbed: int
    markers_ignored: int
    markers_counted: int

    def better_than(self, other: Tally, n_reference: int) -> bool:
        """True if this reading's F1 is strictly higher. Exact, in integers:
        ``2m / (o + r)`` compared by cross-multiplication."""
        return self.matched * (other.n_output + n_reference) > other.matched * (
            self.n_output + n_reference
        )


def tally(
    reference: TextReference,
    text_tokens: Sequence[str],
    marker_elements: Sequence[Sequence[str]] = (),
) -> Tally:
    """Count one reading from scratch (steps 1 to 3 of the definition)."""
    wanted = Counter(reference.tokens)
    produced = Counter(text_tokens)
    budget = surplus_budget(text_tokens, reference)
    matched = 0
    absorbed = 0
    for token, count in produced.items():
        hit = min(count, wanted[token])
        matched += hit
        absorbed += min(count - hit, budget[token])
    ignored, counted = count_markers(marker_elements, MARKERS_PER_FOOTNOTE * reference.n_footnotes)
    return Tally(
        matched=matched,
        n_output=len(text_tokens) - absorbed + counted,
        absorbed=absorbed,
        markers_ignored=ignored,
        markers_counted=counted,
    )


class _Search:
    """One local search over readings, with the token counts kept up to date.

    Re-tallying a whole document for every reading tried would cost time
    proportional to (marker-shaped elements) x (tokens). Here the multiset of
    running-text tokens and the number matched are updated in place when one
    piece changes its reading.
    """

    def __init__(
        self,
        reference: TextReference,
        wanted: Counter[str],
        pieces: Sequence[TextPiece],
        *,
        start_inline: bool,
    ) -> None:
        self._reference = reference
        self._wanted = wanted
        self._pieces = pieces
        self._cap = MARKERS_PER_FOOTNOTE * reference.n_footnotes
        self._masks: list[tuple[bool, ...]] = [
            (start_inline,) * piece.n_markers for piece in pieces
        ]
        self.readings: list[Reading] = [
            piece.read(mask) for piece, mask in zip(pieces, self._masks, strict=True)
        ]
        self.flat: list[str] = []
        self._starts: list[int] = []
        for words, _ in self.readings:
            self._starts.append(len(self.flat))
            self.flat.extend(words)
        self._counts: Counter[str] = Counter(self.flat)
        self._matched = sum(min(count, wanted[token]) for token, count in self._counts.items())

    def _shift(self, token: str, delta: int) -> None:
        before = self._counts[token]
        after = before + delta
        want = self._wanted[token]
        self._matched += min(after, want) - min(before, want)
        if after:
            self._counts[token] = after
        else:
            del self._counts[token]

    def _set(self, index: int, reading: Reading) -> None:
        old = self.readings[index][0]
        new = reading[0]
        if old != new:
            start = self._starts[index]
            self.flat[start : start + len(old)] = new
            grown = len(new) - len(old)
            if grown:
                for later in range(index + 1, len(self._starts)):
                    self._starts[later] += grown
            for token in old:
                self._shift(token, -1)
            for token in new:
                self._shift(token, 1)
        self.readings[index] = reading

    def _tally(self) -> Tally:
        budget = surplus_budget(self.flat, self._reference)
        absorbed = sum(
            min(self._counts[token] - min(self._counts[token], self._wanted[token]), allowed)
            for token, allowed in budget.items()
        )
        ignored, counted = count_markers(
            (element for _, apart in self.readings for element in apart), self._cap
        )
        return Tally(
            matched=self._matched,
            n_output=len(self.flat) - absorbed + counted,
            absorbed=absorbed,
            markers_ignored=ignored,
            markers_counted=counted,
        )

    def _candidates(self, current: tuple[bool, ...]) -> Iterable[tuple[bool, ...]]:
        """Readings to try for one piece, fewest elements kept in place first."""
        size = len(current)
        if size <= MAX_EXHAUSTIVE_MARKERS:
            masks = sorted(itertools.product((False, True), repeat=size), key=lambda m: (sum(m), m))
            return [mask for mask in masks if mask != current]
        return []

    def run(self) -> Tally:
        n_reference = len(self._reference.tokens)
        best = self._tally()
        for index, piece in enumerate(self._pieces):
            current = self._masks[index]
            if not current:
                continue
            chosen = current
            for mask in self._candidates(current):
                self._set(index, piece.read(mask))
                trial = self._tally()
                if trial.better_than(best, n_reference):
                    best, chosen = trial, mask
            if len(current) > MAX_EXHAUSTIVE_MARKERS:
                # Too many readings to try them all: flip one element at a time.
                for position in range(len(current)):
                    flipped = (*chosen[:position], not chosen[position], *chosen[position + 1 :])
                    self._set(index, piece.read(flipped))
                    trial = self._tally()
                    if trial.better_than(best, n_reference):
                        best, chosen = trial, flipped
            self._masks[index] = chosen
            self._set(index, piece.read(chosen))
        return best

    def marker_elements(self) -> list[tuple[str, ...]]:
        return [element for _, apart in self.readings for element in apart]


def applies(reference: TextReference) -> bool:
    return len(reference.tokens) > 0


def resolve_markers(
    reference: TextReference, pieces: Sequence[TextPiece]
) -> tuple[list[str], list[tuple[str, ...]]]:
    """Choose a reading for every marker-shaped element.

    Returns the running-text tokens in output order and the marker elements set
    apart, each as its tokens. See "Choosing the reading" in the module docstring.
    """
    if not any(piece.n_markers for piece in pieces):
        return [token for piece in pieces for token in piece.tokens], []
    wanted = Counter(reference.tokens)
    n_reference = len(reference.tokens)
    as_markers = _Search(reference, wanted, pieces, start_inline=False)
    as_markers_best = as_markers.run()
    as_content = _Search(reference, wanted, pieces, start_inline=True)
    as_content_best = as_content.run()
    chosen = as_content if as_content_best.better_than(as_markers_best, n_reference) else as_markers
    return list(chosen.flat), chosen.marker_elements()


def score_tokens(
    reference: TextReference,
    text_tokens: Sequence[str],
    marker_elements: Sequence[Sequence[str]] = (),
) -> MetricScore:
    """Score one reading: running-text tokens and marker elements against a reference."""
    if not applies(reference):
        return MetricScore(value=None)

    counts = tally(reference, text_tokens, marker_elements)
    n_reference = len(reference.tokens)
    precision = counts.matched / counts.n_output if counts.n_output else 0.0
    recall = counts.matched / n_reference
    # The harmonic mean of precision and recall, computed from integers with a
    # single division: exactly 1.0 for a perfect output, and never outside
    # [min(P, R), max(P, R)] through rounding.
    f1 = 2 * counts.matched / (counts.n_output + n_reference)

    return MetricScore(
        value=f1,
        precision=precision,
        recall=recall,
        counts={
            "matched": counts.matched,
            "reference": n_reference,
            "output": len(text_tokens),
            "absorbed": counts.absorbed,
            "markers_ignored": counts.markers_ignored,
            "markers_counted": counts.markers_counted,
        },
    )


def score(reference: TextReference, pieces: Sequence[TextPiece]) -> MetricScore:
    """Score the text view of an engine output against a reference."""
    if not applies(reference):
        return MetricScore(value=None)
    text_tokens, marker_elements = resolve_markers(reference, pieces)
    return score_tokens(reference, text_tokens, marker_elements)
