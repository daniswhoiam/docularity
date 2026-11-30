"""Tests for the category registry, the prose builder, inline formatting and tags."""

from __future__ import annotations

import itertools
from collections import Counter
from collections.abc import Iterator
from functools import cache

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from docularity.corpus.build import em, heading, link, para, strong
from docularity.corpus.categories import (
    CATEGORY_BUILDERS,
    CATEGORY_ORDER,
    BuiltDocument,
    CategoryNotImplementedError,
    get_builder,
)
from docularity.corpus.categories.base import document_tags, language_tag, word_count
from docularity.corpus.categories.inline import format_text
from docularity.corpus.categories.prose import build_prose
from docularity.corpus.content import detect_language
from docularity.corpus.content.links import href
from docularity.corpus.content.stress import text_problems
from docularity.corpus.tree import (
    DocTree,
    Emphasis,
    Heading,
    Inline,
    Link,
    Paragraph,
    RenderHints,
    Strong,
    Text,
    inline_text,
    iter_inlines,
)
from docularity.rng import Rng

POPULATION = 300


@cache
def population() -> tuple[BuiltDocument, ...]:
    return tuple(
        build_prose(Rng.from_labels("docularity-corpus", 2026, "prose", index), index)
        for index in range(POPULATION)
    )


def _share(predicate_hits: int) -> float:
    return predicate_hits / POPULATION


def _paragraphs(tree: DocTree) -> list[Paragraph]:
    return [block for block in tree.blocks if isinstance(block, Paragraph)]


def _headings(tree: DocTree) -> list[Heading]:
    return [block for block in tree.blocks if isinstance(block, Heading)]


def _all_inlines(tree: DocTree) -> Iterator[Inline]:
    for block in tree.blocks:
        assert isinstance(block, Heading | Paragraph)
        yield from iter_inlines(block.inlines)


def _siblings(tree: DocTree) -> Iterator[tuple[Inline, ...]]:
    """Every inline sequence (block level and inside containers)."""
    for block in tree.blocks:
        assert isinstance(block, Heading | Paragraph)
        yield block.inlines
        for inline in iter_inlines(block.inlines):
            if isinstance(inline, Emphasis | Strong | Link):
                yield inline.inlines


def tree_of(*blocks: Heading | Paragraph, title_style: bool = False) -> DocTree:
    return DocTree(schema_version="1", blocks=blocks, render=RenderHints(title_style=title_style))


# --------------------------------------------------------------------------
# Registry
# --------------------------------------------------------------------------


def test_category_order_is_the_spec_order() -> None:
    assert CATEGORY_ORDER == (
        "prose",
        "deep-headings",
        "nested-lists",
        "tables-simple",
        "tables-merged",
        "footnotes",
        "header-footer",
        "mixed-long",
    )


def test_only_prose_is_implemented_in_m0() -> None:
    assert set(CATEGORY_BUILDERS) == {"prose"}
    assert get_builder("prose") is build_prose


@pytest.mark.parametrize("category", CATEGORY_ORDER[1:])
def test_known_but_unimplemented_categories_refuse(category: str) -> None:
    with pytest.raises(CategoryNotImplementedError) as caught:
        get_builder(category)
    assert isinstance(caught.value, NotImplementedError)
    assert category in str(caught.value)
    assert "M2" in str(caught.value)
    assert caught.value.category == category


def test_unknown_category_is_a_value_error() -> None:
    with pytest.raises(ValueError, match="unknown corpus category 'poetry'"):
        get_builder("poetry")


# --------------------------------------------------------------------------
# Determinism
# --------------------------------------------------------------------------


def test_same_stream_same_document() -> None:
    first = build_prose(Rng.from_labels("x", 1), 0)
    again = build_prose(Rng.from_labels("x", 1), 0)
    assert first == again


def test_documents_differ() -> None:
    trees = [built.tree for built in population()]
    assert len({tree.model_dump_json() for tree in trees}) == len(trees)


# --------------------------------------------------------------------------
# Structure
# --------------------------------------------------------------------------


def test_heading_structure_rules() -> None:
    """Either a level-1 title first and up to four level-2 sections, or up to
    four level-1 sections and no title. Never anything deeper."""
    for built in population():
        tree = built.tree
        levels = [heading.level for heading in _headings(tree)]
        if 2 in levels or tree.render.title_style:
            first = tree.blocks[0]
            assert isinstance(first, Heading)
            assert first.level == 1
            assert levels[1:] == [2] * (len(levels) - 1)
            assert len(levels) - 1 <= 4
        else:
            assert set(levels) <= {1}
            assert len(levels) <= 4
        assert _paragraphs(tree)
        assert isinstance(tree.blocks[-1], Paragraph)


def test_heading_shares() -> None:
    trees = [built.tree for built in population()]
    headingless = sum(1 for tree in trees if not _headings(tree))
    assert 0.12 < _share(headingless) < 0.28
    titled = [tree for tree in trees if 2 in {h.level for h in _headings(tree)}]
    styled = sum(1 for tree in titled if tree.render.title_style)
    assert 0.35 < styled / len(titled) < 0.65


def test_language_shares() -> None:
    tags = Counter(tag for built in population() for tag in built.tags if tag.startswith("lang:"))
    assert 0.32 < _share(tags["lang:de"]) < 0.48
    assert 0.32 < _share(tags["lang:en"]) < 0.48
    assert 0.12 < _share(tags["lang:mixed"]) < 0.28


def test_length_shares_and_range() -> None:
    tags = Counter(tag for built in population() for tag in built.tags if tag.startswith("length:"))
    assert 0.45 < _share(tags["length:short"]) < 0.65
    assert 0.22 < _share(tags["length:medium"]) < 0.38
    assert 0.08 < _share(tags["length:long"]) < 0.22
    counts = [word_count(built.tree) for built in population()]
    assert min(counts) >= 150
    assert max(counts) <= 9600


def test_paragraph_languages_match_the_language_tag() -> None:
    for built in population():
        found = {detect_language(inline_text(p.inlines)) for p in _paragraphs(built.tree)}
        assert None not in found
        (lang_tag,) = [tag for tag in built.tags if tag.startswith("lang:")]
        expected = {"lang:de": {"de"}, "lang:en": {"en"}, "lang:mixed": {"de", "en"}}[lang_tag]
        assert found == expected


def test_generated_text_is_clean() -> None:
    for built in population():
        for block in built.tree.blocks:
            assert isinstance(block, Heading | Paragraph)
            text = inline_text(block.inlines)
            assert text_problems(text) == [], text


def test_plain_typography_documents_exist() -> None:
    plain = [
        built
        for built in population()
        if "feature:typographic-quotes" not in built.tags and "feature:nbsp" not in built.tags
    ]
    assert 0.1 < _share(len(plain)) < 0.35


# --------------------------------------------------------------------------
# Inline formatting
# --------------------------------------------------------------------------


def test_formatting_variety_across_the_population() -> None:
    strong_before_comma = leading_space = trailing_space = 0
    strong_in_link = emphasis_in_strong = 0
    schemes: Counter[str] = Counter()
    for built in population():
        for run in _siblings(built.tree):
            for before, after in itertools.pairwise(run):
                if (
                    isinstance(before, Strong)
                    and isinstance(after, Text)
                    and after.text.startswith(",")
                ):
                    strong_before_comma += 1
        for inline in _all_inlines(built.tree):
            if isinstance(inline, Emphasis | Strong | Link):
                text = inline_text(inline.inlines)
                leading_space += text.startswith(" ")
                trailing_space += text.endswith(" ")
            if isinstance(inline, Link):
                schemes[inline.href.split(":", 1)[0]] += 1
                strong_in_link += any(
                    isinstance(child, Strong) for child in iter_inlines(inline.inlines)
                )
            if isinstance(inline, Strong):
                emphasis_in_strong += any(
                    isinstance(child, Emphasis) for child in iter_inlines(inline.inlines)
                )
    assert strong_before_comma > 0
    assert leading_space > 0
    assert trailing_space > 0
    assert strong_in_link > 0
    assert emphasis_in_strong > 0
    assert set(schemes) == {"http", "https", "mailto"}


def test_link_text_is_visible_words() -> None:
    for built in population():
        for inline in _all_inlines(built.tree):
            if not isinstance(inline, Link):
                continue
            text = inline_text(inline.inlines)
            assert any(char.isalpha() for char in text)
            assert text == text.strip()
            assert inline.href not in text
            assert "://" not in text
            assert not any(isinstance(child, Link) for child in iter_inlines(inline.inlines))


def test_some_documents_have_no_formatting_at_all() -> None:
    plain = [
        built
        for built in population()
        if not any(isinstance(i, Emphasis | Strong | Link) for i in _all_inlines(built.tree))
    ]
    assert plain


@settings(max_examples=200, deadline=None)
@given(
    words=st.lists(
        st.sampled_from(
            ["Haus", "Grüße,", "„Zitat“", "end.", "–", "👍\U0001f3fd", "5\u00a0kg", "x;", "a"]
        ),
        min_size=1,
        max_size=30,
    ),
    seed=st.integers(min_value=0, max_value=2**64 - 1),
    span_count=st.integers(min_value=0, max_value=6),
)
def test_format_text_never_changes_the_visible_text(
    words: list[str], seed: int, span_count: int
) -> None:
    text = " ".join(words)
    result = format_text(
        Rng(seed),
        text,
        span_count=span_count,
        kinds=[
            ("emphasis", 1),
            ("strong", 1),
            ("strong-emphasis", 1),
            ("link", 1),
            ("link-strong", 1),
        ],
        href=href,
    )
    assert inline_text(result) == text
    formatted = [inline for inline in result if not isinstance(inline, Text)]
    assert len(formatted) <= span_count
    for inline in iter_inlines(result):
        if isinstance(inline, Text):
            assert inline.text


def test_format_text_rejects_negative_span_counts() -> None:
    with pytest.raises(ValueError, match="span_count"):
        format_text(Rng(0), "Text", span_count=-1, kinds=[("strong", 1)], href=href)


# --------------------------------------------------------------------------
# Tags come from the finished tree
# --------------------------------------------------------------------------


GERMAN = "Das Team hat den Bericht über die Inventur vorgelegt und ist zufrieden."
ENGLISH = "The team has presented its report on the inventory and is happy."


def test_tags_of_a_plain_german_document() -> None:
    tree = tree_of(para(GERMAN))
    assert document_tags(tree) == ("lang:de", "length:short")


def test_feature_tags_reflect_what_is_in_the_tree() -> None:
    tree = tree_of(
        heading(1, "Titel"),
        para(
            "Ein ",
            strong("fetter"),
            " und ",
            em("kursiver"),
            " Satz mit dem ",
            link("https://example.org/", "Link"),
            " 👍\U0001f3fd.",
        ),
        para(f"„Zitat“ mit 5\u00a0kg und 5 * 3 für die Liste. {ENGLISH}"),
        heading(2, "Abschnitt"),
        para(ENGLISH),
        title_style=True,
    )
    assert document_tags(tree) == (
        "feature:emoji",
        "feature:emphasis",
        "feature:headings",
        "feature:links",
        "feature:markdown-chars",
        "feature:nbsp",
        "feature:strong",
        "feature:title-style",
        "feature:typographic-quotes",
        "lang:mixed",
        "length:short",
    )


def test_headings_do_not_decide_the_language() -> None:
    tree = tree_of(heading(1, "The plan for the year"), para(GERMAN))
    assert language_tag(tree) == "lang:de"


def test_language_tag_needs_detectable_text() -> None:
    with pytest.raises(ValueError, match="language"):
        language_tag(tree_of(para("12 345 678")))


def test_length_tag_boundaries() -> None:
    def tags_for(words: int) -> tuple[str, ...]:
        return document_tags(tree_of(para(" ".join(["und"] * words))))

    assert "length:short" in tags_for(899)
    assert "length:medium" in tags_for(900)
    assert "length:medium" in tags_for(2999)
    assert "length:long" in tags_for(3000)


def test_builder_tags_equal_recomputed_tags() -> None:
    for built in population():
        assert built.tags == document_tags(built.tree)
        assert list(built.tags) == sorted(built.tags)
        assert sum(tag.startswith("lang:") for tag in built.tags) == 1
        assert sum(tag.startswith("length:") for tag in built.tags) == 1
