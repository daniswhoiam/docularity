"""``text_f1``: token-level precision, recall and F1 over the multiset of body tokens (SPEC 3.5).

Definition (scorer version 2.0.0)
---------------------------------
**The body alone** (policy 0.2 section 2.1, ADR 0022 A5 and A6). Headers, footers and
footnotes are scored by ``region_recall`` and ``footnote_recall``; output text that accounts
for them is neither rewarded nor penalized here. Which output text accounts for what is decided
by the allocation of ADR 0028 version 4.7 (decision D1, :mod:`docularity.scoring.allocation`):
whole occurrences of header, footer and footnote lines are identified (A1 to A3), the body takes
the ones it needs in full (B2, Q89 (c)), the others credit their requirements or are held, and
the body stream is read with steps (a) to (e) below (step T). With ``B`` the multiset of body
tokens and ``C`` the body stream's running tokens::

    matched = sum over t of min(C[t], B[t])
    n_output = matched + extra + counted
    precision = matched / n_output      recall = matched / |B|
    F1 = 2 * matched / (n_output + |B|)

``extra`` is what is left after the tokens of held copies, sanctioned merged-cell copies (C3),
repeated header and footer lines (C4) and partially credited stretches (C2) are taken out;
``counted`` is the set-apart tokens of marker elements beyond the allowance ``3n`` (C5: markers
inside found furniture, in absorbed copies with their back-links, and labels are free, Q95,
Q65 (b)). The metric applies to every document whose body has a token.

**Step T: reading the body stream.** What follows is the reading of 1.2.0 that ADR 0028 uses
as its step T, with T-i to T-v: the repeatable texts are the merged values only, the reference
of step (b) is the body's words, held header and footer copies are seen by the repetition
searches as decided tokens, and step (b) orders its criteria as T-iii lists them.
:func:`score` applies it to a text reference on its own, for the tests of step T.

Let R be the multiset of reference tokens. The output's visible text arrives as
whitespace-delimited words in output order (pieces,
:class:`docularity.scoring.candidate.TextPiece`). A word that contains
marker-shaped elements (elements with the markup and text of a footnote marker,
stated once in :mod:`docularity.scoring.html_dom`; a run of more than three
Unicode superscript digits is several elements of at most three digits each,
Q76) can be read in more than one way: each element's text kept in place, or set
apart. Once a reading is fixed, the output is a sequence C of running-text
tokens plus the text set apart, element by element, in output order.

**Scoring a reading.**

1. *Matching.* ``matched = sum over tokens t of min(C[t], R[t])``. Only running
   text can match. Text set apart as a marker never does.

2. *Markers* (policy section 2: "The reference marker in the body is optional
   and neither rewarded nor penalized"). A document whose ground truth has n
   footnotes (the output's own footnotes play no part) can carry up to three
   marker elements per footnote: the reference in the body, the label in front
   of the note, and a link back. Elements on headings and in table cells count
   here like any other (``heading_f1`` and the table metrics, which have no
   allowance, let them be free on any heading or cell: Q80). An element counts as a marker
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

A marker-shaped element may stand inside another (``<a href="#a1">2<sup>1</sup></a>``,
a linked number holding a footnote marker). The outer element is set apart as
a whole or kept, and if it is kept, the elements inside it are decided on their
own (Q58, ADR 0022 B6): that word reads "21", "2" or nothing, never "1". Where
the steps below count elements set apart, an element inside one set apart is
not counted again.

*Repetitions on all readings* (Q59, ADR 0022 B5). Steps (b) and (c) look for
whole occurrences of the repeatable texts of step 3 on all readings of the
words not yet decided. The output is taken as its running-text tokens in order,
each undecided word with marker-shaped elements as one entry that may stand for
any stretch of a repeatable text that one of its readings spells as a whole (a
word stands for a whole stretch, never for part of one with other text of its
own beside it). For each repeatable text, in the order of step 3 and with the
positions of earlier surplus occurrences masked as there: its occurrences among
decided tokens are found as in step 3; while they do not fill its allowance (the
reference's own occurrences plus the repetitions allowed), its occurrences that
need an undecided word are found left to right, not overlapping one another or
those already found (from each start the occurrence that ends first, then the
one using the fewest undecided words, then the one setting apart the fewest
elements), and taken in output order until the allowance is filled. The
occurrences taken beyond the reference's own number are *surplus*: in step (c)
the later ones in output order; in step (b) the later ones with the occurrences
among decided tokens counted first. Steps (b), (c) and 3 count the same own
number: how often the reference tokens hold the text. A header or footer text
the document carries more than once is in them once, so its further copies are
surplus everywhere, the document's own as well as those an engine adds, and
step 3 absorbs them all alike.

*Typed list labels* (policy section 2, ADR 0022 A4) are decided before
anything else. A label is a word of its own at the start of a list item or of a
line in a table cell, label-shaped and followed by more text on its line
(:mod:`docularity.scoring.labels`). It is read as content only where it spells
a word of the reference that the plain words (step a) leave over, one label per
such word in output order; then it is a plain word. Otherwise it is set apart,
and a label set apart is neither matched nor counted, in every document, with
or without footnotes, and never against the marker allowance of step 2. So a
list item that really begins with "(1)" keeps it, and a number an engine types
in front of an item costs nothing.

a. *Plain words.* A word without marker-shaped elements is running text as it
   stands.

b. *Words that spell a word of the reference.* The reference is also a sequence
   of words: each of its texts normalized and cut at whitespace, a footnote
   reference contributing nothing (``TextReference.words``). A word of the
   output *spells* a word of the reference if one of its readings, normalized as
   a whole, is that word. Every word of the reference can be spelled as often as
   it occurs in the reference, less the number of plain output words equal to
   it. The occurrences of repeatable texts are found first, on all readings,
   with every word with marker-shaped elements undecided. A plain word that lies
   wholly in a surplus occurrence is a copy and does not use up its word. A word
   with marker-shaped elements in a surplus occurrence has a *copy slot* of its
   own, for the stretch it stands for there; no other word may use it. (So the
   room a further copy of a header or footer text gives, whether the document
   carries it or an engine adds it, belongs to the words of that copy.) Words
   with marker-shaped elements are placed on the words they spell, within these
   numbers, or on their copy slot: the placement used places the most words that
   hold text other than marker-shaped elements, then the most other words, then
   uses the fewest copy slots, then keeps the most elements in the words it
   places (for the same words placed: sets apart the fewest), then places the
   most words on a stretch they stand for in an occurrence taken, whether or not
   any occurrence is surplus (:func:`docularity.scoring.matching.best_placement`,
   words in output order; among placements equal in all of these, the one
   reached by adding the words in output order, an earlier word keeping its
   place). So a copy slot is used only where it lets its word be placed that
   otherwise could not be, a repetition's copies do not crowd out a word the
   reference holds elsewhere, and where a footnote label or marker and a word of
   a repeated text spell the same word and keep as many elements, the word of
   the repeated text is placed on it and the label stays a marker. Standing in
   an occurrence decides only among placements that keep as many elements (a
   one-token repeatable text such as a merged cell "0" would otherwise draw a
   word "0" with a linked "1" away from the word "01" it stands for). A placed
   word takes the reading that spells its word and sets apart the fewest
   elements, keeping an earlier element rather than a later one.

c. *Sanctioned repetitions among the words left.* Before the remaining words
   are read, the occurrences of repeatable texts are found again, the placed
   words as placed. If the occurrences taken are more than the reference's own,
   each undecided word in one takes the reading that spells its stretch and sets
   apart the fewest elements, keeping an earlier element rather than a later
   one.

d. *Other words with text of their own, and other words with a marker-shaped
   element inside another,* in output order: of the readings that keep or set
   apart each of its marker-shaped elements, an element inside one set apart
   going with it (every combination if the word has at most
   :data:`MAX_TRIED_MARKERS` elements, otherwise all kept and all set apart),
   the one whose tokens match the most tokens of R not yet matched by (a) to (c)
   and earlier words of this step, then the one with the fewest tokens, then the
   one that sets apart the fewest elements, then the one that keeps earlier
   elements. Its matched tokens are used up.

e. *Other words made of marker-shaped elements only,* none inside another, in
   output order: each token of each element is running text if R still holds an
   unmatched token like it (which it then uses up), and is set apart otherwise.
   This is more lenient than deciding whole elements: an element such as
   ``[1]`` can contribute its ``1`` while its brackets are set apart. It is
   acceptable because the element then counts as a marker element (step 2), so
   its brackets cost precision once the document's markers are used up, and
   because the token it contributes matches a token the reference holds and
   nothing else accounts for. It is not applied across nesting: an element
   inside another would contribute its text while the outer one is set apart,
   a reading Q58 does not have (``9-<sup>1</sup>`` linked would read "1").

Why a tree's own reference rendering scores 1.0 (SPEC 3.6): every word of the
rendering is either a word of the reference, or such a word with footnote
markers glued to it or written with marker-shaped content (a linked letter, a
superscript digit, a linked number holding a marker), which spells it with the
markers set apart and the content kept, or a word made of footnote markers
alone. So placing every word on the reference word it stands for is a placement
that places every word with text of its own, as many others as can be placed,
uses copy slots only for the words of the further copies of a header or footer
text the document carries more than once (a rendering repeats a text beyond the
reference's own nowhere else, and no other word can take those slots), and uses
every reference word exactly as often as the numbers in (b) allow. Every
placement that (b) can choose is therefore that good: it places as many words
of each kind with as few copy slots and fills the same numbers, so the running
text is exactly R, and it sets apart no more elements
than the reference rendering's markers, at most two per footnote. Nothing is
left for (c) to (e), F1 is 1.0. Step (b) needs no search and no bound: whether a
word spells a reference word, or a stretch of a repeatable text, is decided on
the word's reading lattice (:mod:`docularity.scoring.lattice`) against a trie of
the words or the stretches, in time proportional to the word, and the placement
adds each word along a cheapest augmenting path.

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
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from docularity.scoring.candidate import TextPiece
from docularity.scoring.lattice import Trie, cheapest_reading, spelled
from docularity.scoring.matching import best_placement
from docularity.scoring.pieces import tokens_of
from docularity.scoring.records import MetricScore
from docularity.scoring.reference import Repeatable, TextReference
from docularity.scoring.tokens import is_punctuation

if TYPE_CHECKING:
    from docularity.scoring.allocation import Allocation
    from docularity.scoring.allocation_reference import AllocationReference

NAME: Final = "text_f1"
#: Bump on any change to the definition above.
VERSION: Final = "2.0.0"

#: Marker elements a footnote can come with: the reference in the body, the
#: label in front of the note, and a link back from the note.
MARKERS_PER_FOOTNOTE: Final = 3

#: A word with text of its own that spells no word of the reference is tried in
#: every reading if it has at most this many marker-shaped elements (step d).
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


def _plain_words(piece: TextPiece) -> list[tuple[int, int, str]]:
    """The words of a plain piece: the offset of its first token, its number of
    tokens, and the word."""
    sizes = piece.sizes or (1,) * len(piece.tokens)
    words: list[tuple[int, int, str]] = []
    start = 0
    for size in sizes:
        words.append((start, size, "".join(piece.tokens[start : start + size])))
        start += size
    return words


def _global(index: int, key: object) -> object:
    """An element key that is the same in every word the element reaches into:
    numbered elements are numbered in the whole output already."""
    return key if isinstance(key, int) else (index, key)


def _masks(count: int) -> list[tuple[bool, ...]]:
    """Readings tried in step (d), in the order that prefers keeping earlier elements."""
    if count > MAX_TRIED_MARKERS:
        return [(True,) * count, (False,) * count]
    return [
        tuple(not bit for bit in bits) for bits in itertools.product((False, True), repeat=count)
    ]


def _running(piece: TextPiece, inline: Sequence[bool]) -> tuple[str, ...]:
    """The running-text tokens of a word read with the elements ``inline`` names
    kept in place: the first half of :meth:`TextPiece.read`, without tokenizing
    the elements set apart, which step (d) does not look at."""
    return piece.running(inline)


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


# ---------------------------------------------------------------------------
# Repetitions on all readings (steps (b) and (c))
# ---------------------------------------------------------------------------

#: An entry of the stream of :func:`_stream`: a token, or an undecided word
#: (its piece index).
type _Entry = str | int

#: Where an entry comes from: (piece index, token offset), or (piece index, -1)
#: for an undecided word.
type _Key = tuple[int, int]

#: How an occurrence uses undecided words: (piece index, the stretch it spells).
type _Uses = tuple[tuple[int, str], ...]


def _is_punctuation_token(token: str) -> bool:
    return len(token) == 1 and is_punctuation(token)


def _stretches(
    repeatable: Sequence[Repeatable], longest: int, possible: AbstractSet[str]
) -> dict[str, list[tuple[int, int, int]]]:
    """Every stretch of a repeatable text that one word can spell as a whole.

    A word holds no whitespace, so it can stand for tokens ``start`` to ``end``
    of a repeatable text only if no two neighbouring tokens there are both other
    than punctuation (they would run together into one token). The stretch as a
    word is the tokens joined. Stretches that no word left can spell are left
    out: those longer than ``longest`` characters, and those with a character
    outside ``possible``. Returns, per such word, every (repeatable text, start,
    end) it stands for.
    """
    found: dict[str, list[tuple[int, int, int]]] = {}
    for number, item in enumerate(repeatable):
        pattern = item.tokens
        for start in range(len(pattern)):
            word = ""
            for end in range(start + 1, len(pattern) + 1):
                token = pattern[end - 1]
                if (
                    end - 1 > start
                    and not _is_punctuation_token(pattern[end - 2])
                    and not _is_punctuation_token(token)
                ):
                    break
                word += token
                if len(word) > longest or not set(token) <= possible:
                    break
                found.setdefault(word, []).append((number, start, end))
    return found


def _stream(
    pieces: Sequence[TextPiece], decided: dict[int, tuple[bool, ...]]
) -> tuple[list[_Entry], list[_Key]]:
    """The output as running-text tokens in order: plain words as they stand,
    words with marker-shaped elements as decided, and each undecided word as
    one entry. Also returns where each entry comes from."""
    entries: list[_Entry] = []
    keys: list[_Key] = []
    for index, piece in enumerate(pieces):
        if piece.n_markers and index not in decided:
            entries.append(index)
            keys.append((index, -1))
            continue
        tokens = piece.running(decided[index]) if piece.n_markers else piece.tokens
        entries.extend(tokens)
        keys.extend((index, offset) for offset in range(len(tokens)))
    return entries, keys


def _flexible(
    entries: Sequence[_Entry],
    pattern: Sequence[str],
    spans: dict[int, list[tuple[int, int, str, int]]],
    blocked: set[int],
) -> list[tuple[int, int, _Uses]]:
    """Occurrences of ``pattern`` that need an undecided word, left to right, not
    overlapping one another or the positions in ``blocked``.

    Each undecided word in an occurrence stands for a stretch of the pattern
    that it spells as a whole (``spans``: per word, (start, end, the stretch as a
    word, elements set apart)). Every entry of an occurrence stands for at least
    one token, so an occurrence starts at most ``len(pattern) - 1`` entries
    before an undecided word in it. From a start, every way through the entries
    is followed at once; the occurrence that ends first is taken, using the
    fewest undecided words, then setting apart the fewest elements. Returns
    (first entry, last entry, the words used and the stretches they spell).
    """
    size = len(pattern)
    starts = sorted(
        {
            start
            for position, entry in enumerate(entries)
            if isinstance(entry, int) and entry in spans
            for start in range(max(0, position - size + 1), position + 1)
        }
    )
    found: list[tuple[int, int, _Uses]] = []
    free_from = 0
    for start in starts:
        if start < free_from:
            continue
        #: tokens of the pattern accounted for -> (words used, elements set apart, uses)
        states: dict[int, tuple[int, int, _Uses]] = {0: (0, 0, ())}
        position = start
        while states and position < len(entries) and position not in blocked:
            entry = entries[position]
            following: dict[int, tuple[int, int, _Uses]] = {}
            for matched, (used, apart, uses) in states.items():
                if isinstance(entry, str):
                    if pattern[matched] == entry:
                        _offer(following, matched + 1, (used, apart, uses))
                    continue
                for begin, end, word, cost in spans.get(entry, ()):
                    if begin == matched:
                        _offer(following, end, (used + 1, apart + cost, (*uses, (entry, word))))
            complete = following.pop(size, None)
            if complete is not None:
                if complete[0]:
                    found.append((start, position, complete[2]))
                    free_from = position + 1
                break
            states = following
            position += 1
    return found


def _offer(
    states: dict[int, tuple[int, int, _Uses]], at: int, state: tuple[int, int, _Uses]
) -> None:
    known = states.get(at)
    if known is None or state[:2] < known[:2]:
        states[at] = state


def _spans(
    reference: TextReference, pieces: Sequence[TextPiece], undecided: Sequence[int]
) -> dict[int, dict[int, list[tuple[int, int, str, int]]]]:
    """Per repeatable text, per undecided word: the stretches of the text that
    the word spells as a whole, as (start, end, the stretch as a word, elements
    the cheapest reading that spells it sets apart)."""
    if not undecided:
        return {}
    automata = [pieces[index].word_lattice.automaton for index in undecided]
    longest = max(automaton.longest for automaton in automata)
    possible: set[str] = set()
    for automaton in automata:
        possible |= automaton.possible
    stretches = _stretches(reference.repeatable, longest, possible)
    words = sorted(stretches)
    trie = Trie.of(words)
    spans: dict[int, dict[int, list[tuple[int, int, str, int]]]] = {}
    for index in undecided:
        for number, apart in sorted(spelled(pieces[index].word_lattice, trie).items()):
            for item, start, end in stretches[words[number]]:
                spans.setdefault(item, {}).setdefault(index, []).append(
                    (start, end, words[number], apart)
                )
    return spans


@dataclass(frozen=True)
class _Occurrences:
    """What :func:`_repetitions` finds."""

    chosen: dict[int, tuple[bool, ...]]
    """With ``commit``: the reading of each undecided word of an occurrence taken."""
    repeated: set[_Key]
    """Tokens of the surplus occurrences, as (piece, token offset)."""
    copies: dict[int, str]
    """Each undecided word of a surplus occurrence, with the stretch it spells there."""
    members: dict[int, set[str]]
    """Each undecided word of any occurrence taken, with the stretches it spells there."""


def _repetitions(
    reference: TextReference,
    pieces: Sequence[TextPiece],
    decided: dict[int, tuple[bool, ...]],
    *,
    commit: bool,
    visible: AbstractSet[int] = frozenset(),
) -> _Occurrences:
    """Occurrences of repeatable texts on all readings of the undecided words
    ("Repetitions on all readings" in the module docstring).

    Without ``commit`` (step (b)) nothing is read: an occurrence the document
    carries itself (a header or footer text it holds more than once) counts with
    the reference's own, and the occurrences among plain tokens come first, so
    that a word with marker-shaped elements is a surplus copy only where the
    plain text does not already account for the reference's own. With
    ``commit`` (step (c)) every undecided word of an occurrence taken is read
    the way that spells its stretch, if the occurrences taken are more than the
    reference's own.
    """
    found = _Occurrences(chosen={}, repeated=set(), copies={}, members={})
    if not reference.repeatable:
        return found
    #: entries of the surplus occurrences found so far (see surplus_budget)
    masked: set[_Key] = set()
    undecided = [i for i, piece in enumerate(pieces) if piece.n_markers and i not in decided]
    spans = _spans(reference, pieces, undecided)
    entries, keys = _stream(pieces, decided)
    for number, item in enumerate(reference.repeatable):
        pattern = item.tokens
        size = len(pattern)
        own = item.in_reference
        allowance = None if item.extra is None else item.in_reference + item.extra
        view: list[str | None] = [
            entry if isinstance(entry, str) and keys[position] not in masked else None
            for position, entry in enumerate(entries)
        ]
        fixed = [
            start
            for start in find_occurrences(view, pattern)
            # ADR 0028 version 4.5: an occurrence lying wholly inside a held header or
            # footer occurrence (a visible piece) is that line's text, not a copy
            if not (
                keys[start][0] in visible
                and all(keys[start + k][0] == keys[start][0] for k in range(size))
            )
        ]
        flexible: list[tuple[int, int, _Uses]] = []
        if number in spans and (allowance is None or len(fixed) < allowance):
            blocked = {start + offset for start in fixed for offset in range(size)}
            blocked.update(
                position
                for position, token in enumerate(view)
                if token is None
                and (isinstance(entries[position], str) or keys[position] in masked)
            )
            flexible = _flexible(entries, pattern, spans[number], blocked)
        room = len(flexible) if allowance is None else max(0, allowance - len(fixed))
        plain: list[tuple[int, int, _Uses]] = [(start, start + size - 1, ()) for start in fixed]
        # Step (b) counts plain occurrences among the reference's own first.
        taken = plain + flexible[:room]
        occurrences = sorted(taken) if commit else taken
        for _, _, uses in occurrences:
            for index, word in uses:
                found.members.setdefault(index, set()).add(word)
        if len(occurrences) <= own:
            continue
        surplus = occurrences[own:allowance]
        if commit:
            for _, _, uses in occurrences:
                for index, word in uses:
                    kept = cheapest_reading(pieces[index].word_lattice, word)
                    assert kept is not None  # spelled() found a reading that spells it
                    found.chosen[index] = kept
        for first, final, uses in surplus:
            found.copies.update(uses)
            for position in range(first, final + 1):
                index, offset = keys[position]
                masked.add((index, offset))
                if offset >= 0:
                    found.repeated.add((index, offset))
                elif commit:
                    count = len(pieces[index].running(found.chosen[index]))
                    masked.update((index, token) for token in range(count))
        if commit and any(uses for _, _, uses in occurrences):
            entries, keys = _stream(pieces, {**decided, **found.chosen})
    return found


#: How one piece is read: its running tokens, and each element set apart with its tokens.
type PieceReading = tuple[tuple[str, ...], tuple[tuple[object, tuple[str, ...]], ...]]


def resolve_markers(
    reference: TextReference, pieces: Sequence[TextPiece]
) -> tuple[list[str], list[tuple[str, ...]]]:
    """Choose a reading for every marker-shaped element.

    Returns the running-text tokens in output order and the marker elements, each
    as the tokens of it that were set apart, in output order. See "Choosing the
    reading" in the module docstring.
    """
    readings = read_pieces(reference, pieces)
    text = [token for running, _ in readings for token in running]
    apart_by_element: dict[object, list[str]] = {}
    for index, (_, apart) in enumerate(readings):
        for key, group in apart:
            apart_by_element.setdefault(_global(index, key), []).extend(group)
    return text, [tuple(group) for group in apart_by_element.values() if group]


def read_pieces(
    reference: TextReference,
    pieces: Sequence[TextPiece],
    visible: AbstractSet[int] = frozenset(),
) -> list[PieceReading]:
    """Steps (a) to (e) of "Choosing the reading", piece by piece (ADR 0028, step T).

    ``visible`` names plain pieces that the searches for repetitions see as decided tokens
    but that are not read as running text (ADR 0028 T-ii: held occurrences of header and
    footer lines); their reading is empty.
    """
    if not any(piece.n_markers for piece in pieces):
        return [
            ((), ()) if index in visible else (piece.tokens, ())
            for index, piece in enumerate(pieces)
        ]

    marked = [index for index, piece in enumerate(pieces) if piece.n_markers]
    # (b) how often each reference word may still be spelled: occurrences of
    # repeatable texts on all readings, beyond what the document carries itself,
    # are copies the output adds
    found = _repetitions(reference, pieces, {}, commit=False, visible=visible)
    room: Counter[str] = Counter(reference.all_words)
    for index, piece in enumerate(pieces):
        if not piece.parts and index not in visible:
            room.subtract(
                word
                for start, size, word in _plain_words(piece)
                if not all(
                    (index, offset) in found.repeated for offset in range(start, start + size)
                )
            )
    words = sorted(word for word, count in room.items() if count > 0)
    kinds = {word: number for number, word in enumerate(words)}
    copy_words = sorted(found.copies)
    copy_kinds = {index: len(words) + number for number, index in enumerate(copy_words)}
    names = sorted({*words, *found.copies.values()})
    trie = Trie.of(names)
    # Weights in order of importance: words with text of their own placed, other
    # words placed, copy slots not used, elements kept, words placed on a stretch
    # they stand for in an occurrence of a repeatable text.
    # ADR 0028 T-iii, in this order: words with text of their own placed, other words
    # placed, copy slots not used, marker-only words placed on a stretch they stand for in
    # an occurrence taken, elements kept, words with text of their own placed on such a
    # stretch; the last tie is best_placement's order.
    total_markers = sum(pieces[index].n_markers for index in marked)
    per_kept = len(marked) + 1
    per_marker_only = (total_markers + 1) * per_kept
    per_copy = (len(marked) + 1) * per_marker_only
    other = (len(marked) + 1) * per_copy
    own_text = other * (len(marked) + 1)
    options: list[list[tuple[int, int]]] = []
    for index in marked:
        piece = pieces[index]
        rigid = any(not part.marker for part in piece.parts)
        weight = own_text if rigid else other
        stands_for = found.members.get(index, set())
        choices: list[tuple[int, int]] = []
        for number, apart in sorted(spelled(piece.word_lattice, trie).items()):
            name = names[number]
            on_stretch = name in stands_for
            profit = (
                weight
                + per_kept * (piece.n_markers - apart)
                + (per_marker_only if on_stretch and not rigid else 0)
                + (1 if on_stretch and rigid else 0)
            )
            if name in kinds:
                choices.append((kinds[name], profit))
            if index in copy_kinds and found.copies[index] == name:
                choices.append((copy_kinds[index], profit - per_copy))
        options.append(choices)
    capacity = [room[word] for word in words] + [1] * len(copy_words)
    placed = best_placement(options, capacity)

    readings: dict[int, tuple[bool, ...]] = {}
    for index, kind in zip(marked, placed, strict=True):
        if kind >= 0:
            word = words[kind] if kind < len(words) else found.copies[index]
            kept = cheapest_reading(pieces[index].word_lattice, word)
            assert kept is not None  # spelled() found a reading that spells it
            readings[index] = kept

    # (c) surplus occurrences of repeatable texts, on the readings of the words left
    readings.update(_repetitions(reference, pieces, readings, commit=True, visible=visible).chosen)

    available = Counter(reference.tokens)
    for index, piece in enumerate(pieces):
        if not piece.parts and index not in visible:
            _take(available, piece.tokens)
    for index, kept in readings.items():
        _take(available, pieces[index].running(kept))

    # (d) the other words with text of their own, or with an element inside
    # another, in output order
    loose: list[int] = []
    for index in marked:
        piece = pieces[index]
        if index in readings:
            continue
        if not any(not part.marker for part in piece.parts) and all(
            len(path) <= 1 for path in piece.paths
        ):
            loose.append(index)
            continue
        best: tuple[tuple[int, int, int], tuple[bool, ...], tuple[str, ...]] | None = None
        for mask in _masks(piece.n_markers):
            tokens = _running(piece, mask)
            key = (-_hits(available, tokens), len(tokens), piece.set_apart(mask))
            if best is None or key < best[0]:
                best = (key, mask, tokens)
        assert best is not None
        readings[index] = best[1]
        _take(available, best[2])

    # (e) words made of marker-shaped elements only, none inside another: token
    # by token
    running_loose: dict[int, list[tuple[object, list[str], list[str]]]] = {}
    for index in loose:
        elements: list[tuple[object, list[str], list[str]]] = []
        for key, raw in pieces[index].outermost():
            kept_tokens: list[str] = []
            apart_tokens: list[str] = []
            for token in tokens_of(raw):
                if available[token] > 0:
                    available[token] -= 1
                    kept_tokens.append(token)
                else:
                    apart_tokens.append(token)
            elements.append((key, kept_tokens, apart_tokens))
        running_loose[index] = elements

    result: list[PieceReading] = []
    for index, piece in enumerate(pieces):
        if index in visible:
            result.append(((), ()))
        elif not piece.n_markers:
            result.append((piece.tokens, ()))
        elif index in running_loose:
            running: list[str] = []
            apart_groups: list[tuple[object, tuple[str, ...]]] = []
            for key, kept_tokens, apart_tokens in running_loose[index]:
                running.extend(kept_tokens)
                if apart_tokens:
                    apart_groups.append((key, tuple(apart_tokens)))
            result.append((tuple(running), tuple(apart_groups)))
        else:
            tokens, apart = piece.read_elements(readings[index])
            result.append((tokens, tuple(apart)))
    return result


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


def read_labels(reference: TextReference, pieces: Sequence[TextPiece]) -> list[TextPiece]:
    """Decide every typed list label ("Typed list labels" in the module docstring).

    A label that spells a reference word the plain words leave over becomes a
    plain word; every other label is set apart, which leaves nothing to count.
    """
    if not any(piece.label for piece in pieces):
        return list(pieces)
    room: Counter[str] = Counter(reference.all_words)
    for piece in pieces:
        if not piece.parts:
            room.subtract(word for _, _, word in _plain_words(piece))
    decided: list[TextPiece] = []
    for piece in pieces:
        if not piece.label:
            decided.append(piece)
            continue
        tokens = piece.inline_tokens
        word = "".join(tokens)
        if room[word] > 0:
            room[word] -= 1
            decided.append(TextPiece(tokens=tokens, sizes=(len(tokens),)))
    return decided


def applies_to_body(reference: AllocationReference) -> bool:
    """The metric applies to every document whose body has a token (ADR 0028 C, Result)."""
    return len(reference.body.tokens) > 0


def score_body(reference: AllocationReference, allocation: Allocation) -> MetricScore:
    """``text_f1`` on the body alone, from the allocation of body and furniture (ADR 0028,
    step C): ``n_output = matched + extra + counted``."""
    if not applies_to_body(reference):
        return MetricScore(value=None)
    matched = sum(allocation.matched.values())
    n_output = allocation.n_output
    n_reference = allocation.n_reference
    precision = matched / n_output if n_output else 0.0
    return MetricScore(
        value=2 * matched / (n_output + n_reference),
        precision=precision,
        recall=matched / n_reference,
        counts={
            "matched": matched,
            "reference": n_reference,
            "output": n_output,
            "extra": sum(allocation.extra.values()),
            "neutral": sum(allocation.neutral.values()),
            "credited": sum(allocation.credited.values()),
            "markers_counted": allocation.counted,
        },
    )


def score(reference: TextReference, pieces: Sequence[TextPiece]) -> MetricScore:
    """Score a text view against a text reference with steps 1 to 4 and (a) to (e) alone,
    without the allocation of body and furniture (the reading of step T, for its tests)."""
    if not applies(reference):
        return MetricScore(value=None)
    text_tokens, marker_elements = resolve_markers(reference, read_labels(reference, pieces))
    return score_tokens(reference, text_tokens, marker_elements)
