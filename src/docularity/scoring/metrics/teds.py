"""``teds``: Tree Edit Distance-based Similarity on the table structure (SPEC 3.5, secondary).

Definition (scorer version 1.0.0)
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
  otherwise the Levenshtein distance between their token sequences divided by
  the length of the longer one (0 for two empty cells). An output cell with
  several open readings (see :class:`docularity.scoring.pieces.UnitText`) is
  compared in the reading that is closest.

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
area that holds anything else is left as the engine wrote it.

**A document.** Tables are paired as for ``table_cell_f1``
(:mod:`docularity.scoring.tables`). With ``p`` ground-truth tables and ``q``
output tables::

    teds = sum of TEDS over the pairs / max(p, q)

so a table without a partner, on either side, contributes 0.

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
from docularity.scoring.tables import align
from docularity.scoring.tree_edit import Node, levenshtein, size, tree_edit_distance

NAME: Final = "teds"
#: Bump on any change to the definition above.
VERSION: Final = "1.0.0"

#: The largest pair of trees that is compared, as the product of their node
#: counts. The edit distance takes time proportional to it; a table of 300 rows
#: and 6 columns has about 2,000 nodes.
MAX_NODE_PAIRS: Final = 4_000_000


@dataclass(frozen=True)
class CellLabel:
    """What a ``td`` node carries."""

    rowspan: int
    colspan: int
    readings: tuple[tuple[str, ...], ...]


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
        value = merged.text.tokens

        def matches(cell: GridCell, value: tuple[str, ...] = value) -> bool:
            return cell.text.matches(value, markers_possible=markers_possible)

        at_anchor = inside[merged.anchor]
        if not (matches(at_anchor) if value else empty(at_anchor)):
            continue  # "the anchor cell must contain the value"
        if any(
            not (empty(cell) or (bool(value) and matches(cell)))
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


def table_tree(grid: Grid, *, markers_possible: bool) -> Node:
    """The tree of one table: ``table`` over ``tr`` over ``td``."""
    return Node(
        "table",
        tuple(
            Node(
                "tr",
                tuple(
                    Node(
                        CellLabel(
                            cell.rowspan,
                            cell.colspan,
                            cell.text.readings_when(markers_possible=markers_possible),
                        )
                    )
                    for cell in row
                ),
            )
            for row in grid.rows()
        ),
    )


def _one(_: Node) -> float:
    return 1.0


class _Costs:
    """Rename costs, with the text distance of each pair of cell texts computed once."""

    def __init__(self) -> None:
        self._text: dict[
            tuple[tuple[tuple[str, ...], ...], tuple[tuple[str, ...], ...]], float
        ] = {}

    def rename(self, a: Node, b: Node) -> float:
        label_a, label_b = a.label, b.label
        if isinstance(label_a, CellLabel) and isinstance(label_b, CellLabel):
            if (label_a.rowspan, label_a.colspan) != (label_b.rowspan, label_b.colspan):
                return 1.0
            return self.text_distance(label_a.readings, label_b.readings)
        return 0.0 if label_a == label_b else 1.0

    def text_distance(
        self, a: tuple[tuple[str, ...], ...], b: tuple[tuple[str, ...], ...]
    ) -> float:
        """The normalized Levenshtein distance of the closest pair of readings."""
        key = (a, b)
        known = self._text.get(key)
        if known is None:
            known = min(
                levenshtein(left, right) / max(len(left), len(right), 1)
                for left in a
                for right in b
            )
            self._text[key] = known
        return known


def table_similarity(reference: Grid, output: Grid, *, markers_possible: bool) -> float:
    """TEDS of one pair of tables."""
    tree_a = table_tree(reference, markers_possible=markers_possible)
    tree_b = table_tree(
        with_reference_spans(reference, output, markers_possible=markers_possible),
        markers_possible=markers_possible,
    )
    size_a, size_b = size(tree_a), size(tree_b)
    if size_a * size_b > MAX_NODE_PAIRS:
        raise ProjectionError(
            f"a pair of tables is too large to compare ({size_a} and {size_b} nodes)"
        )
    costs = _Costs()
    distance = tree_edit_distance(tree_a, tree_b, insert=_one, delete=_one, rename=costs.rename)
    return max(0.0, 1.0 - distance / max(size_a, size_b))


def applies(reference: TableReference) -> bool:
    return len(reference.tables) > 0


def score(reference: TableReference, tables: Sequence[Layout]) -> MetricScore:
    """Score the table view of an engine output against a reference."""
    if not applies(reference):
        return MetricScore(value=None)

    markers_possible = reference.n_footnotes > 0
    alignment = align(reference.tables, tables, markers_possible=markers_possible)
    similarities = [
        table_similarity(pair.reference, pair.output, markers_possible=markers_possible)
        for pair in alignment.pairs
    ]
    # fsum is exact, so the mean does not depend on the order of the pairs.
    value = math.fsum(similarities) / max(len(reference.tables), len(tables))
    return MetricScore(
        value=min(1.0, value),
        counts={
            "tables_reference": len(reference.tables),
            "tables_output": len(tables),
            "tables_paired": len(alignment.pairs),
        },
    )
