"""Projections of an engine's Markdown output into the views the scorers compare."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass

from docularity.scoring.html_dom import Segment, extract_segments, parse_markdown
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
    marker-shaped elements (see :mod:`docularity.scoring.html_dom`). Each such
    element may be a footnote marker (optional, policy section 2) or real
    content, so the word can be read in more than one way: with an element's
    text set apart from the word, or kept in place. ``tokens`` is the reading
    with every marker-shaped element set apart; :meth:`read` gives any other.

    For ``word<sup>1</sup>`` the readings are ``("word",)`` with the marker
    ``("1",)`` set apart, and ``("word1",)`` with nothing set apart. The scorer
    picks a reading with the ground truth in hand.
    """

    tokens: tuple[str, ...]
    parts: tuple[Segment, ...] = ()

    @property
    def n_markers(self) -> int:
        return sum(1 for part in self.parts if part.marker)

    @property
    def marker_tokens(self) -> tuple[str, ...]:
        """Tokens of every marker-shaped element in the piece."""
        return tuple(
            token for element in self.read([False] * self.n_markers)[1] for token in element
        )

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


@dataclass(frozen=True)
class Candidate:
    """All views of one engine output."""

    text: tuple[TextPiece, ...]
    """The visible text in output order."""

    @property
    def text_tokens(self) -> tuple[str, ...]:
        """Tokens of the running text, every marker-shaped element set apart."""
        return tuple(token for piece in self.text for token in piece.tokens)

    @property
    def marker_tokens(self) -> tuple[str, ...]:
        """Tokens that sit inside marker-shaped elements."""
        return tuple(token for piece in self.text for token in piece.marker_tokens)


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


def project_markdown(markdown: str) -> Candidate:
    """Project engine output. Raises ``ProjectionError`` if it cannot be interpreted."""
    return Candidate(text=text_pieces(extract_segments(parse_markdown(markdown))))
