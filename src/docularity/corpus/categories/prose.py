"""Category ``prose``: running text with few headings.

A prose document is a sequence of paragraphs, optionally under a title and up
to four section headings. It exercises plain text extraction (the bulk of
``text_f1``), inline formatting edges and Unicode handling, without the
structural features the other categories focus on.

Every draw comes from a child stream of the document's :class:`Rng` named
after what it decides (``plan``, ``paragraph`` *i*, ``heading`` *k*), so a
change in how one part is generated does not shift the content of another.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final, Literal

from docularity.corpus.build import heading
from docularity.corpus.categories.base import BuiltDocument, document_tags
from docularity.corpus.categories.inline import SpanKind, format_text
from docularity.corpus.content import (
    LANGUAGES,
    Language,
    document_title,
    section_title,
    sentence,
)
from docularity.corpus.content.deal import Decks
from docularity.corpus.content.links import href
from docularity.corpus.content.stress import plain_typography
from docularity.corpus.tree import Block, DocTree, Paragraph, RenderHints
from docularity.rng import Rng

type LanguagePlan = Literal["de", "en", "mixed"]

#: (name, weight, min words, max words). About 450 words make a page.
LENGTH_BUCKETS: Final = (
    ("short", 55, 150, 899),
    ("medium", 30, 900, 2999),
    ("long", 15, 3000, 9000),
)
LANGUAGE_PLANS: Final[tuple[tuple[LanguagePlan, int], ...]] = (("de", 2), ("en", 2), ("mixed", 1))
HEADINGLESS_SHARE: Final = 0.2
MAX_SECTIONS: Final = 4

_SENTENCES_PER_PARAGRAPH: Final = (
    (1, 4),
    (2, 8),
    (3, 12),
    (4, 13),
    (5, 11),
    (6, 8),
    (7, 5),
    (8, 3),
)
_SPAN_COUNTS: Final = (
    ((0, 1),),
    ((0, 6), (1, 3), (2, 1)),
    ((0, 3), (1, 4), (2, 2), (3, 1)),
)
_SPAN_COUNT_WEIGHTS: Final = (2, 5, 3)
_PLAIN_KINDS: Final[tuple[tuple[SpanKind, int], ...]] = (
    ("emphasis", 6),
    ("strong", 6),
    ("strong-emphasis", 2),
)
_LINK_KINDS: Final[tuple[tuple[SpanKind, int], ...]] = (("link", 4), ("link-strong", 2))
_LINKS_SHARE: Final = 0.65
_EMOJI_RATES: Final = ((0.0, 3), (1 / 12, 2))
_LANGUAGE_RUN_CONTINUES: Final = 0.6
_PLAIN_TYPOGRAPHY_SHARE: Final = 0.2


@dataclass(frozen=True, slots=True)
class ProsePlan:
    target_words: int
    language: LanguagePlan
    has_title: bool
    title_style: bool
    sections: int
    emoji_rate: float
    span_counts: tuple[tuple[int, int], ...]
    kinds: tuple[tuple[SpanKind, int], ...]
    plain_typography: bool
    """Written with ASCII quotes, dashes and spaces only: a control group for
    the typographic stress features."""

    def typeset(self, text: str) -> str:
        return plain_typography(text) if self.plain_typography else text


def plan_prose(rng: Rng) -> ProsePlan:
    _, _, low, high = rng.weighted_choice([(bucket, bucket[1]) for bucket in LENGTH_BUCKETS])
    headingless = rng.chance(HEADINGLESS_SHARE)
    has_title = not headingless and rng.chance(0.7)
    sections = 0 if headingless else rng.randint(0 if has_title else 1, MAX_SECTIONS)
    span_counts = rng.weighted_choice(list(zip(_SPAN_COUNTS, _SPAN_COUNT_WEIGHTS, strict=True)))
    kinds = _PLAIN_KINDS + (_LINK_KINDS if rng.chance(_LINKS_SHARE) else ())
    return ProsePlan(
        target_words=rng.randint(low, high),
        language=rng.weighted_choice(LANGUAGE_PLANS),
        has_title=has_title,
        title_style=has_title and rng.chance(0.5),
        sections=sections,
        emoji_rate=rng.weighted_choice(_EMOJI_RATES),
        span_counts=span_counts,
        kinds=kinds,
        plain_typography=rng.chance(_PLAIN_TYPOGRAPHY_SHARE),
    )


def _paragraph_language(
    rng: Rng, plan: ProsePlan, index: int, previous: Language | None
) -> Language:
    """Language of paragraph ``index``. Mixed documents switch at paragraph level."""
    if plan.language != "mixed":
        return plan.language
    other: Language = "en" if previous == "de" else "de"
    if previous is None:
        return rng.choice(LANGUAGES)
    if index == 1 or not rng.chance(_LANGUAGE_RUN_CONTINUES):
        return other
    return previous


def _paragraphs(rng: Rng, plan: ProsePlan) -> list[tuple[Language, Paragraph]]:
    """Paragraphs until the target is reached; the document's sentences are dealt."""
    decks = Decks(rng.derive("decks"))
    paragraphs: list[tuple[Language, Paragraph]] = []
    words = 0
    previous: Language | None = None
    while words < plan.target_words:
        index = len(paragraphs)
        paragraph_rng = rng.derive("paragraph", index)
        language = _paragraph_language(paragraph_rng.derive("language"), plan, index, previous)
        text_rng = paragraph_rng.derive("text")
        count = text_rng.weighted_choice(_SENTENCES_PER_PARAGRAPH)
        text = plan.typeset(
            " ".join(
                sentence(text_rng, language, emoji_rate=plan.emoji_rate, decks=decks)
                for _ in range(count)
            )
        )
        format_rng = paragraph_rng.derive("format")
        inlines = format_text(
            format_rng,
            text,
            span_count=format_rng.weighted_choice(plan.span_counts),
            kinds=plan.kinds,
            href=href,
        )
        paragraphs.append((language, Paragraph(type="paragraph", inlines=inlines)))
        words += len(text.split())
        previous = language
    return paragraphs


def _section_starts(rng: Rng, paragraph_count: int, sections: int) -> list[int]:
    """Paragraph indexes before which a section heading goes, in order."""
    sections = min(sections, paragraph_count)
    if sections == 0:
        return []
    intro = rng.randint(0, min(2, paragraph_count - sections))
    remaining = paragraph_count - intro
    cuts = sorted(rng.sample(range(1, remaining), sections - 1))
    return [intro, *(intro + cut for cut in cuts)]


def build_prose(rng: Rng, index: int) -> BuiltDocument:
    """Build prose document number ``index`` from its own stream ``rng``."""
    del index  # the stream already depends on the index; prose has no fixed variants
    plan = plan_prose(rng.derive("plan"))
    paragraphs = _paragraphs(rng, plan)
    starts = _section_starts(rng.derive("sections"), len(paragraphs), plan.sections)
    section_level = 2 if plan.has_title else 1

    blocks: list[Block] = []
    if plan.has_title:
        title_language = plan.language if plan.language != "mixed" else paragraphs[0][0]
        title = document_title(rng.derive("title"), title_language)
        blocks.append(heading(1, plan.typeset(title)))
    for position, (language, paragraph) in enumerate(paragraphs):
        if position in starts:
            title = section_title(rng.derive("heading", starts.index(position)), language)
            blocks.append(heading(section_level, plan.typeset(title)))
        blocks.append(paragraph)

    tree = DocTree(
        schema_version="1",
        blocks=tuple(blocks),
        render=RenderHints(title_style=plan.title_style),
    )
    return BuiltDocument(tree=tree, tags=document_tags(tree))
