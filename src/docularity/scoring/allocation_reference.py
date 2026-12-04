"""The reference side of the body and furniture allocation (ADR 0028, section 2.1).

What the tree says, and nothing the output can change:

* **R1** the body *units* (headings, paragraphs, list items, whole table cells) and ``B``, the
  multiset of body tokens;
* **R2** the *requirements*: each line of each distinct header or footer text, and of each
  footnote (Q92, Q98);
* **R3** the *line texts*, with their demand ``d`` and the order ``O_F``;
* **R4** the merged values, with their own count and allowance (``text_f1`` only);
* **R5** the marker allowance ``A = 3n`` (Q65 (b));
* **R6** the body's own count ``b`` of each line text;
* **R7** the label-shaped body text ``l`` that the release rule A2' answers (Q96, Q97, E25).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Final, Literal

from docularity.corpus.tree import (
    DocTree,
    Emphasis,
    FootnoteRef,
    Heading,
    Inline,
    Link,
    ListBlock,
    Paragraph,
    Strong,
    Table,
    Text,
    cell_blocks,
    inline_text,
    iter_inline_runs,
    iter_inlines,
)
from docularity.scoring.html_dom import _MARKER_TEXT  # pyright: ignore[reportPrivateUsage]
from docularity.scoring.normalize import normalize_text
from docularity.scoring.reference import Repeatable, TextReference, count_occurrences, run_tokens
from docularity.scoring.tokens import is_punctuation, tokenize

#: A marker-only label (``<sup>1</sup>``, ``[^1]``, ``¹``), as R7 (iii) and A2' name it.
MARKER_ONLY: Final = "\x00marker-only"

#: Footnote line texts come before header and footer line texts in ``O_F`` (R3).
type Group = Literal["footnote", "region"]


def label_shape(word: str) -> bool:
    """True if a plain word has a label shape (A2, Q96, Q97): marker text of the versioned
    marker grammar, alone or with punctuation characters only around it ("1", "(1)", "1.")."""
    text = normalize_text(word)
    if not text or " " in text:
        return False
    head = 0
    while head < len(text) and is_punctuation(text[head]):
        head += 1
    tail = len(text)
    while tail > head and is_punctuation(text[tail - 1]):
        tail -= 1
    return any(
        _MARKER_TEXT.match(text[left:right]) is not None
        for left in range(head + 1)
        for right in range(tail, len(text) + 1)
        if left < right
    )


@dataclass(frozen=True)
class BodyUnit:
    """R1: one unit of the body."""

    tokens: tuple[str, ...]
    words: tuple[str, ...]
    """Normalized whitespace-delimited words, references contributing nothing."""
    cell: bool
    """True for a table cell."""
    copies: int = 1
    """How many grid positions the unit covers (a merged cell counts once per covered
    cell in R7)."""
    first_ref: str | None = None
    """R7 (ii): the footnote whose reference directly follows the unit's first word."""
    leading_ref: str | None = None
    """R7 (iii): the footnote whose reference is the unit's first inline, followed by
    whitespace."""
    marker: tuple[bool, ...] = ()
    """Per token: True if it comes from content the tree writes as a marker-shaped element,
    a link to an anchor whose text has marker shape (R6, the reference side of Q102)."""


@dataclass(frozen=True)
class LineText:
    """R3: lines (requirements and copy lines) with equal tokens."""

    tokens: tuple[str, ...]
    demand: int
    """``d``: how many requirements have this text (Q94)."""
    group: Group
    footnote_only: bool
    """No region line has this text."""
    first_lines: frozenset[str]
    """The footnotes whose first line has this text (A2 labels these)."""


@dataclass(frozen=True)
class Requirement:
    """R2: one line of one distinct header or footer text, or of one footnote."""

    kind: Group
    line: int
    """Index of its line text in :attr:`AllocationReference.lines` (``O_F`` order)."""
    note: str | None = None
    first_line: bool = False
    text: int | None = None
    """For a header or footer line: which distinct text it belongs to."""
    span: tuple[int, int] = (0, 0)
    """For a header or footer line: the interval of its text's token positions it holds."""


@dataclass(frozen=True)
class CopyLine:
    """R2 (version 4.2): a paragraph of a further region carrying a distinct text (Q98), with
    its line text and its span in the text's token positions (B3b uses spans)."""

    text: int
    line: int
    span: tuple[int, int]


@dataclass(frozen=True)
class MergedValue:
    """R4: a merged cell's value, the copies the duplicated form may add, and its own count."""

    tokens: tuple[str, ...]
    own: int
    extra: int
    own_fill: int = 0
    """``own^fill_v`` (version 4.4, A4): the tree's table cells whose whole text is the value."""
    own_out: int = 0
    """``own^out_v`` (C3): the occurrences ``own`` counts in units that are not table cells."""


@dataclass(frozen=True)
class AllocationReference:
    """Everything the allocation reads from the tree."""

    units: tuple[BodyUnit, ...]
    body: TextReference
    """``B`` as a text reference: body tokens and words, merged values as the repeatable
    texts of step T (T-i), and the number of footnotes."""
    lines: tuple[LineText, ...]
    """Line texts in ``O_F`` order."""
    requirements: tuple[Requirement, ...]
    """In ``O_F`` order of their line texts, then requirement order (B3, C2)."""
    merged: tuple[MergedValue, ...]
    allowance: int
    """R5: ``A = 3n``."""
    own: tuple[int, ...]
    """R6: ``b`` per line text."""
    releases_cell: dict[tuple[int, str], int] = field(default_factory=dict[tuple[int, str], int])
    """R7: ``l^cell`` per (line text, label shape)."""
    releases_other: dict[tuple[int, str], int] = field(default_factory=dict[tuple[int, str], int])
    """R7: ``l^other`` per (line text, label shape)."""
    copy_lines: tuple[CopyLine, ...] = ()
    """R2: every copy line, by text, in region order."""

    def requirement_tokens(self, kind: Group) -> int:
        return sum(
            len(self.lines[req.line].tokens) for req in self.requirements if req.kind == kind
        )


# ---------------------------------------------------------------------------
# R1: units
# ---------------------------------------------------------------------------


def _first_word_and_reference(
    inlines: Sequence[Inline],
) -> tuple[str | None, str | None, str | None]:
    """The unit's first word, the note referenced directly after it (R7 (ii)), and the note
    whose reference is the unit's first inline followed by whitespace (R7 (iii))."""
    flat = [node for node in iter_inlines(inlines) if isinstance(node, Text | FootnoteRef)]
    text_before = ""
    for index, node in enumerate(flat):
        if isinstance(node, Text):
            text_before += node.text
            continue
        stripped = text_before.strip()
        if not stripped:
            after = "".join(n.text for n in flat[index + 1 :] if isinstance(n, Text))
            if index == 0 and after[:1].isspace():
                return _first_word(inlines), None, node.id
            return _first_word(inlines), None, None
        if " " not in stripped and not any(char.isspace() for char in stripped):
            return stripped, node.id, None
        break
    return _first_word(inlines), None, None


def _first_word(inlines: Sequence[Inline]) -> str | None:
    words = normalize_text(inline_text(inlines)).split(" ")
    return words[0] if words and words[0] else None


def _units(tree: DocTree) -> list[BodyUnit]:
    units: list[BodyUnit] = []

    def unit(runs: Sequence[Sequence[Inline]], *, cell: bool, copies: int = 1) -> BodyUnit:
        tokens = tuple(token for run in runs for token in run_tokens(run))
        words = tuple(
            word for run in runs for word in normalize_text(inline_text(run)).split(" ") if word
        )
        _first, first_ref, leading = (None, None, None)
        if runs:
            _first, first_ref, leading = _first_word_and_reference(runs[0])
        marker = tuple(flag for run in runs for flag in _marker_mask(run))
        return BodyUnit(tokens, words, cell, copies, first_ref, leading, marker)

    for block in tree.blocks:
        if isinstance(block, Heading | Paragraph):
            units.append(unit([block.inlines], cell=False))
        elif isinstance(block, ListBlock):
            units.extend(unit([run], cell=False) for run in iter_inline_runs((block,)))
        else:
            for placed in block.grid().cells:
                runs = tuple(iter_inline_runs(cell_blocks(placed.cell)))
                covered = placed.cell.rowspan * placed.cell.colspan
                units.append(unit(runs, cell=True, copies=covered))
    return units


def _marker_mask(inlines: Sequence[Inline]) -> tuple[bool, ...]:
    """Per token of the run (:func:`run_tokens`): True if the token comes from a link to an
    anchor whose text has marker shape, which the output writes as a marker-shaped element
    (R6, version 4.3). A token that a link's text shares with the text around it ("c" and a
    linked "1" read as "c1") is not such a token."""
    texts: list[tuple[str, bool]] = []

    def walk(nodes: Sequence[Inline], linked: bool) -> None:
        for node in nodes:
            if isinstance(node, Text):
                texts.append((node.text, linked))
            elif isinstance(node, Link):
                shaped = node.href.startswith("#") and (
                    _MARKER_TEXT.match(normalize_text(inline_text(node.inlines))) is not None
                )
                walk(node.inlines, linked or shaped)
            elif isinstance(node, Emphasis | Strong):
                walk(node.inlines, linked)

    walk(inlines, False)
    whole = tuple(tokenize(normalize_text("".join(text for text, _ in texts))))
    mask = [False] * len(whole)
    before = ""
    for text, linked in texts:
        after = before + text
        if linked:
            head = tuple(tokenize(normalize_text(before)))
            upto = tuple(tokenize(normalize_text(after)))
            own = tuple(tokenize(normalize_text(text)))
            if upto == head + own and whole[: len(upto)] == upto:
                for position in range(len(head), len(upto)):
                    mask[position] = True
        before = after
    return tuple(mask)


def _merged(tree: DocTree, units: Sequence[BodyUnit]) -> list[MergedValue]:
    extra: dict[tuple[str, ...], int] = {}
    for block in tree.blocks:
        if isinstance(block, Table):
            for placed in block.grid().cells:
                covered = placed.cell.rowspan * placed.cell.colspan - 1
                runs = tuple(iter_inline_runs(cell_blocks(placed.cell)))
                tokens = tuple(token for run in runs for token in run_tokens(run))
                if covered and tokens:
                    extra[tokens] = extra.get(tokens, 0) + covered
    return [
        MergedValue(
            tokens,
            sum(count_occurrences(u.tokens, tokens) for u in units),
            count,
            own_fill=sum(1 for u in units if u.cell and u.tokens == tokens),
            own_out=sum(count_occurrences(u.tokens, tokens) for u in units if not u.cell),
        )
        for tokens, count in sorted(extra.items(), key=lambda item: -len(item[0]))
    ]


# ---------------------------------------------------------------------------
# R2, R3: requirements and line texts
# ---------------------------------------------------------------------------


@dataclass
class _Line:
    tokens: tuple[str, ...]
    kind: Group
    requirement: bool
    order: int
    note: str | None = None
    first_line: bool = False
    text: int | None = None
    span: tuple[int, int] = (0, 0)


def _lines(tree: DocTree) -> list[_Line]:
    lines: list[_Line] = []
    order = 0
    for footnote in tree.footnotes:
        paragraphs = [tuple(run_tokens(block.inlines)) for block in footnote.blocks]
        if not any(paragraphs):
            continue
        first = True
        for tokens in paragraphs:
            if tokens:
                lines.append(_Line(tokens, "footnote", True, order, footnote.id, first))
                first = False
                order += 1
    texts: dict[tuple[str, ...], int] = {}
    copies: list[tuple[tuple[str, ...], int, tuple[int, int]]] = []
    for region in tree.regions:
        paragraphs = [tuple(run_tokens(block.inlines)) for block in region.blocks]
        whole = tuple(token for tokens in paragraphs for token in tokens)
        if not whole:
            continue
        spans: list[tuple[tuple[str, ...], tuple[int, int]]] = []
        position = 0
        for tokens in paragraphs:
            if tokens:
                spans.append((tokens, (position, position + len(tokens))))
                position += len(tokens)
        if whole in texts:
            # Q98: the paragraphs of a further region carrying the text are copy lines
            copies.extend((tokens, texts[whole], span) for tokens, span in spans)
            continue
        texts[whole] = len(texts)
        for tokens, span in spans:
            lines.append(_Line(tokens, "region", True, order, text=texts[whole], span=span))
            order += 1
    for tokens, text, span in copies:
        lines.append(_Line(tokens, "region", False, order, text=text, span=span))
        order += 1
    return lines


# ---------------------------------------------------------------------------
# R6: the body's own count, on plain tokens (A1 and A3 on unit tokens)
# ---------------------------------------------------------------------------


def _plain_occurrences(tokens: Sequence[str], pattern: Sequence[str]) -> list[int]:
    found: list[int] = []
    size = len(pattern)
    index = 0
    while index + size <= len(tokens):
        if tuple(tokens[index : index + size]) == tuple(pattern):
            found.append(index)
            index += size
        else:
            index += 1
    return found


def plain_resolve(
    tokens: Sequence[str], lines: Sequence[LineText], marker: Sequence[bool] = ()
) -> list[tuple[int, int, int]]:
    """A1 and A3 on plain tokens, cut anywhere, nothing kept or set apart (R6): the
    occurrences left standing, as (line text, start, end).

    The reference side of Q102 (version 4.3): an occurrence every token of which comes from
    content written as a marker-shaped element (``marker``) counts only if it fills the
    unit, since the output side cannot form it otherwise."""
    found = [
        (number, start, start + len(line.tokens))
        for number, line in enumerate(lines)
        for start in _plain_occurrences(tokens, line.tokens)
        if not (
            marker
            and all(marker[start : start + len(line.tokens)])
            and not (start == 0 and start + len(line.tokens) == len(tokens))
        )
    ]
    if not found:
        return []
    cover = _plain_cover(len(tokens), found)
    if cover is not None:
        return cover
    taken: list[tuple[int, int, int]] = []
    for item in sorted(found):  # O_F order, then left to right
        if all(item[2] <= other[1] or other[2] <= item[1] for other in taken):
            taken.append(item)
    return taken


def _plain_cover(
    size: int, found: Sequence[tuple[int, int, int]]
) -> list[tuple[int, int, int]] | None:
    """A3's cover of plain tokens: no fillers and nothing kept, so the fewest occurrences,
    then line texts earliest in ``O_F`` position by position."""
    starting: dict[int, list[tuple[int, int, int]]] = {}
    for item in found:
        starting.setdefault(item[1], []).append(item)
    best: dict[int, tuple[int, tuple[int, ...], list[tuple[int, int, int]]] | None] = {
        size: (0, (), [])
    }
    for position in range(size - 1, -1, -1):
        choice: tuple[int, tuple[int, ...], list[tuple[int, int, int]]] | None = None
        for item in starting.get(position, ()):
            rest = best.get(item[2])
            if rest is None:
                continue
            candidate = (rest[0] + 1, (item[0], *rest[1]), [item, *rest[2]])
            if choice is None or candidate[:2] < choice[:2]:
                choice = candidate
        best[position] = choice
    result = best.get(0)
    return None if result is None else result[2]


# ---------------------------------------------------------------------------
# The whole reference
# ---------------------------------------------------------------------------


def build_allocation_reference(tree: DocTree) -> AllocationReference:
    units = _units(tree)
    raw = _lines(tree)
    by_tokens: dict[tuple[str, ...], list[_Line]] = {}
    for line in raw:
        by_tokens.setdefault(line.tokens, []).append(line)

    def group(members: list[_Line]) -> Group:
        return "footnote" if any(m.kind == "footnote" for m in members) else "region"

    def sort_key(tokens: tuple[str, ...]) -> tuple[int, int, int, int]:
        members = by_tokens[tokens]
        requirements = [m.order for m in members if m.requirement]
        # copy lines last: a text with a requirement before one that has only copy lines
        if requirements:
            rank, first = 0, min(requirements)
        else:
            rank, first = 1, min(m.order for m in members)
        return (0 if group(members) == "footnote" else 1, -len(tokens), rank, first)

    ordered = sorted(by_tokens, key=sort_key)
    index = {tokens: number for number, tokens in enumerate(ordered)}
    lines = tuple(
        LineText(
            tokens=tokens,
            demand=sum(1 for m in by_tokens[tokens] if m.requirement),
            group=group(by_tokens[tokens]),
            footnote_only=all(m.kind == "footnote" for m in by_tokens[tokens]),
            first_lines=frozenset(m.note for m in by_tokens[tokens] if m.first_line and m.note),
        )
        for tokens in ordered
    )
    requirements = tuple(
        Requirement(
            kind=line.kind,
            line=index[line.tokens],
            note=line.note,
            first_line=line.first_line,
            text=line.text,
            span=line.span,
        )
        for line in sorted(
            (m for m in raw if m.requirement), key=lambda m: (index[m.tokens], m.order)
        )
    )
    copy_lines = tuple(
        CopyLine(text=line.text, line=index[line.tokens], span=line.span)
        for line in raw
        if not line.requirement and line.text is not None
    )

    own = [0] * len(lines)
    for unit in units:
        for number, _, _ in plain_resolve(unit.tokens, lines, unit.marker):
            own[number] += 1

    first_line_of = {
        footnote.id: tuple(run_tokens(footnote.blocks[0].inlines)) for footnote in tree.footnotes
    }
    releases_cell: Counter[tuple[int, str]] = Counter()
    releases_other: Counter[tuple[int, str]] = Counter()
    for unit in units:
        target = releases_cell if unit.cell else releases_other
        for key in _label_shaped_body_text(unit, lines, index, first_line_of):
            target[key] += unit.copies

    merged = _merged(tree, units)
    body = TextReference(
        tokens=tuple(token for unit in units for token in unit.tokens),
        repeatable=tuple(
            Repeatable(tokens=value.tokens, extra=value.extra, in_reference=value.own)
            for value in merged
        ),
        n_footnotes=len(tree.footnotes),
        words=tuple(word for unit in units for word in unit.words),
    )
    return AllocationReference(
        units=tuple(units),
        body=body,
        lines=lines,
        requirements=requirements,
        merged=tuple(merged),
        allowance=3 * len(tree.footnotes),
        own=tuple(own),
        releases_cell=dict(releases_cell),
        releases_other=dict(releases_other),
        copy_lines=copy_lines,
    )


def _label_shaped_body_text(
    unit: BodyUnit,
    lines: Sequence[LineText],
    index: dict[tuple[str, ...], int],
    first_line_of: dict[str, tuple[str, ...]],
) -> list[tuple[int, str]]:
    """R7: the (line text, label shape) pairs this unit counts for, at most one (a unit
    counts once)."""
    found: dict[tuple[int, str], None] = {}
    words = unit.words
    if words and label_shape(words[0]):
        shape = words[0]
        second = len(tokenize(shape))
        # (i) an occurrence of a footnote's first line begins at the second word
        for number, line in enumerate(lines):
            if (
                line.first_lines
                and tuple(unit.tokens[second : second + len(line.tokens)]) == line.tokens
            ):
                found[number, shape] = None
        # (ii) the first word is directly followed by a reference; the first such only
        if unit.first_ref is not None:
            line_tokens = first_line_of.get(unit.first_ref, ())
            if line_tokens in index and lines[index[line_tokens]].first_lines:
                found[index[line_tokens], shape] = None
    # (iii) the unit begins with a reference followed by whitespace
    if unit.leading_ref is not None:
        for number, line in enumerate(lines):
            if line.first_lines and tuple(unit.tokens[: len(line.tokens)]) == line.tokens:
                found[number, MARKER_ONLY] = None
    return list(found)
