"""Output text as the scorers consume it: pieces, and the two readings of a unit.

An output element that has the markup and text of a footnote marker may be a
marker (optional under policy section 2) or real content; markup alone cannot
tell (see :mod:`docularity.scoring.html_dom`). So wherever output text is
compared with ground truth, it is carried in both readings and the comparison
decides.
"""

from __future__ import annotations

import itertools
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from functools import cached_property
from typing import Final
from xml.etree.ElementTree import Element

from docularity.scoring.html_dom import Segment, extract_segments
from docularity.scoring.normalize import normalize_text
from docularity.scoring.tokens import tokenize

#: A piece read one way: the tokens of its running text, and the token groups of
#: the marker-shaped elements set apart from it (one group per element).
type Reading = tuple[tuple[str, ...], tuple[tuple[str, ...], ...]]


def _tokens(text: str) -> tuple[str, ...]:
    return tuple(tokenize(normalize_text(text)))


@dataclass(frozen=True)
class TextPiece:
    """A stretch of output text.

    Most pieces are plain: a run of tokens and no ``parts``.

    A piece with ``parts`` is one whitespace-delimited word that contains
    marker-shaped elements. Each such element may be a footnote marker or real
    content, so the word can be read in more than one way: with an element's
    text set apart from the word, or kept in place. ``tokens`` is the reading
    with every marker-shaped element set apart; :meth:`read` gives any other.

    For ``word<sup>1</sup>`` the readings are ``("word",)`` with the marker
    ``("1",)`` set apart, and ``("word1",)`` with nothing set apart.
    """

    tokens: tuple[str, ...]
    parts: tuple[Segment, ...] = ()

    @property
    def n_markers(self) -> int:
        return sum(1 for part in self.parts if part.marker)

    @property
    def marker_tokens(self) -> tuple[str, ...]:
        """Tokens of every marker-shaped element in the piece."""
        apart = self.read([False] * self.n_markers)[1]
        return tuple(token for element in apart for token in element)

    @property
    def inline_tokens(self) -> tuple[str, ...]:
        """The word's tokens with every marker-shaped element kept in place."""
        return self.read([True] * self.n_markers)[0]

    def read(self, inline: Sequence[bool]) -> Reading:
        """Read the word with some marker-shaped elements kept in place.

        ``inline[k]`` says whether the k-th marker-shaped element's text stays in
        the word. Returns the word's tokens and, per element set apart, its tokens.
        """
        if not self.parts:
            return self.tokens, ()
        kept: list[str] = []
        apart: list[tuple[str, ...]] = []
        marker_index = 0
        for part in self.parts:
            if not part.marker:
                kept.append(part.text)
                continue
            if inline[marker_index]:
                kept.append(part.text)
            else:
                apart.append(_tokens(part.text))
            marker_index += 1
        return _tokens("".join(kept)), tuple(apart)


def _words(segments: Iterable[Segment]) -> Iterator[list[Segment]]:
    """Group segments into whitespace-delimited words.

    Whitespace is every character ``str.split`` treats as such, which is the set
    normalization maps to a space. Normalization never turns a whitespace
    character into anything else or the other way round, so splitting before
    normalizing gives the same words as splitting after.
    """
    word: list[Segment] = []
    for segment in segments:
        chunks = segment.text.split()
        if not chunks:
            if segment.text and word:  # all whitespace: a word boundary
                yield word
                word = []
            continue
        if segment.text[0].isspace() and word:
            yield word
            word = []
        for index, chunk in enumerate(chunks):
            if index > 0 and word:
                yield word
                word = []
            word.append(Segment(chunk, segment.marker))
        if segment.text[-1].isspace() and word:
            yield word
            word = []
    if word:
        yield word


def text_pieces(segments: Iterable[Segment]) -> tuple[TextPiece, ...]:
    """Turn visible-text segments into pieces, merging runs of plain words."""
    pieces: list[TextPiece] = []
    plain: list[str] = []

    def flush() -> None:
        if plain:
            pieces.append(TextPiece(tokens=tuple(plain)))
            plain.clear()

    for word in _words(segments):
        if not any(part.marker for part in word):
            plain.extend(_tokens("".join(part.text for part in word)))
            continue
        flush()
        pieces.append(
            TextPiece(
                tokens=_tokens("".join(part.text for part in word if not part.marker)),
                parts=tuple(word),
            )
        )
    flush()
    return tuple(pieces)


#: A word with at most this many marker-shaped elements is tried in every
#: reading; beyond that only with all of them set apart or all of them kept.
MAX_WORD_MARKERS: Final = 6


@dataclass(frozen=True)
class UnitText:
    """The text of one unit of the output (a heading or a table cell).

    A unit is compared with a ground-truth unit as a whole. If it contains
    marker-shaped elements, each of them may be a footnote marker (optional
    under policy section 2) or content, so the unit can be read in several ways.
    Listing them all would be exponential; :meth:`matches` decides instead
    whether *some* reading equals a given token sequence.
    """

    pieces: tuple[TextPiece, ...]

    @classmethod
    def plain(cls, tokens: tuple[str, ...]) -> UnitText:
        """Text without marker-shaped elements."""
        return cls(pieces=(TextPiece(tokens=tokens),) if tokens else ())

    @cached_property
    def n_markers(self) -> int:
        return sum(piece.n_markers for piece in self.pieces)

    @cached_property
    def tokens(self) -> tuple[str, ...]:
        """The reading with every marker-shaped element set apart."""
        return tuple(token for piece in self.pieces for token in piece.tokens)

    @cached_property
    def inline_tokens(self) -> tuple[str, ...]:
        """The reading with every marker-shaped element kept in place."""
        return tuple(token for piece in self.pieces for token in piece.inline_tokens)

    @property
    def blank(self) -> bool:
        """True if the unit holds no text at all, not even a marker."""
        return not self.inline_tokens

    def extremes(self, *, markers_possible: bool) -> tuple[tuple[str, ...], ...]:
        """The readings that are used where no exact match is asked for.

        In a document with footnotes: everything set apart, and everything kept.
        In a document without footnotes there is no marker a marker-shaped
        element could be, so its text is content and only the second is open.
        """
        if markers_possible and self.n_markers:
            return (self.tokens, self.inline_tokens)
        return (self.inline_tokens,)

    def content(self, *, markers_possible: bool) -> tuple[str, ...]:
        """The unit's text when there is no ground-truth unit to compare it with:
        every marker-shaped element taken for a marker where it can be one."""
        return self.extremes(markers_possible=markers_possible)[0]

    def matches(self, wanted: tuple[str, ...], *, markers_possible: bool) -> bool:
        """True if one of the open readings is exactly ``wanted``.

        Each marker-shaped element is decided on its own, so a unit with a real
        footnote marker next to a linked page number matches its ground truth.
        The readings of one word are tried one by one; words are independent,
        so the positions of ``wanted`` that can be reached are carried from word
        to word instead of multiplying the readings out.
        """
        if not markers_possible or not self.n_markers:
            return wanted == self.inline_tokens
        reachable = {0}
        for piece in self.pieces:
            readings = _word_readings(piece)
            advanced: set[int] = set()
            for position in reachable:
                for reading in readings:
                    end = position + len(reading)
                    if wanted[position:end] == reading:
                        advanced.add(end)
            if not advanced:
                return False
            reachable = advanced
        return len(wanted) in reachable


def _word_readings(piece: TextPiece) -> tuple[tuple[str, ...], ...]:
    """The distinct token sequences a piece can be read as."""
    count = piece.n_markers
    if count == 0:
        return (piece.tokens,)
    if count > MAX_WORD_MARKERS:
        return tuple(dict.fromkeys((piece.tokens, piece.inline_tokens)))
    readings = (piece.read(mask)[0] for mask in itertools.product((False, True), repeat=count))
    return tuple(dict.fromkeys(readings))


def unit_text(element: Element) -> UnitText:
    """The visible text under ``element`` as a unit."""
    return UnitText(pieces=text_pieces(extract_segments(element)))
