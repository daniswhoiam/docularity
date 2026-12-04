"""Building blocks shared by the ``footnotes`` and ``header-footer`` categories.

Both categories are mostly running text: what they test sits next to it (a
footnote referenced from a sentence, a header above every page). This module
writes that running text so that it looks like the rest of the corpus:

* :class:`TextStyle` is drawn exactly as the prose category draws its plan,
  so languages, inline formatting, emoji and plain-typography documents come
  in the same proportions everywhere;
* :func:`running_text` writes paragraphs and remembers where each sentence
  ends, because a footnote reference belongs after a sentence, never inside
  an abbreviation or a date that merely looks like one;
* :class:`TitlePicker` hands out section titles without repeating one, so no
  two headings of a document share their text by accident;
* :func:`body_words` and :data:`WORDS_PER_PAGE` decide how many pages a body
  surely fills, which is what a first-page or even-page header needs.

Every draw comes from a child stream named after what it decides, as in the
prose category.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Final

from docularity.corpus.categories.inline import SpanKind, format_text
from docularity.corpus.categories.prose import LanguagePlan, plan_prose
from docularity.corpus.content import LANGUAGES, POOLS, Language, sentence
from docularity.corpus.content.deal import Decks
from docularity.corpus.content.links import href
from docularity.corpus.content.notes import capitalize_first, fill_note
from docularity.corpus.content.stress import contains_emoji, plain_typography
from docularity.corpus.tree import (
    AnyBlock,
    Block,
    Heading,
    ListBlock,
    ListItem,
    Paragraph,
    inline_text,
    iter_inline_runs,
)
from docularity.rng import Rng

#: The most words a page of body text holds. Real pages of 11-point text hold
#: more, so a body of ``n`` words surely fills ``ceil(n / 450)`` pages.
WORDS_PER_PAGE: Final = 450

#: Sentences per paragraph, as weights (the prose category's distribution).
SENTENCES_PER_PARAGRAPH: Final = (
    (1, 4),
    (2, 8),
    (3, 12),
    (4, 13),
    (5, 11),
    (6, 8),
    (7, 5),
    (8, 3),
)

#: How likely a mixed document keeps the language of the previous paragraph
#: (from the second paragraph on, which always switches).
LANGUAGE_RUN_CONTINUES: Final = 0.6

#: How many formatted runs a list item gets, as weights.
ITEM_SPAN_COUNTS: Final = ((0, 3), (1, 1))

type SentenceWriter = Callable[[Rng, Language], str]
"""Writes one sentence in a language: the general pool, or a pool of clauses."""


@dataclass(frozen=True, slots=True)
class TextStyle:
    """How a document's running text is written."""

    language: LanguagePlan
    emoji_rate: float
    span_counts: tuple[tuple[int, int], ...]
    kinds: tuple[tuple[SpanKind, int], ...]
    plain_typography: bool
    """Written with ASCII quotes, dashes and spaces only."""

    def typeset(self, text: str) -> str:
        return plain_typography(text) if self.plain_typography else text

    def sentence(self, rng: Rng, language: Language) -> str:
        """A sentence of the general pool, with this style's emoji rate."""
        return sentence(rng, language, emoji_rate=self.emoji_rate)


def plan_text_style(rng: Rng) -> TextStyle:
    """Draw a style exactly as the prose category draws its plan.

    The prose plan's length and heading decisions are not used; its language,
    formatting, emoji and typography draws are, so every category shows those
    features in the same proportions.
    """
    plan = plan_prose(rng)
    return TextStyle(
        language=plan.language,
        emoji_rate=plan.emoji_rate,
        span_counts=plan.span_counts,
        kinds=plan.kinds,
        plain_typography=plan.plain_typography,
    )


def prose_writer(style: TextStyle, decks: Decks) -> SentenceWriter:
    """Writes the general pool's sentences for one document, dealt from its ``decks``.

    A document says a template again only after it has said every other one
    (see :mod:`docularity.corpus.content.deal`); pass the same ``decks`` for
    all of a document's running text.
    """

    def write(rng: Rng, language: Language) -> str:
        return sentence(rng, language, emoji_rate=style.emoji_rate, decks=decks)

    return write


def main_language(rng: Rng, plan: LanguagePlan) -> Language:
    """The language a document starts in: its only one, or for mixed documents a draw."""
    return rng.choice(LANGUAGES) if plan == "mixed" else plan


def paragraph_language(
    rng: Rng, plan: LanguagePlan, index: int, previous: Language | None, first: Language
) -> Language:
    """Language of paragraph ``index``. Mixed documents switch at paragraph level."""
    if plan != "mixed":
        return plan
    if previous is None:
        return first
    other: Language = "en" if previous == "de" else "de"
    if index == 1 or not rng.chance(LANGUAGE_RUN_CONTINUES):
        return other
    return previous


# --------------------------------------------------------------------------
# Running text
# --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Passage:
    """A paragraph of running text and where its sentences end."""

    language: Language
    paragraph: Paragraph
    sentence_ends: tuple[int, ...]
    """Offsets in the paragraph's text right after each sentence's final
    punctuation, before an emoji the sentence may end with."""

    @property
    def words(self) -> int:
        return len(inline_text(self.paragraph.inlines).split())


def _without_emoji(sentence_text: str) -> str:
    """``sentence_text`` without the emoji a sentence of the pool may end with."""
    head, _, last = sentence_text.rpartition(" ")
    if head and contains_emoji(last) and not any(char.isalpha() for char in last):
        return head
    return sentence_text


def write_passage(
    rng: Rng,
    language: Language,
    style: TextStyle,
    *,
    sentences: int,
    writer: SentenceWriter | None = None,
) -> Passage:
    """One paragraph of ``sentences`` sentences, formatted like prose paragraphs."""
    if sentences < 1:
        raise ValueError(f"a passage needs at least one sentence, got {sentences}")
    write = writer if writer is not None else style.sentence
    text_rng = rng.derive("text")
    parts = [style.typeset(write(text_rng, language)) for _ in range(sentences)]
    ends: list[int] = []
    start = 0
    for part in parts:
        ends.append(start + len(_without_emoji(part)))
        start += len(part) + 1
    format_rng = rng.derive("format")
    formatted = format_text(
        format_rng,
        " ".join(parts),
        span_count=format_rng.weighted_choice(style.span_counts),
        kinds=style.kinds,
        href=href,
    )
    return Passage(language, Paragraph(type="paragraph", inlines=formatted), tuple(ends))


def running_text(
    rng: Rng,
    style: TextStyle,
    target_words: int,
    *,
    first: Language,
    writer: SentenceWriter | None = None,
    sentence_counts: Sequence[tuple[int, int]] = SENTENCES_PER_PARAGRAPH,
) -> list[Passage]:
    """Paragraphs until at least ``target_words`` words are written (at least one).

    ``first`` is the language of the first paragraph; documents that are not
    mixed stay in their one language.
    """
    passages: list[Passage] = []
    words = 0
    previous: Language | None = None
    while not passages or words < target_words:
        index = len(passages)
        paragraph_rng = rng.derive("paragraph", index)
        language = paragraph_language(
            paragraph_rng.derive("language"), style.language, index, previous, first
        )
        count = paragraph_rng.derive("count").weighted_choice(sentence_counts)
        passage = write_passage(paragraph_rng, language, style, sentences=count, writer=writer)
        passages.append(passage)
        words += passage.words
        previous = language
    return passages


def section_starts(rng: Rng, paragraph_count: int, sections: int) -> list[int]:
    """Paragraph indexes before which a section heading goes, in order.

    Up to two paragraphs may come before the first section, and every section
    gets at least one paragraph.
    """
    sections = min(sections, paragraph_count)
    if sections <= 0:
        return []
    intro = rng.randint(0, min(2, paragraph_count - sections))
    cuts = sorted(rng.sample(range(1, paragraph_count - intro), sections - 1))
    return [intro, *(intro + cut for cut in cuts)]


@dataclass
class TitlePicker:
    """Hands out titles from per-language template pools without repeating a template.

    Templates of one pool differ in their fixed words, so titles drawn from
    different templates never share their text: a document never gets two
    headings with the same text by accident.
    """

    rng: Rng
    templates: Mapping[Language, Sequence[str]]
    _orders: dict[Language, list[int]] = field(
        default_factory=dict[Language, list[int]], init=False, repr=False
    )

    def capacity(self, language: Language) -> int:
        """How many titles are left in ``language``."""
        if language in self._orders:
            return len(self._orders[language])
        return len(self.templates[language])

    def pick(self, rng: Rng, language: Language, fixed: Mapping[str, str] | None = None) -> str:
        if language not in self._orders:
            count = len(self.templates[language])
            self._orders[language] = self.rng.derive("order", language).shuffled(range(count))
        order = self._orders[language]
        if not order:
            raise ValueError(f"no unused title templates left in {language!r}")
        template = self.templates[language][order.pop(0)]
        return capitalize_first(fill_note(template, language, rng, fixed))


def section_picker(rng: Rng) -> TitlePicker:
    """A picker over the general section titles of the sentence pools."""
    return TitlePicker(rng, {code: POOLS[code].section_titles for code in LANGUAGES})


def simple_list(
    rng: Rng,
    language: Language,
    style: TextStyle,
    *,
    items: int,
    ordered: bool,
    writer: SentenceWriter | None = None,
) -> ListBlock:
    """A flat list whose items are sentences, the way reports list their key points."""
    if items < 1:
        raise ValueError(f"a list needs at least one item, got {items}")
    write = writer if writer is not None else style.sentence
    list_items: list[ListItem] = []
    for index in range(items):
        item_rng = rng.derive("item", index)
        text = style.typeset(write(item_rng.derive("text"), language))
        format_rng = item_rng.derive("format")
        formatted = format_text(
            format_rng,
            text,
            span_count=format_rng.weighted_choice(ITEM_SPAN_COUNTS),
            kinds=style.kinds,
            href=href,
        )
        list_items.append(ListItem(inlines=formatted))
    return ListBlock(type="list", ordered=ordered, items=tuple(list_items))


@dataclass(frozen=True, slots=True)
class Body:
    """Body blocks, and the known sentence ends of the paragraphs among them."""

    blocks: tuple[Block, ...]
    sentence_ends: Mapping[int, tuple[int, ...]]
    """Block index -> sentence ends, for every paragraph written as a :class:`Passage`."""


def assemble_body(
    passages: Sequence[Passage],
    *,
    before: Sequence[Block] = (),
    headings: Mapping[int, Heading] | None = None,
    after_passage: Mapping[int, Sequence[Block]] | None = None,
    after: Sequence[Block] = (),
) -> Body:
    """Lay out ``passages`` with the blocks around them.

    ``before`` comes first (a title, memo fields), ``headings[i]`` goes right
    before passage ``i``, ``after_passage[i]`` right after it (a list), and
    ``after`` closes the body (a letter's closing).
    """
    blocks: list[Block] = list(before)
    ends: dict[int, tuple[int, ...]] = {}
    headings = headings or {}
    after_passage = after_passage or {}
    for index, passage in enumerate(passages):
        if index in headings:
            blocks.append(headings[index])
        ends[len(blocks)] = passage.sentence_ends
        blocks.append(passage.paragraph)
        blocks.extend(after_passage.get(index, ()))
    blocks.extend(after)
    return Body(tuple(blocks), ends)


def body_words(blocks: Sequence[AnyBlock]) -> int:
    """Whitespace-separated words of the body's visible text (tables included)."""
    return sum(len(inline_text(run).split()) for run in iter_inline_runs(blocks))


def sure_pages(words: int) -> int:
    """How many pages a body of ``words`` words fills at the least."""
    return max(1, math.ceil(words / WORDS_PER_PAGE))
