"""Output text as the scorers consume it: pieces, units, and their readings.

An output element that has the markup and text of a footnote marker may be a
marker (optional under policy section 2) or real content; markup alone cannot
tell (see :mod:`docularity.scoring.html_dom`). So wherever output text is
compared with ground truth, it is carried with every reading open: each such
element's text kept in place or set apart, the element decided as a whole.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from functools import cached_property
from xml.etree.ElementTree import Element

from docularity.scoring.html_dom import Segment, extract_segments
from docularity.scoring.lattice import Lattice, Part, build_lattice, same_tokens, token_lattice
from docularity.scoring.normalize import normalize_text
from docularity.scoring.noted import NotedText
from docularity.scoring.tokens import tokenize

#: A piece read one way: the tokens of its running text, and the token groups of
#: the marker-shaped elements set apart from it (one group per element).
type Reading = tuple[tuple[str, ...], tuple[tuple[str, ...], ...]]


def tokens_of(text: str) -> tuple[str, ...]:
    """The tokens of a stretch of output text: normalized, then tokenized."""
    return tuple(tokenize(normalize_text(text)))


_tokens = tokens_of


@dataclass(frozen=True)
class TextPiece:
    """A stretch of output text.

    Most pieces are plain: a run of words without marker-shaped elements, carried
    as tokens, and no ``parts``.

    A piece with ``parts`` is one whitespace-delimited word that contains
    marker-shaped elements. Each such element may be a footnote marker or real
    content, so the word can be read in more than one way: with an element's
    text set apart from the word, or kept in place. ``tokens`` is the reading
    with every marker-shaped element set apart; :meth:`read` gives any other. An
    element whose text holds whitespace reaches into more than one word; its
    parts in each word carry the same :attr:`Segment.element`.

    For ``word<sup>1</sup>`` the readings are ``("word",)`` with the marker
    ``("1",)`` set apart, and ``("word1",)`` with nothing set apart.
    """

    tokens: tuple[str, ...]
    parts: tuple[Segment, ...] = ()
    sizes: tuple[int, ...] = field(default=(), compare=False)
    """For a plain piece: how many tokens each of its words has, in order."""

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

    def words(self) -> Iterator[str]:
        """The normalized words of a plain piece."""
        start = 0
        for size in self.sizes:
            yield "".join(self.tokens[start : start + size])
            start += size

    @cached_property
    def word_lattice(self) -> Lattice:
        """Every reading of a piece with parts, each marker-shaped element of the
        word decided on its own (an element reaching into other words is decided
        here for this word only)."""
        return build_lattice([Part(part.text, optional=part.marker) for part in self.parts])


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
            word.append(Segment(chunk, segment.marker, segment.element))
        if segment.text[-1].isspace() and word:
            yield word
            word = []
    if word:
        yield word


def text_pieces(segments: Iterable[Segment]) -> tuple[TextPiece, ...]:
    """Turn visible-text segments into pieces, merging runs of plain words."""
    pieces: list[TextPiece] = []
    plain: list[str] = []
    sizes: list[int] = []

    def flush() -> None:
        if plain:
            pieces.append(TextPiece(tokens=tuple(plain), sizes=tuple(sizes)))
            plain.clear()
            sizes.clear()

    for word in _words(segments):
        if not any(part.marker for part in word):
            tokens = _tokens("".join(part.text for part in word))
            plain.extend(tokens)
            sizes.append(len(tokens))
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


def _unit_parts(pieces: Sequence[TextPiece]) -> list[Part]:
    """The parts of a unit for its lattice: plain text, and each marker-shaped
    element as one optional part, also where its text spans several words."""
    #: (raw text, element key or None for running text)
    raw: list[tuple[str, object]] = []
    for number, piece in enumerate(pieces):
        if number:
            raw.append((" ", None))
        if not piece.parts:
            raw.append((" ".join(piece.tokens), None))
            continue
        for index, part in enumerate(piece.parts):
            if not part.marker:
                raw.append((part.text, None))
            elif part.element is not None:
                raw.append((part.text, part.element))
            else:
                raw.append((part.text, (number, index)))
    merged: list[tuple[str, object]] = []
    for text, key in raw:
        if merged and key is not None and merged[-1][1] == key:
            merged[-1] = (merged[-1][0] + text, key)
        elif (
            len(merged) >= 2
            and key is not None
            and merged[-1] == (" ", None)
            and merged[-2][1] == key
        ):
            merged[-2:] = [(merged[-2][0] + " " + text, key)]
        elif merged and key is None and merged[-1][1] is None:
            merged[-1] = (merged[-1][0] + text, None)
        else:
            merged.append((text, key))
    return [
        Part(text, optional=key is not None, gap=key is not None and any(c.isspace() for c in text))
        for text, key in merged
    ]


@dataclass(frozen=True)
class UnitText:
    """The text of one unit of the output (a heading or a table cell).

    A unit is compared with a ground-truth unit as a whole. If it contains
    marker-shaped elements, each of them may be a footnote marker (optional
    under policy section 2) or content, so the unit can be read in several ways.
    Listing them all would be exponential; :meth:`spells` decides instead
    whether *some* reading has the tokens of *some* reading of the ground truth
    (:mod:`docularity.scoring.lattice`).
    """

    pieces: tuple[TextPiece, ...]

    @classmethod
    def plain(cls, tokens: tuple[str, ...]) -> UnitText:
        """Text without marker-shaped elements."""
        return cls(pieces=(TextPiece(tokens=tokens, sizes=(len(tokens),)),) if tokens else ())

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

    @cached_property
    def lattice(self) -> Lattice:
        """Every reading: each marker-shaped element kept in place or set apart."""
        return build_lattice(_unit_parts(self.pieces))

    @cached_property
    def kept_lattice(self) -> Lattice:
        """The one reading with every marker-shaped element kept in place."""
        return token_lattice(self.inline_tokens)

    def readings(self, *, markers_possible: bool) -> Lattice:
        """The readings that are open: all of them where a marker-shaped element
        can be a marker, otherwise the one that keeps everything."""
        return self.lattice if markers_possible and self.n_markers else self.kept_lattice

    def spells(self, target: NotedText, *, markers_possible: bool) -> bool:
        """True if an open reading has the tokens of some reading of ``target``."""
        if not (markers_possible and self.n_markers) and not target.n_references:
            return self.inline_tokens == target.tokens
        return same_tokens(self.readings(markers_possible=markers_possible), target.lattice)

    def matches(self, wanted: tuple[str, ...], *, markers_possible: bool) -> bool:
        """True if one of the open readings is exactly ``wanted``."""
        if not markers_possible or not self.n_markers:
            return wanted == self.inline_tokens
        return same_tokens(self.lattice, token_lattice(wanted))


def unit_text(element: Element) -> UnitText:
    """The visible text under ``element`` as a unit."""
    return UnitText(pieces=text_pieces(extract_segments(element)))
