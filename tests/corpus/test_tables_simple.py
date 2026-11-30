"""Tests for the ``tables-simple`` category: documents whose point is their tables, no merges.

Everything is measured on the finished trees, from the streams the generator
uses (``document_rng``): seed 2026 is the corpus, two other seeds stand for any
seed, and 200 documents give the distributions.
"""

from __future__ import annotations

import itertools
import json
import os
import statistics
import subprocess
import sys
from collections import Counter
from collections.abc import Iterator, Sequence
from functools import cache
from typing import Final

import pytest

from docularity.corpus.categories.base import BuiltDocument, document_tags, word_count
from docularity.corpus.categories.table_blocks import plan_table_document, table_problems
from docularity.corpus.categories.tables_simple import build_tables_simple
from docularity.corpus.content import detect_language
from docularity.corpus.content.stress import NBSP, text_problems
from docularity.corpus.generator import document_rng
from docularity.corpus.producers import PythonDocxProducer
from docularity.corpus.tree import (
    Block,
    DocTree,
    Emphasis,
    Heading,
    Link,
    Paragraph,
    Strong,
    Table,
    cell_blocks,
    inline_text,
    iter_inline_runs,
    iter_inlines,
)
from docularity.rng import Rng
from support.docx_text import assert_matches_tree, read_package

CATEGORY: Final = "tables-simple"
CORPUS_SEED: Final = 2026
OTHER_SEEDS: Final = (7, 4242)
DOCUMENTS: Final = 25
POPULATION: Final = 200


@cache
def documents(seed: int, count: int) -> tuple[BuiltDocument, ...]:
    return tuple(
        build_tables_simple(document_rng(seed, CATEGORY, index), index) for index in range(count)
    )


def population() -> tuple[BuiltDocument, ...]:
    return documents(CORPUS_SEED, POPULATION)


def tables(tree: DocTree) -> list[Table]:
    return [block for block in tree.blocks if isinstance(block, Table)]


def all_tables() -> list[Table]:
    return [table for built in population() for table in tables(built.tree)]


def share(hits: int, total: int) -> float:
    return hits / total


def header_rows(table: Table) -> int:
    grid = table.grid()
    count = 0
    for row in range(grid.n_rows):
        covering = [p.cell for p in grid.cells if p.row <= row < p.row + p.cell.rowspan]
        if not all(cell.is_header for cell in covering):
            break
        count += 1
    return count


def has_own_heading(blocks: Sequence[Block], index: int) -> bool:
    """The table at ``index`` follows a level-2 heading, perhaps with one paragraph between."""
    before = blocks[max(0, index - 2) : index]
    if before and isinstance(before[-1], Paragraph):
        before = before[:-1]
    return bool(before) and isinstance(before[-1], Heading) and before[-1].level == 2


def cell_runs(table: Table) -> Iterator[str]:
    for row in table.rows:
        for cell in row.cells:
            for run in iter_inline_runs(cell_blocks(cell)):
                yield inline_text(run)


# --------------------------------------------------------------------------
# Determinism
# --------------------------------------------------------------------------


def test_same_stream_same_document() -> None:
    first = build_tables_simple(Rng.from_labels("x", 1), 3)
    again = build_tables_simple(Rng.from_labels("x", 1), 3)
    assert first == again


def test_documents_differ() -> None:
    trees = [built.tree.model_dump_json() for built in population()]
    assert len(set(trees)) == len(trees)


_SUBPROCESS: Final = """
import json, sys
from docularity.corpus.categories.tables_simple import build_tables_simple
from docularity.corpus.generator import document_rng
seed, count = int(sys.argv[1]), int(sys.argv[2])
trees = [
    build_tables_simple(document_rng(seed, "tables-simple", i), i).tree.model_dump(mode="json")
    for i in range(count)
]
print(json.dumps(trees, sort_keys=True))
"""


def test_documents_are_identical_under_other_hash_seeds() -> None:
    expected = [built.tree.model_dump(mode="json") for built in documents(CORPUS_SEED, DOCUMENTS)]
    for hash_seed in ("0", "1", "4242"):
        completed = subprocess.run(
            [sys.executable, "-c", _SUBPROCESS, str(CORPUS_SEED), str(DOCUMENTS)],
            capture_output=True,
            text=True,
            env=dict(os.environ, PYTHONHASHSEED=hash_seed),
            check=True,
            timeout=300,
        )
        assert json.loads(completed.stdout) == expected


# --------------------------------------------------------------------------
# Validity and rendering
# --------------------------------------------------------------------------


@pytest.mark.parametrize("seed", [CORPUS_SEED, *OTHER_SEEDS])
def test_documents_are_valid_and_render_faithfully(seed: int) -> None:
    producer = PythonDocxProducer()
    for built in documents(seed, DOCUMENTS):
        tree = built.tree
        assert DocTree.model_validate(tree.model_dump(mode="json")) == tree
        assert_matches_tree(tree, read_package(producer.render(tree)))


@pytest.mark.parametrize("seed", [CORPUS_SEED, *OTHER_SEEDS])
def test_every_document_has_tables_and_none_merges_a_cell(seed: int) -> None:
    for built in documents(seed, DOCUMENTS):
        found = tables(built.tree)
        assert found
        for table in found:
            assert all(p.cell.rowspan == p.cell.colspan == 1 for p in table.grid().cells)
            assert table_problems(table) == []
        assert "feature:tables" in built.tags
        assert "feature:merged-cells" not in built.tags


def test_no_table_in_the_population_merges_a_cell() -> None:
    for table in all_tables():
        assert all(p.cell.rowspan == p.cell.colspan == 1 for p in table.grid().cells)
        assert table_problems(table) == []


def test_tags_are_exactly_what_the_tree_backs() -> None:
    for built in population():
        assert built.tags == document_tags(built.tree)


def test_text_is_clean() -> None:
    for built in population():
        for run in iter_inline_runs(built.tree.blocks):
            text = inline_text(run)
            assert text_problems(text) == [], text
            assert text == text.strip(), repr(text)
            assert "  " not in text, repr(text)


# --------------------------------------------------------------------------
# Distributions over 200 documents
# --------------------------------------------------------------------------


def test_language_shares_and_plans() -> None:
    tags = Counter(tag for built in population() for tag in built.tags if tag.startswith("lang:"))
    assert 0.3 < share(tags["lang:de"], POPULATION) < 0.52
    assert 0.3 < share(tags["lang:en"], POPULATION) < 0.52
    assert 0.1 < share(tags["lang:mixed"], POPULATION) < 0.28
    for index, built in enumerate(population()):
        plan = plan_table_document(document_rng(CORPUS_SEED, CATEGORY, index).derive("plan"))
        assert f"lang:{plan.language}" in built.tags


def test_cells_never_read_as_another_language_than_the_document() -> None:
    for built in population():
        (tag,) = [tag for tag in built.tags if tag.startswith("lang:")]
        if tag == "lang:mixed":
            continue
        for table in tables(built.tree):
            for text in cell_runs(table):
                assert detect_language(text) in (None, tag[5:]), text


def test_lengths() -> None:
    tags = Counter(tag for built in population() for tag in built.tags if tag.startswith("length:"))
    assert 0.6 < share(tags["length:short"], POPULATION) < 0.92
    assert 0.06 < share(tags["length:medium"], POPULATION) < 0.3
    assert 0.02 < share(tags["length:long"], POPULATION) < 0.12
    counts = [word_count(built.tree) for built in population()]
    assert min(counts) >= 20
    assert max(counts) <= 8000


def test_tables_per_document() -> None:
    counts = Counter(len(tables(built.tree)) for built in population())
    assert set(counts) == {1, 2, 3, 4}
    assert 0.25 < share(counts[1], POPULATION) < 0.48
    assert 0.18 < share(counts[2], POPULATION) < 0.42
    assert 0.08 < share(counts[3], POPULATION) < 0.3
    assert 0.06 < share(counts[4], POPULATION) < 0.25


def test_table_sizes() -> None:
    shapes = [(t.grid().n_rows, t.grid().n_cols) for t in all_tables()]
    rows = [r for r, _ in shapes]
    cols = [c for _, c in shapes]
    assert min(rows) == 2
    assert max(rows) >= 25
    assert max(rows) <= 30
    assert min(cols) == 2
    assert max(cols) >= 7
    assert max(cols) <= 8
    assert statistics.median(rows) <= 10
    assert 3 <= statistics.median(cols) <= 5
    assert share(sum(1 for r, c in shapes if r <= 10 and c <= 5), len(shapes)) > 0.5


def test_header_rows_and_header_columns() -> None:
    found = all_tables()
    with_header = [t for t in found if header_rows(t) >= 1]
    row_headers = [
        t
        for t in found
        if any(p.col == 0 and p.row >= header_rows(t) and p.cell.is_header for p in t.grid().cells)
    ]
    assert 0.7 < share(len(with_header), len(found)) < 0.95
    assert 0.15 < share(len(row_headers), len(found)) < 0.5
    assert any(header_rows(t) == 0 and t in row_headers for t in found)


def test_cells_in_blocks_form_are_a_minority() -> None:
    found = all_tables()
    cells = [cell for t in found for row in t.rows for cell in row.cells]
    in_blocks = [cell for cell in cells if cell.blocks is not None]
    tables_with = [t for t in found if any(c.blocks for row in t.rows for c in row.cells)]
    assert 0.03 < share(len(tables_with), len(found)) < 0.25
    assert share(len(in_blocks), len(cells)) < 0.05
    assert any(isinstance(b, Paragraph) for c in in_blocks for b in c.blocks or ())
    assert any(not isinstance(b, Paragraph) for c in in_blocks for b in c.blocks or ())


def test_cells_carry_formatting_links_and_unicode_stress() -> None:
    found = all_tables()
    inlines = [
        inline
        for t in found
        for row in t.rows
        for cell in row.cells
        for run in iter_inline_runs(cell_blocks(cell))
        for inline in iter_inlines(run)
    ]
    assert any(isinstance(inline, Strong) for inline in inlines)
    assert any(isinstance(inline, Emphasis) for inline in inlines)
    assert any(isinstance(inline, Link) for inline in inlines)
    text = "".join(text for t in found for text in cell_runs(t))
    for char in (NBSP, "–", "„", "ü", "ß", "€", "£"):
        assert char in text, repr(char)
    empty = sum(
        1 for t in found for row in t.rows for c in row.cells if not c.inlines and not c.blocks
    )
    assert empty > 0


def test_document_structure() -> None:
    adjacent = headed = multi = 0
    for built in population():
        blocks = built.tree.blocks
        first = blocks[0]
        assert isinstance(first, Heading)
        assert first.level == 1
        assert sum(isinstance(b, Heading) and b.level == 1 for b in blocks) == 1
        assert any(isinstance(b, Paragraph) for b in blocks)
        texts = [(b.level, inline_text(b.inlines)) for b in blocks if isinstance(b, Heading)]
        assert len(set(texts)) == len(texts), texts
        if len(tables(built.tree)) >= 2:
            multi += 1
            adjacent += any(
                isinstance(a, Table) and isinstance(b, Table) for a, b in itertools.pairwise(blocks)
            )
        headed += any(
            has_own_heading(blocks, i) for i, b in enumerate(blocks) if isinstance(b, Table)
        )
    assert 0.15 < share(adjacent, multi) < 0.45
    assert 0.35 < share(headed, POPULATION) < 0.65
    styled = sum(built.tree.render.title_style for built in population())
    assert 0.35 < share(styled, POPULATION) < 0.65


def test_the_corpus_documents_show_the_variety() -> None:
    corpus = documents(CORPUS_SEED, DOCUMENTS)
    found = [t for built in corpus for t in tables(built.tree)]
    shapes = {(t.grid().n_rows, t.grid().n_cols) for t in found}
    assert any(rows >= 15 for rows, _ in shapes)
    assert any(header_rows(t) == 0 for t in found)
    assert any(
        isinstance(a, Table) and isinstance(b, Table)
        for built in corpus
        for a, b in itertools.pairwise(built.tree.blocks)
    )
    assert {tag for built in corpus for tag in built.tags if tag.startswith("lang:")} == {
        "lang:de",
        "lang:en",
        "lang:mixed",
    }
