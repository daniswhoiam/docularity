"""Docularity's reading of a document's tables for ``teds`` and ``teds_s`` (layer 2, ADR 0039).

The computation itself is the official code's, on generic trees
(:mod:`docularity.scoring.teds_core`). This module says how a table of the ground
truth and a table of an output become such trees, and how the tables of a document
are paired and turned into values. It is the one place where that is decided: another
reading (one with header and body sections, say) is another :class:`TableReading`,
and a metric of its own name passes it to :func:`score_document`.

The reading without sections (S15-Q5 (b), the default)
------------------------------------------------------
* **A table** is a ``table`` node whose children are its rows in order, each row a
  ``tr`` node whose children are its cells in order. There is no header or body
  section node; a header cell (``th``, ``is_header``) is a cell like any other
  (``td``). The ground truth has no sections, and OmniDocBench's evaluator unwraps
  them on both sides before it calls the official code.
* **Rows and cells are taken as written.** Nothing is dropped, merged, padded or made
  canonical: blank rows and columns stay, a row without cells is a row, a short row
  is not padded, and a merged cell written without spans (policy 4.1's anchor-only
  and duplicated forms) is a difference. This is not ``teds_policy``.
* **Spans.** A missing span is 1. A ground-truth cell's spans are the tree's. An output
  cell's spans are those of its layout (:mod:`docularity.scoring.grid`): as written,
  except where a browser cuts them (a row span past the end of its row group, a span
  into a position an earlier cell holds, values beyond the HTML limits).
* **A cell's content** is its text, normalized as policy section 5 says up to and
  including the collapsing of whitespace (:func:`docularity.scoring.normalize.
  normalize_text`), as a sequence of characters. Formatting inside a cell (bold,
  italics, superscript, links) is dropped on both sides: only the text counts.
  Blocks inside a cell (paragraphs, list items, lines broken by ``<br>``) are joined
  by a space. In the output, the visible text of every element inside the cell is
  text, a typed list label included (no policy tolerance), with one exception
  (S15-Q14): in a document whose ground truth has footnotes, a marker-shaped element is
  free, as in slice 1 (Q80). An output cell then carries the readings of its text with
  such elements kept or set apart (:mod:`docularity.scoring.cell_readings`), and a rename
  costs the least over them (:mod:`docularity.scoring.teds_core`): the reading closest to
  the reference cell wins.
* **The element count** ``n`` of such a tree is its rows plus its cells.

A document (S15-Q6 (a))
-----------------------
Reference and output tables are paired exactly as slice 1 pairs them
(:func:`docularity.scoring.tables.compare_tables`, shared with ``table_cell_f1`` and
``teds_policy``). Every reference table is one sample: a paired one scores TEDS of
the pair, one without a partner scores 0. An output table without a partner is not
a sample; it is counted, unless, in a document whose ground truth has footnotes, its
cells hold nothing but marker-shaped elements: with markers free (S15-Q14) such a
table holds no text, and slice 1 does not count it either (``teds_policy``). Values
are listed in the reference's order.

A pair's value is the official TEDS clamped at 0 (S15-Q13, ADR 0039): the official code
does not clamp, and a value below 0 would let an output score worse than a failed
attempt, which gets the metric's worst value, 0. Layer 1 stays unclamped.

The metrics apply to every document whose ground truth has at least one table that
holds text, as ``teds_policy`` does; that is decided by the ground truth alone.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Final

from docularity.corpus.tree import (
    DocTree,
    Table,
    TableCell,
    cell_blocks,
    inline_text,
    iter_inline_runs,
)
from docularity.scoring.cell_readings import cell_readings
from docularity.scoring.grid import Grid, Layout
from docularity.scoring.normalize import normalize_text
from docularity.scoring.reference import TableReference, table_grid
from docularity.scoring.tables import Alignment, compare_tables
from docularity.scoring.teds_core import TedsNode, TedsTree, cell, node, structure_only, teds

# ---------------------------------------------------------------------------
# Cell text
# ---------------------------------------------------------------------------


def reference_cell_text(written: TableCell) -> str:
    """A ground-truth cell's text: its paragraphs and list items joined by a space,
    footnote references contributing nothing, normalized."""
    runs = iter_inline_runs(cell_blocks(written))
    return normalize_text(" ".join(inline_text(run) for run in runs))


# ---------------------------------------------------------------------------
# Tables as trees
# ---------------------------------------------------------------------------


def _tree(rows: Sequence[Sequence[TedsNode]]) -> TedsTree:
    root = node("table", *(node("tr", *cells) for cells in rows))
    return TedsTree(root=root, elements=len(rows) + sum(len(cells) for cells in rows))


def reference_tree(written: Table) -> TedsTree:
    """A ground-truth table read without sections, as written."""
    return _tree(
        [
            [
                cell(reference_cell_text(item), colspan=item.colspan, rowspan=item.rowspan)
                for item in row.cells
            ]
            for row in written.rows
        ]
    )


def output_tree(layout: Layout, markers_possible: bool) -> TedsTree:
    """An output table read without sections, as written: every row of the layout, each
    with the cells anchored in it, left to right. With ``markers_possible`` (the ground
    truth has footnotes), a cell carries the readings of its text with its marker-shaped
    elements kept or set apart."""
    rows: list[list[TedsNode]] = [[] for _ in range(layout.n_rows)]
    for item in sorted(layout.cells, key=lambda placed: (placed.row, placed.col)):
        first, *others = cell_readings(item.text, markers_possible=markers_possible)
        rows[item.row].append(
            cell(first, colspan=item.colspan, rowspan=item.rowspan, alternatives=others)
        )
    return _tree(rows)


@dataclass(frozen=True)
class TableReading:
    """How a ground-truth table and an output table become trees for TEDS."""

    reference: Callable[[Table], TedsTree]
    output: Callable[[Layout, bool], TedsTree]
    """An output table, and whether the ground truth has footnotes (``markers_possible``)."""


#: The reading of S15-Q5 (b): no sections, rows and cells as written.
WITHOUT_SECTIONS: Final = TableReading(reference=reference_tree, output=output_tree)


def written_tables(tree: DocTree) -> tuple[Table, ...]:
    """The ground truth's tables as written, one for each table of its table view
    (:attr:`docularity.scoring.reference.TableReference.tables`), in the same order: the
    tables that hold text, decided by the table view's own grid."""
    # Whether a grid is blank does not depend on the text of the notes, only on which
    # references there are.
    notes = {footnote.id: "" for footnote in tree.footnotes}
    return tuple(
        block
        for block in tree.blocks
        if isinstance(block, Table) and not table_grid(block, notes).blank
    )


# ---------------------------------------------------------------------------
# A document
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class TableValues:
    """The values of one document."""

    values: tuple[float, ...]
    """One per reference table, in the reference's order; 0 for a table without partner."""
    unpaired_output: int
    """How many output tables that hold content have no partner. They are not samples."""

    @property
    def mean(self) -> float:
        """The mean over the document's reference tables."""
        return math.fsum(self.values) / len(self.values)


def partners(
    reference: Sequence[Grid], output: Sequence[Layout], alignment: Alignment
) -> tuple[int | None, ...]:
    """For each reference table, the index of its partner among ``output``, or None.

    :class:`docularity.scoring.tables.Alignment` lists the pairs in the reference's
    order and the tables without partner, but not which output table a pair holds: its
    output is a form of that table (:func:`docularity.scoring.tables.fit`). Every form is
    built from the table's own cells, whose text objects it keeps, so the partner is the
    output table whose cells hold those objects.
    """
    missing = {id(grid) for grid in alignment.missing}
    paired = [index for index, grid in enumerate(reference) if id(grid) not in missing]
    if len(paired) != len(alignment.pairs):
        raise ValueError("the alignment does not belong to these reference tables")
    owner = {id(item.text): index for index, layout in enumerate(output) for item in layout.cells}
    found: list[int | None] = [None] * len(reference)
    for index, pair in zip(paired, alignment.pairs, strict=True):
        forms = pair.forms or ((pair.reference, pair.output),)
        tables = {
            owner[id(item.text)]
            for _, form in forms
            for item in form.cells
            if id(item.text) in owner
        }
        if len(tables) != 1:
            raise ValueError(f"reference table {index}: its pair's output is not one output table")
        found[index] = tables.pop()
    return tuple(found)


def score_document(
    reference: TableReference,
    written: Sequence[Table],
    tables: Sequence[Layout],
    *,
    structure: bool,
    reading: TableReading = WITHOUT_SECTIONS,
) -> TableValues | None:
    """TEDS, or with ``structure`` TEDS-S, of every reference table of a document; None if
    the document has no table (the metric does not apply).

    ``written`` holds the ground truth's tables as written (:func:`written_tables`),
    ``tables`` the output's table view.
    """
    if not reference.tables:
        return None
    if len(written) != len(reference.tables):
        raise ValueError(
            f"{len(written)} written tables for {len(reference.tables)} tables of the reference"
        )
    markers_possible = reference.n_footnotes > 0
    alignment = compare_tables(reference.tables, tables, markers_possible=markers_possible)
    values: list[float] = []
    for index, partner in enumerate(partners(reference.tables, tables, alignment)):
        if partner is None:
            values.append(0.0)
            continue
        ours = reading.reference(written[index])
        theirs = reading.output(tables[partner], markers_possible)
        if structure:
            ours, theirs = structure_only(ours), structure_only(theirs)
        # S15-Q15 (open): a published size limit for the pair would be checked here,
        # before the distance, as teds_policy checks MAX_TABLE_NODE_PAIRS.
        values.append(max(0.0, teds(ours, theirs)))
    # Content as slice 1 reads it where nothing is compared: every marker-shaped element
    # taken for a marker where it can be one (the expression teds_policy counts with).
    unpaired = sum(
        1
        for grid in alignment.extra
        if any(item.text.content(markers_possible=markers_possible) for item in grid.cells)
    )
    return TableValues(values=tuple(values), unpaired_output=unpaired)
