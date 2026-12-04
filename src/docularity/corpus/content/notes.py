"""Text around running text: footnotes, page headers and footers, letters, memos, terms.

The sentence pools of :mod:`docularity.corpus.content` write running text.
Footnotes, letterheads, memo fields and contract clauses are more formulaic,
so they get pools of their own here, written per language in
:mod:`.notes_german` and :mod:`.notes_english`. Their templates are filled with
:func:`~docularity.corpus.content.fill` from the sentence pool's slots plus the
slots added here (page numbers, full dates, authors, addresses, versions).

All text is original and MIT-licensed like the rest of the generator.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final, Literal

from docularity.corpus.content import (
    POOLS,
    Language,
    LanguagePool,
    SlotProvider,
    english,
    fill,
    german,
    notes_english,
    notes_german,
)
from docularity.corpus.content.deal import Decks
from docularity.corpus.content.links import HOSTS, MAIL_HOSTS, MAILBOXES
from docularity.rng import Rng

type RegionRole = Literal[
    "org",
    "address",
    "org_address",
    "contact",
    "classification",
    "department",
    "org_department",
    "status",
    "project",
    "series",
    "registration",
]

REGION_ROLES: Final[tuple[RegionRole, ...]] = (
    "org",
    "address",
    "org_address",
    "contact",
    "classification",
    "department",
    "org_department",
    "status",
    "project",
    "series",
    "registration",
)

#: Placeholder for the cited work in a citation template, after filling.
WORK_MARK: Final = "{WORK}"

#: Paths of cited sources. Hosts are the reserved ``example.*`` domains of
#: :mod:`.links`, so no generated footnote points at a real site.
SOURCE_PATHS: Final = (
    "berichte/jahresbericht.pdf",
    "downloads/leitfaden-arbeitssicherheit.pdf",
    "publikationen/marktstudie",
    "archiv/protokolle",
    "reports/annual-report.pdf",
    "library/yearbook",
    "studies/traffic-count",
    "docs/handbook.pdf",
)


def page(rng: Rng) -> str:
    return str(rng.randint(3, 240))


def small_number(rng: Rng) -> str:
    return str(rng.randint(1, 9))


def version(rng: Rng) -> str:
    return f"{rng.randint(1, 4)}.{rng.randint(0, 9)}"


def email(rng: Rng) -> str:
    return f"{rng.choice(MAILBOXES)}@{rng.choice(MAIL_HOSTS)}"


def web(rng: Rng) -> str:
    return f"www.{rng.choice(MAIL_HOSTS)}"


def source_href(rng: Rng) -> str:
    """Where a cited source can be found: an http(s) URL on a reserved domain."""
    scheme = rng.weighted_choice([("https", 5), ("http", 1)])
    return f"{scheme}://{rng.choice(HOSTS)}/{rng.choice(SOURCE_PATHS)}"


@dataclass(frozen=True, slots=True)
class NotesPool:
    """Everything the note, letter and region builders need in one language."""

    code: Language
    slots: LanguagePool
    """The sentence pool's slots plus the note slots, for :func:`fill`."""
    short_notes: tuple[str, ...]
    explanations: tuple[str, ...]
    terms_notes: tuple[str, ...]
    addenda: tuple[str, ...]
    citations: tuple[str, ...]
    works: tuple[str, ...]
    online: str
    retrieved: str
    note_label: str
    terms_titles: tuple[str, ...]
    terms_sections: tuple[str, ...]
    terms_sentences: tuple[str, ...]
    letter_subjects: tuple[str, ...]
    letter_openers: tuple[str, ...]
    letter_closers: tuple[str, ...]
    letter_closings: tuple[str, ...]
    memo_titles: tuple[str, ...]
    memo_labels: tuple[str, ...]
    memo_recipients: tuple[str, ...]
    memo_subjects: tuple[str, ...]
    region_lines: Mapping[str, tuple[str, ...]]
    organisations: tuple[str, ...]
    cities: tuple[str, ...]
    codenames: tuple[str, ...]
    legal_form: Callable[[Rng], str]
    street: Callable[[Rng], str]
    house_number: Callable[[Rng], str]
    postcode: Callable[[Rng], str] | None
    recipient: Callable[[Rng], tuple[tuple[str, ...], str]]
    signatory: Callable[[Rng], tuple[str, str]]


def _extended(base: LanguagePool, extra: Mapping[str, SlotProvider]) -> LanguagePool:
    return LanguagePool(
        code=base.code,
        templates=base.templates,
        markdown_templates=base.markdown_templates,
        section_titles=base.section_titles,
        title_templates=base.title_templates,
        function_words=base.function_words,
        slots=MappingProxyType({**base.slots, **extra}),
    )


NOTES_POOLS: Final[Mapping[Language, NotesPool]] = MappingProxyType(
    {
        "de": NotesPool(
            code="de",
            slots=_extended(
                POOLS["de"],
                {
                    "page": page,
                    "n": small_number,
                    "day_date": notes_german.day_date,
                    "author": notes_german.author,
                    "version": version,
                    "email": email,
                    "web": web,
                    "department": notes_german.department,
                },
            ),
            short_notes=notes_german.SHORT_NOTES,
            explanations=notes_german.EXPLANATIONS,
            terms_notes=notes_german.TERMS_NOTES,
            addenda=notes_german.ADDENDA,
            citations=notes_german.CITATIONS,
            works=notes_german.WORKS,
            online=notes_german.ONLINE,
            retrieved=notes_german.RETRIEVED,
            note_label=notes_german.NOTE_LABEL,
            terms_titles=notes_german.TERMS_TITLES,
            terms_sections=notes_german.TERMS_SECTIONS,
            terms_sentences=notes_german.TERMS_SENTENCES,
            letter_subjects=notes_german.LETTER_SUBJECTS,
            letter_openers=notes_german.LETTER_OPENERS,
            letter_closers=notes_german.LETTER_CLOSERS,
            letter_closings=notes_german.LETTER_CLOSINGS,
            memo_titles=notes_german.MEMO_TITLES,
            memo_labels=notes_german.MEMO_LABELS,
            memo_recipients=notes_german.MEMO_RECIPIENTS,
            memo_subjects=notes_german.MEMO_SUBJECTS,
            region_lines=MappingProxyType(notes_german.REGION_LINES),
            organisations=german.ORGANISATIONS,
            cities=german.CITIES,
            codenames=german.CODENAMES,
            legal_form=notes_german.legal_form,
            street=notes_german.street,
            house_number=notes_german.house_number,
            postcode=notes_german.postcode,
            recipient=notes_german.recipient,
            signatory=notes_german.signatory,
        ),
        "en": NotesPool(
            code="en",
            slots=_extended(
                POOLS["en"],
                {
                    "page": page,
                    "n": small_number,
                    "day_date": notes_english.day_date,
                    "author": notes_english.author,
                    "version": version,
                    "email": email,
                    "web": web,
                    "department": notes_english.department,
                },
            ),
            short_notes=notes_english.SHORT_NOTES,
            explanations=notes_english.EXPLANATIONS,
            terms_notes=notes_english.TERMS_NOTES,
            addenda=notes_english.ADDENDA,
            citations=notes_english.CITATIONS,
            works=notes_english.WORKS,
            online=notes_english.ONLINE,
            retrieved=notes_english.RETRIEVED,
            note_label=notes_english.NOTE_LABEL,
            terms_titles=notes_english.TERMS_TITLES,
            terms_sections=notes_english.TERMS_SECTIONS,
            terms_sentences=notes_english.TERMS_SENTENCES,
            letter_subjects=notes_english.LETTER_SUBJECTS,
            letter_openers=notes_english.LETTER_OPENERS,
            letter_closers=notes_english.LETTER_CLOSERS,
            letter_closings=notes_english.LETTER_CLOSINGS,
            memo_titles=notes_english.MEMO_TITLES,
            memo_labels=notes_english.MEMO_LABELS,
            memo_recipients=notes_english.MEMO_RECIPIENTS,
            memo_subjects=notes_english.MEMO_SUBJECTS,
            region_lines=MappingProxyType(notes_english.REGION_LINES),
            organisations=english.ORGANISATIONS,
            cities=english.CITIES,
            codenames=english.CODENAMES,
            legal_form=notes_english.legal_form,
            street=notes_english.street,
            house_number=notes_english.house_number,
            postcode=None,
            recipient=notes_english.recipient,
            signatory=notes_english.signatory,
        ),
    }
)


def capitalize_first(text: str) -> str:
    """``text`` with its first character upper-cased if it is a lower-case letter."""
    if text and text[0].islower():
        return text[0].upper() + text[1:]
    return text


def _constant(value: str) -> SlotProvider:
    def provider(rng: Rng) -> str:
        del rng
        return value

    return provider


def fill_note(
    template: str, language: Language, rng: Rng, fixed: Mapping[str, str] | None = None
) -> str:
    """Fill ``template`` from the note slots of ``language``.

    ``fixed`` names slots whose value is already decided for the document
    (its own organisation, its seat), so that every line naming them agrees.
    """
    pool = NOTES_POOLS[language].slots
    if fixed:
        pool = _extended(pool, {name: _constant(value) for name, value in fixed.items()})
    return fill(template, pool, rng)


def citation_parts(
    rng: Rng, language: Language, decks: Decks | None = None
) -> tuple[str, str, str]:
    """A citation as (text before the work, the work's title, text after it).

    A year in the work's title is the year of the citation, so a report "for
    2024" is never cited as published in 2020. With ``decks`` (one per
    document) citation forms and works are dealt, so a document cites a work
    again only after it has cited every other one.
    """
    pool = NOTES_POOLS[language]
    same_year = {"year": fill_note("{year}", language, rng)}
    if decks is None:
        citation, cited = rng.choice(pool.citations), rng.choice(pool.works)
    else:
        citation = decks.draw(("citation", language), pool.citations)
        cited = decks.draw(("work", language), pool.works)
    filled = fill_note(citation, language, rng, same_year)
    before, after = filled.split(WORK_MARK)
    work = fill_note(cited, language, rng, same_year)
    return capitalize_first(before), work, after
