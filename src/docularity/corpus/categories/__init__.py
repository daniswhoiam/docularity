"""Corpus categories (SPEC 3.2) and the registry of their builders.

The eight categories are fixed by the spec, in this order. Each one has a
builder ``(rng, index) -> BuiltDocument``. The registry holds exactly the
categories of :data:`CATEGORY_ORDER`, so a corpus request can never come out
smaller or differently composed than asked for.
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from docularity.corpus.categories.base import BuiltDocument, CategoryBuilder
from docularity.corpus.categories.deep_headings import build_deep_headings
from docularity.corpus.categories.footnotes import build_footnotes
from docularity.corpus.categories.header_footer import build_header_footer
from docularity.corpus.categories.mixed_long import build_mixed_long
from docularity.corpus.categories.nested_lists import build_nested_lists
from docularity.corpus.categories.prose import build_prose
from docularity.corpus.categories.tables_merged import build_tables_merged
from docularity.corpus.categories.tables_simple import build_tables_simple

__all__ = [
    "CATEGORY_BUILDERS",
    "CATEGORY_ORDER",
    "BuiltDocument",
    "CategoryBuilder",
    "get_builder",
]

CATEGORY_BUILDERS: Final[Mapping[str, CategoryBuilder]] = MappingProxyType(
    {
        "prose": build_prose,
        "deep-headings": build_deep_headings,
        "nested-lists": build_nested_lists,
        "tables-simple": build_tables_simple,
        "tables-merged": build_tables_merged,
        "footnotes": build_footnotes,
        "header-footer": build_header_footer,
        "mixed-long": build_mixed_long,
    }
)

CATEGORY_ORDER: Final[tuple[str, ...]] = tuple(CATEGORY_BUILDERS)


def get_builder(category: str) -> CategoryBuilder:
    """The builder for ``category``; ``ValueError`` for a name that is not a category."""
    builder = CATEGORY_BUILDERS.get(category)
    if builder is None:
        raise ValueError(
            f"unknown corpus category {category!r}; known: {', '.join(CATEGORY_ORDER)}"
        )
    return builder
