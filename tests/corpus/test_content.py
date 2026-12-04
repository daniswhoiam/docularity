"""Tests for the text pools: variety, grammar scaffolding, stress features, hygiene."""

from __future__ import annotations

import re
import string
from collections.abc import Iterator
from typing import Final

import pytest

from docularity.corpus import content
from docularity.corpus.content import (
    LANGUAGES,
    MARKDOWN_SENTENCE_RATE,
    POOLS,
    Language,
    LanguagePool,
    detect_language,
    document_title,
    english,
    fill,
    german,
    language_scores,
    section_title,
    sentence,
    template_slots,
)
from docularity.corpus.content.links import href
from docularity.corpus.content.stress import (
    EMOJI,
    MARKDOWN_CHARS,
    NBSP,
    NNBSP,
    TYPOGRAPHIC_QUOTE_CHARS,
    contains_emoji,
    contains_markdown_char,
    plain_typography,
    text_problems,
)
from docularity.rng import Rng

_FORMATTER = string.Formatter()
DRAWS_PER_SLOT = 400


def _all_templates(pool: LanguagePool) -> tuple[str, ...]:
    return pool.templates + pool.markdown_templates + pool.section_titles + pool.title_templates


def _literal_text(template: str) -> str:
    return " ".join(literal for literal, _, _, _ in _FORMATTER.parse(template))


def _slot_values(pool: LanguagePool, name: str) -> Iterator[str]:
    """Every string a slot can produce (each case form of a noun phrase), sampled."""
    rng = Rng.from_labels("test-content", pool.code, name)
    for _ in range(DRAWS_PER_SLOT):
        value = pool.slots[name](rng)
        if isinstance(value, str):
            yield value
        else:
            assert isinstance(value, tuple)
            yield from (str(form) for form in value)  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]


def _margin(text: str, language: Language) -> int:
    scores = language_scores(text)
    other: Language = "en" if language == "de" else "de"
    return scores[language] - scores[other]


# --------------------------------------------------------------------------
# Size and variety
# --------------------------------------------------------------------------


@pytest.mark.parametrize("language", LANGUAGES)
def test_each_language_has_at_least_80_sentence_templates(language: Language) -> None:
    pool = POOLS[language]
    assert len(pool.templates) >= 80
    assert len(set(pool.templates)) == len(pool.templates)
    assert len(pool.markdown_templates) >= 8
    assert len(pool.section_titles) >= 15
    assert len(pool.title_templates) >= 8


@pytest.mark.parametrize("language", LANGUAGES)
def test_sentences_vary(language: Language) -> None:
    rng = Rng(11)
    sentences = [sentence(rng, language, markdown_rate=0.0) for _ in range(1000)]
    assert len(set(sentences)) > 650
    pool = POOLS[language]
    with_slots = [template for template in pool.templates if template_slots(template)]
    assert len(with_slots) >= 0.6 * len(pool.templates)


@pytest.mark.parametrize("language", LANGUAGES)
def test_generation_is_deterministic(language: Language) -> None:
    first = [sentence(Rng(5), language, emoji_rate=0.5) for _ in range(3)]
    again = [sentence(Rng(5), language, emoji_rate=0.5) for _ in range(3)]
    assert first == again


# --------------------------------------------------------------------------
# Templates and slots
# --------------------------------------------------------------------------


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_template_uses_only_known_slots(language: Language) -> None:
    pool = POOLS[language]
    for template in _all_templates(pool):
        for name in template_slots(template):
            assert name.removesuffix("2") in pool.slots, (template, name)
        fill(template, pool, Rng(1))


def test_both_languages_offer_the_same_slots() -> None:
    assert set(POOLS["de"].slots) == set(POOLS["en"].slots)


def test_repeated_slot_gets_one_value_and_numbered_slot_another() -> None:
    pool = POOLS["en"]
    for seed in range(50):
        filled = fill("{city}|{city}|{city2}", pool, Rng(seed))
        first, again, second = filled.split("|")
        assert first == again
        assert first != second


def test_german_noun_phrase_slots_follow_the_case_rules() -> None:
    """Noun-phrase slots must name a case; venue slots may also use ``loc``."""
    pool = POOLS["de"]
    noun_phrase_slots = {"team", "obj", "act", "dish", "product", "venue"}
    for template in _all_templates(pool):
        for _, field, _, _ in _FORMATTER.parse(template):
            if field is None:
                continue
            name, _, form = field.partition(".")
            if name in noun_phrase_slots:
                allowed = {"nom", "acc", "dat", "loc"} if name == "venue" else {"nom", "acc", "dat"}
                assert form in allowed, (template, field)
            else:
                assert form == "", (template, field)


def test_german_person_slots_never_need_declension() -> None:
    """Person slots carry no case, so they may not produce words that decline.

    "Herr Krüger" is fine as a subject but must be "Herrn Krüger" after
    "laut", "von", "an" or "bei", which several templates put before
    ``{person}``.
    """
    pool = POOLS["de"]
    after_preposition = re.compile(r"\b(?:laut|von|an|bei|mit|für|nach|über)\s+(\S+)", re.I)
    rng = Rng.from_labels("declension")
    for _ in range(4000):
        text = sentence(rng, "de", markdown_rate=0.0)
        for match in after_preposition.finditer(text):
            assert match.group(1) != "Herr", text
    for name in ("person", "titled"):
        for value in _slot_values(pool, name):
            assert not value.startswith(("Herr ", "Herr\u00a0")), (name, value)


@pytest.mark.parametrize(
    "preposition", ["zu", "bei", "von", "an", "in", "seit", "bis", "zu der", "bei dem"]
)
def test_german_templates_avoid_contracting_prepositions_before_noun_phrases(
    preposition: str,
) -> None:
    """``zu dem`` must be ``zum``: such prepositions never precede an NP slot."""
    for template in _all_templates(POOLS["de"]):
        for slot in ("team", "obj", "act", "dish", "product", "venue", "date"):
            assert f" {preposition} {{{slot}" not in template, (template, preposition)


# --------------------------------------------------------------------------
# Language detection
# --------------------------------------------------------------------------


@pytest.mark.parametrize("language", LANGUAGES)
def test_template_text_alone_identifies_its_language(language: Language) -> None:
    pool = POOLS[language]
    for template in pool.templates + pool.markdown_templates:
        assert _margin(_literal_text(template), language) >= 1, template


@pytest.mark.parametrize("language", LANGUAGES)
def test_slot_values_never_point_to_the_other_language(language: Language) -> None:
    pool = POOLS[language]
    for name in pool.slots:
        for value in _slot_values(pool, name):
            assert _margin(value, language) >= 0, (name, value)


@pytest.mark.parametrize("language", LANGUAGES)
def test_sampled_sentences_are_detected_correctly(language: Language) -> None:
    rng = Rng.from_labels("detect", language)
    for _ in range(3000):
        text = sentence(rng, language, emoji_rate=0.2, markdown_rate=0.2)
        assert detect_language(text) == language, text


def test_detect_language_basics() -> None:
    assert detect_language("Das ist ein Test und nicht mehr.") == "de"
    assert detect_language("This is a test and nothing more.") == "en"
    assert detect_language("") is None
    assert detect_language("12 345 👍") is None
    assert detect_language("Über die Brücke") == "de"


def test_function_word_lists_do_not_overlap() -> None:
    assert not POOLS["de"].function_words & POOLS["en"].function_words


# --------------------------------------------------------------------------
# Unicode stress features
# --------------------------------------------------------------------------


def _sample_text(language: Language, count: int = 4000) -> str:
    rng = Rng.from_labels("sample", language)
    parts = [sentence(rng, language, emoji_rate=0.1) for _ in range(count)]
    parts += [section_title(rng, language) for _ in range(200)]
    parts += [document_title(rng, language) for _ in range(200)]
    return "\n".join(parts)


def test_german_uses_umlauts_and_sharp_s() -> None:
    text = _sample_text("de")
    for char in "äöüÄÖÜß":
        assert char in text, char


@pytest.mark.parametrize(
    ("language", "required"),
    [
        ("de", ["„", "“", "»", "«", "’", "–", "…", NBSP, NNBSP, "§"]),
        ("en", ["“", "”", "‘", "’", "–", "—", "…", NBSP, NNBSP, "§"]),
    ],
)
def test_stress_characters_appear(language: Language, required: list[str]) -> None:
    text = _sample_text(language)
    for char in required:
        assert char in text, repr(char)


@pytest.mark.parametrize("language", LANGUAGES)
def test_stress_features_are_not_everywhere(language: Language) -> None:
    rng = Rng.from_labels("not-everywhere", language)
    sentences = [sentence(rng, language) for _ in range(2000)]
    with_nbsp = sum(1 for text in sentences if NBSP in text or NNBSP in text)
    with_quotes = sum(1 for text in sentences if any(c in TYPOGRAPHIC_QUOTE_CHARS for c in text))
    assert 0 < with_nbsp < len(sentences) / 2
    assert 0 < with_quotes < len(sentences) / 3
    assert not any(contains_emoji(text) for text in sentences)


def test_emoji_pool_covers_multi_code_point_forms() -> None:
    joined = "".join(EMOJI)
    assert "\u200d" in joined
    assert any(0x1F3FB <= ord(char) <= 0x1F3FF for char in joined)
    assert "\ufe0f" in joined
    assert "\u20e3" in joined
    flags = [e for e in EMOJI if len(e) == 2 and all(0x1F1E6 <= ord(c) <= 0x1F1FF for c in e)]
    assert flags
    assert all(contains_emoji(emoji) for emoji in EMOJI)


@pytest.mark.parametrize("language", LANGUAGES)
def test_emoji_rate(language: Language) -> None:
    rng = Rng.from_labels("emoji", language)
    hits = sum(contains_emoji(sentence(rng, language, emoji_rate=0.25)) for _ in range(4000))
    assert 800 < hits < 1200


@pytest.mark.parametrize("language", LANGUAGES)
def test_markdown_characters_only_in_rare_stress_sentences(language: Language) -> None:
    pool = POOLS[language]
    for template in pool.templates + pool.section_titles + pool.title_templates:
        assert not contains_markdown_char(_literal_text(template)), template
    for name in pool.slots:
        for value in _slot_values(pool, name):
            assert not contains_markdown_char(value), (name, value)
    for template in pool.markdown_templates:
        assert contains_markdown_char(template), template
    covered = set("".join(pool.markdown_templates)) & MARKDOWN_CHARS
    assert covered >= set("*_#&<\\[]`~%")


@pytest.mark.parametrize("language", LANGUAGES)
def test_markdown_sentence_rate_is_about_one_in_forty(language: Language) -> None:
    rng = Rng.from_labels("markdown-rate", language)
    total = 8000
    hits = sum(contains_markdown_char(sentence(rng, language)) for _ in range(total))
    expected = total * MARKDOWN_SENTENCE_RATE
    assert expected * 0.7 < hits < expected * 1.3


# --------------------------------------------------------------------------
# Hygiene: nothing forbidden, ever
# --------------------------------------------------------------------------


@pytest.mark.parametrize("language", LANGUAGES)
def test_generated_text_has_no_forbidden_characters(language: Language) -> None:
    rng = Rng.from_labels("hygiene", language)
    for _ in range(4000):
        for text in (
            sentence(rng, language, emoji_rate=0.3, markdown_rate=0.3),
            section_title(rng, language),
            document_title(rng, language),
        ):
            assert text_problems(text) == [], text
            assert text == text.strip(), text
            assert "  " not in text, text
            assert text[0].isupper() or not text[0].isalpha(), text


@pytest.mark.parametrize(
    ("text", "fragment"),
    [
        ("Tab\there", "U+0009"),
        ("New\nline", "U+000A"),
        ("Null\x00", "U+0000"),
        ("Line\u2028break", "U+2028"),
        ("Silben\u00adtrennung", "soft hyphen"),
        ("zero\u200bwidth", "U+200B"),
        ("stray\u200djoiner", "U+200D"),
        ("stray selector\ufe0f", "U+FE0F"),
        ("see note [1]", "[1]"),
        ("see note (2)", "(2)"),
        ("power^3", "^3"),
        ("10 m²", "superscript"),
        ("private \ue000 use", "Co"),
        ("non\uffffcharacter", "Cn"),
    ],
)
def test_text_problems_fires(text: str, fragment: str) -> None:
    problems = text_problems(text)
    assert problems
    assert any(fragment in problem for problem in problems), problems


def test_text_problems_accepts_emoji_sequences_and_stress_characters() -> None:
    text = f"Grüße „so“ – {NBSP}{NNBSP}… " + " ".join(EMOJI)
    assert text_problems(text) == []


def test_plain_typography_removes_every_typographic_character() -> None:
    text = plain_typography(f"„Zitat“ »Titel« “quote” ‘single’ it’s – — … 5{NBSP}kg 3{NNBSP}km")
    assert text == '"Zitat" "Titel" "quote" \'single\' it\'s - - ... 5 kg 3 km'
    assert not any(char in TYPOGRAPHIC_QUOTE_CHARS for char in text)


# --------------------------------------------------------------------------
# Links
# --------------------------------------------------------------------------


def test_hrefs_use_reserved_domains_and_all_three_schemes() -> None:
    rng = Rng(3)
    hrefs = [href(rng) for _ in range(500)]
    schemes = {value.split(":", 1)[0] for value in hrefs}
    assert schemes == {"http", "https", "mailto"}
    for value in hrefs:
        assert value.isascii()
        host = value.split("@", 1)[1] if value.startswith("mailto:") else value.split("/")[2]
        assert host == "example.org" or host.endswith(
            (".example.org", "example.com", "example.net")
        ), value


#: Names the pools once used that are, or sound like, real brands (ADR 0021
#: finding 3, ADR 0024). They must not come back as words of any pool text.
REAL_SOUNDING: Final = frozenset({"Kraft", "Tempo", "Fortis", "Linde", "Weißhaupt", "Weishaupt"})


def test_no_pool_names_a_real_sounding_brand() -> None:
    names = [
        *german.ORGANISATIONS,
        *english.ORGANISATIONS,
        *(str(product.nom) for product in german.PRODUCTS),
        *english.PRODUCTS,
        *german.CODENAMES,
        *english.CODENAMES,
    ]
    for language in LANGUAGES:
        names.extend(_all_templates(POOLS[language]))
    for name in names:
        assert not set(re.findall(r"\w+", name)) & REAL_SOUNDING, name


def test_content_package_does_not_expose_mutable_pools() -> None:
    for pool in content.POOLS.values():
        assert isinstance(pool.templates, tuple)
        with pytest.raises(TypeError):
            pool.slots["new"] = pool.slots["city"]  # type: ignore[index]  # pyright: ignore[reportIndexIssue]
