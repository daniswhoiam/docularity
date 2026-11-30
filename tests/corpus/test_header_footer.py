"""The ``header-footer`` category: letters, memos and reports with page regions.

Every property is measured on the finished trees: which regions a document
has and in which page slots, what they say, whether a header repeats the
title, and whether the body is long enough for every slot to be shown.
Documents 0 to 24 of three seeds are rendered and read back with the
independent reader.
"""

from __future__ import annotations

import hashlib
import math
import os
import re
import subprocess
import sys
from collections import Counter
from collections.abc import Iterator
from functools import cache
from pathlib import Path
from typing import Final

import pytest

from docularity.corpus.build import heading, para
from docularity.corpus.categories.base import BuiltDocument, document_tags, word_count
from docularity.corpus.categories.header_footer import (
    RegionKinds,
    RegionPlan,
    build_header_footer,
    build_regions,
    draw_letterhead,
    plan_regions,
    visible_slots,
)
from docularity.corpus.content import Language, detect_language, english, german
from docularity.corpus.content.stress import text_problems
from docularity.corpus.generator import document_rng
from docularity.corpus.producers import PythonDocxProducer
from docularity.corpus.tree import (
    DocTree,
    Heading,
    Paragraph,
    Region,
    Strong,
    inline_text,
    iter_inline_runs,
)
from docularity.rng import Rng
from support.docx_text import assert_matches_tree, read_package

CATEGORY: Final = "header-footer"
SEED: Final = 2026
POPULATION: Final = 200
CORPUS: Final = 25
PRODUCER: Final = PythonDocxProducer()

#: The most words a page of body text holds; a body of n words fills at least
#: ceil(n / 450) pages.
WORDS_PER_PAGE: Final = 450
#: Pages a document needs for its regions to be shown, by the number of page
#: slots in use: the first-page variant needs a second page for the default,
#: the even-page variant a third page for the default. One page more is kept
#: as a safety margin.
PAGES_NEEDED: Final = {1: 1, 2: 2, 3: 3}
SAFETY_PAGES: Final = 1

PAGE_NUMBER: Final = re.compile(
    r"\b(?:Seite|Page|Blatt|Sheet|S\.|p\.|pp\.)\s*\d|\d+\s*(?:/|von|of)\s*\d+|^\W*\d+\W*$",
    re.IGNORECASE,
)
MEMO_LABELS: Final = frozenset({"An:", "To:"})
KINDS: Final[tuple[RegionKinds, ...]] = ("header", "footer", "both")
ORGANISATIONS: Final = (*german.ORGANISATIONS, *english.ORGANISATIONS)


@cache
def documents(seed: int, count: int) -> tuple[BuiltDocument, ...]:
    return tuple(build_header_footer(document_rng(seed, CATEGORY, i), i) for i in range(count))


def population() -> tuple[BuiltDocument, ...]:
    return documents(SEED, POPULATION)


def share(hits: int, total: int = POPULATION) -> float:
    return hits / total


def regions(tree: DocTree, kind: str) -> list[Region]:
    return [region for region in tree.regions if region.kind == kind]


def slots_used(tree: DocTree) -> int:
    return max(len(regions(tree, "header")), len(regions(tree, "footer")))


def region_texts(tree: DocTree) -> list[str]:
    return [inline_text(block.inlines) for region in tree.regions for block in region.blocks]


def heading_texts(tree: DocTree) -> list[str]:
    return [inline_text(block.inlines) for block in tree.blocks if isinstance(block, Heading)]


def body_texts(tree: DocTree) -> set[str]:
    """Every text unit of the body except headings."""
    return {
        inline_text(run)
        for run in iter_inline_runs([b for b in tree.blocks if not isinstance(b, Heading)])
    }


def body_words(tree: DocTree) -> int:
    return sum(len(inline_text(run).split()) for run in iter_inline_runs(tree.blocks))


def has_running_title(tree: DocTree) -> bool:
    headers = regions(tree, "header")
    first = tree.blocks[0]
    return (
        bool(headers)
        and isinstance(first, Heading)
        and first.level == 1
        and len(headers[0].blocks) == 1
        and inline_text(headers[0].blocks[0].inlines) == inline_text(first.inlines)
    )


def kind_of(tree: DocTree) -> str:
    """Letter, memo or report, judged from the body."""
    starts = {
        inline_text(block.inlines[:1])
        for block in tree.blocks
        if isinstance(block, Paragraph) and isinstance(block.inlines[0], Strong)
    }
    if starts & MEMO_LABELS:
        return "memo"
    if not any(isinstance(block, Heading) for block in tree.blocks):
        return "letter"
    return "report"


# --------------------------------------------------------------------------
# Determinism, validity, rendering
# --------------------------------------------------------------------------


def test_the_same_stream_builds_the_same_document() -> None:
    for index in range(5):
        first = build_header_footer(document_rng(SEED, CATEGORY, index), index)
        assert first == build_header_footer(document_rng(SEED, CATEGORY, index), index)


def test_documents_differ() -> None:
    assert len({built.tree.model_dump_json() for built in population()}) == POPULATION


_HASH_SCRIPT: Final = """
import hashlib, sys
from docularity.corpus.categories.header_footer import build_header_footer
from docularity.corpus.generator import document_rng

for index in range(int(sys.argv[2])):
    built = build_header_footer(document_rng(int(sys.argv[1]), "header-footer", index), index)
    print(hashlib.sha256(built.tree.model_dump_json().encode()).hexdigest(), *built.tags)
"""


def test_documents_are_identical_across_processes_and_hash_seeds(tmp_path: Path) -> None:
    expected = [
        " ".join((hashlib.sha256(built.tree.model_dump_json().encode()).hexdigest(), *built.tags))
        for built in documents(SEED, CORPUS)
    ]
    for hash_seed in ("0", "4242"):
        completed = subprocess.run(
            [sys.executable, "-c", _HASH_SCRIPT, str(SEED), str(CORPUS)],
            capture_output=True,
            text=True,
            env=dict(os.environ, PYTHONHASHSEED=hash_seed),
            cwd=tmp_path,
            check=True,
            timeout=300,
        )
        assert completed.stdout.splitlines() == expected


@pytest.mark.parametrize("seed", [SEED, 7, 913])
def test_documents_are_valid_and_render_exactly(seed: int) -> None:
    for built in documents(seed, CORPUS):
        tree = built.tree
        assert DocTree.model_validate(tree.model_dump(mode="json")) == tree
        assert_matches_tree(tree, read_package(PRODUCER.render(tree)))


def test_tags_are_exactly_what_the_tree_backs() -> None:
    for built in population():
        assert built.tags == document_tags(built.tree)
        assert {"feature:header", "feature:footer"} & set(built.tags)
        assert built.tree.footnotes == ()


# --------------------------------------------------------------------------
# Which regions
# --------------------------------------------------------------------------


def _variant(tree: DocTree) -> str:
    kinds = {region.kind for region in tree.regions}
    return "both" if len(kinds) == 2 else next(iter(kinds))


def test_every_document_has_a_header_a_footer_or_both() -> None:
    variants = Counter(_variant(built.tree) for built in population())
    assert sum(variants.values()) == POPULATION
    assert 0.22 <= share(variants["header"]) <= 0.42
    assert 0.17 <= share(variants["footer"]) <= 0.37
    assert 0.3 <= share(variants["both"]) <= 0.55
    assert {_variant(built.tree) for built in documents(SEED, CORPUS)} == {
        "header",
        "footer",
        "both",
    }


def test_first_page_and_even_page_variants_are_a_minority() -> None:
    slots = Counter(slots_used(built.tree) for built in population())
    assert 0.12 <= share(slots[2] + slots[3]) <= 0.35
    assert 0.03 <= share(slots[3]) <= 0.12
    assert {slots_used(built.tree) for built in documents(SEED, CORPUS)} == {1, 2, 3}


def test_every_region_is_shown_because_the_body_is_long_enough() -> None:
    """Pages are at least ceil(words / 450); the slots in use need their pages
    plus one to spare. Documents with variants are therefore longer."""
    for built in (*population(), *documents(7, CORPUS), *documents(913, CORPUS)):
        tree = built.tree
        pages = math.ceil(body_words(tree) / WORDS_PER_PAGE)
        assert pages >= PAGES_NEEDED[slots_used(tree)] + SAFETY_PAGES or slots_used(tree) == 1


def test_documents_with_variants_are_longer() -> None:
    by_slots: dict[int, list[int]] = {1: [], 2: [], 3: []}
    for built in population():
        by_slots[slots_used(built.tree)].append(body_words(built.tree))
    assert min(by_slots[2]) > 900
    assert min(by_slots[3]) > 1350
    assert sorted(by_slots[1])[len(by_slots[1]) // 2] < sorted(by_slots[2])[len(by_slots[2]) // 2]


# --------------------------------------------------------------------------
# What the regions say
# --------------------------------------------------------------------------


def test_region_texts_are_short_lines() -> None:
    paragraphs = Counter(len(region.blocks) for b in population() for region in b.tree.regions)
    assert set(paragraphs) == {1, 2}
    assert 0.1 <= paragraphs[2] / sum(paragraphs.values()) <= 0.35
    for built in population():
        for text in region_texts(built.tree):
            assert 1 <= len(text.split()) <= 12, text


def test_no_region_text_looks_like_a_page_number() -> None:
    for built in (*population(), *documents(7, CORPUS), *documents(913, CORPUS)):
        for text in region_texts(built.tree):
            assert PAGE_NUMBER.search(text) is None, text


def test_a_share_of_headers_repeats_the_title() -> None:
    running = [built for built in population() if has_running_title(built.tree)]
    assert 0.15 <= share(len(running)) <= 0.35
    assert any(has_running_title(built.tree) for built in documents(SEED, CORPUS))


def test_other_region_texts_differ_from_every_heading_and_from_the_body() -> None:
    for built in population():
        tree = built.tree
        shared_with_headings = set(region_texts(tree)) & set(heading_texts(tree))
        if has_running_title(tree):
            assert shared_with_headings == {heading_texts(tree)[0]}
            assert region_texts(tree).count(heading_texts(tree)[0]) == 1
        else:
            assert shared_with_headings == set()
        assert not set(region_texts(tree)) & body_texts(tree)


def test_region_texts_differ_from_one_another() -> None:
    for built in population():
        texts = region_texts(built.tree)
        assert len(set(texts)) == len(texts), texts


def test_a_document_names_one_organisation() -> None:
    """Title and regions name the letterhead's organisation, never another one."""
    checked = 0
    for built in population():
        tree = built.tree
        named_in_regions = {org for org in ORGANISATIONS for t in region_texts(tree) if org in t}
        named_in_title = {org for org in ORGANISATIONS for t in heading_texts(tree)[:1] if org in t}
        assert len(named_in_regions) <= 1, named_in_regions
        if named_in_regions and named_in_title:
            assert named_in_regions == named_in_title
            checked += 1
    assert checked > 0


# --------------------------------------------------------------------------
# Bodies, text, languages, sizes
# --------------------------------------------------------------------------


def test_letters_memos_and_reports() -> None:
    kinds = Counter(kind_of(built.tree) for built in population())
    assert 0.25 <= share(kinds["letter"]) <= 0.45
    assert 0.15 <= share(kinds["memo"]) <= 0.35
    assert 0.3 <= share(kinds["report"]) <= 0.5
    for built in population():
        if kind_of(built.tree) != "letter":
            continue
        blocks = built.tree.blocks
        paragraphs = [block for block in blocks if isinstance(block, Paragraph)]
        assert len(paragraphs) == len(blocks)
        assert any(isinstance(block.inlines[0], Strong) for block in paragraphs[3:6])


def test_a_letter_continues_after_its_salutation_as_its_language_writes() -> None:
    """After the comma of the salutation, a German letter goes on in lower
    case ("Sehr geehrte Frau Weiß, vielen Dank ..."), an English one in upper
    case ("Dear Ms Hughes, Thank you ...")."""
    languages: Counter[str] = Counter()
    for built in population():
        if kind_of(built.tree) != "letter":
            continue
        texts = [inline_text(run) for run in iter_inline_runs(built.tree.blocks)]
        salutation = next(index for index, text in enumerate(texts) if text.endswith(","))
        opening = texts[salutation + 1]
        language = detect_language(opening)
        assert language is not None, opening
        languages[language] += 1
        assert opening[0].islower() if language == "de" else opening[0].isupper(), opening
    assert languages["de"] > 10
    assert languages["en"] > 10


def test_no_two_headings_share_text_and_level() -> None:
    for built in population():
        headings = [
            (block.level, inline_text(block.inlines))
            for block in built.tree.blocks
            if isinstance(block, Heading)
        ]
        assert len(set(headings)) == len(headings), headings


def _all_runs(tree: DocTree) -> Iterator[str]:
    for run in iter_inline_runs(tree.blocks):
        yield inline_text(run)
    yield from region_texts(tree)


def test_all_text_is_clean() -> None:
    for built in population():
        for text in _all_runs(built.tree):
            assert text_problems(text) == [], text
            assert text == text.strip(), text
            assert "  " not in text, text


def test_language_shares() -> None:
    tags = Counter(tag for built in population() for tag in built.tags if tag.startswith("lang:"))
    assert 0.3 <= share(tags["lang:de"]) <= 0.52
    assert 0.3 <= share(tags["lang:en"]) <= 0.52
    assert 0.1 <= share(tags["lang:mixed"]) <= 0.3


def test_regions_are_in_one_language_and_that_of_the_document() -> None:
    for built in population():
        found = {detect_language(text) for text in region_texts(built.tree)} - {None}
        assert len(found) <= 1, found
        (tag,) = [tag for tag in built.tags if tag.startswith("lang:")]
        if tag != "lang:mixed":
            assert found <= {tag.removeprefix("lang:")}, (tag, found)


def test_sizes_vary_from_a_short_letter_to_long_reports() -> None:
    words = [word_count(built.tree) for built in population()]
    assert min(words) < 300
    assert max(words) >= 6000
    assert 0.6 <= share(sum(count <= 1800 for count in words)) <= 0.85
    tags = Counter(tag for built in population() for tag in built.tags if tag.startswith("length:"))
    assert 0.35 <= share(tags["length:short"]) <= 0.65
    assert 0.2 <= share(tags["length:medium"]) <= 0.45
    assert 0.07 <= share(tags["length:long"]) <= 0.25


# --------------------------------------------------------------------------
# The building blocks other categories compose
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("words", "slots"),
    [(0, 1), (450, 1), (900, 1), (901, 2), (1350, 2), (1351, 3), (9000, 3)],
)
def test_visible_slots(words: int, slots: int) -> None:
    assert visible_slots(words) == slots


def test_plan_regions_only_draws_slots_the_body_shows() -> None:
    for seed in range(200):
        words = 100 + 15 * seed
        plan = plan_regions(Rng(seed), body_words=words, has_title=seed % 2 == 0)
        assert plan.slots <= visible_slots(words)
        assert not plan.running_title or (seed % 2 == 0 and plan.kinds != "footer")
        build_regions(Rng(seed), "de", plan, body_words=words, title="Jahresbericht")


def test_build_regions_refuses_what_would_not_be_shown() -> None:
    with pytest.raises(ValueError, match="does not surely show"):
        build_regions(Rng(1), "en", RegionPlan("both", 2, False), body_words=900)
    with pytest.raises(ValueError, match="running title"):
        build_regions(Rng(1), "en", RegionPlan("header", 1, True), body_words=300)
    with pytest.raises(ValueError, match="running title"):
        build_regions(Rng(1), "en", RegionPlan("footer", 1, True), body_words=300, title="T")
    with pytest.raises(ValueError, match="page slots"):
        build_regions(Rng(1), "en", RegionPlan("both", 4, False), body_words=9000)


@pytest.mark.parametrize("language", ["de", "en"])
def test_build_regions_fills_the_slots_it_plans(language: Language) -> None:
    for seed in range(60):
        kinds = KINDS[seed % 3]
        slots = 1 + seed % 3
        plan = RegionPlan(kinds, slots, running_title=kinds != "footer" and seed % 2 == 0)
        avoid = {"Vertraulich", "Confidential", "Intern", "Internal"}
        built = build_regions(
            Rng(seed), language, plan, body_words=2000, title="Titel", avoid=avoid
        )
        counts = Counter(region.kind for region in built)
        assert set(counts) == ({"header", "footer"} if kinds == "both" else {kinds})
        assert max(counts.values()) == slots
        texts = [inline_text(block.inlines) for region in built for block in region.blocks]
        assert len(set(texts)) == len(texts)
        assert not set(texts) & avoid
        if plan.running_title:
            first_header = next(region for region in built if region.kind == "header")
            assert [inline_text(b.inlines) for b in first_header.blocks] == ["Titel"]
        else:
            assert "Titel" not in texts
        assert DocTree(schema_version="1", blocks=(heading(1, "Titel"), para("x")), regions=built)


def test_a_letterhead_keeps_its_organisation_in_every_line() -> None:
    letterhead = draw_letterhead(Rng(3), "de")
    for seed in range(40):
        built = build_regions(
            Rng(seed), "de", RegionPlan("both", 3, False), body_words=3000, letterhead=letterhead
        )
        for region in built:
            for block in region.blocks:
                text = inline_text(block.inlines)
                named = {org for org in ORGANISATIONS if org in text}
                assert named <= {letterhead.organisation}, text
