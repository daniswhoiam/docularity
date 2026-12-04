"""Category ``tables-simple``: documents whose point is their tables, without merged cells.

Price lists, event schedules, timetables, measurement series, comparisons,
contact lists, budgets, task lists and fact sheets, with a title, some prose and
sometimes a heading per table (see :mod:`.table_blocks`). Every table is a plain
grid: every cell spans one row and one column. Merged cells are the subject of
``tables-merged``; keeping them out of this category lets a report tell the two
difficulties apart.

The kind of the first table rotates with the document's index, so every 25
consecutive documents contain each kind at least twice whatever the seed;
everything else is drawn from the document's stream.
"""

from __future__ import annotations

from docularity.corpus.categories.base import BuiltDocument, document_tags
from docularity.corpus.categories.table_blocks import (
    GENRES,
    TableSpec,
    compose_table_document,
    plan_table_document,
    table_genres,
)
from docularity.rng import Rng


def build_tables_simple(rng: Rng, index: int) -> BuiltDocument:
    """Build tables-simple document number ``index`` from its own stream ``rng``."""
    plan = plan_table_document(rng.derive("plan"))
    primary = GENRES[index % len(GENRES)]
    genres = table_genres(rng.derive("genres"), plan.tables, primary)
    tree = compose_table_document(
        rng.derive("document"), plan, [TableSpec(genre) for genre in genres]
    )
    return BuiltDocument(tree=tree, tags=document_tags(tree))
