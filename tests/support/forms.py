"""The accepted forms of a tree's rendering (ADR 0028, P1 and T-P1).

The reference rendering (:mod:`docularity.scoring.reference_markdown`) writes one form. The
policy accepts many more, and P1 says each of them, and every combination, scores 1.0 on
every metric that applies. A :class:`Form` names one choice on each axis:

* ``refs``: references written as Markdown footnotes, ``<sup>N</sup>`` or Unicode superscript
  digits (policy section 2);
* ``notes``: notes written at the end or inline at their reference (section 2);
* ``labels``: how a note at the end is labelled when it is not a Markdown footnote: by a
  marker, typed ("1", "1.", "(1)"), or a marker with punctuation (Q96, Q97);
* ``regions``: how often each header and footer is written (section 2, "counts once");
* ``merged``: merged cells with spans, anchor-only or duplicated (section 4.1), the duplicated
  copies carrying the reference or the inline note too (Q109).

Tables are written as HTML: with spans, or as a full grid without spans where every covered
position is empty (anchor-only) or holds the value again (duplicated).
"""

from __future__ import annotations

import html
import itertools
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import Literal

from docularity.corpus.tree import (
    DocTree,
    FootnoteRef,
    Inline,
    Link,
    Paragraph,
    Region,
    Table,
    TableCell,
    Text,
    cell_blocks,
)
from docularity.scoring.reference import run_tokens
from docularity.scoring.reference_markdown import _Renderer  # pyright: ignore[reportPrivateUsage]

type Refs = Literal["markdown", "sup", "unicode"]
type Notes = Literal["end", "inline"]
type Labels = Literal["marker", "typed", "typed-dot", "parenthesised", "marker-dot"]
type Merged = Literal["spans", "anchor", "duplicated"]
type Shared = Literal["all", "first", "last"]

_SUPERSCRIPT = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")


@dataclass(frozen=True)
class Form:
    refs: Refs = "markdown"
    notes: Notes = "end"
    labels: Labels = "marker"
    regions: int = 1
    merged: Merged = "spans"
    shared: Shared = "all"
    """Regions whose texts are equal (header and footer with the same words, split the
    same way or differently): write all of them, or only the first or only the last (Q98:
    the distinct text counts once)."""

    @property
    def name(self) -> str:
        return f"{self.refs}-{self.notes}-{self.labels}-r{self.regions}-{self.merged}-{self.shared}"


def all_forms() -> Iterator[Form]:
    """Every combination that is a distinct output (labels matter only for notes at the end
    that are not Markdown footnotes)."""
    for refs, notes, regions, merged, shared in itertools.product(
        ("markdown", "sup", "unicode"),
        ("end", "inline"),
        (1, 3),
        ("spans", "anchor", "duplicated"),
        ("all", "first", "last"),
    ):
        if notes == "end" and refs != "markdown":
            for labels in ("marker", "typed", "typed-dot", "parenthesised", "marker-dot"):
                yield Form(refs, notes, labels, regions, merged, shared)  # type: ignore[arg-type]
        else:
            yield Form(refs, notes, "marker", regions, merged, shared)  # type: ignore[arg-type]


class _FormRenderer(_Renderer):
    def __init__(self, tree: DocTree, form: Form) -> None:
        super().__init__(tree)
        self._form = form
        self._notes = {footnote.id: footnote for footnote in tree.footnotes}
        if form.refs != "markdown" or form.notes == "inline":
            self._html_footnotes = {footnote.id for footnote in tree.footnotes}

    # ------------------------------------------------------------------ helpers

    def _marker(self, ident: str) -> str:
        number = str(self._numbers[ident])
        if self._form.refs == "unicode":
            return number.translate(_SUPERSCRIPT)
        return f"<sup>{number}</sup>"

    def _inline_note(self, ident: str, *, as_html: bool) -> str:
        footnote = self._notes[ident]
        if as_html:
            texts = [self.html_inlines(block.inlines) for block in footnote.blocks]
        else:
            texts = [self._line(block.inlines) for block in footnote.blocks]
        return " " + " ".join(texts) + " "

    def _reference(self, ident: str, *, as_html: bool) -> str:
        if self._form.notes == "inline":
            return self._inline_note(ident, as_html=as_html)
        if ident not in self._html_footnotes:
            return f"[^{ident}]"
        return self._marker(ident)

    # ------------------------------------------------------------------ inlines

    def markdown_inlines(self, inlines: Sequence[Inline], *, nested: bool = False) -> str:
        parts: list[str] = []
        run: list[Inline] = []
        for inline in inlines:
            if isinstance(inline, FootnoteRef):
                parts.append(super().markdown_inlines(run, nested=nested))
                run = []
                parts.append(self._reference(inline.id, as_html=False))
            else:
                run.append(inline)
        parts.append(super().markdown_inlines(run, nested=nested))
        return "".join(parts)

    def _markdown_link(self, node: Link) -> str:
        has_reference = any(isinstance(child, FootnoteRef) for child in node.inlines)
        if has_reference:
            href = html.escape(node.href, quote=True)
            return f'<a href="{href}">{self.html_inlines(node.inlines)}</a>'
        return super()._markdown_link(node)

    def html_inlines(self, inlines: Sequence[Inline]) -> str:
        parts: list[str] = []
        for index, inline in enumerate(inlines):
            if isinstance(inline, FootnoteRef):
                parts.append(self._reference(inline.id, as_html=True))
            else:
                parts.append(super().html_inlines(inlines[index : index + 1]))
        return "".join(parts)

    # ------------------------------------------------------------------- tables

    def _cell_content(self, cell: TableCell) -> str:
        if cell.inlines is not None:
            return self.html_inlines(cell.inlines)
        return "".join(
            f"<p>{self.html_inlines(block.inlines)}</p>"
            if isinstance(block, Paragraph)
            else self._html_list(block)
            for block in cell_blocks(cell)
        )

    def _table(self, table: Table) -> str:
        if self._form.merged == "spans":
            return super()._table(table)
        layout = table.grid()
        anchors = {(placed.row, placed.col): placed for placed in layout.cells}
        owner: dict[tuple[int, int], tuple[int, int]] = {}
        for placed in layout.cells:
            for row in range(placed.row, placed.row + placed.cell.rowspan):
                for col in range(placed.col, placed.col + placed.cell.colspan):
                    owner[row, col] = (placed.row, placed.col)
        lines = ["<table>"]
        for row in range(layout.n_rows):
            cells: list[str] = []
            for col in range(layout.n_cols):
                anchor = owner.get((row, col))
                if anchor is None:
                    cells.append("<td></td>")
                    continue
                placed = anchors[anchor]
                if anchor == (row, col) or self._form.merged == "duplicated":
                    cells.append(f"<td>{self._cell_content(placed.cell)}</td>")
                else:
                    cells.append("<td></td>")
            lines.append(f"<tr>{''.join(cells)}</tr>")
        lines.append("</table>")
        return "\n".join(lines)

    # ------------------------------------------------------------------- whole

    def _label(self, ident: str) -> str:
        number = str(self._numbers[ident])
        labels = self._form.labels
        if labels == "typed":
            return number
        if labels == "typed-dot":
            return f"{number}\\."
        if labels == "parenthesised":
            return f"\\({number}\\)"
        if labels == "marker-dot":
            return f"{self._marker(ident)}\\."
        return self._marker(ident)

    def render(self) -> str:
        tree = self._tree
        form = self._form
        if form.notes == "inline" or form.refs != "markdown":
            body = _without_notes(tree)
            chunks = [super(_FormRenderer, _rebound(self, body)).render().rstrip("\n")]
            if form.notes == "end":
                for footnote in tree.footnotes:
                    first, *rest = footnote.blocks
                    chunks.append(f"{self._label(footnote.id)} {self._line(first.inlines)}")
                    chunks.extend(self._line(block.inlines) for block in rest)
        else:
            chunks = [super().render().rstrip("\n")]
        for _ in range(form.regions - 1):
            for region in tree.regions:
                chunks.extend(self._line(block.inlines) for block in region.blocks)
        return "\n\n".join(chunk for chunk in chunks if chunk) + "\n"


def _without_notes(tree: DocTree) -> DocTree:
    """The tree without footnotes, so the base renderer writes none at the end."""
    return tree.model_copy(update={"footnotes": ()})


def _rebound(renderer: _FormRenderer, tree: DocTree) -> _FormRenderer:
    """The same renderer, reading ``tree`` for the order of blocks and regions."""
    renderer._tree = tree  # pyright: ignore[reportPrivateUsage]
    return renderer


def _region_text(region: Region) -> tuple[str, ...]:
    return tuple(token for block in region.blocks for token in run_tokens(block.inlines))


def _shared_regions(tree: DocTree, shared: Shared) -> DocTree:
    """``tree`` with, among regions of equal text, only the first or the last kept."""
    if shared == "all":
        return tree
    texts = [_region_text(region) for region in tree.regions]
    keep: list[Region] = []
    for index, region in enumerate(tree.regions):
        same = [other for other, text in enumerate(texts) if text == texts[index]]
        if index == (same[0] if shared == "first" else same[-1]):
            keep.append(region)
    return tree.model_copy(update={"regions": tuple(keep)})


def render_form(tree: DocTree, form: Form) -> str:
    """``tree`` written in ``form``."""
    renderer = _FormRenderer(_shared_regions(tree, form.shared), form)
    text = renderer.render()
    renderer._tree = tree  # pyright: ignore[reportPrivateUsage]
    return text


def plain_text(inlines: Sequence[Inline]) -> str:
    """The visible text of inlines without references (for building trees in tests)."""
    return "".join(inline.text for inline in inlines if isinstance(inline, Text))
