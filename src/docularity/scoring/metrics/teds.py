"""``teds``: Tree Edit Distance-based Similarity, as the official code computes it (ADR 0039).

Definition (scorer version 1.0.0)
---------------------------------
TEDS of X. Zhong, E. ShafieiBavani and A. Jimeno Yepes, "Image-based table
recognition: data, model, and evaluation" (ECCV 2020, arXiv:1911.10683), as
PubTabNet's official code computes it (github.com/ibm-aur-nlp/PubTabNet at 8ffde90,
``src/metric.py``; S15-Q10): :mod:`docularity.scoring.teds_core`. On tables read
without header or body sections, rows and cells as written, cell content as
normalized characters with formatting dropped, and paired as slice 1 pairs tables:
:mod:`docularity.scoring.teds_reading` (S15-Q5 (b), S15-Q6 (a)).

A document's result is one value per reference table, in the reference's order (0
for a table without partner), and the number of output tables without partner.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Final

from docularity.corpus.tree import Table
from docularity.scoring.grid import Layout
from docularity.scoring.reference import TableReference
from docularity.scoring.teds_reading import TableValues, score_document

NAME: Final = "teds"
#: Bump on any change to the definition, to docularity.scoring.teds_core,
#: docularity.scoring.teds_reading or docularity.scoring.tables.
VERSION: Final = "1.0.0"


def applies(reference: TableReference) -> bool:
    return len(reference.tables) > 0


def score(
    reference: TableReference, written: Sequence[Table], tables: Sequence[Layout]
) -> TableValues | None:
    """The document's values; None if the metric does not apply."""
    return score_document(reference, written, tables, structure=False)
