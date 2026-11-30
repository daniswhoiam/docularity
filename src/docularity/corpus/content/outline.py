"""Headings and sentences for documents built around their outline.

Manuals, specifications, house rules and staff handbooks have headings at
every depth, and what a heading says depends on where it sits: a chapter is
"Wartung", a section below it "Wartungsplan", a detail heading further down
"Reinigung des Luftfilters". The vocabulary is organised accordingly:

* chapters, in the order a document of the genre puts them, each with the
  sections that belong under it (:func:`outline_chapter`,
  :func:`chapter_sections`);
* tiers for headings drawn without a chapter in mind (:func:`outline_heading`):
  ``chapter`` and ``section`` from any chapter; ``detail``, specific headings,
  half of them built from a genre's own templates around the things it is
  about (``{part}``), half shared by every genre ("Ausnahmen", "Ansprechperson:
  Dr. Weiß"); ``long``, headings of ten words or more.

Templates are filled with :func:`docularity.corpus.content.fill`, so every
slot of the prose pools (people, places, dates, money) is available, plus
``{part}``, ``{device}`` and ``{system}``. Everything is drawn from an
:class:`~docularity.rng.Rng`.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping, Sequence
from types import MappingProxyType
from typing import Final, Literal

from docularity.corpus.content import (
    LANGUAGES,
    POOLS,
    Language,
    LanguagePool,
    SlotProvider,
    fill,
    outline_english,
    outline_german,
)
from docularity.corpus.content.outline_model import GENRES, Genre, OutlineVocabulary, Phrase
from docularity.corpus.content.stress import NBSP, plain_typography
from docularity.rng import Rng

type Tier = Literal["chapter", "section", "detail", "long"]

TIERS: Final[tuple[Tier, ...]] = ("chapter", "section", "detail", "long")

VOCABULARIES: Final[Mapping[Language, OutlineVocabulary]] = MappingProxyType(
    {"de": outline_german.VOCABULARY, "en": outline_english.VOCABULARY}
)

#: Share of detail and long headings drawn from the genre's own templates;
#: the rest come from those every genre shares.
GENRE_HEADING_SHARE: Final = 0.5
#: Share of sentences drawn from the genre's own templates.
GENRE_SENTENCE_SHARE: Final = 0.6

_WORD: Final = re.compile(r"\w+")


def _pick(values: Sequence[Phrase]) -> SlotProvider:
    def provider(rng: Rng) -> Phrase:
        return rng.choice(values)

    return provider


def _pool(language: Language, genre: Genre) -> LanguagePool:
    """The prose pool of ``language`` with the genre's own slots added."""
    base = POOLS[language]
    vocabulary = VOCABULARIES[language]
    words = vocabulary.genres[genre]
    return LanguagePool(
        code=language,
        templates=words.sentences + vocabulary.sentences,
        markdown_templates=(),
        section_titles=words.sections,
        title_templates=words.titles,
        function_words=base.function_words,
        slots=MappingProxyType(
            {
                **base.slots,
                "part": _pick(words.parts),
                "device": _pick(vocabulary.devices),
                "system": _pick(vocabulary.systems),
            }
        ),
    )


_POOLS: Final[Mapping[tuple[Language, Genre], LanguagePool]] = MappingProxyType(
    {(language, genre): _pool(language, genre) for language in LANGUAGES for genre in GENRES}
)


def outline_pool(language: Language, genre: Genre) -> LanguagePool:
    """The pool the outline templates of ``genre`` are filled from."""
    return _POOLS[(language, genre)]


def _capitalized(text: str) -> str:
    if text and text[0].islower():
        return text[0].upper() + text[1:]
    return text


def _fill(rng: Rng, template: str, language: Language, genre: Genre) -> str:
    return _capitalized(fill(template, _POOLS[(language, genre)], rng))


def _filled(rng: Rng, templates: Sequence[str], language: Language, genre: Genre) -> str:
    return _fill(rng, rng.choice(templates), language, genre)


def chapter_count(genre: Genre) -> int:
    """How many chapters ``genre`` has (the same in every language)."""
    return len(VOCABULARIES[LANGUAGES[0]].genres[genre].chapters)


def outline_title(rng: Rng, language: Language, genre: Genre) -> str:
    """The title of a document of ``genre`` ("Hausordnung für das Rathaus")."""
    return _filled(rng, VOCABULARIES[language].genres[genre].titles, language, genre)


def outline_chapter(rng: Rng, language: Language, genre: Genre, position: int) -> str:
    """The heading of chapter ``position`` of ``genre``."""
    chapter = VOCABULARIES[language].genres[genre].chapters[position]
    return _fill(rng, chapter.title, language, genre)


def chapter_sections(rng: Rng, language: Language, genre: Genre, position: int) -> tuple[str, ...]:
    """The section headings of chapter ``position`` of ``genre``, in random order."""
    sections = VOCABULARIES[language].genres[genre].chapters[position].sections
    return tuple(_fill(rng, template, language, genre) for template in rng.shuffled(sections))


def outline_heading(rng: Rng, language: Language, genre: Genre, tier: Tier) -> str:
    """One heading text of ``tier``, without any numbering, drawn without a chapter in mind."""
    vocabulary = VOCABULARIES[language]
    words = vocabulary.genres[genre]
    if tier == "chapter":
        templates = tuple(chapter.title for chapter in words.chapters)
    elif tier == "section":
        templates = words.sections
    elif tier == "detail":
        templates = words.details if rng.chance(GENRE_HEADING_SHARE) else vocabulary.details
    elif rng.chance(GENRE_HEADING_SHARE):
        templates = words.long_headings
    else:
        templates = vocabulary.long_headings
    return _filled(rng, templates, language, genre)


def outline_sentence(rng: Rng, language: Language, genre: Genre) -> str:
    """One sentence that belongs under a heading of ``genre``."""
    vocabulary = VOCABULARIES[language]
    words = vocabulary.genres[genre]
    templates = words.sentences if rng.chance(GENRE_SENTENCE_SHARE) else vocabulary.sentences
    return _filled(rng, templates, language, genre)


def section_label(language: Language, number: int, *, no_break: bool) -> str:
    """A typed section number as rules put it before a heading: "§ 4" or "Section 4:".

    ``no_break`` joins the section sign and its number with a no-break space,
    as careful typesetting does.
    """
    word = VOCABULARIES[language].section_word
    if word is None:
        return f"§{NBSP if no_break else ' '}{number}"
    return f"{word} {number}:"


def continuation_word(language: Language) -> str:
    """The word that tells two otherwise equal headings apart ("Wartung, Teil 2")."""
    return VOCABULARIES[language].continuation


def phrase_key(text: str) -> tuple[str, ...]:
    """What two headings of one document must not share.

    The words of ``text`` ignoring case, typography and punctuation: two
    headings with equal keys would read as the same heading to a person, and
    as the same tokens to the heading scorer.
    """
    normalized = plain_typography(unicodedata.normalize("NFC", text)).casefold()
    return tuple(_WORD.findall(normalized))
