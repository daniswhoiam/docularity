"""A document's tables as GriTS reads them (S1.5 WP4, layer 2; ADR 0040).

The engine (:mod:`docularity.scoring.grits`) compares two grids. This module says which
grids, for a document and an output: how a table becomes a grid (S15-Q5 (b)), which tables
are compared with which (S15-Q6 (a)), and what a table without a partner scores. Both
``grits_con`` and ``grits_top`` read tables here and nowhere else.

A table as a grid
-----------------
* **Reference:** the ground truth's rows, cells and spans, as the tree lays them out
  (:meth:`docularity.corpus.tree.Table.grid`).
* **Output:** each table of the parsed output, a pipe table or an HTML table alike, laid out
  as slice 1 lays it out (:func:`docularity.scoring.grid.output_layout`), which is how a
  browser draws it: a cell takes the first free column of its row, a row span reserves its
  columns in the rows below, row groups come header first and footer last, and a span is cut
  at the end of its row group and where it would run into a position an earlier cell holds.
* **Nothing is dropped or made canonical.** Empty rows and columns stay, and there is no
  policy tolerance: a merged cell written without spans, or a blank header row, is a
  difference here. Header cells are cells like any other.
* **A position no cell covers** (a row written short) is an empty cell without spans: ``""``
  in the content grid and (0, 0, 1, 1) in the topology grid. The official code's own data
  has no such position, and that code fails on one; this reading is docularity's.
* **A cell's text** is normalized as policy section 5 says, up to and including the
  collapsing of whitespace (:func:`docularity.scoring.normalize.normalize_text`). Formatting
  is dropped, and a line break or a block boundary inside a cell is a space (policy 4). In
  the reference, a footnote reference adds nothing, as the ground truth holds no text for
  it. In an output, every visible character counts, a typed list label included, with one
  exception (S15-Q14): in a document whose ground truth has footnotes, a marker-shaped
  element is free, as in slice 1 (Q80). An output cell then carries the readings of its text
  with such elements kept or set apart (:func:`docularity.scoring.cell_readings.
  cell_readings`, shared with ``teds``), and the text similarity of a pair of positions is
  the highest over the output cell's readings: the reading closest to the reference cell
  wins. With one reading, which is every cell's case where markers are not free, that is
  exactly the official similarity.

A document
----------
* **The tables** are those of the table views: every reference table that holds text
  (:attr:`docularity.scoring.reference.TableReference.tables`) and every output table that
  holds text, nested tables included (:attr:`docularity.scoring.candidate.Candidate.tables`),
  each in document order.
* **The pairing** is slice 1's, computed by :func:`docularity.scoring.tables.compare_tables`
  and not again here (:attr:`docularity.scoring.tables.Alignment.partners`).
* **Every reference table is one sample.** With a partner it scores GriTS of the two grids.
  Without one it scores GriTS against an empty grid, which is what the official code gives
  an empty prediction: F 0, precision 1 (there are no output positions), recall 0.
* **An output table without a partner is not a sample.** It is counted, unless its cells
  hold nothing but marker-shaped elements in a document whose ground truth has footnotes:
  with markers free such a table holds no text, and slice 1 does not count it either (the
  expression ``teds`` and ``teds_policy`` count with).

The limit on a pair (S15-Q15 (a))
---------------------------------
GriTS takes time in proportion to the product of the two grids' positions (ADR 0040,
"Limits"). A pair whose product is past the published pair limit
(:data:`docularity.adapters.limits.MAX_TABLE_NODE_PAIRS`, the limit ``teds_policy`` has) is
not compared: the output is beyond a published limit, and its attempt is ``unscorable``. The
limit applies to a pair that differs. A pair of the same shape whose similarity is 1 at every
position scores 1 on every value at any size, which is what comparing it gives, so the
reference rendering of a long table stays scorable. A pair within the limit is compared as
before, whatever it holds.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import Final

from docularity.adapters.limits import MAX_TABLE_NODE_PAIRS
from docularity.corpus.tree import DocTree, Table, TableCell, cell_blocks, inline_text
from docularity.corpus.tree import iter_inline_runs as tree_runs
from docularity.scoring.cell_readings import cell_readings
from docularity.scoring.grid import Layout
from docularity.scoring.grits import (
    Box,
    GritsResult,
    box_similarity,
    grits,
    grits_top,
    relative_box,
    text_similarity,
)
from docularity.scoring.html_dom import ProjectionError
from docularity.scoring.normalize import normalize_text
from docularity.scoring.reference import TableReference, written_tables
from docularity.scoring.tables import compare_tables

_UNIT: Final[Box] = (0, 0, 1, 1)

#: The readings of an output cell's text, the one that keeps everything first.
type Readings = tuple[str, ...]


def _spread[T](
    n_rows: int, n_cols: int, cells: Iterable[tuple[int, int, int, int, T]], empty: T
) -> tuple[tuple[tuple[T, ...], ...], tuple[tuple[Box, ...], ...]]:
    """The value of each of ``n_rows`` x ``n_cols`` positions and its cell's relative box,
    from cells (row, column, rowspan, colspan, value) that do not overlap; a position no cell
    covers holds ``empty`` and is a cell without spans."""
    values = [[empty] * n_cols for _ in range(n_rows)]
    topology: list[list[Box]] = [[_UNIT] * n_cols for _ in range(n_rows)]
    for top, left, rowspan, colspan, value in cells:
        for row in range(top, top + rowspan):
            for col in range(left, left + colspan):
                values[row][col] = value
                topology[row][col] = relative_box(
                    row, col, top=top, left=left, rowspan=rowspan, colspan=colspan
                )
    return tuple(tuple(row) for row in values), tuple(tuple(row) for row in topology)


@dataclass(frozen=True)
class SpanCell:
    """A cell at its anchor, with its spans and its text."""

    row: int
    col: int
    rowspan: int
    colspan: int
    text: str


@dataclass(frozen=True)
class TableGrids:
    """A reference table as the two grids GriTS compares."""

    content: tuple[tuple[str, ...], ...]
    """The text of the cell covering each position."""
    topology: tuple[tuple[Box, ...], ...]
    """The box of the cell covering each position, relative to the position."""

    @classmethod
    def of(cls, n_rows: int, n_cols: int, cells: Iterable[SpanCell]) -> TableGrids:
        """The grids of ``n_rows`` x ``n_cols`` positions covered by ``cells``, which do not
        overlap; a position no cell covers is an empty cell without spans."""
        content, topology = _spread(
            n_rows,
            n_cols,
            ((cell.row, cell.col, cell.rowspan, cell.colspan, cell.text) for cell in cells),
            "",
        )
        return cls(content=content, topology=topology)


@dataclass(frozen=True)
class OutputGrids:
    """An output table as the two grids GriTS compares."""

    readings: tuple[tuple[Readings, ...], ...]
    """The readings of the cell covering each position (:func:`docularity.scoring.
    cell_readings.cell_readings`), the one that keeps everything first."""
    topology: tuple[tuple[Box, ...], ...]
    """The box of the cell covering each position, relative to the position."""

    @property
    def content(self) -> tuple[tuple[str, ...], ...]:
        """The text of the cell covering each position, everything kept."""
        return tuple(tuple(readings[0] for readings in row) for row in self.readings)


#: The grids of an output table that is not there.
EMPTY: Final = OutputGrids(readings=(), topology=())


# --------------------------------------------------------------------------- reference


def reference_cell_text(cell: TableCell) -> str:
    """A ground-truth cell's text: its paragraphs and list items joined by spaces, then
    normalized. Formatting and footnote references add nothing."""
    return normalize_text(" ".join(inline_text(run) for run in tree_runs(cell_blocks(cell))))


def reference_grids(table: Table) -> TableGrids:
    """A ground-truth table, every row and column of it."""
    layout = table.grid()
    return TableGrids.of(
        layout.n_rows,
        layout.n_cols,
        (
            SpanCell(
                placed.row,
                placed.col,
                placed.cell.rowspan,
                placed.cell.colspan,
                reference_cell_text(placed.cell),
            )
            for placed in layout.cells
        ),
    )


def reference_table_grids(tree: DocTree) -> tuple[TableGrids, ...]:
    """The grids of every ground-truth table that holds text, in document order: one per
    table of the table view (:attr:`docularity.scoring.reference.TableReference.written`)."""
    return written_grids(written_tables(tree))


def written_grids(written: Sequence[Table]) -> tuple[TableGrids, ...]:
    """The grids of ground-truth tables as written."""
    return tuple(reference_grids(table) for table in written)


# --------------------------------------------------------------------------- output


def output_grids(layout: Layout, *, markers_possible: bool) -> OutputGrids:
    """An output table of the table view as slice 1 laid it out, every row and column of it,
    each cell with the readings of its text. With ``markers_possible`` (the ground truth has
    footnotes) a marker-shaped element is free; without it every cell has one reading, its
    whole visible text."""
    readings, topology = _spread(
        layout.n_rows,
        layout.n_cols,
        (
            (
                cell.row,
                cell.col,
                cell.rowspan,
                cell.colspan,
                cell_readings(cell.text, markers_possible=markers_possible),
            )
            for cell in layout.cells
        ),
        ("",),
    )
    return OutputGrids(readings=readings, topology=topology)


# --------------------------------------------------------------------------- a document


@dataclass(frozen=True)
class TableScores:
    """One GriTS metric on one document."""

    f: tuple[float, ...]
    """Per reference table, in the reference's order."""
    precision: tuple[float, ...]
    recall: tuple[float, ...]
    upper_bound: tuple[float, ...]
    """The F of the upper bound (see :class:`docularity.scoring.grits.GritsResult`)."""
    unpaired_output: int
    """Output tables without a partner: counted, not scored."""


type Measure = Callable[[TableGrids, OutputGrids], GritsResult]
"""GriTS of one pair of tables: :func:`content_grits` or :func:`topology_grits`."""

type Same = Callable[[TableGrids, OutputGrids], bool]
"""Whether a pair is the same for a measure: :func:`same_content` or :func:`same_topology`."""

#: What every measure gives a pair that is the same at every position.
SAME: Final = GritsResult(f=1.0, precision=1.0, recall=1.0, upper_bound=1.0)


def closest_reading_similarity(reference: str, readings: Readings) -> float:
    """The text similarity of a reference cell and an output cell: the highest over the
    output cell's readings. With one reading it is exactly
    :func:`docularity.scoring.grits.text_similarity`, the official similarity."""
    return max(text_similarity(reference, reading) for reading in readings)


def content_grits(reference: TableGrids, output: OutputGrids) -> GritsResult:
    """GriTS-Con of two tables."""
    return grits(reference.content, output.readings, closest_reading_similarity)


def topology_grits(reference: TableGrids, output: OutputGrids) -> GritsResult:
    """GriTS-Top of two tables."""
    return grits_top(reference.topology, output.topology)


def _alike[R, O](
    reference: Sequence[Sequence[R]],
    output: Sequence[Sequence[O]],
    similarity: Callable[[R, O], float],
) -> bool:
    """True if both grids have the same shape and the similarity is 1 at every position.

    Pairing every row and every column with itself then reaches the highest sum any
    alignment can, one per position, so every value of GriTS is 1 (:data:`SAME`)."""
    return len(reference) == len(output) and all(
        len(ours) == len(theirs)
        and all(similarity(one, other) == 1.0 for one, other in zip(ours, theirs, strict=True))
        for ours, theirs in zip(reference, output, strict=True)
    )


def same_content(reference: TableGrids, output: OutputGrids) -> bool:
    """The pair is the same for GriTS-Con. The similarity asked at each position is the
    measure's own, so no pair counts as the same that comparing would score below 1."""
    return _alike(reference.content, output.readings, closest_reading_similarity)


def same_topology(reference: TableGrids, output: OutputGrids) -> bool:
    """The pair is the same for GriTS-Top."""
    return _alike(reference.topology, output.topology, box_similarity)


def _positions[T](grid: Sequence[Sequence[T]]) -> int:
    return len(grid) * (len(grid[0]) if grid else 0)


def _measured(
    reference: TableGrids, output: OutputGrids, measure: Measure, same: Same
) -> GritsResult:
    """``measure`` of one pair, within the published pair limit (see "The limit on a pair")."""
    n_reference, n_output = _positions(reference.topology), _positions(output.topology)
    if n_reference * n_output > MAX_TABLE_NODE_PAIRS:
        if same(reference, output):
            return SAME
        raise ProjectionError(
            f"a pair of tables is too large to compare ({n_reference} and {n_output} positions)"
        )
    return measure(reference, output)


def score_tables(
    reference: TableReference,
    reference_grids: Sequence[TableGrids],
    layouts: Sequence[Layout],
    measure: Measure,
    same: Same,
) -> TableScores:
    """Score a document's tables (see "A document" above).

    ``reference_grids`` are :func:`reference_table_grids` of the tree ``reference`` was built
    from, one per reference table; ``layouts`` are the output's table view
    (:attr:`docularity.scoring.candidate.Candidate.tables`). ``measure`` is
    :func:`content_grits` with :func:`same_content`, or :func:`topology_grits` with
    :func:`same_topology`.
    """
    if len(reference_grids) != len(reference.tables):
        raise ValueError("one reading per reference table is needed")
    markers_possible = reference.n_footnotes > 0
    alignment = compare_tables(reference.tables, layouts, markers_possible=markers_possible)
    partners = alignment.partners
    results = [
        _measured(
            grids,
            EMPTY
            if partner is None
            else output_grids(layouts[partner], markers_possible=markers_possible),
            measure,
            same,
        )
        for grids, partner in zip(reference_grids, partners, strict=True)
    ]
    # Content as slice 1 reads it where nothing is compared: every marker-shaped element
    # taken for a marker where it can be one (the expression teds and teds_policy count with).
    unpaired = sum(
        1
        for grid in alignment.extra
        if any(cell.text.content(markers_possible=markers_possible) for cell in grid.cells)
    )
    return TableScores(
        f=tuple(result.f for result in results),
        precision=tuple(result.precision for result in results),
        recall=tuple(result.recall for result in results),
        upper_bound=tuple(result.upper_bound for result in results),
        unpaired_output=unpaired,
    )
