"""Texts with optional parts, and exact comparison of their readings (policy sections 2 and 5).

Both sides of a comparison can hold text that may or may not be there:

* in engine output, a marker-shaped element may be a footnote marker, which
  policy section 2 makes optional, or content (see
  :mod:`docularity.scoring.html_dom`); it is decided as a whole: its text is
  kept in place or set apart. An element inside another is decided on its own
  only where the outer one is kept (a :class:`Group`, Q58);
* in the ground truth, the text of a footnote may stand inline at its reference
  ("Inline placement of the footnote text is also accepted", policy section 2);
  each reference is decided on its own.

A :class:`Lattice` holds every reading of such a text at once, and
:func:`same_tokens` decides whether some reading of one text and some reading of
another give the same token sequence, without listing readings.

Exactness
---------
A reading is the concatenation of the parts it keeps, normalized and tokenized
as a whole (policy section 5; :func:`docularity.scoring.normalize.normalize_text`
and :func:`docularity.scoring.tokens.tokenize`). Neither step works part by part
in general: tokens run across part boundaries ("Seite" + "1" is one token), and
Unicode normalization can combine a character with the one before it. The
lattice is therefore built on the raw text, the way normalization itself works:

* whitespace ends a word, and nothing on one side of it ever changes the other;
* inside a word, text before a *stable* character (:func:`is_stable`) is final:
  NFC never changes anything across the boundary just before such a character
  (the boundary is not inside a canonical reordering, and the character never
  combines with what precedes it). What follows the last stable character stays
  pending until the next part has been seen.

A lattice node is the pending text after some parts, and an edge carries the
normalized characters that became final and the word boundaries passed. Readings
that leave the same pending text share a node, so a lattice has at most a few
nodes per part. Two token sequences are equal exactly when their characters are
equal and every two neighbouring characters that are not punctuation are
separated by a word boundary in both or in neither (a punctuation character is a
token of its own wherever it stands): that is what :func:`same_tokens` checks
while it walks both lattices in step.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from functools import cache, cached_property
from typing import Final

from docularity.scoring.normalize import is_default_ignorable, normalize_text
from docularity.scoring.tokens import is_punctuation

#: A word boundary in an emission.
BREAK: Final = None

#: What an edge emits: normalized text and word boundaries, in order.
type Emission = tuple[str | None, ...]

_WHITESPACE: Final = re.compile(r"\s+")

_HANGUL_VOWELS: Final = range(0x1161, 0x1176)
_HANGUL_TRAILING: Final = range(0x11A8, 0x11C3)


@cache
def _second_of_a_pair() -> frozenset[int]:
    """Code points that are the second of a canonical two-character decomposition.

    Only such a character (and a Hangul vowel or trailing consonant) can be
    composed with the character before it.
    """
    seconds: set[int] = set()
    for code in range(0x110000):
        decomposition = unicodedata.decomposition(chr(code))
        if decomposition and not decomposition.startswith("<"):
            fields = decomposition.split()
            if len(fields) == 2:
                seconds.add(int(fields[1], 16))
    return frozenset(seconds)


@cache
def is_stable(char: str) -> bool:
    """True if NFC never changes text across the boundary just before ``char``.

    That holds when ``char`` and the first character of its canonical
    decomposition are starters (canonical combining class 0, so reordering
    stops there) and that first character never combines with a preceding one.
    Then ``NFC(a + char + b) == NFC(a) + NFC(char + b)`` for all ``a`` and ``b``.

    A default-ignorable character is never stable: normalization removes it
    before composing, so the characters on either side of it may still combine
    (ADR 0022 A8). Removal works character by character, so for a stable
    ``char`` the equation above holds for :func:`normalize_text` as well.
    """
    if is_default_ignorable(char):
        return False
    if unicodedata.combining(char):
        return False
    first = unicodedata.normalize("NFD", char)[0]
    if unicodedata.combining(first):
        return False
    code = ord(first)
    if code in _HANGUL_VOWELS or code in _HANGUL_TRAILING:
        return False
    seconds = _second_of_a_pair()
    return code not in seconds and ord(char) not in seconds


@dataclass(frozen=True)
class Part:
    """A stretch of raw (not yet normalized) text."""

    text: str
    optional: bool = False
    """True if a reading may leave the text out."""
    gap: bool = False
    """For an optional part: True if, left out, it still separates the words on
    either side of it (an element whose text holds whitespace)."""


@dataclass(frozen=True)
class Group:
    """An optional stretch with optional stretches inside it: a reading leaves it
    out as a whole, or keeps it and decides each optional item inside it on its
    own (a marker-shaped element inside another, Q58)."""

    items: tuple[Part | Group, ...]
    gap: bool = False
    """True if, left out, it still separates the words on either side of it."""


@dataclass(frozen=True)
class Edge:
    target: int
    emission: Emission
    part: int
    """The optional part or group decided on this edge, numbered in the order the
    items are read (a group before the items inside it), or -1."""
    kept: bool


def _tidy(chunks: Iterable[str | None]) -> Emission:
    """Drop empty text, join neighbouring text and repeated boundaries."""
    out: list[str | None] = []
    for chunk in chunks:
        if chunk is None:
            if out and out[-1] is None:
                continue
            out.append(BREAK)
        elif chunk:
            if out and out[-1] is not None:
                out[-1] = f"{out[-1]}{chunk}"
            else:
                out.append(chunk)
    return tuple(out)


def _last_stable(text: str) -> int:
    for index in range(len(text) - 1, 0, -1):
        if is_stable(text[index]):
            return index
    return 0


def _advance(pending: str, text: str) -> tuple[Emission, str]:
    """Append raw ``text`` to the ``pending`` text: what has become final, and what is pending."""
    words = _WHITESPACE.split(pending + text)
    chunks: list[str | None] = []
    for word in words[:-1]:
        chunks.append(normalize_text(word))
        chunks.append(BREAK)
    last = words[-1]
    cut = _last_stable(last)
    if cut:
        chunks.append(normalize_text(last[:cut]))
        last = last[cut:]
    return _tidy(chunks), last


@dataclass(frozen=True, eq=False)
class Lattice:
    """Every reading of a sequence of parts.

    Node 0 is the start, the last node the end; every edge leads to a node with a
    higher number. A path from start to end is a reading: it decides each
    optional part, and its emissions spell the reading's normalized text with
    its word boundaries.
    """

    edges: tuple[tuple[Edge, ...], ...]
    n_optional: int = 0
    """How many optional parts and groups a reading decides (see :attr:`Edge.part`)."""

    @property
    def final(self) -> int:
        return len(self.edges) - 1

    @cached_property
    def automaton(self) -> Automaton:
        return Automaton.of(self)


class _Builder:
    """Builds a lattice layer by layer: a layer maps each pending text to its node.

    Every edge leads to a node created after its source, so node numbers are a
    topological order. A group is read twice from the layer before it: left out,
    by one edge per node, and kept, through the items inside it; both ways meet
    again in the layer after it.
    """

    def __init__(self) -> None:
        self.edges: list[list[Edge]] = [[]]
        self.optional = 0

    def node(self) -> int:
        self.edges.append([])
        return len(self.edges) - 1

    def items(self, items: Sequence[Part | Group], layer: dict[str, int]) -> dict[str, int]:
        for item in items:
            layer = self.part(item, layer) if isinstance(item, Part) else self.group(item, layer)
        return layer

    def part(self, part: Part, layer: dict[str, int]) -> dict[str, int]:
        number = -1
        choices = [(True, part.text)]
        if part.optional:
            number = self.optional
            self.optional += 1
            choices.append((False, " " if part.gap else ""))
        following: dict[str, int] = {}
        for pending, node in layer.items():
            for kept, text in choices:
                emission, rest = _advance(pending, text)
                target = following.get(rest)
                if target is None:
                    target = following[rest] = self.node()
                self.edges[node].append(Edge(target, emission, number, kept))
        return following

    def group(self, group: Group, layer: dict[str, int]) -> dict[str, int]:
        number = self.optional
        self.optional += 1
        entered: dict[str, int] = {}
        for pending, node in layer.items():
            entered[pending] = self.node()
            self.edges[node].append(Edge(entered[pending], (), number, True))
        inside = self.items(group.items, entered)
        following: dict[str, int] = {}
        for pending, node in layer.items():
            emission, rest = _advance(pending, " " if group.gap else "")
            target = following.get(rest)
            if target is None:
                target = following[rest] = self.node()
            self.edges[node].append(Edge(target, emission, number, False))
        for pending, node in inside.items():
            target = following.get(pending)
            if target is None:
                target = following[pending] = self.node()
            self.edges[node].append(Edge(target, (), -1, True))
        return following


def build_lattice(parts: Sequence[Part | Group]) -> Lattice:
    """The lattice of ``parts``, read left to right."""
    builder = _Builder()
    layer = builder.items(parts, {"": 0})
    final = builder.node()
    for pending, node in layer.items():
        builder.edges[node].append(Edge(final, _tidy((normalize_text(pending),)), -1, True))
    return Lattice(tuple(tuple(node) for node in builder.edges), builder.optional)


def token_lattice(tokens: Sequence[str]) -> Lattice:
    """The lattice of a fixed token sequence."""
    return build_lattice((Part(" ".join(tokens)),))


# --------------------------------------------------------------------------
# Comparing two lattices
# --------------------------------------------------------------------------

_EPSILON: Final = 0
_CHAR: Final = 1


@dataclass(frozen=True, eq=False)
class Automaton:
    """A lattice spelled out character by character.

    A state either reads one character (``char[state]``, to ``state + 1`` unless
    ``jump`` says otherwise) or moves on without reading (``moves[state]``: target
    and whether a word boundary is passed).
    """

    kind: tuple[int, ...]
    char: tuple[str, ...]
    punct: tuple[bool, ...]
    jump: tuple[int, ...]
    moves: tuple[tuple[tuple[int, bool], ...], ...]
    final: int
    required: frozenset[str]
    """Characters every reading contains."""
    possible: frozenset[str]
    """Characters some reading contains."""
    shortest: int
    longest: int

    @classmethod
    def of(cls, lattice: Lattice) -> Automaton:
        kind: list[int] = []
        char: list[str] = []
        punct: list[bool] = []
        jump: list[int] = []
        moves: list[list[tuple[int, bool]]] = []

        def state(state_kind: int, value: str = "") -> int:
            kind.append(state_kind)
            char.append(value)
            punct.append(bool(value) and is_punctuation(value))
            jump.append(len(kind))
            moves.append([])
            return len(kind) - 1

        node_state = [state(_EPSILON) for _ in lattice.edges]
        for node, edges in enumerate(lattice.edges):
            for edge in edges:
                source, boundary = node_state[node], False
                for chunk in edge.emission:
                    if chunk is None:
                        boundary = True
                        continue
                    for position, value in enumerate(chunk):
                        current = state(_CHAR, value)
                        if position == 0:
                            moves[source].append((current, boundary))
                            boundary = False
                        source = current
                    # the last character of a chunk leads on through an epsilon state
                    after = state(_EPSILON)
                    jump[source] = after
                    source = after
                moves[source].append((node_state[edge.target], boundary))

        required, possible, shortest, longest = _reach(lattice)
        return cls(
            kind=tuple(kind),
            char=tuple(char),
            punct=tuple(punct),
            jump=tuple(jump),
            moves=tuple(tuple(state_moves) for state_moves in moves),
            final=node_state[lattice.final],
            required=required,
            possible=possible,
            shortest=shortest,
            longest=longest,
        )


def _reach(lattice: Lattice) -> tuple[frozenset[str], frozenset[str], int, int]:
    """Characters on every path and on some path, and the shortest and longest length."""
    count = len(lattice.edges)
    required: list[frozenset[str]] = [frozenset()] * count
    shortest = [0] * count
    longest = [0] * count
    possible: set[str] = set()
    for node in range(count - 2, -1, -1):
        options: list[frozenset[str]] = []
        lengths: list[int] = []
        for edge in lattice.edges[node]:
            text = "".join(chunk for chunk in edge.emission if chunk is not None)
            possible.update(text)
            options.append(frozenset(text) | required[edge.target])
            lengths.append(len(text))
        if not options:
            continue
        common = options[0]
        for option in options[1:]:
            common &= option
        required[node] = common
        shortest[node] = min(
            size + shortest[edge.target]
            for size, edge in zip(lengths, lattice.edges[node], strict=True)
        )
        longest[node] = max(
            size + longest[edge.target]
            for size, edge in zip(lengths, lattice.edges[node], strict=True)
        )
    return required[0], frozenset(possible), shortest[0], longest[0]


#: (state in one, state in the other, boundary passed in one, in the other,
#: last character read not punctuation)
type _State = tuple[int, int, bool, bool, bool]


def same_tokens(one: Lattice, other: Lattice) -> bool:
    """True if some reading of ``one`` and some reading of ``other`` have the same tokens."""
    a, b = one.automaton, other.automaton
    if (
        a.longest < b.shortest
        or b.longest < a.shortest
        or not a.required <= b.possible
        or not b.required <= a.possible
    ):
        return False
    # (state in a, state in b, boundary passed in a, boundary passed in b, the
    # last character read was not punctuation). Boundaries only matter between
    # two characters that are not punctuation, so they are forgotten otherwise.
    start: _State = (0, 0, False, False, False)
    seen: set[_State] = {start}
    stack: list[_State] = [start]
    while stack:
        x, y, x_gap, y_gap, open_ = stack.pop()
        if x == a.final and y == b.final:
            return True
        successors: list[_State] = []
        if a.kind[x] == _EPSILON:
            successors.extend(
                (target, y, open_ and (x_gap or gap), y_gap, open_) for target, gap in a.moves[x]
            )
        if b.kind[y] == _EPSILON:
            successors.extend(
                (x, target, x_gap, open_ and (y_gap or gap), open_) for target, gap in b.moves[y]
            )
        if a.kind[x] == _CHAR and b.kind[y] == _CHAR and a.char[x] == b.char[y]:
            punct = a.punct[x]
            if punct or not open_ or x_gap == y_gap:
                successors.append((a.jump[x], b.jump[y], False, False, not punct))
        for successor in successors:
            if successor not in seen:
                seen.add(successor)
                stack.append(successor)
    return False


# --------------------------------------------------------------------------
# Words: spelling a given string
# --------------------------------------------------------------------------


def _emitted(edge: Edge) -> str:
    return "".join(chunk for chunk in edge.emission if chunk is not None)


def cheapest_reading(lattice: Lattice, target: str) -> tuple[bool, ...] | None:
    """The reading of a one-word ``lattice`` that spells ``target`` and leaves out
    the fewest optional parts, or None if no reading spells it.

    The result says for each optional part or group, by its number, whether it
    is kept; the items inside a group that is left out count as left out with it
    and not on their own. Among readings that leave out equally few, an earlier
    part is kept rather than a later one. Word boundaries are ignored: a one-word
    lattice has none.
    """
    count = len(lattice.edges)
    unreachable = len(target) + count + 1
    #: best[node][position]: fewest parts left out to finish from there
    best: list[dict[int, int]] = [{} for _ in range(count)]
    best[count - 1][len(target)] = 0
    for node in range(count - 2, -1, -1):
        positions: set[int] = set()
        for edge in lattice.edges[node]:
            text = _emitted(edge)
            for end in best[edge.target]:
                start = end - len(text)
                if start >= 0 and target.startswith(text, start):
                    positions.add(start)
        for position in sorted(positions):
            cost = unreachable
            for edge in lattice.edges[node]:
                text = _emitted(edge)
                rest = best[edge.target].get(position + len(text))
                if rest is not None and target.startswith(text, position):
                    cost = min(cost, rest + (0 if edge.kept else 1))
            best[node][position] = cost
    if 0 not in best[0]:
        return None
    kept: dict[int, bool] = {}
    node, position = 0, 0
    while node != count - 1:
        goal = best[node][position]
        ranked = sorted(lattice.edges[node], key=lambda edge: not edge.kept)
        for edge in ranked:
            text = _emitted(edge)
            rest = best[edge.target].get(position + len(text))
            if (
                rest is not None
                and target.startswith(text, position)
                and rest + (0 if edge.kept else 1) == goal
            ):
                if edge.part >= 0:
                    kept[edge.part] = edge.kept
                node, position = edge.target, position + len(text)
                break
    return tuple(kept.get(index, False) for index in range(lattice.n_optional))


@dataclass
class Trie:
    """Strings, character by character, for finding which of them a lattice spells."""

    children: list[dict[str, int]]
    word: list[int]
    """The index of the string ending at a node, or -1."""

    @classmethod
    def of(cls, words: Sequence[str]) -> Trie:
        trie = cls(children=[{}], word=[-1])
        for index, text in enumerate(words):
            node = 0
            for value in text:
                child = trie.children[node].get(value)
                if child is None:
                    child = len(trie.children)
                    trie.children[node][value] = child
                    trie.children.append({})
                    trie.word.append(-1)
                node = child
            trie.word[node] = index
        return trie

    def walk(self, node: int, text: str) -> int:
        for value in text:
            node = self.children[node].get(value, -1)
            if node < 0:
                return -1
        return node


def spelled(lattice: Lattice, trie: Trie) -> dict[int, int]:
    """The strings of ``trie`` that some reading of a one-word ``lattice`` spells,
    each with the fewest optional parts a reading that spells it leaves out."""
    #: per lattice node: trie node -> fewest parts left out so far
    reached: list[dict[int, int]] = [{} for _ in lattice.edges]
    reached[0][0] = 0
    for node, edges in enumerate(lattice.edges):
        for position, cost in reached[node].items():
            for edge in edges:
                at = trie.walk(position, _emitted(edge))
                if at < 0:
                    continue
                total = cost + (0 if edge.kept else 1)
                known = reached[edge.target].get(at)
                if known is None or total < known:
                    reached[edge.target][at] = total
    found: dict[int, int] = {}
    for position, cost in reached[lattice.final].items():
        if trie.word[position] >= 0:
            found[trie.word[position]] = cost
    return found
