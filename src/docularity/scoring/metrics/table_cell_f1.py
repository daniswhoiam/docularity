"""``table_cell_f1``: cell-level F1 over (row, column, text), span-aware (SPEC 3.5, policy 4).

Definition (scorer version 1.0.0)
---------------------------------
Every table, ground truth and output, is a canonical grid
(:mod:`docularity.scoring.grid`): header rows are cells like any other, blank
rows and columns are gone, and every cell sits at its anchor, the top-left
position of the area it spans. Ground-truth and output tables are paired by
content similarity (:mod:`docularity.scoring.tables`).

**Units.** A ground-truth unit is a cell with text, at its anchor: ``(row,
column, tokens)``. A merged cell is one unit, however many positions it covers.
Empty cells are not units on either side.

**A pair of tables.** Every output cell that holds text is judged by where its
anchor falls in the ground-truth grid:

1. *On the anchor of a ground-truth cell.* If the output cell's text is that
   cell's text, the unit is **matched** (if both are empty there is nothing to
   count). Otherwise the output cell is **wrong**.
2. *On a position covered by a merged ground-truth cell, away from its anchor.*
   If the output cell's text is the merged cell's value, it is a sanctioned
   repetition (policy 4.1, "duplicated") and counts as nothing, neither correct
   nor wrong. A different value "is an error": the cell is **wrong**.
3. *Outside the ground-truth grid.* The cell is **wrong**.

The positions an output cell covers beyond its anchor hold nothing, which is
what the anchor-only form of policy 4.1 writes there. So a merged cell may be
written with spans, with the value in the top-left cell only, or repeated in
every covered cell, in any mixture, and scores the same; and "the anchor cell
must contain the value": a value that appears only in a covered cell leaves the
unit unmatched.

An output cell's text is compared in every reading that is open (a cell
containing marker-shaped elements has several in a document with footnotes, see
:class:`docularity.scoring.pieces.UnitText`). A cell that matches in no reading
is wrong if it has content; in a document with footnotes a cell holding nothing
but a marker has none.

**A document.** ``matched`` and ``wrong`` are added up over all pairs. A
ground-truth table without a partner adds its units to the reference count; an
output table without a partner adds its cells with content to ``wrong``::

    precision = matched / (matched + wrong)      recall = matched / units
    F1        = 2 * matched / (units + matched + wrong)

Precision is 0 when no output cell is counted.

Positions are compared as they are: a row dropped from the middle of a table
moves every row below it, and those cells no longer match. ``teds`` measures
the same tables by edit distance and is forgiving where this metric is not.

The metric applies to every document whose ground truth has at least one table
cell with text. That is decided by the ground truth alone.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from docularity.scoring.grid import Grid, Layout
from docularity.scoring.records import MetricScore
from docularity.scoring.reference import TableReference
from docularity.scoring.tables import align

NAME: Final = "table_cell_f1"
#: Bump on any change to the definition above.
VERSION: Final = "1.0.0"


@dataclass(frozen=True)
class CellTally:
    matched: int
    wrong: int
    repeated: int
    """Sanctioned repetitions of a merged cell's value: counted as nothing."""


def units(grid: Grid) -> int:
    """How many units a ground-truth table has: its cells with text."""
    return sum(1 for cell in grid.cells if cell.text.tokens)


def content_cells(grid: Grid, *, markers_possible: bool) -> int:
    """How many cells of an output table have content when nothing is there to compare with."""
    return sum(1 for cell in grid.cells if cell.text.content(markers_possible=markers_possible))


def compare(reference: Grid, output: Grid, *, markers_possible: bool) -> CellTally:
    """Judge every output cell of one pair of tables."""
    anchors = reference.anchors()
    covering = reference.covering()
    matched = wrong = repeated = 0
    for cell in output.cells:
        if cell.text.blank:
            continue
        expected = anchors.get(cell.anchor)
        if expected is not None:
            if cell.text.matches(expected.text.tokens, markers_possible=markers_possible):
                matched += 1 if expected.text.tokens else 0
                continue
        else:
            owner = covering.get(cell.anchor)
            if (
                owner is not None
                and owner.text.tokens
                and cell.text.matches(owner.text.tokens, markers_possible=markers_possible)
            ):
                repeated += 1
                continue
        if cell.text.content(markers_possible=markers_possible):
            wrong += 1
    return CellTally(matched=matched, wrong=wrong, repeated=repeated)


def applies(reference: TableReference) -> bool:
    return reference.n_cells > 0


def score(reference: TableReference, tables: Sequence[Layout]) -> MetricScore:
    """Score the table view of an engine output against a reference."""
    if not applies(reference):
        return MetricScore(value=None)

    markers_possible = reference.n_footnotes > 0
    alignment = align(reference.tables, tables, markers_possible=markers_possible)
    matched = wrong = repeated = 0
    for pair in alignment.pairs:
        tally = compare(pair.reference, pair.output, markers_possible=markers_possible)
        matched += tally.matched
        wrong += tally.wrong
        repeated += tally.repeated
    wrong += sum(content_cells(grid, markers_possible=markers_possible) for grid in alignment.extra)

    n_reference = reference.n_cells
    n_output = matched + wrong
    return MetricScore(
        value=2 * matched / (n_reference + n_output),
        precision=matched / n_output if n_output else 0.0,
        recall=matched / n_reference,
        counts={
            "matched": matched,
            "reference": n_reference,
            "output": n_output,
            "repeated": repeated,
            "tables_reference": len(reference.tables),
            "tables_output": len(tables),
            "tables_paired": len(alignment.pairs),
        },
    )
