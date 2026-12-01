"""Tests for the ``tables-merged`` category: documents with tables that merge cells.

Every requirement is measured on the finished trees (``Table.grid()``), from
the streams the generator uses (``document_rng``): seed 2026 is the corpus, two
other seeds stand for any seed, and 200 documents give the distributions.
"""

from __future__ import annotations

import json
import os
import statistics
import subprocess
import sys
from collections import Counter
from collections.abc import Callable, Iterator
from functools import cache
from typing import Final

import pytest

from docularity.corpus.build import inlines as make_inlines
from docularity.corpus.categories.base import (
    BuiltDocument,
    covered_rows,
    document_tags,
    word_count,
)
from docularity.corpus.categories.table_blocks import table_problems
from docularity.corpus.categories.tables_merged import (
    COVERED_ROW_AT,
    COVERED_ROW_EVERY,
    build_tables_merged,
)
from docularity.corpus.content import detect_language
from docularity.corpus.content.stress import text_problems
from docularity.corpus.generator import document_rng
from docularity.corpus.producers import PythonDocxProducer
from docularity.corpus.tree import (
    DocTree,
    Heading,
    PlacedCell,
    Table,
    TableCell,
    TableRow,
    cell_blocks,
    inline_text,
    iter_inline_runs,
)
from docularity.rng import Rng
from support.docx_text import assert_matches_tree, read_package

CATEGORY: Final = "tables-merged"
CORPUS_SEED: Final = 2026
SEEDS: Final = (CORPUS_SEED, 7, 4242)
DOCUMENTS: Final = 25
POPULATION: Final = 200


@cache
def documents(seed: int, count: int) -> tuple[BuiltDocument, ...]:
    return tuple(
        build_tables_merged(document_rng(seed, CATEGORY, index), index) for index in range(count)
    )


def population() -> tuple[BuiltDocument, ...]:
    return documents(CORPUS_SEED, POPULATION)


def tables(tree: DocTree) -> list[Table]:
    return [block for block in tree.blocks if isinstance(block, Table)]


def share(hits: int, total: int) -> float:
    return hits / total


def has_text(cell: TableCell) -> bool:
    return any(inline_text(run).strip() for run in iter_inline_runs(cell_blocks(cell)))


def merged(table: Table) -> list[PlacedCell]:
    return [p for p in table.grid().cells if p.cell.rowspan > 1 or p.cell.colspan > 1]


def header_rows(table: Table) -> int:
    grid = table.grid()
    count = 0
    for row in range(grid.n_rows):
        covering = [p.cell for p in grid.cells if p.row <= row < p.row + p.cell.rowspan]
        if not all(cell.is_header for cell in covering):
            break
        count += 1
    return count


def cell_runs(table: Table) -> Iterator[str]:
    for row in table.rows:
        for cell in row.cells:
            for run in iter_inline_runs(cell_blocks(cell)):
                yield inline_text(run)


# --------------------------------------------------------------------------
# What a merged cell can be, measured on the grid
# --------------------------------------------------------------------------

type Probe = Callable[[Table, PlacedCell], bool]


def _bottom(table: Table, placed: PlacedCell) -> bool:
    return placed.row + placed.cell.rowspan == table.grid().n_rows


def _right(table: Table, placed: PlacedCell) -> bool:
    return placed.col + placed.cell.colspan == table.grid().n_cols


def _interior(table: Table, placed: PlacedCell) -> bool:
    return (
        placed.row > 0
        and placed.col > 0
        and not _bottom(table, placed)
        and not _right(table, placed)
    )


PROBES: Final[dict[str, Probe]] = {
    "column span": lambda t, p: p.cell.colspan > 1,
    "row span": lambda t, p: p.cell.rowspan > 1,
    "2 x 2 or larger": lambda t, p: p.cell.rowspan > 1 and p.cell.colspan > 1,
    "group header over columns": lambda t, p: p.row < header_rows(t) and p.cell.colspan > 1,
    "merged body cell": lambda t, p: p.row >= header_rows(t),
    "merged body cell spanning rows": lambda t, p: p.row >= header_rows(t) and p.cell.rowspan > 1,
    "merged body cell spanning columns": lambda t, p: (
        p.row >= header_rows(t) and p.cell.colspan > 1
    ),
    "full-width row": lambda t, p: p.cell.colspan == t.grid().n_cols,
    "empty merged cell": lambda t, p: not has_text(p.cell),
    "touching the top edge": lambda t, p: p.row == 0,
    "touching the bottom edge": _bottom,
    "touching the left edge": lambda t, p: p.col == 0,
    "touching the right edge": _right,
    "away from every edge": _interior,
}


def present(found: list[Table]) -> set[str]:
    return {
        name
        for name, probe in PROBES.items()
        if any(probe(table, placed) for table in found for placed in merged(table))
    }


# --------------------------------------------------------------------------
# Determinism
# --------------------------------------------------------------------------


def test_same_stream_same_document() -> None:
    first = build_tables_merged(Rng.from_labels("x", 1), 5)
    again = build_tables_merged(Rng.from_labels("x", 1), 5)
    assert first == again


def test_documents_differ() -> None:
    trees = [built.tree.model_dump_json() for built in population()]
    assert len(set(trees)) == len(trees)


_SUBPROCESS: Final = """
import json, sys
from docularity.corpus.categories.tables_merged import build_tables_merged
from docularity.corpus.generator import document_rng
seed, count = int(sys.argv[1]), int(sys.argv[2])
trees = [
    build_tables_merged(document_rng(seed, "tables-merged", i), i).tree.model_dump(mode="json")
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


@pytest.mark.parametrize("seed", SEEDS)
def test_documents_are_valid_and_render_faithfully(seed: int) -> None:
    producer = PythonDocxProducer()
    for built in documents(seed, DOCUMENTS):
        tree = built.tree
        assert DocTree.model_validate(tree.model_dump(mode="json")) == tree
        assert_matches_tree(tree, read_package(producer.render(tree)))


@pytest.mark.parametrize("seed", SEEDS)
def test_every_document_has_a_table_with_a_merged_cell(seed: int) -> None:
    for built in documents(seed, DOCUMENTS):
        assert any(merged(table) for table in tables(built.tree))
        assert {"feature:tables", "feature:merged-cells"} <= set(built.tags)


def test_every_table_keeps_the_rules() -> None:
    for built in population():
        for table in tables(built.tree):
            assert table_problems(table, covered_rows_allowed=True) == []
            assert table.grid().n_rows <= 30
            assert table.grid().n_cols <= 8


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
# The merged cells across the category
# --------------------------------------------------------------------------


@pytest.mark.parametrize("seed", SEEDS)
def test_the_category_shows_every_kind_of_merged_cell(seed: int) -> None:
    found = [table for built in documents(seed, DOCUMENTS) for table in tables(built.tree)]
    assert present(found) == set(PROBES)


@pytest.mark.parametrize("seed", SEEDS)
def test_tables_with_several_merged_cells_and_merged_next_to_plain(seed: int) -> None:
    corpus = documents(seed, DOCUMENTS)
    assert any(len(merged(t)) >= 3 for built in corpus for t in tables(built.tree))
    side_by_side = [
        built
        for built in corpus
        if any(merged(t) for t in tables(built.tree))
        and any(not merged(t) for t in tables(built.tree))
    ]
    assert len(side_by_side) >= 3


def empty_merge_problems(table: Table) -> list[str]:
    """Merged cells without text that are not left empty on purpose.

    A header that spans columns names a group of columns, and a row that
    spans the whole table names a category: both always show their text.
    Empty merged cells exist on purpose elsewhere: a header cell two rows
    high over a column without a label (the corner of a two-level header),
    an empty merge in the body, the value slots beside a break that covers a
    row.
    """
    grid = table.grid()
    problems: list[str] = []
    for placed in merged(table):
        if has_text(placed.cell):
            continue
        cell = placed.cell
        if cell.is_header and cell.colspan > 1:
            problems.append(f"empty group header at {placed.row},{placed.col}")
        if cell.colspan == grid.n_cols:
            problems.append(f"empty full-width row {placed.row}")
    return problems


def group_header_problems(table: Table) -> list[str]:
    """Group headers that do not stand over header cells.

    A header cell in the first row that spans columns, but not the whole
    width, labels a group of columns; the second row then holds, under
    exactly those columns, header cells with text (the group's column labels).
    """
    grid = table.grid()
    problems: list[str] = []
    for placed in grid.cells:
        cell = placed.cell
        if placed.row != 0 or not cell.is_header or not 1 < cell.colspan < grid.n_cols:
            continue
        columns = range(placed.col, placed.col + cell.colspan)
        below = [p for p in grid.cells if p.row == 1 and p.col in columns]
        if sum(p.cell.colspan for p in below) != cell.colspan:
            problems.append(f"group at column {placed.col} has no row of labels below it")
        elif not all(p.cell.is_header and has_text(p.cell) for p in below):
            problems.append(f"the labels under the group at column {placed.col} are no headers")
    return problems


def _cell(text: str = "", *, header: bool = False, rows: int = 1, cols: int = 1) -> TableCell:
    return TableCell(
        inlines=make_inlines([text]) if text else (),
        is_header=header,
        rowspan=rows,
        colspan=cols,
    )


def _table(*rows: tuple[TableCell, ...]) -> Table:
    return Table(type="table", rows=tuple(TableRow(cells=row) for row in rows))


def test_the_merge_checks_fire_on_broken_tables() -> None:
    """Both checks can fail (ADR 0021 finding 8): an empty group header, an
    empty full-width row, and labels under a group that are body cells."""
    empty_group = _table(
        (_cell("Ort", header=True, rows=2), _cell(header=True, cols=2)),
        (_cell("Mo", header=True), _cell("Di", header=True)),
        (_cell("Halle"), _cell("9"), _cell("10")),
    )
    assert empty_merge_problems(empty_group)
    empty_row = _table((_cell(cols=2),), (_cell("a"), _cell("b")))
    assert empty_merge_problems(empty_row)
    plain_labels = _table(
        (_cell("Ort", header=True, rows=2), _cell("Woche", header=True, cols=2)),
        (_cell("Mo"), _cell("Di")),
        (_cell("Halle"), _cell("9"), _cell("10")),
    )
    assert group_header_problems(plain_labels)
    sound = _table(
        (_cell(header=True, rows=2), _cell("Woche", header=True, cols=2)),
        (_cell("Mo", header=True), _cell("Di", header=True)),
        (_cell("Halle"), _cell("9"), _cell("10")),
    )
    assert empty_merge_problems(sound) == []
    assert group_header_problems(sound) == []


def test_merged_cells_hold_text_unless_left_empty_on_purpose() -> None:
    empty = 0
    for built in population():
        for table in tables(built.tree):
            assert empty_merge_problems(table) == [], table
            empty += sum(not has_text(placed.cell) for placed in merged(table))
    assert empty > 0, "empty merges and empty corners occur"


def test_group_headers_stand_over_their_column_labels() -> None:
    groups = 0
    for built in population():
        for table in tables(built.tree):
            assert group_header_problems(table) == [], table
            groups += any(
                p.row == 0 and p.cell.is_header and 1 < p.cell.colspan < table.grid().n_cols
                for p in table.grid().cells
            )
    assert groups > 10


def test_covered_rows_are_rare_and_hold_text() -> None:
    with_covered = [
        index
        for index, built in enumerate(population())
        if any(covered_rows(table) for table in tables(built.tree))
    ]
    assert with_covered == [
        index for index in range(POPULATION) if index % COVERED_ROW_EVERY == COVERED_ROW_AT
    ]
    for index in with_covered:
        for table in tables(population()[index].tree):
            for row in covered_rows(table):
                grid = table.grid()
                over = [p for p in grid.cells if p.row < row < p.row + p.cell.rowspan]
                assert sum(p.cell.colspan for p in over) == grid.n_cols
                assert any(has_text(p.cell) for p in over)


def test_covered_rows_are_tagged() -> None:
    for built in population():
        covered = any(covered_rows(table) for table in tables(built.tree))
        assert ("feature:covered-rows" in built.tags) == covered


# --------------------------------------------------------------------------
# Distributions over 200 documents
# --------------------------------------------------------------------------


def test_language_shares() -> None:
    tags = Counter(tag for built in population() for tag in built.tags if tag.startswith("lang:"))
    assert 0.3 < share(tags["lang:de"], POPULATION) < 0.52
    assert 0.3 < share(tags["lang:en"], POPULATION) < 0.52
    assert 0.1 < share(tags["lang:mixed"], POPULATION) < 0.28
    for built in population():
        (tag,) = [tag for tag in built.tags if tag.startswith("lang:")]
        if tag == "lang:mixed":
            continue
        for table in tables(built.tree):
            for text in cell_runs(table):
                assert detect_language(text) in (None, tag[5:]), text


def test_lengths_and_tables_per_document() -> None:
    tags = Counter(tag for built in population() for tag in built.tags if tag.startswith("length:"))
    assert 0.6 < share(tags["length:short"], POPULATION) < 0.92
    assert 0.06 < share(tags["length:medium"], POPULATION) < 0.3
    assert 0.02 < share(tags["length:long"], POPULATION) < 0.12
    counts = [word_count(built.tree) for built in population()]
    assert min(counts) >= 20
    assert max(counts) <= 8000
    per_document = Counter(len(tables(built.tree)) for built in population())
    assert set(per_document) == {1, 2, 3, 4}
    assert 0.25 < share(per_document[1], POPULATION) < 0.48


def test_table_sizes_and_shares() -> None:
    found = [table for built in population() for table in tables(built.tree)]
    shapes = [(t.grid().n_rows, t.grid().n_cols) for t in found]
    assert min(r for r, _ in shapes) <= 3
    assert max(r for r, _ in shapes) >= 25
    assert min(c for _, c in shapes) == 2
    assert max(c for _, c in shapes) >= 7
    assert statistics.median(r for r, _ in shapes) <= 12
    with_merges = [t for t in found if merged(t)]
    assert 0.6 < share(len(with_merges), len(found)) < 0.85
    two_level = [t for t in with_merges if header_rows(t) == 2]
    assert 0.1 < share(len(two_level), len(with_merges)) < 0.45
    blocks = [t for t in found if any(c.blocks for row in t.rows for c in row.cells)]
    assert 0.03 < share(len(blocks), len(found)) < 0.25


def test_document_structure() -> None:
    for built in population():
        blocks = built.tree.blocks
        assert isinstance(blocks[0], Heading)
        assert blocks[0].level == 1
        texts = [(b.level, inline_text(b.inlines)) for b in blocks if isinstance(b, Heading)]
        assert len(set(texts)) == len(texts), texts
