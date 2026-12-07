"""``grits_con``: GriTS-Con, grid table similarity of cell content (S1.5 WP4; ADR 0040).

Definition (scorer version 1.0.0)
---------------------------------
GriTS-Con (Smock, Pesala and Abraham, arXiv 2203.12555) as the official code computes it
(S15-Q10 (a)): two tables are grids in which each position holds the text of the cell that
covers it, a spanning cell's text at every position it covers; rows and columns are aligned
by the factored dynamic programmes; the text similarity of two cells is ``2m / (n1 + n2)``
over characters, m being what the standard library's ``difflib.SequenceMatcher`` matches
with its defaults, and 1 for two empty cells. Precision, recall and F are taken over the
summed similarity (:mod:`docularity.scoring.grits`).

How a document's tables become grids, how they are paired and what a table without a
partner scores is :mod:`docularity.scoring.grits_tables`: one value per reference table, an
unpaired reference table at 0, an unpaired output table counted and not scored. Field-standard
family: no policy tolerance, but for one (S15-Q14): in a document whose ground truth has
footnotes, a marker-shaped element in an output cell is free, and a pair of positions scores
the highest similarity over the output cell's readings (shared with ``teds``).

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
    content_grits,
    same_content,
    score_tables,
)
from docularity.scoring.reference import TableReference

NAME: Final = "grits_con"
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
    """GriTS-Con of every reference table; None where the metric does not apply."""
    if not applies(reference):
        return None
    return score_tables(reference, reference_grids, tables, content_grits, same_content)
