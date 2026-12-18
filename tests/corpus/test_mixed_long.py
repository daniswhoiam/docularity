"""The ``mixed-long`` category: long documents that combine everything.

Every requirement is measured on the finished trees, never taken from the
builder's plan: the length in words, the title and the levels of the outline,
the running text, the lists, tables, footnotes and page regions, where the
tables and lists stand, which block follows which, and where the footnote
references sit. Documents 0 to 24 of three seeds are rendered and read back
with the independent reader.
"""

from __future__ import annotations

import hashlib
import itertools
import os
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Iterator, Sequence
from functools import cache
from pathlib import Path
from statistics import mean, median
from typing import Final

import pytest

from docularity.canonical import pretty_json
from docularity.corpus.build import em, fn_ref, heading, para, strong
from docularity.corpus.build import inlines as make_inlines
from docularity.corpus.categories import mixed_long
from docularity.corpus.categories.base import BuiltDocument, document_tags, word_count
from docularity.corpus.categories.deep_headings import document_sentences, plan_outline_style
from docularity.corpus.categories.footnotes import NoteStyle, build_footnote, footnote_id
from docularity.corpus.categories.mixed_long import (
    CELL_NOTE_SHARE,
    GENRE_LISTS,
    GENRE_TABLES,
    MAX_FOOTNOTES,
    MAX_LISTS,
    MAX_TABLES,
    MAX_WORDS,
    MERGED_SHARE,
    MIN_FOOTNOTES,
    MIN_LISTS,
    MIN_TABLES,
    MIN_WORDS,
    REGION_SLOTS,
    RUNNING_TITLE_SHARE,
    TITLE_STYLE_SHARE,
    GroupSpec,
    MixedLongPlan,
    add_cell_footnotes,
    build_mixed_long,
    cell_anchors,
    group_blocks,
    joined_paragraph,
    letterhead_for,
    number_footnotes,
    plan_groups,
    plan_mixed_long,
    rewrite_block,
    table_specs,
)
from docularity.corpus.categories.nested_lists import SentenceDeck, TextStyle
from docularity.corpus.categories.table_blocks import (
    GENRE_MERGES,
    WORDS,
    TableSpec,
    has_merged_cells,
    table_problems,
)
from docularity.corpus.content import Language, detect_language, english, german
from docularity.corpus.content.lists import starts_like_marker
from docularity.corpus.content.notes import NOTES_POOLS
from docularity.corpus.content.outline_model import GENRES
from docularity.corpus.content.stress import is_emoji_code_point, plain_typography, text_problems
from docularity.corpus.generator import document_rng
from docularity.corpus.producers import PythonDocxProducer
from docularity.corpus.tree import (
    Block,
    DocTree,
    Footnote,
    FootnoteRef,
    Heading,
    Inline,
    ListBlock,
    Paragraph,
    Table,
    TableCell,
    TableRow,
    Text,
    cell_blocks,
    inline_text,
    iter_inline_runs,
    iter_inlines,
    list_depth,
)
from docularity.rng import Rng
from support.docx_text import assert_matches_tree, read_package

CATEGORY: Final = "mixed-long"
SEED: Final = 2026
OTHER_SEEDS: Final = (7, 913)
CORPUS: Final = 25
POPULATION: Final = 200
PRODUCER: Final = PythonDocxProducer()

KINDS: Final = ("heading", "paragraph", "list", "table")
ORGANISATIONS: Final = (*german.ORGANISATIONS, *english.ORGANISATIONS)


@cache
def documents(seed: int, count: int) -> tuple[BuiltDocument, ...]:
    return tuple(build_mixed_long(document_rng(seed, CATEGORY, i), i) for i in range(count))


def corpus() -> tuple[BuiltDocument, ...]:
    """The 25 documents the generator makes for seed 2026."""
    return documents(SEED, CORPUS)


def population() -> tuple[BuiltDocument, ...]:
    """200 documents of seed 2026: enough to measure the category's distributions."""
    return documents(SEED, POPULATION)


def every_document() -> tuple[BuiltDocument, ...]:
    """The population and the corpora of two other seeds."""
    return (*population(), *(built for seed in OTHER_SEEDS for built in documents(seed, CORPUS)))


@cache
def plans() -> tuple[MixedLongPlan, ...]:
    return tuple(
        plan_mixed_long(document_rng(SEED, CATEGORY, i).derive("plan"), i)
        for i in range(POPULATION)
    )


def share(hits: int, total: int = POPULATION) -> float:
    return hits / total


# --------------------------------------------------------------------------
# Reading a tree
# --------------------------------------------------------------------------


def kind_of(block: Block) -> str:
    if isinstance(block, Heading):
        return "heading"
    if isinstance(block, Paragraph):
        return "paragraph"
    if isinstance(block, ListBlock):
        return "list"
    return "table"


def headings(tree: DocTree) -> list[Heading]:
    return [block for block in tree.blocks if isinstance(block, Heading)]


def body_lists(tree: DocTree) -> list[ListBlock]:
    return [block for block in tree.blocks if isinstance(block, ListBlock)]


def body_tables(tree: DocTree) -> list[Table]:
    return [block for block in tree.blocks if isinstance(block, Table)]


def transitions(trees: Sequence[DocTree]) -> Counter[tuple[str, str]]:
    """How often a block of one type is directly followed by one of another, in the body."""
    return Counter(
        (kind_of(before), kind_of(after))
        for tree in trees
        for before, after in itertools.pairwise(tree.blocks)
    )


def slots_used(tree: DocTree) -> int:
    return max(Counter(region.kind for region in tree.regions).values())


def region_texts(tree: DocTree) -> list[str]:
    return [inline_text(block.inlines) for region in tree.regions for block in region.blocks]


def title_text(tree: DocTree) -> str:
    title = tree.blocks[0]
    assert isinstance(title, Heading)
    return inline_text(title.inlines)


def has_running_title(tree: DocTree) -> bool:
    headers = [region for region in tree.regions if region.kind == "header"]
    shown = [inline_text(block.inlines) for block in headers[0].blocks] if headers else []
    return shown == [title_text(tree)]


def note_text(note: Footnote) -> str:
    return " ".join(inline_text(block.inlines) for block in note.blocks)


def _item_runs(block: ListBlock) -> Iterator[tuple[Inline, ...]]:
    for item in block.items:
        yield item.inlines
        for sublist in item.sublists:
            yield from _item_runs(sublist)


def placed_runs(tree: DocTree) -> Iterator[tuple[str, int, tuple[Inline, ...]]]:
    """(where, block index, run) of every text unit of the body: ``heading``,
    ``paragraph``, ``item`` (of a list in the body) or ``cell`` (of a table)."""
    for index, block in enumerate(tree.blocks):
        if isinstance(block, Heading):
            yield "heading", index, block.inlines
        elif isinstance(block, Paragraph):
            yield "paragraph", index, block.inlines
        elif isinstance(block, ListBlock):
            for run in _item_runs(block):
                yield "item", index, run
        else:
            for row in block.rows:
                for cell in row.cells:
                    for run in iter_inline_runs(cell_blocks(cell)):
                        yield "cell", index, run


def reference_places(tree: DocTree) -> list[tuple[str, str]]:
    """(where, footnote id) of every reference in the body, in reading order."""
    return [
        (where, inline.id)
        for where, _, run in placed_runs(tree)
        for inline in iter_inlines(run)
        if isinstance(inline, FootnoteRef)
    ]


def all_texts(tree: DocTree) -> Iterator[str]:
    for run in iter_inline_runs(tree.blocks):
        yield inline_text(run)
    for note in tree.footnotes:
        for block in note.blocks:
            yield inline_text(block.inlines)
    yield from region_texts(tree)


def group_positions(tree: DocTree) -> list[float]:
    """Where each list and table of the body stands, from 0 (start) to 1 (end)."""
    last = len(tree.blocks) - 1
    return [
        index / last
        for index, block in enumerate(tree.blocks)
        if isinstance(block, ListBlock | Table)
    ]


def group_contexts(tree: DocTree) -> list[str]:
    """For every run of lists and tables directly after one another: whether it
    stands right after a heading (``start``), right before one or at the end of
    the document (``end``), or between paragraphs (``middle``)."""
    kinds = [kind_of(block) for block in tree.blocks]
    found: list[str] = []
    index = 0
    while index < len(kinds):
        if kinds[index] not in ("list", "table"):
            index += 1
            continue
        stop = index
        while stop + 1 < len(kinds) and kinds[stop + 1] in ("list", "table"):
            stop += 1
        after = kinds[stop + 1] if stop + 1 < len(kinds) else "heading"
        if kinds[index - 1] == "heading":
            found.append("start")
        elif after == "heading":
            found.append("end")
        else:
            found.append("middle")
        index = stop + 1
    return found


def language_of(built: BuiltDocument) -> str:
    (tag,) = [tag for tag in built.tags if tag.startswith("lang:")]
    return tag.removeprefix("lang:")


def body_languages(tree: DocTree) -> set[Language]:
    """Languages detected in the body's paragraphs, list items and cells.

    Regions and footnotes are left out: the language tag counts them, so a
    region or note in the wrong language would turn a document into a
    ``mixed`` one and hide itself from a check against the tag.
    """
    found: set[Language] = set()
    for run in iter_inline_runs([block for block in tree.blocks if not isinstance(block, Heading)]):
        language = detect_language(inline_text(run))
        if language is not None:
            found.add(language)
    return found


def opening_language(tree: DocTree) -> Language:
    """The language of the first paragraph whose language can be told: the one
    the document opens in, which its title shares."""
    for block in tree.blocks:
        if isinstance(block, Paragraph):
            language = detect_language(inline_text(block.inlines))
            if language is not None:
                return language
    raise AssertionError("no paragraph of the body has a language that can be told")


# --------------------------------------------------------------------------
# Determinism, validity, rendering, speed
# --------------------------------------------------------------------------


def test_the_same_stream_builds_the_same_document() -> None:
    for index in range(3):
        first = build_mixed_long(document_rng(SEED, CATEGORY, index), index)
        again = build_mixed_long(document_rng(SEED, CATEGORY, index), index)
        assert first == again
        assert pretty_json(first.tree) == pretty_json(again.tree)


def test_documents_differ() -> None:
    assert len({built.tree.model_dump_json() for built in population()}) == POPULATION


_DIGEST_SCRIPT: Final = """
import hashlib, sys
from docularity.canonical import pretty_json
from docularity.corpus.categories.mixed_long import build_mixed_long
from docularity.corpus.generator import document_rng

digest = hashlib.sha256()
for index in range(int(sys.argv[2])):
    built = build_mixed_long(document_rng(int(sys.argv[1]), "mixed-long", index), index)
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
def test_documents_do_not_depend_on_the_process_or_the_hash_seed(
    hash_seed: str, tmp_path: Path
) -> None:
    completed = subprocess.run(
        [sys.executable, "-c", _DIGEST_SCRIPT, str(SEED), str(CORPUS)],
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONHASHSEED": hash_seed},
        cwd=tmp_path,
        check=True,
        timeout=300,
    )
    assert completed.stdout.strip() == _digest(corpus())


@pytest.mark.parametrize("seed", [SEED, *OTHER_SEEDS])
def test_documents_are_valid_and_render_exactly(seed: int) -> None:
    for built in documents(seed, CORPUS):
        tree = built.tree
        assert DocTree.model_validate(tree.model_dump(mode="json")) == tree
        assert_matches_tree(tree, read_package(PRODUCER.render(tree)))


@pytest.mark.parametrize(
    ("seed", "index"), [(0, 0), (1, 1000), (2**64 - 1, 7), (123_456_789, 24), (5, 99_999)]
)
def test_any_seed_and_index_build_a_document_that_renders(seed: int, index: int) -> None:
    built = build_mixed_long(document_rng(seed, CATEGORY, index), index)
    assert DocTree.model_validate(built.tree.model_dump(mode="json")) == built.tree
    assert MIN_WORDS <= word_count(built.tree) <= MAX_WORDS
    assert_matches_tree(built.tree, read_package(PRODUCER.render(built.tree)))


def test_rendering_is_byte_identical() -> None:
    for built in corpus()[:3]:
        assert PRODUCER.render(built.tree) == PRODUCER.render(built.tree)


def test_building_a_document_takes_well_under_a_second() -> None:
    durations: list[float] = []
    for index in range(CORPUS):
        rng = document_rng(SEED, CATEGORY, index)
        start = time.process_time()
        build_mixed_long(rng, index)
        durations.append(time.process_time() - start)
    # Processor time, with room for a machine several times slower than a current laptop:
    # the bounds catch a build that stops being linear in the document, not a slow machine.
    assert median(durations) < 1.0, durations
    assert max(durations) < 5.0, durations


def test_tags_are_exactly_what_the_tree_backs() -> None:
    required = {
        "feature:headings",
        "feature:lists",
        "feature:nested-lists",
        "feature:tables",
        "feature:footnotes",
        "length:long",
    }
    for built in every_document():
        assert built.tags == document_tags(built.tree)
        assert required <= set(built.tags)
        assert {"feature:header", "feature:footer"} & set(built.tags)


# --------------------------------------------------------------------------
# What every document has, measured on the tree
# --------------------------------------------------------------------------


def test_every_document_has_3500_to_9000_words() -> None:
    for built in every_document():
        assert MIN_WORDS <= word_count(built.tree) <= MAX_WORDS, word_count(built.tree)


def test_a_document_whose_paragraphs_run_long_is_built_shorter() -> None:
    """Paragraphs are planned from an average length. Document 1229 of seed 7
    comes out at 9,164 words when first built; it is built again from a lower
    target and ends up just inside the bound."""
    words = word_count(build_mixed_long(document_rng(7, CATEGORY, 1229), 1229).tree)
    assert 8000 <= words <= MAX_WORDS


def test_the_word_bound_is_kept_by_building_again(monkeypatch: pytest.MonkeyPatch) -> None:
    """With the bound lowered below the longest bucket, its documents are built
    again until they fit just inside; a bound below the shortest possible
    body is refused rather than broken."""
    monkeypatch.setattr(mixed_long, "MAX_WORDS", 6000)
    for index in (4, 9, 14):
        words = word_count(build_mixed_long(document_rng(SEED, CATEGORY, index), index).tree)
        assert 5000 <= words <= 6000
    monkeypatch.setattr(mixed_long, "MAX_WORDS", MIN_WORDS - 1)
    with pytest.raises(RuntimeError, match="stays longer"):
        build_mixed_long(document_rng(SEED, CATEGORY, 0), 0)


def test_the_category_covers_the_range_of_lengths() -> None:
    """About 8 to 20 pages: the corpus itself has documents near both ends,
    and the population spreads evenly in between."""
    words = sorted(word_count(built.tree) for built in corpus())
    assert words[0] < 4000
    assert words[-1] > 8000
    assert sum(count < 4500 for count in words) >= 4
    assert sum(count > 7300 for count in words) >= 4
    spread = sorted(word_count(built.tree) for built in population())
    quartiles = [spread[len(spread) * k // 4] for k in (1, 2, 3)]
    assert 4300 <= quartiles[0] <= 5000
    assert 5500 <= quartiles[1] <= 6500
    assert 6800 <= quartiles[2] <= 7600


def test_every_document_has_a_title_and_at_least_three_heading_levels() -> None:
    """One level-1 heading opens the document; below it the levels go from 2
    down to the document's deepest without a gap, and no heading is more than
    one level below the heading before it."""
    deepest: Counter[int] = Counter()
    for built in every_document():
        levels = [block.level for block in headings(built.tree)]
        first = built.tree.blocks[0]
        assert isinstance(first, Heading)
        assert first.level == 1
        assert levels.count(1) == 1
        assert set(levels) == set(range(1, max(levels) + 1))
        assert max(levels) >= 3
        assert all(b <= a + 1 for a, b in itertools.pairwise(levels))
        deepest[max(levels)] += 1
    assert set(deepest) == {3, 4, 5}


def test_every_document_has_running_text() -> None:
    """Paragraphs carry most of the words, in every chapter."""
    for built in every_document():
        tree = built.tree
        paragraphs = [block for block in tree.blocks if isinstance(block, Paragraph)]
        paragraph_words = sum(len(inline_text(p.inlines).split()) for p in paragraphs)
        assert len(paragraphs) >= 30
        assert paragraph_words >= 0.45 * word_count(tree)
        chapters = [i for i, b in enumerate(tree.blocks) if isinstance(b, Heading) and b.level == 2]
        for start, stop in itertools.pairwise([*chapters, len(tree.blocks)]):
            assert any(isinstance(block, Paragraph) for block in tree.blocks[start:stop])


def test_every_document_has_two_lists_and_one_of_them_nested() -> None:
    for built in every_document():
        lists = body_lists(built.tree)
        assert MIN_LISTS <= len(lists) <= MAX_LISTS
        assert max(list_depth(block) for block in lists) >= 2


def test_every_document_has_two_tables_that_keep_the_table_rules() -> None:
    for built in every_document():
        tables = body_tables(built.tree)
        assert MIN_TABLES <= len(tables) <= MAX_TABLES
        for table in tables:
            assert table_problems(table) == [], table_problems(table)


def test_every_document_has_three_footnotes_and_a_page_region() -> None:
    for built in every_document():
        assert MIN_FOOTNOTES <= len(built.tree.footnotes) <= MAX_FOOTNOTES
        assert built.tree.regions


def test_counts_vary_across_the_category() -> None:
    tables = Counter(len(body_tables(built.tree)) for built in population())
    lists = Counter(len(body_lists(built.tree)) for built in population())
    notes = [len(built.tree.footnotes) for built in population()]
    depths = Counter(max(list_depth(b) for b in body_lists(built.tree)) for built in population())
    assert set(tables) == set(range(MIN_TABLES, MAX_TABLES + 1)), tables
    assert set(lists) == set(range(MIN_LISTS, MAX_LISTS + 1)), lists
    assert min(notes) <= 5
    assert max(notes) == MAX_FOOTNOTES
    assert 8 <= median(notes) <= 20
    assert set(depths) == {2, 3, 4, 5}, depths


def test_most_documents_have_a_table_with_merged_cells() -> None:
    merged = [any(map(has_merged_cells, body_tables(b.tree))) for b in population()]
    assert MERGED_SHARE - 0.08 <= share(sum(merged)) <= MERGED_SHARE + 0.08
    in_corpus = {any(map(has_merged_cells, body_tables(b.tree))) for b in corpus()}
    assert in_corpus == {True, False}


# --------------------------------------------------------------------------
# Stated shares: title style, page slots, running titles, languages
# --------------------------------------------------------------------------


def test_a_stated_share_uses_the_title_style() -> None:
    styled = [built.tree.render.title_style for built in population()]
    assert TITLE_STYLE_SHARE - 0.1 <= share(sum(styled)) <= TITLE_STYLE_SHARE + 0.1
    assert {built.tree.render.title_style for built in corpus()} == {True, False}


def test_a_stated_share_uses_first_page_and_even_page_variants() -> None:
    slots = Counter(slots_used(built.tree) for built in population())
    weights = dict(REGION_SLOTS)
    total = sum(weights.values())
    for count in (1, 2, 3):
        expected = weights.get(count, 0) / total
        assert expected - 0.1 <= share(slots[count]) <= expected + 0.1, slots
    assert {slots_used(built.tree) for built in corpus()} == {1, 2, 3}


def test_a_stated_share_of_headers_repeats_the_title() -> None:
    with_header = [b for b in population() if any(r.kind == "header" for r in b.tree.regions)]
    running = [built for built in with_header if has_running_title(built.tree)]
    observed = share(len(running), len(with_header))
    assert RUNNING_TITLE_SHARE - 0.12 <= observed <= RUNNING_TITLE_SHARE + 0.12
    assert any(has_running_title(built.tree) for built in corpus())


def test_headers_footers_or_both() -> None:
    def variant(tree: DocTree) -> str:
        kinds = {region.kind for region in tree.regions}
        return "both" if len(kinds) == 2 else next(iter(kinds))

    variants = Counter(variant(built.tree) for built in population())
    assert 0.2 <= share(variants["header"]) <= 0.4
    assert 0.15 <= share(variants["footer"]) <= 0.35
    assert 0.35 <= share(variants["both"]) <= 0.55
    assert {variant(built.tree) for built in corpus()} == {"header", "footer", "both"}


def test_language_shares() -> None:
    languages = Counter(language_of(built) for built in population())
    assert 0.3 <= share(languages["de"]) <= 0.52
    assert 0.3 <= share(languages["en"]) <= 0.52
    assert 0.1 <= share(languages["mixed"]) <= 0.3
    assert {language_of(built) for built in corpus()} == {"de", "en", "mixed"}


def test_every_genre_occurs() -> None:
    assert {plan.genre for plan in plans()[:CORPUS]} == set(GENRES)


# --------------------------------------------------------------------------
# Where the parts stand
# --------------------------------------------------------------------------


def test_every_block_type_directly_follows_every_other() -> None:
    """The transition matrix of the corpus: a heading before a table, a table
    before a list, a list before a heading, and every other pair of types."""
    for seed in (SEED, *OTHER_SEEDS):
        matrix = transitions([built.tree for built in documents(seed, CORPUS)])
        missing = [
            (before, after)
            for before in KINDS
            for after in KINDS
            if before != after and matrix[before, after] == 0
        ]
        assert missing == [], (seed, sorted(matrix.items()))


def test_two_lists_or_two_tables_never_touch() -> None:
    """Two bulleted lists in a row would show as one list; two tables in a row
    would need a separator the tree does not hold."""
    matrix = transitions([built.tree for built in every_document()])
    assert matrix["list", "list"] == 0
    assert matrix["table", "table"] == 0


def test_tables_and_lists_stand_inside_sections() -> None:
    """Never in front of the first chapter, never all after the last heading,
    and spread over the whole length of the documents."""
    positions: list[float] = []
    for built in every_document():
        blocks = built.tree.blocks
        first_chapter = next(
            i for i, b in enumerate(blocks) if isinstance(b, Heading) and b.level == 2
        )
        last_heading = max(i for i, b in enumerate(blocks) if isinstance(b, Heading))
        groups = [i for i, b in enumerate(blocks) if isinstance(b, ListBlock | Table)]
        assert min(groups) > first_chapter
        assert min(groups) < last_heading
        positions += group_positions(built.tree)
    assert 0.4 <= mean(positions) <= 0.6
    quarters = Counter(min(3, int(position * 4)) for position in positions)
    for quarter in range(4):
        assert 0.17 <= share(quarters[quarter], len(positions)) <= 0.33, quarters


def test_groups_stand_at_the_start_in_the_middle_and_at_the_end_of_sections() -> None:
    contexts = Counter(context for b in population() for context in group_contexts(b.tree))
    total = sum(contexts.values())
    assert 0.15 <= share(contexts["start"], total) <= 0.4, contexts
    assert 0.25 <= share(contexts["middle"], total) <= 0.6, contexts
    assert 0.15 <= share(contexts["end"], total) <= 0.4, contexts


def test_a_list_and_a_table_follow_each_other_in_about_half_the_documents() -> None:
    def paired(tree: DocTree) -> bool:
        matrix = transitions([tree])
        return matrix["list", "table"] + matrix["table", "list"] > 0

    assert 0.4 <= share(sum(paired(built.tree) for built in population())) <= 0.6


def test_lists_are_often_announced_by_a_lead_in() -> None:
    """Of the lists that follow a paragraph, many follow a lead-in ending in a colon."""
    announced: Counter[bool] = Counter()
    for built in population():
        for before, after in itertools.pairwise(built.tree.blocks):
            if isinstance(before, Paragraph) and isinstance(after, ListBlock):
                announced[inline_text(before.inlines).endswith(":")] += 1
    assert 0.35 <= share(announced[True], announced.total()) <= 0.85, announced


# --------------------------------------------------------------------------
# Footnotes
# --------------------------------------------------------------------------


def test_references_sit_in_paragraphs_list_items_and_table_cells() -> None:
    places = Counter(where for b in corpus() for where, _ in reference_places(b.tree))
    assert {"paragraph", "item", "cell"} <= set(places), places
    population_places = Counter(
        where for b in population() for where, _ in reference_places(b.tree)
    )
    total = population_places.total()
    assert share(population_places["paragraph"], total) >= 0.6
    assert 0.04 <= share(population_places["item"], total) <= 0.2
    with_cells = [any(w == "cell" for w, _ in reference_places(b.tree)) for b in population()]
    assert CELL_NOTE_SHARE - 0.12 <= share(sum(with_cells)) <= CELL_NOTE_SHARE + 0.12


def test_references_in_cells_end_the_text_of_their_cell() -> None:
    checked = 0
    for built in population():
        for table in body_tables(built.tree):
            for row in table.rows:
                for cell in row.cells:
                    runs = list(iter_inline_runs(cell_blocks(cell)))
                    refs = [
                        i for run in runs for i in iter_inlines(run) if isinstance(i, FootnoteRef)
                    ]
                    if not refs:
                        continue
                    checked += 1
                    assert len(refs) == 1
                    assert cell.inlines is not None
                    assert cell.inlines[-1] == refs[0]
                    text = inline_text(cell.inlines)
                    assert not text[-1].isspace()
                    assert not is_emoji_code_point(text[-1])
    assert checked >= 50


def test_footnotes_are_numbered_in_reading_order() -> None:
    for built in every_document():
        order = [identifier for _, identifier in reference_places(built.tree)]
        assert order == [footnote_id(n) for n in range(1, len(order) + 1)]
        assert [note.id for note in built.tree.footnotes] == order


def test_no_two_notes_of_a_document_say_the_same() -> None:
    for built in population():
        texts = [note_text(note) for note in built.tree.footnotes]
        assert len(set(texts)) == len(texts)


def test_notes_are_written_in_the_document_language() -> None:
    """In a document whose body has one language, every note has it too."""
    checked = 0
    for built in population():
        languages = body_languages(built.tree)
        if len(languages) != 1:
            continue
        checked += 1
        for note in built.tree.footnotes:
            assert detect_language(note_text(note)) in (None, *languages), note_text(note)
    assert checked >= 0.6 * POPULATION


# --------------------------------------------------------------------------
# Regions
# --------------------------------------------------------------------------


def test_region_texts_differ_from_the_body_except_a_running_title() -> None:
    for built in population():
        tree = built.tree
        body = {inline_text(run) for run in iter_inline_runs(tree.blocks)}
        shared = set(region_texts(tree)) & body
        if has_running_title(tree):
            assert shared == {title_text(tree)}
        else:
            assert shared == set()
        assert len(set(region_texts(tree))) == len(region_texts(tree))


def test_title_and_regions_name_one_organisation() -> None:
    checked = 0
    for built in population():
        tree = built.tree
        in_regions = {org for org in ORGANISATIONS for text in region_texts(tree) if org in text}
        in_title = {org for org in ORGANISATIONS if org in title_text(tree)}
        assert len(in_regions) <= 1, in_regions
        if in_regions and in_title:
            assert in_regions == in_title
            checked += 1
    assert checked >= 5


def test_regions_are_written_in_the_language_of_the_title() -> None:
    """The title shares the language the body opens in; mixed documents included."""
    checked = 0
    for built in population():
        found = {detect_language(text) for text in region_texts(built.tree)} - {None}
        assert found <= {opening_language(built.tree)}, found
        checked += bool(found)
    assert checked >= 50


# --------------------------------------------------------------------------
# Text
# --------------------------------------------------------------------------


def test_all_text_is_clean() -> None:
    for built in every_document():
        for text in all_texts(built.tree):
            assert text_problems(text) == [], text
            assert text == text.strip(), text
            assert "  " not in text, text


def test_plain_documents_are_plain_throughout() -> None:
    """A document typed on a plain keyboard is plain in its tables, lists,
    footnotes and regions too."""
    plain = 0
    for built, plan in zip(population(), plans(), strict=True):
        if not plan.style.plain_typography:
            continue
        plain += 1
        for text in all_texts(built.tree):
            assert text == plain_typography(text), text
    assert 0.1 <= share(plain) <= 0.3


def test_no_two_headings_share_text_and_level() -> None:
    for built in population():
        seen = [(block.level, inline_text(block.inlines)) for block in headings(built.tree)]
        assert len(set(seen)) == len(seen)


def test_list_items_never_start_like_a_marker() -> None:
    for built in population():
        for block in body_lists(built.tree):
            for run in _item_runs(block):
                assert not starts_like_marker(inline_text(run)), inline_text(run)


# --------------------------------------------------------------------------
# The building blocks
# --------------------------------------------------------------------------


@pytest.mark.parametrize("language", ["de", "en"])
def test_joined_paragraph_records_its_inner_sentence_ends(language: Language) -> None:
    style = plan_outline_style(Rng(3))
    for seed in range(30):
        said = document_sentences(Rng(seed), style)
        passage = joined_paragraph(Rng(seed), language, style, parts=3, sentences=said)
        text = inline_text(passage.paragraph.inlines)
        assert text == text.strip()
        assert "  " not in text
        assert len(passage.sentence_ends) <= 2
        for end in passage.sentence_ends:
            assert text[end - 1] in ".!?…)\"'“”‘’«»"
            assert text[end] == " "
    with pytest.raises(ValueError, match="at least one part"):
        joined_paragraph(Rng(1), language, style, parts=0)


@pytest.mark.parametrize("language", ["de", "en"])
def test_no_two_sentences_of_a_joined_paragraph_open_alike(language: Language) -> None:
    """As within one outline paragraph, a template never comes back within a
    joined paragraph with only its slots changed ("Events must be registered
    at least 4 weeks in advance. [...] Events must be registered at least
    four weeks in advance."). A fresh sentence supply remembers exactly the
    paragraph's sentences."""
    for genre in GENRES:
        style = plan_outline_style(Rng.from_labels("style", genre), genre)
        for seed in range(40):
            said = document_sentences(Rng(seed), style)
            joined_paragraph(Rng(seed), language, style, parts=4, sentences=said, chapter=1)
            openings = [tuple(text.split()[:3]) for text in said.recent]
            assert len(set(openings)) == len(openings), said.recent


def _table(*rows: Sequence[str]) -> Table:
    return Table(
        type="table",
        rows=tuple(
            TableRow(cells=tuple(TableCell(inlines=make_inlines([value])) for value in row))
            for row in rows
        ),
    )


def test_add_cell_footnotes_ends_cells_spreads_over_tables_and_keeps_the_text() -> None:
    first = _table(("Preis", "Menge"), ("12,50 €", "3 Stück"))
    second = _table(("Name", "Role 👍"), ("Ada", "Lead"))
    blocks: tuple[Block, ...] = (heading(1, "Bericht"), first, para("Text."), second)
    for seed in range(20):
        new, notes = add_cell_footnotes(
            Rng(seed),
            blocks,
            count=2,
            languages={1: "de", 3: "en"},
            fallback="de",
            start=5,
        )
        assert [note.id for note in notes] == [footnote_id(5), footnote_id(6)]
        assert [inline_text(run) for run in iter_inline_runs(new)] == [
            inline_text(run) for run in iter_inline_runs(blocks)
        ]
        refs = [(where, i) for where, i in reference_places(_tree(new, notes))]
        assert sorted(where for where, _ in refs) == ["cell", "cell"]
        tables_with_refs = {
            index
            for index, block in enumerate(new)
            if isinstance(block, Table)
            and any(
                isinstance(i, FootnoteRef)
                for run in iter_inline_runs([block])
                for i in iter_inlines(run)
            )
        }
        assert tables_with_refs == {1, 3}
        second_table = new[3]
        assert isinstance(second_table, Table)
        role = second_table.rows[0].cells[1]
        assert role.inlines is not None
        assert not any(isinstance(i, FootnoteRef) for i in role.inlines)


def _tree(blocks: Sequence[Block], notes: Sequence[Footnote]) -> DocTree:
    return DocTree(schema_version="1", blocks=tuple(blocks), footnotes=tuple(notes))


def test_add_cell_footnotes_writes_notes_in_the_language_of_their_table() -> None:
    blocks: tuple[Block, ...] = (_table(("Preis", "Menge"), ("12,50 €", "drei")),)
    for language in ("de", "en"):
        for seed in range(15):
            _, notes = add_cell_footnotes(
                Rng(seed), blocks, count=1, languages={0: language}, fallback="de"
            )
            assert detect_language(note_text(notes[0])) in (None, language)


def test_add_cell_footnotes_refuses_what_it_cannot_do() -> None:
    blocks: tuple[Block, ...] = (para("Kein Tisch."), _table(("A 👍", "B"), ("C", "D 🎉")))
    assert len(cell_anchors(blocks)) == 2
    with pytest.raises(ValueError, match="no table cell left"):
        add_cell_footnotes(Rng(1), blocks, count=3, languages={}, fallback="de")
    with pytest.raises(ValueError, match="count"):
        add_cell_footnotes(Rng(1), blocks, count=-1, languages={}, fallback="de")
    assert add_cell_footnotes(Rng(1), blocks, count=0, languages={}, fallback="de") == (
        blocks,
        (),
    )


def test_add_cell_footnotes_never_repeats_a_note_it_is_told_to_avoid() -> None:
    """Short notes come from a small pool, so a repeat would be likely without the check."""
    blocks: tuple[Block, ...] = (_table(("Preis", "Menge"), ("12,50 €", "drei")),)
    style = NoteStyle(kinds=(("short", 1),))
    for seed in range(20):
        avoid = tuple(
            build_footnote(Rng.from_labels("avoid", seed, k), f"x-{k}", "de", style=style)
            for k in range(3)
        )
        _, notes = add_cell_footnotes(
            Rng(seed), blocks, count=2, languages={}, fallback="de", style=style, avoid=avoid
        )
        added = [note_text(note) for note in notes]
        assert len(set(added)) == len(added)
        assert not set(added) & {note_text(note) for note in avoid}


def test_number_footnotes_renames_in_reading_order() -> None:
    blocks: tuple[Block, ...] = (
        para("Erst", fn_ref("b"), " dann", fn_ref("a"), "."),
        _table(("Wert",), ("12",)),
        para(strong("Fett", fn_ref("c")), "."),
    )
    notes = tuple(
        Footnote(type="footnote", id=name, blocks=(para(f"Note {name}."),)) for name in "abc"
    )
    renamed, ordered = number_footnotes(blocks, notes)
    assert reference_places(_tree(renamed, ordered)) == [
        ("paragraph", "fn-1"),
        ("paragraph", "fn-2"),
        ("paragraph", "fn-3"),
    ]
    assert [note_text(note) for note in ordered] == ["Note b.", "Note a.", "Note c."]
    assert renamed[1] is blocks[1]
    with pytest.raises(ValueError, match="referenced"):
        number_footnotes(blocks[:1], notes)


def test_rewrite_block_types_plainly_and_renames_references() -> None:
    table = Table(
        type="table",
        rows=(
            TableRow(
                cells=(
                    TableCell(inlines=make_inlines(["„Preis“ – 12\u00a0€", fn_ref("x")])),
                    TableCell(blocks=(para(em("Hinweis…")),)),
                )
            ),
        ),
    )
    rewritten = rewrite_block(table, plain=True, refs={"x": "fn-9"})
    assert isinstance(rewritten, Table)
    texts = [inline_text(run) for run in iter_inline_runs([rewritten])]
    assert texts == ['"Preis" - 12 €', "Hinweis..."]
    refs = [
        i.id
        for run in iter_inline_runs([rewritten])
        for i in iter_inlines(run)
        if isinstance(i, FootnoteRef)
    ]
    assert refs == ["fn-9"]
    assert rewrite_block(table) == table


def test_letterhead_for_takes_the_organisation_its_title_names() -> None:
    for language in ("de", "en"):
        organisations = NOTES_POOLS[language].organisations
        for seed, organisation in enumerate(organisations[:8]):
            head = letterhead_for(Rng(seed), language, f"Handbuch {organisation}")
            assert head.organisation == organisation
            assert head.sender.startswith(organisation)
            assert not any(org in head.sender for org in organisations if org != organisation)
        plain = letterhead_for(Rng(1), language, "Ein Titel ohne Namen")
        assert plain.organisation in organisations


def test_plan_groups_holds_exactly_the_planned_tables_and_lists() -> None:
    for index, plan in enumerate(plans()[:60]):
        groups = plan_groups(Rng(index), plan)
        kinds = [group.kind for group in groups]
        assert sum("table" in kind for kind in kinds) == plan.tables
        assert sum("list" in kind for kind in kinds) == plan.lists
        assert sum("-" in kind for kind in kinds) == plan.pairs
        nested = [group for group in groups if group.list_depth is not None]
        assert len(nested) == 1
        assert nested[0].list_depth == plan.nested_depth
        merged = [group for group in groups if group.table is not None and group.table.merged]
        assert bool(merged) >= plan.merged


#: Table kinds and list kinds whose settings do not belong in a genre: a café
#: price list, a community course programme, an office to-do table or a
#: packing list for a trade fair in a device manual, a school timetable
#: anywhere (ADR 0021 finding 2).
MISFITS: Final[dict[str, frozenset[str]]] = {
    "manual": frozenset(
        {"price-list", "events", "tasks", "timetable", "budget", "comparison"}
        | {"packing", "checklist", "agenda", "requirements"}
    ),
    "specification": frozenset({"events", "price-list", "packing"}),
    "rules": frozenset(
        {"price-list", "tasks", "comparison", "measurements", "budget"}
        | {"packing", "agenda", "requirements"}
    ),
    "handbook": frozenset({"price-list", "measurements", "comparison", "requirements"}),
}


def test_composed_parts_fit_the_genre() -> None:
    for genre, kinds in GENRE_TABLES.items():
        assert not {kind for kind, _ in kinds} & MISFITS[genre], genre
    for genre, kinds in GENRE_LISTS.items():
        assert not {kind for kind, _ in kinds} & MISFITS[genre], genre


def test_no_document_has_a_school_timetable() -> None:
    """A school timetable shows several subjects; a single word such as
    "Sport" may name a course as well."""
    subjects = {*WORDS["de"].timetable.subjects, *WORDS["en"].timetable.subjects}
    for built in population():
        for block in built.tree.blocks:
            if isinstance(block, Table):
                found = {inline_text(run) for run in iter_inline_runs([block])} & subjects
                assert len(found) < 2, found


def test_table_specs_fit_the_genre_and_merge_where_asked() -> None:
    others = 0
    for genre in GENRES:
        for seed in range(40):
            specs = table_specs(Rng(seed), genre, 5, merged=seed % 5)
            assert specs[seed % 5].merged
            assert all(GENRE_MERGES[spec.genre] for spec in specs if spec.merged)
            assert not any(spec.school for spec in specs)
            used: set[str] = set()
            for position, spec in enumerate(specs):
                fitting = {
                    kind
                    for kind, _ in GENRE_TABLES[genre]
                    if position != seed % 5 or GENRE_MERGES[kind]
                }
                assert spec.genre in fitting
                if spec.genre in used:
                    assert fitting <= used, "a kind repeats only once every fitting kind is used"
                used.add(spec.genre)
            others += sum(spec.merged for spec in specs) - 1
            plain = table_specs(Rng(seed), genre, 5, merged=None)
            assert not any(spec.merged for spec in plain)
    assert 0.08 <= others / (len(GENRES) * 40 * 4) <= 0.25


@pytest.mark.parametrize("kind", ["list-table", "table-list"])
def test_a_pair_holds_a_list_and_a_table_directly_after_one_another(kind: str) -> None:
    style = TextStyle()
    for seed in range(20):
        group = GroupSpec(
            kind="list-table" if kind == "list-table" else "table-list",
            place="lead",
            table=TableSpec("contacts", merged=seed % 2 == 0),
            list_kind="checklist",
            list_depth=2,
            max_depth=2,
        )
        blocks = group_blocks(
            Rng(seed), "de", group, style=style, sentences=SentenceDeck(Rng(seed), "de")
        )
        kinds = [kind_of(block) for block in blocks]
        expected = ["list", "table"] if kind == "list-table" else ["table", "list"]
        assert kinds[:2] == expected
        assert set(kinds[2:]) <= {"paragraph"}


def test_a_group_in_the_middle_is_often_announced() -> None:
    announced = 0
    for seed in range(60):
        group = GroupSpec(kind="list", place="middle", list_kind="procedure", max_depth=3)
        blocks = group_blocks(
            Rng(seed), "en", group, style=TextStyle(), sentences=SentenceDeck(Rng(seed), "en")
        )
        if isinstance(blocks[0], Paragraph):
            announced += 1
            assert inline_text(blocks[0].inlines).endswith(":")
        lead = GroupSpec(kind="list", place="lead", list_kind="procedure", max_depth=3)
        assert isinstance(
            group_blocks(
                Rng(seed), "en", lead, style=TextStyle(), sentences=SentenceDeck(Rng(seed), "en")
            )[0],
            ListBlock,
        )
    assert 20 <= announced <= 50


def test_text_nodes_are_merged() -> None:
    """Adjacent text in a run is one node: equal content always gives an equal tree."""
    for built in corpus():
        for run in iter_inline_runs(built.tree.blocks):
            assert not any(
                isinstance(a, Text) and isinstance(b, Text) for a, b in itertools.pairwise(run)
            )
