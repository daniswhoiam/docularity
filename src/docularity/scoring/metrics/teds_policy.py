"""``teds_policy``: Tree Edit Distance-based Similarity on table structure (SPEC 3.5, secondary).

Definition (scorer version 1.3.0)
---------------------------------
The measure is that of X. Zhong, E. ShafieiBavani and A. Jimeno Yepes,
"Image-based table recognition: data, model, and evaluation" (ECCV 2020,
arXiv:1911.10683), section V, with the adjustments listed below.

**Trees.** A table in canonical form (:mod:`docularity.scoring.grid`) becomes a
tree: a ``table`` root, one ``tr`` child per grid row, and under each row its
cells in column order as ``td`` leaves. A cell carries its row span, its column
span and its text as tokens (policy section 5). A row in which no cell is
anchored is a ``tr`` without children.

**Costs.** Inserting or deleting a node costs 1. Renaming costs

* 0 between two ``table`` nodes or two ``tr`` nodes, 1 between nodes of
  different kinds;
* between two cells: 1 if their row spans or their column spans differ;
  otherwise the *text distance* of the two cells.

**Text distance** of a ground-truth cell and an output cell: 0 if the output
cell holds a text the ground-truth cell accepts (as ``table_cell_f1`` decides
it, :func:`docularity.scoring.tables.accepts`: a footnote marker is optional and
referenced notes may stand inline, exactly, for any number of elements and
references). Otherwise the smallest value of the Levenshtein distance between
two token sequences divided by the length of the longer one, taken over the
ground-truth cell's text with notes placed inline in every combination if it
holds at most three references, otherwise with none and with all of them
(:meth:`docularity.scoring.noted.NotedText.variants`), and over the output
cell's text read in two ways: with every typed list label set apart, and every
marker-shaped element too in a document with footnotes; and with everything
kept. (Without labels or footnotes the two are one.)

What is marker-shaped is stated once, in :mod:`docularity.scoring.html_dom`. A
document *has footnotes* when its ground truth has at least one; the output's
own footnotes play no part. In such a document a marker-shaped element is free
in any cell, also in one that holds no reference (Q80, decided (a) for slice 1;
this metric has no marker allowance). An element inside another (Q58, ADR 0022
B6) is set apart with it as a whole or, if the outer one is kept, decided on its
own. A typed list label at the start of a line of a cell
(:mod:`docularity.scoring.labels`, ADR 0022 A4) may be set apart in every
document.

**Empty has two senses**, as in ``table_cell_f1``: a *blank* cell holds nothing,
not even a marker, and a row or column of blank positions is not part of the
grid (a row or column holding only markers is, Q78 deferred); a cell *without
content* holds nothing once markers are taken for markers and labels set apart,
and that is what "empty" means for a covered cell of a merged area below and
for an output table that is not counted in ``q``.

**Similarity of two tables.** With ``d`` the tree edit distance
(:mod:`docularity.scoring.tree_edit`) and ``|T|`` the number of nodes::

    TEDS(Ta, Tb) = max(0, 1 - d / max(|Ta|, |Tb|))

The published formula has no ``max(0, ...)``. Without it, two tables of
different shapes with nothing in common can fall below 0 (one row of seven cells
against four rows of one cell: 9 nodes each, distance 12).

**Merged cells** (policy 4.1). The three accepted ways of writing a merged cell
are "equally correct", so they must not differ here either. Before the trees
are built, the output table is rewritten with the ground truth in hand: where
the ground truth has a merged cell, and the output positions it covers hold
exactly what policy 4.1 accepts (the value at the anchor; every other cell in
the area empty or holding the same value; no cell reaching across the area's
edge), those output cells become one cell with the ground truth's spans. An
area that holds anything else is left as the engine wrote it. A merged cell
that holds only a footnote reference has a value too: its marker, nothing, or
the note's text inline (policy 2 with 4.1), so its anchor-only and duplicated
forms are rewritten like any other (repaired in 1.3.0; 1.2.0 rewrote such an
area only when its anchor was empty).

**A document.** Tables are paired, and each output table is put into canonical
form, as for ``table_cell_f1`` (:mod:`docularity.scoring.tables`): where several
forms of a pair rank the same for ``table_cell_f1`` (an empty line kept in one
place or another, a soft line kept or left out), the one with the highest TEDS
among those the fitting found is used. With ``p``
ground-truth tables and ``q`` output tables (tables without any text are not
tables on either side)::

    teds_policy = sum of TEDS over the pairs / max(p, q)

so a table without a partner, on either side, contributes 0. One exception: in
a document with footnotes, an output table whose cells hold nothing but
marker-shaped elements is not counted in ``q`` unless it is paired. A table of
the ground truth that holds only footnote references is not a table (it has no
text), and showing its marker is "neither rewarded nor penalized" (policy
section 2), as for a heading that holds only a marker. Tables that share no
content are not paired (B3, ADR 0022): no matched cell, no repeated cell and no
token in common in any reading. A pair that shares anything is scored, and its
TEDS then gives credit for structure too.

Adjustments to the published measure:

* no ``thead`` and ``tbody`` level, because header rows are not scored in
  slice 1 (policy section 4);
* cell text is compared as tokens after the normalization of policy section 5,
  not as characters;
* tables are paired by content first, because an output is a whole document,
  not one table.

The metric applies to every document whose ground truth has at least one table
that holds text. That is decided by the ground truth alone. SPEC 3.5 makes this
metric secondary: it is reported, and nothing is ranked by it.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from docularity.scoring.grid import Grid, GridCell, Layout
from docularity.scoring.html_dom import ProjectionError
from docularity.scoring.records import MetricScore
from docularity.scoring.reference import TableReference
from docularity.scoring.tables import accepts, compare_tables
from docularity.scoring.tree_edit import Node, levenshtein, size, tree_edit_distance

NAME: Final = "teds_policy"
#: Bump on any change to the definition above or to docularity.scoring.tables.
VERSION: Final = "1.3.0"

#: The largest pair of trees that is compared, as the product of their node
#: counts. The edit distance takes time proportional to it: about 15 seconds at
#: this limit. A table of 280 rows and 6 columns has 1,961 nodes. Two tables
#: that are the same are recognized without computing a distance, at any size.
MAX_NODE_PAIRS: Final = 4_000_000


@dataclass(frozen=True)
class CellLabel:
    """What a ``td`` node carries: its spans and which cell of its table it is."""

    rowspan: int
    colspan: int
    index: int


def with_reference_spans(reference: Grid, output: Grid, *, markers_possible: bool) -> Grid:
    """Rewrite accepted forms of the reference's merged cells as cells with its spans."""

    def empty(cell: GridCell) -> bool:
        return not cell.text.content(markers_possible=markers_possible)

    covering = output.covering()
    removed: set[tuple[int, int]] = set()
    added: list[GridCell] = []
    for merged in reference.cells:
        if not merged.merged:
            continue
        if (
            merged.row + merged.rowspan > output.n_rows
            or merged.col + merged.colspan > output.n_cols
        ):
            continue
        area = set(merged.positions())
        inside = {covering[position].anchor: covering[position] for position in area}
        if any(position not in area for cell in inside.values() for position in cell.positions()):
            continue  # a cell reaches across the edge of the area
        # A merged cell that holds only a footnote reference has a value too: the
        # marker, nothing, or the note's text inline (policy 2 with 4.1). Its
        # three forms are equal, so its area is rewritten like any other (the
        # defect found in the review of 1.2.0).
        has_value = bool(merged.text.tokens) or merged.references

        def holds_value(cell: GridCell, merged: GridCell = merged) -> bool:
            return accepts(merged, cell, markers_possible=markers_possible)

        at_anchor = inside[merged.anchor]
        if not (holds_value(at_anchor) if has_value else empty(at_anchor)):
            continue  # "the anchor cell must contain the value"
        if any(
            not (empty(cell) or (has_value and holds_value(cell)))
            for anchor, cell in inside.items()
            if anchor != merged.anchor
        ):
            continue  # "a covered cell containing a different value is an error"
        removed.update(inside)
        added.append(
            GridCell(merged.row, merged.col, merged.rowspan, merged.colspan, at_anchor.text)
        )
    if not added:
        return output
    cells = [cell for cell in output.cells if cell.anchor not in removed] + added
    cells.sort(key=lambda cell: cell.anchor)
    return Grid(n_rows=output.n_rows, n_cols=output.n_cols, cells=tuple(cells))


def table_tree(grid: Grid) -> Node:
    """The tree of one table: ``table`` over ``tr`` over ``td``."""
    index = {cell.anchor: number for number, cell in enumerate(grid.cells)}
    return Node(
        "table",
        tuple(
            Node(
                "tr",
                tuple(
                    Node(CellLabel(cell.rowspan, cell.colspan, index[cell.anchor])) for cell in row
                ),
            )
            for row in grid.rows()
        ),
    )


def text_distance(reference: GridCell, output: GridCell, *, markers_possible: bool) -> float:
    """How far the text of an output cell is from a ground-truth cell's, from 0 to 1."""
    if accepts(reference, output, markers_possible=markers_possible):
        return 0.0
    return min(
        levenshtein(wanted, got) / max(len(wanted), len(got), 1)
        for wanted in reference.accepted
        for got in output.text.extremes(markers_possible=markers_possible)
    )


def _one(_: Node) -> float:
    return 1.0


class _Costs:
    """Rename costs between the nodes of a ground-truth tree and an output tree.

    Cells with the same text have the same text distance to everything, so each
    distinct pair of texts is compared once.
    """

    def __init__(self, reference: Grid, output: Grid, *, markers_possible: bool) -> None:
        self._reference = reference.cells
        self._output = output.cells
        self._markers_possible = markers_possible
        self._reference_class = _classes([(cell.accepted, cell.target) for cell in reference.cells])
        self._output_class = _classes([cell.text for cell in output.cells])
        self._distances: dict[tuple[int, int], float] = {}

    def rename(self, a: Node, b: Node) -> float:
        label_a, label_b = a.label, b.label
        if not (isinstance(label_a, CellLabel) and isinstance(label_b, CellLabel)):
            return 0.0 if label_a == label_b else 1.0
        if (label_a.rowspan, label_a.colspan) != (label_b.rowspan, label_b.colspan):
            return 1.0
        key = (self._reference_class[label_a.index], self._output_class[label_b.index])
        known = self._distances.get(key)
        if known is None:
            known = text_distance(
                self._reference[label_a.index],
                self._output[label_b.index],
                markers_possible=self._markers_possible,
            )
            self._distances[key] = known
        return known


def _classes(items: Sequence[object]) -> list[int]:
    """A number per item, equal for equal items."""
    numbers: dict[object, int] = {}
    return [numbers.setdefault(item, len(numbers)) for item in items]


def same_table(reference: Grid, output: Grid, *, markers_possible: bool) -> bool:
    """True if the two tables have the same cells: same places, same spans, accepted texts."""
    return (
        (reference.n_rows, reference.n_cols) == (output.n_rows, output.n_cols)
        and len(reference.cells) == len(output.cells)
        and all(
            (ours.anchor, ours.rowspan, ours.colspan)
            == (theirs.anchor, theirs.rowspan, theirs.colspan)
            and accepts(ours, theirs, markers_possible=markers_possible)
            for ours, theirs in zip(reference.cells, output.cells, strict=True)
        )
    )


def table_similarity(reference: Grid, output: Grid, *, markers_possible: bool) -> float:
    """TEDS of one pair of tables."""
    rewritten = with_reference_spans(reference, output, markers_possible=markers_possible)
    if same_table(reference, rewritten, markers_possible=markers_possible):
        return 1.0
    tree_a, tree_b = table_tree(reference), table_tree(rewritten)
    size_a, size_b = size(tree_a), size(tree_b)
    if size_a * size_b > MAX_NODE_PAIRS:
        raise ProjectionError(
            f"a pair of tables is too large to compare ({size_a} and {size_b} nodes)"
        )
    costs = _Costs(reference, rewritten, markers_possible=markers_possible)
    distance = tree_edit_distance(tree_a, tree_b, insert=_one, delete=_one, rename=costs.rename)
    return max(0.0, 1.0 - distance / max(size_a, size_b))


def applies(reference: TableReference) -> bool:
    return len(reference.tables) > 0


def score(reference: TableReference, tables: Sequence[Layout]) -> MetricScore:
    """Score the table view of an engine output against a reference."""
    if not applies(reference):
        return MetricScore(value=None)

    markers_possible = reference.n_footnotes > 0
    alignment = compare_tables(reference.tables, tables, markers_possible=markers_possible)
    similarities = [
        max(
            table_similarity(form_reference, form_output, markers_possible=markers_possible)
            for form_reference, form_output in pair.forms or ((pair.reference, pair.output),)
        )
        for pair in alignment.pairs
    ]
    counted = len(alignment.pairs) + sum(
        1
        for grid in alignment.extra
        if any(cell.text.content(markers_possible=markers_possible) for cell in grid.cells)
    )
    # fsum is exact, so the mean does not depend on the order of the pairs.
    value = math.fsum(similarities) / max(len(reference.tables), counted)
    return MetricScore(
        value=min(1.0, value),
        counts={
            "tables_reference": len(reference.tables),
            "tables_output": len(tables),
            "tables_paired": len(alignment.pairs),
        },
    )
