"""``table_cell_f1``: cell-level F1 over (row, column, text), span-aware (SPEC 3.5, policy 4).

Definition (scorer version 1.3.0)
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

What is marker-shaped is stated once, in :mod:`docularity.scoring.html_dom`. A
document *has footnotes* when its ground truth has at least one; the output's
own footnotes play no part. In such a document a marker-shaped element is free
in any cell, also in one that holds no reference (Q80, decided (a) for slice
1): this metric has no marker allowance (``text_f1``, which reads the same cells
as text, counts them against its own). In a document without footnotes, a
marker-shaped element is content. An element inside another (Q58, ADR 0022 B6)
is set apart with it as a whole or, if the outer one is kept, decided on its
own.

**Typed list labels** (policy section 2, ADR 0022 A4). A label at the start of a
line of a cell (:mod:`docularity.scoring.labels`: at the start of the cell,
after a ``<br>``, at the start of a block or list item in it) may be set apart,
in every document: ``Folgendes prüfen:<br>- Kabel<br>- Stecker`` is the cell
"Folgendes prüfen: Kabel Stecker". It may also be read as content.

**Empty has two senses here.** A cell is *blank* if it holds nothing at all, not
even a marker: a blank cell is not judged, and a row or column whose positions
are all blank (and hold no footnote reference) is not part of the grid. A cell
is *without content* if nothing is left once every marker-shaped element is
taken for a marker (in a document with footnotes) and every typed list label is
set apart: such a cell is never wrong, an output table whose cells are all
without content is not counted as an extra table, and in a merged area it is
the "empty" covered cell of policy 4.1. A row or column that holds only markers
is therefore part of the grid, although its cells are without content (Q78,
deferred).

**A document.** ``matched`` and ``wrong`` are added up over all pairs. Tables
that share no content are not paired (B3, ADR 0022; see
:mod:`docularity.scoring.tables`, "Pairing"). A ground-truth table without a
partner adds its units to the reference count; an output table without a
partner adds its cells with content to ``wrong``::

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
VERSION: Final = "1.3.0"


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
