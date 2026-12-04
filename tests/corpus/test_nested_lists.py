"""The nested-lists category: documents whose point is their lists.

Every rule is measured on the finished trees, never assumed from the builder's
plan: each document has at least two lists and one nested at least two levels
deep; across the category bulleted and numbered lists nest under each other
both ways, depths 1 to 4 occur, lists run from two items to twenty and more and
items from one word to several sentences; two lists in a row stay two visible
lists; and no item text starts with something a reader would take for a list
marker.
"""

from __future__ import annotations

import hashlib
import itertools
import os
import re
import string
import subprocess
import sys
from collections import Counter
from collections.abc import Iterator, Sequence
from functools import cache
from typing import Final

import pytest

from docularity.canonical import pretty_json
from docularity.corpus.build import heading, para
from docularity.corpus.categories.base import (
    BuiltDocument,
    document_tags,
    tree_languages,
    word_count,
)
from docularity.corpus.categories.nested_lists import (
    CHARS_PER_INDENT,
    CHARS_PER_LINE,
    GROUP_SIZES,
    KIND_MAX_DEPTH,
    LINES_PER_PAGE,
    MAX_DEPTH,
    MAX_SECTIONS,
    PARAGRAPH_SPACING,
    SUBLIST_SIZES,
    TOP_SIZES,
    ItemDeck,
    NestedListsPlan,
    SentenceDeck,
    TextStyle,
    build_list,
    build_list_section,
    build_nested_lists,
    estimated_lines,
    item_role,
    plan_nested_lists,
)
from docularity.corpus.content import (
    LANGUAGES,
    MARKDOWN_SENTENCE_RATE,
    POOLS,
    Language,
    fill,
    language_scores,
    template_slots,
)
from docularity.corpus.content.lists import (
    LIST_KINDS,
    LIST_VOCABULARIES,
    ListKind,
    ListVocabulary,
    starts_like_marker,
)
from docularity.corpus.content.stress import (
    contains_emoji,
    contains_markdown_char,
    contains_no_break_space,
    contains_typographic_quote,
    plain_typography,
    text_problems,
)
from docularity.corpus.generator import document_rng
from docularity.corpus.producers import PythonDocxProducer
from docularity.corpus.tree import (
    Block,
    DocTree,
    Emphasis,
    Heading,
    Inline,
    Link,
    ListBlock,
    ListItem,
    Paragraph,
    Strong,
    Text,
    inline_text,
    iter_inline_runs,
    iter_inlines,
    list_depth,
)
from docularity.rng import Rng
from support.docx_text import assert_matches_tree, read_package

CATEGORY: Final = "nested-lists"
SEED: Final = 2026
OTHER_SEEDS: Final = (7, 99991)
CORPUS_SIZE: Final = 25
POPULATION: Final = 200
WORDS_PER_PAGE: Final = 450
PRODUCER: Final = PythonDocxProducer()

_FORMATTER: Final = string.Formatter()
_SENTENCE_END: Final = re.compile(r"[.!?…](?=\s|$)")


# --------------------------------------------------------------------------
# Documents and what they contain
# --------------------------------------------------------------------------


@cache
def documents(seed: int, count: int) -> tuple[BuiltDocument, ...]:
    return tuple(
        build_nested_lists(document_rng(seed, CATEGORY, index), index) for index in range(count)
    )


def corpus() -> tuple[BuiltDocument, ...]:
    """The 25 documents the generator makes for seed 2026."""
    return documents(SEED, CORPUS_SIZE)


def population() -> tuple[BuiltDocument, ...]:
    """200 documents for seed 2026: enough to measure the category's distributions."""
    return documents(SEED, POPULATION)


@cache
def plans() -> tuple[NestedListsPlan, ...]:
    return tuple(
        plan_nested_lists(document_rng(SEED, CATEGORY, index).derive("plan"))
        for index in range(POPULATION)
    )


def share(hits: int, total: int = POPULATION) -> float:
    return hits / total


def top_lists(tree: DocTree) -> list[ListBlock]:
    return [block for block in tree.blocks if isinstance(block, ListBlock)]


def nested(block: ListBlock, level: int = 0) -> Iterator[tuple[ListBlock, int]]:
    """``block`` and every list under it, with their nesting level (0 for ``block``)."""
    yield block, level
    for item in block.items:
        for sublist in item.sublists:
            yield from nested(sublist, level + 1)


def all_lists(tree: DocTree) -> Iterator[tuple[ListBlock, int]]:
    for block in top_lists(tree):
        yield from nested(block)


def items(tree: DocTree) -> Iterator[tuple[ListItem, int]]:
    for block, level in all_lists(tree):
        for item in block.items:
            yield item, level


def item_texts(tree: DocTree) -> Iterator[str]:
    for item, _ in items(tree):
        yield inline_text(item.inlines)


def parent_child_kinds(tree: DocTree) -> set[tuple[bool, bool]]:
    """(parent ordered, child ordered) for every list nested directly under another."""
    return {
        (block.ordered, sublist.ordered)
        for block, _ in all_lists(tree)
        for item in block.items
        for sublist in item.sublists
    }


def adjacent_lists(tree: DocTree) -> Iterator[tuple[ListBlock, ListBlock]]:
    """Lists that follow one another directly: in the body, or as sibling sublists."""
    for before, after in itertools.pairwise(tree.blocks):
        if isinstance(before, ListBlock) and isinstance(after, ListBlock):
            yield before, after
    for item, _ in items(tree):
        yield from itertools.pairwise(item.sublists)


def neighbours(tree: DocTree) -> Iterator[tuple[Block, Block]]:
    yield from itertools.pairwise(tree.blocks)


def deepest(tree: DocTree) -> int:
    return max(list_depth(block) for block in top_lists(tree))


def headings(tree: DocTree) -> list[Heading]:
    return [block for block in tree.blocks if isinstance(block, Heading)]


def sentence_count(text: str) -> int:
    return len(_SENTENCE_END.findall(text))


def item_inlines(tree: DocTree) -> Iterator[Inline]:
    for item, _ in items(tree):
        yield from iter_inlines(item.inlines)


def runs(tree: DocTree) -> Iterator[tuple[Inline, ...]]:
    yield from iter_inline_runs(tree.blocks)


def language_of(built: BuiltDocument) -> str:
    (tag,) = [tag for tag in built.tags if tag.startswith("lang:")]
    return tag.removeprefix("lang:")


# --------------------------------------------------------------------------
# Determinism
# --------------------------------------------------------------------------


def test_same_stream_same_document() -> None:
    first = build_nested_lists(Rng.from_labels("x", 1), 0)
    again = build_nested_lists(Rng.from_labels("x", 1), 0)
    assert first == again
    assert pretty_json(first.tree) == pretty_json(again.tree)


def test_documents_differ() -> None:
    trees = [built.tree for built in population()]
    assert len({tree.model_dump_json() for tree in trees}) == len(trees)


_DIGEST_SCRIPT: Final = """
import hashlib
from docularity.canonical import pretty_json
from docularity.corpus.categories.nested_lists import build_nested_lists
from docularity.corpus.generator import document_rng
digest = hashlib.sha256()
for index in range(25):
    built = build_nested_lists(document_rng(2026, "nested-lists", index), index)
    digest.update(pretty_json(built.tree).encode("utf-8"))
    digest.update(repr(built.tags).encode("utf-8"))
print(digest.hexdigest())
"""


def _digest(built_documents: Sequence[BuiltDocument]) -> str:
    digest = hashlib.sha256()
    for built in built_documents:
        digest.update(pretty_json(built.tree).encode("utf-8"))
        digest.update(repr(built.tags).encode("utf-8"))
    return digest.hexdigest()


@pytest.mark.parametrize("hash_seed", ["0", "4242"])
def test_trees_do_not_depend_on_the_hash_seed(hash_seed: str) -> None:
    env = {**os.environ, "PYTHONHASHSEED": hash_seed}
    completed = subprocess.run(
        [sys.executable, "-c", _DIGEST_SCRIPT],
        capture_output=True,
        text=True,
        env=env,
        check=True,
        timeout=300,
    )
    assert completed.stdout.strip() == _digest(corpus())


# --------------------------------------------------------------------------
# Valid trees that the producer renders faithfully
# --------------------------------------------------------------------------


@pytest.mark.parametrize("seed", [SEED, *OTHER_SEEDS])
def test_documents_are_valid_and_render_faithfully(seed: int) -> None:
    for built in documents(seed, CORPUS_SIZE):
        tree = built.tree
        assert DocTree.model_validate(tree.model_dump(mode="json")) == tree
        package = read_package(PRODUCER.render(tree))
        assert_matches_tree(tree, package)


def test_rendering_is_byte_identical() -> None:
    for built in corpus()[:5]:
        assert PRODUCER.render(built.tree) == PRODUCER.render(built.tree)


# --------------------------------------------------------------------------
# The defining feature, in every document
# --------------------------------------------------------------------------


@pytest.mark.parametrize("seed", [SEED, *OTHER_SEEDS])
def test_every_document_has_two_lists_and_one_nested_two_levels(seed: int) -> None:
    for built in documents(seed, CORPUS_SIZE):
        assert len(top_lists(built.tree)) >= 2
        assert deepest(built.tree) >= 2
        assert deepest(built.tree) <= MAX_DEPTH


def test_the_population_keeps_the_defining_feature() -> None:
    for built, plan in zip(population(), plans(), strict=True):
        assert len(top_lists(built.tree)) >= 2
        assert deepest(built.tree) == plan.max_depth
        assert 2 <= deepest(built.tree) <= MAX_DEPTH == 5
        assert {"feature:lists", "feature:nested-lists"} <= set(built.tags)


# --------------------------------------------------------------------------
# Variety across the category
# --------------------------------------------------------------------------


@pytest.mark.parametrize("seed", [SEED, *OTHER_SEEDS])
def test_both_kinds_of_list_nest_under_each_other_both_ways(seed: int) -> None:
    built_documents = documents(seed, CORPUS_SIZE)
    kinds = {block.ordered for built in built_documents for block in top_lists(built.tree)}
    assert kinds == {True, False}
    pairs = set[tuple[bool, bool]]().union(
        *(parent_child_kinds(built.tree) for built in built_documents)
    )
    assert pairs == {(True, True), (True, False), (False, True), (False, False)}


def test_mixed_nesting_shares() -> None:
    numbered_under_bulleted = sum(
        (False, True) in parent_child_kinds(built.tree) for built in population()
    )
    bulleted_under_numbered = sum(
        (True, False) in parent_child_kinds(built.tree) for built in population()
    )
    assert 0.4 < share(numbered_under_bulleted) < 0.85
    assert 0.55 < share(bulleted_under_numbered) < 0.92


@pytest.mark.parametrize("seed", [SEED, *OTHER_SEEDS])
def test_depths_one_to_four_occur_and_three_in_a_quarter(seed: int) -> None:
    built_documents = documents(seed, CORPUS_SIZE)
    depths = {list_depth(block) for built in built_documents for block in top_lists(built.tree)}
    assert {1, 2, 3, 4} <= depths <= {1, 2, 3, 4, 5}
    deep = sum(deepest(built.tree) >= 3 for built in built_documents)
    assert share(deep, CORPUS_SIZE) >= 0.25


def test_depth_distribution() -> None:
    counts = Counter(deepest(built.tree) for built in population())
    assert set(counts) == {2, 3, 4, 5}
    assert 0.3 < share(counts[2]) < 0.55
    assert 0.45 < share(counts[3] + counts[4] + counts[5]) < 0.72
    assert 0.03 < share(counts[5]) < 0.16


@pytest.mark.parametrize("seed", [SEED, *OTHER_SEEDS])
def test_list_sizes_run_from_two_items_to_twenty_and_more(seed: int) -> None:
    sizes = [
        len(block.items)
        for built in documents(seed, CORPUS_SIZE)
        for block in top_lists(built.tree)
    ]
    assert min(sizes) == 2
    assert max(sizes) >= 20
    assert max(sizes) <= 30


def test_long_lists_are_a_minority() -> None:
    long = sum(
        any(len(block.items) >= 20 for block in top_lists(built.tree)) for built in population()
    )
    assert 0.1 < share(long) < 0.45


@pytest.mark.parametrize("seed", [SEED, *OTHER_SEEDS])
def test_items_run_from_one_word_to_several_sentences(seed: int) -> None:
    texts = [text for built in documents(seed, CORPUS_SIZE) for text in item_texts(built.tree)]
    assert any(len(text.split()) == 1 for text in texts)
    assert any(sentence_count(text) >= 3 and len(text.split()) >= 15 for text in texts)
    lengths = Counter(min(len(text.split()), 30) // 5 for text in texts)
    assert len(lengths) >= 4


@pytest.mark.parametrize("seed", [SEED, *OTHER_SEEDS])
def test_some_items_carry_formatting_links_and_unicode_stress(seed: int) -> None:
    built_documents = documents(seed, CORPUS_SIZE)
    inlines = [inline for built in built_documents for inline in item_inlines(built.tree)]
    assert any(isinstance(inline, Strong) for inline in inlines)
    assert any(isinstance(inline, Emphasis) for inline in inlines)
    assert any(isinstance(inline, Link) for inline in inlines)
    texts = [text for built in built_documents for text in item_texts(built.tree)]
    assert any(contains_no_break_space(text) for text in texts)
    assert any(contains_typographic_quote(text) for text in texts)
    assert any(contains_emoji(text) for text in texts)
    assert any(char in text for text in texts for char in "äöüÄÖÜß")


def test_formatting_is_common_but_not_universal() -> None:
    formatted = sum(
        any(isinstance(inline, Emphasis | Strong | Link) for inline in item_inlines(built.tree))
        for built in population()
    )
    linked = sum(
        any(isinstance(inline, Link) for inline in item_inlines(built.tree))
        for built in population()
    )
    assert 0.55 < share(formatted) < 0.95
    assert 0.2 < share(linked) < 0.7


@pytest.mark.parametrize("seed", [SEED, *OTHER_SEEDS])
def test_two_lists_in_a_row_occur_and_stay_two_lists(seed: int) -> None:
    pairs = [pair for built in documents(seed, CORPUS_SIZE) for pair in adjacent_lists(built.tree)]
    assert pairs
    assert {(a.ordered, b.ordered) for a, b in pairs} >= {(True, False), (False, True)}


def test_adjacent_lists_are_never_both_bulleted() -> None:
    """Two bulleted lists in a row render as one list: the boundary would be invisible."""
    for seed, count in ((SEED, POPULATION), *((seed, CORPUS_SIZE) for seed in OTHER_SEEDS)):
        for built in documents(seed, count):
            for before, after in adjacent_lists(built.tree):
                assert before.ordered or after.ordered


def test_share_of_documents_with_two_lists_in_a_row() -> None:
    hits = sum(any(True for _ in adjacent_lists(built.tree)) for built in population())
    assert 0.3 < share(hits) < 0.85


@pytest.mark.parametrize("seed", [SEED, *OTHER_SEEDS])
def test_lists_directly_after_and_before_a_heading(seed: int) -> None:
    pairs = [pair for built in documents(seed, CORPUS_SIZE) for pair in neighbours(built.tree)]
    assert any(isinstance(a, Heading) and isinstance(b, ListBlock) for a, b in pairs)
    assert any(isinstance(a, ListBlock) and isinstance(b, Heading) for a, b in pairs)


def test_lists_next_to_headings_are_common() -> None:
    after = sum(
        any(isinstance(a, Heading) and isinstance(b, ListBlock) for a, b in neighbours(b.tree))
        for b in population()
    )
    before = sum(
        any(isinstance(a, ListBlock) and isinstance(b, Heading) for a, b in neighbours(b.tree))
        for b in population()
    )
    assert 0.3 < share(after) < 0.85
    assert 0.3 < share(before) < 0.85


def test_item_texts_never_start_like_a_marker() -> None:
    for seed, count in ((SEED, POPULATION), *((seed, CORPUS_SIZE) for seed in OTHER_SEEDS)):
        for built in documents(seed, count):
            for text in item_texts(built.tree):
                assert not starts_like_marker(text), text


@pytest.mark.parametrize(
    "text",
    [
        "1. Schritt",
        "12) Punkt",
        "3.5 kg Mehl",
        "2b) Unterpunkt",
        "a) Erstens",
        "B. Zweitens",
        "iv. Anhang",
        "IV) Anhang",
        "(a) Option",
        "(12) Absatz",
        "- Strich",
        "– Gedankenstrich",
        "* Stern",
        "+ Plus",
        "• Punkt",
        "◦ Kreis",
        "▪ Quadrat",
        "# Überschrift",
        "> Zitat",
        "[ ] offen",
        "✅ erledigt",
        " führendes Leerzeichen",
        "",
    ],
)
def test_marker_like_starts_are_recognised(text: str) -> None:
    assert starts_like_marker(text)


@pytest.mark.parametrize(
    "text",
    [
        "Kartons bestellen",
        "20 Stühle aufstellen",
        "9:30 Uhr Begrüßung",
        "1 Erste-Hilfe-Kasten",
        "Dr.\u00a0Weiß fragen",
        "Mi. und Do. geschlossen",
        "A & B Haustechnik anrufen",
        "„Archiv“ aufräumen",
        '"Archiv" aufräumen',
        "§\u00a04 beachten",
        "Ölstand prüfen",
        "Ünal informieren",
    ],
)
def test_ordinary_starts_are_accepted(text: str) -> None:
    assert not starts_like_marker(text)


# --------------------------------------------------------------------------
# Distributions over 200 documents
# --------------------------------------------------------------------------


def test_language_shares() -> None:
    tags = Counter(language_of(built) for built in population())
    assert 0.32 < share(tags["de"]) < 0.48
    assert 0.32 < share(tags["en"]) < 0.48
    assert 0.12 < share(tags["mixed"]) < 0.28


def test_language_tags_match_the_plan_and_no_run_strays() -> None:
    for built, plan in zip(population(), plans(), strict=True):
        assert language_of(built) == plan.language
        if plan.language != "mixed":
            assert tree_languages(built.tree) == {plan.language}


def test_kind_shares() -> None:
    kinds = Counter(plan.kind for plan in plans())
    assert set(kinds) == set(LIST_KINDS)
    assert all(0.1 < share(count) < 0.32 for count in kinds.values())


def test_corpus_shows_every_kind_and_language() -> None:
    corpus_plans = plans()[:CORPUS_SIZE]
    assert {plan.kind for plan in corpus_plans} == set(LIST_KINDS)
    assert {language_of(built) for built in corpus()} == {"de", "en", "mixed"}


def pages(tree: DocTree) -> float:
    return estimated_lines(tree.blocks) / LINES_PER_PAGE


def test_lengths_in_pages() -> None:
    """Most documents fill one to four pages, a few run to twenty."""
    counts = [pages(built.tree) for built in population()]
    assert min(counts) >= 0.5
    assert max(counts) <= 21
    assert 0.55 < share(sum(count <= 4 for count in counts)) < 0.85
    assert 0.05 < share(sum(count > 6.5 for count in counts)) < 0.25


def test_lengths_in_words() -> None:
    """Lists hold fewer words per page than prose, so the word-based length tags
    lean shorter than the page counts."""
    counts = [word_count(built.tree) for built in population()]
    assert min(counts) >= 60
    assert max(counts) <= 20 * WORDS_PER_PAGE
    tags = Counter(tag for built in population() for tag in built.tags if tag.startswith("length"))
    assert 0.55 < share(tags["length:short"]) < 0.85
    assert 0.15 < share(tags["length:medium"]) < 0.4
    assert 0.01 < share(tags["length:long"]) < 0.12


def test_estimated_lines() -> None:
    def item(text: str, *sublists: ListBlock) -> ListItem:
        return ListItem(inlines=(Text(type="text", text=text),), sublists=sublists)

    word = ListBlock(type="list", ordered=False, items=(item("Kaffee"), item("Tee")))
    assert estimated_lines([word]) == 2 + PARAGRAPH_SPACING
    long_text = "x" * (CHARS_PER_LINE * 3)
    assert estimated_lines([para(long_text)]) == 3 + PARAGRAPH_SPACING
    assert estimated_lines([para(long_text + "x")]) == 4 + PARAGRAPH_SPACING
    indented = "x" * (CHARS_PER_LINE - CHARS_PER_INDENT)
    nested_once = ListBlock(type="list", ordered=True, items=(item(indented),))
    outer = ListBlock(type="list", ordered=True, items=(item("Schritt", nested_once),))
    assert estimated_lines([outer]) == 1 + 2 + PARAGRAPH_SPACING
    assert estimated_lines([heading(2, "Titel")]) == 2


def layout(tree: DocTree) -> str:
    """``full`` (title, then sections), ``sections`` (sections only), ``title`` or ``none``."""
    levels = [block.level for block in headings(tree)]
    titled = isinstance(tree.blocks[0], Heading)
    if not levels:
        return "none"
    if titled and levels == [1]:
        return "title"
    if titled and levels[0] == 1 and set(levels[1:]) == {2}:
        return "full"
    assert not titled, levels
    assert set(levels) == {1}, levels
    return "sections"


def test_heading_layouts_vary() -> None:
    layouts = Counter(layout(built.tree) for built in population())
    assert 0.6 < share(layouts["full"]) < 0.8
    assert 0.08 < share(layouts["sections"]) < 0.24
    assert 0.03 < share(layouts["title"]) < 0.15
    assert 0.02 < share(layouts["none"]) < 0.14


# --------------------------------------------------------------------------
# Text hygiene, headings and tags
# --------------------------------------------------------------------------


@pytest.mark.parametrize(("seed", "count"), [(SEED, POPULATION), (7, 25), (99991, 25)])
def test_all_text_is_clean(seed: int, count: int) -> None:
    for built in documents(seed, count):
        for run in runs(built.tree):
            text = inline_text(run)
            assert text_problems(text) == [], text
            assert text == text.strip(), repr(text)
            assert "  " not in text, repr(text)
            assert text[0].isupper() or not text[0].isalpha(), text


def test_headings_are_distinct_per_level() -> None:
    for built in population():
        seen = Counter((block.level, inline_text(block.inlines)) for block in headings(built.tree))
        assert max(seen.values(), default=1) == 1, seen


def test_headings_use_at_most_two_levels() -> None:
    for built in population():
        levels = sorted({block.level for block in headings(built.tree)})
        assert levels in ([], [1], [1, 2])


def test_tags_are_what_the_tree_backs() -> None:
    for built in population():
        assert built.tags == document_tags(built.tree)
        assert list(built.tags) == sorted(built.tags)


# --------------------------------------------------------------------------
# The list vocabulary
# --------------------------------------------------------------------------


def _vocabulary_templates(vocabulary: ListVocabulary) -> Iterator[str]:
    for words in vocabulary.kinds.values():
        yield from words.titles
        yield from words.sections
        yield from words.purposes
        yield from words.lead_ins
        yield from words.remarks
        yield from words.heads
        yield from words.details
        yield from words.deep
        for _, body in words.notes:
            yield body
    yield from vocabulary.explanations
    yield from vocabulary.markdown_details


def _literal_text(template: str) -> str:
    return " ".join(literal for literal, _, _, _ in _FORMATTER.parse(template))


def _fills(template: str, language: Language, count: int = 20) -> Iterator[str]:
    rng = Rng.from_labels("test-lists-fill", language, template)
    for _ in range(count):
        yield fill(template, POOLS[language], rng)


def _margin(text: str, language: Language) -> int:
    scores = language_scores(text)
    other: Language = "en" if language == "de" else "de"
    return scores[language] - scores[other]


def test_both_languages_cover_every_kind() -> None:
    for language in LANGUAGES:
        assert set(LIST_VOCABULARIES[language].kinds) == set(LIST_KINDS)


#: The least a pool of each kind holds (ADR 0024): documents deal their items
#: and sentences, so a pool this large is used up before any text comes twice
#: in all but the longest documents.
ITEM_POOL: Final = 80
DEEP_POOL: Final = 40
EXPLANATION_POOL: Final = 60
REMARK_POOL: Final = 12
LEAD_IN_POOL: Final = 8


@pytest.mark.parametrize("language", LANGUAGES)
def test_vocabulary_sizes(language: Language) -> None:
    vocabulary = LIST_VOCABULARIES[language]
    for kind, words in vocabulary.kinds.items():
        assert len(words.titles) >= 5, kind
        assert len(words.sections) >= MAX_SECTIONS, kind
        assert len(words.purposes) >= 6, kind
        assert len(words.lead_ins) >= LEAD_IN_POOL, kind
        assert len(words.remarks) >= REMARK_POOL, kind
        assert len(words.notes) >= 6, kind
        if kind == "packing":
            assert words.deep == (), kind
        else:
            assert len(words.heads) >= ITEM_POOL, kind
            assert len(words.details) >= ITEM_POOL, kind
            assert len(words.deep) >= DEEP_POOL, kind
        pools = (words.titles, words.sections, words.heads, words.details, words.deep, words.notes)
        for pool in pools:
            assert len(set(pool)) == len(pool), kind
        assert not {*words.heads, *words.details} & set(words.deep), kind
    assert len(vocabulary.explanations) >= EXPLANATION_POOL
    assert len(set(vocabulary.explanations)) == len(vocabulary.explanations)
    assert len(vocabulary.markdown_details) >= 6
    sections = [title for words in vocabulary.kinds.values() for title in words.sections]
    assert len(set(sections)) == len(sections)


@pytest.mark.parametrize("language", LANGUAGES)
def test_pools_are_large_enough_that_no_list_repeats_an_item(language: Language) -> None:
    for kind, words in LIST_VOCABULARIES[language].kinds.items():
        longest = max(most for (_, most), _ in TOP_SIZES[kind])
        top_pool = words.details if kind == "packing" else words.heads
        assert longest <= len(top_pool), kind
        assert max(most for (_, most), _ in SUBLIST_SIZES) <= len(words.details), kind


@pytest.mark.parametrize("language", LANGUAGES)
def test_packing_things_belong_to_one_group_each(language: Language) -> None:
    vocabulary = LIST_VOCABULARIES[language]
    groups = vocabulary.packing_groups
    packing = vocabulary.kinds["packing"]
    assert packing.heads == tuple(groups)
    things = [thing for group in groups.values() for thing in group]
    assert len(set(things)) == len(things)
    assert packing.details == tuple(things)
    assert all(len(group) >= 6 for group in groups.values())
    assert max(most for (_, most), _ in GROUP_SIZES) <= len(groups)


def test_section_titles_differ_between_languages() -> None:
    german = {t for w in LIST_VOCABULARIES["de"].kinds.values() for t in w.sections}
    english = {t for w in LIST_VOCABULARIES["en"].kinds.values() for t in w.sections}
    assert not german & english


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_template_fills_cleanly(language: Language) -> None:
    pool = POOLS[language]
    for template in _vocabulary_templates(LIST_VOCABULARIES[language]):
        for name in template_slots(template):
            assert name.removesuffix("2") in pool.slots, (template, name)
        for text in _fills(template, language):
            assert text_problems(text) == [], text
            assert text == text.strip(), repr(text)
            assert "  " not in text, repr(text)


def test_german_noun_phrase_slots_name_a_case_and_follow_the_preposition_rules() -> None:
    noun_phrase_slots = {"team", "obj", "act", "dish", "product", "venue"}
    for template in _vocabulary_templates(LIST_VOCABULARIES["de"]):
        for _, field, _, _ in _FORMATTER.parse(template):
            if field is None:
                continue
            name, _, form = field.partition(".")
            if name in noun_phrase_slots:
                allowed = {"nom", "acc", "dat", "loc"} if name == "venue" else {"nom", "acc", "dat"}
                assert form in allowed, (template, field)
            else:
                assert form == "", (template, field)
        for preposition in ("zu", "bei", "von", "an", "in", "seit", "bis", "zu der", "bei dem"):
            for slot in (*noun_phrase_slots, "date"):
                assert f" {preposition} {{{slot}" not in template, (template, preposition)


@pytest.mark.parametrize("language", LANGUAGES)
def test_dates_never_follow_a_preposition(language: Language) -> None:
    """Date slots are complete adverbials ("am Montag", "on Monday")."""
    prepositions = {
        "ab",
        "bis",
        "seit",
        "vor",
        "nach",
        "für",
        "zum",
        "by",
        "until",
        "before",
        "after",
        "from",
        "for",
        "since",
        "than",
    }
    pattern = re.compile(r"(\S+)\s+\{date\}")
    for template in _vocabulary_templates(LIST_VOCABULARIES[language]):
        for match in pattern.finditer(template):
            assert match.group(1).lower() not in prepositions, template


@pytest.mark.parametrize("language", LANGUAGES)
def test_no_template_points_to_the_other_language(language: Language) -> None:
    for template in _vocabulary_templates(LIST_VOCABULARIES[language]):
        for text in _fills(template, language):
            assert _margin(text, language) >= 0, text


@pytest.mark.parametrize("language", LANGUAGES)
def test_paragraph_templates_identify_their_language(language: Language) -> None:
    """Every sentence of the list vocabulary tells the language of its paragraph."""
    vocabulary = LIST_VOCABULARIES[language]
    paragraph_templates = [
        *vocabulary.explanations,
        *(
            template
            for words in vocabulary.kinds.values()
            for template in (*words.purposes, *words.lead_ins, *words.remarks)
        ),
    ]
    for template in paragraph_templates:
        assert _margin(_literal_text(template), language) >= 1, template


@pytest.mark.parametrize("language", LANGUAGES)
def test_lead_ins_end_with_a_colon(language: Language) -> None:
    for words in LIST_VOCABULARIES[language].kinds.values():
        for template in words.lead_ins:
            assert template.endswith(":"), template
        for template in (*words.purposes, *words.remarks):
            assert template.endswith("."), template


#: Words that give a list a status ("already done", "still open"). A lead-in
#: or remark with one contradicts a section titled with the opposite status.
STATUS_WORDS: Final[dict[Language, frozenset[str]]] = {
    "de": frozenset({"bereits", "schon", "erledigt", "offen", "ausstehend", "noch"}),
    "en": frozenset({"already", "still", "done", "open", "outstanding"}),
}


@pytest.mark.parametrize("language", LANGUAGES)
def test_lead_ins_and_remarks_never_name_a_status(language: Language) -> None:
    """A lead-in or remark fits under every section of its kind (ADR 0024, finding 2)."""
    for words in LIST_VOCABULARIES[language].kinds.values():
        for template in (*words.lead_ins, *words.remarks):
            found = set(re.findall(r"\w+", template.lower())) & STATUS_WORDS[language]
            assert not found, (template, found)


@pytest.mark.parametrize("language", LANGUAGES)
def test_item_templates_never_start_like_a_marker(language: Language) -> None:
    vocabulary = LIST_VOCABULARIES[language]
    templates = [
        *vocabulary.markdown_details,
        *(
            t
            for words in vocabulary.kinds.values()
            for t in (*words.heads, *words.details, *words.deep)
        ),
    ]
    for template in templates:
        for text in _fills(template, language):
            assert not starts_like_marker(text[0].upper() + text[1:]), text
    for words in vocabulary.kinds.values():
        for label, _ in words.notes:
            assert not starts_like_marker(label), label


@pytest.mark.parametrize("language", LANGUAGES)
def test_markdown_characters_only_in_the_markdown_items(language: Language) -> None:
    vocabulary = LIST_VOCABULARIES[language]
    for template in _vocabulary_templates(vocabulary):
        if template in vocabulary.markdown_details:
            assert contains_markdown_char(template), template
        else:
            assert not contains_markdown_char(_literal_text(template)), template


def test_no_list_repeats_an_item() -> None:
    for seed, count in ((SEED, POPULATION), *((seed, CORPUS_SIZE) for seed in OTHER_SEEDS)):
        for built in documents(seed, count):
            for block, _ in all_lists(built.tree):
                texts = [inline_text(item.inlines) for item in block.items]
                assert len(set(texts)) == len(texts), texts


def test_grouped_packing_lists_hold_their_groups_things() -> None:
    for built in population():
        for block, level in all_lists(built.tree):
            for item in block.items:
                name = inline_text(item.inlines)
                for language in LANGUAGES:
                    groups = LIST_VOCABULARIES[language].packing_groups
                    if level == 0 and name in groups and item.sublists:
                        (things,) = item.sublists
                        allowed = _filled_variants(groups[name], language)
                        for thing in things.items:
                            text = _without_emoji(inline_text(thing.inlines))
                            assert text in allowed or ":" in text, (name, text)


def _filled_variants(templates: Sequence[str], language: Language) -> set[str]:
    """Every text ``templates`` can produce, as typed or typeset plainly, capitalised."""
    variants: set[str] = set()
    for template in templates:
        for text in _fills(template, language, 60):
            for form in (text, plain_typography(text)):
                variants.add(form[0].upper() + form[1:])
    return variants


def test_markdown_items_are_rare() -> None:
    texts = [text for built in population() for text in item_texts(built.tree)]
    hits = sum(contains_markdown_char(text) for text in texts)
    assert 0 < hits < len(texts) * MARKDOWN_SENTENCE_RATE * 2


# --------------------------------------------------------------------------
# Public building blocks
# --------------------------------------------------------------------------


@pytest.mark.parametrize("kind", LIST_KINDS)
@pytest.mark.parametrize("language", LANGUAGES)
def test_build_list_respects_the_maximum_depth(kind: ListKind, language: Language) -> None:
    for max_depth in range(1, MAX_DEPTH + 1):
        for draw in range(12):
            rng = Rng.from_labels("build-list", kind, language, max_depth, draw)
            block = build_list(rng, language, max_depth, kind=kind)
            assert 1 <= list_depth(block) <= min(max_depth, KIND_MAX_DEPTH[kind])
            for text in (
                inline_text(item.inlines) for sub, _ in nested(block) for item in sub.items
            ):
                assert not starts_like_marker(text), text


@pytest.mark.parametrize("kind", LIST_KINDS)
def test_build_list_reaches_an_exact_depth(kind: ListKind) -> None:
    for depth in range(1, KIND_MAX_DEPTH[kind] + 1):
        for draw in range(8):
            rng = Rng.from_labels("exact-depth", kind, depth, draw)
            block = build_list(rng, "de", MAX_DEPTH, kind=kind, depth=depth, ordered=True)
            assert list_depth(block) == depth
            assert block.ordered


def test_build_list_draws_its_kind_and_size_when_not_given() -> None:
    blocks = [build_list(Rng.from_labels("drawn", draw), "en", 3) for draw in range(80)]
    assert {block.ordered for block in blocks} == {True, False}
    assert len({len(block.items) for block in blocks}) >= 6
    assert {list_depth(block) for block in blocks} == {1, 2, 3}


@pytest.mark.parametrize(
    ("max_depth", "depth", "kind"),
    [(0, None, None), (MAX_DEPTH + 1, None, None), (3, 4, None), (5, 4, "packing"), (3, 0, None)],
)
def test_build_list_rejects_impossible_depths(
    max_depth: int, depth: int | None, kind: ListKind | None
) -> None:
    with pytest.raises(ValueError, match="depth"):
        build_list(Rng(1), "de", max_depth, depth=depth, kind=kind)


def test_build_list_section_keeps_its_promises() -> None:
    for draw in range(30):
        rng = Rng.from_labels("section", draw)
        blocks = build_list_section(
            rng,
            "en",
            kind="procedure",
            max_depth=4,
            lines=40,
            title="Getting started",
            level=2,
            deep_depth=4,
            min_lists=2,
            intro=False,
            style=TextStyle(plain_typography=True),
        )
        first, second = blocks[0], blocks[1]
        assert isinstance(first, Heading)
        assert first.level == 2
        assert inline_text(first.inlines) == "Getting started"
        assert isinstance(second, ListBlock)
        assert list_depth(second) == 4
        lists = [block for block in blocks if isinstance(block, ListBlock)]
        assert len(lists) >= 2
        assert all(list_depth(block) <= 4 for block in lists)
        assert estimated_lines(blocks) >= 40
        text = "".join(inline_text(run) for run in iter_inline_runs(blocks))
        assert not contains_no_break_space(text)
        assert not contains_typographic_quote(text)


def test_build_list_section_starts_with_a_paragraph_when_asked() -> None:
    for draw in range(10):
        blocks = build_list_section(
            Rng.from_labels("intro", draw), "de", kind="agenda", max_depth=2, lines=10, intro=True
        )
        assert isinstance(blocks[0], Paragraph)
        assert any(isinstance(block, ListBlock) for block in blocks)


@pytest.mark.parametrize("language", LANGUAGES)
def test_a_sentence_deck_deals_every_sentence_before_repeating_one(language: Language) -> None:
    vocabulary = LIST_VOCABULARIES[language]
    deck = SentenceDeck(Rng.from_labels("sentence-deck", language), language)
    explanations = vocabulary.explanations
    first_round = [deck.explanation() for _ in explanations]
    assert sorted(first_round) == sorted(explanations)
    assert [deck.explanation() for _ in explanations] != first_round
    remarks = vocabulary.kinds["agenda"].remarks
    assert sorted(deck.remark("agenda") for _ in remarks) == sorted(remarks)


@pytest.mark.parametrize("kind", LIST_KINDS)
def test_an_item_deck_deals_every_template_once_per_round(kind: ListKind) -> None:
    sentences = SentenceDeck(Rng(3), "en")
    deck = ItemDeck(sentences, kind)
    words = LIST_VOCABULARIES["en"].kinds[kind]
    assert sorted(deck.template("heads") for _ in words.heads) == sorted(words.heads)
    assert sorted(deck.template("details") for _ in words.details) == sorted(words.details)
    assert sorted(deck.template("deep") for _ in words.deep) == sorted(words.deep)
    assert sorted(deck.note() for _ in words.notes) == sorted(words.notes)
    things = LIST_VOCABULARIES["en"].packing_groups["Tools"]
    group = ItemDeck(sentences, kind, group="Tools")
    assert group.size("details") == len(things)
    assert sorted(group.template("details") for _ in things) == sorted(things)


@pytest.mark.parametrize("kind", ["checklist", "agenda"])
def test_items_are_dealt_per_document_across_its_lists(kind: ListKind) -> None:
    """ADR 0024: two lists of one document share the deal, so the second list
    goes on with the templates the first has not used; a list never takes a
    template twice, also across the end of a round."""
    sentences = SentenceDeck(Rng(8), "de")
    heads = LIST_VOCABULARIES["de"].kinds[kind].heads
    lists = [ItemDeck(sentences, kind) for _ in range(3)]
    taken = [[deck.template("heads") for _ in range(len(heads) // 3)] for deck in lists]
    assert not set(taken[0]) & set(taken[1])
    for texts in taken:
        assert len(set(texts)) == len(texts)


def test_items_below_the_second_level_come_from_the_deep_pool() -> None:
    assert item_role("checklist", 0) == "heads"
    assert item_role("checklist", 1) == "details"
    assert item_role("checklist", 2) == "deep"
    assert item_role("requirements", 4) == "deep"
    assert item_role("packing", 1) == "details"
    assert item_role("packing", 0, grouped=True) == "heads"
    assert item_role("packing", 0) == "details"


def test_deep_items_appear_from_the_third_level_down() -> None:
    """ADR 0021 finding 2: levels three and below no longer share the second
    level's vocabulary."""
    details = {
        text
        for language in LANGUAGES
        for kind, words in LIST_VOCABULARIES[language].kinds.items()
        if kind != "packing"
        for text in _filled_variants(words.details, language)
    }
    found = 0
    for built in population():
        for block, level in all_lists(built.tree):
            if level < 2:
                continue
            for item in block.items:
                text = _without_emoji(inline_text(item.inlines))
                if ":" in text or contains_markdown_char(text):
                    continue
                found += 1
                assert text not in details, text
    assert found > 100


def test_a_sentence_deck_must_match_the_language() -> None:
    english = SentenceDeck(Rng(5), "en")
    with pytest.raises(ValueError, match="sentence deck"):
        build_list(Rng(1), "de", 2, sentences=english)
    with pytest.raises(ValueError, match="sentence deck"):
        build_list_section(Rng(1), "de", kind="agenda", max_depth=2, lines=10, sentences=english)


def _without_emoji(text: str) -> str:
    return text.rsplit(" ", 1)[0] if contains_emoji(text) else text


@cache
def packing_texts(language: Language) -> frozenset[str]:
    """Every text a top-level item of a packing list can show: a group or a thing."""
    vocabulary = LIST_VOCABULARIES[language]
    things = _filled_variants(vocabulary.kinds["packing"].details, language)
    return frozenset(vocabulary.packing_groups) | things


def is_packing_list(block: ListBlock) -> bool:
    texts = {_without_emoji(inline_text(item.inlines)) for item in block.items}
    return any(texts <= packing_texts(language) for language in LANGUAGES)


def test_packing_documents_open_with_a_packing_list() -> None:
    """The first section is always of the document's own kind."""
    packing = [
        built for built, plan in zip(population(), plans(), strict=True) if plan.kind == "packing"
    ]
    assert len(packing) >= 10
    for built in packing:
        assert is_packing_list(top_lists(built.tree)[0])


def test_packing_lists_stop_at_group_and_thing() -> None:
    """A packed thing holds nothing: a packing list nests a group and its things at most."""
    packing = [
        block for built in population() for block in top_lists(built.tree) if is_packing_list(block)
    ]
    assert len(packing) >= 30
    assert any(list_depth(block) == 2 for block in packing)
    assert all(list_depth(block) <= 2 for block in packing)


def test_packing_sections_hold_packing_lists() -> None:
    """A section headed as packing holds only packing lists: when the deepest list
    falls into such a section, the section becomes a checklist, heading and all."""
    headings_by_language = {
        language: set(LIST_VOCABULARIES[language].kinds["packing"].sections)
        for language in LANGUAGES
    }
    checked = 0
    for built in population():
        packing_section = False
        for block in built.tree.blocks:
            if isinstance(block, Heading):
                text = inline_text(block.inlines)
                packing_section = any(text in titles for titles in headings_by_language.values())
            elif isinstance(block, ListBlock) and packing_section:
                assert is_packing_list(block), inline_text(block.items[0].inlines)
                checked += 1
    assert checked >= 30
