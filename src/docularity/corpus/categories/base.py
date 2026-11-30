"""What every category builder returns, and the tags computed from it.

Tags describe the *finished* tree, never the builder's plan: a document is
tagged ``feature:links`` only if its tree really contains a link, and its
language and length tags are measured on its text. A tag that the tree does
not back would mislead every per-tag breakdown built on it.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Final

from docularity.corpus.content import Language, detect_language
from docularity.corpus.content.stress import (
    contains_emoji,
    contains_markdown_char,
    contains_no_break_space,
    contains_typographic_quote,
)
from docularity.corpus.tree import (
    AnyBlock,
    DocTree,
    Emphasis,
    Heading,
    Inline,
    Link,
    Strong,
    inline_text,
    iter_inline_runs,
    iter_inlines,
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


def document_tags(tree: DocTree) -> tuple[str, ...]:
    """Sorted tags for ``tree``: language, length and the features it really has."""
    runs = list(_all_runs(tree))
    inlines = [inline for run in runs for inline in iter_inlines(run)]
    text = "\n".join(inline_text(run) for run in runs)
    tags = {language_tag(tree), length_tag(word_count(tree))}
    features = {
        "title-style": tree.render.title_style,
        "headings": any(isinstance(block, Heading) for block in tree.blocks),
        "links": any(isinstance(inline, Link) for inline in inlines),
        "emphasis": any(isinstance(inline, Emphasis) for inline in inlines),
        "strong": any(isinstance(inline, Strong) for inline in inlines),
        "emoji": contains_emoji(text),
        "nbsp": contains_no_break_space(text),
        "typographic-quotes": contains_typographic_quote(text),
        "markdown-chars": contains_markdown_char(text),
    }
    tags.update(f"feature:{name}" for name, present in features.items() if present)
    return tuple(sorted(tags))
