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


#: A unit with at most this many marker-shaped elements has every reading listed;
#: beyond that only the two in which all of them are read the same way.
MAX_UNIT_MARKERS: Final = 6


@dataclass(frozen=True)
class UnitText:
    """The text of one unit of the output (a heading or a table cell).

    A unit is compared with a ground-truth unit as a whole, so it carries every
    way its text can be read: ``readings[0]`` has all marker-shaped elements set
    apart, the last has all of them kept in place. Text without such elements
    has exactly one reading.
    """

    readings: tuple[tuple[str, ...], ...]

    @classmethod
    def plain(cls, tokens: tuple[str, ...]) -> UnitText:
        """Text without marker-shaped elements."""
        return cls(readings=(tokens,))

    @property
    def tokens(self) -> tuple[str, ...]:
        """The reading with every marker-shaped element set apart."""
        return self.readings[0]

    @property
    def inline_tokens(self) -> tuple[str, ...]:
        """The reading with every marker-shaped element kept in place."""
        return self.readings[-1]

    @property
    def blank(self) -> bool:
        """True if the unit holds no text at all, not even a marker."""
        return not self.inline_tokens

    def readings_when(self, *, markers_possible: bool) -> tuple[tuple[str, ...], ...]:
        """The readings that are open in a document.

        In a document with footnotes a marker-shaped element may be a footnote
        marker (optional under policy section 2) or content, so every reading
        is open. In a document without footnotes there is no marker it could
        be: its text is content, and the only reading keeps everything in place.
        """
        return self.readings if markers_possible else self.readings[-1:]

    def matches(self, wanted: tuple[str, ...], *, markers_possible: bool) -> bool:
        """True if one of the open readings is exactly ``wanted``."""
        return wanted in self.readings_when(markers_possible=markers_possible)

    def content(self, *, markers_possible: bool) -> tuple[str, ...]:
        """The unit's text when there is no ground-truth unit to compare it with:
        every marker-shaped element taken for a marker where it can be one."""
        return self.readings_when(markers_possible=markers_possible)[0]


def unit_text(element: Element) -> UnitText:
    """Every reading of the visible text under ``element``."""
    pieces = text_pieces(extract_segments(element))
    n_markers = sum(piece.n_markers for piece in pieces)
    if n_markers == 0:
        return UnitText.plain(tuple(token for piece in pieces for token in piece.tokens))
    if n_markers > MAX_UNIT_MARKERS:
        masks: list[tuple[bool, ...]] = [(False,) * n_markers, (True,) * n_markers]
    else:
        # Ordered so that "all set apart" comes first and "all kept" last.
        masks = sorted(itertools.product((False, True), repeat=n_markers), key=sum)
    # Keeping an element in place adds its characters, so the last reading
    # (everything kept) is longer than every other and never a duplicate.
    readings: list[tuple[str, ...]] = []
    for mask in masks:
        tokens: list[str] = []
        offset = 0
        for piece in pieces:
            tokens.extend(piece.read(mask[offset : offset + piece.n_markers])[0])
            offset += piece.n_markers
        reading = tuple(tokens)
        if reading not in readings:
            readings.append(reading)
    return UnitText(readings=tuple(readings))
