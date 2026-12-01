"""Category ``footnotes``: running text in which footnotes matter.

Documents are reports with sources, articles and terms and conditions, with
2 to 40 footnotes each. What makes footnotes hard to convert is where their
references sit and what the notes contain, so both vary:

* references sit mostly right after a sentence or a clause (after the full
  stop or the comma), and a minority directly after a word in the middle of a
  sentence, inside an emphasised or bold run, at the end of a heading or a
  list item, or two directly after one another;
* references are inserted at a position in the text, never with text of
  their own: removing them gives back the text exactly, so the sentence reads
  naturally without them, with no doubled or missing space;
* notes range from two words to several sentences; a minority has two
  paragraphs; citations set the cited work in italics or quotes and may link
  to the source; explanations may carry a bold label or an emphasised word.

A note never starts with a digit or a sign: the mark in front of it comes
from the word processor, and typed text that looked like a mark would be
counted as content by every reader.

Footnote ids are ``fn-1``, ``fn-2``, ... in the order of their references,
which is also the order of the footnotes in the tree.
"""

from __future__ import annotations

import itertools
import re
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Final, Literal

from docularity.corpus.build import Part, em, fn_ref, heading, link, strong
from docularity.corpus.build import inlines as make_inlines
from docularity.corpus.categories.base import BuiltDocument, document_tags
from docularity.corpus.categories.inline import SpanKind, format_text
from docularity.corpus.categories.note_blocks import (
    SENTENCES_PER_PARAGRAPH,
    Body,
    SentenceWriter,
    TextStyle,
    TitlePicker,
    assemble_body,
    body_words,
    main_language,
    plan_text_style,
    prose_writer,
    running_text,
    section_picker,
    section_starts,
    simple_list,
)
from docularity.corpus.content import (
    LANGUAGES,
    POOLS,
    Language,
    detect_language,
    document_title,
    english,
    german,
    outline_english,
)
from docularity.corpus.content.deal import Decks
from docularity.corpus.content.links import href
from docularity.corpus.content.notes import (
    NOTES_POOLS,
    capitalize_first,
    citation_parts,
    fill_note,
    source_href,
)
from docularity.corpus.content.stress import (
    DE_LOW_HIGH_QUOTES,
    EN_DOUBLE_QUOTES,
    NBSP,
    is_emoji_code_point,
    plain_typography,
)
from docularity.corpus.tree import (
    Block,
    DocTree,
    Emphasis,
    Footnote,
    FootnoteRef,
    Heading,
    Inline,
    ListBlock,
    ListItem,
    Paragraph,
    RenderHints,
    Strong,
    Text,
    inline_text,
    iter_inline_runs,
    iter_inlines,
)
from docularity.rng import Rng

type NoteKind = Literal["short", "source", "explanation", "terms", "long"]
type TitleFormat = Literal["italic", "quoted", "plain"]
type DocumentKind = Literal["report", "article", "terms"]
type UnitKind = Literal["heading", "paragraph", "item"]
type AnchorKind = Literal["sentence", "clause", "word", "formatted", "heading", "item"]
type PlacementKind = Literal["sentence", "clause", "word", "formatted", "heading", "item", "pair"]
type NotePool = Literal["short_notes", "explanations", "terms_notes", "addenda"]

MIN_FOOTNOTES: Final = 2
MAX_FOOTNOTES: Final = 40

DOCUMENT_KINDS: Final[tuple[tuple[DocumentKind, int], ...]] = (
    ("report", 50),
    ("article", 30),
    ("terms", 20),
)

#: (name, weight, min, max) of the body's running text in words. About 450
#: words make a page; footnotes come on top.
LENGTH_BUCKETS: Final = (
    ("short", 50, 250, 899),
    ("medium", 37, 900, 2400),
    ("long", 13, 2400, 6500),
)

#: Footnotes per 1000 body words: sparse notes, a normal report, a dense
#: academic apparatus.
DENSITIES: Final = (((3, 5), 35), ((5, 9), 40), ((9, 16), 25))

#: How a reference is placed, as weights. ``pair`` places two references
#: directly after one another. Kinds without a free place in the document are
#: left out of the draw.
PLACEMENT_WEIGHTS: Final[tuple[tuple[PlacementKind, int], ...]] = (
    ("sentence", 52),
    ("clause", 14),
    ("word", 9),
    ("formatted", 7),
    ("heading", 4),
    ("item", 9),
    ("pair", 5),
)

#: No two separately placed references come closer than this many characters
#: within one text unit.
MIN_GAP: Final = 12

#: The most places in one document where a reference directly follows a
#: digit ("944" and its mark): an engine that writes the mark as a plain digit
#: reads "9441". Real on amounts in tables, so kept as deliberate stress, but
#: rare, and tagged ``feature:footnote-after-digit`` (ADR 0024).
MAX_REFERENCES_AFTER_DIGITS: Final = 1

#: How often a note is drawn again when it would say exactly what an earlier
#: note of its document says.
NOTE_REDRAWS: Final = 20

#: A clause of terms and conditions comes back only after this many other
#: clauses of its language (see :class:`TermsWriter`).
RECENT_CLAUSES: Final = 8

NOTE_KINDS: Final[Mapping[DocumentKind, tuple[tuple[NoteKind, int], ...]]] = {
    "report": (("short", 30), ("source", 28), ("explanation", 30), ("long", 12)),
    "article": (("short", 22), ("source", 42), ("explanation", 24), ("long", 12)),
    "terms": (("short", 20), ("terms", 40), ("explanation", 25), ("long", 15)),
}

TITLE_FORMATS: Final[tuple[tuple[TitleFormat, int], ...]] = (
    ("italic", 45),
    ("quoted", 30),
    ("plain", 25),
)

#: Share of documents whose citations may link to their source, and the share
#: of citations that do in those documents.
LINKED_DOCUMENTS_SHARE: Final = 0.6
LINKED_CITATION_SHARE: Final = 0.6

#: Explanations: share with a bold label ("Hinweis:"), with an emphasised or
#: bold word, and with one or two more sentences of the note pools.
LABEL_SHARE: Final = 0.12
FORMAT_SHARE: Final = 0.25
MORE_SENTENCES_SHARE: Final = 0.3

LIST_SHARE: Final[Mapping[DocumentKind, float]] = {"report": 0.4, "article": 0.25, "terms": 0.35}
TERMS_SENTENCES_PER_PARAGRAPH: Final = ((1, 3), (2, 5), (3, 4), (4, 2))

_QUOTES: Final[Mapping[Language, tuple[str, str]]] = {
    "de": DE_LOW_HIGH_QUOTES,
    "en": EN_DOUBLE_QUOTES,
}
_NOTE_FORMAT_KINDS: Final[tuple[tuple[SpanKind, int], ...]] = (("emphasis", 1), ("strong", 1))
_WORD: Final = re.compile(r"[^ ]+")
_CLAUSE: Final = re.compile(r"[,;](?= )")
#: Punctuation that may directly follow a reference.
_CLOSING: Final = frozenset(",.;:!?…)»«“”‘’\"'")
#: Characters that end an emoji sequence; a reference never follows one.
_EMOJI_TAIL: Final = frozenset("\ufe0e\ufe0f\u200d")
_FUNCTION_WORDS: Final = frozenset[str]().union(*(POOLS[code].function_words for code in LANGUAGES))
#: Quotes and brackets around a word, which do not change which word it is.
_WORD_EDGE: Final = "„“”‘’»«\"'()"
#: What ends a sentence or a lead-in: a capitalised word after it opens one.
_SENTENCE_FINAL: Final = frozenset(".!?:…")
#: Capitalised words that date rather than name: months and weekdays.
DATE_WORDS: Final = frozenset(
    (*german.MONTHS, *german.WEEKDAYS, *english.MONTHS, *english.WEEKDAYS, "Sonntag", "Sunday")
)


def _head_noun(phrase: object) -> str:
    """The last word of a noun phrase ("the coffee machine" -> "machine")."""
    words = [word.strip(_WORD_EDGE + ".,;:!?’") for word in str(phrase).split()]
    return words[-1].lower() if words else ""


#: English nouns a mid-sentence reference may follow: the head nouns of the
#: noun phrases the English vocabulary puts into its slots (objects, places,
#: teams, products, dishes, activities, parts, devices and systems).
ENGLISH_TERMS: Final[frozenset[str]] = frozenset(
    noun
    for phrase in (
        *english.OBJECTS,
        *english.VENUES,
        *english.TEAMS,
        *english.PRODUCTS,
        *english.DISHES,
        *english.ACTIVITIES,
        *outline_english.DEVICES,
        *outline_english.SYSTEMS,
        *(part for words in outline_english.VOCABULARY.genres.values() for part in words.parts),
    )
    if (noun := _head_noun(phrase)).isalpha()
    and noun not in frozenset[str]().union(*(POOLS[code].function_words for code in LANGUAGES))
)


# --------------------------------------------------------------------------
# One footnote
# --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class NoteStyle:
    """How a document writes its footnotes; consistent within a document."""

    kinds: tuple[tuple[NoteKind, int], ...] = NOTE_KINDS["report"]
    title_format: TitleFormat = "italic"
    link_share: float = 0.0
    """Share of citations that link to their source."""
    plain_typography: bool = False

    def typeset(self, text: str) -> str:
        return plain_typography(text) if self.plain_typography else text


def plan_note_style(
    rng: Rng, *, document_kind: DocumentKind = "report", plain: bool = False
) -> NoteStyle:
    """Draw how a document of ``document_kind`` writes its notes: which kinds of
    note, how it sets cited titles, whether its citations link to sources."""
    linked = rng.chance(LINKED_DOCUMENTS_SHARE)
    return NoteStyle(
        kinds=NOTE_KINDS[document_kind],
        title_format=rng.weighted_choice(TITLE_FORMATS),
        link_share=LINKED_CITATION_SHARE if linked else 0.0,
        plain_typography=plain,
    )


def _citation(
    rng: Rng, language: Language, style: NoteStyle, decks: Decks | None = None
) -> list[Part]:
    before, work, after = citation_parts(rng.derive("text"), language, decks)
    before, work, after = style.typeset(before), style.typeset(work), style.typeset(after)
    if style.title_format == "quoted":
        opening, closing = _QUOTES[language]
        work_part: Part = style.typeset(f"{opening}{work}{closing}")
    elif style.title_format == "italic":
        work_part = em(work)
    else:
        work_part = work
    link_rng = rng.derive("link")
    if not link_rng.chance(style.link_share):
        return [before, work_part, after]
    target = source_href(link_rng)
    if link_rng.chance(0.5):
        return [before, link(target, work_part), after]
    pool = NOTES_POOLS[language]
    online: list[Part] = [" ", link(target, style.typeset(pool.online))]
    if link_rng.chance(0.5):
        retrieved = fill_note(pool.retrieved, language, link_rng.derive("date"))
        online.append(style.typeset(f", {retrieved}."))
    else:
        online.append(".")
    return [before, work_part, after, *online]


def _sentences(
    rng: Rng,
    language: Language,
    style: NoteStyle,
    pool: NotePool,
    count: int,
    decks: Decks | None = None,
) -> str:
    """``count`` sentences from the note pool named ``pool``, no template twice, as one text.

    With ``decks`` (one per document) the templates are dealt, so a document
    says a template again only after it has said every other one of its pool.
    """
    templates: tuple[str, ...] = getattr(NOTES_POOLS[language], pool)
    if decks is None:
        chosen = rng.sample(templates, count)
    else:
        chosen = list[str]()
        for _ in range(count):
            chosen.append(
                decks.draw(("note", pool, language), templates, accept=lambda t: t not in chosen)
            )
    return " ".join(
        capitalize_first(style.typeset(fill_note(template, language, rng))) for template in chosen
    )


def _formatted_note(rng: Rng, language: Language, style: NoteStyle, text: str) -> list[Part]:
    """A note's text, maybe with an emphasised or bold word, maybe behind a bold label."""
    format_rng = rng.derive("format")
    spans = 1 if format_rng.chance(FORMAT_SHARE) else 0
    parts: list[Part] = list(
        format_text(format_rng, text, span_count=spans, kinds=_NOTE_FORMAT_KINDS, href=href)
    )
    if rng.derive("label").chance(LABEL_SHARE):
        label = style.typeset(NOTES_POOLS[language].note_label)
        return [strong(label), " ", *parts]
    return parts


def footnote_paragraphs(
    rng: Rng, language: Language, style: NoteStyle, kind: NoteKind, decks: Decks | None = None
) -> list[list[Part]]:
    """The paragraphs of one note of ``kind``, as parts.

    Notes of several sentences continue with sentences of the same note
    pools, never with running text from elsewhere, so they read as one note.
    With ``decks`` (one per document) the note templates are dealt.
    """
    text_rng = rng.derive("text")
    if kind == "short":
        return [[_sentences(text_rng, language, style, "short_notes", 1, decks)]]
    if kind == "terms":
        return [[_sentences(text_rng, language, style, "terms_notes", 1, decks)]]
    if kind == "source":
        return [_citation(rng, language, style, decks)]
    extra_rng = rng.derive("extra")
    if kind == "explanation":
        count = 1 + (extra_rng.randint(1, 2) if extra_rng.chance(MORE_SENTENCES_SHARE) else 0)
        text = _sentences(text_rng, language, style, "explanations", count, decks)
        return [_formatted_note(rng, language, style, text)]
    first = _sentences(text_rng, language, style, "explanations", extra_rng.randint(2, 3), decks)
    second = _sentences(
        rng.derive("addendum"), language, style, "addenda", extra_rng.randint(1, 2), decks
    )
    return [_formatted_note(rng, language, style, first), [second]]


def build_footnote(
    rng: Rng,
    footnote_id: str,
    language: Language,
    *,
    style: NoteStyle | None = None,
    kind: NoteKind | None = None,
    decks: Decks | None = None,
) -> Footnote:
    """One footnote with id ``footnote_id``, written in ``language``.

    ``kind`` is drawn from the style's weights unless given: ``short`` (two
    to six words), ``source`` (a citation, maybe linked), ``explanation``
    (one to three sentences), ``terms`` (a contract clause note) or ``long``
    (two paragraphs). Pass the document's ``decks`` to deal the note
    templates across its notes.
    """
    style = style if style is not None else NoteStyle()
    chosen = kind if kind is not None else rng.derive("kind").weighted_choice(style.kinds)
    paragraphs = footnote_paragraphs(rng, language, style, chosen, decks)
    blocks = tuple(Paragraph(type="paragraph", inlines=make_inlines(parts)) for parts in paragraphs)
    return Footnote(type="footnote", id=footnote_id, blocks=blocks)


# --------------------------------------------------------------------------
# Where references go
# --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Unit:
    """A text-bearing unit of the body that can carry a reference."""

    kind: UnitKind
    block: int
    """Index of the top-level block the unit belongs to."""
    inlines: tuple[Inline, ...]


@dataclass(frozen=True, slots=True)
class Anchor:
    """A place for a reference: after ``offset`` characters of a unit's text."""

    unit: int
    offset: int
    kind: AnchorKind
    inside: int | None = None
    """For ``formatted``: the index of the top-level emphasis or strong run
    the reference goes into, as its last part."""
    after_digit: bool = False
    """The place directly follows a digit (see :data:`MAX_REFERENCES_AFTER_DIGITS`)."""


@dataclass(frozen=True, slots=True)
class Placement:
    """References inserted at one place of a run, in order."""

    offset: int
    ids: tuple[str, ...]
    inside: int | None = None


type UnitChange = Callable[[int, UnitKind, int, tuple[Inline, ...]], tuple[Inline, ...]]


def _map_list(
    block: ListBlock, block_index: int, counter: Iterator[int], change: UnitChange
) -> ListBlock:
    items: list[ListItem] = []
    for item in block.items:
        new = change(next(counter), "item", block_index, item.inlines)
        sublists = tuple(_map_list(sub, block_index, counter, change) for sub in item.sublists)
        same = new is item.inlines and all(
            a is b for a, b in zip(sublists, item.sublists, strict=True)
        )
        items.append(item if same else ListItem(inlines=new, sublists=sublists))
    if all(a is b for a, b in zip(items, block.items, strict=True)):
        return block
    return ListBlock(type="list", ordered=block.ordered, items=tuple(items))


def map_units(blocks: Sequence[Block], change: UnitChange) -> tuple[Block, ...]:
    """``blocks`` with every heading, paragraph and list item run passed through
    ``change(unit index, kind, block index, inlines)``, in document order.

    Tables are passed through untouched: references in table cells are left
    to the table categories. Blocks whose runs come back unchanged are kept
    as they are.
    """
    counter = itertools.count()
    out: list[Block] = []
    for block_index, block in enumerate(blocks):
        if isinstance(block, Heading):
            new = change(next(counter), "heading", block_index, block.inlines)
            same = new is block.inlines
            out.append(block if same else Heading(type="heading", level=block.level, inlines=new))
        elif isinstance(block, Paragraph):
            new = change(next(counter), "paragraph", block_index, block.inlines)
            out.append(block if new is block.inlines else Paragraph(type="paragraph", inlines=new))
        elif isinstance(block, ListBlock):
            out.append(_map_list(block, block_index, counter, change))
        else:
            out.append(block)
    return tuple(out)


def text_units(blocks: Sequence[Block]) -> list[Unit]:
    """Every unit of ``blocks`` that can carry a reference, in document order."""
    units: list[Unit] = []

    def collect(
        index: int, kind: UnitKind, block: int, run: tuple[Inline, ...]
    ) -> tuple[Inline, ...]:
        del index
        units.append(Unit(kind, block, run))
        return run

    map_units(blocks, collect)
    return units


def _top_level_spans(run: Sequence[Inline]) -> list[tuple[int, int, int, Inline]]:
    spans: list[tuple[int, int, int, Inline]] = []
    offset = 0
    for index, inline in enumerate(run):
        length = len(inline_text((inline,)))
        spans.append((offset, offset + length, index, inline))
        offset += length
    return spans


def _ends_in_emoji(text: str) -> bool:
    return is_emoji_code_point(text[-1]) or text[-1] in _EMOJI_TAIL


def _is_term(word: str, before: str, language: Language | None) -> bool:
    """Whether ``word``, after the text ``before``, names a thing: a noun or a name.

    A footnote in mid-sentence annotates a term ("die Kündigungsfrist¹",
    "the retention period¹"), never an adjective or a numeral. A capitalised
    word that does not open a sentence is a noun in German and a name in
    either language, except the names of months and weekdays, which date
    rather than name. In English text a lower-case word is a term only if it
    is the head noun of a noun phrase the vocabulary uses
    (:data:`ENGLISH_TERMS`); German writes every noun with a capital.
    """
    opens = not before.strip() or before.rstrip()[-1] in _SENTENCE_FINAL
    if word[:1].isupper():
        return not opens and word not in DATE_WORDS
    return language == "en" and word.lower() in ENGLISH_TERMS


def _takes_reference(word: str, rest: str, before: str, language: Language | None) -> bool:
    """Whether a reference reads naturally right after ``word``, followed by ``rest``.

    Only after a term (see :func:`_is_term`), never after a function word,
    which belongs to the words after it, and not between two capitalised
    words, which mostly form one name ("Frau Köhler", "Isla Doyle", "Projekt
    Ahorn").
    """
    bare = word.strip(_WORD_EDGE)
    following = rest.split(maxsplit=1)[0].strip(_WORD_EDGE) if rest.strip() else ""
    return (
        bare.lower() not in _FUNCTION_WORDS
        and not (bare[:1].isupper() and following[:1].isupper())
        and _is_term(bare, before, language)
    )


def unit_anchors(
    unit_index: int, unit: Unit, sentence_ends: Sequence[int] | None = None
) -> list[Anchor]:
    """Every place in ``unit`` where a reference reads naturally.

    Headings and list items take a reference at their end. Paragraphs take
    one after each known sentence end and after their last character, after
    a comma or semicolon followed by a space, after a term followed by a
    space, and at the end of an emphasised or bold run. Nothing is ever
    placed inside a word or strictly inside a formatted run or link, so
    removing the reference leaves the text exactly as it was. In mid-sentence,
    a reference follows only a term (see :func:`_takes_reference`), whether
    or not the term ends a formatted run. Each anchor records whether it
    directly follows a digit.
    """
    text = inline_text(unit.inlines)
    if not text:
        return []
    end = len(text)
    if unit.kind in ("heading", "item"):
        if text[-1].isspace() or _ends_in_emoji(text):
            return []
        return [Anchor(unit_index, end, unit.kind, after_digit=text[-1].isdigit())]
    language = detect_language(text)
    spans = _top_level_spans(unit.inlines)
    containers = [(start, stop) for start, stop, _, inline in spans if not isinstance(inline, Text)]

    def free(offset: int) -> bool:
        return (
            not text[offset - 1].isspace()
            and not _ends_in_emoji(text[:offset])
            and not any(start < offset < stop for start, stop in containers)
        )

    def natural(offset: int) -> bool:
        if offset == end or text[offset] != " ":
            return True
        head, _, word = text[:offset].rpartition(" ")
        word = word.strip(_WORD_EDGE)
        return not word[-1:].isalpha() or _takes_reference(word, text[offset:], head, language)

    def anchor(offset: int, kind: AnchorKind, inside: int | None = None) -> Anchor:
        return Anchor(unit_index, offset, kind, inside, text[offset - 1].isdigit())

    anchors: list[Anchor] = []
    ends = sorted({*(sentence_ends or ()), end})
    starts = {0, *(offset + 1 for offset in ends)}
    for offset in ends:
        if 0 < offset <= end and free(offset):
            anchors.append(anchor(offset, "sentence"))
    for match in _CLAUSE.finditer(text):
        if match.start() > 0 and free(match.end()):
            anchors.append(anchor(match.end(), "clause"))
    for match in _WORD.finditer(text):
        word, stop = match.group(), match.end()
        if (
            stop < end
            and match.start() not in starts
            and len(word) >= 4
            and all(char.isalpha() or char == "-" for char in word)
            and word[0].isalpha()
            and word[-1].isalpha()
            and natural(stop)
            and free(stop)
        ):
            anchors.append(anchor(stop, "word"))
    for start, stop, index, inline in spans:
        if (
            isinstance(inline, Emphasis | Strong)
            and stop > start
            and not text[stop - 1].isspace()
            and any(char.isalpha() for char in text[start:stop])
            and (stop == end or text[stop] == " " or text[stop] in _CLOSING)
            and natural(stop)
        ):
            anchors.append(anchor(stop, "formatted", index))
    return sorted(anchors, key=lambda found: (found.offset, found.kind))


def insert_references(run: Sequence[Inline], placements: Sequence[Placement]) -> tuple[Inline, ...]:
    """``run`` with footnote references inserted; its visible text stays the same.

    A placement at an offset where formatted runs meet goes between them, at
    the outermost level. A placement with ``inside`` goes at the end of that
    top-level emphasis or strong run instead. Placements may not fall strictly
    inside a formatted run or link.
    """
    total = len(inline_text(run))
    at: dict[int, list[str]] = {}
    into: dict[int, list[str]] = {}
    for placement in placements:
        if not 0 <= placement.offset <= total:
            raise ValueError(f"offset {placement.offset} is outside the run (0..{total})")
        if placement.inside is None:
            at.setdefault(placement.offset, []).extend(placement.ids)
        else:
            into.setdefault(placement.inside, []).extend(placement.ids)
    parts: list[Part] = []
    for start, stop, index, inline in _top_level_spans(run):
        parts.extend(fn_ref(identifier) for identifier in at.pop(start, []))
        if isinstance(inline, Text):
            cut = start
            for offset in sorted(offset for offset in at if start < offset < stop):
                parts.append(inline.text[cut - start : offset - start])
                parts.extend(fn_ref(identifier) for identifier in at.pop(offset))
                cut = offset
            parts.append(inline.text[cut - start :])
            continue
        if any(start < offset < stop for offset in at):
            raise ValueError("a reference may not split a formatted run or a link")
        identifiers = into.pop(index, None)
        if identifiers is None:
            parts.append(inline)
        elif isinstance(inline, Emphasis):
            parts.append(em(*inline.inlines, *(fn_ref(i) for i in identifiers)))
        elif isinstance(inline, Strong):
            parts.append(strong(*inline.inlines, *(fn_ref(i) for i in identifiers)))
        else:
            raise ValueError(f"references can only go inside emphasis or strong, not {inline}")
    parts.extend(fn_ref(identifier) for identifier in at.pop(total, []))
    if at or into:
        raise ValueError("some placements do not match the run")
    return make_inlines(parts)


def _fits(anchor: Anchor, taken: Mapping[int, list[int]]) -> bool:
    return all(abs(anchor.offset - offset) >= MIN_GAP for offset in taken.get(anchor.unit, ()))


def choose_anchors(
    rng: Rng,
    anchors: Sequence[Anchor],
    count: int,
    weights: Sequence[tuple[PlacementKind, int]] = PLACEMENT_WEIGHTS,
    *,
    digit_budget: int = MAX_REFERENCES_AFTER_DIGITS,
) -> list[tuple[Anchor, int]]:
    """Places for ``count`` references, each with how many references it gets (1 or 2).

    Each place is drawn by kind first, from the kinds that still have a free
    place, so a document without lists simply gets no list references. Two
    places in one unit stay :data:`MIN_GAP` characters apart, and at most
    ``digit_budget`` places directly follow a digit.
    """
    taken: dict[int, list[int]] = {}
    chosen: list[tuple[Anchor, int]] = []
    remaining = count
    budget = digit_budget
    while remaining > 0:
        draw = rng.derive("place", len(chosen))
        free = [
            anchor
            for anchor in anchors
            if _fits(anchor, taken) and (budget > 0 or not anchor.after_digit)
        ]
        if not free:
            raise ValueError(f"no free place left for {remaining} more footnote reference(s)")
        kinds = {anchor.kind for anchor in free}
        open_weights = [
            (kind, weight)
            for kind, weight in weights
            if (kind == "pair" and remaining >= 2 and kinds & {"sentence", "clause"})
            or kind in kinds
        ]
        kind = draw.weighted_choice(open_weights) if open_weights else "sentence"
        wanted = {"sentence", "clause"} if kind == "pair" else {kind}
        candidates = [anchor for anchor in free if anchor.kind in wanted] or free
        anchor = draw.choice(candidates)
        refs = 2 if kind == "pair" else 1
        chosen.append((anchor, refs))
        taken.setdefault(anchor.unit, []).append(anchor.offset)
        remaining -= refs
        budget -= anchor.after_digit
    return sorted(chosen, key=lambda pair: (pair[0].unit, pair[0].offset))


def _first_decided(candidates: Iterable[Language | None], fallback: Language) -> Language:
    for language in candidates:
        if language is not None:
            return language
    return fallback


def _unit_languages(units: Sequence[Unit], fallback: Language) -> list[Language]:
    """Each unit's language. A heading, or a unit whose language cannot be told,
    takes the language of the next unit that has one (its section's text)."""
    detected: list[Language | None] = [detect_language(inline_text(u.inlines)) for u in units]
    languages: list[Language] = [
        _first_decided(itertools.chain(detected[index:], reversed(detected[:index])), fallback)
        for index in range(len(units))
    ]
    return languages


def _note_texts(note: Footnote) -> tuple[str, ...]:
    return tuple(inline_text(block.inlines) for block in note.blocks)


def footnote_id(number: int) -> str:
    """The id of the ``number``-th footnote (from 1), in reference order."""
    return f"fn-{number}"


def add_footnotes(
    rng: Rng,
    blocks: Sequence[Block],
    *,
    count: int,
    language: Language,
    style: NoteStyle | None = None,
    sentence_ends: Mapping[int, Sequence[int]] | None = None,
    weights: Sequence[tuple[PlacementKind, int]] = PLACEMENT_WEIGHTS,
    decks: Decks | None = None,
    digit_budget: int = MAX_REFERENCES_AFTER_DIGITS,
) -> tuple[tuple[Block, ...], tuple[Footnote, ...]]:
    """Give ``blocks`` ``count`` footnotes: references placed, notes written.

    ``sentence_ends`` maps the index of a top-level paragraph to the offsets
    where its sentences end; without it, a paragraph's references go only
    after its last character, after commas and semicolons, after words and at
    the end of formatted runs, because a full stop inside a paragraph may end
    an abbreviation or a date rather than a sentence. Each note is written in
    the language of the text that references it (``language`` when that
    cannot be told), and a note that would say exactly what an earlier one
    says is drawn again. The note templates are dealt from ``decks`` (the
    document's own when it writes further notes elsewhere, else fresh ones).
    At most ``digit_budget`` references directly follow a digit.
    Returns the new blocks and the footnotes in reference order. Raises
    ``ValueError`` if ``blocks`` already reference footnotes or have too few
    places for ``count`` references.
    """
    if count < 0:
        raise ValueError(f"count must be >= 0, got {count}")
    if any(
        isinstance(inline, FootnoteRef)
        for run in iter_inline_runs(blocks)
        for inline in iter_inlines(run)
    ):
        raise ValueError("the blocks already reference footnotes")
    style = style if style is not None else NoteStyle()
    units = text_units(blocks)
    ends = sentence_ends or {}
    anchors = [
        anchor
        for index, unit in enumerate(units)
        for anchor in unit_anchors(
            index, unit, ends.get(unit.block) if unit.kind == "paragraph" else None
        )
    ]
    chosen = choose_anchors(
        rng.derive("anchors"), anchors, count, weights, digit_budget=digit_budget
    )
    referencing: list[int] = []
    placements: dict[int, list[Placement]] = {}
    for anchor, refs in chosen:
        identifiers = tuple(footnote_id(len(referencing) + k) for k in range(1, refs + 1))
        referencing.extend([anchor.unit] * refs)
        placements.setdefault(anchor.unit, []).append(
            Placement(anchor.offset, identifiers, anchor.inside)
        )

    def place(
        index: int, kind: UnitKind, block: int, run: tuple[Inline, ...]
    ) -> tuple[Inline, ...]:
        del kind, block
        return insert_references(run, placements[index]) if index in placements else run

    languages = _unit_languages(units, language)
    dealt = decks if decks is not None else Decks(rng.derive("decks"))
    notes: list[Footnote] = []
    written: set[tuple[str, ...]] = set()
    for number, unit in enumerate(referencing, start=1):
        note_rng = rng.derive("note", number)
        note = build_footnote(
            note_rng, footnote_id(number), languages[unit], style=style, decks=dealt
        )
        for attempt in range(NOTE_REDRAWS):
            if _note_texts(note) not in written:
                break
            note = build_footnote(
                note_rng.derive("redraw", attempt),
                footnote_id(number),
                languages[unit],
                style=style,
                decks=dealt,
            )
        written.add(_note_texts(note))
        notes.append(note)
    return map_units(blocks, place), tuple(notes)


# --------------------------------------------------------------------------
# The category
# --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class FootnotesPlan:
    kind: DocumentKind
    target_words: int
    density: int
    """Footnotes per 1000 body words."""
    text: TextStyle
    notes: NoteStyle
    first: Language
    has_title: bool
    title_style: bool
    with_list: bool


def plan_footnotes(rng: Rng) -> FootnotesPlan:
    """Draw everything about a footnotes document that is decided up front."""
    kind = rng.derive("kind").weighted_choice(DOCUMENT_KINDS)
    _, _, low, high = rng.derive("length").weighted_choice(
        [(bucket, bucket[1]) for bucket in LENGTH_BUCKETS]
    )
    density_rng = rng.derive("density")
    density_low, density_high = density_rng.weighted_choice(DENSITIES)
    text = plan_text_style(rng.derive("style"))
    has_title = kind != "report" or rng.derive("title").chance(0.85)
    return FootnotesPlan(
        kind=kind,
        target_words=rng.derive("words").randint(low, high),
        density=density_rng.randint(density_low, density_high),
        text=text,
        notes=plan_note_style(rng.derive("notes"), document_kind=kind, plain=text.plain_typography),
        first=main_language(rng.derive("first"), text.language),
        has_title=has_title,
        title_style=has_title and rng.derive("title-style").chance(0.5),
        with_list=rng.derive("list").chance(LIST_SHARE[kind]),
    )


def footnote_count(words: int, density: int) -> int:
    """How many footnotes a body of ``words`` words gets at ``density`` per 1000."""
    return max(MIN_FOOTNOTES, min(MAX_FOOTNOTES, round(words * density / 1000)))


def terms_sentence(rng: Rng, language: Language) -> str:
    """A clause of terms and conditions, drawn on its own; a document written
    from many clauses uses a :class:`TermsWriter`."""
    pool = NOTES_POOLS[language]
    return capitalize_first(fill_note(rng.choice(pool.terms_sentences), language, rng))


@dataclass
class TermsWriter:
    """Writes the clauses of one document's terms and conditions.

    Clauses drawn one by one soon follow themselves ("Eine Kündigung bedarf
    der Textform. Eine Kündigung bedarf der Textform."). This writer deals
    each language's clauses (see :mod:`docularity.corpus.content.deal`) and
    passes over the last :data:`RECENT_CLAUSES` it wrote, so every clause
    comes once before any comes twice, and no paragraph or list says one
    twice. ``rng`` of a call fills the clause's slots. Use one writer per
    document.
    """

    rng: Rng
    _decks: Decks = field(init=False, repr=False)
    _recent: dict[Language, list[str]] = field(
        default_factory=dict[Language, list[str]], init=False, repr=False
    )

    def __post_init__(self) -> None:
        self._decks = Decks(self.rng)

    def __call__(self, rng: Rng, language: Language) -> str:
        templates = NOTES_POOLS[language].terms_sentences
        recent = self._recent.setdefault(language, [])
        template = self._decks.draw(
            ("deck", language), templates, accept=lambda candidate: candidate not in recent
        )
        recent.append(template)
        del recent[:-RECENT_CLAUSES]
        return capitalize_first(fill_note(template, language, rng))


def _terms_heading(language: Language, number: int, title: str) -> str:
    return f"§{NBSP}{number} {title}" if language == "de" else f"{number}. {title}"


def _section_count(rng: Rng, plan: FootnotesPlan, paragraphs: int) -> int:
    if plan.kind == "terms":
        return max(1, min(paragraphs // 2 + rng.randint(0, 1), 15, paragraphs))
    if plan.kind == "article":
        return 0 if plan.target_words < 600 else rng.randint(0, min(3, paragraphs))
    return max(1, min(8, paragraphs, plan.target_words // 400 + rng.randint(0, 2)))


def _body(rng: Rng, plan: FootnotesPlan) -> Body:
    style = plan.text
    terms = plan.kind == "terms"
    writer: SentenceWriter = (
        TermsWriter(rng.derive("clauses"))
        if terms
        else prose_writer(style, Decks(rng.derive("decks")))
    )
    passages = running_text(
        rng.derive("text"),
        style,
        plan.target_words,
        first=plan.first,
        writer=writer,
        sentence_counts=TERMS_SENTENCES_PER_PARAGRAPH if terms else SENTENCES_PER_PARAGRAPH,
    )
    starts = section_starts(
        rng.derive("sections"),
        len(passages),
        _section_count(rng.derive("count"), plan, len(passages)),
    )
    level = 2 if plan.has_title else 1
    picker: TitlePicker
    if plan.kind == "terms":
        picker = TitlePicker(
            rng.derive("section-titles"),
            {code: NOTES_POOLS[code].terms_sections for code in LANGUAGES},
        )
    else:
        picker = section_picker(rng.derive("section-titles"))
    headings: dict[int, Heading] = {}
    for number, start in enumerate(starts, start=1):
        language = passages[start].language
        title = picker.pick(rng.derive("heading", number), language)
        if plan.kind == "terms":
            title = _terms_heading(language, number, title)
        headings[start] = heading(level, style.typeset(title))
    before: list[Block] = []
    if plan.has_title:
        title_rng = rng.derive("title")
        if plan.kind == "terms":
            pool = NOTES_POOLS[plan.first]
            title = capitalize_first(
                fill_note(title_rng.choice(pool.terms_titles), plan.first, title_rng)
            )
        else:
            title = document_title(title_rng, plan.first)
        before.append(heading(1, style.typeset(title)))
    after_passage: dict[int, list[Block]] = {}
    if plan.with_list and len(passages) >= 3:
        list_rng = rng.derive("list")
        position = list_rng.randint(1, len(passages) - 2)
        language = passages[position].language
        ordered = list_rng.chance(0.4 if plan.kind != "terms" else 0.8)
        after_passage[position] = [
            simple_list(
                list_rng,
                language,
                style,
                items=list_rng.randint(3, 6),
                ordered=ordered,
                writer=writer,
            )
        ]
    return assemble_body(passages, before=before, headings=headings, after_passage=after_passage)


def build_footnotes(rng: Rng, index: int) -> BuiltDocument:
    """Build footnotes document number ``index`` from its own stream ``rng``."""
    del index  # the stream already depends on the index
    plan = plan_footnotes(rng.derive("plan"))
    body = _body(rng.derive("body"), plan)
    count = footnote_count(body_words(body.blocks), plan.density)
    blocks, notes = add_footnotes(
        rng.derive("footnotes"),
        body.blocks,
        count=count,
        language=plan.first,
        style=plan.notes,
        sentence_ends=body.sentence_ends,
    )
    tree = DocTree(
        schema_version="1",
        blocks=blocks,
        footnotes=notes,
        render=RenderHints(title_style=plan.title_style),
    )
    return BuiltDocument(tree=tree, tags=document_tags(tree))
