"""Canonical document tree: the ground truth format (schema version 1).

The tree is the source of truth for a corpus document. Documents are rendered
*from* it, never the other way round (SPEC 3.1, principle 3).

Structure
---------
A :class:`DocTree` has three parts:

* ``blocks``: the body in reading order (headings, paragraphs, lists, tables);
* ``footnotes``: footnote bodies, referenced from the body by ``footnote_ref``;
* ``regions``: page headers and footers.

``render`` carries hints for producers. Hints change how a document looks, not
what it says: nothing in ``render`` is ever scored.

Constraints that JSON Schema cannot express (table grids being rectangular,
footnote references resolving, and so on) are enforced by the validators here
and therefore by ``docularity corpus validate``.

Scalars are validated strictly: a number written as a string, or a boolean
written as a number, is an error here just as it is against the JSON Schema.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Iterator, Sequence
from typing import Annotated, Literal, NamedTuple

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator, model_validator

from docularity.versions import DOCTREE_SCHEMA_VERSION

#: Unicode general categories that may not appear in tree text: control
#: characters, surrogates, and line/paragraph separators. Line structure is
#: expressed by blocks, never by characters inside a text node.
_FORBIDDEN_CATEGORIES = frozenset({"Cc", "Cs", "Zl", "Zp"})

#: The two noncharacters XML 1.0 cannot carry. A tree containing them could not
#: be rendered to any XML-based document format.
_FORBIDDEN_CHARACTERS = frozenset({"\ufffe", "\uffff"})

#: How deep emphasis, strong and link may nest inside one another, and how deep
#: lists may nest. Far beyond what documents use; the limits keep every valid
#: tree checkable against the published JSON Schema.
MAX_INLINE_DEPTH = 8
MAX_LIST_DEPTH = 9

NodeId = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$", max_length=64, strict=True)]
Span = Annotated[int, Field(ge=1, le=64, strict=True)]


def forbidden_character(text: str) -> str | None:
    """The first character of ``text`` that a tree may not contain, if any."""
    for char in text:
        if char in _FORBIDDEN_CHARACTERS or unicodedata.category(char) in _FORBIDDEN_CATEGORIES:
            return char
    return None


class Node(BaseModel):
    """Base for every tree node: closed (no unknown fields) and immutable."""

    model_config = ConfigDict(extra="forbid", frozen=True)


# --------------------------------------------------------------------------
# Inlines
# --------------------------------------------------------------------------


class Text(Node):
    type: Literal["text"]
    text: Annotated[str, Field(min_length=1, strict=True)]

    @field_validator("text")
    @classmethod
    def _no_structural_characters(cls, value: str) -> str:
        char = forbidden_character(value)
        if char is not None:
            raise ValueError(
                f"text contains U+{ord(char):04X} ({unicodedata.category(char)}); control "
                "characters, line separators and XML-incompatible characters are not allowed"
            )
        return value


class Emphasis(Node):
    type: Literal["emphasis"]
    inlines: Annotated[tuple[Inline, ...], Field(min_length=1)]


class Strong(Node):
    type: Literal["strong"]
    inlines: Annotated[tuple[Inline, ...], Field(min_length=1)]


class Link(Node):
    type: Literal["link"]
    href: Annotated[str, Field(min_length=1, strict=True)]
    inlines: Annotated[tuple[Inline, ...], Field(min_length=1)]

    @field_validator("href")
    @classmethod
    def _href_is_one_token(cls, value: str) -> str:
        if any(char.isspace() for char in value) or forbidden_character(value) is not None:
            raise ValueError(
                "a link href may not contain whitespace, control characters or "
                "XML-incompatible characters"
            )
        return value

    @model_validator(mode="after")
    def _links_do_not_nest(self) -> Link:
        if any(isinstance(inline, Link) for inline in iter_inlines(self.inlines)):
            raise ValueError("links may not contain links")
        return self


class FootnoteRef(Node):
    type: Literal["footnote_ref"]
    id: NodeId


type Inline = Annotated[
    Text | Emphasis | Strong | Link | FootnoteRef,
    Field(discriminator="type"),
]


# --------------------------------------------------------------------------
# Blocks
# --------------------------------------------------------------------------


class Heading(Node):
    type: Literal["heading"]
    level: Annotated[int, Field(ge=1, le=6, strict=True)]
    inlines: Annotated[tuple[Inline, ...], Field(min_length=1)]


class Paragraph(Node):
    type: Literal["paragraph"]
    inlines: Annotated[tuple[Inline, ...], Field(min_length=1)]


class ListItem(Node):
    """One list item: its own text, then any lists nested under it."""

    inlines: Annotated[tuple[Inline, ...], Field(min_length=1)]
    sublists: tuple[ListBlock, ...] = ()


class ListBlock(Node):
    type: Literal["list"]
    ordered: StrictBool
    items: Annotated[tuple[ListItem, ...], Field(min_length=1)]


type CellBlock = Annotated[Paragraph | ListBlock, Field(discriminator="type")]


class TableCell(Node):
    """A table cell, listed once at its top-left (anchor) position.

    Exactly one of ``inlines`` (a single run of text) or ``blocks`` (several
    paragraphs or lists) is set. An empty cell is ``inlines: []``.
    """

    inlines: tuple[Inline, ...] | None = None
    blocks: Annotated[tuple[CellBlock, ...], Field(min_length=1)] | None = None
    rowspan: Span = 1
    colspan: Span = 1
    is_header: StrictBool = False

    @model_validator(mode="after")
    def _exactly_one_content_form(self) -> TableCell:
        if (self.inlines is None) == (self.blocks is None):
            raise ValueError("a table cell needs exactly one of 'inlines' or 'blocks'")
        return self


class TableRow(Node):
    """A table row. Positions covered by a span from another cell are omitted."""

    cells: tuple[TableCell, ...]


class PlacedCell(NamedTuple):
    """A cell together with the grid position of its anchor."""

    row: int
    col: int
    cell: TableCell


class TableGrid(NamedTuple):
    cells: tuple[PlacedCell, ...]
    n_rows: int
    n_cols: int


def layout_table(rows: Sequence[TableRow]) -> TableGrid:
    """Place every cell on the grid the way HTML table layout does.

    Each cell goes to the first free column of its row and then occupies
    ``rowspan`` x ``colspan`` positions. Raises ``ValueError`` if spans overlap,
    reach past the last row, or leave the table non-rectangular.
    """
    occupied: set[tuple[int, int]] = set()
    placed: list[PlacedCell] = []
    n_rows = len(rows)
    for row_index, row in enumerate(rows):
        col = 0
        for cell in row.cells:
            while (row_index, col) in occupied:
                col += 1
            if row_index + cell.rowspan > n_rows:
                raise ValueError(f"cell at row {row_index}, column {col} spans past the last row")
            for row_offset in range(cell.rowspan):
                for col_offset in range(cell.colspan):
                    position = (row_index + row_offset, col + col_offset)
                    if position in occupied:
                        raise ValueError(
                            f"cells overlap at row {position[0]}, column {position[1]}"
                        )
                    occupied.add(position)
            placed.append(PlacedCell(row_index, col, cell))
            col += cell.colspan
    if not occupied:
        raise ValueError("a table needs at least one cell")
    n_cols = max(col for _, col in occupied) + 1
    if len(occupied) != n_rows * n_cols:
        raise ValueError(
            f"table is not rectangular: {len(occupied)} of {n_rows * n_cols} grid "
            "positions are covered"
        )
    return TableGrid(tuple(placed), n_rows, n_cols)


class Table(Node):
    type: Literal["table"]
    rows: Annotated[tuple[TableRow, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def _grid_is_consistent(self) -> Table:
        layout_table(self.rows)
        return self

    def grid(self) -> TableGrid:
        return layout_table(self.rows)


type Block = Annotated[
    Heading | Paragraph | ListBlock | Table,
    Field(discriminator="type"),
]


# --------------------------------------------------------------------------
# Footnotes, regions, document
# --------------------------------------------------------------------------


class Footnote(Node):
    type: Literal["footnote"]
    id: NodeId
    blocks: Annotated[tuple[Paragraph, ...], Field(min_length=1)]


class Region(Node):
    """A page header or footer.

    Regions of one kind are assigned to page slots in order: the first is the
    default header/footer, the second (if any) is the first-page variant, the
    third (if any) is the even-page variant.
    """

    type: Literal["region"]
    kind: Literal["header", "footer"]
    blocks: Annotated[tuple[Paragraph, ...], Field(min_length=1)]


#: How many regions of one kind a document may carry (default, first page, even pages).
MAX_REGIONS_PER_KIND = 3


class RenderHints(Node):
    """Producer hints. They affect appearance only and are never scored."""

    title_style: StrictBool = False
    """Render the single level-1 heading with the word processor's *Title*
    style and shift every deeper heading up by one built-in heading style.
    Requires exactly one level-1 heading, as the first block."""


class DocTree(Node):
    schema_version: Literal["1"]
    blocks: Annotated[tuple[Block, ...], Field(min_length=1)]
    footnotes: tuple[Footnote, ...] = ()
    regions: tuple[Region, ...] = ()
    render: RenderHints = RenderHints()

    @model_validator(mode="after")
    def _cross_references_hold(self) -> DocTree:
        footnote_ids = [footnote.id for footnote in self.footnotes]
        if len(set(footnote_ids)) != len(footnote_ids):
            raise ValueError("footnote ids must be unique")

        body_refs = [ref.id for ref in _iter_footnote_refs_in_blocks(self.blocks)]
        unknown = sorted(set(body_refs) - set(footnote_ids))
        if unknown:
            raise ValueError(f"footnote_ref points at unknown footnote(s): {unknown}")
        if sorted(body_refs) != sorted(footnote_ids):
            raise ValueError("every footnote must be referenced exactly once from the body")

        for footnote in self.footnotes:
            if any(True for _ in _iter_footnote_refs_in_blocks(footnote.blocks)):
                raise ValueError("footnotes may not contain footnote references")
        for region in self.regions:
            if any(True for _ in _iter_footnote_refs_in_blocks(region.blocks)):
                raise ValueError("headers and footers may not contain footnote references")

        for kind in ("header", "footer"):
            count = sum(1 for region in self.regions if region.kind == kind)
            if count > MAX_REGIONS_PER_KIND:
                raise ValueError(f"at most {MAX_REGIONS_PER_KIND} {kind} regions are supported")

        everything = (
            *self.blocks,
            *(block for footnote in self.footnotes for block in footnote.blocks),
            *(block for region in self.regions for block in region.blocks),
        )
        if any(inline_depth(run) > MAX_INLINE_DEPTH for run in iter_inline_runs(everything)):
            raise ValueError(
                f"emphasis, strong and link may nest at most {MAX_INLINE_DEPTH} levels deep"
            )
        if any(list_depth(block) > MAX_LIST_DEPTH for block in _iter_lists(everything)):
            raise ValueError(f"lists may nest at most {MAX_LIST_DEPTH} levels deep")

        if self.render.title_style:
            first = self.blocks[0]
            level_one = [
                block for block in self.blocks if isinstance(block, Heading) and block.level == 1
            ]
            if not (isinstance(first, Heading) and first.level == 1 and len(level_one) == 1):
                raise ValueError(
                    "render.title_style needs exactly one level-1 heading, as the first block"
                )
        return self


for _model in (
    Emphasis,
    Strong,
    Link,
    Heading,
    Paragraph,
    ListItem,
    ListBlock,
    TableCell,
    TableRow,
    Table,
    Footnote,
    Region,
    DocTree,
):
    _model.model_rebuild()

assert DOCTREE_SCHEMA_VERSION == "1"  # the Literal above and the constant must agree


# --------------------------------------------------------------------------
# Traversal helpers
# --------------------------------------------------------------------------

type AnyBlock = Heading | Paragraph | ListBlock | Table


def iter_inlines(inlines: Sequence[Inline]) -> Iterator[Inline]:
    """Yield every inline in document order, depth first, containers included."""
    for inline in inlines:
        yield inline
        if isinstance(inline, Emphasis | Strong | Link):
            yield from iter_inlines(inline.inlines)


def inline_text(inlines: Sequence[Inline]) -> str:
    """Concatenated text of a run of inlines. Footnote references contribute nothing."""
    return "".join(inline.text for inline in iter_inlines(inlines) if isinstance(inline, Text))


def cell_blocks(cell: TableCell) -> tuple[Paragraph | ListBlock, ...]:
    """A cell's content as blocks, whichever form it was written in."""
    if cell.blocks is not None:
        return cell.blocks
    if cell.inlines:
        return (Paragraph(type="paragraph", inlines=cell.inlines),)
    return ()


def iter_inline_runs(blocks: Sequence[AnyBlock]) -> Iterator[tuple[Inline, ...]]:
    """Yield the inline run of every text-bearing unit under ``blocks``, in order.

    A unit is a heading, a paragraph, a list item's own text, or a paragraph or
    list item inside a table cell. Tables are walked row by row, cell by cell.
    """
    for block in blocks:
        if isinstance(block, Heading | Paragraph):
            yield block.inlines
        elif isinstance(block, ListBlock):
            yield from _iter_list_runs(block)
        else:
            for row in block.rows:
                for cell in row.cells:
                    yield from iter_inline_runs(cell_blocks(cell))


def _iter_list_runs(block: ListBlock) -> Iterator[tuple[Inline, ...]]:
    for item in block.items:
        yield item.inlines
        for sublist in item.sublists:
            yield from _iter_list_runs(sublist)


def inline_depth(inlines: Sequence[Inline]) -> int:
    """How many emphasis, strong or link nodes enclose the most deeply nested inline."""
    deepest = 0
    stack: list[tuple[Inline, int]] = [(inline, 0) for inline in inlines]
    while stack:
        inline, depth = stack.pop()
        if isinstance(inline, Emphasis | Strong | Link):
            deepest = max(deepest, depth + 1)
            stack.extend((child, depth + 1) for child in inline.inlines)
    return deepest


def list_depth(block: ListBlock) -> int:
    """Nesting depth of a list: 1 for a flat list."""
    deepest = 0
    stack: list[tuple[ListBlock, int]] = [(block, 1)]
    while stack:
        current, depth = stack.pop()
        deepest = max(deepest, depth)
        stack.extend((sublist, depth + 1) for item in current.items for sublist in item.sublists)
    return deepest


def _iter_lists(blocks: Sequence[AnyBlock]) -> Iterator[ListBlock]:
    """Yield every top-level list under ``blocks``, lists inside table cells included."""
    for block in blocks:
        if isinstance(block, ListBlock):
            yield block
        elif isinstance(block, Table):
            for row in block.rows:
                for cell in row.cells:
                    yield from _iter_lists(cell_blocks(cell))


def _iter_footnote_refs_in_blocks(blocks: Sequence[AnyBlock]) -> Iterator[FootnoteRef]:
    for run in iter_inline_runs(blocks):
        for inline in iter_inlines(run):
            if isinstance(inline, FootnoteRef):
                yield inline
