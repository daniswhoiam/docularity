"""Tests for the deep-headings category: its outlines, its text and its vocabulary.

Every rule of the category is measured on the finished trees (never on the
plan that built them) for the 200 documents of a seed, and the 25 documents
the corpus uses per seed are rendered and read back with the independent
reader of ``support.docx_text``.
"""

from __future__ import annotations

import hashlib
import os
import re
import string
import subprocess
import sys
from collections import Counter
from collections.abc import Iterator, Sequence
from functools import cache
from pathlib import Path
from statistics import median
from typing import Final

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from docularity.corpus.categories.base import (
    BuiltDocument,
    document_tags,
    heading_levels,
    level_skips,
    word_count,
)
from docularity.corpus.categories.deep_headings import (
    MAX_HEADINGS,
    MAX_LEVEL,
    MIN_HEADINGS,
    MIN_LEVELS,
    RECENT_SENTENCES,
    HeadingWriter,
    build_deep_headings,
    chapter_positions,
    heading_languages,
    outline_blocks,
    outline_levels,
    outline_paragraph,
    plan_deep_headings,
    plan_outline_style,
    section_labels,
    skip_levels,
)
from docularity.corpus.content import (
    LANGUAGES,
    POOLS,
    Language,
    detect_language,
    fill,
    language_scores,
)
from docularity.corpus.content.outline import (
    TIERS,
    VOCABULARIES,
    chapter_count,
    chapter_sections,
    outline_chapter,
    outline_heading,
    outline_pool,
    outline_sentence,
    outline_title,
    phrase_key,
    section_label,
)
from docularity.corpus.content.outline_model import GENRES, Genre, NounPhrase, Phrase
from docularity.corpus.content.stress import (
    EN_DASH,
    NBSP,
    TYPOGRAPHIC_QUOTE_CHARS,
    contains_emoji,
    contains_markdown_char,
    text_problems,
)
from docularity.corpus.generator import document_rng
from docularity.corpus.producers import PythonDocxProducer
from docularity.corpus.tree import (
    DocTree,
    Emphasis,
    Heading,
    Link,
    Paragraph,
    Strong,
    inline_text,
    iter_inline_runs,
    iter_inlines,
)
from docularity.rng import Rng
from support.docx_text import assert_matches_tree, read_package

CATEGORY: Final = "deep-headings"
SEED: Final = 2026
OTHER_SEEDS: Final = (7, 31337)
POPULATION: Final = 200
CORPUS_SIZE: Final = 25
PRODUCER: Final = PythonDocxProducer()

#: A typed number in front of a heading: "2.1.3 ", "§ 4 ", "Section 4: ".
NUMBER_LABEL: Final = re.compile(r"^(?:\d+(?:\.\d+)* |§[ \u00a0]\d+ |Section \d+: )")
DECIMAL_LABEL: Final = re.compile(r"^\d+(?:\.\d+)* ")
SECTION_LABEL: Final = re.compile(r"^(?:§[ \u00a0]\d+ |Section \d+: )")
#: A sentence ends after a word of five lower-case letters or more, so that
#: "Dr.", "z. B." and "1. März" are never taken for a sentence end.
SENTENCE_END: Final = re.compile(r"(?<=[a-zäöüß]{5}[.!?])\s+(?=[A-ZÄÖÜ])")
STRUCTURAL_TAGS: Final = frozenset(
    {
        "feature:lists",
        "feature:ordered-lists",
        "feature:nested-lists",
        "feature:tables",
        "feature:merged-cells",
        "feature:footnotes",
        "feature:header",
        "feature:footer",
    }
)


def build(seed: int, index: int) -> BuiltDocument:
    return build_deep_headings(document_rng(seed, CATEGORY, index), index)


@cache
def population() -> tuple[BuiltDocument, ...]:
    return tuple(build(SEED, index) for index in range(POPULATION))


@cache
def corpus(seed: int) -> tuple[BuiltDocument, ...]:
    if seed == SEED:
        return population()[:CORPUS_SIZE]
    return tuple(build(seed, index) for index in range(CORPUS_SIZE))


def every_document() -> Iterator[BuiltDocument]:
    yield from population()
    for seed in OTHER_SEEDS:
        yield from corpus(seed)


def share(hits: int, total: int = POPULATION) -> float:
    return hits / total


def headings(tree: DocTree) -> list[Heading]:
    return [block for block in tree.blocks if isinstance(block, Heading)]


def paragraphs(tree: DocTree) -> list[Paragraph]:
    return [block for block in tree.blocks if isinstance(block, Paragraph)]


def text_of(block: Heading | Paragraph) -> str:
    return inline_text(block.inlines)


def phrase_of(heading: Heading) -> str:
    """A heading's text without its typed number."""
    return NUMBER_LABEL.sub("", text_of(heading), count=1)


def gaps(tree: DocTree) -> list[int]:
    """How many paragraphs follow each heading before the next block that is not one."""
    found: list[int] = []
    for block in tree.blocks:
        if isinstance(block, Heading):
            found.append(0)
        elif found:
            found[-1] += 1
    return found


def formatted(heading: Heading) -> set[type]:
    return {
        type(inline)
        for inline in iter_inlines(heading.inlines)
        if isinstance(inline, Emphasis | Strong | Link)
    }


# --------------------------------------------------------------------------
# Determinism
# --------------------------------------------------------------------------


def test_same_stream_same_document() -> None:
    first = build_deep_headings(Rng.from_labels("x", 1), 0)
    again = build_deep_headings(Rng.from_labels("x", 1), 0)
    assert first == again
    assert first.tree.model_dump_json() == again.tree.model_dump_json()


def test_documents_differ() -> None:
    dumps = {built.tree.model_dump_json() for built in population()}
    assert len(dumps) == POPULATION


_HASH_SEED_SCRIPT: Final = """
import hashlib, sys
from docularity.corpus.categories.deep_headings import build_deep_headings
from docularity.corpus.generator import document_rng

for index in range(int(sys.argv[1])):
    built = build_deep_headings(document_rng(2026, "deep-headings", index), index)
    payload = built.tree.model_dump_json() + "|" + ",".join(built.tags)
    print(hashlib.sha256(payload.encode("utf-8")).hexdigest())
"""


def _fingerprints(count: int) -> list[str]:
    found: list[str] = []
    for built in population()[:count]:
        payload = built.tree.model_dump_json() + "|" + ",".join(built.tags)
        found.append(hashlib.sha256(payload.encode("utf-8")).hexdigest())
    return found


def test_documents_do_not_depend_on_the_hash_seed(tmp_path: Path) -> None:
    count = 8
    expected = _fingerprints(count)
    for hash_seed in ("0", "4242"):
        completed = subprocess.run(
            [sys.executable, "-c", _HASH_SEED_SCRIPT, str(count)],
            capture_output=True,
            text=True,
            env=dict(os.environ, PYTHONHASHSEED=hash_seed),
            cwd=tmp_path,
            check=True,
            timeout=300,
        )
        assert completed.stdout.split() == expected


# --------------------------------------------------------------------------
# Valid trees that render
# --------------------------------------------------------------------------


@pytest.mark.parametrize("seed", [SEED, *OTHER_SEEDS])
def test_corpus_documents_are_valid_and_render_exactly(seed: int) -> None:
    for built in corpus(seed):
        tree = built.tree
        assert DocTree.model_validate(tree.model_dump(mode="json")) == tree
        data = PRODUCER.render(tree)
        assert_matches_tree(tree, read_package(data))


def test_rendering_is_byte_identical() -> None:
    for built in corpus(SEED)[:3]:
        assert PRODUCER.render(built.tree) == PRODUCER.render(built.tree.model_copy(deep=True))


# --------------------------------------------------------------------------
# The defining feature, in every document
# --------------------------------------------------------------------------


def test_every_document_has_a_deep_outline() -> None:
    for built in every_document():
        levels = heading_levels(built.tree.blocks)
        assert len(levels) >= MIN_HEADINGS
        assert len(levels) <= MAX_HEADINGS
        assert len(set(levels)) >= MIN_LEVELS
        assert set(levels) <= set(range(1, MAX_LEVEL + 1))


def test_documents_hold_headings_and_paragraphs_only() -> None:
    for built in every_document():
        tree = built.tree
        assert all(isinstance(block, Heading | Paragraph) for block in tree.blocks)
        assert tree.footnotes == ()
        assert tree.regions == ()
        assert isinstance(tree.blocks[-1], Paragraph)
        assert paragraphs(tree)


def test_heading_texts_are_distinct_within_a_document() -> None:
    for built in every_document():
        found = headings(built.tree)
        texts = [phrase_key(text_of(heading)) for heading in found]
        assert len(set(texts)) == len(texts)
        phrases = [phrase_key(phrase_of(heading)) for heading in found]
        assert len(set(phrases)) == len(phrases), [phrase_of(heading) for heading in found]


def test_title_style_documents_have_exactly_one_level_one_heading_first() -> None:
    for built in every_document():
        tree = built.tree
        if not tree.render.title_style:
            continue
        first = tree.blocks[0]
        assert isinstance(first, Heading)
        assert first.level == 1
        assert heading_levels(tree.blocks).count(1) == 1


def test_outlines_are_well_formed_unless_tagged() -> None:
    """A heading is at most one level below the one before it, except where a
    document is tagged as skipping a level; a skip is always exactly one level."""
    for built in every_document():
        levels = heading_levels(built.tree.blocks)
        skips = level_skips(levels)
        assert ("feature:skipped-heading-level" in built.tags) == bool(skips)
        for index in skips:
            assert levels[index] == levels[index - 1] + 2
        if not skips:
            assert levels[0] == 1


# --------------------------------------------------------------------------
# Distributions over 200 documents
# --------------------------------------------------------------------------


def test_length_shares_and_range() -> None:
    tags = Counter(tag for built in population() for tag in built.tags if tag.startswith("length"))
    assert 0.40 < share(tags["length:short"]) < 0.65
    assert 0.25 < share(tags["length:medium"]) < 0.45
    assert 0.05 < share(tags["length:long"]) < 0.20
    counts = [word_count(built.tree) for built in population()]
    assert min(counts) >= 150
    assert max(counts) <= 9000
    assert 600 < median(counts) < 1500


def test_heading_counts() -> None:
    counts = [len(heading_levels(built.tree.blocks)) for built in population()]
    assert 15 <= median(counts) <= 45
    assert sum(count <= 12 for count in counts) >= 10
    assert sum(count >= 80 for count in counts) >= 5


def test_depths() -> None:
    deepest = Counter(max(heading_levels(built.tree.blocks)) for built in population())
    assert set(deepest) == {4, 5, 6}
    assert 0.15 < share(deepest[4]) < 0.45
    assert 0.20 < share(deepest[5]) < 0.50
    assert 0.25 < share(deepest[6]) < 0.55
    reach_six = [built for built in corpus(SEED) if 6 in heading_levels(built.tree.blocks)]
    assert len(reach_six) >= 3
    every_level = {level for built in corpus(SEED) for level in heading_levels(built.tree.blocks)}
    assert every_level == set(range(1, MAX_LEVEL + 1))


def test_language_shares() -> None:
    tags = Counter(tag for built in population() for tag in built.tags if tag.startswith("lang:"))
    assert 0.30 < share(tags["lang:de"]) < 0.50
    assert 0.30 < share(tags["lang:en"]) < 0.50
    assert 0.12 < share(tags["lang:mixed"]) < 0.28


def test_openings() -> None:
    """About a third use the title style; the rest open with a level-1 title in
    an ordinary heading style or straight with their first chapter."""
    styled = plain_title = chapters = 0
    for built in population():
        tree = built.tree
        level_one = heading_levels(tree.blocks).count(1)
        if tree.render.title_style:
            styled += 1
        elif level_one == 1 and isinstance(tree.blocks[0], Heading):
            plain_title += 1
        else:
            chapters += 1
    assert 0.22 < share(styled) < 0.45
    assert 0.20 < share(plain_title) < 0.45
    assert 0.20 < share(chapters) < 0.45


def test_skip_share() -> None:
    skipping = sum("feature:skipped-heading-level" in built.tags for built in population())
    assert 0.12 < share(skipping) < 0.30
    assert any("feature:skipped-heading-level" in built.tags for built in corpus(SEED))


def test_numbering_styles() -> None:
    decimal = section = 0
    for built in population():
        texts = [text_of(heading) for heading in headings(built.tree)]
        decimal += any(DECIMAL_LABEL.match(text) for text in texts)
        section += any(SECTION_LABEL.match(text) for text in texts)
    assert 0.25 < share(decimal) < 0.60
    assert 0.04 < share(section) < 0.25
    assert 0.25 < share(POPULATION - decimal - section) < 0.60


def test_long_headings() -> None:
    long_documents = long_headings = total = 0
    for built in population():
        lengths = [len(text_of(heading).split()) for heading in headings(built.tree)]
        long_documents += any(length >= 10 for length in lengths)
        long_headings += sum(length >= 10 for length in lengths)
        total += len(lengths)
    assert 0.15 < share(long_documents) < 0.60
    assert 0.005 < long_headings / total < 0.08


def test_some_headings_carry_formatting() -> None:
    with_formatting = 0
    kinds: Counter[type] = Counter()
    for built in population():
        found = [formatted(heading) for heading in headings(built.tree)]
        with_formatting += any(found)
        for kinds_of_heading in found:
            kinds.update(kinds_of_heading)
    assert 0.30 < share(with_formatting) < 0.85
    assert {Emphasis, Strong, Link} <= set(kinds)


def test_headings_carry_unicode_stress() -> None:
    texts = "\n".join(
        text_of(heading) for built in population() for heading in headings(built.tree)
    )
    for char in ("ä", "ö", "ü", "ß", NBSP, EN_DASH):
        assert char in texts, repr(char)
    assert any(char in TYPOGRAPHIC_QUOTE_CHARS for char in texts)
    assert contains_emoji(texts)


def test_paragraphs_between_headings() -> None:
    """Zero, one or several paragraphs follow a heading; two headings in a row
    occur in almost every document."""
    all_gaps = [gap for built in population() for gap in gaps(built.tree)]
    counts = Counter(min(gap, 2) for gap in all_gaps)
    assert 0.10 < counts[0] / len(all_gaps) < 0.40
    assert 0.25 < counts[1] / len(all_gaps) < 0.60
    assert 0.20 < counts[2] / len(all_gaps) < 0.50
    assert any(gap >= 4 for gap in all_gaps)
    adjacent = sum(0 in gaps(built.tree)[:-1] for built in population())
    assert share(adjacent) > 0.85


def test_paragraphs_are_short() -> None:
    lengths = [
        len(text_of(paragraph).split())
        for built in population()
        for paragraph in paragraphs(built.tree)
    ]
    assert 15 < sum(lengths) / len(lengths) < 35
    assert max(lengths) < 150


def test_genres_all_occur() -> None:
    genres = Counter(
        plan_deep_headings(document_rng(SEED, CATEGORY, index).derive("plan")).style.genre
        for index in range(POPULATION)
    )
    assert set(genres) == set(GENRES)
    assert all(0.15 < share(count) < 0.35 for count in genres.values())


def test_chapters_are_the_genres_chapters_in_order() -> None:
    """Every chapter heading names one of the genre's chapters, in the genre's
    order. Chapters are the headings at the level of the first heading below
    the title (a skip right after the title moves them all down together)."""
    for index in range(POPULATION):
        plan = plan_deep_headings(document_rng(SEED, CATEGORY, index).derive("plan"))
        found = headings(population()[index].tree)
        content = found[1:] if plan.titled else found
        names = {
            phrase_key(chapter.title): position
            for language in LANGUAGES
            for position, chapter in enumerate(
                VOCABULARIES[language].genres[plan.style.genre].chapters
            )
        }
        chapters = [
            phrase_key(phrase_of(heading))
            for heading in content
            if heading.level == content[0].level
        ]
        assert all(chapter in names for chapter in chapters), chapters
        positions = [names[chapter] for chapter in chapters]
        assert positions == sorted(set(positions))


# --------------------------------------------------------------------------
# Tags and text
# --------------------------------------------------------------------------


def test_tags_are_what_the_tree_backs() -> None:
    for built in every_document():
        tree = built.tree
        assert built.tags == document_tags(tree)
        assert list(built.tags) == sorted(built.tags)
        assert "feature:headings" in built.tags
        assert not STRUCTURAL_TAGS & set(built.tags)
        assert ("feature:title-style" in built.tags) == tree.render.title_style
        assert sum(tag.startswith("lang:") for tag in built.tags) == 1
        assert sum(tag.startswith("length:") for tag in built.tags) == 1


def test_text_is_clean() -> None:
    for built in every_document():
        for block in built.tree.blocks:
            assert isinstance(block, Heading | Paragraph)
            text = text_of(block)
            assert text_problems(text) == [], text
            assert text == text.strip(), text
            assert "  " not in text, text
            assert text[0].isupper() or not text[0].isalpha(), text
        for run in iter_inline_runs(built.tree.blocks):
            for inline in iter_inlines(run):
                if isinstance(inline, Link):
                    link_text = inline_text(inline.inlines)
                    assert link_text == link_text.strip()
                    assert any(char.isalpha() for char in link_text)


def test_paragraph_languages_match_the_language_tag() -> None:
    for built in population():
        found = {detect_language(text_of(paragraph)) for paragraph in paragraphs(built.tree)}
        assert None not in found
        (tag,) = [tag for tag in built.tags if tag.startswith("lang:")]
        expected = {"lang:de": {"de"}, "lang:en": {"en"}, "lang:mixed": {"de", "en"}}[tag]
        assert found == expected


def sentences(tree: DocTree) -> Iterator[tuple[int, str]]:
    """The sentences of the tree's paragraphs with the number of their paragraph."""
    for number, paragraph in enumerate(paragraphs(tree)):
        for part in SENTENCE_END.split(text_of(paragraph)):
            yield number, part


def test_sentences_of_a_paragraph_open_differently() -> None:
    for built in population()[:50]:
        for paragraph in paragraphs(built.tree):
            openings = [tuple(part.split()[:3]) for part in SENTENCE_END.split(text_of(paragraph))]
            assert len(set(openings)) == len(openings), text_of(paragraph)


def test_sentences_do_not_come_back_soon() -> None:
    """A sentence is not said again within the next RECENT_SENTENCES sentences,
    so at least that many paragraphs of at most five sentences lie between."""
    apart = RECENT_SENTENCES // 5
    for built in every_document():
        last: dict[str, int] = {}
        for number, text in sentences(built.tree):
            assert number - last.get(text, -apart) >= apart, text
            last[text] = number


def test_documents_rarely_repeat_their_sentences() -> None:
    """Short documents say each sentence once; longer ones outgrow the
    templates and repeat some, far apart."""
    repeated = Counter[str]()
    total = Counter[str]()
    for built in population():
        counts = Counter(text for _, text in sentences(built.tree))
        (length,) = [tag for tag in built.tags if tag.startswith("length:")]
        repeated[length] += sum(count - 1 for count in counts.values())
        total[length] += counts.total()
    assert repeated["length:short"] / total["length:short"] < 0.01
    assert repeated.total() / total.total() < 0.20


def test_markdown_stress_sentences_keep_their_rate() -> None:
    texts = [text_of(paragraph) for built in population() for paragraph in paragraphs(built.tree)]
    with_markdown = sum(contains_markdown_char(text) for text in texts)
    assert 0.02 < with_markdown / len(texts) < 0.12


# --------------------------------------------------------------------------
# Building blocks
# --------------------------------------------------------------------------


@settings(max_examples=150, deadline=None)
@given(
    seed=st.integers(min_value=0, max_value=2**64 - 1),
    top=st.integers(min_value=1, max_value=5),
    reach=st.integers(min_value=1, max_value=5),
    chapters=st.integers(min_value=1, max_value=12),
    extra=st.integers(min_value=0, max_value=120),
)
def test_outline_levels_are_well_formed(
    seed: int, top: int, reach: int, chapters: int, extra: int
) -> None:
    deepest = min(MAX_LEVEL, top + reach)
    count = chapters + (deepest - top) + extra
    levels = outline_levels(Rng(seed), headings=count, chapters=chapters, top=top, deepest=deepest)
    assert len(levels) == count
    assert levels[0] == top
    assert levels.count(top) == chapters
    assert min(levels) == top
    assert max(levels) == deepest
    assert level_skips(levels) == ()


@pytest.mark.parametrize(
    ("count", "chapters", "top", "deepest"),
    [(5, 2, 1, 6), (3, 0, 1, 2), (8, 2, 3, 3), (8, 2, 0, 4), (8, 2, 2, 7)],
)
def test_outline_levels_refuse_impossible_outlines(
    count: int, chapters: int, top: int, deepest: int
) -> None:
    with pytest.raises(ValueError, match=r"need|cannot"):
        outline_levels(Rng(1), headings=count, chapters=chapters, top=top, deepest=deepest)


def _qualifying(levels: Sequence[int]) -> list[int]:
    """Headings whose subheadings could still move down a level: the first one
    exactly one level below, and none of them at level 6."""
    found: list[int] = []
    for index in range(len(levels) - 1):
        if levels[index + 1] != levels[index] + 1:
            continue
        end = index + 1
        while end < len(levels) and levels[end] > levels[index]:
            end += 1
        if max(levels[index + 1 : end]) < MAX_LEVEL:
            found.append(index)
    return found


@settings(max_examples=150, deadline=None)
@given(
    seed=st.integers(min_value=0, max_value=2**64 - 1),
    deepest=st.integers(min_value=3, max_value=6),
    count=st.integers(0, 3),
)
def test_skip_levels_skips_exactly_one_level_each_time(seed: int, deepest: int, count: int) -> None:
    rng = Rng(seed)
    outline = outline_levels(rng.derive("o"), headings=30, chapters=4, top=2, deepest=deepest)
    levels = (1, *outline)
    skipped = skip_levels(rng.derive("s"), levels, count=count)
    assert len(skipped) == len(levels)
    assert max(skipped) <= MAX_LEVEL
    assert all(new >= old for new, old in zip(skipped, levels, strict=True))
    skips = level_skips(skipped)
    assert len(skips) <= count
    assert all(skipped[index] == skipped[index - 1] + 2 for index in skips)
    if len(skips) < count:
        assert _qualifying(skipped) == []


def test_skip_levels_moves_a_whole_section() -> None:
    assert skip_levels(Rng(1), (1, 2, 3, 2, 1), count=1) in {
        (1, 3, 4, 3, 1),
        (1, 2, 4, 2, 1),
    }
    both = skip_levels(Rng(1), (1, 2, 1, 2), count=2)
    assert both == (1, 3, 1, 3)


def test_skip_levels_gives_up_when_nothing_qualifies() -> None:
    assert skip_levels(Rng(1), (1, 2, 3, 4, 5, 6), count=1) == (1, 2, 3, 4, 5, 6)
    assert skip_levels(Rng(1), (1, 1, 1), count=2) == (1, 1, 1)


def test_level_skips() -> None:
    assert level_skips(()) == ()
    assert level_skips((2, 4, 3, 6, 1)) == (1, 3)
    assert level_skips((1, 2, 3, 1, 2)) == ()


def test_section_labels() -> None:
    levels = (2, 3, 3, 4, 5, 2, 3)
    german: tuple[Language, ...] = ("de",) * len(levels)
    english: tuple[Language, ...] = ("en",) * len(levels)
    assert section_labels(levels, numbering="decimal", languages=german, no_break=True) == (
        "1",
        "1.1",
        "1.2",
        "1.2.1",
        "1.2.1.1",
        "2",
        "2.1",
    )
    assert section_labels(levels, numbering="section-sign", languages=german, no_break=True) == (
        "§\u00a01",
        None,
        None,
        None,
        None,
        "§\u00a02",
        None,
    )
    signs = section_labels(levels, numbering="section-sign", languages=english, no_break=False)
    assert signs[0] == "Section 1:"
    assert signs[5] == "Section 2:"
    none = section_labels(levels, numbering="none", languages=german, no_break=True)
    assert none == (None,) * len(levels)
    with pytest.raises(ValueError, match="skips a level"):
        section_labels((1, 3), numbering="decimal", languages=("de", "de"), no_break=True)


def test_section_label_spacing() -> None:
    assert section_label("de", 4, no_break=True) == "§\u00a04"
    assert section_label("de", 4, no_break=False) == "§ 4"
    assert section_label("en", 4, no_break=True) == "Section 4:"


def test_heading_languages() -> None:
    levels = (1, 2, 3, 1, 2, 1, 2, 2, 1)
    assert set(heading_languages(Rng(1), "de", levels)) == {"de"}
    for seed in range(40):
        languages = heading_languages(Rng(seed), "mixed", levels)
        chapters = [index for index, level in enumerate(levels) if level == 1]
        assert languages[chapters[0]] != languages[chapters[1]]
        for start, end in zip(chapters, [*chapters[1:], len(levels)], strict=True):
            assert len(set(languages[start:end])) == 1
    with pytest.raises(ValueError, match="chapter"):
        heading_languages(Rng(1), "de", (2, 1))


@pytest.mark.parametrize("genre", GENRES)
def test_chapter_positions(genre: Genre) -> None:
    available = chapter_count(genre)
    for seed in range(30):
        for count in (1, 2, 5, available - 1):
            positions = chapter_positions(Rng(seed), genre, count)
            assert len(positions) == count
            numbers = [position for position in positions if position is not None]
            assert numbers == sorted(set(numbers))
            assert all(0 <= position < available for position in numbers)
    assert chapter_positions(Rng(1), genre, available + 2) == (*range(available), None, None)


@pytest.mark.parametrize("genre", GENRES)
def test_heading_writer_never_repeats_a_heading(genre: Genre) -> None:
    style = plan_outline_style(Rng(3), genre)
    writer = HeadingWriter(style)
    rng = Rng(5)
    keys: list[tuple[str, ...]] = []
    for index in range(400):
        language: Language = LANGUAGES[index % 2]
        found = writer.heading(
            rng.derive(index), language=language, level=4, depth=index % 4, label=None
        )
        keys.append(phrase_key(text_of(found)))
    assert len(set(keys)) == len(keys)


def test_outline_blocks_follow_the_levels() -> None:
    style = plan_outline_style(Rng(8), "manual")
    levels = (1, 2, 3, 3, 1, 2)
    blocks = outline_blocks(
        Rng(9),
        levels=levels,
        labels=section_labels(levels, numbering="decimal", languages=("en",) * 6, no_break=True),
        languages=("en",) * 6,
        style=style,
        writer=HeadingWriter(style),
    )
    found = [block for block in blocks if isinstance(block, Heading)]
    assert [block.level for block in found] == list(levels)
    assert [text_of(block).split()[0] for block in found] == [
        "1",
        "1.1",
        "1.1.1",
        "1.1.2",
        "2",
        "2.1",
    ]
    assert isinstance(blocks[-1], Paragraph)


def test_outline_paragraph_is_in_its_language() -> None:
    for language in LANGUAGES:
        for genre in GENRES:
            style = plan_outline_style(Rng(4), genre)
            for seed in range(20):
                paragraph = outline_paragraph(Rng(seed), language, style)
                assert detect_language(text_of(paragraph)) == language


# --------------------------------------------------------------------------
# The vocabulary
# --------------------------------------------------------------------------

_FORMATTER: Final = string.Formatter()
_NOUN_PHRASE_SLOTS: Final = frozenset(
    {"team", "obj", "act", "dish", "product", "venue", "part", "device", "system"}
)
_CONTRACTING: Final = ("zu", "bei", "von", "an", "in", "zu der", "bei dem")
DRAWS: Final = 300


def _templates(language: Language, genre: Genre) -> list[str]:
    vocabulary = VOCABULARIES[language]
    words = vocabulary.genres[genre]
    return [
        *words.titles,
        *(chapter.title for chapter in words.chapters),
        *words.sections,
        *words.details,
        *words.long_headings,
        *_sentence_templates(language, genre),
        *vocabulary.details,
        *vocabulary.long_headings,
    ]


def _sentence_templates(language: Language, genre: Genre) -> list[str]:
    """Every sentence a document of ``genre`` can say: its chapters', its own and the shared."""
    vocabulary = VOCABULARIES[language]
    words = vocabulary.genres[genre]
    return [
        *(sentence for chapter in words.chapters for sentence in chapter.sentences),
        *words.sentences,
        *vocabulary.sentences,
    ]


#: The least each pool holds (ADR 0024): sentences that belong under one
#: chapter, sentences that fit the whole genre, and sentences that fit any genre.
CHAPTER_SENTENCES: Final = 5
GENRE_SENTENCES: Final = 50
SHARED_SENTENCES: Final = 50


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("genre", GENRES)
def test_sentence_pools_are_large_and_distinct(language: Language, genre: Genre) -> None:
    vocabulary = VOCABULARIES[language]
    words = vocabulary.genres[genre]
    for chapter in words.chapters:
        assert len(chapter.sentences) >= CHAPTER_SENTENCES, chapter.title
    assert len(words.sentences) >= GENRE_SENTENCES
    assert len(vocabulary.sentences) >= SHARED_SENTENCES
    every = _sentence_templates(language, genre)
    repeated = [template for template, count in Counter(every).items() if count > 1]
    assert repeated == []


def _heading_templates(language: Language, genre: Genre) -> list[str]:
    vocabulary = VOCABULARIES[language]
    words = vocabulary.genres[genre]
    return [
        *words.titles,
        *(chapter.title for chapter in words.chapters),
        *words.sections,
        *words.details,
        *words.long_headings,
        *vocabulary.details,
        *vocabulary.long_headings,
    ]


def _literal(template: str) -> str:
    return " ".join(literal for literal, _, _, _ in _FORMATTER.parse(template))


def _phrases(language: Language, genre: Genre) -> list[Phrase]:
    vocabulary = VOCABULARIES[language]
    return [*vocabulary.genres[genre].parts, *vocabulary.devices, *vocabulary.systems]


def _forms(value: Phrase) -> tuple[str, ...]:
    return tuple(value) if isinstance(value, NounPhrase) else (value,)


def _margin(text: str, language: Language) -> int:
    scores = language_scores(text)
    other: Language = "en" if language == "de" else "de"
    return scores[language] - scores[other]


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("genre", GENRES)
def test_every_template_fills(language: Language, genre: Genre) -> None:
    pool = outline_pool(language, genre)
    known = set(pool.slots)
    rng = Rng.from_labels("fill", language, genre)
    for template in _templates(language, genre):
        for _, field, _, _ in _FORMATTER.parse(template):
            if field is not None:
                assert field.split(".", 1)[0].removesuffix("2") in known, (template, field)
    for tier in TIERS:
        for _ in range(DRAWS):
            outline_heading(rng, language, genre, tier)
    for _ in range(DRAWS):
        outline_title(rng, language, genre)
        outline_sentence(rng, language, genre)
    for position in range(chapter_count(genre)):
        for template in VOCABULARIES[language].genres[genre].chapters[position].sentences:
            filled = fill(template, pool, rng)
            assert text_problems(filled) == [], filled
            assert detect_language(filled) == language, filled


@pytest.mark.parametrize("genre", GENRES)
def test_german_noun_phrase_slots_name_their_case(genre: Genre) -> None:
    for template in _templates("de", genre):
        for _, field, _, _ in _FORMATTER.parse(template):
            if field is None:
                continue
            name, _, form = field.partition(".")
            if name in _NOUN_PHRASE_SLOTS:
                allowed = {"nom", "acc", "dat", "gen"} | (
                    {"loc"} if name == "venue" else set[str]()
                )
                assert form in allowed, (template, field)
            else:
                assert form == "", (template, field)
            if name in _NOUN_PHRASE_SLOTS or name == "date":
                for preposition in _CONTRACTING:
                    assert f" {preposition} {{{field}" not in template, (template, preposition)


@pytest.mark.parametrize("genre", GENRES)
def test_german_noun_phrases_have_their_articles(genre: Genre) -> None:
    articles = {
        "der ": ("den ", "dem ", "des "),
        "die ": ("die ", "der ", "der "),
        "das ": ("das ", "dem ", "des "),
    }
    for value in _phrases("de", genre):
        assert isinstance(value, NounPhrase)
        article = value.nom[:4]
        assert article in articles, value
        accusative, dative, genitive = articles[article]
        assert value.acc.startswith(accusative), value
        assert value.dat.startswith(dative), value
        assert value.gen.startswith(genitive), value


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("genre", GENRES)
def test_sentences_identify_their_language(language: Language, genre: Genre) -> None:
    for template in _sentence_templates(language, genre):
        assert _margin(_literal(template), language) >= 1, template
    for value in _phrases(language, genre):
        for form in _forms(value):
            assert _margin(form, language) >= 0, form
    rng = Rng.from_labels("detect", language, genre)
    for _ in range(DRAWS):
        text = outline_sentence(rng, language, genre)
        assert detect_language(text) == language, text


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("genre", GENRES)
def test_long_headings_have_ten_words_or_more(language: Language, genre: Genre) -> None:
    rng = Rng.from_labels("long", language, genre)
    for _ in range(DRAWS):
        text = outline_heading(rng, language, genre, "long")
        assert len(text.split()) >= 10, text


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("genre", GENRES)
def test_vocabulary_is_clean(language: Language, genre: Genre) -> None:
    for template in _templates(language, genre):
        assert not contains_markdown_char(_literal(template)), template
    for value in _phrases(language, genre):
        for form in _forms(value):
            assert not contains_markdown_char(form), form
            assert text_problems(form) == [], form
    rng = Rng.from_labels("clean", language, genre)
    drawn = [
        *(outline_heading(rng, language, genre, tier) for tier in TIERS for _ in range(DRAWS)),
        *(outline_title(rng, language, genre) for _ in range(DRAWS)),
        *(outline_sentence(rng, language, genre) for _ in range(DRAWS)),
        *(
            outline_chapter(rng, language, genre, position)
            for position in range(chapter_count(genre))
        ),
    ]
    for text in drawn:
        assert text_problems(text) == [], text
        assert text == text.strip(), text
        assert "  " not in text, text
        assert text[0].isupper() or not text[0].isalpha(), text


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("genre", GENRES)
def test_heading_vocabulary_has_no_repeats(language: Language, genre: Genre) -> None:
    keys = [phrase_key(template) for template in _heading_templates(language, genre)]
    repeated = [key for key, count in Counter(keys).items() if count > 1]
    assert repeated == []


@pytest.mark.parametrize("genre", GENRES)
def test_chapters_are_parallel_across_languages(genre: Genre) -> None:
    lengths = {len(VOCABULARIES[language].genres[genre].chapters) for language in LANGUAGES}
    assert lengths == {chapter_count(genre)}
    for language in LANGUAGES:
        for position, chapter in enumerate(VOCABULARIES[language].genres[genre].chapters):
            assert len(chapter.sections) >= 2, chapter
            sections = chapter_sections(Rng(position), language, genre, position)
            assert sorted(sections) == sorted(chapter.sections)


@pytest.mark.parametrize("language", LANGUAGES)
def test_outline_pools_extend_the_prose_pools(language: Language) -> None:
    for genre in GENRES:
        pool = outline_pool(language, genre)
        assert set(pool.slots) == set(POOLS[language].slots) | {"part", "device", "system"}
        assert pool.function_words == POOLS[language].function_words


def test_phrase_key_ignores_case_typography_and_punctuation() -> None:
    assert phrase_key("„Wartung“ – Teil\u00a0A") == phrase_key('"wartung" - teil a')
    assert phrase_key("Wer entscheidet?") == ("wer", "entscheidet")
    assert phrase_key("Wartung") != phrase_key("Wartungsplan")
