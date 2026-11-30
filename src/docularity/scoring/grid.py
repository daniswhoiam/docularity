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
with spans or duplicated values, it is not. All three must score the same, so
when an output table is fitted to a ground-truth table
(:meth:`Layout.fitted_to`), a blank row or column is kept where the ground
truth has such a row or column and removed everywhere else.

Output tables are laid out the way the HTML table model lays them out: a cell
goes to the first free column of its row; ``rowspan`` and ``colspan`` extend it
down and to the right; a span never leaves its row group (``thead``, ``tbody``,
``tfoot``); ``rowspan="0"`` reaches the end of the row group. Row groups come in
the order a browser shows them, the header group first and the footer group
last. Where the model lets two cells overlap, the earlier cell keeps the
position and the later one is cut short.
"""

from __future__ import annotations

from collections.abc import Collection, Iterator, Sequence
from dataclasses import dataclass
from functools import cached_property
from typing import Final
from xml.etree.ElementTree import Element

from docularity.scoring.html_dom import ProjectionError, is_invisible, tag_of
from docularity.scoring.pieces import UnitText, unit_text

#: Bump when a grid would differ for any table.
TABLE_PROJECTION_VERSION: Final = "1"

#: The HTML table model caps ``colspan`` at 1000 and ``rowspan`` at 65534.
MAX_COLSPAN: Final = 1000
MAX_ROWSPAN: Final = 65534

#: The largest table the scorers lay out. A table of a few hundred rows has a few
#: thousand positions; spans can declare millions in a few bytes.
MAX_GRID_POSITIONS: Final = 200_000

_BLANK: Final = UnitText.plain(())


@dataclass(frozen=True)
class GridCell:
    """A cell at its anchor (top-left) position."""

    row: int
    col: int
    rowspan: int
    colspan: int
    text: UnitText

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
        return _canonical(self, frozenset(), frozenset())

    def fitted_to(self, reference: Grid) -> Grid:
        """The canonical grid for a comparison with ``reference``.

        A blank row stays where ``reference`` has a row without text of its own
        at the same index, and likewise for columns (see the module docstring).
        """
        rows = reference.rows_without_own_text()
        cols = reference.cols_without_own_text()
        if not rows and not cols:
            return self.grid
        return _canonical(self, rows, cols)


def _canonical(layout: Layout, soft_rows: Collection[int], soft_cols: Collection[int]) -> Grid:
    rows_with_text: set[int] = set()
    cols_with_text: set[int] = set()
    for cell in layout.cells:
        if cell.text.blank:
            continue
        rows_with_text.update(range(cell.row, cell.row + cell.rowspan))
        cols_with_text.update(range(cell.col, cell.col + cell.colspan))
    if not rows_with_text:
        return Grid(n_rows=0, n_cols=0, cells=())
    new_row = _renumbering(layout.n_rows, rows_with_text, soft_rows)
    new_col = _renumbering(layout.n_cols, cols_with_text, soft_cols)

    kept: list[GridCell] = []
    covered: set[tuple[int, int]] = set()
    for cell in layout.cells:
        rows = [new_row[row] for row in range(cell.row, cell.row + cell.rowspan) if row in new_row]
        cols = [new_col[col] for col in range(cell.col, cell.col + cell.colspan) if col in new_col]
        if rows and cols:
            moved = GridCell(rows[0], cols[0], len(rows), len(cols), cell.text)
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


def _renumbering(size: int, with_text: set[int], soft: Collection[int]) -> dict[int, int]:
    """Old index -> new index of the rows (or columns) that stay.

    One with text stays. A blank one stays only if it would land on an index
    listed in ``soft``.
    """
    mapping: dict[int, int] = {}
    for index in range(size):
        if index in with_text or len(mapping) in soft:
            mapping[index] = len(mapping)
    return mapping


# --------------------------------------------------------------------------
# Engine output
# --------------------------------------------------------------------------


def _span(element: Element, attribute: str, limit: int, *, zero: int) -> int:
    """A span attribute the way HTML reads it: a non-negative integer, else 1."""
    raw = element.get(attribute, "1").strip()
    if not raw.isascii() or not raw.isdigit():
        return 1
    value = int(raw)
    if value == 0:
        return zero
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
    text is also part of the cell it stands in.
    """
    layouts: list[Layout] = []
    stack: list[Element] = [body]
    while stack:
        element = stack.pop()
        if is_invisible(element):
            continue
        if tag_of(element) == "table":
            layout = output_layout(element)
            if not layout.grid.blank:
                layouts.append(layout)
        stack.extend(reversed(element))
    return tuple(layouts)


def reading_tokens(cells: Sequence[GridCell], *, inline: bool) -> list[str]:
    """Every token of ``cells``, with marker-shaped elements all set apart or all kept."""
    if inline:
        return [token for cell in cells for token in cell.text.inline_tokens]
    return [token for cell in cells for token in cell.text.tokens]
