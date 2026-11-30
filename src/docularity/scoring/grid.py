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
* **Blank rows and columns are not part of the grid,** on either side. A row or
  column in which no position holds any text shows no content (policy section
  1), and a pipe table cannot be written without a header row, so a table
  without one comes with a blank row that means nothing. A position covered by
  a span holds its anchor's text for this purpose. (Decided by the maintainer
  on 2026-11-30.)
* **Every position belongs to exactly one cell.** A position no cell covers is
  an empty cell: a row that is shorter than the others shows the same thing as
  one padded with empty cells.

One exception keeps the two rules above from contradicting policy 4.1. A
ground-truth row can hold text only through spans that come down from cells
above it (and a column only through spans from its left). Written anchor-only,
such a row is blank in the output although it is a row of the document; written
with spans or duplicated values, it is not. All three must score the same. So
an output table has more than one canonical form when it is compared with such
a ground-truth table (:meth:`Layout.fits`): a blank row or column that would
land where the ground truth has a row or column without text of its own may be
kept or removed. The comparison uses the form that agrees best
(:mod:`docularity.scoring.tables`). Every other blank row and column is removed.

Output tables are laid out the way the HTML table model lays them out: a cell
goes to the first free column of its row; ``rowspan`` and ``colspan`` extend it
down and to the right; a span never leaves its row group (``thead``, ``tbody``,
``tfoot``); ``rowspan="0"`` reaches the end of the row group. Row groups come in
the order a browser shows them, the header group first and the footer group
last. Where the model lets two cells overlap, the earlier cell keeps the
position and the later one is cut short.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Iterator, Sequence
from dataclasses import dataclass
from functools import cached_property
from typing import Final
from xml.etree.ElementTree import Element

from docularity.scoring.html_dom import ProjectionError, is_invisible, shown_children, tag_of
from docularity.scoring.pieces import UnitText, unit_text

#: Bump when a grid would differ for any table.
TABLE_PROJECTION_VERSION: Final = "2"

#: The HTML table model caps ``colspan`` at 1000 and ``rowspan`` at 65534.
MAX_COLSPAN: Final = 1000
MAX_ROWSPAN: Final = 65534

#: The largest table the scorers lay out. A table of a few hundred rows has a few
#: thousand positions; spans can declare millions in a few bytes.
MAX_GRID_POSITIONS: Final = 200_000

#: How deep tables may stand inside the cells of other tables. The text of a
#: nested table is also text of every cell around it, so each level reads it again.
MAX_TABLE_NESTING: Final = 8

#: The most canonical forms of one output table that are tried against one
#: ground-truth table (see :meth:`Layout.fits`).
MAX_FITS: Final = 16

_BLANK: Final = UnitText.plain(())


@dataclass(frozen=True)
class GridCell:
    """A cell at its anchor (top-left) position."""

    row: int
    col: int
    rowspan: int
    colspan: int
    text: UnitText
    variants: tuple[tuple[str, ...], ...] = ()
    """Ground-truth cells only: every token sequence that is this cell's text.
    The first is the text itself; others arise where the cell holds a footnote
    reference, whose text may be placed inline (policy section 2)."""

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
        """The token sequences an output cell may hold to be this ground-truth cell."""
        return self.variants or (self.text.tokens,)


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
        return {cell.anchor: cell for cell in self.cells}

    def covering(self) -> dict[tuple[int, int], GridCell]:
        """Grid position -> the cell that occupies it."""
        return {position: cell for cell in self.cells for position in cell.positions()}

    def rows(self) -> list[list[GridCell]]:
        """The cells anchored in each row, left to right. A row may have none."""
        rows: list[list[GridCell]] = [[] for _ in range(self.n_rows)]
        for cell in self.cells:
            rows[cell.row].append(cell)
        return rows

    def rows_without_own_text(self) -> frozenset[int]:
        """Rows in which no cell with text is anchored: their text comes down from above."""
        return frozenset(range(self.n_rows)) - {cell.row for cell in self.cells if cell.text.tokens}

    def cols_without_own_text(self) -> frozenset[int]:
        """Columns in which no cell with text is anchored: their text comes from the left."""
        return frozenset(range(self.n_cols)) - {cell.col for cell in self.cells if cell.text.tokens}


@dataclass(frozen=True)
class Layout:
    """A table as it was written, before blank rows and columns are dealt with."""

    n_rows: int
    n_cols: int
    cells: tuple[GridCell, ...]
    """Cells in any order. They never overlap; positions may be left uncovered."""

    @cached_property
    def grid(self) -> Grid:
        """The canonical grid: every blank row and column removed."""
        rows = _renumberings(self.n_rows, self._rows_with_text, ())[0]
        cols = _renumberings(self.n_cols, self._cols_with_text, ())[0]
        return _canonical(self, dict(rows), dict(cols))

    @cached_property
    def _rows_with_text(self) -> frozenset[int]:
        return frozenset(
            row
            for cell in self.cells
            if not cell.text.blank
            for row in range(cell.row, cell.row + cell.rowspan)
        )

    @cached_property
    def _cols_with_text(self) -> frozenset[int]:
        return frozenset(
            col
            for cell in self.cells
            if not cell.text.blank
            for col in range(cell.col, cell.col + cell.colspan)
        )

    def fits(self, reference: Grid) -> tuple[Grid, ...]:
        """The canonical forms this table can take in a comparison with ``reference``.

        The first is :attr:`grid`. The others keep one or more blank rows or
        columns that would land where ``reference`` has a row or column without
        text of its own (see the module docstring). If that gives more than
        :data:`MAX_FITS` forms, only two choices are tried in each direction:
        keep none, and keep every one that can be kept, deciding from the top.
        """
        if self.grid.blank:
            return (self.grid,)
        rows = _renumberings(self.n_rows, self._rows_with_text, reference.rows_without_own_text())
        cols = _renumberings(self.n_cols, self._cols_with_text, reference.cols_without_own_text())
        if len(rows) * len(cols) > MAX_FITS:
            rows = tuple(dict.fromkeys((rows[0], rows[-1])))
            cols = tuple(dict.fromkeys((cols[0], cols[-1])))
        grids = [self.grid]
        for row_index, row_map in enumerate(rows):
            for col_index, col_map in enumerate(cols):
                if row_index or col_index:
                    grids.append(_canonical(self, dict(row_map), dict(col_map)))
        return tuple(grids)


def _canonical(layout: Layout, new_row: dict[int, int], new_col: dict[int, int]) -> Grid:
    """The grid of the rows and columns that stay, renumbered, with every position covered."""
    if not new_row or not new_col:
        return Grid(n_rows=0, n_cols=0, cells=())
    kept: list[GridCell] = []
    covered: set[tuple[int, int]] = set()
    for cell in layout.cells:
        rows = [new_row[row] for row in range(cell.row, cell.row + cell.rowspan) if row in new_row]
        cols = [new_col[col] for col in range(cell.col, cell.col + cell.colspan) if col in new_col]
        if rows and cols:
            moved = GridCell(rows[0], cols[0], len(rows), len(cols), cell.text, cell.variants)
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


type _Renumbering = tuple[tuple[int, int], ...]


def _renumberings(
    size: int, with_text: Collection[int], soft: Collection[int]
) -> tuple[_Renumbering, ...]:
    """The ways of choosing which rows (or columns) stay, as ``(old index, new index)`` pairs.

    One with text always stays. A blank one may stay only if it lands on an
    index in ``soft``. The first result keeps no blank one. The last keeps
    every blank one it can, deciding from the top. If there are more than
    :data:`MAX_FITS` ways, only those two are returned.
    """
    greedy: list[tuple[int, int]] = []
    for index in range(size):
        if index in with_text or len(greedy) in soft:
            greedy.append((index, len(greedy)))
    keep_all = tuple(greedy)

    found: list[_Renumbering] = []
    #: (next old index, pairs so far), explored depth first, "remove" before "keep".
    stack: list[tuple[int, list[tuple[int, int]]]] = [(0, [])]
    while stack:
        index, pairs = stack.pop()
        while index < size:
            if index in with_text:
                pairs.append((index, len(pairs)))
            elif len(pairs) in soft:
                if len(stack) + len(found) > MAX_FITS:
                    return (found[0], keep_all) if found else _only_two(size, with_text, keep_all)
                stack.append((index + 1, [*pairs, (index, len(pairs))]))
            index += 1
        found.append(tuple(pairs))
    ordered = [way for way in found if way != keep_all]
    return (*ordered, keep_all) if keep_all in found else tuple(ordered)


def _only_two(
    size: int, with_text: Collection[int], keep_all: _Renumbering
) -> tuple[_Renumbering, ...]:
    keep_none = tuple(
        (index, new) for new, index in enumerate(i for i in range(size) if i in with_text)
    )
    return tuple(dict.fromkeys((keep_none, keep_all)))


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
    """One ``<table>`` element, laid out the way the HTML table model lays it out."""
    occupied: set[tuple[int, int]] = set()
    cells: list[GridCell] = []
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
                rowspan = min(
                    _span(element, "rowspan", MAX_ROWSPAN, zero=MAX_ROWSPAN),
                    group_end - row_index,
                )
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
                n_cols = max(n_cols, col + width)
                col += width
        first_row = group_end
    return Layout(n_rows=first_row, n_cols=n_cols, cells=tuple(cells))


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
