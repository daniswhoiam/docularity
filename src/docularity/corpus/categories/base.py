"""What every category builder returns, and the tags computed from it.

Tags describe the *finished* tree, never the builder's plan: a document is
tagged ``feature:links`` only if its tree really contains a link, and its
language and length tags are measured on its text. A tag that the tree does
not back would mislead every per-tag breakdown built on it. Structural
features are found wherever they occur: a list inside a table cell makes a
document ``feature:lists``, an ordered sublist under a bulleted list makes it
``feature:ordered-lists``.

Two tags name rare constructs, so that a breakdown by tag can show them:
``feature:skipped-heading-level`` for a heading more than one level below the
heading before it, and ``feature:covered-rows`` for a table row that has no
cell of its own because row spans from above cover all of it.

``feature:emoji`` means pictographs, text that shows as an emoji picture
(:func:`~docularity.corpus.content.stress.contains_pictograph`); the check
marks and crosses of a yes/no column show as text and do not count (Q57).
``feature:footnote-after-digit`` marks a document with a footnote reference
directly after a digit (:func:`references_after_digits`), a deliberate and
rare stress case.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from typing import Final

from docularity.corpus.content import Language, detect_language
from docularity.corpus.content.stress import (
    contains_markdown_char,
    contains_no_break_space,
    contains_pictograph,
    contains_typographic_quote,
)
from docularity.corpus.tree import (
    AnyBlock,
    DocTree,
    Emphasis,
    FootnoteRef,
    Heading,
    Inline,
    Link,
    ListBlock,
    Strong,
    Table,
    Text,
    cell_blocks,
    inline_text,
    iter_inline_runs,
    iter_inlines,
    list_depth,
)
from docularity.rng import Rng

#: Word-count boundaries of the length tags. At roughly 450 words per page,
#: short is under two pages, medium up to about six and a half, long beyond.
SHORT_MAX_WORDS: Final = 899
MEDIUM_MAX_WORDS: Final = 2999


@dataclass(frozen=True, slots=True)
class BuiltDocument:
    tree: DocTree
    tags: tuple[str, ...]


type CategoryBuilder = Callable[[Rng, int], BuiltDocument]
"""Builds document number ``index`` of a category from its own random stream."""


def _all_blocks(tree: DocTree) -> Iterator[tuple[AnyBlock, ...]]:
    yield tree.blocks
    for footnote in tree.footnotes:
        yield footnote.blocks
    for region in tree.regions:
        yield region.blocks


def _all_runs(tree: DocTree) -> Iterator[tuple[Inline, ...]]:
    for blocks in _all_blocks(tree):
        yield from iter_inline_runs(blocks)


def _body_text_runs(tree: DocTree) -> Iterator[tuple[Inline, ...]]:
    """Every run except headings, whose few words say little about the language."""
    for blocks in _all_blocks(tree):
        yield from iter_inline_runs([block for block in blocks if not isinstance(block, Heading)])


def word_count(tree: DocTree) -> int:
    """Whitespace-separated words in all visible text of the tree."""
    return sum(len(inline_text(run).split()) for run in _all_runs(tree))


def length_tag(words: int) -> str:
    if words <= SHORT_MAX_WORDS:
        return "length:short"
    if words <= MEDIUM_MAX_WORDS:
        return "length:medium"
    return "length:long"


def tree_languages(tree: DocTree) -> frozenset[Language]:
    """The languages detected in the tree's non-heading text runs."""
    found: set[Language] = set()
    for run in _body_text_runs(tree):
        language = detect_language(inline_text(run))
        if language is not None:
            found.add(language)
    return frozenset(found)


def language_tag(tree: DocTree) -> str:
    match sorted(tree_languages(tree)):
        case [language]:
            return f"lang:{language}"
        case ["de", "en"]:
            return "lang:mixed"
        case _:
            raise ValueError("the document's language cannot be determined from its text")


def _structure(blocks: Sequence[AnyBlock]) -> Iterator[AnyBlock]:
    """Every block under ``blocks``, the paragraphs and lists inside table cells included."""
    for block in blocks:
        yield block
        if isinstance(block, Table):
            for row in block.rows:
                for cell in row.cells:
                    yield from _structure(cell_blocks(cell))


def heading_levels(blocks: Sequence[AnyBlock]) -> tuple[int, ...]:
    """The levels of the headings among ``blocks``, in order."""
    return tuple(block.level for block in blocks if isinstance(block, Heading))


def level_skips(levels: Sequence[int]) -> tuple[int, ...]:
    """Positions of the headings more than one level below the heading before them."""
    return tuple(index for index in range(1, len(levels)) if levels[index] > levels[index - 1] + 1)


def covered_rows(table: Table) -> tuple[int, ...]:
    """Rows without a cell of their own: every position is covered by a row span from above."""
    grid = table.grid()
    anchored = {placed.row for placed in grid.cells}
    return tuple(row for row in range(grid.n_rows) if row not in anchored)


def _flat(inlines: Sequence[Inline]) -> Iterator[Inline]:
    """The leaves of a run (text and references) in reading order."""
    for inline in inlines:
        if isinstance(inline, Emphasis | Strong | Link):
            yield from _flat(inline.inlines)
        else:
            yield inline


def references_after_digits(blocks: Sequence[AnyBlock]) -> int:
    """How many footnote references follow a digit directly ("944" and its mark).

    An engine that writes the mark as a plain digit turns "944" with mark 1
    into "9441", one wrong number instead of a missing mark; such references
    are kept as deliberate stress, rare and tagged
    (``feature:footnote-after-digit``).
    """
    found = 0
    for run in iter_inline_runs(blocks):
        last = ""
        for inline in _flat(run):
            if isinstance(inline, Text):
                last = inline.text[-1:] or last
            elif isinstance(inline, FootnoteRef):
                found += last.isdigit()
                last = ""
    return found


def _sublists(block: ListBlock) -> Iterator[ListBlock]:
    """``block`` and every list nested under it."""
    yield block
    for item in block.items:
        for sublist in item.sublists:
            yield from _sublists(sublist)


def document_tags(tree: DocTree) -> tuple[str, ...]:
    """Sorted tags for ``tree``: language, length and the features it really has."""
    runs = list(_all_runs(tree))
    inlines = [inline for run in runs for inline in iter_inlines(run)]
    text = "\n".join(inline_text(run) for run in runs)
    blocks = list(_structure(tree.blocks))
    lists = [block for block in blocks if isinstance(block, ListBlock)]
    tables = [block for block in blocks if isinstance(block, Table)]
    cells = [cell for table in tables for row in table.rows for cell in row.cells]
    kinds = {region.kind for region in tree.regions}
    tags = {language_tag(tree), length_tag(word_count(tree))}
    features = {
        "title-style": tree.render.title_style,
        "headings": any(isinstance(block, Heading) for block in tree.blocks),
        "skipped-heading-level": bool(level_skips(heading_levels(tree.blocks))),
        "links": any(isinstance(inline, Link) for inline in inlines),
        "emphasis": any(isinstance(inline, Emphasis) for inline in inlines),
        "strong": any(isinstance(inline, Strong) for inline in inlines),
        "emoji": contains_pictograph(text),
        "nbsp": contains_no_break_space(text),
        "typographic-quotes": contains_typographic_quote(text),
        "markdown-chars": contains_markdown_char(text),
        "lists": bool(lists),
        "ordered-lists": any(sub.ordered for block in lists for sub in _sublists(block)),
        "nested-lists": any(list_depth(block) >= 2 for block in lists),
        "tables": bool(tables),
        "merged-cells": any(cell.rowspan > 1 or cell.colspan > 1 for cell in cells),
        "covered-rows": any(covered_rows(table) for table in tables),
        "footnotes": bool(tree.footnotes),
        "footnote-after-digit": references_after_digits(tree.blocks) > 0,
        "header": "header" in kinds,
        "footer": "footer" in kinds,
    }
    tags.update(f"feature:{name}" for name, present in features.items() if present)
    return tuple(sorted(tags))
