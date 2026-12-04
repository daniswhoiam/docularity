"""Planning a DOCX rendering: the tree checked and laid out before anything is written.

The python-docx producer renders in two steps, and this is the first. It walks
the tree once and

* refuses anything it could not render faithfully (characters XML cannot
  carry, links inside links, footnote references that do not resolve exactly
  once, more list levels or page slots than WordprocessingML has, a table
  whose grid is not rectangular), so a rendering never silently drops part of
  its tree;
* decides everything that depends on document order: the DOCX id of each
  footnote (the order of its reference), the numbering instance of each list,
  and where two adjacent tables need an empty paragraph between them (without
  one, word processors show them as a single table).

Rendering then only translates the plan. Nothing here touches python-docx.
"""

from __future__ import annotations

import itertools
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final, Literal

from docularity.corpus.producers.base import UnsupportedNodeError
from docularity.corpus.tree import (
    MAX_REGIONS_PER_KIND,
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
    layout_table,
)

#: WordprocessingML numbering has levels 0 to 8.
WORD_LIST_LEVELS: Final = 9

#: Paragraph style ids, as the python-docx default template defines them (the built-in ones).
LIST_PARAGRAPH_STYLE: Final = "ListParagraph"
FOOTNOTE_TEXT_STYLE: Final = "FootnoteText"
HEADER_STYLE: Final = "Header"
FOOTER_STYLE: Final = "Footer"

_XML_FORBIDDEN: Final = frozenset({0xFFFE, 0xFFFF})


@dataclass(frozen=True, slots=True)
class Segment:
    """What becomes one ``w:r``: a maximal piece of text with one formatting,
    or a footnote reference."""

    text: str
    bold: bool
    italic: bool
    link: int | None
    """Occurrence number of the enclosing link, or None outside links."""
    href: str | None
    footnote: int | None = None
    """DOCX id of the footnote referenced here; a reference has no text."""


@dataclass(frozen=True, slots=True)
class Numbering:
    list_index: int
    """The list (numbered in document order) an item belongs to. Every list gets
    a numbering instance of its own, so every list counts from 1."""
    level: int


@dataclass(frozen=True, slots=True)
class ParagraphPlan:
    style: str | None
    """Paragraph style id, or None for the default paragraph style."""
    segments: tuple[Segment, ...]
    numbering: Numbering | None = None


@dataclass(frozen=True, slots=True)
class CellPlan:
    row: int
    col: int
    rowspan: int
    colspan: int
    paragraphs: tuple[ParagraphPlan, ...]
    """Empty for an empty cell."""


@dataclass(frozen=True, slots=True)
class TablePlan:
    n_rows: int
    n_cols: int
    cells: tuple[CellPlan, ...]
    """Every cell at its anchor, row by row."""
    header_rows: tuple[bool, ...]
    """Per row: every cell covering it is a header cell."""


type BlockPlan = ParagraphPlan | TablePlan


@dataclass(frozen=True, slots=True)
class DocumentPlan:
    body: tuple[BlockPlan, ...]
    lists: tuple[bool, ...]
    """Whether each list, by list index, is ordered."""
    footnotes: tuple[tuple[ParagraphPlan, ...], ...]
    """Footnote bodies in reference order: entry ``i`` is DOCX footnote id ``i + 1``."""
    headers: tuple[tuple[ParagraphPlan, ...], ...]
    """Header page slots in order: default, first page, even pages.

    Only the slots the tree has a region for are filled. A document switches
    first-page and even-page variants on for headers and footers together, so
    a slot without a region is blank on its pages (ADR 0002): with a first-page
    header and a single footer, the first page has no footer."""
    footers: tuple[tuple[ParagraphPlan, ...], ...]


def _check_text(value: str, *, what: str = "text") -> None:
    """Raise for characters the tree allows but XML 1.0 (and therefore DOCX) cannot carry.

    Hrefs need the check as much as text: they end up in an XML attribute of a
    relationships part, and lxml would otherwise fail with a bare
    ``ValueError`` at save time instead of an :class:`UnsupportedNodeError`.
    """
    for char in value:
        if ord(char) in _XML_FORBIDDEN:
            raise UnsupportedNodeError(
                f"{what} contains U+{ord(char):04X}, "
                "which XML 1.0 (and therefore DOCX) cannot carry"
            )


def _heading_style(level: int, *, title_style: bool) -> str:
    """Built-in style id for a heading level, shifted by one under ``title_style``."""
    if not title_style:
        return f"Heading{level}"
    return "Title" if level == 1 else f"Heading{level - 1}"


class _Planner:
    def __init__(self, tree: DocTree) -> None:
        self.tree = tree
        self.links = itertools.count(1)
        self.lists: list[bool] = []
        self.footnote_ids: dict[str, int] = {}
        self.known_footnotes = {footnote.id for footnote in tree.footnotes}
        if len(self.known_footnotes) != len(tree.footnotes):
            raise UnsupportedNodeError("footnote ids must be unique")

    def segments(
        self,
        inlines: Sequence[Inline],
        out: list[Segment],
        *,
        story: str | None,
        bold: bool = False,
        italic: bool = False,
        link: int | None = None,
        href: str | None = None,
    ) -> None:
        """Append the segments of ``inlines`` to ``out``.

        ``story`` names where references may not occur (footnotes, headers and
        footers); None is the body, where they may.
        """
        for inline in inlines:
            if isinstance(inline, Text):
                _check_text(inline.text)
                out.append(Segment(inline.text, bold, italic, link, href))
            elif isinstance(inline, Emphasis):
                self.segments(
                    inline.inlines, out, story=story, bold=bold, italic=True, link=link, href=href
                )
            elif isinstance(inline, Strong):
                self.segments(
                    inline.inlines, out, story=story, bold=True, italic=italic, link=link, href=href
                )
            elif isinstance(inline, Link):
                if link is not None:
                    raise UnsupportedNodeError(
                        "a link inside a link cannot be rendered: DOCX hyperlinks do not nest"
                    )
                _check_text(inline.href, what="link href")
                self.segments(
                    inline.inlines,
                    out,
                    story=story,
                    bold=bold,
                    italic=italic,
                    link=next(self.links),
                    href=inline.href,
                )
            else:
                assert isinstance(inline, FootnoteRef)
                footnote = self.reference(inline.id, story=story)
                out.append(Segment("", bold, italic, link, href, footnote=footnote))

    def reference(self, identifier: str, *, story: str | None) -> int:
        """The DOCX id for a reference to footnote ``identifier``: 1, 2, ... in body order."""
        if story is not None:
            raise UnsupportedNodeError(f"footnote references inside {story} cannot be rendered")
        if identifier not in self.known_footnotes:
            raise UnsupportedNodeError(f"footnote reference to unknown footnote {identifier!r}")
        if identifier in self.footnote_ids:
            raise UnsupportedNodeError(f"footnote {identifier!r} is referenced more than once")
        self.footnote_ids[identifier] = len(self.footnote_ids) + 1
        return self.footnote_ids[identifier]

    def paragraph(
        self,
        inlines: Sequence[Inline],
        style: str | None,
        *,
        story: str | None = None,
        numbering: Numbering | None = None,
    ) -> ParagraphPlan:
        out: list[Segment] = []
        self.segments(inlines, out, story=story)
        return ParagraphPlan(style, tuple(out), numbering)

    def list_items(self, block: ListBlock, level: int, out: list[ParagraphPlan]) -> None:
        """Append one paragraph per item, in pre-order: an item, then its sublists."""
        if level >= WORD_LIST_LEVELS:
            raise UnsupportedNodeError(
                f"lists nest deeper than the nine levels ({WORD_LIST_LEVELS}) of DOCX numbering"
            )
        numbering = Numbering(len(self.lists), level)
        self.lists.append(block.ordered)
        for item in block.items:
            out.append(self.paragraph(item.inlines, LIST_PARAGRAPH_STYLE, numbering=numbering))
            for sublist in item.sublists:
                self.list_items(sublist, level + 1, out)

    def table(self, block: Table) -> TablePlan:
        try:
            grid = layout_table(block.rows)
        except ValueError as error:
            raise UnsupportedNodeError(f"cannot render the table: {error}") from None
        cells: list[CellPlan] = []
        for placed in grid.cells:
            paragraphs: list[ParagraphPlan] = []
            for inner in cell_blocks(placed.cell):
                if isinstance(inner, Paragraph):
                    paragraphs.append(self.paragraph(inner.inlines, None))
                else:
                    self.list_items(inner, 0, paragraphs)
            cell = placed.cell
            cells.append(
                CellPlan(placed.row, placed.col, cell.rowspan, cell.colspan, tuple(paragraphs))
            )
        header_rows = tuple(
            all(
                placed.cell.is_header
                for placed in grid.cells
                if placed.row <= row < placed.row + placed.cell.rowspan
            )
            for row in range(grid.n_rows)
        )
        return TablePlan(grid.n_rows, grid.n_cols, tuple(cells), header_rows)

    def body(self) -> tuple[BlockPlan, ...]:
        title_style = self.tree.render.title_style
        planned: list[BlockPlan] = []
        for block in self.tree.blocks:
            if isinstance(block, Heading):
                style = _heading_style(block.level, title_style=title_style)
                planned.append(self.paragraph(block.inlines, style))
            elif isinstance(block, Paragraph):
                planned.append(self.paragraph(block.inlines, None))
            elif isinstance(block, ListBlock):
                items: list[ParagraphPlan] = []
                self.list_items(block, 0, items)
                planned.extend(items)
            else:
                if planned and isinstance(planned[-1], TablePlan):
                    planned.append(ParagraphPlan(None, ()))
                planned.append(self.table(block))
        return tuple(planned)

    def footnotes(self) -> tuple[tuple[ParagraphPlan, ...], ...]:
        """Footnote bodies in DOCX id order. Must run after :meth:`body`."""
        for footnote in self.tree.footnotes:
            if footnote.id not in self.footnote_ids:
                raise UnsupportedNodeError(
                    f"footnote {footnote.id!r} is never referenced, so no reader would see it"
                )
        by_id = {footnote.id: footnote for footnote in self.tree.footnotes}
        return tuple(
            tuple(
                self.paragraph(block.inlines, FOOTNOTE_TEXT_STYLE, story="footnotes")
                for block in by_id[identifier].blocks
            )
            for identifier in self.footnote_ids
        )

    def regions(self, kind: Literal["header", "footer"]) -> tuple[tuple[ParagraphPlan, ...], ...]:
        regions = [region for region in self.tree.regions if region.kind == kind]
        if len(regions) > MAX_REGIONS_PER_KIND:
            raise UnsupportedNodeError(
                f"at most {MAX_REGIONS_PER_KIND} {kind} regions (default, first page, even "
                "pages) can be rendered"
            )
        style = HEADER_STYLE if kind == "header" else FOOTER_STYLE
        return tuple(
            tuple(
                self.paragraph(block.inlines, style, story="headers and footers")
                for block in region.blocks
            )
            for region in regions
        )


def plan_document(tree: DocTree) -> DocumentPlan:
    """Check ``tree`` completely and lay it out, or raise :class:`UnsupportedNodeError`."""
    planner = _Planner(tree)
    body = planner.body()
    return DocumentPlan(
        body=body,
        lists=tuple(planner.lists),
        footnotes=planner.footnotes(),
        headers=planner.regions("header"),
        footers=planner.regions("footer"),
    )
