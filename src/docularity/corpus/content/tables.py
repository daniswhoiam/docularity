"""Number, date and time formats for generated tables, and the shape of their vocabulary.

People who make tables have habits: one writes "1.250,00 €", another "1250 EUR";
one writes dates as "03.02.2026", another as "3. Februar 2026". A table keeps
its habits from the first row to the last, so every table draws one
:class:`NumberStyle`, :class:`DateStyle` and :class:`TimeStyle` and formats all
of its cells with them. A column that mixed conventions would be a defect of
the document, not a test of an engine.

The words themselves (column labels, products, courses, notes) are in
:mod:`.tables_de` and :mod:`.tables_en`, one :class:`TableWords` per language.
Templates there may use the slots of the sentence pools (``{person}``,
``{month}``, ``{org}``); everything else is literal text. All text was written
for docularity and is MIT-licensed like the rest of the generator.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from types import MappingProxyType
from typing import Final, Literal

from docularity.corpus.content import Language
from docularity.corpus.content.stress import EN_DASH, NBSP, NNBSP
from docularity.rng import Rng

MINUS_SIGN: Final = "\u2212"
"""The typographic minus, which some tables use for negative amounts."""

_NUMBER_THEN_WORD: Final = re.compile(r"(?<=\d) (?=[^\W\d_]|°|%)")


def labels(**values: str) -> Mapping[str, str]:
    """An immutable mapping of column keys to header labels."""
    return MappingProxyType(values)


# --------------------------------------------------------------------------
# Numbers
# --------------------------------------------------------------------------


def _grouped(whole: int, separator: str, group_from: int) -> str:
    digits = str(whole)
    if not separator or whole < group_from:
        return digits
    groups: list[str] = []
    while digits:
        groups.insert(0, digits[-3:])
        digits = digits[:-3]
    return separator.join(groups)


@dataclass(frozen=True, slots=True)
class NumberStyle:
    """How one table writes numbers, amounts of money and percentages."""

    decimal: str
    group: str
    """Thousands separator; empty for none."""
    group_from: int
    """The smallest number that gets a thousands separator (1000 or 10000)."""
    unit_space: str
    """Between a number and its unit, and between an amount and its currency."""
    minus: str
    currency: str
    currency_first: bool
    percent_space: str

    def number(self, value: int, places: int = 0) -> str:
        """``value / 10**places`` written out: ``number(123450, 2)`` is "1.234,50" in German."""
        whole, fraction = divmod(abs(value), 10**places)
        text = _grouped(whole, self.group, self.group_from)
        if places:
            text += self.decimal + str(fraction).rjust(places, "0")
        return (self.minus if value < 0 else "") + text

    def quantity(self, value: int, places: int, unit: str) -> str:
        return f"{self.number(value, places)}{self.unit_space}{unit}"

    def money(self, amount: int, places: int = 2) -> str:
        """An amount in minor units (``places=2``) or in whole units (``places=0``)."""
        number = self.number(abs(amount), places)
        sign = self.minus if amount < 0 else ""
        if self.currency_first:
            gap = "" if len(self.currency) == 1 else self.unit_space
            return f"{sign}{self.currency}{gap}{number}"
        return f"{sign}{number}{self.unit_space}{self.currency}"

    def percent(self, value: int, places: int = 0) -> str:
        return f"{self.number(value, places)}{self.percent_space}%"

    def spaced(self, text: str) -> str:
        """``text`` with this style's space between a number and the word or unit after it."""
        return _NUMBER_THEN_WORD.sub(self.unit_space, text)


def number_style(rng: Rng, language: Language) -> NumberStyle:
    """The number habits of one table."""
    if language == "de":
        unit_space = rng.weighted_choice([(NBSP, 4), (" ", 5), (NNBSP, 1)])
        currency, first = rng.weighted_choice(
            [(("€", False), 7), (("EUR", False), 2), (("EUR", True), 1)]
        )
        return NumberStyle(
            decimal=",",
            group=rng.weighted_choice([(".", 6), (NNBSP, 1), ("", 2)]),
            group_from=rng.weighted_choice([(1000, 2), (10000, 1)]),
            unit_space=unit_space,
            minus=rng.weighted_choice([("-", 3), (MINUS_SIGN, 1)]),
            currency=currency,
            currency_first=first,
            percent_space=rng.weighted_choice([(unit_space, 3), ("", 1)]),
        )
    unit_space = rng.weighted_choice([(" ", 6), (NBSP, 3), (NNBSP, 1)])
    currency, first = rng.weighted_choice([(("€", True), 4), (("£", True), 4), (("EUR", False), 1)])
    return NumberStyle(
        decimal=".",
        group=rng.weighted_choice([(",", 7), ("", 2)]),
        group_from=rng.weighted_choice([(1000, 3), (10000, 1)]),
        unit_space=unit_space,
        minus=rng.weighted_choice([("-", 3), (MINUS_SIGN, 1)]),
        currency=currency,
        currency_first=first,
        percent_space=rng.weighted_choice([("", 5), (unit_space, 1)]),
    )


# --------------------------------------------------------------------------
# Dates and times
# --------------------------------------------------------------------------

type DatePattern = Literal[
    "dd.mm.yyyy", "d.m.yyyy", "d. month yyyy", "dd.mm.", "wd, dd.mm.",
    "d month yyyy", "dd/mm/yyyy", "yyyy-mm-dd", "wd d mon",
]  # fmt: skip

_DATE_PATTERNS: Final[Mapping[Language, tuple[tuple[DatePattern, int], ...]]] = MappingProxyType(
    {
        "de": (
            ("dd.mm.yyyy", 5),
            ("d.m.yyyy", 2),
            ("d. month yyyy", 3),
            ("dd.mm.", 2),
            ("wd, dd.mm.", 2),
            ("yyyy-mm-dd", 1),
        ),
        "en": (("d month yyyy", 5), ("dd/mm/yyyy", 3), ("yyyy-mm-dd", 2), ("wd d mon", 2)),
    }
)


@dataclass(frozen=True, slots=True)
class Calendar:
    """Month and weekday names of one language, Monday first."""

    months: tuple[str, ...]
    months_short: tuple[str, ...]
    weekdays: tuple[str, ...]
    weekdays_short: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class DateStyle:
    """How one table writes dates."""

    pattern: DatePattern
    space: str
    """After the day in "3. Februar 2026" and "3 February 2026"."""
    calendar: Calendar

    def format(self, day: date) -> str:
        d, m, y = day.day, day.month, day.year
        month = self.calendar.months[m - 1]
        weekday = self.calendar.weekdays_short[day.weekday()]
        match self.pattern:
            case "dd.mm.yyyy":
                return f"{d:02d}.{m:02d}.{y}"
            case "d.m.yyyy":
                return f"{d}.{m}.{y}"
            case "d. month yyyy":
                return f"{d}.{self.space}{month} {y}"
            case "dd.mm.":
                return f"{d:02d}.{m:02d}."
            case "wd, dd.mm.":
                return f"{weekday}, {d:02d}.{m:02d}."
            case "d month yyyy":
                return f"{d}{self.space}{month} {y}"
            case "dd/mm/yyyy":
                return f"{d:02d}/{m:02d}/{y}"
            case "yyyy-mm-dd":
                return f"{y}-{m:02d}-{d:02d}"
            case "wd d mon":
                return f"{weekday} {d} {self.calendar.months_short[m - 1]}"


def date_style(rng: Rng, language: Language, calendar: Calendar) -> DateStyle:
    return DateStyle(
        pattern=rng.weighted_choice(_DATE_PATTERNS[language]),
        space=rng.weighted_choice([(" ", 3), (NBSP, 1)]),
        calendar=calendar,
    )


type TimePattern = Literal["hh:mm", "h:mm", "h.mm", "h:mm am", "h.mm am"]

MINUTES_PER_DAY: Final = 24 * 60

_TIME_PATTERNS: Final[Mapping[Language, tuple[tuple[TimePattern, int], ...]]] = MappingProxyType(
    {
        "de": (("hh:mm", 4), ("h:mm", 3), ("h.mm", 1)),
        "en": (("hh:mm", 3), ("h:mm", 2), ("h:mm am", 2), ("h.mm am", 1)),
    }
)


@dataclass(frozen=True, slots=True)
class TimeStyle:
    """How one table writes times of day and time ranges."""

    pattern: TimePattern
    dash: str
    """Between the two ends of a range: an en dash, spaced or not, or a hyphen."""
    suffix: str
    """After a single time: " Uhr" in some German tables, else empty."""

    def clock(self, minutes: int) -> str:
        """The time ``minutes`` after midnight. A time past the end of the day is
        refused: no clock shows "25:00", and a schedule that reaches it is wrong."""
        if not 0 <= minutes < MINUTES_PER_DAY:
            raise ValueError(f"{minutes} minutes after midnight is not a time of day")
        hour, minute = divmod(minutes, 60)
        match self.pattern:
            case "hh:mm":
                return f"{hour:02d}:{minute:02d}"
            case "h:mm":
                return f"{hour}:{minute:02d}"
            case "h.mm":
                return f"{hour}.{minute:02d}"
            case "h:mm am" | "h.mm am":
                separator = ":" if self.pattern == "h:mm am" else "."
                twelve = hour % 12 or 12
                return f"{twelve}{separator}{minute:02d} {'pm' if hour >= 12 else 'am'}"

    def at(self, minutes: int) -> str:
        return self.clock(minutes) + self.suffix

    def span(self, start: int, end: int) -> str:
        return f"{self.clock(start)}{self.dash}{self.clock(end)}"


def time_style(rng: Rng, language: Language) -> TimeStyle:
    pattern = rng.weighted_choice(_TIME_PATTERNS[language])
    suffix = f"{NBSP}Uhr" if language == "de" and rng.chance(0.3) else ""
    dash = rng.weighted_choice([(EN_DASH, 6), (f" {EN_DASH} ", 2), ("-", 2)])
    return TimeStyle(pattern=pattern, dash=dash, suffix=suffix)


# --------------------------------------------------------------------------
# The shape of the vocabulary
# --------------------------------------------------------------------------

type ValueKind = Literal[
    "money", "money-or-free", "quantity", "count", "yes-no", "choice", "code", "dimensions",
    "date", "time", "date-range", "person", "org", "codename", "link",
]  # fmt: skip


@dataclass(frozen=True, slots=True)
class Feature:
    """A row of a comparison or fact table: its label and how its values are drawn.

    ``low`` and ``high`` bound the value (in minor units of ``places`` decimals
    for amounts and quantities); ``unit`` follows a quantity or count;
    ``choices`` are the values of a ``choice`` (or the link texts of a
    ``link``). ``area`` groups the rows of a comparison ("Kosten").
    """

    label: str
    kind: ValueKind
    low: int = 0
    high: int = 0
    places: int = 0
    unit: str = ""
    choices: tuple[str, ...] = ()
    area: str = ""


@dataclass(frozen=True, slots=True)
class Item:
    """A line of a price list: name, pack size or unit, price range in cents."""

    name: str
    unit: str
    low: int
    high: int


@dataclass(frozen=True, slots=True)
class Shop:
    """One kind of shop: its article number prefix, its product groups, and
    the words a note in list form uses (allergens, colours, plant traits)."""

    prefix: str
    groups: tuple[tuple[str, tuple[Item, ...]], ...]
    extras_lead: str
    extras: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Quantity:
    """A measured quantity: its column label, its labels as a min/max pair,
    and the range (in units of ``places`` decimals) a reading falls in."""

    label: str
    group: str
    flat_min: str
    flat_max: str
    low: int
    high: int
    places: int
    step: int


@dataclass(frozen=True, slots=True)
class ComparisonTopic:
    """Something to decide between: the options and the rows they are compared on."""

    topic: str
    options: tuple[str, ...]
    """Option names; empty means the options are organisations from the pools."""
    group: str
    features: tuple[Feature, ...]


@dataclass(frozen=True, slots=True)
class GenreWords:
    """What every kind of table has: document titles, section headings,
    sentences introducing a table, column labels and the notes that may stand
    for several cells of a row (``spans``) or of a block of rows (``blocks``)."""

    titles: tuple[str, ...]
    headings: tuple[str, ...]
    intros: tuple[str, ...]
    labels: Mapping[str, str]
    spans: tuple[str, ...]
    blocks: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class PriceListWords(GenreWords):
    shops: tuple[Shop, ...]
    notes: tuple[str, ...]
    long_notes: tuple[str, ...]
    vat: int
    """Percent added to a net price to give the gross price."""


@dataclass(frozen=True, slots=True)
class EventWords(GenreWords):
    topics: tuple[str, ...]
    venues: tuple[str, ...]
    free: tuple[str, ...]
    booking: tuple[str, ...]
    programme: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class TimetableWords(GenreWords):
    school_titles: tuple[str, ...]
    """Titles of a school timetable, with ``{grade}`` for the class."""
    subjects: tuple[str, ...]
    courses: tuple[str, ...]
    bookings: tuple[str, ...]
    rooms: tuple[tuple[str, str], ...]
    breaks: tuple[str, ...]
    lunch: str


@dataclass(frozen=True, slots=True)
class MeasurementWords(GenreWords):
    quantities: tuple[Quantity, ...]
    points: tuple[str, ...]
    buildings: tuple[str, ...]
    week: str
    """Template for a week label, with ``{n}`` for its number."""
    remarks: tuple[str, ...]
    subs: tuple[str, str]
    """Labels under a quantity's group header: minimum, maximum."""


@dataclass(frozen=True, slots=True)
class ComparisonWords(GenreWords):
    topics: tuple[ComparisonTopic, ...]
    included: tuple[str, ...]
    """What a price of zero is called ("inklusive", "included")."""


@dataclass(frozen=True, slots=True)
class ContactWords(GenreWords):
    first_names: tuple[str, ...]
    surnames: tuple[str, ...]
    titles_of_people: tuple[str, ...]
    roles: tuple[str, ...]
    departments: tuple[str, ...]
    hours: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class BudgetWords(GenreWords):
    areas: tuple[tuple[str, tuple[str, ...]], ...]
    notes: tuple[str, ...]
    total: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class TaskWords(GenreWords):
    tasks: tuple[str, ...]
    steps: tuple[str, ...]
    statuses: tuple[str, ...]
    done: str
    topics: tuple[str, ...]
    agenda: str
    """Template for an agenda item, with ``{n}`` and ``{topic}``."""
    hint: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class FactWords(GenreWords):
    sets: tuple[tuple[Feature, ...], ...]
    header_pairs: tuple[tuple[str, str], ...]


@dataclass(frozen=True, slots=True)
class TableWords:
    """All words for the tables of one language."""

    language: Language
    calendar: Calendar
    notes: tuple[str, ...]
    """Sentences about a table that fit any kind of table."""
    yes_no: tuple[tuple[str, str], ...]
    missing: tuple[str, ...]
    """What a cell shows for a value that is missing."""
    price_list: PriceListWords
    events: EventWords
    timetable: TimetableWords
    measurements: MeasurementWords
    comparison: ComparisonWords
    contacts: ContactWords
    budget: BudgetWords
    tasks: TaskWords
    facts: FactWords
