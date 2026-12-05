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
  an output, every visible character counts: a marker-shaped element and a typed list label
  are text like any other. In the reference, a footnote reference adds nothing, as the
  ground truth holds no text for it.

A document
----------
* **The tables** are those of the table views: every reference table that holds text
  (:attr:`docularity.scoring.reference.TableReference.tables`) and every output table that
  holds text, nested tables included (:attr:`docularity.scoring.candidate.Candidate.tables`),
  each in document order.
* **The pairing** is slice 1's, computed by :func:`docularity.scoring.tables.compare_tables`
  and not again here; :func:`table_partners` only reads off which output table each pair
  was made with.
* **Every reference table is one sample.** With a partner it scores GriTS of the two grids.
  Without one it scores GriTS against an empty grid, which is what the official code gives
  an empty prediction: F 0, precision 1 (there are no output positions), recall 0.
* **An output table without a partner is not a sample.** It is counted.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import Final
from xml.etree.ElementTree import Element

from docularity.corpus.tree import DocTree, Table, TableCell, cell_blocks, inline_text
from docularity.corpus.tree import iter_inline_runs as tree_runs
from docularity.scoring.grid import (
    Grid,
    Layout,
    _row_groups,  # pyright: ignore[reportPrivateUsage]
    output_layout,
)
from docularity.scoring.grits import Box, GritsResult, grits_con, grits_top, relative_box
from docularity.scoring.html_dom import extract_segments, is_invisible, shown_children, tag_of
from docularity.scoring.normalize import normalize_text
from docularity.scoring.reference import TableReference, run_tokens
from docularity.scoring.tables import Alignment, compare_tables, fit

_UNIT: Final[Box] = (0, 0, 1, 1)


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
    """A table as the two grids GriTS compares."""

    content: tuple[tuple[str, ...], ...]
    """The text of the cell covering each position."""
    topology: tuple[tuple[Box, ...], ...]
    """The box of the cell covering each position, relative to the position."""

    @classmethod
    def of(cls, n_rows: int, n_cols: int, cells: Iterable[SpanCell]) -> TableGrids:
        """The grids of ``n_rows`` x ``n_cols`` positions covered by ``cells``, which do not
        overlap; a position no cell covers is an empty cell without spans."""
        content = [[""] * n_cols for _ in range(n_rows)]
        topology: list[list[Box]] = [[_UNIT] * n_cols for _ in range(n_rows)]
        for cell in cells:
            for row in range(cell.row, cell.row + cell.rowspan):
                for col in range(cell.col, cell.col + cell.colspan):
                    content[row][col] = cell.text
                    topology[row][col] = relative_box(
                        row,
                        col,
                        top=cell.row,
                        left=cell.col,
                        rowspan=cell.rowspan,
                        colspan=cell.colspan,
                    )
        return cls(
            content=tuple(tuple(row) for row in content),
            topology=tuple(tuple(row) for row in topology),
        )


#: The grids of a table that is not there.
EMPTY: Final = TableGrids(content=(), topology=())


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


def _holds_text(table: Table) -> bool:
    """True if a cell of the table has a token: the tables of the table view."""
    return any(run_tokens(run) for run in tree_runs((table,)))


def reference_table_grids(tree: DocTree) -> tuple[TableGrids, ...]:
    """The grids of every ground-truth table that holds text, in document order: one per
    table of :func:`docularity.scoring.reference.build_table_reference`."""
    return tuple(
        reference_grids(block)
        for block in tree.blocks
        if isinstance(block, Table) and _holds_text(block)
    )


# --------------------------------------------------------------------------- output


def output_cell_text(element: Element) -> str:
    """An output cell's text: everything a browser shows in it, line breaks and block
    boundaries as spaces, normalized."""
    return normalize_text("".join(segment.text for segment in extract_segments(element)))


def output_grids(table: Element) -> tuple[Layout, TableGrids]:
    """One ``<table>``: slice 1's layout of it, and its grids."""
    layout = output_layout(table)
    # output_layout lays out these elements, in this order, one cell each.
    elements = [
        element
        for group in _row_groups(table)
        for row in group
        for element in row
        if tag_of(element) in ("td", "th") and not is_invisible(element)
    ]
    cells = (
        SpanCell(cell.row, cell.col, cell.rowspan, cell.colspan, output_cell_text(element))
        for cell, element in zip(layout.cells, elements, strict=True)
    )
    return layout, TableGrids.of(layout.n_rows, layout.n_cols, cells)


def output_table_grids(body: Element) -> tuple[TableGrids, ...]:
    """The grids of every output table that holds text, in document order: one per table of
    :func:`docularity.scoring.grid.output_layouts`, which this walks the same way.

    Tables nested deeper than the published limit are not refused here: the projection of
    the output (:func:`docularity.scoring.candidate.project_markdown`) has refused such an
    output before any metric reads it, and :func:`score_tables` refuses readings that do not
    match the table view one for one.
    """
    found: list[TableGrids] = []
    stack: list[Element] = [body]
    while stack:
        element = stack.pop()
        if is_invisible(element):
            continue
        if tag_of(element) == "table":
            layout, grids = output_grids(element)
            if not layout.grid.blank:
                found.append(grids)
        stack.extend(reversed(shown_children(element)))
    return tuple(found)


# --------------------------------------------------------------------------- a document


def _first_matching(candidates: Sequence[Sequence[int]]) -> list[int] | None:
    """One distinct candidate per entry, the earliest in order that exists."""
    chosen: list[int] = []

    def search(index: int) -> bool:
        if index == len(candidates):
            return True
        for option in candidates[index]:
            if option not in chosen:
                chosen.append(option)
                if search(index + 1):
                    return True
                chosen.pop()
        return False

    return chosen if search(0) else None


def table_partners(
    alignment: Alignment,
    reference: Sequence[Grid],
    layouts: Sequence[Layout],
    *,
    markers_possible: bool,
) -> tuple[int | None, ...]:
    """For each reference table, the index in ``layouts`` of the output table slice 1's
    pairing gave it, or None.

    An :class:`~docularity.scoring.tables.Alignment` holds the pairs, not the indexes of
    their tables, so they are read off it. The reference tables without a partner, and the
    output tables without one, are the very objects it lists; the pairs follow the reference
    order. A pair whose output grid is a paired output table's own grid was made with that
    table. Otherwise the pair was made in a form of its own (an empty line kept, a span
    extended), and the output tables whose fitting gives the same pair are its candidates.
    The fitting is deterministic, so the partner is among them; were there several (two
    output tables that fit alike), the earliest consistent choice is taken.
    """
    missing = {id(grid) for grid in alignment.missing}
    extra = {id(grid) for grid in alignment.extra}
    paired_refs = [index for index, grid in enumerate(reference) if id(grid) not in missing]
    paired_outs = [index for index, layout in enumerate(layouts) if id(layout.grid) not in extra]
    if not (len(paired_refs) == len(paired_outs) == len(alignment.pairs)):
        raise ValueError("the alignment was not made for these tables")
    own = {id(layouts[index].grid): index for index in paired_outs}
    known = [own.get(id(pair.output)) for pair in alignment.pairs]
    taken = {index for index in known if index is not None}
    candidates: list[list[int]] = []
    for ref_index, pair, partner in zip(paired_refs, alignment.pairs, known, strict=True):
        if partner is not None:
            candidates.append([partner])
            continue
        candidates.append(
            [
                index
                for index in paired_outs
                if index not in taken
                and fit(reference[ref_index], layouts[index], markers_possible=markers_possible)
                == pair
            ]
        )
    chosen = _first_matching(candidates)
    if chosen is None:
        raise ValueError("the alignment was not made for these tables")
    partners: list[int | None] = [None] * len(reference)
    for ref_index, out_index in zip(paired_refs, chosen, strict=True):
        partners[ref_index] = out_index
    return tuple(partners)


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


type Measure = Callable[[TableGrids, TableGrids], GritsResult]


def content_grits(reference: TableGrids, output: TableGrids) -> GritsResult:
    """GriTS-Con of two tables."""
    return grits_con(reference.content, output.content)


def topology_grits(reference: TableGrids, output: TableGrids) -> GritsResult:
    """GriTS-Top of two tables."""
    return grits_top(reference.topology, output.topology)


def score_tables(
    reference: TableReference,
    reference_grids: Sequence[TableGrids],
    layouts: Sequence[Layout],
    output_grids: Sequence[TableGrids],
    measure: Measure,
) -> TableScores:
    """Score a document's tables (see "A document" above).

    ``reference_grids`` are :func:`reference_table_grids` of the tree ``reference`` was built
    from; ``layouts`` are the output's table view and ``output_grids`` its
    :func:`output_table_grids`, one per layout.
    """
    if len(reference_grids) != len(reference.tables) or len(output_grids) != len(layouts):
        raise ValueError("one reading per table is needed, on either side")
    markers_possible = reference.n_footnotes > 0
    alignment = compare_tables(reference.tables, layouts, markers_possible=markers_possible)
    partners = table_partners(
        alignment, reference.tables, layouts, markers_possible=markers_possible
    )
    # S15-Q15 (open): no size limit of its own. GriTS costs time in proportion to the product
    # of a pair's sizes (ADR 0040, "Limits"); if a limit on that product is published, it is
    # checked here, for each pair, before ``measure`` runs.
    results = [
        measure(grids, EMPTY if partner is None else output_grids[partner])
        for grids, partner in zip(reference_grids, partners, strict=True)
    ]
    return TableScores(
        f=tuple(result.f for result in results),
        precision=tuple(result.precision for result in results),
        recall=tuple(result.recall for result in results),
        upper_bound=tuple(result.upper_bound for result in results),
        unpaired_output=len(alignment.extra),
    )
