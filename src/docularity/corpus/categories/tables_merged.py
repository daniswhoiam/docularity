"""Category ``tables-merged``: documents with tables that merge cells.

The documents look like those of ``tables-simple`` (see :mod:`.table_blocks`),
but every document has at least one table built around one way of merging
cells, and often merges more: a label over a group of columns, a first column
naming groups of rows, a full-width row before each group, equal values merged
down a column or across a row, a note standing for several cells, a block of
2 x 2 cells or more, merged cells left empty. The other tables of a document
merge cells or not, so merged and plain tables stand side by side.

Which merge a document's main table is built around rotates with the
document's index through :data:`FEATURED`, so every 25 consecutive documents
show each of them at least twice whatever the seed. One document in 25
instead has a timetable whose lunch break spans two time slots in every column,
which leaves a row covered entirely from above: a real construct, and a rare
one.
"""

from __future__ import annotations

from typing import Final

from docularity.corpus.categories.base import BuiltDocument, document_tags
from docularity.corpus.categories.table_blocks import (
    GENRE_MERGES,
    GENRES,
    Genre,
    MergeKind,
    TableSpec,
    compose_table_document,
    plan_table_document,
    table_genres,
)
from docularity.rng import Rng

FEATURED: Final[tuple[MergeKind, ...]] = (
    "group-header",
    "category-column",
    "note",
    "column-runs",
    "category-rows",
    "block",
    "row-runs",
    "empty",
)
#: Document ``i`` features the covered row instead when ``i % COVERED_ROW_EVERY``
#: is :data:`COVERED_ROW_AT`.
COVERED_ROW_EVERY: Final = 25
COVERED_ROW_AT: Final = 13
#: Share of the further tables of a document that merge cells too.
OTHER_MERGED_SHARE: Final = 0.5


def featured_merge(index: int) -> MergeKind:
    """The merge the main table of document ``index`` is built around."""
    if index % COVERED_ROW_EVERY == COVERED_ROW_AT:
        return "double-row"
    return FEATURED[index % len(FEATURED)]


def build_tables_merged(rng: Rng, index: int) -> BuiltDocument:
    """Build tables-merged document number ``index`` from its own stream ``rng``."""
    plan = plan_table_document(rng.derive("plan"))
    featured = featured_merge(index)
    pick = rng.derive("featured")
    position = pick.below(plan.tables)
    candidates: list[Genre] = [genre for genre in GENRES if featured in GENRE_MERGES[genre]]
    primary = pick.choice(candidates)
    genres = table_genres(rng.derive("genres"), plan.tables, primary, position)
    specs = [
        _spec(rng.derive("merged", i), genre, featured if i == position else None)
        for i, genre in enumerate(genres)
    ]
    tree = compose_table_document(rng.derive("document"), plan, specs)
    return BuiltDocument(tree=tree, tags=document_tags(tree))


def _spec(rng: Rng, genre: Genre, featured: MergeKind | None) -> TableSpec:
    if featured is not None:
        return TableSpec(genre, merged=True, featured=featured)
    merged = bool(GENRE_MERGES[genre]) and rng.chance(OTHER_MERGED_SHARE)
    return TableSpec(genre, merged=merged)
