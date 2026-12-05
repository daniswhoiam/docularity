"""Body and furniture: how output text is allocated (ADR 0028, decision D1).

``text_f1`` reads the body alone; ``region_recall`` and ``footnote_recall`` read the headers,
footers and footnotes (policy 0.2, section 2.1). All three come from one allocation of the
output's text, computed here once per document. The definition is ADR 0028 version 4.7,
section 2; each step below names its rule (A1, A4, B2, C3, ...), the version that changed it
where that matters, and the decision it implements.

The allocation report (:class:`Allocation`) is an internal interface for the tests of ADR
0028 section 3.6; nothing of it enters a score record.

Simplifications (stated):

* a marker-shaped element whose text holds whitespace reaches into several words; each
  word's part of it is treated as an element of that word alone;
* O3's cut on a reading that keeps an element (version 4.3, worded as built in 4.6) is taken
  only at a boundary that is also a boundary of the word's set-apart tokens, and not in words
  with nested elements or more than ``MAX_TRIED_MARKERS`` elements;
* overlaps between a reading cut and a set-apart cut of the same word are not checked in A3's
  cover (no such shape has been found).
"""

from __future__ import annotations

import functools
import itertools
import unicodedata
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from fractions import Fraction
from typing import Final, NamedTuple

from docularity.scoring.allocation_reference import (
    MARKER_ONLY,
    AllocationReference,
    CopyLine,
    label_shape,
)
from docularity.scoring.candidate import OutputBlock
from docularity.scoring.html_dom import _BACKREF_TEXT  # pyright: ignore[reportPrivateUsage]
from docularity.scoring.lattice import Trie, cheapest_reading, spelled
from docularity.scoring.metrics.text_f1 import (
    MAX_TRIED_MARKERS,
    PieceReading,
    _masks,  # pyright: ignore[reportPrivateUsage]
    _stretches,  # pyright: ignore[reportPrivateUsage]
    find_occurrences,
    read_pieces,
)
from docularity.scoring.normalize import compose_text, is_default_ignorable, normalize_text
from docularity.scoring.pieces import TextPiece, tokens_of
from docularity.scoring.reference import Repeatable, TextReference
from docularity.scoring.tokens import is_punctuation

#: B2 (a) tries every reading of an occurrence's marker words up to this many in all.
MAX_CLAIM_READINGS: Final = 4096

# ---------------------------------------------------------------------------
# The output, word by word (O1 to O3)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _Word:
    piece: TextPiece
    apart: tuple[str, ...]
    """Running tokens of the set-apart reading (O2)."""
    marker: bool
    marker_only: bool
    attach: tuple[int, ...]
    """For each element (in ``piece.elements`` order), the set-apart token it belongs to
    (O3: the token directly before it, or the word's first token)."""
    label_piece: bool
    """A typed list label (ADR 0022 A4), read as a plain word until step T (T-v)."""


def _word(piece: TextPiece) -> _Word:
    if piece.label:
        return _Word(piece, piece.inline_tokens, False, False, (), True)
    if not piece.parts:
        return _Word(piece, piece.tokens, False, False, (), False)
    attach: list[int] = []
    kept_text = ""
    seen: set[object] = set()
    for part, path in zip(piece.parts, piece.paths, strict=True):
        if path:
            for key in path:
                if key not in seen:
                    seen.add(key)
                    before = len(tokens_of(kept_text))
                    attach.append(max(0, before - 1))
        else:
            kept_text += part.text
    marker_only = not any(not part.marker for part in piece.parts)
    return _Word(piece, piece.tokens, True, marker_only, tuple(attach), False)


@dataclass(frozen=True)
class _Atom:
    word: int
    offset: int
    """The set-apart token's index in its word; -1 for a word with no running token."""


@dataclass
class _Block:
    number: int
    words: list[_Word]
    in_cell: bool
    atoms: list[_Atom] = field(default_factory=list[_Atom])
    first_atom: list[int] = field(default_factory=list[int])

    def __post_init__(self) -> None:
        for index, word in enumerate(self.words):
            self.first_atom.append(len(self.atoms))
            if word.apart:
                self.atoms.extend(_Atom(index, k) for k in range(len(word.apart)))
            else:
                self.atoms.append(_Atom(index, -1))
        self.first_atom.append(len(self.atoms))

    def word_range(self, word: int) -> range:
        return range(self.first_atom[word], self.first_atom[word + 1])


# ---------------------------------------------------------------------------
# Occurrences (A1)
# ---------------------------------------------------------------------------


@dataclass
class Occurrence:
    """An identified whole occurrence of a line text (A1)."""

    line: int
    block: int
    start: int
    """First atom."""
    end: int
    """One past the last atom."""
    readings: dict[int, tuple[bool, ...]]
    """Whole marker words read otherwise than all set apart: word -> kept flags."""
    kept: int
    """Elements kept (read as content) by the tentative reading."""
    cost: tuple[int, int, tuple[int, ...]]
    label: int | None = None
    """The word that labels it (A2), or None."""
    role: str = "intact"
    """intact, dropped, claimed-a, claimed-b, credited, held."""
    claim_reading: dict[int, tuple[bool, ...]] | None = None
    alternative: Occurrence | None = None
    """In a two-way block (A3, version 4.2): the other reading of the same block."""
    copy_of: int | None = None
    """B3b: the requirement whose span this copy-line occurrence helped to cover."""
    in_copy: bool = False
    """A4 (version 4.4): the occurrence lies in a surplus copy's cell and is part of the copy."""
    head: _ReadingCut | None = None
    """O3 (version 4.3): the occurrence begins inside this word, on a reading cut."""
    tail: _ReadingCut | None = None
    """O3 (version 4.3): the occurrence ends inside this word, on a reading cut."""

    def atoms(self) -> range:
        return range(self.start, self.end)


def _line_spans(
    blocks: Sequence[_Block], lines: Sequence[tuple[str, ...]]
) -> dict[tuple[int, int], list[tuple[int, int, int, int, tuple[bool, ...]]]]:
    """Per (block, word) of a marker word: every (line, start, end, elements set apart, kept
    flags) such that one reading of the whole word spells tokens start..end of the line."""
    words = [(b.number, w, word) for b in blocks for w, word in enumerate(b.words) if word.marker]
    if not words or not lines:
        return {}
    automata = [word.piece.word_lattice.automaton for _, _, word in words]
    longest = max(automaton.longest for automaton in automata)
    possible: set[str] = set()
    for automaton in automata:
        possible |= automaton.possible
    repeatables = [Repeatable(tokens=line, extra=None, in_reference=0) for line in lines]
    stretches = _stretches(repeatables, longest, possible)
    names = sorted(stretches)
    trie = Trie.of(names)
    spans: dict[tuple[int, int], list[tuple[int, int, int, int, tuple[bool, ...]]]] = {}
    for block, index, word in words:
        lattice = word.piece.word_lattice
        for number, apart in sorted(spelled(lattice, trie).items()):
            mask = cheapest_reading(lattice, names[number])
            if mask is None:
                continue
            for line, start, end in stretches[names[number]]:
                spans.setdefault((block, index), []).append((line, start, end, apart, mask))
    return spans


def _element_pieces(word: _Word, low: int, high: int) -> tuple[int, int]:
    """For a piece of a marker word holding set-apart tokens low..high: (1 if it holds an
    element, else 0) and the number of its elements."""
    count = sum(1 for token in word.attach if low <= token < high or (high == low == 0))
    return (1 if count else 0), count


@dataclass(frozen=True)
class _ReadingCut:
    """O3 (version 4.3): a marker word cut at a token boundary of a reading that keeps an
    element.

    The occurrence holds one side, read on that reading; the other side is read with its
    elements set apart. A cut is taken only where the occurrence's side keeps an element: a
    side that keeps none is a cut on the set-apart reading, which the atoms already give, and
    reading it so leaves no kept reference in the other side (see the module docstring)."""

    word: int
    tail: bool
    """True: the occurrence holds the left side and ends here; False: the right side, and the
    occurrence begins here."""
    tokens: tuple[str, ...]
    """The occurrence's side, on the reading."""
    rest: tuple[str, ...]
    """The other side, its elements set apart."""
    n_left: int
    """Set-apart tokens (atoms) of the word left of the cut."""
    elements: frozenset[int]
    """The elements on the occurrence's side (``piece.elements`` numbers)."""
    kept: int
    apart: int
    keeps: tuple[int, ...]
    """Per element on the occurrence's side, in order: 0 if kept, 1 if set apart (A1's last
    criterion)."""
    only: bool
    """The occurrence's side holds no token of the word's own text (Q102)."""


@dataclass(frozen=True)
class _LineEnds:
    """The line texts by their first and their last token: what O3 needs to know of them to
    build only the reading cuts that A1 can use (ADR 0034)."""

    by_first: dict[str, list[tuple[str, ...]]]
    by_last: dict[str, list[tuple[str, ...]]]
    longest: int

    def begins(self, tokens: tuple[str, ...]) -> bool:
        """``tokens`` (not empty) are the first tokens of some line text."""
        return any(line[: len(tokens)] == tokens for line in self.by_first.get(tokens[0], ()))

    def ends(self, tokens: tuple[str, ...]) -> bool:
        """``tokens`` (not empty) are the last tokens of some line text."""
        return any(
            len(line) >= len(tokens) and line[len(line) - len(tokens) :] == tokens
            for line in self.by_last.get(tokens[-1], ())
        )


def _line_ends(lines: Sequence[tuple[str, ...]]) -> _LineEnds:
    by_first: dict[str, list[tuple[str, ...]]] = {}
    by_last: dict[str, list[tuple[str, ...]]] = {}
    for line in lines:
        if line:
            by_first.setdefault(line[0], []).append(line)
            by_last.setdefault(line[-1], []).append(line)
    return _LineEnds(by_first, by_last, max((len(line) for line in lines), default=0))


def _reading_cuts(index: int, word: _Word, ends: _LineEnds) -> tuple[_ReadingCut, ...]:
    """O3: every cut of a marker word at a token boundary of a reading that keeps an element
    on the occurrence's side, with the other side's elements set apart. A boundary that
    falls inside a token of the set-apart reading is not taken (stated simplification), nor
    are words with nested elements or more than ``MAX_TRIED_MARKERS`` elements.

    Only the cuts A1 can use are built (ADR 0034). A cut is used nowhere but in A1
    (``_find`` and ``_from``), which takes one that begins an occurrence only if its tokens
    begin the line text sought, and one that ends an occurrence only if its tokens end it;
    a cut that fits no line text never yields an occurrence, and leaving it out changes no
    other cut (cuts are kept per side and tokens). A cut at size ``s`` of a reading has the
    reading's first ``s`` tokens on its left and the rest on its right, so the sizes worth
    trying are known from the reading before any boundary is sought. The boundary of each
    size is the last position whose left text has that many tokens, as before; the counts
    come from :class:`_PrefixTokens` as the scan appends characters, instead of tokenizing
    every prefix."""
    piece = word.piece
    if not word.marker or word.label_piece or piece.n_markers > MAX_TRIED_MARKERS:
        return ()
    if any(len(path) > 1 for path in piece.paths) or not ends.by_first:
        return ()
    numbers = {key: number for number, key in enumerate(piece.elements)}
    owner = [numbers[path[0]] if path else -1 for path in piece.paths]
    texts = [part.text for part in piece.parts]
    cuts: dict[tuple[bool, tuple[str, ...], int], _ReadingCut] = {}
    count = piece.n_markers
    for mask in itertools.product((True, False), repeat=count):
        if not any(mask):
            continue
        reading = piece.read(mask)[0]
        tails = {
            size
            for size in range(1, min(len(reading), ends.longest + 1))
            if ends.ends(reading[:size])
        }
        heads = {
            size
            for size in range(max(1, len(reading) - ends.longest), len(reading))
            if ends.begins(reading[size:])
        }
        if not tails and not heads:
            continue
        boundaries = _last_positions(texts, owner, mask, tails | heads)
        for size, (part, offset) in sorted(boundaries.items()):
            kept_left, kept_right, plain_left, plain_right, left_side = _sides(
                texts, owner, mask, part, offset
            )
            left, right = tokens_of(kept_left), tokens_of(kept_right)
            if left + right != reading:
                continue
            apart_left, apart_right = tokens_of(plain_left), tokens_of(plain_right)
            if apart_left + apart_right != word.apart:
                continue  # the boundary falls inside a token of the set-apart reading
            right_side = frozenset(range(count)) - left_side
            for tail, side, other in (
                (True, left_side, right_side),
                (False, right_side, left_side),
            ):
                if size not in (tails if tail else heads):
                    continue  # A1 cannot use it
                if not any(mask[e] for e in side) or any(mask[e] for e in other):
                    continue
                order = sorted(side)
                cut = _ReadingCut(
                    word=index,
                    tail=tail,
                    tokens=left if tail else right,
                    rest=apart_right if tail else apart_left,
                    n_left=len(apart_left),
                    elements=side,
                    kept=sum(1 for e in side if mask[e]),
                    apart=sum(1 for e in side if not mask[e]),
                    keeps=tuple(0 if mask[e] else 1 for e in order),
                    only=not (apart_left if tail else apart_right),
                )
                key = (tail, cut.tokens, size)
                known = cuts.get(key)
                if known is None or (cut.apart, cut.keeps) < (known.apart, known.keeps):
                    cuts[key] = cut
    return tuple(cuts.values())


def _last_positions(
    texts: Sequence[str], owner: Sequence[int], mask: tuple[bool, ...], wanted: set[int]
) -> dict[int, tuple[int, int]]:
    """For each token count in ``wanted``, the last position (part, character offset) at
    which the word's text left of it, elements kept as ``mask`` says, has that many tokens.
    The positions are O3's: the start of every part, every character boundary inside a part
    that is not an element, and the end of the word."""
    counter = _PrefixTokens()
    last: dict[int, tuple[int, int]] = {}
    for part, text in enumerate(texts):
        if counter.count in wanted:
            last[counter.count] = (part, 0)
        if owner[part] < 0:
            for offset in range(1, len(text)):
                counter.append(text[offset - 1])
                if counter.count in wanted:
                    last[counter.count] = (part, offset)
            if text:
                counter.append(text[-1])
        elif mask[owner[part]]:
            for char in text:
                counter.append(char)
    if counter.count in wanted:
        last[counter.count] = (len(texts), 0)
    return last


def _sides(
    texts: Sequence[str], owner: Sequence[int], mask: tuple[bool, ...], part: int, offset: int
) -> tuple[str, str, str, str, frozenset[int]]:
    """A cut of a marker word at a position: the kept text on each side (elements kept as
    ``mask`` says), the plain text on each side, and the elements on the left. An element at
    the position goes to the right."""
    kept_left = kept_right = plain_left = plain_right = ""
    left_elements: set[int] = set()
    for number, text in enumerate(texts):
        element = owner[number]
        if number < part:
            before, after = text, ""
        elif number == part and offset and element < 0:
            before, after = text[:offset], text[offset:]
        else:
            before, after = "", text
        if element >= 0:
            if before:
                left_elements.add(element)
            if mask[element]:
                kept_left += before
                kept_right += after
        else:
            kept_left += before
            kept_right += after
            plain_left += before
            plain_right += after
    return kept_left, kept_right, plain_left, plain_right, frozenset(left_elements)


class _PrefixTokens:
    """``len(tokens_of(text))`` of a text that grows by one character at a time (ADR 0034).

    The tokens of a text depend on it only through ``compose_text``, and then only on which
    characters are whitespace or punctuation (the tokenizer): the count is a left-to-right
    reading of the composed text, which keeps the count and the class of the last composed
    character. A text splits at a character ``c`` that appends plainly
    (:func:`_appends_plainly`): ``compose_text(x + c + z) == compose_text(x) +
    compose_text(c + z)`` for every ``x`` and ``z``. So the counter keeps a mark, the state
    of the reading just before the last such character and that character's place. A
    character that appends plainly moves the mark to itself, and its composed form is read
    on. After any other character, only the text from the mark on is composed again and
    read on from the mark's state. Text in which characters that append plainly keep
    coming (decomposed accents and Hangul jamo after their letters) costs linear time; only
    a long run with none of them is composed again at each of its characters."""

    def __init__(self) -> None:
        self._text: list[str] = []
        self.count = 0
        self._last = _SPACE
        self._mark = (0, _SPACE, 0)
        """(count, class of the last composed character, place in the text) just before the
        last character that appended plainly; the start of the text before there is one."""

    def append(self, char: str) -> None:
        form = _appended_form(char)
        if form is None:
            self._text.append(char)
            self.count, self._last, start = self._mark
            form = compose_text("".join(self._text[start:]))
        else:
            self._mark = (self.count, self._last, len(self._text))
            self._text.append(char)
        for composed in form:
            if composed.isspace():
                self._last = _SPACE
            elif is_punctuation(composed):
                self.count += 1
                self._last = _PUNCTUATION
            else:
                if self._last != _WORD:
                    self.count += 1
                self._last = _WORD


_SPACE: Final = 0
_PUNCTUATION: Final = 1
_WORD: Final = 2


@functools.lru_cache(maxsize=8192)
def _appended_form(char: str) -> str | None:
    """``compose_text(char)`` if ``char`` appends plainly, else None.

    The cache holds 8,192 characters. That is more than the distinct characters of a long
    document in any script (a long Chinese or Japanese text uses a few thousand), so a
    document's characters are each computed about once. Full, it takes about 1.9 MB (8,192
    CJK characters, measured; unbounded, all 1,114,112 code points took 204 MB), however
    many outputs one process scores. A character pushed out is only computed again."""
    return compose_text(char) if _appends_plainly(char) else None


def _appends_plainly(char: str) -> bool:
    """True if ``compose_text(x + char + z) == compose_text(x) + compose_text(char + z)`` for
    every ``x`` and ``z``. ASCII does (``tests/scoring/test_allocation_speed.py`` checks the
    Unicode database for it); any other character is decided by :func:`_plainly_by_data`."""
    return char.isascii() or _plainly_by_data(char)


def _plainly_by_data(char: str) -> bool:
    """The sufficient condition of ADR 0034 for appending plainly, from the Unicode database:
    ``char`` is not default-ignorable (removal is per character), NFC leaves it as it is, and
    the first character ``s`` of its full canonical decomposition is a starter that is never
    the second character of a canonical decomposition mapping.

    Why that splits ``compose_text(x + char + z)`` at ``char``: decomposition is per
    character. Canonical reordering only swaps adjacent non-starters, so it never moves
    anything across the starter ``s``. Canonical composition joins a character only to the
    last starter before it, as the second character of a primary composite, and the pairs of
    primary composites are single-level canonical decomposition mappings of two characters
    (and the Hangul rules), which is where :func:`_second_characters` takes its set from. So
    ``s`` is never joined to the text before it, every character after ``s`` finds its last
    starter at ``s`` or later, and the text from ``s`` on composes as it does alone. The
    character map is per character."""
    if is_default_ignorable(char) or unicodedata.normalize("NFC", char) != char:
        return False
    first = unicodedata.normalize("NFD", char)[0]
    return unicodedata.combining(first) == 0 and first not in _second_characters()


@functools.cache
def _second_characters() -> frozenset[str]:
    """Every character that comes after the first in a canonical decomposition mapping of the
    interpreter's Unicode database, and the Hangul vowels and trailing consonants (Hangul
    syllables compose by rule, not by mapping)."""
    second: set[str] = set()
    for code in range(0x110000):
        mapping = unicodedata.decomposition(chr(code))
        if mapping and not mapping.startswith("<"):
            second.update(chr(int(part, 16)) for part in mapping.split()[1:])
    second.update(chr(code) for code in range(0x1161, 0x1176))
    second.update(chr(code) for code in range(0x11A8, 0x11C3))
    return frozenset(second)


#: A candidate occurrence of A1: (end key, end atom, cost, readings, kept, only, tail cut).
type _Candidate = tuple[
    tuple[int, int, int],
    int,
    tuple[int, int, tuple[int, ...]],
    dict[int, tuple[bool, ...]],
    int,
    bool,
    _ReadingCut | None,
]


def _find(
    block: _Block,
    line_number: int,
    line: tuple[str, ...],
    spans: dict[tuple[int, int], list[tuple[int, int, int, int, tuple[bool, ...]]]],
    cuts: dict[int, tuple[_ReadingCut, ...]],
    *,
    after_label: bool = False,
) -> list[Occurrence]:
    """A1 for one line text in one block: left to right from the first token where one
    begins, not overlapping one another.

    ``after_label``: the line is a footnote's first line and the block's first word has a
    label shape, so an occurrence that begins at the second word fills its block for Q102
    (version 4.6, finding 6).

    Positions are keys (word, set-apart tokens before, kind): a reading cut that begins an
    occurrence (kind 0) comes before the set-apart token at the same place (kind 2); an
    occurrence that ends on a set-apart cut (kind 1) keeps the elements attached to its last
    token, so the next may begin only at the following token."""
    points: dict[tuple[int, int, int], list[tuple[int, _ReadingCut | None]]] = {}
    for index in range(len(block.words)):
        for cut in cuts.get(index, ()):
            if not cut.tail:
                points.setdefault((index, cut.n_left, 0), []).append(
                    (block.first_atom[index] + cut.n_left, cut)
                )
        for atom in block.word_range(index):
            key = (index, max(0, block.atoms[atom].offset), 2)
            points.setdefault(key, []).append((atom, None))
    found: list[Occurrence] = []
    frontier = (-1, 0, 0)
    last = (len(block.words), 0, 0)
    for key in sorted(points):
        if key < frontier:
            continue
        candidates: list[tuple[_Candidate, int, _ReadingCut | None]] = []
        for atom, head in points[key]:
            candidates.extend(
                (candidate, atom, head)
                for candidate in _from(block, atom, head, line_number, line, spans, cuts)
            )
        if not candidates:
            continue
        best, start, head = min(candidates, key=lambda item: (item[0][0], item[0][2]))
        end_key, end, cost, readings, kept, only, tail = best
        fills = end_key == last and (key == (0, 0, 2) or (after_label and key == (1, 0, 2)))
        if only and not fills:
            continue  # Q102: an occurrence of kept elements only counts if it fills its block
        found.append(
            Occurrence(
                line_number,
                block.number,
                start,
                end,
                dict(readings),
                kept,
                cost,
                head=head,
                tail=tail,
            )
        )
        frontier = end_key
    return found


def _from(
    block: _Block,
    start: int,
    head: _ReadingCut | None,
    line_number: int,
    line: tuple[str, ...],
    spans: dict[tuple[int, int], list[tuple[int, int, int, int, tuple[bool, ...]]]],
    cuts: dict[int, tuple[_ReadingCut, ...]],
) -> list[_Candidate]:
    """Every complete occurrence that begins at atom ``start`` (or at the reading cut
    ``head``). A1 takes the one that ends first, then uses the fewest pieces holding an
    element, then sets apart the fewest elements, then keeps earlier elements.

    Later words are read only while a partial occurrence can still continue (ADR 0034). A
    state enters ``frontier`` only through ``offer``: before the loop over later words at the
    word after the first, and inside it, while the states at word ``current`` are extended, at
    ``current + 1``. So once no state lies at or past ``current``, every later word has no
    states, its turn of the loop does nothing, and ``complete`` is final. Stopping there
    returns the same list as reading every word to the end of the block."""
    complete: list[_Candidate] = []
    # states at a word start: (word, matched) -> best (cost, readings, kept, only)
    frontier: dict[
        tuple[int, int],
        tuple[tuple[int, int, tuple[int, ...]], dict[int, tuple[bool, ...]], int, bool],
    ] = {}
    size = len(line)
    reach = -1  # the furthest word at which a state stands

    def offer(
        key: tuple[int, int],
        cost: tuple[int, int, tuple[int, ...]],
        readings: dict[int, tuple[bool, ...]],
        kept: int,
        only: bool,
    ) -> None:
        nonlocal reach
        known = frontier.get(key)
        if known is None or cost < known[0]:
            frontier[key] = (cost, readings, kept, only)
        reach = max(reach, key[0])

    def add(
        cost: tuple[int, int, tuple[int, ...]], pieces: int, apart: int, keeps: tuple[int, ...]
    ) -> tuple[int, int, tuple[int, ...]]:
        return (cost[0] + pieces, cost[1] + apart, cost[2] + keeps)

    def whole_end(word: int) -> tuple[tuple[int, int, int], int]:
        return (word + 1, 0, 0), block.first_atom[word + 1]

    origin = (0, 0, ())
    if head is not None:
        word_index = head.word
        if head.tokens == line[: len(head.tokens)]:
            cost = add(origin, 1, head.apart, head.keeps)
            if len(head.tokens) == size:
                key, end = whole_end(word_index)
                complete.append((key, end, cost, {}, head.kept, head.only, None))
            else:
                offer((word_index + 1, len(head.tokens)), cost, {}, head.kept, head.only)
    else:
        atom = block.atoms[start]
        word_index = atom.word
        word = block.words[word_index]
        # A word without running tokens (marker-only) can begin an occurrence only through a
        # reading that keeps an element: an occurrence begins at a token.
        first_offset = max(0, atom.offset)
        tokens = word.apart
        # The first word: a cut piece from first_offset, or the whole word from its start.
        for stop in range(first_offset + 1, len(tokens) + 1):
            if tuple(tokens[first_offset:stop]) != line[: stop - first_offset]:
                break
            matched = stop - first_offset
            pieces, apart = _element_pieces(word, first_offset, stop) if word.marker else (0, 0)
            cost = add(origin, pieces, apart, (1,) * apart)
            if matched == size:
                if stop == len(tokens):
                    key, end = whole_end(word_index)
                else:
                    key, end = (word_index, stop, 1), block.first_atom[word_index] + stop
                complete.append((key, end, cost, {}, 0, False, None))
            elif stop == len(tokens):
                offer((word_index + 1, matched), cost, {}, 0, False)
        if first_offset == 0 and word.marker:
            for line_index, s, e, apart, mask in spans.get((block.number, word_index), ()):
                if line_index != line_number or s != 0:
                    continue
                kept = sum(1 for flag in mask if flag)
                keeps = tuple(0 if flag else 1 for flag in mask)
                cost = add(origin, 1, apart, keeps)
                readings = {word_index: mask}
                only = not word.apart and kept > 0
                if e == size:
                    key, end = whole_end(word_index)
                    complete.append((key, end, cost, readings, kept, only, None))
                else:
                    offer((word_index + 1, e), cost, readings, kept, only)

    # Later words: whole words, or a cut piece that ends the occurrence.
    for current in range(word_index + 1, len(block.words) + 1):
        if current > reach:
            break  # no state at or past this word, so none can arise (ADR 0034)
        layer = {key: value for key, value in frontier.items() if key[0] == current}
        if not layer:
            continue
        if current == len(block.words):
            break
        nxt = block.words[current]
        for (_, matched), (cost, readings, kept, only) in sorted(layer.items()):
            rest = line[matched:]
            ntokens = nxt.apart
            # whole word, set-apart reading (plain words: their tokens)
            if tuple(ntokens) == rest[: len(ntokens)]:
                pieces, apart = (1, len(nxt.attach)) if nxt.marker else (0, 0)
                new_cost = add(cost, pieces, apart, (1,) * apart)
                new_matched = matched + len(ntokens)
                new_only = only and not ntokens
                if new_matched == size and ntokens:
                    key, end = whole_end(current)
                    complete.append((key, end, new_cost, readings, kept, new_only, None))
                elif new_matched < size:
                    offer((current + 1, new_matched), new_cost, readings, kept, new_only)
            if nxt.marker:
                # whole marker word, another reading
                for line_index, s, e, apart, mask in spans.get((block.number, current), ()):
                    if line_index != line_number or s != matched:
                        continue
                    k = sum(1 for flag in mask if flag)
                    new_cost = add(cost, 1, apart, tuple(0 if flag else 1 for flag in mask))
                    new_readings = {**readings, current: mask}
                    new_only = only and not nxt.apart and k > 0
                    if e == size:
                        key, end = whole_end(current)
                        complete.append(
                            (key, end, new_cost, new_readings, kept + k, new_only, None)
                        )
                    else:
                        offer((current + 1, e), new_cost, new_readings, kept + k, new_only)
                # a cut on a reading that keeps an element (O3, version 4.3)
                for cut in cuts.get(current, ()):
                    if cut.tail and matched + len(cut.tokens) == size and cut.tokens == rest:
                        complete.append(
                            (
                                (current, cut.n_left, 0),
                                block.first_atom[current] + cut.n_left,
                                add(cost, 1, cut.apart, cut.keeps),
                                readings,
                                kept + cut.kept,
                                only and cut.only,
                                cut,
                            )
                        )
            # a cut piece at the end, on the set-apart reading
            for stop in range(1, len(ntokens)):
                if matched + stop != size:
                    continue
                if tuple(ntokens[:stop]) == rest[:stop]:
                    pieces, apart = _element_pieces(nxt, 0, stop) if nxt.marker else (0, 0)
                    new_cost = add(cost, pieces, apart, (1,) * apart)
                    complete.append(
                        (
                            (current, stop, 1),
                            block.first_atom[current] + stop,
                            new_cost,
                            readings,
                            kept,
                            False,
                            None,
                        )
                    )
    return complete


#: A4: one reading of a cell's word: running tokens, kept elements, order key, elements
#: set apart.
type _FillOption = tuple[tuple[str, ...], int, tuple[int, ...], int]


# ---------------------------------------------------------------------------
# The allocation
# ---------------------------------------------------------------------------


class StreamPiece(NamedTuple):
    """A piece of the body stream of B5, as step T read it the last time (ADR 0038). A named
    tuple: one is made per piece of every output, and a tuple is the cheapest record."""

    block: int
    word: int
    """The word of its block that the piece is, or is part of; -1 for a held occurrence of a
    header or footer line, which stands in the stream without text of its own (T-ii)."""
    atom: int
    """Its first atom; for a cut word's side on a reading (O3), the atom at the cut."""
    tokens: tuple[str, ...]
    """Its running tokens on the final reading."""
    visible: bool
    """A held header or footer line (T-ii)."""


@dataclass
class Allocation:
    """What the allocation decided (ADR 0028 section 2.8), and the three metrics' counts.

    The fields from ``stream`` on record where in the output the decisions of B5 and C stand,
    for ``ned``, which reads the body text in order (ADR 0038). They record what was decided;
    no count above depends on them."""

    matched: Counter[str]
    extra: Counter[str]
    neutral: Counter[str]
    credited: Counter[str]
    running: Counter[str]
    """All running tokens of the output on the final readings."""
    counted: int
    """Set-apart tokens of counted elements beyond the allowance (C5)."""
    n_reference: int
    region_weight: Fraction
    region_total: int
    footnote_weight: Fraction
    footnote_total: int
    occurrences: list[Occurrence]
    labels: dict[tuple[int, int], bool]
    """(block, word) of each label taken by A2, with True if A2' released it."""
    copies: dict[int, int]
    """C3: absorbed copies per merged value (copies outside tables)."""
    surplus_copies: dict[int, int]
    """A4: surplus copies per merged value (whole table cells)."""
    header_copies: dict[int, int]
    """C4: ``c`` per line text."""
    partial: dict[int, tuple[int, int, int, Fraction, Fraction] | None]
    """C2: per uncredited requirement, (block, first token, length, NL, weight), or None."""
    credits: dict[int, Occurrence | None]
    """B3: per requirement, the occurrence that credits it."""
    counted_elements: int
    free_elements: int
    stream: tuple[StreamPiece, ...] = ()
    """B5's body stream in output order, each piece on its final reading."""
    taken: frozenset[tuple[int, int]] = frozenset()
    """The positions of the tokens C2 credits to a requirement and of the copies C3 absorbs:
    (piece, offset in its tokens) for a piece of ``stream``, (-1 - occurrence number, offset in
    its line) for a held occurrence."""
    counted_markers: dict[int, tuple[tuple[str, ...], ...]] = field(
        default_factory=dict[int, tuple[tuple[str, ...], ...]]
    )
    """C5: for each piece of ``stream``, the set-apart tokens of each of its elements counted
    beyond the allowance, in output order."""
    own_writing: frozenset[int] = frozenset()
    """The held occurrences (by number in ``occurrences``) that C4 leaves to C2 as their text's
    own writing in another split (version 4.2)."""
    held_words: dict[int, tuple[tuple[int, tuple[str, ...]], ...]] = field(
        default_factory=dict[int, tuple[tuple[int, tuple[str, ...]], ...]]
    )
    """Each held occurrence's words on its tentative reading, as (word, running tokens) in
    order: the reading of B2 (a)'s ``_running``, word by word. Their tokens are its line's."""

    @property
    def n_output(self) -> int:
        return sum(self.matched.values()) + sum(self.extra.values()) + self.counted


def allocate(reference: AllocationReference, output: Sequence[OutputBlock]) -> Allocation:
    """Allocate an output's text between body and furniture (ADR 0028 section 2)."""
    return _Allocator(reference, output).run()


class _Shared:
    """The last allocation computed, so the three metrics that read it use one."""

    key: tuple[object, object] | None = None
    value: Allocation | None = None


def allocation_of(reference: AllocationReference, output: Sequence[OutputBlock]) -> Allocation:
    """:func:`allocate`, computed once for the same reference and output objects. The objects
    are kept, so an identity check cannot be fooled by an address reused after a free."""
    if (
        _Shared.key is not None
        and _Shared.key[0] is reference
        and _Shared.key[1] is output
        and _Shared.value is not None
    ):
        return _Shared.value
    value = allocate(reference, output)
    _Shared.key, _Shared.value = (reference, output), value
    return value


class _Allocator:
    def __init__(self, reference: AllocationReference, output: Sequence[OutputBlock]) -> None:
        self.ref = reference
        self.blocks = [
            _Block(number, [_word(piece) for piece in block.words], block.in_cell)
            for number, block in enumerate(output)
        ]
        self.lines = [line.tokens for line in reference.lines]
        # Recorded for ned (ADR 0038); no decision reads them.
        self._stream_words: list[int] = []
        self._taken: set[tuple[int, int]] = set()
        self._counted_markers: dict[int, list[tuple[str, ...]]] = {}

    # ------------------------------------------------------------------ A

    def identify(self) -> None:
        spans = _line_spans(self.blocks, self.lines)
        ends = _line_ends(self.lines)
        cuts = {
            block.number: {
                index: found
                for index, word in enumerate(block.words)
                if (found := _reading_cuts(index, word, ends))
            }
            for block in self.blocks
        }
        self.occurrences: list[Occurrence] = []
        per_block: dict[int, list[Occurrence]] = {}
        for block in self.blocks:
            label_first = len(block.words) >= 2 and self._label_kind(block.words[0]) is not None
            for number, line in enumerate(self.lines):
                for occurrence in _find(
                    block,
                    number,
                    line,
                    spans,
                    cuts[block.number],
                    after_label=label_first and bool(self.ref.lines[number].first_lines),
                ):
                    per_block.setdefault(block.number, []).append(occurrence)
        self.labels: dict[tuple[int, int], bool] = {}
        self._kinds: dict[int, str] = {}
        self.furniture: set[int] = set()
        for block in self.blocks:
            found = per_block.get(block.number, [])
            self._label(block, found)
        self._release(per_block)
        for block in self.blocks:
            self.occurrences.extend(self._overlaps(block, per_block.get(block.number, [])))
        self.occurrences.sort(key=lambda o: (o.block, o.start, o.line))
        self._surplus_copies()

    # ------------------------------------------------------------------ A4

    def _surplus_copies(self) -> None:
        """A4 (versions 4.3 to 4.5; policy 4.1, Q65 (b), Q83 (a), Q109 (a)): for each merged
        value in R4 order, the output table cells it fills on some reading. The first
        ``own^fill_v`` are the value's own; the next, up to ``extra_v``, hold its surplus
        copies; a cell beyond them is body text (a stray copy). Every intact occurrence in a
        surplus copy's cell is part of the copy (version 4.4)."""
        self.copy_cells: dict[int, int] = {}
        """Block of each surplus copy -> merged value."""
        self.copy_own: dict[int, tuple[str, ...]] = {}
        """Block of each surplus copy -> the copy's own running tokens (neutral)."""
        self.cop: dict[int, int] = {}
        self.copy_elements = 0
        """C5 (Q65 (b)): elements the copies set apart, free with as many back-links."""
        by_block: dict[int, list[Occurrence]] = {}
        for occurrence in self.occurrences:
            by_block.setdefault(occurrence.block, []).append(occurrence)
        masked: set[int] = set()
        for number, value in enumerate(self.ref.merged):
            filled: list[tuple[int, tuple[tuple[str, ...], int]]] = []
            for block in self.blocks:
                if not block.in_cell or block.number in masked:
                    continue
                fill = self._fill(block, value.tokens, by_block.get(block.number, []))
                if fill is not None:
                    filled.append((block.number, fill))
            masked.update(number_ for number_, _ in filled)  # earlier values' cells are masked
            copies = filled[value.own_fill : value.own_fill + value.extra]
            self.cop[number] = len(copies)
            for block_number, (tokens, apart) in copies:
                self.copy_cells[block_number] = number
                self.copy_own[block_number] = tokens
                self.copy_elements += apart
        for occurrence in self.occurrences:
            if occurrence.block in self.copy_cells:
                occurrence.in_copy = True

    def _fill(
        self, block: _Block, value: tuple[str, ...], found: list[Occurrence]
    ) -> tuple[tuple[str, ...], int] | None:
        """A4 step 1 (versions 4.4 and 4.5): does the value fill the cell? On some reading of
        the cell's marker words that step T allows, its running tokens are exactly the value.
        Each intact occurrence of a footnote-only line text is read both ways, as a hole (an
        inline note in the copy, Q109) and as text (a copy that is itself a note's text, F5);
        other occurrences are their line's text. A label has no running tokens (version 4.5).
        Of the readings that fill it, the one with the fewest kept elements, then 1.2.0's
        order (earlier elements kept). Returns the copy's own running tokens and how many of
        its own elements that reading sets apart, or None."""
        owner: dict[int, Occurrence] = {}
        for occurrence in found:
            for atom in occurrence.atoms():
                owner[atom] = occurrence
            if occurrence.label is not None:
                for atom in block.word_range(occurrence.label):
                    owner[atom] = _LABEL
        notes = [o for o in found if self.ref.lines[o.line].footnote_only]
        choices: Sequence[tuple[bool, ...]] = (
            list(itertools.product((True, False), repeat=len(notes)))
            if len(notes) <= MAX_TRIED_MARKERS
            else [(True,) * len(notes), (False,) * len(notes)]
        )
        best: tuple[int, tuple[int, ...], tuple[str, ...], int] | None = None
        for holes in choices:
            hole_ids = {id(note) for note, hole in zip(notes, holes, strict=True) if hole}
            segments: list[tuple[list[_FillOption], bool]] = []
            started: set[int] = set()
            for index, word in enumerate(block.words):
                atoms = list(block.word_range(index))
                if all(atom not in owner for atom in atoms):
                    if word.marker:
                        options: list[_FillOption] = [
                            (
                                word.piece.read(mask)[0],
                                sum(mask),
                                tuple(0 if flag else 1 for flag in mask),
                                word.piece.set_apart(mask),
                            )
                            for mask in _masks(word.piece.n_markers)
                        ]
                    elif word.label_piece:  # a typed list label: content, or set apart (T-v)
                        options = [(word.apart, 0, (), 0), ((), 0, (), 0)]
                    else:
                        options = [(word.apart, 0, (), 0)]
                    segments.append((options, True))
                    continue
                own: list[str] = []
                own_apart = 0
                for atom in atoms:
                    holder = owner.get(atom)
                    if holder is None:
                        offset = block.atoms[atom].offset
                        if offset >= 0:
                            own.append(word.apart[offset])
                            own_apart += sum(1 for token in word.attach if token == offset)
                        continue
                    if own:
                        segments.append(([(tuple(own), 0, (), own_apart)], True))
                        own, own_apart = [], 0
                    if holder is _LABEL or id(holder) in hole_ids or id(holder) in started:
                        continue
                    started.add(id(holder))
                    segments.append(([(self.lines[holder.line], 0, (), 0)], False))
                if own:
                    segments.append(([(tuple(own), 0, (), own_apart)], True))
            states: dict[int, tuple[int, tuple[int, ...], tuple[str, ...], int]] = {
                0: (0, (), (), 0)
            }
            for options, is_own in segments:
                following: dict[int, tuple[int, tuple[int, ...], tuple[str, ...], int]] = {}
                for position, (kept, order, own_tokens, apart) in states.items():
                    for tokens, k, key, a in options:
                        if value[position : position + len(tokens)] != tokens:
                            continue
                        candidate = (
                            kept + k,
                            order + key,
                            own_tokens + tokens if is_own else own_tokens,
                            apart + a if is_own else apart,
                        )
                        target = position + len(tokens)
                        known = following.get(target)
                        if known is None or candidate[:2] < known[:2]:
                            following[target] = candidate
                states = following
                if not states:
                    break
            result = states.get(len(value))
            if result is not None and (best is None or result[:2] < best[:2]):
                best = result
        return None if best is None else (best[2], best[3])

    def _copy_tokens(self) -> Counter[str]:
        """A4: the surplus copies' own running tokens, which are neutral."""
        tokens: Counter[str] = Counter()
        for own in self.copy_own.values():
            tokens.update(own)
        return tokens

    def _label_kind(self, word: _Word) -> str | None:
        """A2: the label shape of a block's first word, or None."""
        if word.marker:
            plain = "".join(part.text for part in word.piece.parts if not part.marker)
            if all(is_punctuation(char) or char.isspace() for char in plain):
                return MARKER_ONLY
            return None
        text = "".join(word.piece.inline_tokens) if word.label_piece else "".join(word.apart)
        return normalize_text(text) if label_shape(text) else None

    def _label(self, block: _Block, found: list[Occurrence]) -> None:
        if len(block.words) < 2:
            return
        kind = self._label_kind(block.words[0])
        if kind is None:
            return
        second = block.first_atom[1]
        for occurrence in found:
            if occurrence.start == second and self.ref.lines[occurrence.line].first_lines:
                occurrence.label = 0
                self.labels[block.number, 0] = False
        self._kinds[block.number] = kind

    def _release(self, per_block: dict[int, list[Occurrence]]) -> None:
        """A2': release labels the tree says are body text (R7). A released word labels no
        occurrence of its block (version 4.7)."""
        kinds = self._kinds
        labelled = [
            o for b in self.blocks for o in per_block.get(b.number, []) if o.label is not None
        ]
        for (line, shape), count in sorted(self.ref.releases_cell.items()):
            for occurrence in [o for o in labelled if o.line == line and o.label is not None]:
                if count <= 0:
                    break
                if self.blocks[occurrence.block].in_cell and kinds.get(occurrence.block) == shape:
                    occurrence.label = None
                    count -= 1
        for (line, shape), count in sorted(self.ref.releases_other.items()):
            for occurrence in [o for o in labelled if o.line == line and o.label is not None]:
                if count <= 0:
                    break
                if kinds.get(occurrence.block) == shape:
                    occurrence.label = None
                    count -= 1
        # version 4.7 (finding 8): a released word is an ordinary word of its block and
        # labels no occurrence there
        released = {o.block for o in labelled if o.label is None}
        for occurrence in labelled:
            if occurrence.block in released:
                occurrence.label = None
        for key in list(self.labels):
            block = key[0]
            if not any(o.label is not None for o in per_block.get(block, [])):
                self.labels[key] = True

    def _span(self, block: _Block, occurrence: Occurrence) -> range:
        if occurrence.label is not None:
            return range(block.first_atom[occurrence.label], occurrence.end)
        return occurrence.atoms()

    def _covers_alone(self, block: _Block, occurrence: Occurrence) -> bool:
        """True if the occurrence (with its label) holds every atom of the block that is not
        a marker-only word."""
        span = set(self._span(block, occurrence))
        return all(
            atom in span
            for atom, item in enumerate(block.atoms)
            if not (block.words[item.word].marker_only and item.offset < 0)
        )

    def _two_way(
        self, block: _Block, found: list[Occurrence]
    ) -> tuple[Occurrence, Occurrence] | None:
        """A3, two-way blocks (version 4.2): one header or footer line alone, and a footnote's
        first line with its label, each cover the block."""
        regional = [
            o
            for o in found
            if o.label is None
            and not self.ref.lines[o.line].footnote_only
            and self._covers_alone(block, o)
        ]
        notes = [
            o
            for o in found
            if o.label is not None
            and self.ref.lines[o.line].first_lines
            and self._covers_alone(block, o)
        ]
        for region_line in regional:
            for note in notes:
                if note.line != region_line.line:
                    return region_line, note
        return None

    def _overlaps(self, block: _Block, found: list[Occurrence]) -> list[Occurrence]:
        """A3."""
        if not found:
            return []
        pair = self._two_way(block, found)
        if pair is not None:
            region_line, note = pair
            region_line.alternative, note.alternative = note, region_line
            spans = [set(self._span(block, o)) for o in pair]
            taken = list(pair)
            for occurrence in found:
                if occurrence in pair:
                    continue
                span = set(self._span(block, occurrence))
                if all(not span & other for other in spans):
                    taken.append(occurrence)
            self.furniture.add(block.number)
            return taken
        cover = self._cover(block, found)
        if cover is not None:
            chosen = set(map(id, cover))
            taken = list(cover)
            cover_spans = [self._span(block, o) for o in cover]
            for occurrence in found:
                if id(occurrence) in chosen:
                    continue
                span = self._span(block, occurrence)
                if all(not set(span) & set(other) for other in cover_spans):
                    taken.append(occurrence)
            for occurrence in taken:
                occurrence.role = "intact"
            self.furniture.add(block.number)
            return taken
        taken: list[Occurrence] = []
        spans: list[set[int]] = []
        for occurrence in sorted(found, key=lambda o: (o.line, o.start)):
            span = set(self._span(block, occurrence))
            if all(not span & other for other in spans):
                taken.append(occurrence)
                spans.append(span)
        return taken

    def _cover(self, block: _Block, found: list[Occurrence]) -> list[Occurrence] | None:
        """A3's cover: fewest fillers, fewest kept elements, fewest occurrences, line texts
        earliest in O_F position by position; or None if no set covers the block."""
        size = len(block.atoms)
        starting: dict[int, list[Occurrence]] = {}
        for occurrence in found:
            starting.setdefault(self._span(block, occurrence).start, []).append(occurrence)
        best: list[tuple[int, int, int, tuple[int, ...], tuple[Occurrence, ...]] | None] = [
            None
        ] * (size + 1)
        best[size] = (0, 0, 0, (), ())
        for position in range(size - 1, -1, -1):
            options: list[tuple[int, int, int, tuple[int, ...], tuple[Occurrence, ...]]] = []
            atom = block.atoms[position]
            if block.words[atom.word].marker_only and atom.offset < 0:
                rest = best[position + 1]
                if rest is not None:
                    options.append((rest[0] + 1, rest[1], rest[2], rest[3], rest[4]))
            for occurrence in starting.get(position, ()):
                rest = best[self._span(block, occurrence).stop]
                if rest is not None:
                    options.append(
                        (
                            rest[0],
                            rest[1] + occurrence.kept,
                            rest[2] + 1,
                            (occurrence.line, *rest[3]),
                            (occurrence, *rest[4]),
                        )
                    )
            best[position] = min(options, key=lambda item: item[:4]) if options else None
        result = best[0]
        if result is None or not result[4]:
            return None
        return list(result[4])

    # ------------------------------------------------------------------ pieces

    def _owner(self) -> dict[tuple[int, int], Occurrence]:
        return {(o.block, atom): o for o in self.occurrences for atom in o.atoms()}

    # The occurrences indexed once (ADR 0034). Each occurrence names its block, and
    # ``self.blocks[n]`` is block ``n`` (``__init__``), so one pass over the occurrences finds
    # what a scan of every occurrence for every block, piece or label found.

    def _label_atoms(self) -> set[tuple[int, int]]:
        """(block, atom) of every atom of a label that an occurrence has (A2)."""
        return {
            (o.block, atom)
            for o in self.occurrences
            if (label := o.label) is not None
            for atom in self.blocks[o.block].word_range(label)
        }

    def _labelled(self) -> set[tuple[int, int]]:
        """(block, word) of every label that an occurrence has (A2)."""
        return {(o.block, label) for o in self.occurrences if (label := o.label) is not None}

    def _held_owners(
        self, where: list[tuple[int, int, int]], visible: set[int]
    ) -> dict[int, Occurrence]:
        """For each visible piece, the held occurrence that begins where the piece begins; of
        several, the last in ``self.occurrences``, as the scan this replaces kept the last
        match."""
        held: dict[tuple[int, int], Occurrence] = {}
        for occurrence in self.occurrences:
            if occurrence.role == "held":
                held[occurrence.block, occurrence.start] = occurrence
        owners: dict[int, Occurrence] = {}
        for index in visible:
            block, low, _ = where[index]
            owner = held.get((block, low))
            if owner is not None:
                owners[index] = owner
        return owners

    def _stream(
        self, include: set[str]
    ) -> tuple[
        list[TextPiece], list[tuple[int, int, int]], set[int], dict[int, list[tuple[str, ...]]]
    ]:
        """The pieces of the body stream in output order: atoms in no intact occurrence
        (or in one whose role is in ``include``) and no label, cut where an occurrence begins
        or ends. Held occurrences of header and footer lines are added as visible pieces
        (T-ii). Returns the pieces, for each its (block, first atom, end atom), and the
        indexes of the visible ones."""
        owner = self._owner()
        label_atoms = self._label_atoms()
        pieces: list[TextPiece] = []
        where: list[tuple[int, int, int]] = []
        visible: set[int] = set()
        cut_elements: dict[int, list[tuple[str, ...]]] = {}
        #: O3 (version 4.3): words an occurrence cuts on a reading that keeps an element
        cut_words: dict[tuple[int, int], Occurrence] = {}
        for occurrence in self.occurrences:
            for cut in (occurrence.head, occurrence.tail):
                if cut is not None:
                    cut_words[occurrence.block, cut.word] = occurrence
        self._stream_claimed: set[int] = set()
        out = _Out(pieces, where, visible, cut_elements, set())
        for block in self.blocks:
            if block.number in self.copy_cells:
                continue  # A4, B5 (version 4.5): a surplus copy is a hole, never body text
            out.emitted = set()
            for index in range(len(block.words)):
                atoms = list(block.word_range(index))
                cutter = cut_words.get((block.number, index))
                if cutter is None:
                    self._emit_runs(
                        block,
                        index,
                        atoms,
                        frozenset(),
                        include,
                        label_atoms,
                        owner,
                        out,
                        whole_ok=True,
                    )
                    continue
                cut = (
                    cutter.head
                    if cutter.head is not None and cutter.head.word == index
                    else (cutter.tail)
                )
                assert cut is not None
                boundary = block.first_atom[index] + cut.n_left
                if cut.tail:
                    self._emit_side(block, index, cutter, cut, include, out)
                    rest = [atom for atom in atoms if atom >= boundary]
                else:
                    rest = [atom for atom in atoms if atom < boundary]
                self._emit_runs(
                    block,
                    index,
                    rest,
                    cut.elements,
                    include,
                    label_atoms,
                    owner,
                    out,
                    whole_ok=False,
                )
                if not cut.tail:
                    self._emit_side(block, index, cutter, cut, include, out)
        self._stream_claimed = out.claimed
        self._stream_words = out.words
        return pieces, where, visible, cut_elements

    def _held_line(self, block: _Block, current: Occurrence, out: _Out) -> None:
        """T-ii: a held occurrence of a header or footer line, as a visible piece, once."""
        if id(current) in out.emitted:
            return
        out.emitted.add(id(current))
        tokens = self.ref.lines[current.line].tokens
        out.visible.add(len(out.pieces))
        out.pieces.append(TextPiece(tokens=tokens, sizes=(len(tokens),)))
        out.where.append((block.number, current.start, current.end))
        out.words.append(-1)

    def _emit_side(
        self,
        block: _Block,
        index: int,
        cutter: Occurrence,
        cut: _ReadingCut,
        include: set[str],
        out: _Out,
    ) -> None:
        """O3 (version 4.3): the occurrence's side of a word cut on a reading that keeps an
        element. It keeps that reading; its elements set apart go with it."""
        if cutter.role in include:
            groups = _element_groups(block.words[index])
            apart_here = [
                groups[number]
                for number, flag in zip(sorted(cut.elements), cut.keeps, strict=True)
                if flag and number < len(groups) and groups[number]
            ]
            if apart_here:
                out.cut_elements[len(out.pieces)] = apart_here
            boundary = block.first_atom[index] + cut.n_left
            out.claimed.add(len(out.pieces))
            out.pieces.append(TextPiece(tokens=cut.tokens, sizes=(len(cut.tokens),)))
            out.where.append((block.number, boundary, boundary))
            out.words.append(index)
        elif cutter.role == "held" and not self.ref.lines[cutter.line].footnote_only:
            self._held_line(block, cutter, out)

    def _emit_runs(
        self,
        block: _Block,
        index: int,
        atoms: list[int],
        excluded: frozenset[int],
        include: set[str],
        label_atoms: set[tuple[int, int]],
        owner: dict[tuple[int, int], Occurrence],
        out: _Out,
        *,
        whole_ok: bool,
    ) -> None:
        """The pieces of a word's atoms, by runs of one owner, cut on the set-apart reading
        (O3). Elements in ``excluded`` belong to an occurrence that cut the word on a reading
        that keeps an element."""
        if not atoms:
            return
        word = block.words[index]
        every = list(block.word_range(index))
        runs: list[tuple[int, int, Occurrence | None]] = []
        for atom in atoms:
            if (block.number, atom) in label_atoms:
                current: Occurrence | None = _LABEL
            else:
                current = owner.get((block.number, atom))
            if runs and runs[-1][2] is current and runs[-1][1] == atom:
                runs[-1] = (runs[-1][0], atom + 1, current)
            else:
                runs.append((atom, atom + 1, current))
        for low, high, current in runs:
            if current is _LABEL:
                continue
            if current is None or current.role in include:
                if whole_ok and low == every[0] and high == every[-1] + 1:
                    piece = word.piece
                else:
                    offset = max(0, block.atoms[low].offset)
                    stop = offset + (high - low) if word.apart else 0
                    piece = TextPiece(tokens=word.apart[offset:stop], sizes=(stop - offset,))
                    groups = _element_groups(word)
                    held_here = [
                        groups[number]
                        for number, token in enumerate(word.attach)
                        if (offset <= token < stop or not word.apart)
                        and number not in excluded
                        and number < len(groups)
                        and groups[number]
                    ]
                    if held_here:
                        out.cut_elements[len(out.pieces)] = held_here
                out.pieces.append(piece)
                out.where.append((block.number, low, high))
                out.words.append(index)
            elif current.role == "held" and not self.ref.lines[current.line].footnote_only:
                self._held_line(block, current, out)

    def _body(self) -> TextReference:
        """T-i (version 4.5): the merged values' allowance is ``own_v + extra_v - cop_v``;
        A4's surplus copies use it up."""
        body = self.ref.body
        return replace(
            body,
            repeatable=tuple(
                item
                if item.extra is None
                else replace(item, extra=max(0, item.extra - self.cop.get(number, 0)))
                for number, item in enumerate(body.repeatable)
            ),
        )

    def _read(self, pieces: list[TextPiece], visible: set[int]) -> list[PieceReading]:
        """Step T: typed list labels (T-v, ADR 0022 A4), then 1.2.0's steps (a) to (e) with
        T-i to T-iv (:func:`docularity.scoring.metrics.text_f1.read_pieces`)."""
        body = self._body()
        room: Counter[str] = Counter(body.all_words)
        for index, piece in enumerate(pieces):
            if not piece.parts and index not in visible:
                room.subtract(_plain_word_list(piece))
        decided: list[TextPiece] = []
        mapping: list[int | None] = []
        for piece in pieces:
            if piece.label:
                tokens = piece.inline_tokens
                word = "".join(tokens)
                if room[word] > 0:
                    room[word] -= 1
                    mapping.append(len(decided))
                    decided.append(TextPiece(tokens=tokens, sizes=(len(tokens),)))
                else:
                    mapping.append(None)  # set apart: free, never content
                continue
            mapping.append(len(decided))
            decided.append(piece)
        shown = {target for index in visible if (target := mapping[index]) is not None}
        readings = read_pieces(body, decided, shown)
        return [((), ()) if target is None else readings[target] for target in mapping]

    # ------------------------------------------------------------------ run

    def run(self) -> Allocation:
        self.identify()
        furniture = self.furniture
        body_tokens = Counter(self.ref.body.tokens)

        # B1: C_out is the running tokens of step T's read with every element set apart
        # (version 4.3); typed list labels as step T decides them (T-v)
        pieces, _, visible, _ = self._stream(include=set())
        readings = self._read(pieces, visible)
        c_out: Counter[str] = Counter()
        for index, (running, _) in enumerate(readings):
            if index not in visible:
                piece = pieces[index]
                c_out.update(running if piece.label else piece.tokens)
        need = Counter({t: max(0, n - c_out[t]) for t, n in body_tokens.items()})

        # B2: fewer kept elements first (version 4.3), outside a furniture block first, in a
        # table cell first, earlier; never an occurrence in a surplus copy's cell (A4)
        claimed_b = [0] * len(self.lines)
        for number, line in enumerate(self.lines):
            candidates = [
                o
                for o in self.occurrences
                if o.line == number and o.label is None and o.role == "intact" and not o.in_copy
            ]
            candidates.sort(
                key=lambda o: (
                    o.kept,
                    o.block in furniture,
                    not self.blocks[o.block].in_cell,
                    o.block,
                    o.start,
                )
            )
            for occurrence in candidates:
                if occurrence.role != "intact":
                    continue
                tentative = Counter(line)
                if claimed_b[number] < self.ref.own[number] and all(
                    need[t] >= n for t, n in tentative.items()
                ):
                    occurrence.role = "claimed-b"
                    _drop_alternative(occurrence)
                    claimed_b[number] += 1
                    need.subtract(tentative)
                    continue
                other = self._other_reading(occurrence, need)
                if other is not None:
                    reading, running = other
                    occurrence.role = "claimed-a"
                    _drop_alternative(occurrence)
                    occurrence.claim_reading = reading
                    for t, n in Counter(running).items():
                        need[t] = max(0, need[t] - n)
        need_after_b2 = Counter({t: max(0, n) for t, n in need.items()})

        # B3: requirements in O_F order; within one line text, header and footer
        # requirements before footnote requirements (version 4.7, finding 7b), then in
        # requirement order
        credits: dict[int, Occurrence | None] = {}
        for number, requirement in sorted(
            enumerate(self.ref.requirements),
            key=lambda item: (item[1].line, item[1].kind != "region", item[0]),
        ):
            options = [
                o
                for o in self.occurrences
                if o.line == requirement.line
                and o.role == "intact"
                and not (requirement.kind == "region" and self.blocks[o.block].in_cell)
                # version 4.6, finding 7: a header or footer requirement never takes an
                # occurrence that has a label (Q100: it belongs to its footnote)
                and not (requirement.kind == "region" and o.label is not None)
            ]
            # A4: an occurrence in a surplus copy's cell credits only a footnote requirement,
            # and only when that requirement has no other occurrence
            outside_copies = [o for o in options if not o.in_copy]
            if outside_copies or requirement.kind == "region":
                options = outside_copies
            if not options:
                credits[number] = None
                continue
            chosen = min(
                options,
                key=lambda o: (
                    1 if (requirement.first_line and o.alternative is not None) else 0,
                    0 if (requirement.first_line and o.label is not None) else 1,
                    0 if o.block in furniture else 1,
                    1 if self.blocks[o.block].in_cell else 0,
                    o.kept,
                    o.block,
                    o.start,
                ),
            )
            chosen.role = "credited"
            _drop_alternative(chosen)
            credits[number] = chosen
        self._across_splits(credits)
        self._credits = credits
        # B4: in a two-way block that neither took, the header or footer line is held and
        # the note's reading is dropped; its first word is then the line's, not a label
        for occurrence in self.occurrences:
            if (
                occurrence.role == "intact"
                and occurrence.alternative is not None
                and (self.ref.lines[occurrence.line].footnote_only or occurrence.label is not None)
            ):
                occurrence.role = "dropped"
        for occurrence in self.occurrences:
            if occurrence.role == "intact":
                occurrence.role = "held"
        self.occurrences = [o for o in self.occurrences if o.role != "dropped"]

        # B5 and step T again
        pieces, where, visible, cut_elements = self._stream(include={"claimed-a", "claimed-b"})
        readings = self._read(pieces, visible)
        body_c: Counter[str] = Counter()
        for index, (running, _) in enumerate(readings):
            if index not in visible:
                body_c.update(running)

        # C1
        matched = Counter({t: min(n, body_tokens[t]) for t, n in body_c.items()})
        matched = +matched
        pool: Counter[str] = Counter({t: n - matched[t] for t, n in body_c.items()})
        neutral: Counter[str] = Counter()
        for occurrence in self.occurrences:
            if occurrence.role != "held":
                continue
            if occurrence.in_copy:  # B4, A4: neutral with the copy, never in P (Q109 (a))
                neutral.update(self.lines[occurrence.line])
            else:
                pool.update(self.lines[occurrence.line])
        pool = +pool
        copy_tokens = self._copy_tokens()
        neutral.update(copy_tokens)  # A4: the copy's own running tokens are neutral
        credited_tokens: Counter[str] = Counter()
        for occurrence in self.occurrences:
            if occurrence.role == "credited":
                credited_tokens.update(self.lines[occurrence.line])
        label_tokens: Counter[str] = Counter()
        labelled = self._labelled()
        for (block, word), released in self.labels.items():
            if not released and (block, word) in labelled:
                label = self.blocks[block].words[word]
                if not label.marker:
                    label_tokens.update(label.apart)
        neutral.update(label_tokens)

        # C3
        sequences = self._final_sequences(where, readings)
        copies, absorbed_pieces = self._merged_copies(sequences, pool, neutral)

        # C4
        header_copies = self._header_copies(sequences, need_after_b2, claimed_b, pool, neutral)

        # C2
        partial, region_weight, footnote_weight = self._partial(
            where, readings, visible, pool, credited_tokens, credits
        )

        # C5
        counted_tokens, counted_n, free_n = self._markers(readings, cut_elements, absorbed_pieces)

        running = Counter(body_c)
        for occurrence in self.occurrences:
            if occurrence.role in ("credited", "held"):
                running.update(self.lines[occurrence.line])
        running.update(label_tokens)  # typed labels are running tokens, never content
        running.update(copy_tokens)
        return Allocation(
            matched=matched,
            extra=+pool,
            neutral=neutral,
            credited=credited_tokens,
            running=running,
            counted=counted_tokens,
            n_reference=len(self.ref.body.tokens),
            region_weight=region_weight,
            region_total=self.ref.requirement_tokens("region"),
            footnote_weight=footnote_weight,
            footnote_total=self.ref.requirement_tokens("footnote"),
            occurrences=self.occurrences,
            labels=dict(self.labels),
            copies=copies,
            surplus_copies=dict(self.cop),
            header_copies=header_copies,
            partial=partial,
            credits=credits,
            counted_elements=counted_n,
            free_elements=free_n,
            # recorded for ned (ADR 0038): where the decisions above stand in the output
            stream=tuple(
                StreamPiece(
                    block, self._stream_words[index], low, readings[index][0], index in visible
                )
                for index, (block, low, _high) in enumerate(where)
            ),
            taken=frozenset(self._taken),
            counted_markers={
                index: tuple(groups) for index, groups in self._counted_markers.items()
            },
            own_writing=frozenset(
                number
                for number, occurrence in enumerate(self.occurrences)
                if occurrence.role == "held" and self._own_writing(occurrence)
            ),
            held_words={
                number: tuple(
                    self._words_read(self.blocks[occurrence.block], occurrence, occurrence.readings)
                )
                for number, occurrence in enumerate(self.occurrences)
                if occurrence.role == "held"
            },
        )

    # ------------------------------------------------------------------ B3b

    def _across_splits(self, credits: dict[int, Occurrence | None]) -> None:
        """B3b (Q98, version 4.2): copy-line occurrences of a text credit its uncredited
        requirement lines by spans, in both directions; they serve only their own text (Q94)."""
        by_text: dict[int, list[int]] = {}
        for number, requirement in enumerate(self.ref.requirements):
            if requirement.text is not None:
                by_text.setdefault(requirement.text, []).append(number)
        for text, numbers in sorted(by_text.items()):
            copies = [c for c in self._distinct_copy_lines() if c.text == text]
            if not copies:
                continue
            while any(credits.get(n) is None for n in numbers):
                covered: set[int] = set()
                for n in numbers:
                    if credits.get(n) is not None:
                        covered.update(range(*self.ref.requirements[n].span))
                candidates = sorted(
                    (
                        o
                        for o in self.occurrences
                        if o.role == "intact"
                        and not o.in_copy
                        and o.label is None  # version 4.6: never a labelled occurrence
                        and not self.blocks[o.block].in_cell  # Q101
                        and any(c.line == o.line for c in copies)
                    ),
                    key=lambda o: (0 if o.block in self.furniture else 1, o.block, o.start),
                )
                taken: list[tuple[Occurrence, set[int]]] = []
                for occurrence in candidates:
                    for copy in copies:
                        if copy.line != occurrence.line:
                            continue
                        span = set(range(*copy.span))
                        if span - covered and all(span != other for _, other in taken):
                            taken.append((occurrence, span))
                            covered |= span
                            break
                progress = False
                for n in numbers:
                    if credits.get(n) is not None:
                        continue
                    span = set(range(*self.ref.requirements[n].span))
                    if span <= covered:
                        users = [o for o, other in taken if other & span]
                        if users:
                            for occurrence in users:
                                occurrence.role = "credited"
                                occurrence.copy_of = n
                                _drop_alternative(occurrence)
                            credits[n] = users[0]
                            progress = True
                if not progress:
                    break

    # ------------------------------------------------------------------ B2 (a)

    def _other_reading(
        self, occurrence: Occurrence, need: Counter[str]
    ) -> tuple[dict[int, tuple[bool, ...]], tuple[str, ...]] | None:
        """B2 (a): another reading of the occurrence's whole marker words that gives at least
        one running token, all needed: the one with the most running tokens, then the one
        that keeps earlier elements."""
        block = self.blocks[occurrence.block]
        owner_words = sorted({block.atoms[a].word for a in occurrence.atoms()})
        whole = [
            w
            for w in owner_words
            if block.words[w].marker
            and block.first_atom[w] >= occurrence.start
            and block.first_atom[w + 1] <= occurrence.end
        ]
        options: list[list[tuple[bool, ...]]] = []
        for w in whole:
            count = block.words[w].piece.n_markers
            if count > MAX_TRIED_MARKERS:
                options.append([(True,) * count, (False,) * count])
            else:
                options.append(
                    [
                        tuple(not bit for bit in bits)
                        for bits in itertools.product((False, True), repeat=count)
                    ]
                )
        tentative = {
            w: occurrence.readings.get(w, (False,) * block.words[w].piece.n_markers) for w in whole
        }
        best: (
            tuple[tuple[int, tuple[int, ...]], dict[int, tuple[bool, ...]], tuple[str, ...]] | None
        ) = None
        for tried, combo in enumerate(itertools.product(*options)):
            if tried >= MAX_CLAIM_READINGS:
                break
            reading = dict(zip(whole, combo, strict=True))
            if reading == tentative:
                continue
            running = self._running(block, occurrence, reading)
            if not running or not all(need[t] >= n for t, n in Counter(running).items()):
                continue
            keeps = tuple(0 if flag else 1 for w in whole for flag in reading[w])
            key = (-len(running), keeps)
            if best is None or key < best[0]:
                best = (key, reading, running)
        if best is None:
            return None
        return best[1], best[2]

    def _running(
        self, block: _Block, occurrence: Occurrence, reading: dict[int, tuple[bool, ...]]
    ) -> tuple[str, ...]:
        return tuple(
            token for _, tokens in self._words_read(block, occurrence, reading) for token in tokens
        )

    def _words_read(
        self, block: _Block, occurrence: Occurrence, reading: dict[int, tuple[bool, ...]]
    ) -> list[tuple[int, tuple[str, ...]]]:
        """The occurrence's words on ``reading``, as (word, running tokens) in order: a cut word's
        side as its cut gives it, a whole marker word in ``reading`` on that reading, any other
        word as its atoms in the occurrence."""
        words: list[tuple[int, tuple[str, ...]]] = []
        if occurrence.head is not None:
            words.append((occurrence.head.word, occurrence.head.tokens))  # O3: a reading cut
        cut = {c.word for c in (occurrence.head, occurrence.tail) if c is not None}
        for w in sorted({block.atoms[a].word for a in occurrence.atoms()} - cut):
            word = block.words[w]
            if w in reading:
                words.append((w, word.piece.read(reading[w])[0]))
            else:
                atoms = [a for a in block.word_range(w) if a in occurrence.atoms()]
                offsets = [block.atoms[a].offset for a in atoms if block.atoms[a].offset >= 0]
                if offsets:
                    words.append((w, tuple(word.apart[min(offsets) : max(offsets) + 1])))
        if occurrence.tail is not None:
            words.append((occurrence.tail.word, occurrence.tail.tokens))
        return words

    # ------------------------------------------------------------------ C

    def _final_sequences(
        self, where: list[tuple[int, int, int]], readings: list[PieceReading]
    ) -> dict[int, list[tuple[str, str, int]]]:
        """Per block, the tokens on the final readings in output order, each with its origin:
        body (the body stream), held (a held occurrence of a header or footer line), and the
        holes of T-ii (credited, label, heldnote), with an index naming the piece or occurrence."""
        out: dict[int, list[tuple[int, str, str, int]]] = {}
        for index, (block, low, _high) in enumerate(where):
            running, _ = readings[index]
            for token in running:
                out.setdefault(block, []).append((low, "body", token, index))
        for number, occurrence in enumerate(self.occurrences):
            if occurrence.in_copy:
                continue  # A4: part of the copy, never read by C3 or C4
            if occurrence.role == "held":
                kind = "heldnote" if self.ref.lines[occurrence.line].footnote_only else "held"
            elif occurrence.role == "credited":
                kind = "credited"
            else:
                continue
            for token in self.lines[occurrence.line]:
                out.setdefault(occurrence.block, []).append(
                    (occurrence.start, kind, token, -1 - number)
                )
        result: dict[int, list[tuple[str, str, int]]] = {}
        for block, entries in out.items():
            entries.sort(key=lambda item: item[0])
            result[block] = [(token, kind, ref) for _, kind, token, ref in entries]
        return result

    def _merged_copies(
        self,
        sequences: dict[int, list[tuple[str, str, int]]],
        pool: Counter[str],
        neutral: Counter[str],
    ) -> tuple[dict[int, int], set[int]]:
        """C3 (Q83 (a), Q84 (a); version 4.3): the residual count of copies written outside
        any table. A4 settled the copies in table cells. An occurrence lying wholly inside a
        held header, footer or footnote occurrence is that line's text (F4); credited ones and
        labels are holes (T-ii). Q109 (a) is applied in A4."""
        copies: dict[int, int] = {}
        absorbed_pieces: set[int] = set()
        masked: set[tuple[int, int]] = set()
        origin: dict[tuple[int, int], tuple[int, int]] | None = None
        for number, value in enumerate(self.ref.merged):
            found: list[tuple[int, list[int]]] = []
            for block in sorted(sequences):
                if self.blocks[block].in_cell:
                    continue
                entries = sequences[block]
                visible = [
                    (position, token)
                    for position, (token, kind, _) in enumerate(entries)
                    if kind in ("body", "held") and (block, position) not in masked
                ]
                tokens: list[str | None] = [token for _, token in visible]
                for start in find_occurrences(tokens, value.tokens):
                    positions = [visible[start + k][0] for k in range(len(value.tokens))]
                    origins = {(entries[p][1], entries[p][2]) for p in positions}
                    if len(origins) == 1 and next(iter(origins))[0] == "held":
                        continue  # wholly inside a held header or footer occurrence (F4)
                    found.append((block, positions))
            surplus = min(value.extra - self.cop.get(number, 0), max(0, len(found) - value.own_out))
            fits = min((pool[t] // n for t, n in Counter(value.tokens).items()), default=0)
            count = max(0, min(surplus, fits))
            copies[number] = count
            if count <= 0:
                continue
            taken = Counter({t: n * count for t, n in Counter(value.tokens).items()})
            pool.subtract(taken)
            neutral.update(taken)
            if origin is None:
                origin = _origins(sequences)
            for block, positions in found[value.own_out : value.own_out + count]:
                entries = sequences[block]
                for position in positions:
                    masked.add((block, position))
                    self._taken.add(origin[block, position])  # recorded for ned (ADR 0038)
                    ref = entries[position][2]
                    if ref >= 0:
                        absorbed_pieces.add(ref)
        return copies, absorbed_pieces

    def _open_texts(self) -> set[int]:
        """Header and footer texts that still have an uncredited requirement line."""
        credits: dict[int, Occurrence | None] = getattr(self, "_credits", {})
        return {
            requirement.text
            for number, requirement in enumerate(self.ref.requirements)
            if requirement.text is not None and credits.get(number) is None
        }

    def _own_writing(self, occurrence: Occurrence) -> bool:
        """C4 (version 4.2): a held copy line of a text that still has an uncredited
        requirement line is the text's own writing in another split, not a repetition."""
        if self.blocks[occurrence.block].in_cell:
            return False  # Q101 (version 4.3)
        open_texts = self._open_texts()
        return any(
            copy.line == occurrence.line and copy.text in open_texts
            for copy in self._distinct_copy_lines()
        )

    def _distinct_copy_lines(self) -> list[CopyLine]:
        """Copy lines whose line text differs from every requirement line of their text;
        a copy line equal to a requirement line is that line's own text (version 4.3, R9)."""
        own_lines: dict[int, set[int]] = {}
        for requirement in self.ref.requirements:
            if requirement.text is not None:
                own_lines.setdefault(requirement.text, set()).add(requirement.line)
        return [
            copy for copy in self.ref.copy_lines if copy.line not in own_lines.get(copy.text, set())
        ]

    def _header_copies(
        self,
        sequences: dict[int, list[tuple[str, str, int]]],
        need: Counter[str],
        claimed_b: list[int],
        pool: Counter[str],
        neutral: Counter[str],
    ) -> dict[int, int]:
        """C4: repeated header and footer lines are neutral, with the correction ``K``."""
        result: dict[int, int] = {}
        for number, line in enumerate(self.ref.lines):
            if line.footnote_only:
                continue
            body_count = 0
            for block in sorted(sequences):
                tokens: list[str | None] = [
                    token if kind == "body" else None
                    for token, kind, _ in sequences[block]
                    if kind in ("body", "held")
                ]
                stream = [t for t in tokens if t is not None]
                body_count += len(find_occurrences(list(stream), line.tokens))
            inside_claimed = sum(
                1 for o in self.occurrences if o.line == number and o.role == "claimed-b"
            )
            body_count = max(0, body_count - inside_claimed)
            if all(need[t] == 0 for t in line.tokens):
                correction = max(0, self.ref.own[number] - claimed_b[number] - body_count)
            else:
                correction = 0
            held = sum(
                1
                for o in self.occurrences
                if o.line == number
                and o.role == "held"
                and not o.in_copy  # A4 (version 4.5): its tokens never enter P
                and not self._own_writing(o)
            )
            surplus = max(0, held - correction)
            fits = min((pool[t] // n for t, n in Counter(line.tokens).items()), default=0)
            count = min(surplus, fits)
            result[number] = count
            if count > 0:
                taken = Counter({t: n * count for t, n in Counter(line.tokens).items()})
                pool.subtract(taken)
                neutral.update(taken)
        return result

    def _partial(
        self,
        where: list[tuple[int, int, int]],
        readings: list[PieceReading],
        visible: set[int],
        pool: Counter[str],
        credited_tokens: Counter[str],
        credits: dict[int, Occurrence | None],
    ) -> tuple[dict[int, tuple[int, int, int, Fraction, Fraction] | None], Fraction, Fraction]:
        """C2 (Q99, Q105): the ANLS rule at token level, threshold 0.5."""
        claimed_atoms = {
            (o.block, a)
            for o in self.occurrences
            if o.role.startswith("claimed")
            for a in o.atoms()
        }
        owner_of_visible = self._held_owners(where, visible)

        def stretches_for(
            text: int | None,
        ) -> tuple[list[tuple[int, list[str]]], list[tuple[int, int]]]:
            """Runs of stretch material: body-stream pieces outside claimed occurrences and,
            for a line of a header or footer text, held occurrences of the text's distinct
            copy lines outside table cells (C2, versions 4.2 and 4.3). With each run, its first
            and last piece, recorded for ned (ADR 0038): every piece between them is material
            of the run."""
            own_copies = {c.line for c in self._distinct_copy_lines() if c.text == text}
            runs: list[tuple[int, list[str]]] = []
            spans: list[tuple[int, int]] = []
            current_block = -1
            current: list[str] = []
            first = last = -1
            last_end = -1
            for index, (block, low, high) in enumerate(where):
                running, _ = readings[index]
                if index in visible:
                    owner = owner_of_visible.get(index)
                    material = (
                        owner is not None
                        and text is not None
                        and owner.line in own_copies
                        and not self.blocks[owner.block].in_cell  # Q101
                    )
                    tokens = self.lines[owner.line] if material and owner is not None else ()
                else:
                    material = (block, low) not in claimed_atoms and (
                        index not in self._stream_claimed
                    )
                    tokens = running
                contiguous = block == current_block and low == last_end
                if not material or not contiguous:
                    if current:
                        runs.append((current_block, current))
                        spans.append((first, last))
                    current = []
                if material:
                    if not current:
                        first = index
                    current.extend(tokens)
                    last = index
                current_block, last_end = block, high
            if current:
                runs.append((current_block, current))
                spans.append((first, last))
            return runs, spans

        def source_of(span: tuple[int, int], position: int) -> tuple[int, int]:
            """Where token ``position`` of the run over ``span`` comes from, for ned (ADR 0038):
            (the piece, or -1 minus the number of the held occurrence it stands for; the
            offset there)."""
            for index in range(span[0], span[1] + 1):
                if index in visible:
                    owner = owner_of_visible[index]
                    number = next(k for k, o in enumerate(self.occurrences) if o is owner)
                    key, size = -1 - number, len(self.lines[owner.line])
                else:
                    key, size = index, len(readings[index][0])
                if position < size:
                    return key, position
                position -= size
            raise IndexError("position beyond the run")

        partial: dict[int, tuple[int, int, int, Fraction, Fraction] | None] = {}
        region = Fraction(0)
        footnote = Fraction(0)
        for number, requirement in enumerate(self.ref.requirements):
            line = self.lines[requirement.line]
            if credits.get(number) is not None:
                if requirement.kind == "region":
                    region += len(line)
                else:
                    footnote += len(line)
                continue
            runs, spans = stretches_for(requirement.text)
            # Q101 (version 4.3): a stretch inside a table cell never credits a header or
            # footer requirement
            usable = [
                (order, tokens)
                for order, (block, tokens) in enumerate(runs)
                if not (requirement.kind == "region" and self.blocks[block].in_cell)
            ]
            closest = _closest_stretches(usable, line)
            if closest is None:
                partial[number] = None
                continue
            # the best stretch: the lowest NL, then the higher capped weight, then the
            # shorter, then the earlier (version 4.3, first reviewer R5)
            distance, tied = closest
            choice: tuple[Fraction, int, int, int, list[str], tuple[int, ...]] | None = None
            for length, order, start, stretch in tied:
                available = _available(stretch, pool)
                count, used = _common(stretch, line, available)
                weight = min(Fraction(count), (1 - distance) * len(line))
                if choice is None or (-weight, length, order, start) < (
                    -choice[0],
                    choice[1],
                    choice[2],
                    choice[3],
                ):
                    choice = (weight, length, order, start, stretch, used)
            assert choice is not None
            weight, length, order, start, stretch, used = choice
            for position in used:
                pool[stretch[position]] -= 1
                credited_tokens[stretch[position]] += 1
                self._taken.add(source_of(spans[order], start + position))  # for ned
            partial[number] = (runs[order][0], start, length, distance, weight)
            if requirement.kind == "region":
                region += weight
            else:
                footnote += weight
        return partial, region, footnote

    # ------------------------------------------------------------------ C5

    def _markers(
        self,
        readings: list[PieceReading],
        cut_elements: dict[int, list[tuple[str, ...]]],
        absorbed: set[int],
    ) -> tuple[int, int, int]:
        """C5 (Q95, Q65 (b)): elements set apart in the body stream count, in output order;
        those in absorbed copies are free, and as many back-links as they free; the first
        ``A`` counted are free; every further one adds its set-apart tokens. Elements in
        credited or held occurrences and labels never reach this count (Q95)."""
        freed = self.copy_elements  # A4: the surplus copies' own elements
        free = self.copy_elements
        candidates: list[tuple[int, bool, tuple[str, ...]]] = []
        for index, (_, apart) in enumerate(readings):
            groups = [tokens for _key, tokens in apart if tokens] + cut_elements.get(index, [])
            for tokens in groups:
                if index in absorbed:
                    freed += 1
                    free += 1
                else:
                    candidates.append((index, _is_backlink(tokens), tokens))
        counted_tokens = 0
        counted = 0
        backlinks_free = freed
        allowance = self.ref.allowance
        for index, is_backlink, tokens in candidates:
            if is_backlink and backlinks_free > 0:
                backlinks_free -= 1
                free += 1
                continue
            counted += 1
            if allowance > 0:
                allowance -= 1
                free += 1
                continue
            counted_tokens += len(tokens)
            self._counted_markers.setdefault(index, []).append(tokens)  # recorded for ned
        return counted_tokens, counted, free


_LABEL: Final = Occurrence(-1, -1, -1, -1, {}, 0, (0, 0, ()))


@dataclass
class _Out:
    """The body stream while :meth:`_Allocator._stream` builds it."""

    pieces: list[TextPiece]
    where: list[tuple[int, int, int]]
    visible: set[int]
    cut_elements: dict[int, list[tuple[str, ...]]]
    claimed: set[int]
    """Pieces of a claimed occurrence's side of a word cut on a reading (O3)."""
    emitted: set[int] = field(default_factory=set[int])
    words: list[int] = field(default_factory=list[int])
    """For each piece, the word of its block it is part of; -1 for a held line (ADR 0038)."""


def _drop_alternative(occurrence: Occurrence) -> None:
    """A3 two-way blocks: the first reading to be claimed or credited takes the block."""
    other = occurrence.alternative
    if other is not None and other.role == "intact":
        other.role = "dropped"


def _plain_word_list(piece: TextPiece) -> list[str]:
    sizes = piece.sizes or (1,) * len(piece.tokens)
    words: list[str] = []
    start = 0
    for size in sizes:
        words.append("".join(piece.tokens[start : start + size]))
        start += size
    return words


def _element_groups(word: _Word) -> list[tuple[str, ...]]:
    """Each element's set-apart tokens, in ``piece.elements`` order."""
    _, apart = word.piece.read_elements((False,) * word.piece.n_markers)
    by_key = dict(apart)
    return [by_key.get(key, ()) for key in word.piece.elements]


def _is_backlink(tokens: tuple[str, ...]) -> bool:
    return _BACKREF_TEXT.match(normalize_text("".join(tokens))) is not None


def _closest_stretches(
    usable: Sequence[tuple[int, Sequence[str]]], line: Sequence[str]
) -> tuple[Fraction, list[tuple[int, int, int, list[str]]]] | None:
    """C2: the stretches closest to ``line``, or ``None`` if none is closer than 0.5.

    The definition: over every run of ``usable`` (its order, its tokens), every start in it
    and every length from 1 to ``2n - 1`` (``n`` the line's length), take the normalized
    distance ``NL = Levenshtein(stretch, line) / max(len(stretch), n)``. The answer is the
    lowest ``NL`` and every stretch that has it, as ``(length, order, start, tokens)`` in the
    order of the runs, then of the starts, then of the lengths; and ``None`` if the lowest
    ``NL`` is not below 0.5.

    The search gives exactly that answer without computing every distance. Three things make
    it short, and each leaves out only stretches whose ``NL`` is 0.5 or more, which the
    answer never holds:

    * One table per start. The distances of the stretches of every length from one start are
      the last column of a single Levenshtein table, one row per token of the stretch.
    * A start is skipped when its longest stretch holds too few of the line's tokens. An
      alignment matches at most as many tokens as the stretch holds of the line's token
      types, so ``Levenshtein >= max(len(stretch), n) - hits``; ``NL < 0.5`` therefore needs
      ``hits > max(len(stretch), n) / 2 >= n / 2``, for the longest stretch all the more.
    * A start is left when the lowest value of a row, doubled, reaches the largest
      normalizer still to come. The lowest value of a row never falls from one row to the
      next, and the last column is one of its values.

    ``tests/scoring/test_allocation_stretch_search.py`` holds the search to the definition.
    """
    n = len(line)
    longest = 2 * n - 1
    if longest < 1:
        return None
    types = frozenset(line)
    #: the lowest NL so far as (distance, normalizer); fractions are compared by cross products
    lowest: tuple[int, int] | None = None
    tied: list[tuple[int, int, int, list[str]]] = []
    first_row = list(range(n + 1))
    for order, tokens in usable:
        size = len(tokens)
        #: hits[i]: how many of the first i tokens are of a type the line holds
        hits = [0] * (size + 1)
        for index, token in enumerate(tokens):
            hits[index + 1] = hits[index] + (token in types)
        for start in range(size):
            reach = min(longest, size - start)
            if 2 * (hits[start + reach] - hits[start]) <= n:
                continue
            ceiling = max(reach, n)
            previous = first_row
            for length in range(1, reach + 1):
                token = tokens[start + length - 1]
                left = length
                diagonal = previous[0]
                current = [left]
                for j in range(1, n + 1):
                    above = previous[j]
                    replaced = diagonal if token == line[j - 1] else diagonal + 1
                    stepped = (above if above < left else left) + 1
                    left = replaced if replaced < stepped else stepped
                    current.append(left)
                    diagonal = above
                normalizer = length if length > n else n
                if 2 * left < normalizer:
                    if lowest is None or left * lowest[1] < lowest[0] * normalizer:
                        lowest, tied = (left, normalizer), []
                    if left * lowest[1] == lowest[0] * normalizer:
                        tied.append((length, order, start, list(tokens[start : start + length])))
                if 2 * min(current) >= ceiling:
                    break
                previous = current
    if lowest is None:
        return None
    return Fraction(lowest[0], lowest[1]), tied


def _origins(
    sequences: dict[int, list[tuple[str, str, int]]],
) -> dict[tuple[int, int], tuple[int, int]]:
    """For each entry of C's per-block sequences (``_final_sequences``) from the body stream or
    a held occurrence: (its piece, or -1 minus the occurrence's number; its offset there). The
    entries of one piece or occurrence are its tokens in order (recorded for ned, ADR 0038)."""
    origin: dict[tuple[int, int], tuple[int, int]] = {}
    for block, entries in sequences.items():
        seen: Counter[int] = Counter()
        for position, (_, kind, ref) in enumerate(entries):
            if kind in ("body", "held", "heldnote"):
                origin[block, position] = (ref, seen[ref])
                seen[ref] += 1
    return origin


def _available(stretch: Sequence[str], pool: Counter[str]) -> list[bool]:
    """C2: a position holding type t is available if it is among the first P[t] of type t."""
    seen: Counter[str] = Counter()
    flags: list[bool] = []
    for token in stretch:
        seen[token] += 1
        flags.append(seen[token] <= pool[token])
    return flags


def _common(
    stretch: Sequence[str], line: Sequence[str], available: Sequence[bool]
) -> tuple[int, tuple[int, ...]]:
    """The most available positions one common subsequence of ``stretch`` and ``line`` holds,
    and those positions, earliest in the stretch position by position."""
    n, m = len(stretch), len(line)
    #: best[i][j]: for stretch[i:] and line[j:], (count, positions) with the most available
    #: positions and, among those, the earliest positions
    best: list[list[tuple[int, tuple[int, ...]]]] = [[(0, ())] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            options = [best[i + 1][j], best[i][j + 1]]
            if stretch[i] == line[j]:
                rest = best[i + 1][j + 1]
                if available[i]:
                    options.append((rest[0] + 1, (i, *rest[1])))
                else:
                    options.append(rest)
            best[i][j] = max(options, key=lambda item: (item[0], tuple(-p for p in item[1])))
    return best[0][0]
