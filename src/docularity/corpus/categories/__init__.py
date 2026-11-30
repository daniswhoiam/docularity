"""Corpus categories (SPEC 3.2) and the registry of their builders.

The eight categories are fixed by the spec, in this order. Each one gets a
builder ``(rng, index) -> BuiltDocument``; categories whose builder has not
been written yet are known but refuse to build, so a corpus request can never
silently come out smaller or differently composed than asked for.
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from docularity.corpus.categories.base import BuiltDocument, CategoryBuilder
from docularity.corpus.categories.prose import build_prose

__all__ = [
    "CATEGORY_BUILDERS",
    "CATEGORY_ORDER",
    "BuiltDocument",
    "CategoryBuilder",
    "CategoryNotImplementedError",
    "get_builder",
]

CATEGORY_ORDER: Final[tuple[str, ...]] = (
    "prose",
    "deep-headings",
    "nested-lists",
    "tables-simple",
    "tables-merged",
    "footnotes",
    "header-footer",
    "mixed-long",
)

CATEGORY_BUILDERS: Final[Mapping[str, CategoryBuilder]] = MappingProxyType({"prose": build_prose})


class CategoryNotImplementedError(NotImplementedError):
    """A category of the corpus design whose builder does not exist yet."""

    def __init__(self, category: str) -> None:
        implemented = ", ".join(name for name in CATEGORY_ORDER if name in CATEGORY_BUILDERS)
        super().__init__(
            f"corpus category {category!r} is not implemented yet: it arrives in milestone M2 "
            f"(implemented now: {implemented})"
        )
        self.category = category


def get_builder(category: str) -> CategoryBuilder:
    """The builder for ``category``.

    Raises ``ValueError`` for a name that is not a category at all and
    :class:`CategoryNotImplementedError` for a known category without a
    builder yet.
    """
    if category not in CATEGORY_ORDER:
        raise ValueError(
            f"unknown corpus category {category!r}; known: {', '.join(CATEGORY_ORDER)}"
        )
    builder = CATEGORY_BUILDERS.get(category)
    if builder is None:
        raise CategoryNotImplementedError(category)
    return builder
