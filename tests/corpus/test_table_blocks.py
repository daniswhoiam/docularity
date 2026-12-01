"""Tests for the table building blocks: formats, vocabulary, one table, and the table rules."""

from __future__ import annotations

import dataclasses
import re
import string
from collections.abc import Iterator, Mapping, Sequence
from datetime import date
from functools import cache
from typing import Final

import pytest

from docularity.corpus.build import inlines as make_inlines
from docularity.corpus.categories.base import covered_rows
from docularity.corpus.categories.table_blocks import (
    GENRE_MERGES,
    GENRES,
    MAX_COLS,
    MAX_ROWS,
    WORDS,
    Genre,
    MergeKind,
    TableSpec,
    compose_table_document,
    has_merged_cells,
    merged_table,
    plan_table_document,
    simple_table,
    table_problems,
    table_section,
)
from docularity.corpus.content import LANGUAGES, Language, detect_language, language_scores
from docularity.corpus.content.stress import EN_DASH, NBSP, NNBSP, text_problems
from docularity.corpus.content.tables import (
    MINUS_SIGN,
    DatePattern,
    DateStyle,
    NumberStyle,
    TableWords,
    TimeStyle,
)
from docularity.corpus.tree import (
    Block,
    Heading,
    Paragraph,
    Table,
    TableCell,
    TableRow,
    cell_blocks,
    inline_text,
    iter_inline_runs,
)
from docularity.rng import Rng

SEEDS: Final = 40
_FORMATTER: Final = string.Formatter()
_SLOT: Final = re.compile(r"\{[^{}]*\}")
_CLOCK: Final = re.compile(r"(\d{1,2})[:.](\d{2})(?: ([ap]m))?")
_YEAR: Final = re.compile(r"\b20[12]\d\b")
_CURRENCY: Final = re.compile(r"€|£|EUR")


# --------------------------------------------------------------------------
# Helpers that read a table from the tree
# --------------------------------------------------------------------------


def has_text(cell: TableCell) -> bool:
    return any(inline_text(run).strip() for run in iter_inline_runs(cell_blocks(cell)))


def header_rows(table: Table) -> int:
    """Leading rows every cell covering which is a header cell."""
    grid = table.grid()
    count = 0
    for row in range(grid.n_rows):
        covering = [p.cell for p in grid.cells if p.row <= row < p.row + p.cell.rowspan]
        if not all(cell.is_header for cell in covering):
            break
        count += 1
    return count


def signatures(table: Table) -> set[MergeKind]:
    """The merges whose trace a table shows, read from its grid alone."""
    grid = table.grid()
    body = header_rows(table)
    found: set[MergeKind] = set()
    for placed in grid.cells:
        cell = placed.cell
        if cell.rowspan == 1 and cell.colspan == 1:
            continue
        if not has_text(cell):
            found.add("empty")
            continue
        if placed.row < body:
            if cell.colspan >= 2:
                found.add("group-header")
            continue
        if cell.colspan == grid.n_cols:
            found.add("category-rows")
        elif placed.col == 0 and cell.rowspan >= 2 and cell.colspan == 1:
            found.add("category-column")
        if cell.rowspan >= 2 and cell.colspan == 1:
            found.add("column-runs")
        if cell.colspan >= 2 and cell.rowspan == 1 and cell.colspan < grid.n_cols:
            found |= {"note", "row-runs"}
        if cell.colspan >= 2 and cell.rowspan >= 2:
            found.add("block")
    if covered_rows(table):
        found.add("double-row")
    return found


def table_runs(table: Table) -> Iterator[str]:
    for row in table.rows:
        for cell in row.cells:
            for run in iter_inline_runs(cell_blocks(cell)):
                yield inline_text(run)


@cache
def simple_tables() -> tuple[tuple[Genre, Language, Table], ...]:
    return tuple(
        (
            genre,
            language,
            simple_table(Rng.from_labels("t", genre, language, s), language, genre=genre),
        )
        for genre in GENRES
        for language in LANGUAGES
        for s in range(SEEDS)
    )


@cache
def merged_tables() -> tuple[tuple[Genre, MergeKind, Language, Table], ...]:
    return tuple(
        (
            genre,
            kind,
            language,
            merged_table(
                Rng.from_labels("m", genre, kind, language, s), language, genre=genre, featured=kind
            ),
        )
        for genre in GENRES
        for kind in sorted(GENRE_MERGES[genre])
        for language in LANGUAGES
        for s in range(SEEDS // 4)
    )


# --------------------------------------------------------------------------
# Formats
# --------------------------------------------------------------------------

GERMAN_NUMBERS: Final = NumberStyle(
    decimal=",",
    group=".",
    group_from=1000,
    unit_space=NBSP,
    minus=MINUS_SIGN,
    currency="€",
    currency_first=False,
    percent_space=NBSP,
)
ENGLISH_NUMBERS: Final = NumberStyle(
    decimal=".",
    group=",",
    group_from=10000,
    unit_space=" ",
    minus="-",
    currency="£",
    currency_first=True,
    percent_space="",
)


def test_numbers_in_german() -> None:
    assert GERMAN_NUMBERS.number(123450, 2) == "1.234,50"
    assert GERMAN_NUMBERS.number(5, 1) == "0,5"
    assert GERMAN_NUMBERS.number(-1250) == f"{MINUS_SIGN}1.250"
    assert GERMAN_NUMBERS.money(1990) == f"19,90{NBSP}€"
    assert GERMAN_NUMBERS.money(-125000, 0) == f"{MINUS_SIGN}125.000{NBSP}€"
    assert GERMAN_NUMBERS.percent(125, 1) == f"12,5{NBSP}%"
    assert GERMAN_NUMBERS.quantity(215, 1, "kg") == f"21,5{NBSP}kg"
    assert GERMAN_NUMBERS.spaced("Sack à 40 l") == f"Sack à 40{NBSP}l"


def test_numbers_in_english() -> None:
    assert ENGLISH_NUMBERS.number(9999) == "9999"
    assert ENGLISH_NUMBERS.number(1234567, 2) == "12,345.67"
    assert ENGLISH_NUMBERS.money(-125000, 0) == "-£125,000"
    assert ENGLISH_NUMBERS.percent(7) == "7%"
    other = dataclasses.replace(ENGLISH_NUMBERS, currency="EUR", currency_first=True)
    assert other.money(250) == "EUR 2.50"


def test_dates_and_times() -> None:
    day = date(2026, 2, 3)
    de, en = WORDS["de"].calendar, WORDS["en"].calendar
    shown: dict[DatePattern, str] = {
        "dd.mm.yyyy": "03.02.2026",
        "d.m.yyyy": "3.2.2026",
        "d. month yyyy": f"3.{NBSP}Februar 2026",
        "dd.mm.": "03.02.",
        "wd, dd.mm.": "Di, 03.02.",
        "yyyy-mm-dd": "2026-02-03",
    }
    for pattern, expected in shown.items():
        assert DateStyle(pattern, NBSP, de).format(day) == expected
    assert DateStyle("d month yyyy", " ", en).format(day) == "3 February 2026"
    assert DateStyle("dd/mm/yyyy", " ", en).format(day) == "03/02/2026"
    assert DateStyle("wd d mon", " ", en).format(day) == "Tue 3 Feb"
    assert TimeStyle("hh:mm", EN_DASH, "").span(540, 630) == f"09:00{EN_DASH}10:30"
    assert TimeStyle("h.mm", "-", f"{NBSP}Uhr").at(855) == f"14.15{NBSP}Uhr"
    assert TimeStyle("h:mm am", " – ", "").span(720, 810) == "12:00 pm – 1:30 pm"
    assert TimeStyle("h.mm am", EN_DASH, "").at(570) == "9.30 am"


def test_clock_times_stay_within_one_day() -> None:
    twelve = TimeStyle("h:mm am", EN_DASH, "")
    assert twelve.at(30) == "12:30 am"
    assert twelve.at(23 * 60 + 59) == "11:59 pm"
    for minutes in (-1, 24 * 60, 25 * 60):
        with pytest.raises(ValueError, match="time of day"):
            twelve.at(minutes)


# --------------------------------------------------------------------------
# Vocabulary
# --------------------------------------------------------------------------


def _strings(value: object) -> Iterator[str]:
    """Every string in a vocabulary structure that a table may show, however deeply nested.

    A feature's ``kind`` ("money-or-free") names how its values are drawn and is never shown.
    """
    if isinstance(value, str):
        yield value
    elif isinstance(value, Mapping):
        for item in value.values():  # pyright: ignore[reportUnknownVariableType]
            yield from _strings(item)  # pyright: ignore[reportUnknownArgumentType]
    elif isinstance(value, tuple):
        for item in value:  # pyright: ignore[reportUnknownVariableType]
            yield from _strings(item)  # pyright: ignore[reportUnknownArgumentType]
    elif dataclasses.is_dataclass(value) and not isinstance(value, type):
        for field in dataclasses.fields(value):
            if field.name != "kind":
                yield from _strings(getattr(value, field.name))


def _literal(template: str) -> str:
    return _SLOT.sub(" ", template)


def _margin(text: str, language: Language) -> int:
    scores = language_scores(text)
    other: Language = "en" if language == "de" else "de"
    return scores[language] - scores[other]


def _sentences(words: TableWords) -> Iterator[str]:
    yield from words.notes
    for genre in (
        words.price_list,
        words.events,
        words.timetable,
        words.measurements,
        words.comparison,
        words.contacts,
        words.budget,
        words.tasks,
        words.facts,
    ):
        yield from genre.intros
    yield from words.price_list.long_notes
    yield from words.tasks.hint


@pytest.mark.parametrize("language", LANGUAGES)
def test_vocabulary_is_clean(language: Language) -> None:
    strings = list(_strings(WORDS[language]))
    assert len(strings) > 400
    for text in strings:
        assert text_problems(text) == [], text
        assert text == text.strip(), repr(text)
        assert "  " not in text, repr(text)


@pytest.mark.parametrize("language", LANGUAGES)
def test_vocabulary_never_reads_as_the_other_language(language: Language) -> None:
    for text in _strings(WORDS[language]):
        assert _margin(_literal(text), language) >= 0, text


@pytest.mark.parametrize("language", LANGUAGES)
def test_sentences_identify_their_language(language: Language) -> None:
    for text in _sentences(WORDS[language]):
        assert _margin(_literal(text), language) >= 1, text
        assert text[-1] in ".?:!", text


def test_both_languages_label_the_same_columns() -> None:
    de, en = WORDS["de"], WORDS["en"]
    for name in ("price_list", "events", "timetable", "measurements", "comparison", "contacts"):
        assert set(getattr(de, name).labels) == set(getattr(en, name).labels), name
    for name in ("budget", "tasks", "facts"):
        assert set(getattr(de, name).labels) == set(getattr(en, name).labels), name


# --------------------------------------------------------------------------
# One table
# --------------------------------------------------------------------------


def test_simple_tables_have_no_merged_cells_and_keep_the_rules() -> None:
    for genre, language, table in simple_tables():
        assert not has_merged_cells(table), genre
        assert table_problems(table) == [], (genre, language)


def test_simple_tables_cover_the_range_of_sizes() -> None:
    shapes = [(t.grid().n_rows, t.grid().n_cols) for _, _, t in simple_tables()]
    assert min(rows for rows, _ in shapes) == 2
    assert max(rows for rows, _ in shapes) >= 25
    assert {cols for _, cols in shapes} == set(range(2, MAX_COLS + 1))
    assert all(rows <= MAX_ROWS for rows, _ in shapes)
    assert (2, 2) in shapes
    small = sum(1 for rows, cols in shapes if rows <= 10 and cols <= 5)
    assert small / len(shapes) > 0.5


def test_every_kind_of_table_is_built_in_both_languages() -> None:
    kinds = {(genre, language) for genre, language, _ in simple_tables()}
    assert kinds == {(genre, language) for genre in GENRES for language in LANGUAGES}


def test_cells_are_in_the_table_language() -> None:
    for genre, language, table in simple_tables():
        for text in table_runs(table):
            assert detect_language(text) in (None, language), (genre, text)
    for genre, kind, language, table in merged_tables():
        for text in table_runs(table):
            assert detect_language(text) in (None, language), (genre, kind, text)


def test_cell_text_is_clean() -> None:
    tables = [t for *_, t in simple_tables()] + [t for *_, t in merged_tables()]
    for table in tables:
        for text in table_runs(table):
            assert text_problems(text) == [], text
            assert text == text.strip(), repr(text)
            assert "  " not in text, repr(text)


def test_header_forms_occur() -> None:
    tables = [t for *_, t in simple_tables()]
    with_header = sum(1 for t in tables if header_rows(t) >= 1)
    row_headers = sum(
        1
        for t in tables
        if any(p.col == 0 and p.cell.is_header and p.row >= header_rows(t) for p in t.grid().cells)
    )
    assert 0.65 < with_header / len(tables) < 0.95
    assert 0.15 < row_headers / len(tables) < 0.6


def test_some_cells_hold_paragraphs_or_lists_links_and_formatting() -> None:
    tables = [t for *_, t in simple_tables()]
    cells = [cell for t in tables for row in t.rows for cell in row.cells]
    blocks = [cell for cell in cells if cell.blocks is not None]
    assert 0 < len(blocks) / len(cells) < 0.05
    assert any(block.type == "list" for cell in blocks for block in cell.blocks or ())
    assert any(len(cell.blocks or ()) >= 2 for cell in blocks)
    serialized = [t.model_dump_json() for t in tables]
    assert 0.05 < sum('"type":"link"' in s for s in serialized) / len(tables) < 0.4
    assert 0.1 < sum('"type":"strong"' in s for s in serialized) / len(tables) < 0.6
    assert any('"type":"emphasis"' in s for s in serialized)


def test_every_merge_of_every_kind_of_table_shows_in_the_tree() -> None:
    for genre, kind, language, table in merged_tables():
        assert has_merged_cells(table), (genre, kind)
        assert kind in signatures(table), (genre, kind, language)
        allowed = kind == "double-row"
        assert table_problems(table, covered_rows_allowed=allowed) == [], (genre, kind)


def clock_minutes(text: str) -> list[int]:
    """The times of day in ``text``, in minutes after midnight (12-hour times included)."""
    found: list[int] = []
    for hour, minute, half in _CLOCK.findall(text):
        value = int(hour)
        if half:
            assert 1 <= value <= 12, text
            value = value % 12 + (12 if half == "pm" else 0)
        found.append(value * 60 + int(minute))
    return found


def test_timetables_run_forward_within_one_day() -> None:
    timetables = [t for genre, _, t in simple_tables() if genre == "timetable"]
    timetables += [t for genre, _, _, t in merged_tables() if genre == "timetable"]
    assert len(timetables) > 100
    for table in timetables:
        first = header_rows(table)
        labels = [
            inline_text(p.cell.inlines or ())
            for p in table.grid().cells
            if p.col == 0 and p.row >= first
        ]
        end = 0
        for label in labels:
            start, stop = clock_minutes(label)
            assert end <= start < stop < 24 * 60, (label, labels)
            end = stop


def test_only_the_featured_double_row_covers_a_row() -> None:
    for genre, kind, _, table in merged_tables():
        if kind != "double-row":
            assert covered_rows(table) == (), (genre, kind)


def test_a_covered_row_shows_the_text_of_the_spans_over_it() -> None:
    table = merged_table(Rng(7), "de", genre="timetable", featured="double-row")
    (row,) = covered_rows(table)
    grid = table.grid()
    over = [p for p in grid.cells if p.row < row < p.row + p.cell.rowspan]
    assert sum(p.cell.colspan for p in over) == grid.n_cols
    assert all(has_text(p.cell) for p in over)
    assert {inline_text(p.cell.inlines or ()) for p in over if p.col > 0} == {"Mittagspause"}


def test_merged_tables_without_a_genre_or_merge_are_drawn() -> None:
    tables = [merged_table(Rng.from_labels("any", s), "en") for s in range(60)]
    assert all(has_merged_cells(table) for table in tables)
    assert not any(covered_rows(table) for table in tables)


@pytest.mark.parametrize(
    ("genre", "featured"), [("facts", None), ("facts", "note"), ("tasks", "group-header")]
)
def test_merges_a_kind_of_table_cannot_make_are_refused(
    genre: Genre, featured: MergeKind | None
) -> None:
    with pytest.raises(ValueError, match="merge"):
        merged_table(Rng(1), "de", genre=genre, featured=featured)


def test_tables_are_deterministic() -> None:
    assert simple_table(Rng(3), "de") == simple_table(Rng(3), "de")
    assert merged_table(Rng(3), "en", featured="block") == merged_table(
        Rng(3), "en", featured="block"
    )
    assert simple_table(Rng(3), "de") != simple_table(Rng(4), "de")


# --------------------------------------------------------------------------
# The table rules
# --------------------------------------------------------------------------


def _cell(text: str = "", *, rows: int = 1, cols: int = 1, header: bool = False) -> TableCell:
    return TableCell(inlines=make_inlines([text]), rowspan=rows, colspan=cols, is_header=header)


def _table(*rows: tuple[TableCell, ...]) -> Table:
    return Table(type="table", rows=tuple(TableRow(cells=row) for row in rows))


def test_a_sound_table_has_no_problems() -> None:
    table = _table((_cell("a"), _cell("b")), (_cell("c"), _cell()))
    assert table_problems(table) == []


@pytest.mark.parametrize(
    ("table", "fragment"),
    [
        (_table((_cell("a"), _cell("b")), (_cell(), _cell())), "row 1"),
        (_table((_cell("a"), _cell()), (_cell("c"), _cell())), "column 1"),
        (_table((_cell("a"), _cell()), (_cell("Notiz", cols=2),)), "column 1"),
        (_table((_cell("a", rows=2), _cell("b", rows=2)), ()), "row 1"),
        (
            _table(
                (_cell("allein"), _cell("b")),
            ),
            "1 rows",
        ),
        (_table((_cell("a"),), (_cell("b"),)), "1 columns"),
        (_table(*[(_cell("x"), _cell("y"))] * (MAX_ROWS + 1)), f"{MAX_ROWS + 1} rows"),
        (_table(tuple(_cell("x") for _ in range(MAX_COLS + 1)), (_cell("y"),) * 9), "9 columns"),
    ],
)
def test_table_problems_fire(table: Table, fragment: str) -> None:
    problems = table_problems(table)
    assert problems
    assert any(fragment in problem for problem in problems), problems


def test_a_covered_row_passes_only_when_allowed_and_only_with_text() -> None:
    covered = _table((_cell("12:00"), _cell("Pause")), (_cell("a", rows=2), _cell("b", rows=2)), ())
    assert covered_rows(covered) == (2,)
    assert table_problems(covered, covered_rows_allowed=True) == []
    assert any("row 2" in p for p in table_problems(covered))
    blank = _table((_cell("12:00"), _cell("Pause")), (_cell(rows=2), _cell(rows=2)), ())
    problems = table_problems(blank, covered_rows_allowed=True)
    assert any("covered only by empty cells" in p for p in problems), problems


# --------------------------------------------------------------------------
# Sections and documents
# --------------------------------------------------------------------------


def test_a_table_section_is_a_heading_an_introduction_and_a_table() -> None:
    blocks = table_section(Rng(5), "en", TableSpec("price-list", merged=True))
    assert [type(block) for block in blocks] == [Heading, Paragraph, Table]
    heading = blocks[0]
    assert isinstance(heading, Heading)
    assert heading.level == 2
    table = blocks[2]
    assert isinstance(table, Table)
    assert has_merged_cells(table)
    bare = table_section(Rng(5), "de", TableSpec("facts"), heading_level=None, intro=False)
    assert len(bare) == 1
    assert isinstance(bare[0], Table)


def test_a_table_section_avoids_the_headings_it_is_told_to() -> None:
    texts: list[str] = []
    for _ in range(6):
        (first, *_) = table_section(Rng(9), "de", TableSpec("budget"), avoid=texts)
        assert isinstance(first, Heading)
        text = inline_text(first.inlines)
        assert text not in texts
        texts.append(text)


def _school_subjects(language: Language) -> frozenset[str]:
    return frozenset(WORDS[language].timetable.subjects)


@pytest.mark.parametrize("language", ["de", "en"])
@pytest.mark.parametrize("merged", [False, True])
def test_a_timetable_can_be_kept_out_of_school(language: Language, merged: bool) -> None:
    """ADR 0021 finding 2: a document about a workplace or a building gets
    course or booking timetables, never a school's, also when its table is
    built around runs of equal values."""
    schools = 0
    for seed in range(60):
        rng = Rng.from_labels("timetable-setting", seed)
        free = table_section(rng, language, TableSpec("timetable", merged=merged))
        kept = table_section(rng, language, TableSpec("timetable", merged=merged, school=False))
        schools += bool(_cell_texts(free) & _school_subjects(language))
        assert not _cell_texts(kept) & _school_subjects(language)
    assert schools > 0, "without the restriction, school timetables occur"


def _cell_texts(blocks: Sequence[Block]) -> set[str]:
    return {
        inline_text(run)
        for block in blocks
        if isinstance(block, Table)
        for row in block.rows
        for cell in row.cells
        for run in iter_inline_runs(cell_blocks(cell))
    }


@pytest.mark.parametrize("language", ["de", "en"])
@pytest.mark.parametrize("genre", GENRES)
def test_a_table_section_never_runs_out_of_headings(language: Language, genre: Genre) -> None:
    """ADR 0021 finding 7: once every heading of the genre is taken, the next
    one is numbered ("…, Teil 2") instead of refusing."""
    texts: list[str] = []
    for _ in range(20):
        (first, *_) = table_section(Rng(9), language, TableSpec(genre), avoid=texts)
        assert isinstance(first, Heading)
        text = inline_text(first.inlines)
        assert text not in texts
        texts.append(text)
    assert any(" 2" in text for text in texts)


def test_a_document_needs_one_spec_per_planned_table() -> None:
    plan = plan_table_document(Rng(1))
    specs = [TableSpec("facts")] * (plan.tables + 1)
    with pytest.raises(ValueError, match="tables"):
        compose_table_document(Rng(1), plan, specs)


@pytest.mark.parametrize("genre", ["events", "measurements", "budget"])
def test_the_title_and_introduction_name_the_years_the_table_shows(genre: Genre) -> None:
    checked = 0
    for seed in range(60):
        plan = dataclasses.replace(
            plan_table_document(Rng.from_labels("years", seed)), tables=1, adjacent=None
        )
        rng = Rng.from_labels("years", genre, seed)
        tree = compose_table_document(rng, plan, [TableSpec(genre)])
        table = next(block for block in tree.blocks if isinstance(block, Table))
        shown = {
            year
            for text in table_runs(table)
            if not _CURRENCY.search(text)
            for year in _YEAR.findall(text)
        }
        if not shown:
            continue
        title, intro = tree.blocks[:2]
        assert isinstance(title, Heading)
        assert isinstance(intro, Paragraph)
        named = _YEAR.findall(f"{inline_text(title.inlines)} {inline_text(intro.inlines)}")
        assert set(named) <= shown, (named, sorted(shown))
        checked += 1
    assert checked >= 20


def test_plain_typography_documents_hold_no_typographic_characters() -> None:
    plans = [(s, plan_table_document(Rng(s).derive("plan"))) for s in range(300)]
    plain = [(s, plan) for s, plan in plans if plan.plain_typography][:5]
    assert plain
    for seed, plan in plain:
        specs = [TableSpec("price-list")] * plan.tables
        tree = compose_table_document(Rng(seed), plan, specs)
        text = tree.model_dump_json()
        for char in ("„", "“", "”", "’", EN_DASH, NBSP, NNBSP):
            assert char not in text, (seed, char)
