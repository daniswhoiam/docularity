"""``teds_s``: TEDS of the table structure alone, as the official code computes it (ADR 0039).

Definition (scorer version 1.0.0)
---------------------------------
``teds`` (:mod:`docularity.scoring.metrics.teds`) with every cell's content emptied on
both sides and nothing else changed: the structure-only mode of PubTabNet's official
code (github.com/ibm-aur-nlp/PubTabNet at 8ffde90, ``src/metric.py``), which is what
the field reports as TEDS-S. The element count, the pairing of tables and the reading
of a table are those of ``teds``; the pairing still reads the cells' text.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Final

from docularity.corpus.tree import Table
from docularity.scoring.grid import Layout
from docularity.scoring.reference import TableReference
from docularity.scoring.teds_reading import TableValues, score_document

NAME: Final = "teds_s"
#: Bump on any change to the definition, to docularity.scoring.teds_core,
#: docularity.scoring.teds_reading or docularity.scoring.tables.
VERSION: Final = "1.0.0"


def applies(reference: TableReference) -> bool:
    return len(reference.tables) > 0


def score(
    reference: TableReference, written: Sequence[Table], tables: Sequence[Layout]
) -> TableValues | None:
    """The document's values; None if the metric does not apply."""
    return score_document(reference, written, tables, structure=True)
