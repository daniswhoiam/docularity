"""Output text as the scorers consume it: pieces, units, and their readings.

An output element that has the markup and text of a footnote marker may be a
marker (optional under policy section 2) or real content; markup alone cannot
tell (see :mod:`docularity.scoring.html_dom`). So wherever output text is
compared with ground truth, it is carried with every reading open: each such
element's text kept in place or set apart, the element decided as a whole.

A marker-shaped element may stand inside another (a linked number holding a
footnote marker, ``<a href="#a1">2<sup>1</sup></a>``). The outer element is set
apart as a whole or kept, and if it is kept, each element inside it is decided
on its own (Q58, ADR 0006): such a word reads "21", "2" or nothing.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from functools import cached_property
from xml.etree.ElementTree import Element

from docularity.scoring.html_dom import OPENS_HEADING, OPENS_ITEM, Segment, extract_segments
from docularity.scoring.labels import is_label
from docularity.scoring.lattice import (
    Group,
    Lattice,
    Part,
    build_lattice,
    same_tokens,
    token_lattice,
)
from docularity.scoring.normalize import normalize_text
from docularity.scoring.noted import NotedText
from docularity.scoring.tokens import tokenize

#: A piece read one way: the tokens of its running text, and the token groups of
#: the marker-shaped elements set apart from it (one group per element).
type Reading = tuple[tuple[str, ...], tuple[tuple[str, ...], ...]]

#: Which marker-shaped elements a stretch of text lies in, outermost first: the
#: element numbers of :class:`Segment`, or a key of its own for a segment whose
#: element is not numbered. Empty for running text.
type Path = tuple[object, ...]


def tokens_of(text: str) -> tuple[str, ...]:
    """The tokens of a stretch of output text: normalized, then tokenized."""
    return tuple(tokenize(normalize_text(text)))


_tokens = tokens_of


def segment_path(segment: Segment, own: object) -> Path:
    """The elements ``segment`` lies in; ``own`` stands for an unnumbered element."""
    if not segment.marker:
        return ()
    return (*segment.outer, segment.element if segment.element is not None else own)


@dataclass
class _Open:
    """An element while its items are collected."""

    key: object
    items: list[str | _Open]


def nested_items(texts: Sequence[tuple[str, Path]]) -> list[Part | Group]:
    """Texts with the elements they lie in, as lattice items.

    Each element becomes one optional item around its text and the elements
    inside it: an optional :class:`Part` if it holds nothing but text (always so
    without nesting, which keeps those lattices exactly as they were), otherwise
    a :class:`Group`. Neighbouring texts of the same element are joined. An
    element whose text holds whitespace separates the words on either side of it
    when it is left out.
    """
    root: list[str | _Open] = []
    #: the elements open at this point, outermost first
    stack: list[_Open] = []
    for text, path in texts:
        depth = 0
        while depth < len(stack) and depth < len(path) and stack[depth].key == path[depth]:
            depth += 1
        del stack[depth:]
        for key in path[depth:]:
            opened = _Open(key, [])
            (stack[-1].items if stack else root).append(opened)
            stack.append(opened)
        target = stack[-1].items if stack else root
        if target and isinstance(target[-1], str):
            target[-1] += text
        else:
            target.append(text)
    return [_as_item(item) for item in root]


def _as_item(item: str | _Open) -> Part | Group:
    if isinstance(item, str):
        return Part(item)
    children = [_as_item(child) for child in item.items]
    gap = any(_has_space(child) for child in children)
    if len(children) == 1 and isinstance(children[0], Part) and not children[0].optional:
        return Part(children[0].text, optional=True, gap=gap)
    return Group(tuple(children), gap=gap)


def _has_space(item: Part | Group) -> bool:
    if isinstance(item, Part):
        return any(char.isspace() for char in item.text)
    return any(_has_space(child) for child in item.items)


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

    The marker-shaped elements of a word are numbered in the order they open, an
    element before the elements inside it (:attr:`elements`). A reading says for
    each whether it is kept; an element inside one that is set apart is set apart
    with it and is not decided on its own.
    """

    tokens: tuple[str, ...]
    parts: tuple[Segment, ...] = ()
    sizes: tuple[int, ...] = field(default=(), compare=False)
    """For a plain piece: how many tokens each of its words has, in order."""

    @cached_property
    def paths(self) -> tuple[Path, ...]:
        """For each part, the marker-shaped elements it lies in, outermost first."""
        return tuple(segment_path(part, ("part", index)) for index, part in enumerate(self.parts))

    @cached_property
    def elements(self) -> tuple[object, ...]:
        """The marker-shaped elements of the word, in the order they open."""
        return tuple(dict.fromkeys(key for path in self.paths for key in path))

    @cached_property
    def _numbers(self) -> dict[object, int]:
        return {key: number for number, key in enumerate(self.elements)}

    @property
    def n_markers(self) -> int:
        return len(self.elements)

    @property
    def label(self) -> bool:
        """True for a typed list label (:mod:`docularity.scoring.labels`): a word
        of its own whose :attr:`tokens` are empty (the label set apart) and whose
        :attr:`inline_tokens` are the label read as content."""
        return bool(self.parts) and self.parts[0].label

    @property
    def marker_tokens(self) -> tuple[str, ...]:
        """Tokens of every marker-shaped element in the piece."""
        apart = self.read([False] * self.n_markers)[1]
        return tuple(token for element in apart for token in element)

    @property
    def inline_tokens(self) -> tuple[str, ...]:
        """The word's tokens with every marker-shaped element kept in place."""
        return self.read([True] * self.n_markers)[0]

    @cached_property
    def _flat(self) -> tuple[int, ...] | None:
        """Without nesting: the number of each part's element (-1 for running text)."""
        if any(len(path) > 1 for path in self.paths):
            return None
        numbers = self._numbers
        return tuple(numbers[path[0]] if path else -1 for path in self.paths)

    def _split(self, inline: Sequence[bool]) -> tuple[str, dict[object, list[str]]]:
        """The text kept in place, and the text of each element set apart whose
        surrounding elements are all kept, in the order they open."""
        kept: list[str] = []
        apart: dict[object, list[str]] = {}
        flat = self._flat
        if flat is not None:
            elements = self.elements
            for part, number in zip(self.parts, flat, strict=True):
                if number < 0 or inline[number]:
                    kept.append(part.text)
                else:
                    apart.setdefault(elements[number], []).append(part.text)
            return "".join(kept), apart
        numbers = self._numbers
        for part, path in zip(self.parts, self.paths, strict=True):
            owner = next((key for key in path if not inline[numbers[key]]), None)
            if owner is None:
                kept.append(part.text)
            else:
                apart.setdefault(owner, []).append(part.text)
        return "".join(kept), apart

    def read(self, inline: Sequence[bool]) -> Reading:
        """Read the word with some marker-shaped elements kept in place.

        ``inline[k]`` says whether the k-th marker-shaped element's text stays in
        the word. Returns the word's tokens and, per element set apart, its tokens.
        """
        tokens, apart = self.read_elements(inline)
        return tokens, tuple(group for _, group in apart)

    def read_elements(
        self, inline: Sequence[bool]
    ) -> tuple[tuple[str, ...], tuple[tuple[object, tuple[str, ...]], ...]]:
        """:meth:`read`, with the element of each group set apart."""
        if not self.parts:
            return self.tokens, ()
        kept, apart = self._split(inline)
        return _tokens(kept), tuple((key, _tokens("".join(texts))) for key, texts in apart.items())

    def running(self, inline: Sequence[bool]) -> tuple[str, ...]:
        """The running-text tokens of a reading, without tokenizing what is set apart."""
        if not self.parts:
            return self.tokens
        return _tokens(self._split(inline)[0])

    def set_apart(self, inline: Sequence[bool]) -> int:
        """How many elements a reading sets apart, not counting those inside one."""
        if self._flat is not None:
            return sum(1 for keep in inline if not keep)
        return len(self._split(inline)[1])

    def outermost(self) -> list[tuple[object, str]]:
        """Each outermost marker-shaped element of the word with its whole text in
        the word (the text of the elements inside it included), in order."""
        found: dict[object, list[str]] = {}
        for part, path in zip(self.parts, self.paths, strict=True):
            if path:
                found.setdefault(path[0], []).append(part.text)
        return [(key, "".join(texts)) for key, texts in found.items()]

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
        return build_lattice(
            nested_items(
                [(part.text, path) for part, path in zip(self.parts, self.paths, strict=True)]
            )
        )


#: A word, whether a typed list label may stand as it (the first word after the
#: start of a list item or of a line in a table cell), and whether a block
#: boundary stands between it and the word before.
type _Word = tuple[list[Segment], bool, bool]


def _words(segments: Iterable[Segment]) -> Iterator[_Word]:
    """Group segments into whitespace-delimited words.

    Whitespace is every character ``str.split`` treats as such, which is the set
    normalization maps to a space. Normalization never turns a whitespace
    character into anything else or the other way round (it removes
    default-ignorable code points, none of which is whitespace), so splitting
    before normalizing gives the same words as splitting after.
    """
    word: list[Segment] = []
    flags: tuple[bool, bool] = (False, False)
    #: for the next word: a label may stand as it; a block boundary came first
    opens = fresh = False
    for segment in segments:
        if segment.boundary:
            if word:
                yield word, flags[0], flags[1]
                word = []
            fresh = True
            if segment.boundary == OPENS_ITEM:
                opens = True
            elif segment.boundary == OPENS_HEADING:
                opens = False
            continue
        chunks = segment.text.split()
        if not chunks:
            if segment.text and word:  # all whitespace: a word boundary
                yield word, flags[0], flags[1]
                word = []
            continue
        if segment.text[0].isspace() and word:
            yield word, flags[0], flags[1]
            word = []
        for index, chunk in enumerate(chunks):
            if index > 0 and word:
                yield word, flags[0], flags[1]
                word = []
            if not word:
                flags = (opens, fresh)
                opens = fresh = False
            word.append(Segment(chunk, segment.marker, segment.element, segment.outer))
        if segment.text[-1].isspace() and word:
            yield word, flags[0], flags[1]
            word = []
    if word:
        yield word, flags[0], flags[1]


def _label(words: Sequence[_Word], position: int) -> str | None:
    """The raw text of the word at ``position`` if it is a typed list label
    (:mod:`docularity.scoring.labels`, ADR 0022 A4): a word where a label may
    stand, all running text, label-shaped, and followed by another word on the
    same line."""
    word, opens, _ = words[position]
    if not opens or position + 1 >= len(words) or words[position + 1][2]:
        return None
    if any(part.marker for part in word):
        return None
    text = "".join(part.text for part in word)
    return text if is_label(normalize_text(text)) else None


def text_pieces(segments: Iterable[Segment]) -> tuple[TextPiece, ...]:
    """Turn visible-text segments into pieces, merging runs of plain words.

    A typed list label becomes a piece of its own (:attr:`TextPiece.label`).
    """
    pieces: list[TextPiece] = []
    plain: list[str] = []
    sizes: list[int] = []

    def flush() -> None:
        if plain:
            pieces.append(TextPiece(tokens=tuple(plain), sizes=tuple(sizes)))
            plain.clear()
            sizes.clear()

    words = list(_words(segments))
    for position, (word, _, _) in enumerate(words):
        label = _label(words, position)
        if label is not None:
            flush()
            pieces.append(TextPiece(tokens=(), parts=(Segment(label, marker=False, label=True),)))
            continue
        if not any(part.marker for part in word):
            tokens = _tokens("".join(part.text for part in word))
            if tokens:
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


@dataclass(frozen=True)
class OutputBlock:
    """A block of the output (ADR 0028 O1): a maximal stretch of text not interrupted by the
    start or end of a block element other than ``br``, as its words."""

    words: tuple[TextPiece, ...]
    """Each whitespace-delimited word as a piece of its own: a plain word, a word with
    marker-shaped elements, or a typed list label (:attr:`TextPiece.label`)."""
    in_cell: bool
    """True if the block stands in a table cell."""


def _word_pieces(segments: Iterable[Segment]) -> list[TextPiece]:
    words = list(_words(segments))
    pieces: list[TextPiece] = []
    for position, (word, _, _) in enumerate(words):
        label = _label(words, position)
        if label is not None:
            pieces.append(TextPiece(tokens=(), parts=(Segment(label, marker=False, label=True),)))
        elif not any(part.marker for part in word):
            tokens = _tokens("".join(part.text for part in word))
            if tokens:
                pieces.append(TextPiece(tokens=tokens, sizes=(len(tokens),)))
        else:
            pieces.append(
                TextPiece(
                    tokens=_tokens("".join(part.text for part in word if not part.marker)),
                    parts=tuple(word),
                )
            )
    return pieces


def output_blocks(segments: Iterable[Segment]) -> tuple[OutputBlock, ...]:
    """The output's blocks in output order (ADR 0028 O1). A back-link of a Markdown footnote
    stands in a block of its own, as the renderer writes it."""
    blocks: list[OutputBlock] = []
    current: list[Segment] = []
    in_cell = False

    def flush() -> None:
        words = _word_pieces(current)
        if words:
            blocks.append(OutputBlock(words=tuple(words), in_cell=in_cell))

    for segment in segments:
        if segment.boundary and not segment.br:
            flush()
            current = [segment]
            in_cell = segment.in_cell
            continue
        current.append(segment)
    flush()
    return tuple(blocks)


def _common(one: Path, other: Path) -> Path:
    size = 0
    while size < min(len(one), len(other)) and one[size] == other[size]:
        size += 1
    return one[:size]


def _unit_parts(pieces: Sequence[TextPiece], *, markers: bool = True) -> list[Part | Group]:
    """The items of a unit for its lattice: plain text, and each marker-shaped
    element as one optional item, decided as a whole also where its text spans
    several words. The space between two words belongs to every element both
    words lie in. A typed list label is an optional item too; without
    ``markers``, marker-shaped elements are plain text and only labels are
    optional."""
    texts: list[tuple[str, Path]] = []
    last: Path = ()
    for number, piece in enumerate(pieces):
        if not piece.parts:
            first: Path = ()
            words = [(" ".join(piece.tokens), first)]
        else:
            paths = [
                (*part.outer, part.element if part.element is not None else (number, index))
                if part.marker and markers
                else (("label", number),)
                if part.label
                else ()
                for index, part in enumerate(piece.parts)
            ]
            words = [(part.text, path) for part, path in zip(piece.parts, paths, strict=True)]
        if number:
            texts.append((" ", _common(last, words[0][1])))
        texts.extend(words)
        last = words[-1][1]
    return nested_items(texts)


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
    def n_labels(self) -> int:
        """Typed list labels (:mod:`docularity.scoring.labels`): optional in every
        document, whether or not it has footnotes."""
        return sum(1 for piece in self.pieces if piece.label)

    def _open(self, *, markers_possible: bool) -> bool:
        """True if the unit can be read in more than one way."""
        return bool((markers_possible and self.n_markers) or self.n_labels)

    @cached_property
    def _labels_apart(self) -> tuple[str, ...]:
        """Every typed list label set apart, every marker-shaped element kept."""
        return tuple(
            token for piece in self.pieces if not piece.label for token in piece.inline_tokens
        )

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
        element could be, so its text is content: the typed list labels set
        apart, and everything kept (the first only if there are labels).
        """
        if markers_possible and self.n_markers:
            return (self.tokens, self.inline_tokens)
        if self.n_labels:
            return (self._labels_apart, self.inline_tokens)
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

    @cached_property
    def label_lattice(self) -> Lattice:
        """Every marker-shaped element kept, each typed list label kept or set apart."""
        return build_lattice(_unit_parts(self.pieces, markers=False))

    def readings(self, *, markers_possible: bool) -> Lattice:
        """The readings that are open: all of them where a marker-shaped element
        can be a marker; otherwise those that keep every marker-shaped element,
        with each typed list label kept or set apart."""
        if markers_possible and self.n_markers:
            return self.lattice
        return self.label_lattice if self.n_labels else self.kept_lattice

    def spells(self, target: NotedText, *, markers_possible: bool) -> bool:
        """True if an open reading has the tokens of some reading of ``target``."""
        if not self._open(markers_possible=markers_possible) and not target.n_references:
            return self.inline_tokens == target.tokens
        return same_tokens(self.readings(markers_possible=markers_possible), target.lattice)

    def matches(self, wanted: tuple[str, ...], *, markers_possible: bool) -> bool:
        """True if one of the open readings is exactly ``wanted``."""
        if not self._open(markers_possible=markers_possible):
            return wanted == self.inline_tokens
        return same_tokens(self.readings(markers_possible=markers_possible), token_lattice(wanted))


def unit_text(element: Element) -> UnitText:
    """The visible text under ``element`` as a unit."""
    return UnitText(pieces=text_pieces(extract_segments(element)))
