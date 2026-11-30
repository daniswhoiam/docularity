"""Tables as canonical cell grids with spans (SPEC 3.5, "Table view").

Both sides of a comparison start as a :class:`Layout`, a table as written: a
ground-truth table from the tree (:mod:`docularity.scoring.reference`), and
every table of the output from the parsed document, whether it was written as a
GFM pipe table or as an HTML ``<table>`` (policy section 4). A layout is turned
into a :class:`Grid`, the canonical form the table scorers compare.

Canonical form
--------------
* **Header-ness is ignored.** ``<th>`` or ``<td>``, header row or body row: a
  cell is a cell and its text is scored like any other. (Policy section 4,
  "Header rows are not scored in slice 1"; read this way by the maintainer on
  2026-11-30.)
* **Entirely empty rows and columns are not part of the grid,** on either side.
  A row or column in which no position holds anything shows no content (policy
  section 1), and a pipe table cannot be written without a header row, so a
  table without one comes with an empty row that means nothing. A position
  covered by a span holds its anchor's content for this purpose. (Decided by the
  maintainer on 2026-11-30.) In the ground truth, a footnote reference is
  something a row holds: a row whose cells hold nothing but references is a
  *soft* row (see below).
* **Every position belongs to exactly one cell.** A position no cell covers is
  an empty cell: a row that is shorter than the others shows the same thing as
  one padded with empty cells.

The lines of a ground-truth grid (rows, and likewise columns) are of three kinds
(:class:`LineKind`):

* *hard*: a cell with text of its own is anchored in it;
* *spanned*: it holds text only through spans coming down from above (or, for a
  column, from its left);
* *soft*: it holds no text at all, only footnote references.

Policy 4.1 lets an output write a spanned line in three ways, and the anchor-only
form leaves it empty; policy section 2 lets an output show a reference (a marker,
or the note's text inline) or leave it out. So an output table is compared with a
ground-truth table in more than one form: an empty output line may be kept where
it lands on a spanned or soft line, and a soft line may be left out of the
ground truth. Which forms are tried, and which is used, is decided in
:mod:`docularity.scoring.tables`.

Output tables are laid out the way a browser lays them out: a cell goes to the
first free column of its row; ``rowspan`` and ``colspan`` extend it down and to
the right; ``rowspan="0"`` reaches the end of the row group; a span is cut at
the end of its row group, and where the model lets two cells overlap, the
earlier cell keeps the position and the later one is cut short. Row groups come
in the order a browser shows them, the header group first and the footer group
last. The WHATWG table model ("forming a table") instead lets a row span that
reaches past the last row of its row group add rows to the table; how far each
cut span would reach is kept (:attr:`Layout.overhang`), so that the comparison
can read the table that way as well (:meth:`Layout.extended_to`).
"""

from __future__ import annotations

import re
from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass
from enum import IntEnum
from functools import cached_property
from typing import Final
from xml.etree.ElementTree import Element

from docularity.scoring.html_dom import ProjectionError, is_invisible, shown_children, tag_of
from docularity.scoring.noted import NotedText
from docularity.scoring.pieces import UnitText, unit_text

#: Bump when a grid would differ for any table.
TABLE_PROJECTION_VERSION: Final = "3"

#: The HTML table model caps ``colspan`` at 1000 and ``rowspan`` at 65534.
MAX_COLSPAN: Final = 1000
MAX_ROWSPAN: Final = 65534

#: The largest table the scorers lay out. A table of a few hundred rows has a few
#: thousand positions; spans can declare millions in a few bytes.
MAX_GRID_POSITIONS: Final = 200_000

#: How deep tables may stand inside the cells of other tables. The text of a
#: nested table is also text of every cell around it, so each level reads it again.
MAX_TABLE_NESTING: Final = 8

_BLANK: Final = UnitText.plain(())


class LineKind(IntEnum):
    """What a row or column of a ground-truth grid holds (see the module docstring)."""

    HARD = 0
    SPANNED = 1
    SOFT = 2


@dataclass(frozen=True)
class GridCell:
    """A cell at its anchor (top-left) position."""

    row: int
    col: int
    rowspan: int
    colspan: int
    text: UnitText
    variants: tuple[tuple[str, ...], ...] = ()
    """Ground-truth cells only: token sequences this cell's text is compared with
    by distance (see :meth:`docularity.scoring.noted.NotedText.variants`). The
    first is the text itself."""
    noted: NotedText | None = None
    """Ground-truth cells only: the text with the footnote references it holds."""

    def positions(self) -> Iterator[tuple[int, int]]:
        for row in range(self.row, self.row + self.rowspan):
            for col in range(self.col, self.col + self.colspan):
                yield row, col

    @property
    def anchor(self) -> tuple[int, int]:
        return self.row, self.col

    @property
    def merged(self) -> bool:
        return self.rowspan > 1 or self.colspan > 1

    @property
    def accepted(self) -> tuple[tuple[str, ...], ...]:
        """The token sequences an output cell is compared with by distance."""
        return self.variants or (self.text.tokens,)

    @cached_property
    def target(self) -> NotedText:
        """The text an output cell must spell to be this cell (every reading of it)."""
        return self.noted if self.noted is not None else NotedText.plain(self.text.tokens)

    @property
    def references(self) -> bool:
        """True if the cell holds a footnote reference."""
        return self.noted is not None and self.noted.n_references > 0


@dataclass(frozen=True)
class Grid:
    """A table in canonical form: ``n_rows`` x ``n_cols`` positions, each covered by one cell."""

    n_rows: int
    n_cols: int
    cells: tuple[GridCell, ...]
    """Row by row, left to right, by anchor. Empty cells are included."""

    @property
    def blank(self) -> bool:
        """True if the table holds no text at all (and so has no rows or columns)."""
        return not self.cells

    def anchors(self) -> dict[tuple[int, int], GridCell]:
        return dict(self._anchors)

    def covering(self) -> dict[tuple[int, int], GridCell]:
        """Grid position -> the cell that occupies it."""
        return dict(self._covering)

    @cached_property
    def _anchors(self) -> Mapping[tuple[int, int], GridCell]:
        return {cell.anchor: cell for cell in self.cells}

    @cached_property
    def _covering(self) -> Mapping[tuple[int, int], GridCell]:
        return {position: cell for cell in self.cells for position in cell.positions()}

    def owner(self, row: int, col: int) -> GridCell:
        """The cell that occupies a position."""
        return self._covering[row, col]

    def rows(self) -> list[list[GridCell]]:
        """The cells anchored in each row, left to right. A row may have none."""
        rows: list[list[GridCell]] = [[] for _ in range(self.n_rows)]
        for cell in self.cells:
            rows[cell.row].append(cell)
        return rows

    @cached_property
    def row_kinds(self) -> tuple[LineKind, ...]:
        """The kind of each row (see :class:`LineKind`)."""
        return _kinds(self, rows=True)

    @cached_property
    def col_kinds(self) -> tuple[LineKind, ...]:
        """The kind of each column (see :class:`LineKind`)."""
        return _kinds(self, rows=False)

    def rows_without_own_text(self) -> frozenset[int]:
        """Rows in which no cell with text is anchored."""
        return frozenset(row for row, kind in enumerate(self.row_kinds) if kind != LineKind.HARD)

    def cols_without_own_text(self) -> frozenset[int]:
        """Columns in which no cell with text is anchored."""
        return frozenset(col for col, kind in enumerate(self.col_kinds) if kind != LineKind.HARD)


def _kinds(grid: Grid, *, rows: bool) -> tuple[LineKind, ...]:
    size = grid.n_rows if rows else grid.n_cols
    own: set[int] = set()
    held: set[int] = set()
    for cell in grid.cells:
        if not cell.text.tokens:
            continue
        own.add(cell.row if rows else cell.col)
        start, span = (cell.row, cell.rowspan) if rows else (cell.col, cell.colspan)
        held.update(range(start, start + span))
    return tuple(
        LineKind.HARD if line in own else LineKind.SPANNED if line in held else LineKind.SOFT
        for line in range(size)
    )


@dataclass(frozen=True)
class Layout:
    """A table as it was written, before empty rows and columns are dealt with."""

    n_rows: int
    n_cols: int
    cells: tuple[GridCell, ...]
    """Cells in any order. They never overlap; positions may be left uncovered."""
    overhang: tuple[int, ...] = ()
    """Per cell, how many rows its ``rowspan`` reaches past the end of its row
    group, where it was cut; empty if no span was cut that way."""
    group_ends: tuple[int, ...] = ()
    """The row after the last row of each row group, in order."""

    @cached_property
    def grid(self) -> Grid:
        """The canonical grid: every row and column that holds nothing removed."""
        return canonical(
            self, _renumber(self.n_rows, self.held_rows), _renumber(self.n_cols, self.held_cols)
        )

    @cached_property
    def text_cells(self) -> tuple[GridCell, ...]:
        """The cells that hold any text (a marker included), in the order written."""
        return tuple(cell for cell in self.cells if not cell.text.blank)

    def content(self, *, markers_possible: bool) -> tuple[bool, ...]:
        """For each of :attr:`text_cells`: whether it holds content, every
        marker-shaped element taken for a marker where it can be one."""
        return self._content[markers_possible]

    @cached_property
    def _content(self) -> dict[bool, tuple[bool, ...]]:
        return {
            possible: tuple(
                bool(cell.text.content(markers_possible=possible)) for cell in self.text_cells
            )
            for possible in (False, True)
        }

    @cached_property
    def text_at(self) -> Mapping[tuple[int, int], int]:
        """Anchor -> index into :attr:`text_cells`."""
        return {cell.anchor: index for index, cell in enumerate(self.text_cells)}

    @cached_property
    def text_by_row(self) -> Mapping[int, tuple[int, ...]]:
        """Row -> indexes into :attr:`text_cells` of the cells anchored in it."""
        rows: dict[int, list[int]] = {}
        for index, cell in enumerate(self.text_cells):
            rows.setdefault(cell.row, []).append(index)
        return {row: tuple(indexes) for row, indexes in rows.items()}

    def content_per_line(self, *, markers_possible: bool, rows: bool) -> tuple[int, ...]:
        """How many cells with content are anchored in each row (or column)."""
        return self._per_line[markers_possible, rows]

    @cached_property
    def _per_line(self) -> dict[tuple[bool, bool], tuple[int, ...]]:
        counts: dict[tuple[bool, bool], tuple[int, ...]] = {}
        for possible in (False, True):
            content = self.content(markers_possible=possible)
            per_row = [0] * self.n_rows
            per_col = [0] * self.n_cols
            for index, cell in enumerate(self.text_cells):
                per_row[cell.row] += content[index]
                per_col[cell.col] += content[index]
            counts[possible, True] = tuple(per_row)
            counts[possible, False] = tuple(per_col)
        return counts

    @cached_property
    def held_rows(self) -> frozenset[int]:
        """Rows in which some position holds text or a footnote reference."""
        return self._held(rows=True)

    @cached_property
    def held_cols(self) -> frozenset[int]:
        """Columns in which some position holds text or a footnote reference."""
        return self._held(rows=False)

    def _held(self, *, rows: bool) -> frozenset[int]:
        lines: set[int] = set()
        for cell in self.cells:
            if cell.text.blank and not cell.references:
                continue
            start, span = (cell.row, cell.rowspan) if rows else (cell.col, cell.colspan)
            lines.update(range(start, start + span))
        return frozenset(lines)

    def extended_to(self, limit: int) -> Layout | None:
        """The table as the WHATWG table model forms it: row spans cut at the end of
        their row group reach on, adding rows to the group, but the table grows to
        at most ``limit`` rows. None if that changes nothing."""
        if not any(self.overhang) or limit <= self.n_rows:
            return None
        budget = limit - self.n_rows
        added_before: dict[int, int] = {}
        grown: dict[int, int] = {}
        shift = 0
        start = 0
        for end in self.group_ends:
            reach = max(
                (
                    extra
                    for cell, extra in zip(self.cells, self.overhang, strict=True)
                    if extra and start <= cell.row < end
                ),
                default=0,
            )
            extra_rows = min(reach, budget)
            budget -= extra_rows
            for row in range(start, end):
                added_before[row] = shift
            for index, (cell, extra) in enumerate(zip(self.cells, self.overhang, strict=True)):
                if extra and start <= cell.row < end:
                    grown[index] = min(extra, extra_rows)
            shift += extra_rows
            start = end
        if not shift:
            return None
        cells = tuple(
            GridCell(
                cell.row + added_before.get(cell.row, shift),
                cell.col,
                cell.rowspan + grown.get(index, 0),
                cell.colspan,
                cell.text,
                cell.variants,
                cell.noted,
            )
            for index, cell in enumerate(self.cells)
        )
        return Layout(n_rows=self.n_rows + shift, n_cols=self.n_cols, cells=cells)


def _renumber(size: int, kept: Collection[int]) -> dict[int, int]:
    return {old: new for new, old in enumerate(line for line in range(size) if line in kept)}


def canonical(
    layout: Layout | Grid,
    new_row: Mapping[int, int],
    new_col: Mapping[int, int],
    *,
    dissolve_rows: Collection[int] = (),
    dissolve_cols: Collection[int] = (),
) -> Grid:
    """The grid of the rows and columns that stay, renumbered, with every position covered.

    Cells anchored in a row of ``dissolve_rows`` or a column of ``dissolve_cols``
    (empty lines an output table keeps only as placeholders) are left out, so
    their positions become empty cells of their own: how an empty line was
    divided into cells means nothing.
    """
    if not new_row or not new_col:
        return Grid(n_rows=0, n_cols=0, cells=())
    kept: list[GridCell] = []
    covered: set[tuple[int, int]] = set()
    for cell in layout.cells:
        if cell.row in dissolve_rows or cell.col in dissolve_cols:
            continue
        rows = [new_row[row] for row in range(cell.row, cell.row + cell.rowspan) if row in new_row]
        cols = [new_col[col] for col in range(cell.col, cell.col + cell.colspan) if col in new_col]
        if rows and cols:
            moved = GridCell(
                rows[0], cols[0], len(rows), len(cols), cell.text, cell.variants, cell.noted
            )
            kept.append(moved)
            covered.update(moved.positions())
    n_rows, n_cols = len(new_row), len(new_col)
    kept.extend(
        GridCell(row, col, 1, 1, _BLANK)
        for row in range(n_rows)
        for col in range(n_cols)
        if (row, col) not in covered
    )
    kept.sort(key=lambda cell: cell.anchor)
    return Grid(n_rows=n_rows, n_cols=n_cols, cells=tuple(kept))


# --------------------------------------------------------------------------
# Engine output
# --------------------------------------------------------------------------


_LEADING_INTEGER: Final = re.compile(r"[ \t\n\f\r]*([+-]?)([0-9]+)")


def _span(element: Element, attribute: str, limit: int, *, zero: int) -> int:
    """A span attribute read by HTML's rules for parsing non-negative integers.

    Leading whitespace and one sign are skipped, the digits that follow are the
    number, and whatever comes after them is ignored: ``"2"``, ``" 2"``, ``"+2"``,
    ``"2.5"`` and ``"2px"`` are all 2. A value without digits, or a negative
    one, is an error, for which the table model uses 1. ``zero`` is what a value
    of 0 means; values above ``limit`` are clamped.
    """
    match = _LEADING_INTEGER.match(element.get(attribute, "1"))
    if match is None:
        return 1
    value = int(match.group(2))
    if value == 0:
        return zero
    if match.group(1) == "-":
        return 1
    return min(value, limit)


def _row_groups(table: Element) -> list[list[Element]]:
    """The rows of ``table`` itself (not of tables nested in its cells), by row group.

    Groups come in the order a browser shows them: the first ``thead`` at the
    top, the first ``tfoot`` at the bottom, everything else as written. Rows
    that are direct children of the table form a group with their neighbours.
    """
    header: list[Element] | None = None
    footer: list[Element] | None = None
    groups: list[list[Element]] = []
    loose: list[Element] = []
    for child in table:
        tag = tag_of(child)
        if tag == "tr":
            if not is_invisible(child):
                loose.append(child)
            continue
        if tag not in ("thead", "tbody", "tfoot"):
            continue
        if loose:
            groups.append(loose)
            loose = []
        if is_invisible(child):
            continue
        rows = [row for row in child if tag_of(row) == "tr" and not is_invisible(row)]
        if tag == "thead" and header is None:
            header = rows
        elif tag == "tfoot" and footer is None:
            footer = rows
        else:
            groups.append(rows)
    if loose:
        groups.append(loose)
    return [group for group in (header, *groups, footer) if group]


def output_layout(table: Element) -> Layout:
    """One ``<table>`` element, laid out the way a browser lays it out (spans cut at the
    end of their row group), with what the cut spans would reach recorded."""
    occupied: set[tuple[int, int]] = set()
    cells: list[GridCell] = []
    overhang: list[int] = []
    group_ends: list[int] = []
    n_cols = 0
    first_row = 0
    for group in _row_groups(table):
        group_end = first_row + len(group)
        for row_index, row in enumerate(group, start=first_row):
            col = 0
            for element in row:
                if tag_of(element) not in ("td", "th") or is_invisible(element):
                    continue
                while (row_index, col) in occupied:
                    col += 1
                colspan = _span(element, "colspan", MAX_COLSPAN, zero=1)
                written = _span(element, "rowspan", MAX_ROWSPAN, zero=0)
                rowspan = min(written or MAX_ROWSPAN, group_end - row_index)
                # Cut the span at the first position an earlier cell holds.
                width = 1
                while width < colspan and (row_index, col + width) not in occupied:
                    width += 1
                height = 1
                while height < rowspan and not any(
                    (row_index + height, col + offset) in occupied for offset in range(width)
                ):
                    height += 1
                if len(occupied) + width * height > MAX_GRID_POSITIONS:
                    raise ProjectionError(
                        f"a table covers more than {MAX_GRID_POSITIONS} grid positions"
                    )
                cell = GridCell(row_index, col, height, width, unit_text(element))
                occupied.update(cell.positions())
                cells.append(cell)
                # rowspan="0" means "to the end of the group", never beyond it.
                reaches_past = height == group_end - row_index and written > height
                overhang.append(written - height if reaches_past else 0)
                n_cols = max(n_cols, col + width)
                col += width
        first_row = group_end
        group_ends.append(group_end)
    return Layout(
        n_rows=first_row,
        n_cols=n_cols,
        cells=tuple(cells),
        overhang=tuple(overhang) if any(overhang) else (),
        group_ends=tuple(group_ends) if any(overhang) else (),
    )


def output_layouts(body: Element) -> tuple[Layout, ...]:
    """Every table of an output that holds any text, in document order.

    A table nested in a cell of another table is a table of its own, and its
    text is also part of the cell it stands in. Raises :class:`ProjectionError`
    for tables nested deeper than :data:`MAX_TABLE_NESTING`.
    """
    layouts: list[Layout] = []
    #: (element, number of tables it stands inside)
    stack: list[tuple[Element, int]] = [(body, 0)]
    while stack:
        element, depth = stack.pop()
        if is_invisible(element):
            continue
        if tag_of(element) == "table":
            depth += 1
            if depth > MAX_TABLE_NESTING:
                raise ProjectionError(
                    f"tables nest deeper than {MAX_TABLE_NESTING} levels inside one another"
                )
            layout = output_layout(element)
            if not layout.grid.blank:
                layouts.append(layout)
        stack.extend((child, depth) for child in reversed(shown_children(element)))
    return tuple(layouts)


def reading_tokens(cells: Sequence[GridCell], *, inline: bool) -> list[str]:
    """Every token of ``cells``, with marker-shaped elements all set apart or all kept."""
    if inline:
        return [token for cell in cells for token in cell.text.inline_tokens]
    return [token for cell in cells for token in cell.text.tokens]
