"""Writing a ground-truth tree as an OpenDocument Text file (ODF 1.3).

This is the first step of the LibreOffice producer (ADR 0025): the tree is
written as ODT here, and LibreOffice converts that file to DOCX. It shares no
code with the python-docx producer, so the two documents of a tree have
nothing in common but their content (decision D5). Everything is written from
the OASIS specification, *Open Document Format for Office Applications
(OpenDocument) Version 1.3* (2021):

* Part 2, *Packages*: the ZIP package, the ``mimetype`` file stored first and
  uncompressed (§3.3), and the manifest ``META-INF/manifest.xml`` (§4);
* Part 3, *Schema*: the document roots ``office:document-content``,
  ``office:document-styles``, ``office:document-meta`` and
  ``office:document-settings`` (§3.1); headings and paragraphs ``text:h`` and
  ``text:p`` (§5.1, §5.3); white space in text, ``text:s`` (§6.1.2, §6.1.3);
  spans and hyperlinks ``text:span`` and ``text:a`` (§6.1.7, §6.1.8); notes
  ``text:note`` (§6.3); lists ``text:list`` and ``text:list-item`` (§5.3) with
  list styles ``text:list-style`` (§16.30); tables ``table:table`` with
  ``table:table-header-rows``, spans ``table:number-columns-spanned`` and
  ``table:number-rows-spanned`` and ``table:covered-table-cell`` (§9.1, §9.1.5);
  master pages with ``style:header``, ``style:header-left`` and
  ``style:header-first`` and the footer equivalents (§16.10 to §16.12).

Faithfulness rules, which the fidelity check (:mod:`docularity.corpus.fidelity`)
then confirms on the DOCX LibreOffice writes:

* every character of the tree's text is written once. Spaces that ODF white
  space processing would collapse or drop (a space at the start or end of a
  text node, or after another space) are written as ``text:s``; nothing else in
  the tree is white space that ODF processes;
* structure is real ODF: headings are ``text:h`` with their outline level, list
  items are ``text:list-item`` elements whose bullets and numbers come from a
  list style (never typed), tables are ``table:table`` with real spans,
  footnotes are ``text:note`` elements at their reference, headers and footers
  are the page slots of the one master page;
* nothing is visible that the tree does not hold: no fields, no captions, no
  typed numbers, and a footnote's citation is the automatic number;
* the file is a function of the tree: fixed metadata, ids and style names
  numbered in document order, and a canonical ZIP container (see ``zipdet``).
"""

from __future__ import annotations

import io
import zipfile
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from typing import Final, Literal

from docularity.corpus.producers.base import UnsupportedNodeError
from docularity.corpus.tree import (
    DocTree,
    Emphasis,
    FootnoteRef,
    Heading,
    Inline,
    Link,
    ListBlock,
    Paragraph,
    Region,
    Strong,
    Table,
    TableCell,
    Text,
    cell_blocks,
    layout_table,
)
from docularity.corpus.zipdet import repack

#: Bumped whenever this module would write a different file for the same tree,
#: and whenever :mod:`docularity.corpus.producers.libreoffice` would turn the
#: same conversion into different bytes. It is recorded in ``producer_version``.
WRITER_REVISION: Final = 1

MIMETYPE: Final = "application/vnd.oasis.opendocument.text"
ODF_VERSION: Final = "1.3"

#: Fixed document metadata, so no time or host ends up in the file.
GENERATOR: Final = "docularity"
FIXED_DATE: Final = "2026-01-01T00:00:00"
#: LibreOffice records a revision-save id (rsid) for the session in its DOCX
#: settings; it starts from the value a document's settings carry.
FIXED_RSID: Final = 1

#: What stands between a footnote's automatic mark and its text: one space, as
#: word processors write it and as the other producer does (ADR 0003, item 7). It
#: is written as ``text:s``, which white space processing never removes. The tree
#: holds neither the mark nor the space, and a space is no token.
FOOTNOTE_MARK_SPACE: Final = "<text:s/>"

#: ODF list styles define ten levels (Part 3, §19.799 ``text:level``).
LIST_LEVELS: Final = 10

#: Bullet characters by list level, repeating every three levels.
BULLETS: Final = ("•", "◦", "▪")

_NS: Final = {
    "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
    "style": "urn:oasis:names:tc:opendocument:xmlns:style:1.0",
    "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
    "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
    "fo": "urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0",
    "xlink": "http://www.w3.org/1999/xlink",
    "dc": "http://purl.org/dc/elements/1.1/",
    "meta": "urn:oasis:names:tc:opendocument:xmlns:meta:1.0",
    "config": "urn:oasis:names:tc:opendocument:xmlns:config:1.0",
    "svg": "urn:oasis:names:tc:opendocument:xmlns:svg-compatible:1.0",
}
_MANIFEST_NS: Final = "urn:oasis:names:tc:opendocument:xmlns:manifest:1.0"

#: Paragraph style names (``style:name``); a space is written ``_20_`` in a
#: style name (Part 3, §19.476 ``style:display-name``).
STANDARD: Final = "Standard"
TITLE: Final = "Title"
FOOTNOTE: Final = "Footnote"
HEADER: Final = "Header"
FOOTER: Final = "Footer"
TABLE_CONTENTS: Final = "Table_20_Contents"
LIST_PARAGRAPH: Final = "List_20_Paragraph"

#: Automatic text styles for the three combinations of emphasis and strong. A
#: document's automatic styles are visible only in the part that defines them
#: (Part 3, §3.15.3), so the headers and footers of the master page, which live
#: in ``styles.xml``, have copies of their own there, named with ``M``.
_TEXT_STYLES: Final = {(True, False): "T1", (False, True): "T2", (True, True): "T3"}
_MASTER_PREFIX: Final = "M"
_REGIONS: Final = "headers and footers"
_TABLE_STYLE: Final = "Tbl"
_CELL_STYLE: Final = "Cell"

_XML_DECLARATION: Final = '<?xml version="1.0" encoding="UTF-8"?>\n'


def _escape(value: str) -> str:
    return value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _attribute(value: str) -> str:
    return _escape(value).replace('"', "&quot;")


def _namespaces(*prefixes: str) -> str:
    return " ".join(f'xmlns:{prefix}="{_NS[prefix]}"' for prefix in prefixes)


def heading_style(level: int) -> str:
    return f"Heading_20_{level}"


def text_content(value: str) -> str:
    """``value`` as ODF paragraph content, every space surviving white space processing.

    ODF collapses a run of spaces into one and drops spaces at the start of a
    paragraph (Part 3, §6.1.2). Whether a space survives can depend on the text
    around the element it is in, so only a space strictly inside a text node and
    after a character that is no space is written as itself; every other one is
    a ``text:s`` element, which always stands for exactly the spaces it counts.
    """
    out: list[str] = []
    index = 0
    last = len(value) - 1
    while index <= last:
        char = value[index]
        if char != " ":
            out.append(_escape(char))
            index += 1
            continue
        if 0 < index < last and value[index - 1] != " " and value[index + 1] != " ":
            out.append(" ")
            index += 1
            continue
        end = index
        while end <= last and value[end] == " ":
            end += 1
        count = end - index
        out.append("<text:s/>" if count == 1 else f'<text:s text:c="{count}"/>')
        index = end
    return "".join(out)


@dataclass(frozen=True, slots=True)
class _Segment:
    """A maximal piece of text of one formatting, or a footnote reference."""

    text: str
    bold: bool
    italic: bool
    link: int | None
    """Occurrence number of the enclosing link, or None outside links."""
    href: str | None
    footnote: str | None = None
    """The tree id of the footnote referenced here; a reference has no text."""


@dataclass
class _ListStyle:
    name: str
    ordered: bool


@dataclass
class _State:
    links: Iterator[int]
    footnote_numbers: dict[str, int] = field(default_factory=dict[str, int])
    list_styles: list[_ListStyle] = field(default_factory=list[_ListStyle])
    tables: int = 0


class _Writer:
    """Writes the parts of the package. Numbering follows document order."""

    def __init__(self, tree: DocTree) -> None:
        self.tree = tree
        self.footnotes = {footnote.id: footnote for footnote in tree.footnotes}
        if len(self.footnotes) != len(tree.footnotes):
            raise UnsupportedNodeError("footnote ids must be unique")
        self.state = _State(links=iter(range(1, 1 << 62)))

    # -- inline content ----------------------------------------------------

    def segments(
        self,
        inlines: Sequence[Inline],
        out: list[_Segment],
        *,
        bold: bool = False,
        italic: bool = False,
        link: int | None = None,
        href: str | None = None,
    ) -> None:
        for inline in inlines:
            if isinstance(inline, Text):
                out.append(_Segment(inline.text, bold, italic, link, href))
            elif isinstance(inline, Emphasis):
                self.segments(inline.inlines, out, bold=bold, italic=True, link=link, href=href)
            elif isinstance(inline, Strong):
                self.segments(inline.inlines, out, bold=True, italic=italic, link=link, href=href)
            elif isinstance(inline, Link):
                if link is not None:
                    raise UnsupportedNodeError("a link inside a link cannot be written")
                self.segments(
                    inline.inlines,
                    out,
                    bold=bold,
                    italic=italic,
                    link=next(self.state.links),
                    href=inline.href,
                )
            else:
                assert isinstance(inline, FootnoteRef)
                out.append(_Segment("", bold, italic, link, href, footnote=inline.id))

    def inline_content(self, inlines: Sequence[Inline], *, story: str | None) -> str:
        """The content of one paragraph. ``story`` names where notes may not occur."""
        segments: list[_Segment] = []
        self.segments(inlines, segments)
        out: list[str] = []
        open_link: int | None = None
        for segment in segments:
            if segment.link != open_link:
                if open_link is not None:
                    out.append("</text:a>")
                if segment.link is not None:
                    assert segment.href is not None
                    out.append(
                        f'<text:a xlink:type="simple" xlink:href="{_attribute(segment.href)}">'
                    )
                open_link = segment.link
            if segment.footnote is not None:
                out.append(self.note(segment.footnote, story=story))
                continue
            content = text_content(segment.text)
            style = _TEXT_STYLES.get((segment.bold, segment.italic))
            if style is not None and story == _REGIONS:
                style = _MASTER_PREFIX + style
            if style is None:
                out.append(content)
            else:
                out.append(f'<text:span text:style-name="{style}">{content}</text:span>')
        if open_link is not None:
            out.append("</text:a>")
        return "".join(out)

    def note(self, identifier: str, *, story: str | None) -> str:
        """A footnote at its reference: the automatic citation, then the note's paragraphs."""
        if story is not None:
            raise UnsupportedNodeError(f"footnote references inside {story} cannot be written")
        footnote = self.footnotes.get(identifier)
        if footnote is None:
            raise UnsupportedNodeError(f"footnote reference to unknown footnote {identifier!r}")
        if identifier in self.state.footnote_numbers:
            raise UnsupportedNodeError(f"footnote {identifier!r} is referenced more than once")
        number = len(self.state.footnote_numbers) + 1
        self.state.footnote_numbers[identifier] = number
        body = "".join(
            self.paragraph(
                block.inlines,
                FOOTNOTE,
                story="footnotes",
                lead=FOOTNOTE_MARK_SPACE if index == 0 else "",
            )
            for index, block in enumerate(footnote.blocks)
        )
        return (
            f'<text:note text:id="ftn{number}" text:note-class="footnote">'
            f"<text:note-citation>{number}</text:note-citation>"
            f"<text:note-body>{body}</text:note-body></text:note>"
        )

    # -- blocks --------------------------------------------------------------

    def paragraph(
        self, inlines: Sequence[Inline], style: str, *, story: str | None = None, lead: str = ""
    ) -> str:
        content = self.inline_content(inlines, story=story)
        return f'<text:p text:style-name="{style}">{lead}{content}</text:p>'

    def heading(self, block: Heading) -> str:
        level = block.level
        if self.tree.render.title_style:
            if level == 1:
                return self.paragraph(block.inlines, TITLE)
            level -= 1
        content = self.inline_content(block.inlines, story=None)
        return (
            f'<text:h text:style-name="{heading_style(level)}" text:outline-level="{level}">'
            f"{content}</text:h>"
        )

    def list_block(self, block: ListBlock, depth: int = 0) -> str:
        """A list, and its nested lists, each as a list of its own with its own style.

        Every list of the tree, nested or not, is numbered or bulleted by what it
        is and counts from 1, whatever its parent and its siblings are. ODF
        gives a nested ``text:list`` the style of the list around it, so a nested
        list is written as a list of its own instead: placed at its depth by
        list items that hold nothing but the next level (Part 3, §5.3.3), right
        after the item it belongs to. The list it interrupted then goes on as
        a continuation of itself (``text:continue-list``, §19.791), so its
        items keep counting. What a reader sees is the same: each item at its
        level, under the item it belongs to.
        """
        if depth >= LIST_LEVELS:
            raise UnsupportedNodeError(f"lists nest deeper than the {LIST_LEVELS} levels of ODF")
        style = _ListStyle(f"L{len(self.state.list_styles) + 1}", block.ordered)
        self.state.list_styles.append(style)
        identifier = f"list{len(self.state.list_styles)}"
        out: list[str] = []
        pending: list[str] = []
        continued = False

        def flush() -> None:
            nonlocal continued
            if not pending:
                return
            out.append(_list_segment(style.name, identifier, depth, pending, continued=continued))
            pending.clear()
            continued = True

        for item in block.items:
            pending.append(
                f"<text:list-item>{self.paragraph(item.inlines, LIST_PARAGRAPH)}</text:list-item>"
            )
            if item.sublists:
                flush()
                out.extend(self.list_block(sublist, depth + 1) for sublist in item.sublists)
        flush()
        return "".join(out)

    def table(self, block: Table) -> str:
        try:
            grid = layout_table(block.rows)
        except ValueError as error:
            raise UnsupportedNodeError(f"cannot write the table: {error}") from None
        self.state.tables += 1
        anchors = {(placed.row, placed.col): placed.cell for placed in grid.cells}
        rows: list[str] = []
        for row in range(grid.n_rows):
            cells: list[str] = []
            for col in range(grid.n_cols):
                cell = anchors.get((row, col))
                cells.append("<table:covered-table-cell/>" if cell is None else self.cell(cell))
            rows.append(f"<table:table-row>{''.join(cells)}</table:table-row>")
        header_rows = _header_row_count(block)
        head = "".join(rows[:header_rows])
        if head:
            head = f"<table:table-header-rows>{head}</table:table-header-rows>"
        return (
            f'<table:table table:name="Table{self.state.tables}" '
            f'table:style-name="{_TABLE_STYLE}">'
            f'<table:table-column table:number-columns-repeated="{grid.n_cols}"/>'
            f"{head}{''.join(rows[header_rows:])}</table:table>"
        )

    def cell(self, cell: TableCell) -> str:
        spans = ""
        if cell.colspan > 1:
            spans += f' table:number-columns-spanned="{cell.colspan}"'
        if cell.rowspan > 1:
            spans += f' table:number-rows-spanned="{cell.rowspan}"'
        content: list[str] = []
        for block in cell_blocks(cell):
            if isinstance(block, Paragraph):
                content.append(self.paragraph(block.inlines, TABLE_CONTENTS))
            else:
                content.append(self.list_block(block))
        if not content:
            content.append(f'<text:p text:style-name="{TABLE_CONTENTS}"/>')
        return (
            f'<table:table-cell table:style-name="{_CELL_STYLE}" office:value-type="string"'
            f"{spans}>{''.join(content)}</table:table-cell>"
        )

    def body(self) -> str:
        """The body in order. Two adjacent tables get an empty paragraph between them,
        without which a DOCX reader shows them as one table."""
        out: list[str] = []
        previous_table = False
        for block in self.tree.blocks:
            if isinstance(block, Table) and previous_table:
                out.append(f'<text:p text:style-name="{STANDARD}"/>')
            previous_table = isinstance(block, Table)
            if isinstance(block, Heading):
                out.append(self.heading(block))
            elif isinstance(block, Paragraph):
                out.append(self.paragraph(block.inlines, STANDARD))
            elif isinstance(block, ListBlock):
                out.append(self.list_block(block))
            else:
                out.append(self.table(block))
        unreferenced = [key for key in self.footnotes if key not in self.state.footnote_numbers]
        if unreferenced:
            raise UnsupportedNodeError(
                f"footnote {unreferenced[0]!r} is never referenced, so no reader would see it"
            )
        return "".join(out)

    # -- parts -----------------------------------------------------------------

    def content(self) -> str:
        body = self.body()
        return (
            f"{_XML_DECLARATION}<office:document-content "
            f"{_namespaces('office', 'style', 'text', 'table', 'fo', 'xlink')} "
            f'office:version="{ODF_VERSION}"><office:automatic-styles>'
            f"{_automatic_text_styles()}{_automatic_table_styles()}"
            f"{''.join(_list_style(style) for style in self.state.list_styles)}"
            f"</office:automatic-styles><office:body><office:text>{body}"
            "</office:text></office:body></office:document-content>"
        )

    def styles(self) -> str:
        master = self.master_page()
        return (
            f"{_XML_DECLARATION}<office:document-styles "
            f"{_namespaces('office', 'style', 'text', 'table', 'fo', 'svg')} "
            f'office:version="{ODF_VERSION}"><office:styles>{_COMMON_STYLES}</office:styles>'
            f"<office:automatic-styles>{_PAGE_LAYOUT}{_automatic_text_styles(_MASTER_PREFIX)}"
            "</office:automatic-styles>"
            f"<office:master-styles>{master}</office:master-styles></office:document-styles>"
        )

    def master_page(self) -> str:
        """The one master page, whose header and footer slots hold the regions.

        Regions of a kind fill the slots default, first page, even (left) pages,
        in that order. A slot of the first page or of even pages exists for both
        kinds as soon as one kind needs it, so that a kind without a region for
        it is blank there, as it is in the DOCX of the other producer (ADR 0002).
        """
        headers = [region for region in self.tree.regions if region.kind == "header"]
        footers = [region for region in self.tree.regions if region.kind == "footer"]
        slots = max(len(headers), len(footers))
        parts = [self.slots("header", headers, slots), self.slots("footer", footers, slots)]
        return (
            f'<style:master-page style:name="{STANDARD}" style:page-layout-name="pm1">'
            f"{''.join(parts)}</style:master-page>"
        )

    def slots(
        self, kind: Literal["header", "footer"], regions: Sequence[Region], slots: int
    ) -> str:
        style = HEADER if kind == "header" else FOOTER
        if not regions:
            return ""
        contents: list[str] = []
        for index in range(slots):
            region = regions[index] if index < len(regions) else None
            if region is None:
                contents.append(f'<text:p text:style-name="{style}"/>')
            else:
                contents.append(
                    "".join(
                        self.paragraph(block.inlines, style, story=_REGIONS)
                        for block in region.blocks
                    )
                )
        # Schema order: the default slot, then left pages, then the first page.
        names = {0: f"style:{kind}", 2: f"style:{kind}-left", 1: f"style:{kind}-first"}
        return "".join(
            f"<{names[index]}>{contents[index]}</{names[index]}>"
            for index in (0, 2, 1)
            if index < slots
        )


def _list_segment(
    style: str, identifier: str, depth: int, items: Sequence[str], *, continued: bool
) -> str:
    """A run of items of one list at ``depth``, as a ``text:list`` of its own.

    The first run of a list carries its ``xml:id``; every later run continues it.
    """
    reference = f' text:continue-list="{identifier}"' if continued else f' xml:id="{identifier}"'
    inner = "".join(items)
    for _ in range(depth):
        inner = f"<text:list-item><text:list>{inner}</text:list></text:list-item>"
    return f'<text:list text:style-name="{style}"{reference}>{inner}</text:list>'


def _header_row_count(table: Table) -> int:
    """How many leading rows are header rows: every cell covering them is a header
    cell, and no cell of them reaches into a row below them (ODF header rows are a
    group of whole rows at the top, Part 3 §9.1.12)."""
    grid = table.grid()
    count = 0
    for row in range(grid.n_rows):
        covering = [
            placed for placed in grid.cells if placed.row <= row < placed.row + placed.cell.rowspan
        ]
        if not all(placed.cell.is_header for placed in covering):
            break
        count = row + 1
    while count and any(
        placed.row < count < placed.row + placed.cell.rowspan for placed in grid.cells
    ):
        count -= 1
    return count


def _automatic_text_styles(prefix: str = "") -> str:
    out: list[str] = []
    for (bold, italic), name in _TEXT_STYLES.items():
        properties = ""
        if bold:
            properties += (
                ' fo:font-weight="bold" style:font-weight-asian="bold" '
                'style:font-weight-complex="bold"'
            )
        if italic:
            properties += (
                ' fo:font-style="italic" style:font-style-asian="italic" '
                'style:font-style-complex="italic"'
            )
        out.append(
            f'<style:style style:name="{prefix}{name}" style:family="text">'
            f"<style:text-properties{properties}/></style:style>"
        )
    return "".join(out)


def _automatic_table_styles() -> str:
    return (
        f'<style:style style:name="{_TABLE_STYLE}" style:family="table">'
        '<style:table-properties style:width="17cm" table:align="margins"/></style:style>'
        f'<style:style style:name="{_CELL_STYLE}" style:family="table-cell">'
        '<style:table-cell-properties fo:padding="0.1cm" fo:border="0.5pt solid #000000"/>'
        "</style:style>"
    )


def _list_style(style: _ListStyle) -> str:
    """A list style whose every level is decimal (``1.``, own counter only) or a bullet."""
    levels: list[str] = []
    for level in range(1, LIST_LEVELS + 1):
        indent = 0.635 * (level + 1)
        alignment = (
            "<style:list-level-properties "
            'text:list-level-position-and-space-mode="label-alignment">'
            f'<style:list-level-label-alignment text:label-followed-by="listtab" '
            f'text:list-tab-stop-position="{indent:.3f}cm" fo:text-indent="-0.635cm" '
            f'fo:margin-left="{indent:.3f}cm"/></style:list-level-properties>'
        )
        if style.ordered:
            levels.append(
                f'<text:list-level-style-number text:level="{level}" style:num-suffix="." '
                f'style:num-format="1" text:display-levels="1">{alignment}'
                "</text:list-level-style-number>"
            )
        else:
            bullet = BULLETS[(level - 1) % len(BULLETS)]
            levels.append(
                f'<text:list-level-style-bullet text:level="{level}" '
                f'text:bullet-char="{bullet}">{alignment}</text:list-level-style-bullet>'
            )
    return f'<text:list-style style:name="{style.name}">{"".join(levels)}</text:list-style>'


def _paragraph_style(
    name: str,
    display: str | None = None,
    *,
    parent: str | None = None,
    outline_level: int | None = None,
    text: str = "",
) -> str:
    """A paragraph style. Names are those of LibreOffice's built-in styles, so the
    converted document uses the styles a document made in LibreOffice uses."""
    display_attribute = f' style:display-name="{display}"' if display else ""
    parent_attribute = f' style:parent-style-name="{parent}"' if parent else ""
    outline = f' style:default-outline-level="{outline_level}"' if outline_level else ""
    properties = f"<style:text-properties{text}/>" if text else ""
    return (
        f'<style:style style:name="{name}"{display_attribute} '
        f'style:family="paragraph"{parent_attribute}{outline}>{properties}</style:style>'
    )


_HEADING_SIZES: Final = ("130%", "115%", "101%", "95%", "85%", "85%")

_COMMON_STYLES: Final = "".join(
    (
        '<style:default-style style:family="paragraph">'
        '<style:paragraph-properties fo:margin-bottom="0.25cm"/></style:default-style>',
        _paragraph_style(STANDARD),
        _paragraph_style("Heading", parent=STANDARD),
        *(
            _paragraph_style(
                heading_style(level),
                f"Heading {level}",
                parent="Heading",
                outline_level=level,
                text=f' fo:font-size="{size}" fo:font-weight="bold"',
            )
            for level, size in enumerate(_HEADING_SIZES, start=1)
        ),
        _paragraph_style(TITLE, parent="Heading", text=' fo:font-size="200%"'),
        _paragraph_style(LIST_PARAGRAPH, "List Paragraph", parent=STANDARD),
        _paragraph_style(TABLE_CONTENTS, "Table Contents", parent=STANDARD),
        _paragraph_style(FOOTNOTE, parent=STANDARD, text=' fo:font-size="10pt"'),
        _paragraph_style(HEADER, parent=STANDARD),
        _paragraph_style(FOOTER, parent=STANDARD),
    )
)

_PAGE_LAYOUT: Final = (
    '<style:page-layout style:name="pm1"><style:page-layout-properties fo:page-width="21cm" '
    'fo:page-height="29.7cm" style:print-orientation="portrait" fo:margin-top="2cm" '
    'fo:margin-bottom="2cm" fo:margin-left="2cm" fo:margin-right="2cm"/>'
    '<style:header-style><style:header-footer-properties fo:min-height="0cm" '
    'fo:margin-bottom="0.5cm"/></style:header-style>'
    '<style:footer-style><style:header-footer-properties fo:min-height="0cm" '
    'fo:margin-top="0.5cm"/></style:footer-style></style:page-layout>'
)


def _meta() -> str:
    return (
        f"{_XML_DECLARATION}<office:document-meta "
        f'{_namespaces("office", "meta", "dc")} office:version="{ODF_VERSION}"><office:meta>'
        f"<meta:generator>{GENERATOR}</meta:generator>"
        f"<meta:creation-date>{FIXED_DATE}</meta:creation-date><dc:date>{FIXED_DATE}</dc:date>"
        "<meta:editing-cycles>1</meta:editing-cycles>"
        "<meta:editing-duration>PT0S</meta:editing-duration></office:meta></office:document-meta>"
    )


def _settings() -> str:
    return (
        f"{_XML_DECLARATION}<office:document-settings "
        f'{_namespaces("office", "config")} office:version="{ODF_VERSION}"><office:settings>'
        '<config:config-item-set config:name="ooo:configuration-settings">'
        f'<config:config-item config:name="Rsid" config:type="int">{FIXED_RSID}'
        "</config:config-item>"
        f'<config:config-item config:name="RsidRoot" config:type="int">{FIXED_RSID}'
        "</config:config-item></config:config-item-set></office:settings>"
        "</office:document-settings>"
    )


def _manifest(parts: Sequence[str]) -> str:
    entries = "".join(
        f'<manifest:file-entry manifest:full-path="{part}" manifest:media-type="text/xml"/>'
        for part in parts
    )
    return (
        f'{_XML_DECLARATION}<manifest:manifest xmlns:manifest="{_MANIFEST_NS}" '
        f'manifest:version="{ODF_VERSION}"><manifest:file-entry manifest:full-path="/" '
        f'manifest:version="{ODF_VERSION}" manifest:media-type="{MIMETYPE}"/>{entries}'
        "</manifest:manifest>"
    )


def write_odt(tree: DocTree) -> bytes:
    """The ODT package for ``tree``. Equal trees give byte-identical packages.

    Raises :class:`UnsupportedNodeError` for anything that cannot be written
    faithfully, instead of leaving it out.
    """
    writer = _Writer(tree)
    content = writer.content()
    parts = {
        "content.xml": content,
        "styles.xml": writer.styles(),
        "meta.xml": _meta(),
        "settings.xml": _settings(),
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_STORED) as archive:
        # Part 2, §3.3: the mimetype file comes first, stored, without extra fields.
        archive.writestr("mimetype", MIMETYPE)
        archive.writestr("META-INF/manifest.xml", _manifest(list(parts)))
        for name, xml in parts.items():
            archive.writestr(name, xml.encode("utf-8"))
    return repack(buffer.getvalue())
