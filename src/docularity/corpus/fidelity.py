"""The fidelity check: a document must show exactly its tree's content.

A producer whose output docularity does not write itself (LibreOffice, ADR
0025) could lose, move or add content on the way. Every document such a
producer makes is read back with :mod:`docularity.corpus.docx_reading`, which
shares no code with any producer, and compared with the tree here. A document
that does not hold its tree's content is refused with :class:`FidelityError`,
and the corpus build fails loudly, naming every refused tree and the reason.

What "holds its tree's content" means, node by node:

* **Body.** The tree's blocks in order. Paragraphs that show nothing (no text,
  no reference, no visible numbering label, no heading style) are skipped
  wherever they are: a word processor puts them between adjacent tables and
  after a final table, and they hold no content.
* **Text and inlines.** Every paragraph shows exactly its inlines: the same
  text, with emphasis, strong and link targets where the tree has them (runs
  of equal formatting may be split differently), and each footnote reference
  at its place.
* **Headings.** A heading's paragraph style is the built-in *heading N* style
  of its level, or *Title* and one level up under ``render.title_style``, and it
  shows no numbering label. A paragraph is neither a heading nor numbered.
* **Lists.** Every item is a numbered paragraph at the level of its depth:
  decimal with its own counter only (``%N.``) for an ordered list, a bullet
  otherwise. The labels of every ordered list, nested or not, count 1, 2, 3,
  whether a reader keeps counters per ``w:num`` or per abstract definition.
* **Tables.** The same grid: rows, columns, and every cell at its anchor with
  its spans; each cell holds its content and the cells a span covers hold
  nothing. A row repeated as a header row is a row of header cells at the top.
* **Footnotes.** Each footnote is referenced once, at its place, and holds its
  paragraphs; its first paragraph starts with the automatic mark and one space
  (ADR 0003, item 7). No other footnote holds content.
* **Headers and footers.** The regions of a kind fill the page slots default,
  first page, even pages, in that order. Slots without a region show nothing,
  and the first-page and even-page slots are switched on exactly when a region
  needs them.

The first difference found is the reason given. Nothing here repairs a
document: a document either holds its tree or it is refused.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Final, Literal

from docularity.corpus.docx_reading import (
    SLOTS,
    DocxContent,
    DocxReadError,
    Level,
    Para,
    Run,
    Tbl,
    read_docx,
)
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
    Text,
    cell_blocks,
    iter_inline_runs,
    iter_inlines,
)

#: What follows a footnote's automatic mark before the note's text (ADR 0003, item 7).
MARK_SPACE: Final = " "

_HEADING_NAME: Final = re.compile(r"^heading ([1-9])$", re.IGNORECASE)
_TITLE_NAME: Final = "title"


class FidelityError(ValueError):
    """The document does not show its tree's content; the message says where and how."""


#: (text, bold, italic, href, footnote id). A reference has no text and no formatting.
type _Comparable = tuple[str, bool, bool, str | None, int | None]


def _comparable(runs: Sequence[Run]) -> list[_Comparable]:
    merged: list[_Comparable] = []
    for run in runs:
        if run.footnote is not None:
            merged.append(("", False, False, None, run.footnote))
            continue
        item: _Comparable = (run.text, run.bold, run.italic, run.href, None)
        previous = merged[-1] if merged else None
        if previous is not None and previous[4] is None and previous[1:4] == item[1:4]:
            merged[-1] = (previous[0] + item[0], *item[1:])
        else:
            merged.append(item)
    return [item for item in merged if item[0] or item[4] is not None]


def _expected_runs(
    inlines: Sequence[Inline],
    footnotes: Mapping[str, int],
    *,
    bold: bool = False,
    italic: bool = False,
    href: str | None = None,
) -> list[Run]:
    runs: list[Run] = []
    for inline in inlines:
        if isinstance(inline, Text):
            runs.append(Run(inline.text, bold, italic, href))
        elif isinstance(inline, Emphasis):
            runs += _expected_runs(inline.inlines, footnotes, bold=bold, italic=True, href=href)
        elif isinstance(inline, Strong):
            runs += _expected_runs(inline.inlines, footnotes, bold=True, italic=italic, href=href)
        elif isinstance(inline, Link):
            runs += _expected_runs(
                inline.inlines, footnotes, bold=bold, italic=italic, href=inline.href
            )
        else:
            assert isinstance(inline, FootnoteRef)
            runs.append(Run("", footnote=footnotes.get(inline.id, -1)))
    return runs


def _heading_level(paragraph: Para) -> int | Literal["title"] | None:
    """What the paragraph's own style makes it: a heading level, the title, or neither."""
    if not paragraph.style_names:
        return None
    name = paragraph.style_names[0].strip()
    if name.lower() == _TITLE_NAME:
        return "title"
    found = _HEADING_NAME.match(name)
    return int(found.group(1)) if found else None


def _shows_label(paragraph: Para) -> bool:
    return paragraph.numbering is not None and paragraph.numbering.visible


def _skippable(paragraph: Para) -> bool:
    """A paragraph that shows nothing and claims to be no heading."""
    return paragraph.blank and _heading_level(paragraph) is None


def _short(text: str) -> str:
    return repr(text if len(text) <= 60 else text[:57] + "...")


@dataclass(frozen=True, slots=True)
class _GridCell:
    row: int
    col: int
    rowspan: int
    colspan: int
    paragraphs: tuple[Para, ...]


def _resolve_grid(table: Tbl) -> tuple[list[_GridCell], list[tuple[Para, ...]]]:
    """Anchored cells and the content of continuation cells, from ``gridSpan`` and ``vMerge``.

    A ``continue`` cell extends the cell above it in the same grid columns
    (ECMA-376 Part 1, §17.4.85).
    """
    cells: list[_GridCell] = []
    continuations: list[tuple[Para, ...]] = []
    open_spans: dict[tuple[int, int], int] = {}
    for row_index, row in enumerate(table.rows):
        col = 0
        still_open: dict[tuple[int, int], int] = {}
        for cell in row.cells:
            key = (col, cell.grid_span)
            if cell.v_merge == "continue":
                if key not in open_spans:
                    raise FidelityError(
                        f"table row {row_index + 1}: a merged cell at column {col + 1} "
                        "continues nothing above it"
                    )
                index = open_spans[key]
                anchor = cells[index]
                cells[index] = _GridCell(
                    anchor.row, anchor.col, anchor.rowspan + 1, anchor.colspan, anchor.paragraphs
                )
                still_open[key] = index
                continuations.append(cell.paragraphs)
            else:
                cells.append(_GridCell(row_index, col, 1, cell.grid_span, cell.paragraphs))
                if cell.v_merge == "restart":
                    still_open[key] = len(cells) - 1
            col += cell.grid_span
        if col != table.grid_columns:
            raise FidelityError(
                f"table row {row_index + 1} covers {col} grid columns, the grid has "
                f"{table.grid_columns}"
            )
        open_spans = still_open
    cells.sort(key=lambda cell: (cell.row, cell.col))
    return cells, continuations


@dataclass
class _ListRecord:
    ordered: bool
    paragraphs: list[Para]


class _Comparison:
    def __init__(self, tree: DocTree, content: DocxContent) -> None:
        self.tree = tree
        self.content = content
        self.lists: list[_ListRecord] = []
        self.footnotes = self.footnote_mapping()

    # -- footnote references -----------------------------------------------

    def body_paragraphs(self) -> Iterator[Para]:
        for block in self.content.body:
            if isinstance(block, Para):
                yield block
            else:
                for row in block.rows:
                    for cell in row.cells:
                        yield from cell.paragraphs

    def footnote_mapping(self) -> dict[str, int]:
        """Tree footnote id -> DOCX footnote id, from the references in document order."""
        expected = [
            inline.id
            for run in iter_inline_runs(self.tree.blocks)
            for inline in iter_inlines(run)
            if isinstance(inline, FootnoteRef)
        ]
        found = [
            run.footnote
            for paragraph in self.body_paragraphs()
            for run in paragraph.runs
            if run.footnote is not None
        ]
        if len(found) != len(expected):
            raise FidelityError(
                f"the body references {len(found)} footnote(s), the tree {len(expected)}"
            )
        if len(set(found)) != len(found):
            raise FidelityError("a footnote is referenced more than once")
        return dict(zip(expected, found, strict=True))

    # -- paragraphs -------------------------------------------------------------

    def runs(self, inlines: Sequence[Inline], paragraph: Para, where: str) -> None:
        shown = _comparable(paragraph.runs)
        wanted = _comparable(_expected_runs(inlines, self.footnotes))
        if shown != wanted:
            raise FidelityError(f"{where}: {_difference(shown, wanted)}")

    def plain(self, inlines: Sequence[Inline], paragraph: Para, where: str) -> None:
        if _heading_level(paragraph) is not None:
            raise FidelityError(
                f"{where}: a paragraph has the heading style {paragraph.style_names[0]!r}"
            )
        if _shows_label(paragraph):
            raise FidelityError(f"{where}: a paragraph shows a list label")
        self.runs(inlines, paragraph, where)

    def heading(self, block: Heading, paragraph: Para, where: str) -> None:
        expected: int | Literal["title"] = block.level
        if self.tree.render.title_style:
            expected = "title" if block.level == 1 else block.level - 1
        found = _heading_level(paragraph)
        if found != expected:
            raise FidelityError(
                f"{where}: a heading of level {block.level} has the style "
                f"{(paragraph.style_names or ('(none)',))[0]!r}"
            )
        if _shows_label(paragraph):
            raise FidelityError(f"{where}: a heading shows a list label")
        self.runs(block.inlines, paragraph, where)

    def list_block(
        self, block: ListBlock, paragraphs: Iterator[Para], where: str, depth: int = 0
    ) -> None:
        record = _ListRecord(block.ordered, [])
        self.lists.append(record)
        for number, item in enumerate(block.items, start=1):
            here = f"{where}, item {number} at depth {depth}"
            paragraph = next(paragraphs, None)
            if paragraph is None:
                raise FidelityError(f"{here}: the document ends before the list item")
            level = paragraph.numbering
            if level is None or not level.visible:
                raise FidelityError(f"{here}: the item {_short(paragraph.text)} is not numbered")
            if level.level != depth:
                raise FidelityError(f"{here}: the item is at list level {level.level}")
            _check_level_format(level, ordered=block.ordered, where=here)
            if _heading_level(paragraph) is not None:
                raise FidelityError(f"{here}: the item has a heading style")
            record.paragraphs.append(paragraph)
            self.runs(item.inlines, paragraph, here)
            for sublist in item.sublists:
                self.list_block(sublist, paragraphs, here, depth + 1)

    # -- body and tables ---------------------------------------------------------

    def body(self) -> None:
        blocks = iter(
            block
            for block in self.content.body
            if not (isinstance(block, Para) and _skippable(block))
        )

        def next_paragraph(where: str) -> Para:
            block = next(blocks, None)
            if block is None:
                raise FidelityError(f"{where}: the document ends early")
            if not isinstance(block, Para):
                raise FidelityError(f"{where}: a table where a paragraph belongs")
            return block

        def paragraphs(where: str) -> Iterator[Para]:
            while True:
                yield next_paragraph(where)

        for position, block in enumerate(self.tree.blocks, start=1):
            where = f"body block {position}"
            if isinstance(block, Heading):
                self.heading(block, next_paragraph(where), where)
            elif isinstance(block, Paragraph):
                self.plain(block.inlines, next_paragraph(where), where)
            elif isinstance(block, ListBlock):
                self.list_block(block, paragraphs(where), where)
            else:
                found = next(blocks, None)
                if not isinstance(found, Tbl):
                    raise FidelityError(f"{where}: no table where the tree has one")
                self.table(block, found, where)
        extra = next(blocks, None)
        if extra is not None:
            shown = _short(extra.text) if isinstance(extra, Para) else "a table"
            raise FidelityError(f"the body shows more than the tree: {shown}")

    def table(self, block: Table, table: Tbl, where: str) -> None:
        grid = block.grid()
        if (len(table.rows), table.grid_columns) != (grid.n_rows, grid.n_cols):
            raise FidelityError(
                f"{where}: a table of {len(table.rows)} x {table.grid_columns}, the tree's is "
                f"{grid.n_rows} x {grid.n_cols}"
            )
        cells, continuations = _resolve_grid(table)
        shape = [(cell.row, cell.col, cell.rowspan, cell.colspan) for cell in cells]
        wanted = [
            (placed.row, placed.col, placed.cell.rowspan, placed.cell.colspan)
            for placed in grid.cells
        ]
        if shape != wanted:
            first = next(
                (
                    index
                    for index, pair in enumerate(zip(shape, wanted, strict=False))
                    if pair[0] != pair[1]
                ),
                min(len(shape), len(wanted)),
            )
            raise FidelityError(
                f"{where}: the cells are merged differently from cell {first + 1} on"
            )
        for placed, cell in zip(grid.cells, cells, strict=True):
            here = f"{where}, cell at row {placed.row + 1}, column {placed.col + 1}"
            self.cell(cell_blocks(placed.cell), cell.paragraphs, here)
        if any(not _skippable(paragraph) for content in continuations for paragraph in content):
            raise FidelityError(f"{where}: a cell covered by a merge holds content")
        header_rows = _leading_header_rows(block)
        for index, row in enumerate(table.rows):
            if row.header and index >= header_rows:
                raise FidelityError(
                    f"{where}: row {index + 1} repeats as a header row, but it is no leading row "
                    "of header cells"
                )

    def cell(
        self, blocks: Sequence[Paragraph | ListBlock], paragraphs: Sequence[Para], where: str
    ) -> None:
        remaining = iter(paragraph for paragraph in paragraphs if not _skippable(paragraph))

        def items() -> Iterator[Para]:
            yield from remaining

        for block in blocks:
            if isinstance(block, Paragraph):
                paragraph = next(remaining, None)
                if paragraph is None:
                    raise FidelityError(f"{where}: the cell lacks a paragraph")
                self.plain(block.inlines, paragraph, where)
            else:
                self.list_block(block, items(), where)
        extra = next(remaining, None)
        if extra is not None:
            raise FidelityError(f"{where}: the cell shows more than the tree: {_short(extra.text)}")

    # -- list labels ---------------------------------------------------------------

    def labels(self) -> None:
        """Every ordered list counts 1, 2, 3 under both readings of shared counters."""
        for scope in ("num", "abstract"):
            shown = _labels(self.body_paragraphs(), scope=scope)
            for record in self.lists:
                if not record.ordered:
                    continue
                labels = [shown[id(paragraph)] for paragraph in record.paragraphs]
                wanted = [f"{number}." for number in range(1, len(labels) + 1)]
                if labels != wanted:
                    raise FidelityError(
                        f"an ordered list is labelled {labels[:6]} when counters are kept per "
                        f"{scope}, not {wanted[:6]}"
                    )

    # -- footnotes and regions --------------------------------------------------------

    def notes(self) -> None:
        normal = {note.id: note for note in self.content.footnotes if note.kind == "normal"}
        if set(normal) != set(self.footnotes.values()):
            raise FidelityError("the document holds a footnote that the body does not reference")
        for footnote in self.tree.footnotes:
            note = normal[self.footnotes[footnote.id]]
            where = f"footnote {footnote.id!r}"
            if len(note.paragraphs) != len(footnote.blocks):
                raise FidelityError(
                    f"{where}: {len(note.paragraphs)} paragraph(s), the tree has "
                    f"{len(footnote.blocks)}"
                )
            for index, (block, paragraph) in enumerate(
                zip(footnote.blocks, note.paragraphs, strict=True)
            ):
                runs = list(paragraph.runs)
                if _shows_label(paragraph) or _heading_level(paragraph) is not None:
                    raise FidelityError(f"{where}: a paragraph is numbered or a heading")
                if index == 0:
                    if not runs or not runs[0].mark:
                        raise FidelityError(f"{where}: it does not start with its mark")
                    runs = _without_mark_space(runs[1:], where)
                if any(run.mark or run.separator for run in runs):
                    raise FidelityError(f"{where}: a second mark or a separator")
                shown = _comparable(runs)
                wanted = _comparable(_expected_runs(block.inlines, {}))
                if shown != wanted:
                    raise FidelityError(f"{where}: {_difference(shown, wanted)}")

    def regions(self) -> None:
        counts: dict[str, int] = {}
        for kind, slots in (("header", self.content.headers), ("footer", self.content.footers)):
            regions: list[Region] = [region for region in self.tree.regions if region.kind == kind]
            counts[kind] = len(regions)
            for index, slot in enumerate(SLOTS):
                paragraphs = slots.get(slot, ())
                where = f"the {slot} {kind}"
                if index >= len(regions):
                    if any(not paragraph.blank for paragraph in paragraphs):
                        raise FidelityError(f"{where} shows content the tree does not have")
                    continue
                if slot not in slots:
                    raise FidelityError(f"{where} is missing")
                region = regions[index]
                if len(paragraphs) != len(region.blocks):
                    raise FidelityError(
                        f"{where}: {len(paragraphs)} paragraph(s), the tree has "
                        f"{len(region.blocks)}"
                    )
                for block, paragraph in zip(region.blocks, paragraphs, strict=True):
                    if _shows_label(paragraph) or _heading_level(paragraph) is not None:
                        raise FidelityError(f"{where}: a paragraph is numbered or a heading")
                    self.runs(block.inlines, paragraph, where)
        needed = max(counts.values())
        if self.content.title_page != (needed >= 2):
            raise FidelityError("the first page's own header and footer are switched wrongly")
        if self.content.even_and_odd != (needed >= 3):
            raise FidelityError("the even pages' own header and footer are switched wrongly")


def _without_mark_space(runs: list[Run], where: str) -> list[Run]:
    """The runs after a footnote's mark, without the one space that follows it."""
    for index, run in enumerate(runs):
        if run.footnote is not None or run.mark or run.separator:
            break
        if not run.text:
            continue
        if not run.text.startswith(MARK_SPACE):
            break
        rest = Run(run.text[len(MARK_SPACE) :], run.bold, run.italic, run.href)
        return [*runs[:index], rest, *runs[index + 1 :]]
    raise FidelityError(f"{where}: the mark is not followed by one space")


def _check_level_format(level: Level, *, ordered: bool, where: str) -> None:
    if ordered:
        wanted = f"%{level.level + 1}."
        if level.number_format != "decimal" or level.level_text != wanted:
            raise FidelityError(
                f"{where}: an ordered item is labelled {level.number_format} "
                f"{level.level_text!r}, not decimal {wanted!r}"
            )
    elif (
        level.number_format != "bullet"
        or not level.level_text
        or any(char.isalnum() for char in level.level_text)
    ):
        raise FidelityError(
            f"{where}: an unordered item is labelled {level.number_format} {level.level_text!r}, "
            "not with a bullet"
        )


def _leading_header_rows(table: Table) -> int:
    """How many rows at the top of the table are covered by header cells only."""
    grid = table.grid()
    count = 0
    for row in range(grid.n_rows):
        covering = [
            placed.cell.is_header
            for placed in grid.cells
            if placed.row <= row < placed.row + placed.cell.rowspan
        ]
        if not all(covering):
            break
        count = row + 1
    return count


def _labels(paragraphs: Iterator[Para], *, scope: Literal["num", "abstract"]) -> dict[int, str]:
    """The label every visibly numbered paragraph shows, by ``id()`` of the paragraph.

    Readers differ on whether two ``w:num`` instances of one abstract definition
    share counters (``abstract``, where a ``w:startOverride`` restarts the level
    at the first use of its ``w:num``) or not (``num``). A level restarts when a
    lower level of the same counters is used (ECMA-376 Part 1, §17.9).
    """
    counters: dict[int, list[int | None]] = {}
    used: set[tuple[int, int]] = set()
    labels: dict[int, str] = {}
    for paragraph in paragraphs:
        level = paragraph.numbering
        if level is None or not level.visible:
            continue
        key = level.num_id if scope == "num" else level.abstract_id
        values = counters.setdefault(key, [None] * 10)
        if level.level >= len(values):
            raise FidelityError(f"a list level {level.level} beyond the nine of DOCX")
        first = (level.num_id, level.level) not in used
        used.add((level.num_id, level.level))
        current = values[level.level]
        if first and level.start_override is not None:
            value = level.start_override
        else:
            value = level.start if current is None else current + 1
        values[level.level] = value
        for deeper in range(level.level + 1, len(values)):
            values[deeper] = None
        labels[id(paragraph)] = _label(level, values)
    return labels


def _label(level: Level, values: Sequence[int | None]) -> str:
    if level.number_format == "bullet":
        return level.level_text
    if level.number_format != "decimal":
        return f"<{level.number_format}>"

    def substitute(match: re.Match[str]) -> str:
        value = values[int(match.group(1)) - 1]
        return "?" if value is None else str(value)

    return re.sub(r"%([1-9])", substitute, level.level_text)


def _difference(shown: list[_Comparable], wanted: list[_Comparable]) -> str:
    """Where two run sequences first part, said without quoting more than a few words."""
    shown_text = "".join(item[0] for item in shown)
    wanted_text = "".join(item[0] for item in wanted)
    if shown_text != wanted_text:
        index = next(
            (i for i, (a, b) in enumerate(zip(shown_text, wanted_text, strict=False)) if a != b),
            min(len(shown_text), len(wanted_text)),
        )
        return (
            f"the text differs at character {index}: it shows {_short(shown_text[index:])}, "
            f"the tree has {_short(wanted_text[index:])}"
        )
    for found, expected in zip(shown, wanted, strict=False):
        if found != expected:
            return (
                f"the formatting, link or footnote reference differs at {_short(expected[0])}: "
                f"bold/italic/href/footnote {found[1:]} instead of {expected[1:]}"
            )
    return "the runs differ"


def check_fidelity(tree: DocTree, data: bytes) -> None:
    """Raise :class:`FidelityError` unless the DOCX ``data`` shows exactly ``tree``."""
    try:
        content = read_docx(data)
    except DocxReadError as exc:
        raise FidelityError(f"the document cannot be read as it is shown: {exc}") from None
    comparison = _Comparison(tree, content)
    comparison.body()
    comparison.labels()
    comparison.notes()
    comparison.regions()
