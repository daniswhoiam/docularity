"""``table_cell_f1``: cell-level F1 over (row, column, text), span-aware (SPEC 3.5, policy 4).

Definition (scorer version 1.2.0)
---------------------------------
Every table, ground truth and output, is a canonical grid
(:mod:`docularity.scoring.grid`): header rows are cells like any other, blank
rows and columns are gone, and every cell sits at its anchor, the top-left
position of the area it spans. Ground-truth and output tables are paired, and
the cells of each pair are judged as matched, wrong or repeated, as
:mod:`docularity.scoring.tables` defines.

**Units.** A ground-truth unit is a cell with text, at its anchor: ``(row,
column, tokens)``. A merged cell is one unit, however many positions it covers.
Empty cells are not units on either side.

**Merged cells** (policy 4.1). The positions an output cell covers beyond its
anchor hold nothing, which is what the anchor-only form writes there. So a
merged cell may be written with spans, with the value in the top-left cell
only, or repeated in every covered cell, in any mixture, and scores the same;
and "the anchor cell must contain the value": a value that appears only in a
covered cell leaves the unit unmatched.

**Footnotes** (policy section 2). A marker in a cell is optional, and the text
of a footnote referenced from a cell may stand inline in that cell, for any
number of references. A row or column of the ground truth whose cells hold
nothing but footnote references is a soft line: an output may show it (a
marker, or the note's text inline, neither counted) or leave it out, and the
forms score the same (:mod:`docularity.scoring.tables`, "Fitting").

**A document.** ``matched`` and ``wrong`` are added up over all pairs. A
ground-truth table without a partner adds its units to the reference count; an
output table without a partner adds its cells with content to ``wrong``::

    precision = matched / (matched + wrong)      recall = matched / units
    F1        = 2 * matched / (units + matched + wrong)

Precision is 0 when no output cell is counted.

Positions are compared as they are: a row dropped from the middle of a table
moves every row below it, and those cells no longer match. ``teds_policy`` measures
the same tables by edit distance and is forgiving where this metric is not.

The metric applies to every document whose ground truth has at least one table
cell with text. That is decided by the ground truth alone.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Final

from docularity.scoring.grid import Grid, Layout
from docularity.scoring.records import MetricScore
from docularity.scoring.reference import TableReference
from docularity.scoring.tables import compare_tables

NAME: Final = "table_cell_f1"
#: Bump on any change to the definition above or to docularity.scoring.tables.
VERSION: Final = "1.2.0"


def content_cells(grid: Grid, *, markers_possible: bool) -> int:
    """How many cells of an output table have content when nothing is there to compare with."""
    return sum(1 for cell in grid.cells if cell.text.content(markers_possible=markers_possible))


def applies(reference: TableReference) -> bool:
    return reference.n_cells > 0


def score(reference: TableReference, tables: Sequence[Layout]) -> MetricScore:
    """Score the table view of an engine output against a reference."""
    if not applies(reference):
        return MetricScore(value=None)

    markers_possible = reference.n_footnotes > 0
    alignment = compare_tables(reference.tables, tables, markers_possible=markers_possible)
    matched = sum(pair.tally.matched for pair in alignment.pairs)
    repeated = sum(pair.tally.repeated for pair in alignment.pairs)
    wrong = sum(pair.tally.wrong for pair in alignment.pairs) + sum(
        content_cells(grid, markers_possible=markers_possible) for grid in alignment.extra
    )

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
