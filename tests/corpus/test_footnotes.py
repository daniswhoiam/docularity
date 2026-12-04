"""The ``footnotes`` category: documents in which footnotes matter.

Every property is measured on the finished trees, never taken from the
builder's plan: how many footnotes a document has, where each reference sits
(classified from the text around it), what the notes contain, and that the
text reads the same with the references removed. Documents 0 to 24 of three
seeds are rendered and read back with the independent reader.
"""

from __future__ import annotations

import hashlib
import itertools
import os
import re
import subprocess
import sys
from collections import Counter
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from statistics import median
from typing import Final

import pytest

from docularity.corpus.build import em, fn_ref, heading, link, para, strong
from docularity.corpus.build import inlines as make_inlines
from docularity.corpus.categories.base import (
    BuiltDocument,
    document_tags,
    references_after_digits,
    word_count,
)
from docularity.corpus.categories.footnotes import (
    DATE_WORDS,
    ENGLISH_TERMS,
    MAX_FOOTNOTES,
    MAX_REFERENCES_AFTER_DIGITS,
    MIN_FOOTNOTES,
    RECENT_CLAUSES,
    Anchor,
    NoteKind,
    NoteStyle,
    Placement,
    TermsWriter,
    Unit,
    add_footnotes,
    build_footnote,
    build_footnotes,
    choose_anchors,
    footnote_count,
    insert_references,
    text_units,
    unit_anchors,
)
from docularity.corpus.content import POOLS, Language, detect_language
from docularity.corpus.content.notes import NOTES_POOLS
from docularity.corpus.content.stress import (
    contains_no_break_space,
    contains_typographic_quote,
    is_emoji_code_point,
    text_problems,
)
from docularity.corpus.generator import document_rng
from docularity.corpus.producers import PythonDocxProducer
from docularity.corpus.tree import (
    Block,
    DocTree,
    Emphasis,
    FootnoteRef,
    Heading,
    Inline,
    Link,
    ListBlock,
    ListItem,
    Paragraph,
    Strong,
    Table,
    TableCell,
    TableRow,
    Text,
    inline_text,
    iter_inline_runs,
    iter_inlines,
)
from docularity.rng import Rng
from support.docx_text import assert_matches_tree, read_package

CATEGORY: Final = "footnotes"
SEED: Final = 2026
POPULATION: Final = 200
CORPUS: Final = 25
PRODUCER: Final = PythonDocxProducer()

SENTENCE_END: Final = frozenset(".!?…")
QUOTES: Final = frozenset("“”‘’»«„\"'")
#: What may directly follow a reference: punctuation, a space, the end.
AFTER_REFERENCE: Final = frozenset(" ,.;:!?…)»«“”‘’\"'")
EXAMPLE_LINK: Final = re.compile(r"https?://(www\.|intranet\.|shop\.)?example\.(org|com|net)/\S*")
#: A note may not start with what a reader takes for a typed reference mark.
MARK_LIKE: Final = re.compile(r"^(\d|\W|[ivx]+\b)")
#: Words a reference may not follow in mid-sentence: articles, prepositions,
#: auxiliaries and the like, and forms of address that belong to the name after them.
FUNCTION_WORDS: Final = POOLS["de"].function_words | POOLS["en"].function_words
TITLES: Final = frozenset({"frau", "herr", "herrn", "dr", "prof", "mr", "ms"})
WORD_EDGE: Final = "„“”‘’»«\"'()"
#: A sentence boundary inside running text: final punctuation, a space, a capital.
SENTENCE_BREAK: Final = re.compile(r"(?<=[.!?…])\s+(?=[A-ZÄÖÜ])")


@cache
def documents(seed: int, count: int) -> tuple[BuiltDocument, ...]:
    return tuple(build_footnotes(document_rng(seed, CATEGORY, i), i) for i in range(count))


def population() -> tuple[BuiltDocument, ...]:
    return documents(SEED, POPULATION)


def share(hits: int, total: int) -> float:
    return hits / total


# --------------------------------------------------------------------------
# Reading references off a tree
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Reference:
    id: str
    unit: str
    """``heading``, ``paragraph`` or ``item``."""
    text: str
    """The visible text of the unit the reference is in."""
    offset: int
    parents: tuple[str, ...]
    """Types of the inlines enclosing the reference, outermost first."""
    neighbours: tuple[bool, bool]
    """Whether the previous and the next sibling are references too."""

    @property
    def before(self) -> str:
        return self.text[: self.offset]

    @property
    def after(self) -> str:
        return self.text[self.offset :]


def _units(blocks: Sequence[Block]) -> Iterator[tuple[str, tuple[Inline, ...]]]:
    def items(block: ListBlock) -> Iterator[tuple[str, tuple[Inline, ...]]]:
        for item in block.items:
            yield "item", item.inlines
            for sublist in item.sublists:
                yield from items(sublist)

    for block in blocks:
        if isinstance(block, Heading):
            yield "heading", block.inlines
        elif isinstance(block, Paragraph):
            yield "paragraph", block.inlines
        elif isinstance(block, ListBlock):
            yield from items(block)


def _walk(
    found: list[Reference],
    unit: str,
    text: str,
    inlines: Sequence[Inline],
    parents: tuple[str, ...],
    offset: int,
) -> int:
    for index, inline in enumerate(inlines):
        if isinstance(inline, Text):
            offset += len(inline.text)
        elif isinstance(inline, FootnoteRef):
            neighbours = (
                index > 0 and isinstance(inlines[index - 1], FootnoteRef),
                index + 1 < len(inlines) and isinstance(inlines[index + 1], FootnoteRef),
            )
            found.append(Reference(inline.id, unit, text, offset, parents, neighbours))
        else:
            offset = _walk(found, unit, text, inline.inlines, (*parents, inline.type), offset)
    return offset


def references(tree: DocTree) -> list[Reference]:
    """Every reference of the body, in document order, with its surroundings."""
    found: list[Reference] = []
    for unit, run in _units(tree.blocks):
        _walk(found, unit, inline_text(run), run, (), 0)
    return found


def _strip_emoji(text: str) -> str:
    return "".join(char for char in text if not is_emoji_code_point(char)).rstrip(" \ufe0f")


def placement(reference: Reference) -> str:
    """Where a reference sits, judged from the tree alone."""
    if reference.unit in ("heading", "item"):
        return reference.unit
    if any(reference.neighbours):
        return "pair"
    if reference.parents and reference.parents[-1] in ("emphasis", "strong"):
        return "formatted"
    before = _strip_emoji(reference.before).rstrip("".join(QUOTES))
    if before and before[-1] in SENTENCE_END:
        return "sentence"
    if reference.before[-1] in ",;":
        return "clause"
    if reference.before[-1].isalpha() and reference.after.startswith(" "):
        return "word"
    return f"other: {reference.before[-12:]!r}|{reference.after[:12]!r}"


def note_text(tree: DocTree, footnote_id: str) -> str:
    (note,) = [note for note in tree.footnotes if note.id == footnote_id]
    return " ".join(inline_text(block.inlines) for block in note.blocks)


# --------------------------------------------------------------------------
# Determinism
# --------------------------------------------------------------------------


def test_the_same_stream_builds_the_same_document() -> None:
    for index in range(5):
        first = build_footnotes(document_rng(SEED, CATEGORY, index), index)
        again = build_footnotes(document_rng(SEED, CATEGORY, index), index)
        assert first == again


def test_documents_differ() -> None:
    dumps = {built.tree.model_dump_json() for built in population()}
    assert len(dumps) == POPULATION


_HASH_SCRIPT: Final = """
import hashlib, sys
from docularity.corpus.categories.footnotes import build_footnotes
from docularity.corpus.generator import document_rng

for index in range(int(sys.argv[2])):
    built = build_footnotes(document_rng(int(sys.argv[1]), "footnotes", index), index)
    print(hashlib.sha256(built.tree.model_dump_json().encode()).hexdigest(), *built.tags)
"""


def test_documents_are_identical_across_processes_and_hash_seeds(tmp_path: Path) -> None:
    expected = [
        " ".join((hashlib.sha256(built.tree.model_dump_json().encode()).hexdigest(), *built.tags))
        for built in documents(SEED, CORPUS)
    ]
    for hash_seed in ("0", "4242"):
        completed = subprocess.run(
            [sys.executable, "-c", _HASH_SCRIPT, str(SEED), str(CORPUS)],
            capture_output=True,
            text=True,
            env=dict(os.environ, PYTHONHASHSEED=hash_seed),
            cwd=tmp_path,
            check=True,
            timeout=300,
        )
        assert completed.stdout.splitlines() == expected


# --------------------------------------------------------------------------
# Valid trees that render
# --------------------------------------------------------------------------


@pytest.mark.parametrize("seed", [SEED, 7, 913])
def test_documents_are_valid_and_render_exactly(seed: int) -> None:
    for built in documents(seed, CORPUS):
        tree = built.tree
        assert DocTree.model_validate(tree.model_dump(mode="json")) == tree
        assert_matches_tree(tree, read_package(PRODUCER.render(tree)))


def test_tags_are_exactly_what_the_tree_backs() -> None:
    for built in population():
        assert built.tags == document_tags(built.tree)
        assert "feature:footnotes" in built.tags


# --------------------------------------------------------------------------
# Footnote counts and ids
# --------------------------------------------------------------------------


def test_every_document_has_two_to_forty_footnotes() -> None:
    counts = [len(built.tree.footnotes) for built in population()]
    assert min(counts) == MIN_FOOTNOTES == 2
    assert max(counts) == MAX_FOOTNOTES == 40
    assert 5 <= median(counts) <= 12
    assert sum(count >= 20 for count in counts) >= 10
    corpus = [len(built.tree.footnotes) for built in documents(SEED, CORPUS)]
    assert min(corpus) >= 2
    assert max(corpus) >= 20


def test_the_count_follows_the_body_length() -> None:
    assert footnote_count(100, 16) == MIN_FOOTNOTES
    assert footnote_count(9000, 16) == MAX_FOOTNOTES
    assert footnote_count(1000, 7) == 7


def test_ids_are_numbered_in_reference_order() -> None:
    for built in population():
        tree = built.tree
        order = [reference.id for reference in references(tree)]
        assert order == [f"fn-{number}" for number in range(1, len(order) + 1)]
        assert [note.id for note in tree.footnotes] == order


# --------------------------------------------------------------------------
# Where references sit
# --------------------------------------------------------------------------


def test_references_sit_mostly_after_sentences_and_clauses() -> None:
    places = Counter(placement(ref) for built in population() for ref in references(built.tree))
    total = sum(places.values())
    assert not [place for place in places if place.startswith("other")], places
    assert share(places["sentence"] + places["clause"], total) >= 0.6
    assert 0.45 <= share(places["sentence"], total) <= 0.7
    assert 0.07 <= share(places["clause"], total) <= 0.2
    for minority in ("word", "formatted", "heading", "item", "pair"):
        assert 0.02 <= share(places[minority], total) <= 0.15, (minority, places)


def test_every_placement_occurs_in_the_corpus_itself() -> None:
    places = {placement(ref) for built in documents(SEED, CORPUS) for ref in references(built.tree)}
    assert places == {"sentence", "clause", "word", "formatted", "heading", "item", "pair"}


def test_the_text_reads_the_same_without_the_references() -> None:
    """A reference has no text of its own and never splits a word, so removing
    it leaves no doubled or missing space."""
    for built in population():
        for ref in references(built.tree):
            assert ref.before, ref
            assert not ref.before[-1].isspace(), ref
            assert not is_emoji_code_point(ref.before[-1]), ref
            assert ref.after == "" or ref.after[0] in AFTER_REFERENCE, ref
            assert "link" not in ref.parents, ref
            assert "  " not in ref.text
            assert ref.text == ref.text.strip()


def test_pairs_are_exactly_two_references() -> None:
    pairs = 0
    for built in population():
        for run in iter_inline_runs(built.tree.blocks):
            kinds = "".join("r" if isinstance(inline, FootnoteRef) else "x" for inline in run)
            assert "rrr" not in kinds
            pairs += kinds.count("rr")
    assert pairs > 20


def test_a_reference_after_a_word_follows_a_content_word_and_never_splits_a_name() -> None:
    """In mid-sentence, a reference follows a content word: never an article,
    a preposition, an auxiliary or a form of address ("Frau¹ Köhler"), and
    never between two capitalised words, which mostly form one name ("Isla¹
    Doyle", "Projekt¹ Ahorn"). This holds inside emphasis and strong too."""
    checked = 0
    for built in population():
        for ref in references(built.tree):
            if ref.unit != "paragraph" or not ref.after.startswith(" "):
                continue
            word = ref.before.split()[-1].strip(WORD_EDGE)
            if not word or not word[-1].isalpha():
                continue
            checked += 1
            following = ref.after.split()[0].strip(WORD_EDGE)
            assert word.lower() not in FUNCTION_WORDS, ref
            assert word.lower() not in TITLES, ref
            assert not (word[0].isupper() and following[:1].isupper()), ref
    assert checked > 100


def test_a_reference_in_mid_sentence_follows_a_term() -> None:
    """ADR 0021 finding 6: a reference inside a sentence annotates a term.

    A capitalised word that does not open its sentence (a German noun, a name
    in either language, but not a month or a weekday), or in English text the
    head noun of one of the vocabulary's noun phrases; never an adjective, a
    verb or a numeral."""
    checked = 0
    for built in population():
        for ref in references(built.tree):
            if not ref.after.startswith(" "):
                continue
            head, _, word = ref.before.rpartition(" ")
            word = word.strip(WORD_EDGE)
            if not word or not word[-1].isalpha():
                continue
            checked += 1
            if word[0].isupper():
                assert head.strip(), ref
                assert head.rstrip()[-1] not in ".!?:…", ref
                assert word not in DATE_WORDS, ref
            else:
                assert detect_language(ref.before + ref.after) == "en", ref
                assert word.lower() in ENGLISH_TERMS, ref
    assert checked > 30


def test_sentence_references_sit_after_any_sentence_of_a_paragraph() -> None:
    """The known sentence ends are used: a reference after a sentence often
    has more of its paragraph after it, not only the paragraph's end."""
    inside = at_end = 0
    for built in population():
        for ref in references(built.tree):
            if ref.unit == "paragraph" and placement(ref) == "sentence":
                inside += ref.after != ""
                at_end += ref.after == ""
    assert 0.5 <= share(inside, inside + at_end) <= 0.9


# --------------------------------------------------------------------------
# What the notes contain
# --------------------------------------------------------------------------


def test_notes_range_from_two_words_to_several_sentences() -> None:
    lengths = [
        len(note_text(built.tree, note.id).split())
        for built in population()
        for note in built.tree.footnotes
    ]
    assert min(lengths) == 2
    assert max(lengths) >= 35
    assert 0.1 <= share(sum(length >= 20 for length in lengths), len(lengths)) <= 0.3
    assert 0.2 <= share(sum(length <= 5 for length in lengths), len(lengths)) <= 0.45


def test_a_minority_of_notes_has_two_paragraphs() -> None:
    paragraphs = Counter(
        len(note.blocks) for built in population() for note in built.tree.footnotes
    )
    assert set(paragraphs) == {1, 2}
    assert 0.06 <= share(paragraphs[2], sum(paragraphs.values())) <= 0.2


def test_notes_carry_formatting_links_and_unicode_stress() -> None:
    notes = [note for built in population() for note in built.tree.footnotes]
    formatted = linked = stressed = 0
    for note in notes:
        inlines = [inline for block in note.blocks for inline in iter_inlines(block.inlines)]
        formatted += any(isinstance(inline, Emphasis | Strong) for inline in inlines)
        links = [inline for inline in inlines if isinstance(inline, Link)]
        linked += bool(links)
        for found in links:
            assert EXAMPLE_LINK.fullmatch(found.href), found.href
            assert any(char.isalpha() for char in inline_text(found.inlines))
        text = " ".join(inline_text(block.inlines) for block in note.blocks)
        stressed += contains_typographic_quote(text) or contains_no_break_space(text)
    assert 0.15 <= share(formatted, len(notes)) <= 0.4
    assert 0.04 <= share(linked, len(notes)) <= 0.2
    assert 0.12 <= share(stressed, len(notes)) <= 0.45


def test_no_two_notes_of_a_document_say_the_same() -> None:
    for built in population():
        texts = [note_text(built.tree, note.id) for note in built.tree.footnotes]
        assert len(set(texts)) == len(texts), texts


def test_no_note_starts_with_a_digit_or_a_mark() -> None:
    for built in population():
        for note in built.tree.footnotes:
            first = inline_text(note.blocks[0].inlines)
            assert first[0].isalpha(), first
            assert not MARK_LIKE.match(first), first


def test_notes_are_written_in_the_language_of_their_reference() -> None:
    mismatches = checked = 0
    for built in population():
        tree = built.tree
        (language_tag,) = [tag for tag in built.tags if tag.startswith("lang:")]
        for ref in references(tree):
            note = detect_language(note_text(tree, ref.id))
            if note is None:
                continue
            if language_tag in ("lang:de", "lang:en"):
                assert note == language_tag.removeprefix("lang:"), (ref, note)
            elif ref.unit != "heading":
                checked += 1
                mismatches += note != detect_language(ref.text)
    assert checked > 50
    assert mismatches == 0


# --------------------------------------------------------------------------
# Text hygiene, languages, sizes, headings
# --------------------------------------------------------------------------


def _all_runs(tree: DocTree) -> Iterator[tuple[Inline, ...]]:
    yield from iter_inline_runs(tree.blocks)
    for note in tree.footnotes:
        yield from iter_inline_runs(note.blocks)


def test_all_text_is_clean() -> None:
    for built in population():
        for run in _all_runs(built.tree):
            text = inline_text(run)
            assert text_problems(text) == [], text
            assert text == text.strip(), text
            assert "  " not in text, text


def test_language_shares() -> None:
    tags = Counter(tag for built in population() for tag in built.tags if tag.startswith("lang:"))
    assert 0.3 <= share(tags["lang:de"], POPULATION) <= 0.5
    assert 0.3 <= share(tags["lang:en"], POPULATION) <= 0.5
    assert 0.12 <= share(tags["lang:mixed"], POPULATION) <= 0.3


def test_sizes_vary_from_one_page_to_about_fifteen() -> None:
    words = [word_count(built.tree) for built in population()]
    assert 250 <= min(words) < 450
    assert 5500 <= max(words) <= 9000
    assert 0.55 <= share(sum(count <= 1800 for count in words), POPULATION) <= 0.85
    tags = Counter(tag for built in population() for tag in built.tags if tag.startswith("length:"))
    assert 0.25 <= share(tags["length:short"], POPULATION) <= 0.55
    assert 0.35 <= share(tags["length:medium"], POPULATION) <= 0.6
    assert 0.05 <= share(tags["length:long"], POPULATION) <= 0.2


def test_no_two_headings_share_text_and_level() -> None:
    for built in population():
        headings = [
            (block.level, inline_text(block.inlines))
            for block in built.tree.blocks
            if isinstance(block, Heading)
        ]
        assert len(set(headings)) == len(headings), headings


def is_terms(tree: DocTree) -> bool:
    """Terms and conditions, recognised by their numbered sections."""
    texts = [inline_text(b.inlines) for b in tree.blocks if isinstance(b, Heading) and b.level > 1]
    return any(re.match(r"^(§\s?\d+ |\d+\. )", text) for text in texts)


def test_document_kinds_and_lists_vary() -> None:
    terms = lists = untitled = 0
    for built in population():
        blocks = built.tree.blocks
        terms += is_terms(built.tree)
        lists += any(isinstance(block, ListBlock) for block in blocks)
        untitled += not (isinstance(blocks[0], Heading) and blocks[0].level == 1)
    assert 0.1 <= share(terms, POPULATION) <= 0.3
    assert 0.25 <= share(lists, POPULATION) <= 0.5
    assert 0.03 <= share(untitled, POPULATION) <= 0.15


def test_terms_never_say_a_clause_twice_in_a_row() -> None:
    """Terms are written from a small pool of clauses. No paragraph or list
    says the same clause twice, and no paragraph starts with the clause the
    paragraph before it ended with."""
    terms = 0
    for built in population():
        if not is_terms(built.tree):
            continue
        terms += 1
        previous: str | None = None
        for block in built.tree.blocks:
            if isinstance(block, Paragraph):
                sentences = SENTENCE_BREAK.split(inline_text(block.inlines))
                assert sentences[0] != previous, sentences
                previous = sentences[-1]
            elif isinstance(block, ListBlock):
                sentences = [inline_text(item.inlines) for item in block.items]
            else:
                continue
            assert len(set(sentences)) == len(sentences), sentences
    assert terms > 20


# --------------------------------------------------------------------------
# The building blocks other categories compose
# --------------------------------------------------------------------------


def test_insert_references_keeps_the_text_and_places_exactly() -> None:
    run = make_inlines(["Der Umsatz stieg, ", strong("deutlich"), " und ", em("stark"), "."])
    placed = insert_references(
        run,
        [
            Placement(10, ("a",)),
            Placement(17, ("b", "c")),
            Placement(26, ("d",), inside=1),
            Placement(len(inline_text(run)), ("e",)),
        ],
    )
    assert inline_text(placed) == inline_text(run)
    assert placed == make_inlines(
        [
            "Der Umsatz",
            fn_ref("a"),
            " stieg,",
            fn_ref("b"),
            fn_ref("c"),
            " ",
            strong("deutlich", fn_ref("d")),
            " und ",
            em("stark"),
            ".",
            fn_ref("e"),
        ]
    )


def test_insert_references_refuses_to_split_a_formatted_run() -> None:
    run = make_inlines(["Ein ", strong("fettes Wort"), "."])
    with pytest.raises(ValueError, match="split"):
        insert_references(run, [Placement(9, ("a",))])
    with pytest.raises(ValueError, match="outside"):
        insert_references(run, [Placement(99, ("a",))])
    with pytest.raises(ValueError, match="inside emphasis or strong"):
        insert_references(
            make_inlines([link("https://example.org/", "Link")]), [Placement(4, ("a",), inside=0)]
        )


def test_anchors_never_split_words_formatting_or_emoji() -> None:
    """After the comma (outside the bold run), at the end of the bold run,
    after the full stop; not after the title "Frau", not after the verb
    "stiegen" (no term), not after "Ende", which opens a sentence, not after
    the emoji."""
    run = make_inlines(
        ["Die Zahlen, so ", strong("Frau Köhler,"), " stiegen deutlich. ", em("Ende"), " 👍"]
    )
    text = inline_text(run)
    sentence_end = len("Die Zahlen, so Frau Köhler, stiegen deutlich.")
    anchors = unit_anchors(0, Unit("paragraph", 0, run), [sentence_end])
    assert sorted((anchor.kind, anchor.offset, anchor.inside) for anchor in anchors) == [
        ("clause", 11, None),
        ("clause", 27, None),
        ("formatted", 27, 1),
        ("sentence", sentence_end, None),
    ]
    for anchor in anchors:
        assert not text[: anchor.offset][-1].isspace()
        assert text[anchor.offset] in AFTER_REFERENCE


def test_anchors_skip_function_words_forms_of_address_and_names() -> None:
    """No place after "von", "und", "die" or "Frau", and none inside the name
    "Isla Doyle", whether the first name is emphasised or not; none after the
    verb "nennt"; the terms "Bericht", "Köhler", "Doyle" and "Zahlen" take one."""
    plain = "Der Bericht von Frau Köhler und Isla Doyle nennt die Zahlen genau."
    formatted = make_inlines(
        [
            "Der Bericht von Frau Köhler und ",
            em("Isla"),
            " Doyle nennt ",
            strong("die"),
            " Zahlen genau.",
        ]
    )
    words = ("Bericht", "Köhler", "Doyle", "Zahlen")
    expected = [*(("word", plain.index(w) + len(w)) for w in words), ("sentence", len(plain))]
    for run in (make_inlines([plain]), formatted):
        anchors = unit_anchors(0, Unit("paragraph", 0, run), [len(plain)])
        assert inline_text(run) == plain
        assert [(anchor.kind, anchor.offset) for anchor in anchors] == expected


def test_headings_and_items_take_a_reference_at_their_end_only() -> None:
    title = make_inlines(["Jahresbericht 2025"])
    assert unit_anchors(3, Unit("heading", 0, title)) == [
        Anchor(3, 18, "heading", after_digit=True)
    ]
    assert unit_anchors(4, Unit("item", 1, title)) == [Anchor(4, 18, "item", after_digit=True)]
    assert unit_anchors(4, Unit("item", 1, make_inlines(["Bericht"]))) == [Anchor(4, 7, "item")]
    assert unit_anchors(5, Unit("item", 1, make_inlines(["Fertig. 👍"]))) == []


def _word_anchors(text: str) -> list[str]:
    anchors = unit_anchors(0, Unit("paragraph", 0, make_inlines([text])), [len(text)])
    return [text[: a.offset].split()[-1] for a in anchors if a.kind == "word"]


def test_mid_sentence_anchors_follow_german_nouns_only() -> None:
    """Not after the adjectives "neue" and "weitere", the verb "gilt", the
    adverb "sofort" or the numeral "drei"; after the nouns."""
    text = "Die neue Regel gilt ab sofort für drei weitere Standorte in der Region."
    assert _word_anchors(text) == ["Regel", "Standorte"]


def test_mid_sentence_anchors_follow_english_terms_only() -> None:
    """After the head noun of a noun phrase, not after the verb "rose", the
    adverb "sharply" or the month."""
    assert "machine" in ENGLISH_TERMS
    text = "The cost of the coffee machine rose sharply in March and stayed high."
    assert _word_anchors(text) == ["machine"]


def test_months_and_words_that_open_a_sentence_take_no_reference() -> None:
    """ "März" dates rather than names; "Schäfer" opens a sentence, which the
    anchors cannot tell from a noun; "Weiß" in mid-sentence is a name."""
    text = "Im März kamen alle. Schäfer und Weiß blieben bis Juni im Büro."
    assert _word_anchors(text) == ["Weiß"]


def test_choose_anchors_keeps_to_the_digit_budget() -> None:
    digits = [Anchor(unit, 9, "item", after_digit=True) for unit in range(10)]
    plain = [Anchor(10 + unit, 20, "sentence") for unit in range(20)]
    for budget in (0, 1, 2):
        for seed in range(20):
            chosen = choose_anchors(
                Rng(seed),
                [*digits, *plain],
                15,
                (("item", 9), ("sentence", 1)),
                digit_budget=budget,
            )
            assert sum(anchor.after_digit for anchor, _ in chosen) <= budget
            assert sum(refs for _, refs in chosen) == 15


def test_add_footnotes_puts_at_most_one_reference_after_a_digit() -> None:
    rooms = ListBlock(
        type="list",
        ordered=False,
        items=tuple(ListItem(inlines=make_inlines([f"Raum {n}"])) for n in range(101, 109)),
    )
    blocks: tuple[Block, ...] = (
        para("Die Räume sind gebucht. Die Schlüssel liegen bereit, so heißt es."),
        rooms,
        para("Die Liste wird jede Woche geprüft, und Änderungen gehen an alle."),
    )
    seen = 0
    for seed in range(40):
        new, _ = add_footnotes(Rng(seed), blocks, count=5, language="de")
        found = references_after_digits(new)
        assert found <= MAX_REFERENCES_AFTER_DIGITS
        seen += found
        none, _ = add_footnotes(Rng(seed), blocks, count=5, language="de", digit_budget=0)
        assert references_after_digits(none) == 0
    assert seen > 0, "the one reference after a digit stays possible"


def test_add_footnotes_on_blocks_built_elsewhere() -> None:
    table = Table(
        type="table",
        rows=(TableRow(cells=(TableCell(inlines=make_inlines(["Zelle mit Text."])),)),),
    )
    nested = ListBlock(
        type="list",
        ordered=False,
        items=(
            ListItem(
                inlines=make_inlines(["Erster Punkt der Liste."]),
                sublists=(
                    ListBlock(
                        type="list",
                        ordered=True,
                        items=(ListItem(inlines=make_inlines(["Ein Unterpunkt."])),),
                    ),
                ),
            ),
        ),
    )
    blocks: tuple[Block, ...] = (
        heading(1, "Bericht über das Jahr"),
        para("Die Zahlen sind gut. Die Kosten, so heißt es, bleiben im Rahmen."),
        table,
        nested,
        para("The figures for the year are good, and the outlook is stable."),
    )
    units = text_units(blocks)
    assert [unit.kind for unit in units] == ["heading", "paragraph", "item", "item", "paragraph"]
    for seed in range(30):
        new, notes = add_footnotes(Rng(seed), blocks, count=4, language="de")
        tree = DocTree(schema_version="1", blocks=new, footnotes=notes)
        assert new[2] is table
        assert len(notes) == 4
        assert [inline_text(run) for run in iter_inline_runs(new)] == [
            inline_text(run) for run in iter_inline_runs(blocks)
        ]
        for ref in references(tree):
            note = detect_language(note_text(tree, ref.id))
            expected: Language = "en" if "figures" in ref.text else "de"
            assert note in (None, expected), (ref, note)
            if ref.unit == "paragraph" and placement(ref) == "sentence":
                assert ref.after == "", "without sentence ends, only the paragraph end is one"


def test_add_footnotes_refuses_what_it_cannot_do() -> None:
    blocks = (para("Kurz."),)
    with pytest.raises(ValueError, match="no free place"):
        add_footnotes(Rng(1), blocks, count=3, language="de")
    with pytest.raises(ValueError, match="already reference"):
        add_footnotes(Rng(1), (para("Text", fn_ref("x"), "."),), count=1, language="de")
    with pytest.raises(ValueError, match="count"):
        add_footnotes(Rng(1), blocks, count=-1, language="de")
    assert add_footnotes(Rng(1), blocks, count=0, language="de") == (blocks, ())


def test_choose_anchors_keeps_places_apart_and_counts_pairs() -> None:
    anchors = [Anchor(0, offset, "sentence") for offset in range(5, 400, 5)]
    for seed in range(20):
        chosen = choose_anchors(Rng(seed), anchors, 12, (("sentence", 1), ("pair", 1)))
        assert sum(refs for _, refs in chosen) == 12
        offsets = [anchor.offset for anchor, _ in chosen]
        assert all(b - a >= 12 for a, b in itertools.pairwise(offsets))


@pytest.mark.parametrize("language", ["de", "en"])
def test_the_terms_writer_uses_every_clause_before_it_repeats_one(language: Language) -> None:
    write = TermsWriter(Rng(5))
    pool = len(NOTES_POOLS[language].terms_sentences)
    drawn = [write(Rng.from_labels("clause", k), language) for k in range(4 * pool)]
    assert len(set(drawn[:pool])) == pool
    for index, text in enumerate(drawn):
        assert text not in drawn[max(0, index - RECENT_CLAUSES) : index], (index, text)
        assert text[0].isupper()
        assert detect_language(text) == language
    again = TermsWriter(Rng(5))
    assert [again(Rng.from_labels("clause", k), language) for k in range(4 * pool)] == drawn


@pytest.mark.parametrize("kind", ["short", "source", "explanation", "terms", "long"])
@pytest.mark.parametrize("language", ["de", "en"])
def test_build_footnote(kind: NoteKind, language: Language) -> None:
    style = NoteStyle(title_format="quoted", link_share=1.0)
    for seed in range(30):
        note = build_footnote(Rng(seed), "n-7", language, style=style, kind=kind)
        assert note.id == "n-7"
        assert len(note.blocks) == (2 if kind == "long" else 1)
        text = " ".join(inline_text(block.inlines) for block in note.blocks)
        assert text[0].isalpha()
        assert detect_language(text) in (None, language)
        if kind == "source":
            assert any(isinstance(i, Link) for i in iter_inlines(note.blocks[0].inlines))
    plain = NoteStyle(title_format="quoted", plain_typography=True)
    for seed in range(60):
        note = build_footnote(Rng(seed), "n", language, style=plain)
        text = " ".join(inline_text(block.inlines) for block in note.blocks)
        assert not contains_typographic_quote(text)
        assert not contains_no_break_space(text)
