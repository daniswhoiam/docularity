"""Tables for the corpus: one table from an Rng and a language, and documents around tables.

Two layers make a table:

* **Sheets.** A sheet is the content of one table before it is laid out: the
  column labels, the cells of every row, and what in it could naturally be
  merged (the product group several rows share, the label over the columns of
  a group, a note that stands for several cells, a lunch break over two time
  slots). Each kind of table in :data:`GENRES` (price lists, event schedules,
  timetables, measurement series, comparisons, contact lists, budgets, task
  lists, fact sheets) writes its sheets from the words in
  :mod:`docularity.corpus.content.tables`.
* **Layout.** A sheet becomes a :class:`~docularity.corpus.tree.Table`, either
  as it is (:func:`simple_table`: every span is 1) or with merged cells
  (:func:`merged_table`, with the merges of :data:`MERGE_KINDS`). Every table
  is checked with :func:`table_problems` before it is returned.

:func:`compose_table_document` builds a whole document (a title, prose, a
heading per table or not, the tables) from a :class:`TableDocumentPlan` and one
:class:`TableSpec` per table, and :func:`table_section` builds the blocks for one
table to drop into any document. The categories ``tables-simple`` and
``tables-merged`` are thin wrappers around these functions.

Rules every table keeps
-----------------------
* 2 to 30 rows and 2 to 8 columns: the scorers' table edit distance is
  quadratic in the size of a table.
* Every row and every column has a cell with text of its own. The scorers
  ignore a row or column without text, so such a row could carry no meaning.
  The one exception is the rare row of a merged table whose positions are all
  covered by row spans from above (a lunch break over two time slots of a
  timetable); it shows the text of those spans.
* One number, date and time format for the whole table.

Every draw comes from a child stream of the caller's :class:`Rng` named after
what it decides, as in the other categories.
"""

from __future__ import annotations

import itertools
import unicodedata
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from types import MappingProxyType
from typing import Any, Final, Literal, cast

from docularity.corpus.build import em, heading, inlines, link, para, strong
from docularity.corpus.categories.inline import SpanKind, format_text
from docularity.corpus.content import (
    LANGUAGES,
    POOLS,
    Language,
    fill,
    section_title,
    sentence,
    tables_de,
    tables_en,
)
from docularity.corpus.content.deal import Decks
from docularity.corpus.content.links import MAIL_HOSTS, href
from docularity.corpus.content.outline import continuation_word
from docularity.corpus.content.stress import EN_DASH, NBSP, plain_typography
from docularity.corpus.content.tables import (
    DateStyle,
    Feature,
    GenreWords,
    NumberStyle,
    TableWords,
    TimeStyle,
    date_style,
    number_style,
    time_style,
)
from docularity.corpus.tree import (
    Block,
    CellBlock,
    DocTree,
    Inline,
    ListBlock,
    ListItem,
    Paragraph,
    RenderHints,
    Strong,
    Table,
    TableCell,
    TableRow,
    cell_blocks,
    inline_text,
    iter_inline_runs,
)
from docularity.rng import Rng

type Genre = Literal[
    "price-list", "events", "timetable", "measurements", "comparison", "contacts", "budget",
    "tasks", "facts",
]  # fmt: skip
"""A kind of table: what it lists and which columns it has."""

type MergeKind = Literal[
    "group-header", "category-column", "category-rows", "column-runs", "row-runs", "note",
    "block", "empty", "double-row",
]  # fmt: skip
"""A way real tables merge cells:

* ``group-header``: a label over the columns of a group (two header rows);
* ``category-column``: a first column naming the group of several rows;
* ``category-rows``: a full-width row before each group of rows;
* ``column-runs``: equal values in consecutive rows merged (one room for two people);
* ``row-runs``: equal values in consecutive columns merged (a break on every day);
* ``note``: a note standing for several cells of a row ("sensor failure");
* ``block``: a note standing for a block of at least 2 x 2 cells;
* ``empty``: neighbouring cells merged and left empty;
* ``double-row``: two rows merged in every column (a lunch break over two time
  slots), which leaves a row whose positions are all covered from above.
"""

GENRES: Final[tuple[Genre, ...]] = (
    "price-list",
    "events",
    "timetable",
    "measurements",
    "comparison",
    "contacts",
    "budget",
    "tasks",
    "facts",
)
MERGE_KINDS: Final[tuple[MergeKind, ...]] = (
    "group-header",
    "category-column",
    "category-rows",
    "column-runs",
    "row-runs",
    "note",
    "block",
    "empty",
    "double-row",
)


def _merges(*kinds: MergeKind) -> frozenset[MergeKind]:
    return frozenset(kinds)


_COMMON_MERGES: Final = _merges("note", "block", "empty")
_GROUPED_ROWS: Final = _merges("category-column", "category-rows")

#: The merges each kind of table can make. Fact sheets (labels and values in
#: two columns) have nothing a person would merge.
GENRE_MERGES: Final[Mapping[Genre, frozenset[MergeKind]]] = MappingProxyType(
    {
        "price-list": _COMMON_MERGES | _GROUPED_ROWS | _merges("group-header", "column-runs"),
        "events": _COMMON_MERGES | _GROUPED_ROWS | _merges("group-header", "column-runs"),
        "timetable": _COMMON_MERGES
        | _merges("group-header", "column-runs", "row-runs", "double-row"),
        "measurements": _COMMON_MERGES | _GROUPED_ROWS | _merges("group-header"),
        "comparison": _COMMON_MERGES | _GROUPED_ROWS | _merges("group-header", "row-runs"),
        "contacts": _COMMON_MERGES | _GROUPED_ROWS | _merges("group-header", "column-runs"),
        "budget": _COMMON_MERGES | _GROUPED_ROWS | _merges("group-header"),
        "tasks": _COMMON_MERGES | _GROUPED_ROWS | _merges("column-runs"),
        "facts": _merges(),
    }
)

WORDS: Final[Mapping[Language, TableWords]] = MappingProxyType(
    {"de": tables_de.WORDS, "en": tables_en.WORDS}
)

MIN_SIZE: Final = 2
MAX_ROWS: Final = 30
MAX_COLS: Final = 8

#: (lowest, highest, weight) of the body rows a table asks its sheet for. Most
#: tables are small; a few fill most of a page.
ROW_BUCKETS: Final = ((1, 4, 30), (5, 9, 38), (10, 16, 20), (17, 26, 12))
#: Columns a table asks its sheet for (a sheet may give a few more or fewer).
COLUMN_WEIGHTS: Final = ((2, 8), (3, 24), (4, 28), (5, 20), (6, 11), (7, 6), (8, 3))
#: Share of tables with a header row, by kind. Fact sheets usually have none.
HEADER_ROW_SHARE: Final[Mapping[Genre, float]] = MappingProxyType(
    {
        "price-list": 0.85,
        "events": 0.9,
        "timetable": 1.0,
        "measurements": 0.9,
        "comparison": 0.95,
        "contacts": 0.8,
        "budget": 0.9,
        "tasks": 0.9,
        "facts": 0.3,
    }
)
#: Share of tables in which cells that may hold paragraphs or a list (notes,
#: programmes, task steps) do so, and the share of those cells that then do.
BLOCK_TABLE_SHARE: Final = 0.15
BLOCK_CELL_SHARE: Final = 0.4
LINK_TABLE_SHARE: Final = 0.3
#: How likely a merged table makes each further merge its kind allows.
EXTRA_MERGE_SHARE: Final = 0.25
#: Merges tried in this order if none of the chosen ones found anything to merge.
FALLBACK_MERGES: Final[tuple[MergeKind, ...]] = (
    "note",
    "block",
    "column-runs",
    "row-runs",
    "empty",
)
#: Merges that shape the table (its header rows, its groups of rows); they come first.
_STRUCTURE: Final[tuple[MergeKind, ...]] = ("group-header", "category-column", "category-rows")
#: The order merges are applied in: the structure, then the merge a table is
#: built around (so that no other merge takes its cells), then the others,
#: notes last.
_MERGE_ORDER: Final[tuple[MergeKind, ...]] = (
    *_STRUCTURE,
    "double-row",
    "row-runs",
    "column-runs",
    "note",
    "block",
    "empty",
)

_CODE_LETTERS: Final = ("A", "B", "K", "M", "T")
_FOLD: Final = str.maketrans(
    {"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss"}
    | {"ø": "o", "ł": "l", "ı": "i"}
)
_MAX_DRAWS: Final = 40


# --------------------------------------------------------------------------
# Cell content
# --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _Content:
    """What one cell shows: a run of inlines, or paragraphs and lists."""

    inlines: tuple[Inline, ...] = ()
    blocks: tuple[CellBlock, ...] = ()

    @property
    def empty(self) -> bool:
        return not self.inlines and not self.blocks

    def cell(self, *, header: bool, rowspan: int = 1, colspan: int = 1) -> TableCell:
        if self.blocks:
            return TableCell(blocks=self.blocks, rowspan=rowspan, colspan=colspan, is_header=header)
        return TableCell(inlines=self.inlines, rowspan=rowspan, colspan=colspan, is_header=header)


_EMPTY: Final = _Content()


def _text(value: str) -> _Content:
    return _Content(inlines=inlines([value]))


def _bold(value: str) -> _Content:
    return _Content(inlines=(strong(value),))


def _blocks(*blocks: CellBlock) -> _Content:
    return _Content(blocks=blocks)


def _list(rng: Rng, texts: Sequence[str], *, ordered: bool | None = None) -> ListBlock:
    numbered = rng.chance(0.3) if ordered is None else ordered
    items = tuple(ListItem(inlines=inlines([text])) for text in texts)
    return ListBlock(type="list", ordered=numbered, items=items)


def _accent(content: _Content, kind: Literal["strong", "emphasis"]) -> _Content:
    """``content`` in bold or italics, unless it is empty, in blocks, or bold already."""
    if not content.inlines or isinstance(content.inlines[0], Strong):
        return content
    wrap = strong if kind == "strong" else em
    return _Content(inlines=(wrap(*content.inlines),))


# --------------------------------------------------------------------------
# Sheets
# --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _Style:
    """The habits of one table: its language, words and formats."""

    language: Language
    words: TableWords
    numbers: NumberStyle
    dates: DateStyle
    times: TimeStyle
    yes_no: tuple[str, str]


def _style(rng: Rng, language: Language) -> _Style:
    words = WORDS[language]
    return _Style(
        language=language,
        words=words,
        numbers=number_style(rng.derive("numbers"), language),
        dates=date_style(rng.derive("dates"), language, words.calendar),
        times=time_style(rng.derive("times"), language),
        yes_no=rng.derive("yes-no").choice(words.yes_no),
    )


@dataclass(frozen=True, slots=True)
class _Request:
    """What a table asks of its sheet."""

    rows: int
    cols: int
    groups: bool = False
    """Columns under a common label (a two-level header, or flat labels that say so)."""
    categories: bool = False
    """Rows in named groups of at least two."""
    runs: bool = False
    """At least one value repeated in consecutive rows (or columns)."""
    notes: bool = False
    """At least two neighbouring columns a note may stand for."""
    double_row: bool = False
    """Two rows that are one slot of the first column (a lunch break)."""
    blocks: float = 0.0
    """The share of note-like cells written as paragraphs or a list."""
    links: bool = False
    """Some cells link somewhere (a profile, a booking form)."""
    school: bool = True
    """A timetable may be a school's (lessons, a grade); False keeps it to
    courses and room bookings, for documents about a workplace or a building."""


@dataclass(frozen=True, slots=True)
class _Column:
    label: str
    group: str | None = None
    sub: str = ""
    """The label under ``group`` in a two-level header."""


@dataclass(frozen=True, slots=True)
class _Sheet:
    columns: tuple[_Column, ...]
    rows: tuple[tuple[_Content, ...], ...]
    row_headers: bool
    """The first column names the rows, so its cells may be header cells."""
    categories: tuple[tuple[str, int], ...] = ()
    """(label, number of rows) of consecutive groups of rows, a totals row excluded."""
    category_label: str = ""
    run_columns: frozenset[int] = frozenset()
    run_rows: frozenset[int] = frozenset()
    fixed_rows: frozenset[int] = frozenset()
    """Rows that say one thing across the table (a break in a timetable): no note
    or block may replace what they say."""
    notes: tuple[str, ...] = ()
    """Notes that may stand for several cells of one row."""
    blocks: tuple[str, ...] = ()
    """Notes that may stand for a block of cells."""
    note_columns: tuple[int, int] | None = None
    """First and last column a note may cover."""
    double_row: tuple[int, str] | None = None
    """(row, label): this row and the next are one slot of the first column."""
    totals: bool = False
    """The last row sums up the others."""
    slots: Mapping[str, str] = MappingProxyType({})
    """Values for the templates of titles and headings ("topic", "grade", "week")."""


type _Generator = Callable[[Rng, _Style, _Request], _Sheet]


def _fill(
    rng: Rng,
    language: Language,
    template: str,
    slots: Mapping[str, str] | None = None,
    *,
    capitalize: bool = False,
) -> str:
    """Fill ``template``: ``slots`` first, then the slots of the sentence pool."""
    for name, value in (slots or {}).items():
        template = template.replace(f"{{{name}}}", value.replace("{", "{{").replace("}", "}}"))
    text = fill(template, POOLS[language], rng)
    if capitalize and text[:1].islower():
        return text[0].upper() + text[1:]
    return text


def _filled(rng: Rng, language: Language, templates: Sequence[str]) -> tuple[str, ...]:
    return tuple(_fill(rng.derive("note", i), language, t) for i, t in enumerate(templates))


def _pool(rng: Rng, language: Language, slot: str) -> str:
    return str(POOLS[language].slots[slot](rng))


def _distinct(rng: Rng, draw: Callable[[Rng], str], count: int) -> list[str]:
    values: list[str] = []
    for attempt in range(count * _MAX_DRAWS):
        if len(values) == count:
            break
        value = draw(rng.derive("draw", attempt))
        if value not in values:
            values.append(value)
    return values


def _choose(
    rng: Rng, optional: Sequence[str], count: int, must: Sequence[str] = ()
) -> frozenset[str]:
    """``count`` keys of ``optional``, those in ``must`` among them (for membership tests only)."""
    chosen = [key for key in optional if key in must]
    rest = [key for key in optional if key not in chosen]
    extra = max(0, min(count, len(optional)) - len(chosen))
    chosen += rng.sample(rest, min(extra, len(rest)))
    return frozenset(chosen)


def _split(rng: Rng, total: int, caps: Sequence[int], minimum: int) -> list[int]:
    """``total`` rows over groups of at most ``caps[i]`` rows each, at least ``minimum`` each."""
    counts = [min(minimum, cap) for cap in caps]
    remaining = total - sum(counts)
    while remaining > 0:
        open_groups = [i for i, cap in enumerate(caps) if counts[i] < cap]
        if not open_groups:
            break
        counts[rng.choice(open_groups)] += 1
        remaining -= 1
    return counts


def _segments(sizes: Sequence[int]) -> list[int]:
    return [group for group, size in enumerate(sizes) for _ in range(size)]


def _runs(rng: Rng, values: list[_Content], segments: Sequence[int], *, force: bool) -> None:
    """Let a value repeat in the rows below it (one room for two people), within a segment."""
    starts = [
        i
        for i in range(len(values) - 1)
        if segments[i] == segments[i + 1] and not values[i].empty and values[i] != values[i + 1]
    ]
    if not starts or not (force or rng.chance(0.3)):
        return
    start = rng.choice(starts)
    end = start + 1
    while end + 1 < len(values) and segments[end + 1] == segments[start] and rng.chance(0.4):
        end += 1
    for i in range(start + 1, end + 1):
        values[i] = values[start]


def _note_span(keys: Sequence[str], allowed: Sequence[str]) -> tuple[int, int] | None:
    """The longest stretch of consecutive columns among ``allowed``, if at least two wide."""
    stretches: list[tuple[int, int]] = []
    start: int | None = None
    for index, key in enumerate([*keys, ""]):
        if key in allowed:
            start = index if start is None else start
        elif start is not None:
            stretches.append((start, index - 1))
            start = None
    wide = [stretch for stretch in stretches if stretch[1] > stretch[0]]
    return max(wide, key=lambda stretch: stretch[1] - stretch[0], default=None)


def _in_order(rng: Rng, items: Sequence[str], count: int) -> list[str]:
    """``count`` of ``items`` in their given order (a programme, the steps of a task)."""
    return [items[i] for i in sorted(rng.sample(range(len(items)), count))]


def _amount(rng: Rng, low: int, high: int, places: int) -> int:
    value = rng.randint(low, high)
    step = 10 if places or value < 10_000 else 100
    return max(step, value - value % step)


def _yes_no(rng: Rng, style: _Style, share_yes: float) -> _Content:
    yes, no = style.yes_no
    return _text(yes if rng.chance(share_yes) else no)


def _random_date(rng: Rng) -> date:
    return date(rng.randint(2025, 2027), rng.randint(1, 12), rng.randint(1, 28))


def _value(rng: Rng, style: _Style, feature: Feature, free: Sequence[str]) -> _Content:
    """One value of a comparison or fact table, drawn the way ``feature`` says."""
    numbers = style.numbers
    match feature.kind:
        case "money":
            amount = _amount(rng, feature.low, feature.high, feature.places)
            return _text(numbers.money(amount, feature.places))
        case "money-or-free":
            if rng.chance(0.3):
                return _text(rng.choice(free))
            amount = _amount(rng, max(feature.low, 100), feature.high, feature.places)
            return _text(numbers.money(amount, feature.places))
        case "quantity":
            value = rng.randint(feature.low, feature.high)
            return _text(numbers.quantity(value, feature.places, feature.unit))
        case "count":
            count = rng.randint(feature.low, feature.high)
            unit = f"{numbers.unit_space}{feature.unit}" if feature.unit else ""
            return _text(f"{count}{unit}")
        case "yes-no":
            return _yes_no(rng, style, 0.6)
        case "choice":
            return _text(numbers.spaced(rng.choice(feature.choices)))
        case "code":
            letter = rng.choice(_CODE_LETTERS)
            return _text(f"{letter}{rng.randint(10, 99)}-{rng.randint(1000, 9999)}")
        case "dimensions":
            sides = " × ".join(str(rng.randint(feature.low, feature.high)) for _ in range(3))
            return _text(f"{sides}{numbers.unit_space}{feature.unit}")
        case "date":
            return _text(style.dates.format(_random_date(rng)))
        case "time":
            return _text(style.times.at(rng.randint(16, 40) * 30))
        case "date-range":
            months = style.words.calendar.months
            first, year = rng.randint(1, 12), rng.randint(2024, 2026)
            last = first - 1 + rng.randint(6, 30)
            end = f"{months[last % 12]} {year + last // 12}"
            return _text(f"{months[first - 1]} {year} {EN_DASH} {end}")
        case "person":
            return _text(_pool(rng, style.language, "person"))
        case "org":
            return _text(_pool(rng, style.language, "org"))
        case "codename":
            return _text(_pool(rng, style.language, "codename"))
        case "link":
            return _Content(inlines=(link(href(rng), rng.choice(feature.choices)),))


def _price_list(rng: Rng, style: _Style, request: _Request) -> _Sheet:
    words = style.words.price_list
    labels, numbers = words.labels, style.numbers
    plan = rng.derive("plan")
    shop = plan.choice(words.shops)
    most = min(len(shop.groups), max(1, request.rows // 2), 4)
    if request.categories:
        count = plan.randint(min(2, most), most)
    else:
        count = 1 if request.runs else plan.randint(1, min(2, most))
    groups = plan.sample(shop.groups, count)
    sizes = _split(
        plan, request.rows, [len(items) for _, items in groups], 2 if request.categories else 1
    )
    if request.groups:
        pricing = plan.choice(("net-gross", "tiers"))
    else:
        pricing = plan.weighted_choice((("single", 6), ("net-gross", 2), ("tiers", 1)))
    price_keys = {
        "single": ("price",),
        "net-gross": ("net", "gross"),
        "tiers": ("tier_a", "tier_b", "tier_c"),
    }[pricing]
    chosen = _choose(
        plan,
        ("sku", "unit", "available", "notes"),
        request.cols - 1 - len(price_keys),
        must=(*(("unit",) if request.runs else ()), *(("available",) if request.notes else ())),
    )
    lead = ("sku", "item") if plan.chance(0.6) else ("item", "sku")
    keys = [key for key in lead if key == "item" or key in chosen]
    keys += [key for key in ("unit",) if key in chosen]
    keys += [*price_keys, *(key for key in ("available", "notes") if key in chosen)]

    def column(key: str) -> _Column:
        if pricing == "net-gross" and key in ("net", "gross"):
            return _Column(labels[f"price_{key}"], labels["price_group"], labels[key])
        if pricing == "tiers" and key.startswith("tier_"):
            return _Column(labels[f"price_{key[-1]}"], labels["tier_group"], labels[key])
        return _Column(labels[key])

    skus = plan.sample(range(1000, 10000), sum(sizes))
    rows: list[dict[str, _Content]] = []
    for group_index, ((_, items), size) in enumerate(zip(groups, sizes, strict=True)):
        for item in rng.derive("group", group_index).sample(items, size):
            cell_rng = rng.derive("row", len(rows))
            net = _amount(cell_rng, item.low, item.high, 2)
            rows.append(
                {
                    "sku": _text(f"{shop.prefix}-{skus[len(rows)]}"),
                    "item": _text(item.name),
                    "unit": _text(numbers.spaced(item.unit)),
                    "price": _text(numbers.money(net)),
                    "net": _text(numbers.money(net)),
                    "gross": _text(numbers.money((net * (100 + words.vat) + 50) // 100)),
                    "tier_a": _text(numbers.money(net)),
                    "tier_b": _text(numbers.money(net * 9 // 100 * 10)),
                    "tier_c": _text(numbers.money(net * 8 // 100 * 10)),
                    "available": _yes_no(cell_rng, style, 0.8),
                    "notes": _price_note(cell_rng, style, shop.extras_lead, shop.extras, request),
                }
            )
    segments = _segments(sizes)
    for key in ("unit", "available"):
        if key in keys:
            values = [row[key] for row in rows]
            _runs(rng.derive("runs", key), values, segments, force=request.runs and key == "unit")
            for row, value in zip(rows, values, strict=True):
                row[key] = value
    named = request.categories or count > 1
    return _Sheet(
        columns=tuple(column(key) for key in keys),
        rows=tuple(tuple(row[key] for key in keys) for row in rows),
        row_headers=False,
        categories=tuple(
            (name, size) for (name, _), size in zip(groups, sizes, strict=True) if named
        ),
        category_label=labels["category"],
        run_columns=frozenset(keys.index(key) for key in ("unit", "available") if key in keys),
        notes=_filled(rng.derive("spans"), style.language, words.spans),
        blocks=_filled(rng.derive("blocks"), style.language, words.blocks),
        note_columns=_note_span(keys, (*price_keys, "available")),
    )


def _price_note(
    rng: Rng, style: _Style, lead: str, extras: Sequence[str], request: _Request
) -> _Content:
    words = style.words.price_list
    if rng.chance(request.blocks):
        if rng.chance(0.5):
            return _blocks(para(lead), _list(rng, rng.sample(extras, rng.randint(2, 4))))
        first, second = rng.sample(words.long_notes, 2)
        return _blocks(
            para(_fill(rng, style.language, first)), para(_fill(rng, style.language, second))
        )
    if rng.chance(0.35):
        return _text(rng.choice(words.notes))
    return _EMPTY


def _events(rng: Rng, style: _Style, request: _Request) -> _Sheet:
    words = style.words.events
    labels, numbers, language = words.labels, style.numbers, style.language
    plan = rng.derive("plan")
    chosen = _choose(
        plan,
        ("time", "venue", "host", "fee", "booking"),
        request.cols - 2,
        must=(*(("time",) if request.groups else ()), *(("venue",) if request.notes else ())),
    )
    keys = ["date", *(key for key in ("time",) if key in chosen), "event"]
    keys += [key for key in ("venue", "host", "fee", "booking") if key in chosen]
    days, categories = _event_days(plan, style, max(2, request.rows), request)
    topics = plan.shuffled(words.topics)
    rows: list[tuple[_Content, ...]] = []
    for index, day in enumerate(days):
        cell_rng = rng.derive("row", index)
        start = cell_rng.randint(18, 39) * 30
        topic = topics[index % len(topics)]
        if cell_rng.chance(request.blocks):
            programme = _in_order(cell_rng, words.programme, cell_rng.randint(2, 4))
            event = _blocks(para(topic), _list(cell_rng, programme, ordered=cell_rng.chance(0.5)))
        else:
            event = _text(topic)
        if cell_rng.chance(0.35):
            fee = _text(cell_rng.choice(words.free))
        else:
            fee = _text(numbers.money(cell_rng.randint(5, 45) * 100))
        if request.links and cell_rng.chance(0.6):
            booking = _Content(inlines=(link(href(cell_rng), cell_rng.choice(words.booking)),))
        else:
            booking = _yes_no(cell_rng, style, 0.5)
        if cell_rng.chance(0.4):
            time = style.times.at(start)
        else:
            time = style.times.span(start, start + cell_rng.choice((60, 90, 120, 180)))
        values = {
            "date": _text(style.dates.format(day)),
            "time": _text(time),
            "event": event,
            "venue": _text(cell_rng.choice(words.venues)),
            "host": _text(_pool(cell_rng, language, "person")),
            "fee": fee,
            "booking": booking,
        }
        rows.append(tuple(values[key] for key in keys))
    columns = [_Column(labels[key]) for key in keys]
    if "time" in keys:
        columns[0] = _Column(labels["date"], labels["when"], labels["date"])
        columns[1] = _Column(labels["time"], labels["when"], labels["time"])
    return _Sheet(
        columns=tuple(columns),
        rows=tuple(rows),
        row_headers=plan.chance(0.15),
        categories=categories,
        category_label=labels["category"],
        run_columns=frozenset(keys.index(key) for key in ("date", "venue", "host") if key in keys),
        notes=_filled(rng.derive("spans"), language, words.spans),
        blocks=_filled(rng.derive("blocks"), language, words.blocks),
        note_columns=_note_span(keys, ("event", "venue", "host", "fee", "booking")),
        slots=_dated(style, days[0]),
    )


def _dated(style: _Style, day: date) -> Mapping[str, str]:
    """Slots for the titles and sentences of a table that starts on ``day``, so
    that they name the year, month and quarter its cells show."""
    month = style.words.calendar.months[day.month - 1]
    quarter = f"Q{(day.month - 1) // 3 + 1}{NBSP}{day.year}"
    return MappingProxyType({"year": str(day.year), "month": month, "quarter": quarter})


def _event_days(
    rng: Rng, style: _Style, count: int, request: _Request
) -> tuple[list[date], tuple[tuple[str, int], ...]]:
    """Dates in order. With categories they fall into two to four months, which name them."""
    same_day = 0.35 if request.runs else 0.1
    year, month = rng.randint(2025, 2027), rng.randint(1, 12)
    days: list[date] = []
    categories: list[tuple[str, int]] = []
    if request.categories:
        months = max(1, min(4, count // 2))
        for offset, size in enumerate(_split(rng, count, [9] * months, 2)):
            current_year, current = year + (month - 1 + offset) // 12, (month - 1 + offset) % 12 + 1
            days += [
                date(current_year, current, day) for day in sorted(rng.sample(range(1, 29), size))
            ]
            name = style.words.calendar.months[current - 1]
            categories.append((f"{name} {current_year}", size))
    else:
        day = date(year, month, rng.randint(1, 28))
        for index in range(count):
            if index and not rng.chance(same_day):
                day += timedelta(days=rng.randint(1, 9))
            while day.weekday() == 6:
                day += timedelta(days=1)
            days.append(day)
    if request.runs and len(set(days)) == len(days):
        days[1] = days[0]
    return days, tuple(categories)


def _timetable(rng: Rng, style: _Style, request: _Request) -> _Sheet:
    words = style.words.timetable
    plan = rng.derive("plan")
    calendar = style.words.calendar
    if not request.school:
        domain = plan.weighted_choice((("courses", 1), ("bookings", 1)))
    elif request.double_row or request.runs:
        domain = "school"
    else:
        domain = plan.weighted_choice((("school", 3), ("courses", 2), ("bookings", 2)))
    names = calendar.weekdays if plan.chance(0.4) else calendar.weekdays_short
    columns: list[_Column] = [_Column(words.labels["time"])]
    if request.groups:
        rooms = plan.choice(words.rooms)
        for day in range(max(2, min(3, (request.cols - 1) // 2))):
            for room in rooms:
                columns.append(_Column(f"{calendar.weekdays_short[day]} {room}", names[day], room))
    else:
        columns += [_Column(names[day]) for day in range(max(2, min(6, request.cols - 1)))]
    width = len(columns) - 1
    pool = {"school": words.subjects, "courses": words.courses, "bookings": words.bookings}[domain]
    slot_count = max(
        _LUNCH_AFTER + 1 if request.double_row else 3 if request.runs else 2, min(10, request.rows)
    )
    length = 45 if domain == "school" else plan.choice((60, 90))
    if domain == "school":
        moment = plan.choice((465, 480))
    else:
        starts = [start for start in (540, 960, 1020) if start + slot_count * length <= _CLOSING]
        moment = plan.choice(starts or [540])
        slot_count = min(slot_count, (_CLOSING - moment) // length)
    lunch_after = _LUNCH_AFTER if request.double_row else None

    periods: list[tuple[str, int, int]] = []
    for slot in range(slot_count):
        periods.append(("slot", moment, moment + length))
        moment += length
        if domain == "school" and slot in (1, 3) and slot < slot_count - 1:
            pause = 20 if slot == 1 else 15
            periods.append(("break", moment, moment + pause))
            moment += pause
        if lunch_after is not None and slot == lunch_after - 1:
            periods += [("lunch", moment, moment + 45), ("lunch", moment + 45, moment + 90)]
            moment += 90

    days = [
        _day_plan(rng.derive("day", column), pool, slot_count, domain=domain, runs=request.runs)
        for column in range(width)
    ]
    if request.runs:
        if not days[0][0]:
            days[0][0] = rng.derive("run").choice(pool)
        days[0][1] = days[0][0]
    rows: list[tuple[_Content, ...]] = []
    run_rows: set[int] = set()
    double_row: tuple[int, str] | None = None
    slot = 0
    for kind, begin, end in periods:
        label = _text(style.times.span(begin, end))
        if kind == "slot":
            rows.append((label, *(_text(day[slot]) for day in days)))
            slot += 1
            continue
        if kind == "lunch":
            word = words.lunch
            if double_row is None:
                double_row = (len(rows), style.times.span(begin, begin + 90))
        else:
            word = words.breaks[1 if not run_rows else 0]
        run_rows.add(len(rows))
        rows.append((label, *([_text(word)] * width)))
    slots = {"week": str(plan.randint(2, 50))}
    if domain == "school":
        slots["grade"] = f"{plan.randint(5, 10)}{plan.choice('abc')}"
    return _Sheet(
        columns=tuple(columns),
        rows=tuple(rows),
        row_headers=plan.chance(0.5),
        run_columns=frozenset(range(1, width + 1)),
        run_rows=frozenset(run_rows),
        fixed_rows=frozenset(run_rows),
        notes=words.spans,
        blocks=words.blocks,
        note_columns=(1, width),
        double_row=double_row,
        slots=MappingProxyType(slots),
    )


#: The school lessons before the lunch break (about 12:30).
_LUNCH_AFTER: Final = 6
#: When the last course or booking of a day ends at the latest (22:00).
_CLOSING: Final = 22 * 60


def _day_plan(rng: Rng, pool: Sequence[str], slots: int, *, domain: str, runs: bool) -> list[str]:
    """What happens in each slot of one day ("" for nothing); some things take two slots."""
    twice = 0.5 if runs else 0.25
    day: list[str] = []
    if domain == "school":
        lessons = rng.randint(max(1, slots - 3), slots)
        while len(day) < lessons:
            subject = rng.choice(pool)
            double = len(day) + 2 <= lessons and rng.chance(twice)
            day += [subject, subject] if double else [subject]
        return day + [""] * (slots - len(day))
    while len(day) < slots:
        if not rng.chance(0.55):
            day.append("")
            continue
        course = rng.choice(pool)
        day += [course, course] if len(day) + 2 <= slots and rng.chance(twice) else [course]
    return day


def _measurements(rng: Rng, style: _Style, request: _Request) -> _Sheet:
    words = style.words.measurements
    labels, numbers = words.labels, style.numbers
    plan = rng.derive("plan")
    kind = plan.weighted_choice((("date", 4), ("time", 2), ("point", 4)))
    remarks = request.cols >= 3 and plan.chance(0.35)
    free = request.cols - 1 - int(remarks)
    least = 2 if request.notes else 1
    count = max(1, min(3, free // 2)) if request.groups else max(least, min(5, free))
    quantities = [
        words.quantities[i] for i in sorted(plan.sample(range(len(words.quantities)), count))
    ]
    row_labels, categories, first_day = _measurement_rows(plan, style, kind, request)
    missing = plan.choice((*style.words.missing, ""))

    columns: list[_Column] = [_Column(labels[kind])]
    for quantity in quantities:
        if request.groups:
            low, high = words.subs
            columns += [
                _Column(quantity.flat_min, quantity.group, low),
                _Column(quantity.flat_max, quantity.group, high),
            ]
        else:
            columns.append(_Column(quantity.label))
    if remarks:
        columns.append(_Column(labels["remarks"]))

    walks = [plan.randint(quantity.low, quantity.high) for quantity in quantities]
    rows: list[tuple[_Content, ...]] = []
    for index, label in enumerate(row_labels):
        cell_rng = rng.derive("row", index)
        cells: list[_Content] = [_text(label)]
        for position, quantity in enumerate(quantities):
            step = cell_rng.randint(-quantity.step, quantity.step)
            walks[position] = max(quantity.low, min(quantity.high, walks[position] + step))
            value = walks[position]
            readings = [value]
            if request.groups:
                spread = cell_rng.randint(0, quantity.step * 2)
                readings = [max(quantity.low, value - spread), min(quantity.high, value + spread)]
            for reading in readings:
                shown = (
                    missing if cell_rng.chance(0.04) else numbers.number(reading, quantity.places)
                )
                cells.append(_text(shown))
        if remarks:
            cells.append(_remark(cell_rng, style, request))
        rows.append(tuple(cells))
    values = len(columns) - 1 - int(remarks)
    return _Sheet(
        columns=tuple(columns),
        rows=tuple(rows),
        row_headers=plan.chance(0.8 if kind == "point" else 0.3),
        categories=categories,
        category_label=labels[{"date": "week", "time": "day", "point": "building"}[kind]],
        notes=_filled(rng.derive("spans"), style.language, words.spans),
        blocks=_filled(rng.derive("blocks"), style.language, words.blocks),
        note_columns=(1, values) if values >= 2 else None,
        slots=_dated(style, first_day),
    )


def _remark(rng: Rng, style: _Style, request: _Request) -> _Content:
    remarks = style.words.measurements.remarks
    if rng.chance(request.blocks):
        first, second = rng.sample(remarks, 2)
        return _blocks(para(first), para(second))
    return _text(rng.choice(remarks)) if rng.chance(0.25) else _EMPTY


def _measurement_rows(
    rng: Rng, style: _Style, kind: str, request: _Request
) -> tuple[list[str], tuple[tuple[str, int], ...], date]:
    """Row labels (dates, times or places), their groups (weeks, days, buildings) if
    asked, and the first day of the series."""
    words = style.words.measurements
    groups = max(1, min(4, request.rows // 3)) if request.categories else 1
    per_group = max(2, request.rows // groups)
    start = _random_date(rng)
    labels: list[str] = []
    categories: list[tuple[str, int]] = []
    if kind == "date" and request.categories:
        per_group = min(per_group, 7)
        monday = start - timedelta(days=start.weekday())
        start = monday
        for group in range(groups):
            first = monday + timedelta(weeks=group)
            labels += [style.dates.format(first + timedelta(days=i)) for i in range(per_group)]
            categories.append((words.week.format(n=first.isocalendar().week), per_group))
    elif kind == "date":
        step = rng.choice((1, 1, 2, 7))
        labels = [style.dates.format(start + timedelta(days=i * step)) for i in range(per_group)]
    elif kind == "time":
        step = rng.choice((60, 120))
        first_hour = rng.choice((360, 420, 480))
        per_group = min(per_group, (1380 - first_hour) // step)
        for group in range(groups):
            labels += [style.times.at(first_hour + i * step) for i in range(per_group)]
            categories.append((style.dates.format(start + timedelta(days=group)), per_group))
    else:
        per_group = min(per_group, len(words.points))
        for building in rng.sample(words.buildings, groups):
            labels += rng.sample(words.points, per_group)
            categories.append((building, per_group))
    return labels, tuple(categories) if request.categories else (), start


def _comparison(rng: Rng, style: _Style, request: _Request) -> _Sheet:
    words = style.words.comparison
    plan = rng.derive("plan")
    topic = plan.choice(words.topics)
    count = max(2, min(5, request.cols - 1))
    if topic.options:
        picked = sorted(plan.sample(range(len(topic.options)), count))
        options = [topic.options[i] for i in picked]
    else:
        options = _distinct(plan, lambda r: _pool(r, style.language, "org"), count)
    wanted = max(2, min(len(topic.features), request.rows))
    if request.categories:
        features = _features_by_area(plan, topic.features, wanted)
    else:
        picked = sorted(plan.sample(range(len(topic.features)), wanted))
        features = [topic.features[i] for i in picked]
    shared = [i for i, f in enumerate(features) if f.kind not in _DIFFERENT] or [len(features) - 1]
    same_rows: set[int] = set()
    if request.runs:
        same_rows = set(plan.sample(shared, min(len(shared), plan.randint(1, 2))))
    rows: list[tuple[_Content, ...]] = []
    run_rows: set[int] = set()
    for index, feature in enumerate(features):
        cell_rng = rng.derive("row", index)
        values = [_value(cell_rng, style, feature, words.included) for _ in options]
        if index in same_rows or (index in shared and cell_rng.chance(0.1)):
            same = _text(style.yes_no[0]) if feature.kind == "yes-no" else values[0]
            values = [same] * len(options)
        if any(a == b and not a.empty for a, b in itertools.pairwise(values)):
            run_rows.add(index)
        rows.append((_text(feature.label), *values))
    categories: list[tuple[str, int]] = []
    for feature in features:
        if categories and categories[-1][0] == feature.area:
            categories[-1] = (feature.area, categories[-1][1] + 1)
        else:
            categories.append((feature.area, 1))
    corner = words.labels["feature"] if plan.chance(0.6) else ""
    return _Sheet(
        columns=(_Column(corner), *(_Column(name, topic.group, name) for name in options)),
        rows=tuple(rows),
        row_headers=plan.chance(0.8),
        categories=tuple(categories) if request.categories else (),
        category_label=words.labels["category"],
        run_rows=frozenset(run_rows),
        notes=_filled(rng.derive("spans"), style.language, words.spans),
        blocks=_filled(rng.derive("blocks"), style.language, words.blocks),
        note_columns=(1, len(options)),
        slots=MappingProxyType({"topic": topic.topic}),
    )


#: Features in which options differ by nature (price, speed, weight): they are never
#: made equal across all options.
_DIFFERENT: Final = frozenset({"money", "quantity"})


def _features_by_area(rng: Rng, features: Sequence[Feature], wanted: int) -> list[Feature]:
    """Whole areas of ``features`` until ``wanted`` rows are reached, an area of at
    least two first, so that rows grouped by area have a group to merge."""
    areas: list[str] = []
    for feature in features:
        if feature.area not in areas:
            areas.append(feature.area)
    sizes = {area: sum(1 for feature in features if feature.area == area) for area in areas}
    order = rng.shuffled(areas)
    order.sort(key=lambda area: sizes[area] < 2)
    taken: list[str] = []
    for area in order:
        if sum(sizes[name] for name in taken) >= wanted:
            break
        taken.append(area)
    return [
        feature for area in areas if area in taken for feature in features if feature.area == area
    ]


def _ascii(name: str) -> str:
    folded = unicodedata.normalize("NFKD", name.translate(_FOLD))
    return "".join(char for char in folded.lower() if char.isascii() and char.isalnum())


def _contacts(rng: Rng, style: _Style, request: _Request) -> _Sheet:
    words = style.words.contacts
    labels = words.labels
    plan = rng.derive("plan")
    order = ("role", "dept", "room", "phone", "mail", "hours")
    optional = [key for key in order if key != "dept" or not request.categories]
    must = (
        *(("phone", "mail") if request.groups or request.notes else ()),
        *(("room",) if request.runs else ()),
    )
    chosen = _choose(plan, optional, request.cols - 1, must=must)
    keys = ["name", *(key for key in order if key in chosen)]
    count = max(2, min(request.rows, 20))
    firsts = plan.sample(words.first_names, count)
    lasts = plan.sample(words.surnames, count)
    surname_first = plan.chance(0.3)
    mail_host = plan.choice(MAIL_HOSTS)
    mail_form = plan.choice(("first.last", "f.last", "last"))
    extensions = plan.sample(range(100, 900), count)
    departments = 1 if count < 4 else plan.randint(2, min(4, count // 2))
    names = plan.sample(words.departments, departments)
    sizes = _split(plan, count, [count] * departments, 2)
    segments = _segments(sizes)

    columns: dict[str, list[_Content]] = {key: [] for key in keys}
    for index in range(count):
        cell_rng = rng.derive("row", index)
        first, last = firsts[index], lasts[index]
        shown = f"{last}, {first}" if surname_first else f"{first} {last}"
        if cell_rng.chance(0.1):
            shown = f"{cell_rng.choice(words.titles_of_people)} {shown}"
        if request.links and cell_rng.chance(0.5):
            target = f"https://intranet.example.com/team/{_ascii(first)}-{_ascii(last)}"
            name = _Content(inlines=(link(target, shown),))
        else:
            name = _text(shown)
        local = {
            "first.last": f"{_ascii(first)}.{_ascii(last)}",
            "f.last": f"{_ascii(first)[0]}.{_ascii(last)}",
            "last": _ascii(last),
        }[mail_form]
        hours = cell_rng.choice(words.hours)
        if cell_rng.chance(request.blocks):
            other = cell_rng.choice([value for value in words.hours if value != hours])
            hours_cell = _blocks(para(hours), para(other))
        else:
            hours_cell = _text(hours)
        values = {
            "name": name,
            "role": _text(cell_rng.choice(words.roles)),
            "dept": _text(names[segments[index]]),
            "room": _text(f"{cell_rng.randint(0, 3)}.{cell_rng.randint(1, 30):02d}"),
            "phone": _text(str(extensions[index])),
            "mail": _text(f"{local}@{mail_host}"),
            "hours": hours_cell,
        }
        for key in keys:
            columns[key].append(values[key])
    for key in ("room", "role"):
        if key in keys:
            force = request.runs and key == "room"
            _runs(rng.derive("runs", key), columns[key], segments, force=force)
    header = [_Column(labels[key]) for key in keys]
    reach = [key for key in ("phone", "mail", "hours") if key in keys]
    if request.groups and len(reach) >= 2:
        for key in reach:
            header[keys.index(key)] = _Column(labels[key], labels["reach"], labels[key])
    return _Sheet(
        columns=tuple(header),
        rows=tuple(zip(*(columns[key] for key in keys), strict=True)),
        row_headers=plan.chance(0.15),
        categories=tuple(zip(names, sizes, strict=True)) if request.categories else (),
        category_label=labels["category"],
        run_columns=frozenset(keys.index(key) for key in ("dept", "room", "role") if key in keys),
        notes=_filled(rng.derive("spans"), style.language, words.spans),
        blocks=_filled(rng.derive("blocks"), style.language, words.blocks),
        note_columns=_note_span(keys, ("room", "phone", "mail", "hours")),
    )


def _budget(rng: Rng, style: _Style, request: _Request) -> _Sheet:
    words = style.words.budget
    labels, numbers = words.labels, style.numbers
    plan = rng.derive("plan")
    year = plan.randint(2023, 2027)
    if request.groups:
        mode = "grouped"
    elif request.cols <= 2:
        mode = "years"
    else:
        mode = plan.weighted_choice((("plan-actual", 5), ("years", 3)))
    notes = request.cols >= (6 if mode == "grouped" else 4) and plan.chance(0.4)
    columns: list[_Column] = [_Column(labels["item"])]
    #: Which amount of a line each column shows: 0 is the plan; 1 to 4 vary around it.
    amounts_of: list[str | int] = ["item"]
    if mode == "plan-actual":
        extra = _choose(plan, ("variance", "share"), request.cols - 3 - int(notes))
        columns += [_Column(labels["plan"]), _Column(labels["actual"])]
        amounts_of += [0, 1]
        for key in ("variance", "share"):
            if key in extra:
                columns.append(_Column(labels[key]))
                amounts_of.append(key)
    elif mode == "years":
        count = max(2, min(4, request.cols - 1 - int(notes)))
        columns += [_Column(str(year - count + 1 + i)) for i in range(count)]
        amounts_of += list(range(count))
    else:
        for offset, shown in enumerate((str(year - 1), str(year))):
            for key, position in (("plan", 0), ("actual", 1)):
                columns.append(_Column(f"{labels[key]} {shown}", shown, labels[key]))
                amounts_of.append(2 * offset + position)
    if notes:
        columns.append(_Column(labels["notes"]))
        amounts_of.append("notes")

    wanted = plan.randint(2, min(3, max(2, request.rows // 2))) if request.categories else 1
    areas = [words.areas[i] for i in sorted(plan.sample(range(len(words.areas)), wanted))]
    sizes = _split(
        plan, request.rows, [len(items) for _, items in areas], 2 if request.categories else 1
    )
    places = 2 if plan.chance(0.25) else 0
    scale = 100 if places else 1
    lines: list[tuple[str, list[int]]] = []
    for area_index, ((_, items), size) in enumerate(zip(areas, sizes, strict=True)):
        for item in rng.derive("area", area_index).sample(items, size):
            line_rng = rng.derive("row", len(lines))
            base = line_rng.randint(5, 600) * 100
            lines.append(
                (item, [base, *(base * line_rng.randint(80, 125) // 1000 * 10 for _ in range(4))])
            )
    planned = sum(amounts[0] for _, amounts in lines)

    def cells(label: _Content, amounts: Sequence[int], note: _Content) -> tuple[_Content, ...]:
        shown: list[_Content] = []
        for what in amounts_of:
            if what == "item":
                shown.append(label)
            elif what == "notes":
                shown.append(note)
            elif what == "variance":
                shown.append(_text(numbers.money((amounts[1] - amounts[0]) * scale, places)))
            elif what == "share":
                shown.append(_text(numbers.percent(amounts[0] * 1000 // max(1, planned), 1)))
            else:
                shown.append(_text(numbers.money(amounts[cast(int, what)] * scale, places)))
        return tuple(shown)

    rows = [
        cells(_text(item), amounts, _budget_note(rng.derive("note", index), style, request))
        for index, (item, amounts) in enumerate(lines)
    ]
    totals = len(lines) >= 2 and plan.chance(0.55)
    if totals:
        sums = [sum(amounts[i] for _, amounts in lines) for i in range(5)]
        total = cells(_text(plan.choice(words.total)), sums, _EMPTY)
        rows.append(tuple(_accent(cell, "strong") for cell in total))
    numeric = [
        i for i, what in enumerate(amounts_of) if isinstance(what, int) or what == "variance"
    ]
    return _Sheet(
        columns=tuple(columns),
        rows=tuple(rows),
        row_headers=plan.chance(0.2),
        categories=tuple((name, size) for (name, _), size in zip(areas, sizes, strict=True))
        if request.categories
        else (),
        category_label=labels["category"],
        notes=_filled(rng.derive("spans"), style.language, words.spans),
        blocks=_filled(rng.derive("blocks"), style.language, words.blocks),
        note_columns=(numeric[-2], numeric[-1]) if len(numeric) == 2 else (numeric[1], numeric[-1]),
        totals=totals,
        slots=_dated(style, date(year, plan.randint(1, 12), 1)),
    )


def _budget_note(rng: Rng, style: _Style, request: _Request) -> _Content:
    notes = style.words.budget.notes
    if rng.chance(request.blocks):
        first, second = rng.sample(notes, 2)
        return _blocks(para(first), para(second))
    return _text(rng.choice(notes)) if rng.chance(0.35) else _EMPTY


def _tasks(rng: Rng, style: _Style, request: _Request) -> _Sheet:
    words = style.words.tasks
    labels, language = words.labels, style.language
    plan = rng.derive("plan")
    chosen = _choose(
        plan, ("no", "due", "status"), request.cols - 2, must=("due",) if request.notes else ()
    )
    keys = [*(key for key in ("no",) if key in chosen), "task", "owner"]
    keys += [key for key in ("due", "status") if key in chosen]
    count = max(2, min(request.rows, len(words.tasks)))
    tasks = plan.sample(words.tasks, count)
    groups = max(1, min(4, count // 2, plan.randint(2, 4))) if request.categories else 1
    sizes = _split(plan, count, [count] * groups, 2)
    topics = plan.sample(words.topics, groups)
    segments = _segments(sizes)
    first_due = _random_date(plan)
    columns: dict[str, list[_Content]] = {key: [] for key in keys}
    for index, task in enumerate(tasks):
        cell_rng = rng.derive("row", index)
        segment = segments[index]
        text = _fill(cell_rng, language, task)
        if not cell_rng.chance(request.blocks):
            task_cell = _text(text)
        elif cell_rng.chance(0.6):
            steps = _in_order(cell_rng, words.steps, cell_rng.randint(2, 3))
            filled = [_fill(cell_rng.derive("step", i), language, s) for i, s in enumerate(steps)]
            task_cell = _blocks(para(text), _list(cell_rng, filled))
        else:
            hint = _fill(cell_rng, language, cell_rng.choice(words.hint))
            task_cell = _blocks(para(text), para(hint))
        status = cell_rng.choice(words.statuses)
        if status == words.done and cell_rng.chance(0.15):
            status = f"{status} ✅"
        number = f"{segment + 1}.{segments[: index + 1].count(segment)}"
        values = {
            "no": _text(number if request.categories else str(index + 1)),
            "task": task_cell,
            "owner": _text(_pool(cell_rng, language, "person")),
            "due": _text(style.dates.format(first_due + timedelta(days=cell_rng.randint(3, 60)))),
            "status": _text(status),
        }
        for key in keys:
            columns[key].append(values[key])
    for key in ("owner", "due", "status"):
        if key in keys:
            force = request.runs and key == "owner"
            _runs(rng.derive("runs", key), columns[key], segments, force=force)
    return _Sheet(
        columns=tuple(_Column(labels[key]) for key in keys),
        rows=tuple(zip(*(columns[key] for key in keys), strict=True)),
        row_headers=plan.chance(0.1),
        categories=tuple(
            (words.agenda.format(n=group + 1, topic=topic), size)
            for group, (topic, size) in enumerate(zip(topics, sizes, strict=True))
        )
        if request.categories
        else (),
        category_label=labels["category"],
        run_columns=frozenset(keys.index(key) for key in ("owner", "due", "status") if key in keys),
        notes=_filled(rng.derive("spans"), language, words.spans),
        blocks=_filled(rng.derive("blocks"), language, words.blocks),
        note_columns=_note_span(keys, ("owner", "due", "status")),
    )


def _facts(rng: Rng, style: _Style, request: _Request) -> _Sheet:
    words = style.words.facts
    plan = rng.derive("plan")
    features = plan.choice(words.sets)
    count = max(2, min(len(features), request.rows))
    picked = [features[i] for i in sorted(plan.sample(range(len(features)), count))]
    first, second = plan.choice(words.header_pairs)
    free = style.words.events.free
    return _Sheet(
        columns=(_Column(first), _Column(second)),
        rows=tuple(
            (_text(feature.label), _value(rng.derive("row", i), style, feature, free))
            for i, feature in enumerate(picked)
        ),
        row_headers=plan.chance(0.6),
    )


_GENERATORS: Final[Mapping[Genre, _Generator]] = MappingProxyType(
    {
        "price-list": _price_list,
        "events": _events,
        "timetable": _timetable,
        "measurements": _measurements,
        "comparison": _comparison,
        "contacts": _contacts,
        "budget": _budget,
        "tasks": _tasks,
        "facts": _facts,
    }
)


def _genre_words(words: TableWords, genre: Genre) -> GenreWords:
    by_genre: dict[Genre, GenreWords] = {
        "price-list": words.price_list,
        "events": words.events,
        "timetable": words.timetable,
        "measurements": words.measurements,
        "comparison": words.comparison,
        "contacts": words.contacts,
        "budget": words.budget,
        "tasks": words.tasks,
        "facts": words.facts,
    }
    return by_genre[genre]


def _accented(rng: Rng, sheet: _Sheet) -> _Sheet:
    """Bold row labels in some tables, a stressed value here and there in others.

    Cells that may be merged with their neighbours are left alone, so that a
    run of equal values stays equal.
    """
    rows = [list(row) for row in sheet.rows]
    body = range(len(rows) - int(sheet.totals))
    if not sheet.row_headers and rng.chance(0.15):
        for index in body:
            rows[index][0] = _accent(rows[index][0], "strong")
    if rng.chance(0.25):
        candidates = [
            (index, column)
            for index in body
            if index not in sheet.run_rows
            for column in range(1, len(rows[index]))
            if column not in sheet.run_columns and rows[index][column].inlines
        ]
        for index, column in rng.sample(candidates, min(len(candidates), rng.randint(1, 2))):
            rows[index][column] = _accent(rows[index][column], rng.choice(("strong", "emphasis")))
    return replace(sheet, rows=tuple(tuple(row) for row in rows))


# --------------------------------------------------------------------------
# Checks
# --------------------------------------------------------------------------


def _has_text(cell: TableCell) -> bool:
    return any(inline_text(run).strip() for run in iter_inline_runs(cell_blocks(cell)))


def has_merged_cells(table: Table) -> bool:
    """Whether some cell of ``table`` spans more than one row or column."""
    return any(placed.cell.rowspan > 1 or placed.cell.colspan > 1 for placed in table.grid().cells)


def table_problems(table: Table, *, covered_rows_allowed: bool = False) -> list[str]:
    """Why ``table`` breaks the rules of the module docstring; empty if it keeps them.

    Every row and every column needs a cell with text anchored in it. With
    ``covered_rows_allowed``, a row without any cell of its own passes if a row
    span with text covers it.
    """
    grid = table.grid()
    problems: list[str] = []
    if not MIN_SIZE <= grid.n_rows <= MAX_ROWS:
        problems.append(f"{grid.n_rows} rows; a table has {MIN_SIZE} to {MAX_ROWS}")
    if not MIN_SIZE <= grid.n_cols <= MAX_COLS:
        problems.append(f"{grid.n_cols} columns; a table has {MIN_SIZE} to {MAX_COLS}")
    with_text = [placed for placed in grid.cells if _has_text(placed.cell)]
    own_rows = {placed.row for placed in with_text}
    own_cols = {placed.col for placed in with_text}
    anchored = {placed.row for placed in grid.cells}
    for row in range(grid.n_rows):
        if row in own_rows:
            continue
        if row in anchored or not covered_rows_allowed:
            problems.append(f"row {row} has no cell with text of its own")
        elif not any(p.row < row < p.row + p.cell.rowspan for p in with_text):
            problems.append(f"row {row} is covered only by empty cells")
    problems += [
        f"column {col} has no cell with text of its own"
        for col in range(grid.n_cols)
        if col not in own_cols
    ]
    return problems


# --------------------------------------------------------------------------
# Layout and merges
# --------------------------------------------------------------------------

type _HeaderForm = Literal["none", "row", "grouped"]
type _CategoryForm = Literal["none", "column", "rows"]
type _RowKind = Literal["header", "body", "category", "totals"]

#: How a simple table shows the groups of its rows, if its sheet has any: not
#: at all, as a first column repeating the group's name, or as a row naming it.
_CATEGORY_FORMS: Final[tuple[tuple[_CategoryForm, int], ...]] = (
    ("none", 2),
    ("column", 1),
    ("rows", 1),
)


@dataclass(frozen=True, slots=True)
class _Layout:
    header: _HeaderForm
    categories: _CategoryForm
    row_headers: bool
    empty_corner: bool = False
    """With a two-level header: the cell over the first column is merged and left empty."""


@dataclass(frozen=True, slots=True)
class _Cell:
    content: _Content
    header: bool
    rowspan: int = 1
    colspan: int = 1


@dataclass(slots=True)
class _Grid:
    """A table being laid out: every position holds its cell, or None if a span covers it."""

    slots: list[list[_Cell | None]]
    kinds: list[_RowKind]
    sheet_rows: list[int | None]
    offset: int
    """The grid column of the sheet's first column (1 with a category column)."""

    @property
    def n_rows(self) -> int:
        return len(self.slots)

    @property
    def n_cols(self) -> int:
        return len(self.slots[0])

    def copy(self) -> _Grid:
        slots = [list(row) for row in self.slots]
        return _Grid(slots, list(self.kinds), list(self.sheet_rows), self.offset)

    def cell(self, row: int, col: int) -> _Cell | None:
        """The cell at a position if it is still unmerged; None if it is covered or merged."""
        found = self.slots[row][col]
        return found if found is not None and found.rowspan == found.colspan == 1 else None

    def free(self, row: int, col: int, height: int, width: int) -> bool:
        if row + height > self.n_rows or col + width > self.n_cols:
            return False
        return all(
            self.cell(r, c) is not None
            for r in range(row, row + height)
            for c in range(col, col + width)
        )

    def merge(
        self, row: int, col: int, height: int, width: int, content: _Content | None = None
    ) -> bool:
        """Merge a rectangle of unmerged cells into its top-left one; False if it cannot."""
        if height * width < 2 or not self.free(row, col, height, width):
            return False
        anchor = self.cell(row, col)
        assert anchor is not None
        shown = anchor.content if content is None else content
        for r in range(row, row + height):
            for c in range(col, col + width):
                self.slots[r][c] = None
        self.slots[row][col] = _Cell(shown, anchor.header, height, width)
        return True

    def row_of(self, sheet_row: int) -> int:
        return self.sheet_rows.index(sheet_row)

    def body_rows(self) -> list[int]:
        return [row for row, kind in enumerate(self.kinds) if kind == "body"]

    def table(self) -> Table:
        return Table(
            type="table",
            rows=tuple(
                TableRow(
                    cells=tuple(
                        cell.content.cell(
                            header=cell.header, rowspan=cell.rowspan, colspan=cell.colspan
                        )
                        for cell in row
                        if cell is not None
                    )
                )
                for row in self.slots
            ),
        )


def _header_rows(header: _HeaderForm) -> int:
    return {"none": 0, "row": 1, "grouped": 2}[header]


def _height(sheet: _Sheet, layout: _Layout) -> int:
    category_rows = len(sheet.categories) if layout.categories == "rows" else 0
    return _header_rows(layout.header) + category_rows + len(sheet.rows)


def _fit(layout: _Layout, sheet: _Sheet) -> _Layout:
    """``layout`` with whatever this sheet cannot carry dropped."""
    if layout.header == "grouped" and not any(column.group for column in sheet.columns):
        layout = replace(layout, header="row", empty_corner=False)
    if not sheet.categories:
        layout = replace(layout, categories="none")
    if layout.categories == "column" and len(sheet.columns) >= MAX_COLS:
        layout = replace(layout, categories="none")
    if layout.categories == "rows" and _height(sheet, layout) > MAX_ROWS:
        layout = replace(layout, categories="none")
    return layout


def _lay_out(sheet: _Sheet, layout: _Layout) -> _Grid:
    """The sheet as a grid of unmerged cells, with header, category and totals rows in place."""
    with_column = layout.categories == "column"
    offset = int(with_column)
    width = len(sheet.columns) + offset
    lead = [sheet.category_label] if with_column else []
    grid = _Grid([], [], [], offset)

    def add(
        kind: _RowKind, cells: Sequence[_Content], headers: Sequence[bool], row: int | None
    ) -> None:
        grid.slots.append([_Cell(c, h) for c, h in zip(cells, headers, strict=True)])
        grid.kinds.append(kind)
        grid.sheet_rows.append(row)

    if layout.header == "row":
        labels = [*lead, *(column.label for column in sheet.columns)]
        add("header", [_text(label) for label in labels], [True] * width, None)
    elif layout.header == "grouped":
        top = [*lead, *(column.group or column.label for column in sheet.columns)]
        bottom = [""] * offset + [column.sub if column.group else "" for column in sheet.columns]
        add("header", [_text(label) for label in top], [True] * width, None)
        add("header", [_text(label) for label in bottom], [True] * width, None)
    body = len(sheet.rows) - int(sheet.totals)
    groups = sheet.categories or (("", body),)
    if sum(count for _, count in groups) != body:
        raise ValueError("the categories of a sheet must cover its body rows exactly")
    headers = [layout.row_headers] * (offset + 1) + [False] * (len(sheet.columns) - 1)
    index = 0
    for label, count in groups:
        if layout.categories == "rows":
            add("category", [_bold(label), *[_EMPTY] * (width - 1)], [False] * width, None)
        for _ in range(count):
            add("body", [*[_text(label)] * offset, *sheet.rows[index]], headers, index)
            index += 1
    if sheet.totals:
        add("totals", [*[_EMPTY] * offset, *sheet.rows[index]], headers, index)
    return grid


type _Merge = Callable[[Rng, _Grid, _Sheet, _Layout], bool]


def _group_header(rng: Rng, grid: _Grid, sheet: _Sheet, layout: _Layout) -> bool:
    del rng
    merged = False
    if grid.offset:
        merged |= grid.merge(0, 0, 2, 1)
    columns = sheet.columns
    index = 0
    while index < len(columns):
        group = columns[index].group
        end = index
        while group is not None and end + 1 < len(columns) and columns[end + 1].group == group:
            end += 1
        col = index + grid.offset
        if group is None:
            empty = layout.empty_corner and col == 0
            merged |= grid.merge(0, col, 2, 1, _EMPTY if empty else None)
        elif end > index:
            merged |= grid.merge(0, col, 1, end - index + 1)
        index = end + 1
    return merged


def _category_column(rng: Rng, grid: _Grid, sheet: _Sheet, layout: _Layout) -> bool:
    del rng, layout
    merged = False
    first = 0
    for _, count in sheet.categories:
        merged |= grid.merge(grid.row_of(first), 0, count, 1)
        first += count
    if sheet.totals:
        row = grid.row_of(len(sheet.rows) - 1)
        label = grid.slots[row][1]
        if label is not None:
            grid.merge(row, 0, 1, 2, label.content)
    return merged


def _category_rows(rng: Rng, grid: _Grid, sheet: _Sheet, layout: _Layout) -> bool:
    del rng, sheet, layout
    merged = False
    for row, kind in enumerate(grid.kinds):
        if kind == "category":
            merged |= grid.merge(row, 0, 1, grid.n_cols)
    return merged


def _runs_in(grid: _Grid, positions: Sequence[tuple[int, int]]) -> list[list[tuple[int, int]]]:
    """Maximal stretches of neighbouring ``positions`` whose unmerged cells show the same text."""
    runs: list[list[tuple[int, int]]] = []
    for position in positions:
        cell = grid.cell(*position)
        if cell is None or cell.content.empty:
            runs.append([])
            continue
        previous = runs[-1] if runs else []
        last = grid.cell(*previous[-1]) if previous else None
        if last is not None and last.content == cell.content:
            previous.append(position)
        else:
            runs.append([position])
    return [run for run in runs if len(run) >= 2]


def _column_runs(rng: Rng, grid: _Grid, sheet: _Sheet, layout: _Layout) -> bool:
    del rng, layout
    merged = False
    for column in sorted(sheet.run_columns):
        col = column + grid.offset
        stretch: list[tuple[int, int]] = []
        for row, kind in enumerate([*grid.kinds, "header"]):
            if kind == "body":
                stretch.append((row, col))
                continue
            for run in _runs_in(grid, stretch):
                merged |= grid.merge(run[0][0], col, len(run), 1)
            stretch = []
    return merged


def _row_runs(rng: Rng, grid: _Grid, sheet: _Sheet, layout: _Layout) -> bool:
    del rng, layout
    merged = False
    for sheet_row in sorted(sheet.run_rows):
        row = grid.row_of(sheet_row)
        positions = [(row, col) for col in range(grid.offset + 1, grid.n_cols)]
        for run in _runs_in(grid, positions):
            merged |= grid.merge(row, run[0][1], 1, len(run))
    return merged


def _rectangles(
    grid: _Grid,
    sheet: _Sheet,
    span: tuple[int, int],
    heights: Sequence[int],
    widths: Sequence[int],
) -> list[tuple[int, int, int, int]]:
    """Free rectangles of body rows within the columns of ``span``, fixed rows and
    a lunch slot over two rows left out."""
    first, last = span
    special = {grid.row_of(row) for row in sheet.fixed_rows}
    if sheet.double_row is not None:
        special |= {grid.row_of(sheet.double_row[0]), grid.row_of(sheet.double_row[0]) + 1}
    body = set(grid.body_rows()) - special
    found: list[tuple[int, int, int, int]] = []
    for row in sorted(body):
        for height in heights:
            if not all(r in body for r in range(row, row + height)):
                continue
            for width in widths:
                for col in range(first, last - width + 2):
                    if grid.free(row, col, height, width):
                        found.append((row, col, height, width))
    return found


def _note_range(grid: _Grid, sheet: _Sheet) -> tuple[int, int] | None:
    if sheet.note_columns is None:
        return None
    first, last = sheet.note_columns
    return first + grid.offset, last + grid.offset


def _note(rng: Rng, grid: _Grid, sheet: _Sheet, layout: _Layout) -> bool:
    del layout
    span = _note_range(grid, sheet)
    if span is None or not sheet.notes:
        return False
    first, last = span
    places = _rectangles(grid, sheet, span, (1,), range(2, last - first + 2))
    full = [place for place in places if place[3] == last - first + 1]
    if not places:
        return False
    row, col, height, width = rng.choice(full if full and rng.chance(0.6) else places)
    return grid.merge(row, col, height, width, _text(rng.choice(sheet.notes)))


def _block(rng: Rng, grid: _Grid, sheet: _Sheet, layout: _Layout) -> bool:
    del layout
    span = _note_range(grid, sheet)
    if span is None or not sheet.blocks:
        return False
    first, last = span
    places = _rectangles(grid, sheet, span, (2, 3), range(2, last - first + 2))
    if not places:
        return False
    row, col, height, width = rng.choice(places)
    return grid.merge(row, col, height, width, _text(rng.choice(sheet.blocks)))


def _empty(rng: Rng, grid: _Grid, sheet: _Sheet, layout: _Layout) -> bool:
    del layout
    span = _note_range(grid, sheet)
    if span is None:
        columns = sorted(sheet.run_columns)
        if not columns:
            return False
        span = (columns[0] + grid.offset, columns[-1] + grid.offset)
    places = _rectangles(grid, sheet, span, (1, 2), (1, 2))
    places = [place for place in places if place[2] * place[3] >= 2]
    blank = [
        place
        for place in places
        if all(
            (cell := grid.cell(r, c)) is not None and cell.content.empty
            for r in range(place[0], place[0] + place[2])
            for c in range(place[1], place[1] + place[3])
        )
    ]
    if not places:
        return False
    row, col, height, width = rng.choice(blank or places)
    return grid.merge(row, col, height, width, _EMPTY)


def _double_row(rng: Rng, grid: _Grid, sheet: _Sheet, layout: _Layout) -> bool:
    del rng, layout
    if sheet.double_row is None:
        return False
    sheet_row, label = sheet.double_row
    row = grid.row_of(sheet_row)
    if grid.kinds[row : row + 2] != ["body", "body"]:
        return False
    values = grid.offset + 1
    if not grid.free(row, grid.offset, 2, grid.n_cols - grid.offset):
        return False
    return grid.merge(row, grid.offset, 2, 1, _text(label)) and grid.merge(
        row, values, 2, grid.n_cols - values
    )


_MERGES: Final[Mapping[MergeKind, _Merge]] = MappingProxyType(
    {
        "group-header": _group_header,
        "category-column": _category_column,
        "category-rows": _category_rows,
        "column-runs": _column_runs,
        "row-runs": _row_runs,
        "note": _note,
        "block": _block,
        "empty": _empty,
        "double-row": _double_row,
    }
)


_ATTEMPTS: Final = 6


def _apply(
    rng: Rng, grid: _Grid, sheet: _Sheet, layout: _Layout, kind: MergeKind, covered: bool
) -> _Grid | None:
    """``grid`` with merge ``kind`` applied, or None if it finds nothing to merge.

    A merge that would break a rule of the module docstring (a note taking the
    only text of a column, say) is drawn again, a few times, elsewhere.
    """
    for attempt in range(_ATTEMPTS):
        candidate = grid.copy()
        if not _MERGES[kind](rng.derive("attempt", attempt), candidate, sheet, layout):
            return None
        if not table_problems(candidate.table(), covered_rows_allowed=covered):
            return candidate
    return None


# --------------------------------------------------------------------------
# One table
# --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _Built:
    table: Table
    genre: Genre
    slots: Mapping[str, str]
    merges: frozenset[MergeKind] = frozenset()
    """The merges that found something to merge."""


def _shape(rng: Rng, *, max_rows: int, max_cols: int, min_rows: int) -> tuple[int, int]:
    low, high = rng.weighted_choice([((low, high), weight) for low, high, weight in ROW_BUCKETS])
    rows = max(min_rows, min(rng.randint(low, high), max_rows))
    return rows, min(rng.weighted_choice(COLUMN_WEIGHTS), max_cols)


def _body_cap(header: _HeaderForm, categories: _CategoryForm) -> int:
    """Body rows a sheet may have, so that header, category and totals rows still fit."""
    return MAX_ROWS - _header_rows(header) - (4 if categories == "rows" else 0) - 1


def _usable(grid: _Grid, layout: _Layout, sheet: _Sheet) -> tuple[_Grid, _Layout]:
    """A table without a header row needs text in every column; if it lacks some, it gets one."""
    if layout.header == "none" and table_problems(grid.table()):
        layout = replace(layout, header="row")
        return _lay_out(sheet, layout), layout
    return grid, layout


def _require(table: Table, *, covered_rows_allowed: bool = False) -> Table:
    problems = table_problems(table, covered_rows_allowed=covered_rows_allowed)
    if problems:
        raise RuntimeError(f"generated table breaks the table rules: {problems}")
    return table


def _simple(rng: Rng, language: Language, genre: Genre | None, *, school: bool = True) -> _Built:
    plan = rng.derive("simple")
    kind = genre if genre is not None else plan.choice(GENRES)
    header: _HeaderForm = "row" if plan.chance(HEADER_ROW_SHARE[kind]) else "none"
    categories = plan.weighted_choice(_CATEGORY_FORMS)
    rows, cols = _shape(
        plan,
        max_rows=_body_cap(header, categories),
        max_cols=MAX_COLS - int(categories == "column"),
        min_rows=1,
    )
    request = _Request(
        rows=rows,
        cols=cols,
        groups=plan.chance(0.2),
        categories=categories != "none",
        runs=plan.chance(0.3),
        blocks=BLOCK_CELL_SHARE if plan.chance(BLOCK_TABLE_SHARE) else 0.0,
        links=plan.chance(LINK_TABLE_SHARE),
        school=school,
    )
    style = _style(rng.derive("style"), language)
    sheet = _GENERATORS[kind](rng.derive("sheet"), style, request)
    sheet = _accented(rng.derive("accent"), sheet)
    layout = _fit(_Layout(header, categories, sheet.row_headers), sheet)
    grid, layout = _usable(_lay_out(sheet, layout), layout, sheet)
    return _Built(_require(grid.table()), kind, sheet.slots)


def _merged(
    rng: Rng,
    language: Language,
    genre: Genre | None,
    featured: MergeKind | None,
    *,
    school: bool = True,
) -> _Built:
    plan = rng.derive("merged")
    if genre is None:
        candidates: list[Genre] = [
            kind
            for kind in GENRES
            if GENRE_MERGES[kind] and (featured is None or featured in GENRE_MERGES[kind])
        ]
        genre = plan.choice(candidates)
    allowed = GENRE_MERGES[genre]
    if not allowed:
        raise ValueError(f"a {genre} table has nothing to merge")
    if featured is None:
        featured = plan.choice(
            [kind for kind in MERGE_KINDS if kind in allowed and kind != "double-row"]
        )
    elif featured not in allowed:
        raise ValueError(f"a {genre} table cannot have merge {featured!r}")
    merges = {featured}
    for kind in MERGE_KINDS:
        if (
            kind in allowed
            and kind not in (featured, "double-row")
            and plan.chance(EXTRA_MERGE_SHARE)
        ):
            merges.add(kind)
    if merges >= _GROUPED_ROWS:
        merges.discard("category-rows" if featured != "category-rows" else "category-column")

    grouped = "group-header" in merges
    labelled = bool(merges & _COMMON_MERGES) or plan.chance(HEADER_ROW_SHARE[genre])
    header: _HeaderForm = "grouped" if grouped else "row" if labelled else "none"
    categories: _CategoryForm = (
        "column" if "category-column" in merges else "rows" if "category-rows" in merges else "none"
    )
    rows, cols = _shape(
        plan,
        max_rows=_body_cap(header, categories),
        max_cols=MAX_COLS - int(categories == "column"),
        min_rows=2,
    )
    request = _Request(
        rows=rows,
        cols=cols,
        groups=grouped,
        categories=categories != "none",
        runs=bool(merges & {"column-runs", "row-runs"}),
        notes=bool(merges & _COMMON_MERGES),
        double_row="double-row" in merges,
        blocks=BLOCK_CELL_SHARE if plan.chance(BLOCK_TABLE_SHARE) else 0.0,
        links=plan.chance(LINK_TABLE_SHARE),
        school=school,
    )
    style = _style(rng.derive("style"), language)
    sheet = _GENERATORS[genre](rng.derive("sheet"), style, request)
    sheet = _accented(rng.derive("accent"), sheet)
    corner = grouped and plan.chance(0.3)
    layout = _fit(_Layout(header, categories, sheet.row_headers, corner), sheet)
    grid, layout = _usable(_lay_out(sheet, layout), layout, sheet)

    structure: list[MergeKind] = [kind for kind in _STRUCTURE if kind in merges]
    rest: list[MergeKind] = [
        kind for kind in _MERGE_ORDER if kind in merges and kind not in (*structure, featured)
    ]
    order: list[MergeKind] = [*structure, *([] if featured in structure else [featured]), *rest]
    applied: set[MergeKind] = set()
    for kind in order:
        covered = "double-row" in applied or kind == "double-row"
        merged = _apply(rng.derive("merge", kind), grid, sheet, layout, kind, covered)
        if merged is not None:
            grid = merged
            applied.add(kind)
    for kind in FALLBACK_MERGES:
        if applied:
            break
        if kind in allowed:
            covered = "double-row" in applied
            merged = _apply(rng.derive("fallback", kind), grid, sheet, layout, kind, covered)
            if merged is not None:
                grid = merged
                applied.add(kind)
    table = _require(grid.table(), covered_rows_allowed="double-row" in applied)
    if not has_merged_cells(table):
        raise RuntimeError(f"a {genre} table found nothing to merge")
    return _Built(table, genre, sheet.slots, frozenset(applied))


def simple_table(rng: Rng, language: Language, *, genre: Genre | None = None) -> Table:
    """One table without merged cells (every span is 1), in ``language``.

    ``genre`` picks the kind of table; by default it is drawn. Sizes run from
    2 x 2 to 30 x 8, most tables being small; most have a header row, some
    header cells in the first column, a minority neither.
    """
    return _simple(rng, language, genre).table


def merged_table(
    rng: Rng,
    language: Language,
    *,
    genre: Genre | None = None,
    featured: MergeKind | None = None,
) -> Table:
    """One table with at least one merged cell, in ``language``.

    ``featured`` is the merge the table is built around (by default one its
    kind allows, never the rare ``double-row``); others are added now and then.
    ``genre`` must allow ``featured`` (see :data:`GENRE_MERGES`); by default it
    is drawn among those that do. A table with a note, a block or merged empty
    cells always has a header row: what a note stands for is named by the
    labels of the columns it covers.
    """
    return _merged(rng, language, genre, featured).table


# --------------------------------------------------------------------------
# Documents around tables
# --------------------------------------------------------------------------

type LanguagePlan = Literal["de", "en", "mixed"]
type ProseAmount = Literal["light", "sections", "report"]

LANGUAGE_PLANS: Final[tuple[tuple[LanguagePlan, int], ...]] = (("de", 2), ("en", 2), ("mixed", 1))
#: How many tables a document has.
TABLE_COUNTS: Final = ((1, 35), (2, 30), (3, 20), (4, 15))
#: How much prose surrounds the tables: an introduction and a few sentences
#: (``light``), two to five sections of running text as well (``sections``), or
#: a report with eight to sixteen such sections (``report``), which is long.
PROSE_AMOUNTS: Final[tuple[tuple[ProseAmount, int], ...]] = (
    ("light", 62),
    ("sections", 28),
    ("report", 10),
)
HEADING_SHARE: Final = 0.5
#: Share of documents with two or more tables in which two follow each other
#: with nothing between them.
ADJACENT_SHARE: Final = 0.3
TITLE_STYLE_SHARE: Final = 0.5
PLAIN_TYPOGRAPHY_SHARE: Final = 0.15
CLOSING_SHARE: Final = 0.5
#: Share of tables with a heading of their own that also get an introducing
#: sentence. A table without a heading always gets one, unless the plan puts it
#: directly after the table before it.
TABLE_INTRO_SHARE: Final = 0.7
#: Share of the further tables of a document of the same kind as its main one.
SAME_GENRE_SHARE: Final = 0.45
#: The kinds of table that stand together in one document: a price list next to
#: a comparison or a product sheet, a timetable next to events and contacts.
RELATED: Final[Mapping[Genre, tuple[Genre, ...]]] = MappingProxyType(
    {
        "price-list": ("price-list", "comparison", "facts"),
        "events": ("events", "timetable", "contacts", "facts"),
        "timetable": ("timetable", "events", "contacts"),
        "measurements": ("measurements", "facts", "tasks"),
        "comparison": ("comparison", "price-list", "budget", "facts"),
        "contacts": ("contacts", "tasks", "events"),
        "budget": ("budget", "tasks", "comparison"),
        "tasks": ("tasks", "budget", "contacts"),
        "facts": ("facts", "price-list", "contacts", "comparison"),
    }
)

_PROSE_SECTIONS: Final[Mapping[ProseAmount, tuple[int, int]]] = MappingProxyType(
    {"light": (0, 0), "sections": (2, 5), "report": (8, 16)}
)
_PARAGRAPHS: Final[Mapping[ProseAmount, tuple[int, int]]] = MappingProxyType(
    {"light": (1, 1), "sections": (2, 4), "report": (2, 5)}
)
_SENTENCES: Final[Mapping[ProseAmount, tuple[int, int]]] = MappingProxyType(
    {"light": (1, 3), "sections": (3, 7), "report": (4, 8)}
)
_SPAN_COUNTS: Final = ((0, 5), (1, 3), (2, 1))
_SPAN_KINDS: Final[tuple[tuple[SpanKind, int], ...]] = (
    ("emphasis", 6),
    ("strong", 6),
    ("strong-emphasis", 2),
    ("link", 3),
)
_EMOJI_RATES: Final = ((0.0, 3), (1 / 12, 1))


@dataclass(frozen=True, slots=True)
class TableSpec:
    """One table of a document: its kind, and whether (and around which merge) it merges cells."""

    genre: Genre
    merged: bool = False
    featured: MergeKind | None = None
    school: bool = True
    """Whether a timetable may be a school's (see :class:`_Request`)."""


@dataclass(frozen=True, slots=True)
class TableDocumentPlan:
    """The shape of a document whose point is its tables."""

    language: LanguagePlan
    first_language: Language
    """The language of the title and the introduction."""
    prose: ProseAmount
    tables: int
    headings: bool
    """Each table gets a heading of its own."""
    adjacent: int | None
    """Tables ``adjacent`` and ``adjacent + 1`` follow each other with nothing between them."""
    title_style: bool
    plain_typography: bool
    closing: bool
    emoji_rate: float


def plan_table_document(rng: Rng) -> TableDocumentPlan:
    language = rng.weighted_choice(LANGUAGE_PLANS)
    tables = rng.weighted_choice(TABLE_COUNTS)
    adjacent = rng.below(tables - 1) if tables >= 2 and rng.chance(ADJACENT_SHARE) else None
    return TableDocumentPlan(
        language=language,
        first_language=language if language != "mixed" else rng.choice(LANGUAGES),
        prose=rng.weighted_choice(PROSE_AMOUNTS),
        tables=tables,
        headings=rng.chance(HEADING_SHARE),
        adjacent=adjacent,
        title_style=rng.chance(TITLE_STYLE_SHARE),
        plain_typography=rng.chance(PLAIN_TYPOGRAPHY_SHARE),
        closing=rng.chance(CLOSING_SHARE),
        emoji_rate=rng.weighted_choice(_EMOJI_RATES),
    )


def table_genres(rng: Rng, count: int, primary: Genre, position: int = 0) -> tuple[Genre, ...]:
    """Kinds of the ``count`` tables of a document: ``primary`` at ``position``, the
    others often the same kind and otherwise one that goes with it (see :data:`RELATED`)."""
    return tuple(
        primary
        if index == position or rng.derive("genre", index).chance(SAME_GENRE_SHARE)
        else rng.derive("genre", index).choice(RELATED[primary])
        for index in range(count)
    )


def _build(rng: Rng, language: Language, spec: TableSpec) -> _Built:
    if spec.merged:
        return _merged(rng, language, spec.genre, spec.featured, school=spec.school)
    return _simple(rng, language, spec.genre, school=spec.school)


def _paragraph(rng: Rng, text: str) -> Paragraph:
    span_count = rng.weighted_choice(_SPAN_COUNTS)
    return Paragraph(
        type="paragraph",
        inlines=format_text(rng, text, span_count=span_count, kinds=_SPAN_KINDS, href=href),
    )


class _Writer:
    """Prose around the tables: headings that never repeat, a template for a
    sentence about the tables used at most once per document, and running
    text dealt from the document's ``decks``."""

    def __init__(self, plan: TableDocumentPlan, decks: Decks) -> None:
        self.plan = plan
        self.decks = decks
        self.headings: set[str] = set()
        self.used: set[str] = set()
        self.languages: set[Language] = set()

    def heading(self, rng: Rng, language: Language, draw: Callable[[Rng], str]) -> str:
        """A heading ``draw`` gives that this document does not have yet.

        Once the draws keep repeating headings the document has (a genre has
        six to eight table headings), the last one drawn is numbered on ("…,
        Teil 2") as an outline numbers a second part, so the writer never
        runs out (ADR 0021, finding 7).
        """
        text = ""
        for attempt in range(_MAX_DRAWS):
            text = draw(rng.derive("draw", attempt))
            if text not in self.headings:
                self.headings.add(text)
                return text
        number = 2
        while (numbered := f"{text}, {continuation_word(language)} {number}") in self.headings:
            number += 1
        self.headings.add(numbered)
        return numbered

    def templates(
        self,
        rng: Rng,
        language: Language,
        templates: Sequence[str],
        count: int,
        slots: Mapping[str, str],
    ) -> list[str]:
        """Up to ``count`` sentences from those of ``templates`` not used in this document yet."""
        fresh = [template for template in rng.shuffled(templates) if template not in self.used]
        self.used.update(fresh[:count])
        return [
            _fill(rng.derive("template", index), language, template, slots, capitalize=True)
            for index, template in enumerate(fresh[:count])
        ]

    def paragraph(self, rng: Rng, language: Language, sentences: Sequence[str]) -> Paragraph:
        self.languages.add(language)
        return _paragraph(rng.derive("format"), " ".join(sentences))

    def running_text(self, rng: Rng, language: Language) -> Paragraph:
        low, high = _SENTENCES[self.plan.prose]
        count = rng.randint(max(2, low), max(2, high))
        texts = [
            sentence(
                rng.derive("sentence", i),
                language,
                emoji_rate=self.plan.emoji_rate,
                decks=self.decks,
            )
            for i in range(count)
        ]
        return self.paragraph(rng, language, texts)


def _title(rng: Rng, language: Language, built: _Built) -> str:
    words = _genre_words(WORDS[language], built.genre)
    titles = words.titles
    if built.genre == "timetable" and "grade" in built.slots:
        titles = WORDS[language].timetable.school_titles
    return _fill(rng, language, rng.choice(titles), built.slots, capitalize=True)


def _intro(
    rng: Rng, writer: _Writer, language: Language, built: _Built, *, notes: int
) -> Paragraph:
    words = _genre_words(WORDS[language], built.genre)
    texts = writer.templates(rng.derive("intro"), language, words.intros, 1, built.slots)
    texts += writer.templates(
        rng.derive("notes"), language, WORDS[language].notes, notes, built.slots
    )
    if not texts:
        texts = [sentence(rng.derive("fallback"), language)]
    return writer.paragraph(rng, language, texts)


def _section_languages(rng: Rng, plan: TableDocumentPlan) -> tuple[Language, ...]:
    if plan.language != "mixed":
        return (plan.language,) * plan.tables
    other: Language = "en" if plan.first_language == "de" else "de"
    rest: list[Language] = [
        other if rng.derive("section", index).chance(0.5) else plan.first_language
        for index in range(1, plan.tables)
    ]
    return (plan.first_language, *rest)


def _prose_after(rng: Rng, plan: TableDocumentPlan) -> list[int]:
    """How many prose sections stand before the first table (entry 0) and after each table."""
    low, high = _PROSE_SECTIONS[plan.prose]
    counts = [0] * (plan.tables + 1)
    places = [p for p in range(plan.tables + 1) if plan.adjacent is None or p != plan.adjacent + 1]
    for index in range(rng.randint(low, high)):
        counts[rng.derive("place", index).choice(places)] += 1
    return counts


def _prose_section(rng: Rng, writer: _Writer, language: Language) -> list[Block]:
    title = writer.heading(rng.derive("heading"), language, lambda r: section_title(r, language))
    low, high = _PARAGRAPHS[writer.plan.prose]
    paragraphs = [
        writer.running_text(rng.derive("paragraph", i), language)
        for i in range(rng.randint(low, high))
    ]
    return [heading(2, title), *paragraphs]


def _table_blocks(
    rng: Rng,
    writer: _Writer,
    language: Language,
    built: _Built,
    *,
    heading_level: int | None,
    intro: bool,
) -> list[Block]:
    blocks: list[Block] = []
    if heading_level is not None:
        words = _genre_words(WORDS[language], built.genre)

        def draw(r: Rng) -> str:
            return _fill(r, language, r.choice(words.headings), built.slots, capitalize=True)

        text = writer.heading(rng.derive("heading"), language, draw)
        blocks.append(heading(heading_level, text))
    if intro:
        blocks.append(
            _intro(rng.derive("intro"), writer, language, built, notes=int(rng.chance(0.3)))
        )
    blocks.append(built.table)
    return blocks


def compose_table_document(
    rng: Rng, plan: TableDocumentPlan, specs: Sequence[TableSpec]
) -> DocTree:
    """A document of ``plan`` with one table per spec, in order.

    A title, an introduction, then each table, with its own heading if the
    plan says so and usually a sentence or two before it; prose sections
    between tables if the plan asks for more prose; and perhaps a closing
    paragraph. In a mixed document, the title and introduction are in one
    language and each table section in either; both languages always occur in
    the prose.
    """
    if len(specs) != plan.tables:
        raise ValueError(f"the plan has {plan.tables} tables, but {len(specs)} were specified")
    languages = _section_languages(rng.derive("languages"), plan)
    built = [_build(rng.derive("table", i), languages[i], spec) for i, spec in enumerate(specs)]
    writer = _Writer(plan, Decks(rng.derive("decks")))
    first = plan.first_language
    blocks: list[Block] = [heading(1, _title(rng.derive("title"), first, built[0]))]
    blocks.append(_intro(rng.derive("intro"), writer, first, built[0], notes=rng.randint(1, 2)))
    prose = _prose_after(rng.derive("prose"), plan)

    def prose_sections(place: int) -> None:
        for index in range(prose[place]):
            section_rng = rng.derive("section", place, index)
            language = first if plan.language != "mixed" else section_rng.choice(LANGUAGES)
            blocks.extend(_prose_section(section_rng, writer, language))

    prose_sections(0)
    for index, table in enumerate(built):
        joined = plan.adjacent is not None and index == plan.adjacent + 1
        section_rng = rng.derive("table-section", index)
        blocks.extend(
            _table_blocks(
                section_rng,
                writer,
                languages[index],
                table,
                heading_level=2 if plan.headings and not joined else None,
                intro=not joined and (not plan.headings or section_rng.chance(TABLE_INTRO_SHARE)),
            )
        )
        prose_sections(index + 1)

    missing: list[Language] = [
        language
        for language in LANGUAGES
        if plan.language == "mixed" and language not in writer.languages
    ]
    closing_rng = rng.derive("closing")
    if plan.closing or missing:
        language = missing[0] if missing else languages[-1]
        notes = writer.templates(
            closing_rng, language, WORDS[language].notes, closing_rng.randint(1, 2), {}
        )
        blocks.append(
            writer.paragraph(closing_rng, language, notes or [sentence(closing_rng, language)])
        )
    tree = DocTree(
        schema_version="1", blocks=tuple(blocks), render=RenderHints(title_style=plan.title_style)
    )
    return _plain(tree) if plan.plain_typography else tree


def table_section(
    rng: Rng,
    language: Language,
    spec: TableSpec,
    *,
    heading_level: int | None = 2,
    intro: bool = True,
    avoid: Collection[str] = (),
) -> tuple[Block, ...]:
    """The blocks for one table in any document: an optional heading at
    ``heading_level``, an optional introducing paragraph, and the table.

    The heading's text is none of ``avoid``, so a caller that composes a
    document from several sections passes the heading texts it already has.
    """
    plan = plan_table_document(rng.derive("plan"))
    writer = _Writer(plan, Decks(rng.derive("decks")))
    writer.headings.update(avoid)
    built = _build(rng.derive("table"), language, spec)
    blocks = _table_blocks(
        rng.derive("section"), writer, language, built, heading_level=heading_level, intro=intro
    )
    return tuple(blocks)


def _plain(tree: DocTree) -> DocTree:
    """``tree`` with all text typed as on a plain keyboard (see ``plain_typography``)."""

    def walk(node: Any) -> Any:
        if isinstance(node, dict):
            fields = cast(dict[str, Any], node)
            if fields.get("type") == "text":
                return {**fields, "text": plain_typography(cast(str, fields["text"]))}
            return {key: walk(value) for key, value in fields.items()}
        if isinstance(node, list):
            return [walk(item) for item in cast(list[Any], node)]
        return node

    return DocTree.model_validate(walk(tree.model_dump(mode="json")))
