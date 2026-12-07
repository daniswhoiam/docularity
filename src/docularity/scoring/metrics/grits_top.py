"""``grits_top``: GriTS-Top, grid table similarity of cell topology (S1.5 WP4; ADR 0040).

Definition (scorer version 1.0.0)
---------------------------------
GriTS-Top (Smock, Pesala and Abraham, arXiv 2203.12555) as the official code computes it
(S15-Q10 (a)): two tables are grids in which each position holds the box of the cell that
covers it, relative to the position (a cell without spans is (0, 0, 1, 1)); rows and
columns are aligned by the factored dynamic programmes; the similarity of two boxes is the
area of their intersection over the area of the smallest box enclosing both (not the
intersection over union the paper names). Precision, recall and F are taken over the summed
similarity (:mod:`docularity.scoring.grits`). Text plays no part.

How a document's tables become grids, how they are paired and what a table without a
partner scores is :mod:`docularity.scoring.grits_tables`: one value per reference table, an
unpaired reference table at 0, an unpaired output table counted and not scored. Field-standard
family: no policy tolerance, so a merged cell written without spans scores below 1.

The metric applies to every document whose ground truth has at least one table cell with
text, as the other table metrics do. That is decided by the ground truth alone.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Final

from docularity.scoring.grid import Layout
from docularity.scoring.grits_tables import (
    TableGrids,
    TableScores,
    same_topology,
    score_tables,
    topology_grits,
)
from docularity.scoring.reference import TableReference

NAME: Final = "grits_top"
#: Bump on any change to the definition above, to docularity.scoring.grits or to
#: docularity.scoring.grits_tables.
VERSION: Final = "1.0.0"


def applies(reference: TableReference) -> bool:
    return reference.n_cells > 0


def score(
    reference: TableReference,
    reference_grids: Sequence[TableGrids],
    tables: Sequence[Layout],
) -> TableScores | None:
    """GriTS-Top of every reference table; None where the metric does not apply."""
    if not applies(reference):
        return None
    return score_tables(reference, reference_grids, tables, topology_grits, same_topology)
