"""A table read the way the official GriTS code reads it, for its reference values (tests only).

WP1 of slice S1.5 runs the official implementation (github.com/microsoft/table-transformer at
16d124f616109746b7785f03085100f1f6247575) in a container and commits table pairs, written as
HTML strings, with the GriTS values it gives. This module turns such a string into the two
grids docularity's engine (:mod:`docularity.scoring.grits`) compares, built as the official
``src/grits.py`` builds them in ``html_to_cells``, ``cells_to_grid`` and
``cells_to_relspan_grid`` (read on 2026-12-05 under ADR 0037; nothing copied), so that the
engine can be run on those pairs unchanged and its values compared with the official ones.

The reading, as the official code has it:

* The string is parsed as XML: strict, nothing repaired.
* Elements are visited in document order. Every ``tr`` advances the row index, wherever it
  stands (inside ``thead``, ``tbody`` or a nested table alike).
* ``td`` and ``th`` are both cells. ``rowspan`` and ``colspan`` are read as integers, 1 where
  absent. A cell occupies its rows from the current one down, and the first column of the
  current row that no earlier cell occupies, then as many columns as it spans. It is not cut
  where it runs into an occupied position.
* A cell's text is the element's text fragments (``itertext``) joined with one space: nothing
  stripped, nothing normalized. The text of a nested table is part of it, and the nested
  table's cells are cells too.
* The grid is as tall and as wide as the cells reach. A later cell overwrites an earlier one
  at a position both cover.
* A position no cell covers has no value in the official grids, and the official code fails
  on such a table; the loader refuses it.

This is the reading of the official reference values only. Docularity's own reading of a
document's tables is :mod:`docularity.scoring.grits_tables`.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass

from docularity.scoring.grits import Box


@dataclass(frozen=True)
class OfficialCell:
    rows: tuple[int, ...]
    cols: tuple[int, ...]
    text: str


def _span(element: ET.Element, name: str) -> int:
    value = int(element.attrib.get(name, "1"))
    if value < 1:
        raise ValueError(f"a {name} of {value} gives a cell no positions")
    return value


def official_cells(html: str) -> list[OfficialCell]:
    """The cells of a table, in document order, with the rows and columns each occupies."""
    try:
        root = ET.fromstring(html)
    except ET.ParseError as error:
        raise ValueError(f"the table is not strict XML: {error}") from error
    occupied: dict[int, set[int]] = {}
    cells: list[OfficialCell] = []
    row = -1
    for element in root.iter():
        if element.tag == "tr":
            row += 1
        if element.tag not in ("td", "th"):
            continue
        if row < 0:
            raise ValueError("a cell stands before the first row")
        taken = occupied.get(row, set())
        col = 0
        while col in taken:
            col += 1
        rows = tuple(range(row, row + _span(element, "rowspan")))
        cols = tuple(range(col, col + _span(element, "colspan")))
        for covered in rows:
            occupied.setdefault(covered, set()).update(cols)
        cells.append(OfficialCell(rows=rows, cols=cols, text=" ".join(element.itertext())))
    return cells


def official_grids(html: str) -> tuple[list[list[str]], list[list[Box]]]:
    """The content grid and the topology grid of a table, as the official code builds them."""
    cells = official_cells(html)
    if not cells:
        return [[]], [[]]
    n_rows = max(max(cell.rows) for cell in cells) + 1
    n_cols = max(max(cell.cols) for cell in cells) + 1
    content: list[list[str | None]] = [[None] * n_cols for _ in range(n_rows)]
    topology: list[list[Box | None]] = [[None] * n_cols for _ in range(n_rows)]
    for cell in cells:
        top, bottom = min(cell.rows), max(cell.rows) + 1
        left, right = min(cell.cols), max(cell.cols) + 1
        for row in cell.rows:
            for col in cell.cols:
                content[row][col] = cell.text
                topology[row][col] = (left - col, top - row, right - col, bottom - row)
    uncovered = [
        (row, col) for row in range(n_rows) for col in range(n_cols) if content[row][col] is None
    ]
    if uncovered:
        raise ValueError(f"no cell covers the positions {uncovered}")
    return (
        [[text for text in row if text is not None] for row in content],
        [[box for box in row if box is not None] for row in topology],
    )
