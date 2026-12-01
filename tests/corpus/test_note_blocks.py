"""The building blocks shared by the footnotes and header-footer categories, and their pools.

Covers the running text (sentence ends, languages, sections, lists), the page
arithmetic, and the note, letter, memo, terms and region text pools: every
template fills, reads as its language, and carries nothing the corpus forbids.
"""

from __future__ import annotations

import re
import string
from collections.abc import Iterator
from dataclasses import replace
from typing import Final

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from docularity.corpus.categories.note_blocks import (
    WORDS_PER_PAGE,
    Passage,
    TextStyle,
    TitlePicker,
    assemble_body,
    body_words,
    main_language,
    plan_text_style,
    running_text,
    section_picker,
    section_starts,
    simple_list,
    sure_pages,
    write_passage,
)
from docularity.corpus.categories.prose import LanguagePlan, plan_prose
from docularity.corpus.content import (
    LANGUAGES,
    POOLS,
    Language,
    detect_language,
    language_scores,
    template_slots,
)
from docularity.corpus.content.notes import (
    NOTES_POOLS,
    REGION_ROLES,
    WORK_MARK,
    citation_parts,
    fill_note,
    source_href,
)
from docularity.corpus.content.stress import contains_emoji, contains_markdown_char, text_problems
from docularity.corpus.tree import Heading, ListBlock, Paragraph, inline_text
from docularity.rng import Rng

_FORMATTER: Final = string.Formatter()
DRAWS: Final = 60
SENTENCE_END: Final = frozenset(".!?…")
CLOSING_QUOTES: Final = frozenset("“”‘’»«\"'")

#: Region lines may not look like page numbers: the tree cannot say which page
#: a header is on, so a page number in it would be wrong on every other page.
PAGE_NUMBER: Final = re.compile(
    r"\b(?:Seite|Page|Blatt|Sheet|S\.|p\.|pp\.)\s*\d|\d+\s*(?:/|von|of)\s*\d+|^\W*\d+\W*$",
    re.IGNORECASE,
)


def style_for(language: LanguagePlan) -> TextStyle:
    return replace(plan_text_style(Rng.from_labels("style", language)), language=language)


def _literal_text(template: str) -> str:
    return " ".join(literal for literal, _, _, _ in _FORMATTER.parse(template))


def _margin(text: str, language: Language) -> int:
    scores = language_scores(text)
    other: Language = "en" if language == "de" else "de"
    return scores[language] - scores[other]


def _note_templates(language: Language) -> Iterator[tuple[str, str]]:
    pool = NOTES_POOLS[language]
    groups = {
        "short_notes": pool.short_notes,
        "explanations": pool.explanations,
        "terms_notes": pool.terms_notes,
        "addenda": pool.addenda,
        "citations": pool.citations,
        "works": pool.works,
        "terms_titles": pool.terms_titles,
        "terms_sections": pool.terms_sections,
        "terms_sentences": pool.terms_sentences,
        "letter_subjects": pool.letter_subjects,
        "letter_openers": pool.letter_openers,
        "letter_closers": pool.letter_closers,
        "letter_closings": pool.letter_closings,
        "memo_titles": pool.memo_titles,
        "memo_labels": pool.memo_labels,
        "memo_recipients": pool.memo_recipients,
        "memo_subjects": pool.memo_subjects,
        "online": (pool.online,),
        "retrieved": (pool.retrieved,),
        "note_label": (pool.note_label,),
    }
    for role, lines in pool.region_lines.items():
        groups[f"region:{role}"] = lines
    for group, templates in groups.items():
        for template in templates:
            yield group, template


def _filled(language: Language, template: str, seed: int) -> str:
    fixed = {
        "sender": "Brenner Logistik GmbH",
        "town": "Kassel",
        "street": "Hafenstraße",
        "house": "12",
        "postcode": "34117",
    }
    return fill_note(template, language, Rng.from_labels("fill", language, template, seed), fixed)


# --------------------------------------------------------------------------
# Running text
# --------------------------------------------------------------------------


def test_the_style_is_drawn_like_the_prose_plan() -> None:
    for seed in range(40):
        style = plan_text_style(Rng(seed))
        plan = plan_prose(Rng(seed))
        assert style.language == plan.language
        assert style.emoji_rate == plan.emoji_rate
        assert style.span_counts == plan.span_counts
        assert style.kinds == plan.kinds
        assert style.plain_typography == plan.plain_typography


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("plain", [False, True])
def test_sentence_ends_are_right_after_the_final_punctuation(
    language: Language, plain: bool
) -> None:
    """One end per sentence, each right after the sentence's final punctuation
    (or closing quote) and before the space or the emoji that follows."""
    style = replace(style_for(language), emoji_rate=0.5, plain_typography=plain)
    with_emoji = 0
    for seed in range(150):
        rng = Rng.from_labels("passage", language, seed)
        count = 1 + seed % 8
        passage = write_passage(rng, language, style, sentences=count)
        text = inline_text(passage.paragraph.inlines)
        assert len(passage.sentence_ends) == count
        assert list(passage.sentence_ends) == sorted(set(passage.sentence_ends))
        for end in passage.sentence_ends:
            before = text[:end].rstrip("".join(CLOSING_QUOTES))
            assert before[-1] in SENTENCE_END, (text, end)
            assert text[end:] == "" or text[end] == " ", (text, end)
        rest = text[passage.sentence_ends[-1] :]
        assert rest == "" or (rest.startswith(" ") and contains_emoji(rest)), text
        with_emoji += rest != ""
    assert with_emoji > 20


def test_a_passage_needs_a_sentence() -> None:
    with pytest.raises(ValueError, match="at least one sentence"):
        write_passage(Rng(1), "de", style_for("de"), sentences=0)


@pytest.mark.parametrize("plan", ["de", "en", "mixed"])
def test_running_text_reaches_its_target_in_the_planned_languages(plan: LanguagePlan) -> None:
    style = style_for(plan)
    for seed in range(30):
        first: Language = plan if plan != "mixed" else LANGUAGES[seed % 2]
        target = 100 + 37 * seed
        passages = running_text(Rng(seed), style, target, first=first)
        assert sum(passage.words for passage in passages) >= target
        assert sum(passage.words for passage in passages[:-1]) < target
        languages = [passage.language for passage in passages]
        assert languages[0] == first
        for passage in passages:
            assert detect_language(inline_text(passage.paragraph.inlines)) == passage.language
        if plan != "mixed":
            assert set(languages) == {plan}
        elif len(passages) > 1:
            assert languages[1] != languages[0]


def test_running_text_writes_at_least_one_paragraph() -> None:
    assert len(running_text(Rng(3), style_for("de"), 0, first="de")) == 1


def test_main_language() -> None:
    assert main_language(Rng(1), "de") == "de"
    assert main_language(Rng(1), "en") == "en"
    drawn = {main_language(Rng(seed), "mixed") for seed in range(30)}
    assert drawn == {"de", "en"}


@settings(max_examples=200)
@given(
    paragraphs=st.integers(min_value=1, max_value=40),
    sections=st.integers(min_value=0, max_value=45),
    seed=st.integers(min_value=0, max_value=2**32),
)
def test_section_starts(paragraphs: int, sections: int, seed: int) -> None:
    starts = section_starts(Rng(seed), paragraphs, sections)
    assert len(starts) == min(paragraphs, sections)
    assert starts == sorted(set(starts))
    if starts:
        assert starts[0] <= 2
        assert starts[-1] < paragraphs


def test_the_title_picker_never_repeats_a_title() -> None:
    picker = section_picker(Rng(5))
    for language in LANGUAGES:
        size = len(POOLS[language].section_titles)
        titles = [picker.pick(Rng.from_labels("t", language, k), language) for k in range(size)]
        assert len(set(titles)) == size
        assert picker.capacity(language) == 0
        with pytest.raises(ValueError, match="no unused title"):
            picker.pick(Rng(0), language)


def test_the_title_picker_is_deterministic_and_varies() -> None:
    def titles(seed: int) -> list[str]:
        picker = section_picker(Rng(seed))
        return [picker.pick(Rng(k), "de") for k in range(5)]

    assert titles(1) == titles(1)
    assert len({tuple(titles(seed)) for seed in range(10)}) > 5


def test_a_fixed_slot_reaches_the_title() -> None:
    picker = TitlePicker(Rng(1), {"de": ("Projekt {codename}",), "en": ("Project {codename}",)})
    assert picker.pick(Rng(2), "de", {"codename": "Kompass"}) == "Projekt Kompass"


@pytest.mark.parametrize("ordered", [True, False])
def test_simple_list(ordered: bool) -> None:
    for seed in range(20):
        block = simple_list(Rng(seed), "en", style_for("en"), items=1 + seed % 6, ordered=ordered)
        assert block.ordered is ordered
        assert len(block.items) == 1 + seed % 6
        for item in block.items:
            assert item.sublists == ()
            text = inline_text(item.inlines)
            assert detect_language(text) == "en"
            assert text == text.strip()
    with pytest.raises(ValueError, match="at least one item"):
        simple_list(Rng(1), "de", style_for("de"), items=0, ordered=False)


def test_assemble_body_lays_out_blocks_and_records_sentence_ends() -> None:
    style = style_for("de")
    passages: list[Passage] = [write_passage(Rng(k), "de", style, sentences=2) for k in range(3)]
    title = Heading(type="heading", level=1, inlines=passages[0].paragraph.inlines[:1])
    listing = simple_list(Rng(9), "de", style, items=2, ordered=True)
    closing = Paragraph(type="paragraph", inlines=passages[2].paragraph.inlines)
    body = assemble_body(
        passages,
        before=[title],
        headings={1: title},
        after_passage={0: [listing]},
        after=[closing],
    )
    kinds = [type(block).__name__ for block in body.blocks]
    assert kinds == [
        "Heading",
        "Paragraph",
        "ListBlock",
        "Heading",
        "Paragraph",
        "Paragraph",
        "Paragraph",
    ]
    assert dict(body.sentence_ends) == {
        1: passages[0].sentence_ends,
        4: passages[1].sentence_ends,
        5: passages[2].sentence_ends,
    }
    assert isinstance(body.blocks[2], ListBlock)


def test_page_arithmetic() -> None:
    assert WORDS_PER_PAGE == 450
    assert sure_pages(0) == 1
    assert sure_pages(450) == 1
    assert sure_pages(451) == 2
    assert sure_pages(901) == 3
    paragraph = write_passage(Rng(1), "en", style_for("en"), sentences=3).paragraph
    assert body_words([paragraph, paragraph]) == 2 * len(inline_text(paragraph.inlines).split())


# --------------------------------------------------------------------------
# The note, letter, memo, terms and region pools
# --------------------------------------------------------------------------


#: The least each pool a document deals from holds (ADR 0024): a footnotes
#: document has up to forty notes, terms and conditions run to hundreds of
#: clauses.
NOTE_POOL_SIZES: Final = {
    "short_notes": 40,
    "explanations": 40,
    "terms_notes": 20,
    "addenda": 16,
    "citations": 10,
    "works": 30,
    "terms_sentences": 100,
}


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize(("name", "least"), NOTE_POOL_SIZES.items())
def test_note_pools_are_large_and_distinct(language: Language, name: str, least: int) -> None:
    pool: tuple[str, ...] = getattr(NOTES_POOLS[language], name)
    assert len(pool) >= least
    assert len(set(pool)) == len(pool)


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_note_template_fills(language: Language) -> None:
    slots = NOTES_POOLS[language].slots.slots
    fixed = {"sender", "town", "street", "house", "postcode"}
    for group, template in _note_templates(language):
        for name in template_slots(template):
            assert name.removesuffix("2") in slots or name in fixed, (group, template, name)
        for seed in range(DRAWS):
            text = _filled(language, template, seed)
            if group == "citations":
                assert text.count(WORK_MARK) == 1, template
                text = text.replace(WORK_MARK, "Bericht")
            assert "{" not in text, (group, text)
            assert "}" not in text, (group, text)
            assert text == text.strip(), (group, text)
            assert "  " not in text, (group, text)
            assert text_problems(text) == [], (group, text)


@pytest.mark.parametrize("language", LANGUAGES)
def test_note_templates_never_point_to_the_other_language(language: Language) -> None:
    for group, template in _note_templates(language):
        assert _margin(_literal_text(template), language) >= 0, (group, template)
        for seed in range(DRAWS):
            text = _filled(language, template, seed).replace(WORK_MARK, "")
            assert _margin(text, language) >= 0, (group, text)


@pytest.mark.parametrize("language", LANGUAGES)
def test_running_note_sentences_are_detected_as_their_language(language: Language) -> None:
    pool = NOTES_POOLS[language]
    for templates in (pool.explanations, pool.terms_sentences, pool.letter_openers):
        for template in templates:
            for seed in range(10):
                assert detect_language(_filled(language, template, seed)) == language, template


@pytest.mark.parametrize("language", LANGUAGES)
def test_notes_never_start_with_a_digit_or_a_mark(language: Language) -> None:
    """The mark in front of a footnote comes from the word processor; a note
    that started with "1", "*" or "[1]" would look like a typed mark."""
    pool = NOTES_POOLS[language]
    for template in (*pool.short_notes, *pool.explanations, *pool.terms_notes, *pool.addenda):
        for seed in range(DRAWS):
            text = _filled(language, template, seed)
            assert text[0].isalpha(), text
    for seed in range(300):
        before, work, after = citation_parts(Rng.from_labels("cite", language, seed), language)
        assert before[0].isalpha(), before
        assert work[0].isalpha(), work
        assert after.endswith("."), after


@pytest.mark.parametrize("language", LANGUAGES)
def test_a_cited_work_and_its_citation_name_the_same_year(language: Language) -> None:
    year = re.compile(r"\b20[12]\d\b")
    agreeing = 0
    for seed in range(400):
        before, work, after = citation_parts(Rng.from_labels("cite", language, seed), language)
        in_work = set(year.findall(work))
        in_citation = set(year.findall(before + after))
        if in_work and in_citation:
            assert in_work == in_citation, (before, work, after)
            agreeing += 1
    assert agreeing > 20


@pytest.mark.parametrize("language", LANGUAGES)
def test_pools_keep_markdown_characters_out(language: Language) -> None:
    """Markdown-significant characters are a rare, deliberate stress of the
    sentence pools; the note pools add none of their own."""
    for group, template in _note_templates(language):
        literal = _literal_text(template).replace("{WORK}", "").replace("{{WORK}}", "")
        assert not contains_markdown_char(literal), (group, template)


@pytest.mark.parametrize("language", LANGUAGES)
def test_region_lines_are_short_and_never_page_numbers(language: Language) -> None:
    lines = NOTES_POOLS[language].region_lines
    assert set(lines) == set(REGION_ROLES)
    for role, templates in lines.items():
        for template in templates:
            for seed in range(DRAWS):
                text = _filled(language, template, seed)
                assert len(text.split()) <= 12, (role, text)
                assert PAGE_NUMBER.search(text) is None, (role, text)


@pytest.mark.parametrize(
    "text",
    ["Seite 2", "Seite 1 von 3", "Page 4", "Page 2 of 7", "S. 3", "p. 12", "2 / 5", "– 3 –", "7"],
)
def test_the_page_number_pattern_fires(text: str) -> None:
    assert PAGE_NUMBER.search(text) is not None


@pytest.mark.parametrize(
    "text",
    ["Stand: März 2026", "Version 2.1", "Hafenstraße 12 · 34117 Kassel", "Rundschreiben 2026"],
)
def test_the_page_number_pattern_spares_ordinary_lines(text: str) -> None:
    assert PAGE_NUMBER.search(text) is None


@pytest.mark.parametrize("language", LANGUAGES)
def test_letters_have_matching_salutations(language: Language) -> None:
    pool = NOTES_POOLS[language]
    for seed in range(100):
        address, salutation = pool.recipient(Rng(seed))
        assert len(address) == 3
        assert salutation.endswith(",")
        surname = salutation.removesuffix(",").split(" ")[-1]
        if surname[0].isupper() and surname not in {"Herren", "Madam", "Kollegen", "colleagues"}:
            assert address[0].endswith(surname), (address, salutation)
        name, role = pool.signatory(Rng(seed))
        assert name
        assert role
        assert name != role


#: The first names of the sentence pools by the form of address that fits them.
WOMEN: Final = frozenset(
    {
        *("Jana", "Sophie", "Anneliese", "Zoë", "Małgorzata", "Léa", "Hannah", "Ayşe"),
        *("Ines", "Frauke", "Merle", "Nele", "Emma", "Priya", "Chloe", "Aisha", "Grace"),
        *("Fatima", "Isla", "Siobhán", "Ingrid", "Nora"),
    }
)
MEN: Final = frozenset(
    {
        *("Lukas", "Mehmet", "Jörg", "Björn", "Jürgen", "Søren", "Malte", "Tobias", "Dragan"),
        *("Uwe", "Kai", "Günter", "Oliver", "Liam", "Samuel", "Daniel", "Tomás", "Noah"),
        *("Ethan", "Rhys", "Mateo", "Kwame", "José", "Owen"),
    }
)
FORMS_OF_ADDRESS: Final = {"Frau": WOMEN, "Ms": WOMEN, "Herrn": MEN, "Mr": MEN}


@pytest.mark.parametrize("language", LANGUAGES)
def test_a_letter_is_addressed_with_the_form_that_fits_the_first_name(language: Language) -> None:
    """Never "Frau Günter Yılmaz" or "Mr Priya MacLeod"."""
    forms: set[str] = set()
    for seed in range(300):
        address, _ = NOTES_POOLS[language].recipient(Rng(seed))
        form, *name = address[0].split(" ")
        if form in FORMS_OF_ADDRESS:
            forms.add(form)
            assert len(name) == 2, address
            assert name[0] in FORMS_OF_ADDRESS[form], address
    assert len(forms) == 2


def test_source_hrefs_use_reserved_domains() -> None:
    rng = Rng(4)
    for _ in range(200):
        target = source_href(rng)
        assert re.fullmatch(
            r"https?://(www\.|intranet\.|shop\.)?example\.(org|com|net)/\S+", target
        )
