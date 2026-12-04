"""Text for generated documents: original German and English prose.

Sentences come from templates with slots (``{person}``, ``{obj.acc}``,
``{date}``) that are filled from per-language vocabularies, so documents do
not read as the same few sentences repeated. Everything is drawn from an
:class:`~docularity.rng.Rng`, never from the stdlib ``random`` module.

All text in this package was written for docularity and is MIT-licensed like
the rest of the generator; none of it is copied from books, websites or
datasets.
"""

from __future__ import annotations

import re
import string
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final, Literal

from docularity.corpus.content import english, german
from docularity.corpus.content.deal import Decks
from docularity.corpus.content.stress import EMOJI
from docularity.rng import Rng

type Language = Literal["de", "en"]
type SlotProvider = Callable[[Rng], object]

LANGUAGES: Final[tuple[Language, ...]] = ("de", "en")

#: Share of sentences drawn from the Markdown stress templates.
MARKDOWN_SENTENCE_RATE: Final = 1 / 40

_FORMATTER: Final = string.Formatter()
_WORD: Final = re.compile(r"[^\W\d_]+")
_MAX_REDRAWS: Final = 20


@dataclass(frozen=True, slots=True)
class LanguagePool:
    """Everything the generator needs to write text in one language."""

    code: Language
    templates: tuple[str, ...]
    markdown_templates: tuple[str, ...]
    section_titles: tuple[str, ...]
    title_templates: tuple[str, ...]
    function_words: frozenset[str]
    slots: Mapping[str, SlotProvider]


def _pick[T](pool: Sequence[T]) -> Callable[[Rng], T]:
    def provider(rng: Rng) -> T:
        return rng.choice(pool)

    return provider


POOLS: Final[Mapping[Language, LanguagePool]] = MappingProxyType(
    {
        "de": LanguagePool(
            code="de",
            templates=german.TEMPLATES,
            markdown_templates=german.MARKDOWN_TEMPLATES,
            section_titles=german.SECTION_TITLES,
            title_templates=german.TITLE_TEMPLATES,
            function_words=frozenset(german.FUNCTION_WORDS),
            slots=MappingProxyType(
                {
                    "person": german.person,
                    "titled": german.titled,
                    "org": _pick(german.ORGANISATIONS),
                    "city": _pick(german.CITIES),
                    "month": _pick(german.MONTHS),
                    "season": _pick(german.SEASONS),
                    "team": _pick(german.TEAMS),
                    "obj": _pick(german.OBJECTS),
                    "act": _pick(german.ACTIVITIES),
                    "venue": _pick(german.VENUES),
                    "dish": _pick(german.DISHES),
                    "product": _pick(german.PRODUCTS),
                    "codename": _pick(german.CODENAMES),
                    "date": german.date,
                    "time": german.time,
                    "qty": german.quantity,
                    "gram": german.grams,
                    "light": german.light_weight,
                    "distance": german.distance,
                    "money": german.money,
                    "count": german.count,
                    "few": german.few,
                    "crowd": german.crowd,
                    "pct": german.percent,
                    "year": german.year,
                    "quarter": german.quarter,
                    "para": german.section,
                    "page_range": german.page_range,
                    "quote": german.quote,
                    "headline": german.headline,
                }
            ),
        ),
        "en": LanguagePool(
            code="en",
            templates=english.TEMPLATES,
            markdown_templates=english.MARKDOWN_TEMPLATES,
            section_titles=english.SECTION_TITLES,
            title_templates=english.TITLE_TEMPLATES,
            function_words=frozenset(english.FUNCTION_WORDS),
            slots=MappingProxyType(
                {
                    "person": english.person,
                    "titled": english.titled,
                    "org": _pick(english.ORGANISATIONS),
                    "city": _pick(english.CITIES),
                    "month": _pick(english.MONTHS),
                    "season": _pick(english.SEASONS),
                    "team": _pick(english.TEAMS),
                    "obj": _pick(english.OBJECTS),
                    "act": _pick(english.ACTIVITIES),
                    "venue": _pick(english.VENUES),
                    "dish": _pick(english.DISHES),
                    "product": _pick(english.PRODUCTS),
                    "codename": _pick(english.CODENAMES),
                    "date": english.date,
                    "time": english.time,
                    "qty": english.quantity,
                    "gram": english.grams,
                    "light": english.light_weight,
                    "distance": english.distance,
                    "money": english.money,
                    "count": english.count,
                    "few": english.few,
                    "crowd": english.crowd,
                    "pct": english.percent,
                    "year": english.year,
                    "quarter": english.quarter,
                    "para": english.section,
                    "page_range": english.page_range,
                    "quote": english.quote,
                    "headline": english.headline,
                }
            ),
        ),
    }
)


def template_slots(template: str) -> tuple[str, ...]:
    """Slot names used by ``template``, in order of first use (``obj.acc`` -> ``obj``)."""
    names: list[str] = []
    for _, field, _, _ in _FORMATTER.parse(template):
        if field is None:
            continue
        name = field.split(".", 1)[0]
        if name not in names:
            names.append(name)
    return tuple(names)


def _provider(pool: LanguagePool, name: str) -> tuple[str, SlotProvider]:
    """The base slot name and its provider. ``city2`` is a second, different city."""
    base = name.removesuffix("2") if name.endswith("2") else name
    try:
        return base, pool.slots[base]
    except KeyError:
        raise ValueError(f"unknown slot {name!r} for language {pool.code!r}") from None


def fill(template: str, pool: LanguagePool, rng: Rng) -> str:
    """Fill every slot of ``template``. A slot used twice gets the same value."""
    values: dict[str, object] = {}
    for name in template_slots(template):
        base, provider = _provider(pool, name)
        rivals = [values[other] for other in (base, f"{base}2") if other in values]
        value = provider(rng)
        for _ in range(_MAX_REDRAWS):
            if value not in rivals:
                break
            value = provider(rng)
        values[name] = value
    return template.format_map(values)


def _capitalize_first(text: str) -> str:
    if text and text[0].islower():
        return text[0].upper() + text[1:]
    return text


def sentence(
    rng: Rng,
    language: Language,
    *,
    emoji_rate: float = 0.0,
    markdown_rate: float = MARKDOWN_SENTENCE_RATE,
    decks: Decks | None = None,
) -> str:
    """One sentence of running text, ending in punctuation (and maybe an emoji).

    With ``decks`` (one per document) the templates are dealt (see
    :mod:`.deal`), so a document says a template again only after it has said
    every other one; without, each is drawn independently.
    """
    pool = POOLS[language]
    use_markdown = rng.chance(markdown_rate)
    templates = pool.markdown_templates if use_markdown else pool.templates
    if decks is None:
        template = rng.choice(templates)
    else:
        template = decks.draw(("markdown" if use_markdown else "prose", language), templates)
    text = _capitalize_first(fill(template, pool, rng))
    if rng.chance(emoji_rate):
        text = f"{text} {rng.choice(EMOJI)}"
    return text


def section_title(rng: Rng, language: Language) -> str:
    pool = POOLS[language]
    return _capitalize_first(fill(rng.choice(pool.section_titles), pool, rng))


def document_title(rng: Rng, language: Language) -> str:
    pool = POOLS[language]
    return _capitalize_first(fill(rng.choice(pool.title_templates), pool, rng))


def language_scores(text: str) -> dict[Language, int]:
    """How many function words of each language ``text`` contains."""
    words = _WORD.findall(text.lower())
    return {
        code: sum(1 for word in words if word in POOLS[code].function_words) for code in LANGUAGES
    }


def detect_language(text: str) -> Language | None:
    """The language of a run of generated text, or None if it is undecidable.

    This only has to work for this generator's own pools: every template
    carries more function words of its language than of the other, and every
    slot value at least as many (the tests prove both), so every paragraph
    written in one language is detected as that language.
    """
    scores = language_scores(text)
    if scores["de"] > scores["en"]:
        return "de"
    if scores["en"] > scores["de"]:
        return "en"
    return None
