"""``text_f1``: token-level precision, recall and F1 over the multiset of tokens (SPEC 3.5).

Definition (scorer version 1.2.0)
---------------------------------
Let R be the multiset of reference tokens. The output's visible text arrives as
whitespace-delimited words in output order (pieces,
:class:`docularity.scoring.candidate.TextPiece`). A word that contains
marker-shaped elements (elements with the markup and text of a footnote marker)
can be read in more than one way: each element's text kept in place, or set
apart. Once a reading is fixed, the output is a sequence C of running-text
tokens plus the text set apart, element by element, in output order.

**Scoring a reading.**

1. *Matching.* ``matched = sum over tokens t of min(C[t], R[t])``. Only running
   text can match. Text set apart as a marker never does.

2. *Markers* (policy section 2: "The reference marker in the body is optional
   and neither rewarded nor penalized"). A document with n footnotes can carry
   up to three marker elements per footnote: the reference in the body, the
   label in front of the note, and a link back. An element counts as a marker
   element if any of its text was set apart. The first ``3 * n`` of them, in
   output order, are ignored; of every further one, the text set apart counts as
   added content, token by token. In a document without footnotes there is no
   marker an element could be, so all of it counts.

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
markers are linked, and "m²" is a unit. So the output gets the benefit of the
doubt, with the ground truth in hand. The reading is not searched for; it is
decided as follows, a deterministic function of the output and the reference.

a. *Plain words.* A word without marker-shaped elements is running text as it
   stands.

b. *Words that spell a word of the reference.* The reference is also a sequence
   of words: each of its texts normalized and cut at whitespace, a footnote
   reference contributing nothing (``TextReference.words``). A word of the
   output *spells* a word of the reference if one of its readings, normalized as
   a whole, is that word. Every word of the reference can be spelled as often as
   it occurs in the reference, less the number of plain output words equal to
   it, plus once for each further copy of a header or footer text that the
   document carries more than once. Words with marker-shaped elements are
   placed on the words they spell within these numbers: the placement used
   places the most words that hold text other than marker-shaped elements, then
   the most other words, then keeps the most elements in the words it places
   (for the same words placed: sets apart the fewest)
   (:func:`docularity.scoring.matching.best_placement`, words in output order).
   A placed word takes the reading that spells its word and sets apart the
   fewest elements, keeping an earlier element rather than a later one.

c. *Other words with text of their own,* in output order: of the readings that
   keep or set apart each of its marker-shaped elements (every combination if
   the word has at most :data:`MAX_TRIED_MARKERS` of them, otherwise all kept
   and all set apart), the one whose tokens match the most tokens of R not yet
   matched by (a), (b) and earlier words of this step, then the one with the
   fewest tokens, then the one that sets apart the fewest elements, then the
   one that keeps earlier elements. Its matched tokens are used up.

d. *Other words made of marker-shaped elements only,* in output order: each of
   their tokens is running text if R still holds an unmatched token like it
   (which it then uses up), and is set apart otherwise. This is more lenient
   than deciding whole elements: an element such as ``[1]`` can contribute its
   ``1`` while its brackets are set apart. It is acceptable because the element
   then counts as a marker element (step 2), so its brackets cost precision once
   the document's markers are used up, and because the token it contributes
   matches a token the reference holds and nothing else accounts for.

Why a tree's own reference rendering scores 1.0 (SPEC 3.6): every word of the
rendering is either a word of the reference, or such a word with footnote
markers glued to it or written with marker-shaped content (a linked letter, a
superscript digit), which spells it with the markers set apart and the content
kept, or a word made of footnote markers alone. So placing every word on the
reference word it stands for is a placement that places every word with text of
its own, as many others as can be placed, and uses every reference word exactly
as often as the numbers in (b) allow. Every placement that (b) can choose is
therefore that good: it places as many words of each kind and fills the same
numbers, so the running text is exactly R, and it sets apart no more elements
than the reference rendering's markers, at most two per footnote. Nothing is
left for (c) and (d), F1 is 1.0. The argument needs every marker-shaped element
of the rendering to be a marker or content; a footnote reference inside a link
to a fragment of the document whose text is marker-shaped is rendered as one
element that is both, and that rendering scores below 1.0 (ADR 0006, "Limits
that remain"). Step (b) needs no search and no bound: whether a
word spells a reference word is decided on the word's reading lattice
(:mod:`docularity.scoring.lattice`) against a trie of the reference's words, in
time proportional to the word, and the placement adds each word along a
cheapest augmenting path.

The words of a placement are decided word by word: an element whose text holds
whitespace reaches into several words and may be kept in one and set apart in
another. It counts against the budget once if any of its text was set apart.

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

from docularity.scoring.candidate import TextPiece
from docularity.scoring.lattice import Trie, cheapest_reading, spelled
from docularity.scoring.matching import best_placement
from docularity.scoring.pieces import tokens_of
from docularity.scoring.records import MetricScore
from docularity.scoring.reference import TextReference

NAME: Final = "text_f1"
#: Bump on any change to the definition above.
VERSION: Final = "1.2.0"

#: Marker elements a footnote can come with: the reference in the body, the
#: label in front of the note, and a link back from the note.
MARKERS_PER_FOOTNOTE: Final = 3

#: A word with text of its own that spells no word of the reference is tried in
#: every reading if it has at most this many marker-shaped elements (step c).
MAX_TRIED_MARKERS: Final = 6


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


def applies(reference: TextReference) -> bool:
    return len(reference.tokens) > 0


def _plain_words(piece: TextPiece) -> list[str]:
    if piece.sizes:
        return list(piece.words())
    return list(piece.tokens)


def _element_keys(index: int, piece: TextPiece) -> list[object]:
    """One key per marker-shaped part: the element it belongs to."""
    return [
        part.element if part.element is not None else (index, position)
        for position, part in enumerate(piece.parts)
        if part.marker
    ]


def _masks(count: int) -> list[tuple[bool, ...]]:
    """Readings tried in step (c), in the order that prefers keeping earlier elements."""
    if count > MAX_TRIED_MARKERS:
        return [(True,) * count, (False,) * count]
    return [
        tuple(not bit for bit in bits) for bits in itertools.product((False, True), repeat=count)
    ]


def _running(piece: TextPiece, inline: Sequence[bool]) -> tuple[str, ...]:
    """The running-text tokens of a word read with the elements ``inline`` names
    kept in place: the first half of :meth:`TextPiece.read`, without tokenizing
    the elements set apart, which step (c) does not look at."""
    kept: list[str] = []
    marker_index = 0
    for part in piece.parts:
        if part.marker:
            marker_index += 1
            if not inline[marker_index - 1]:
                continue
        kept.append(part.text)
    return tokens_of("".join(kept))


def _hits(available: Counter[str], tokens: Sequence[str]) -> int:
    """How many of ``tokens`` the reference still holds unmatched."""
    if all(available[token] <= 0 for token in tokens):
        return 0
    return sum(min(count, available[token]) for token, count in Counter(tokens).items())


def _take(available: Counter[str], tokens: Iterable[str]) -> int:
    """Use up the tokens ``available`` still has; return how many."""
    taken = 0
    for token in tokens:
        if available[token] > 0:
            available[token] -= 1
            taken += 1
    return taken


def resolve_markers(
    reference: TextReference, pieces: Sequence[TextPiece]
) -> tuple[list[str], list[tuple[str, ...]]]:
    """Choose a reading for every marker-shaped element.

    Returns the running-text tokens in output order and the marker elements, each
    as the tokens of it that were set apart, in output order. See "Choosing the
    reading" in the module docstring.
    """
    if not any(piece.n_markers for piece in pieces):
        return [token for piece in pieces for token in piece.tokens], []

    marked = [index for index, piece in enumerate(pieces) if piece.n_markers]
    # (b) how often each reference word may still be spelled
    room: Counter[str] = Counter(reference.all_words)
    room.update(reference.spare_words)
    for piece in pieces:
        if not piece.parts:
            room.subtract(_plain_words(piece))
    words = sorted(word for word, count in room.items() if count > 0)
    trie = Trie.of(words)
    total_markers = sum(pieces[index].n_markers for index in marked)
    other = total_markers + 1
    own_text = other * (len(marked) + 1)
    options: list[list[tuple[int, int]]] = []
    for index in marked:
        piece = pieces[index]
        rigid = any(not part.marker for part in piece.parts)
        weight = own_text if rigid else other
        reached = spelled(piece.word_lattice, trie)
        options.append(
            [(word, weight + piece.n_markers - apart) for word, apart in sorted(reached.items())]
        )
    placed = best_placement(options, [room[word] for word in words])

    readings: dict[int, tuple[bool, ...]] = {}
    for index, word in zip(marked, placed, strict=True):
        if word >= 0:
            kept = cheapest_reading(pieces[index].word_lattice, words[word])
            assert kept is not None  # spelled() found a reading that spells it
            readings[index] = kept

    available = Counter(reference.tokens)
    for piece in pieces:
        if not piece.parts:
            _take(available, piece.tokens)
    for index, kept in readings.items():
        _take(available, pieces[index].read(kept)[0])

    # (c) the other words with text of their own, in output order
    loose: list[int] = []
    for index in marked:
        piece = pieces[index]
        if index in readings:
            continue
        if not any(not part.marker for part in piece.parts):
            loose.append(index)
            continue
        best: tuple[tuple[int, int, int], tuple[bool, ...], tuple[str, ...]] | None = None
        for mask in _masks(piece.n_markers):
            tokens = _running(piece, mask)
            key = (-_hits(available, tokens), len(tokens), sum(not keep for keep in mask))
            if best is None or key < best[0]:
                best = (key, mask, tokens)
        assert best is not None
        readings[index] = best[1]
        _take(available, best[2])

    # (d) words made of marker-shaped elements only: token by token
    running_loose: dict[int, list[tuple[list[str], list[str]]]] = {}
    for index in loose:
        parts: list[tuple[list[str], list[str]]] = []
        for part in pieces[index].parts:
            if not part.marker:
                continue
            kept_tokens: list[str] = []
            apart_tokens: list[str] = []
            for token in tokens_of(part.text):
                if available[token] > 0:
                    available[token] -= 1
                    kept_tokens.append(token)
                else:
                    apart_tokens.append(token)
            parts.append((kept_tokens, apart_tokens))
        running_loose[index] = parts

    text: list[str] = []
    apart_by_element: dict[object, list[str]] = {}
    for index, piece in enumerate(pieces):
        if not piece.n_markers:
            text.extend(piece.tokens)
            continue
        keys = _element_keys(index, piece)
        if index in running_loose:
            for key, (kept_tokens, apart_tokens) in zip(keys, running_loose[index], strict=True):
                text.extend(kept_tokens)
                if apart_tokens:
                    apart_by_element.setdefault(key, []).extend(apart_tokens)
            continue
        kept = readings[index]
        tokens, apart = piece.read(kept)
        text.extend(tokens)
        groups = iter(apart)
        for key, keep in zip(keys, kept, strict=True):
            if not keep:
                apart_by_element.setdefault(key, []).extend(next(groups))
    return text, [tuple(group) for group in apart_by_element.values() if group]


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
