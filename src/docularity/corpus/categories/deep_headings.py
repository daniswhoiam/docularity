"""Category ``deep-headings``: documents whose point is their outline.

A deep-headings document is a manual, a specification, a set of house rules or
a staff handbook: at least eight headings on at least four levels, with short
paragraphs between them and sometimes none (a chapter heading followed
straight by its first section). It exercises heading detection and relative
heading levels the way real structured documents do.

How an outline is drawn
-----------------------
* A document opens with a title in the word processor's *Title* style (about a
  third of them), with a title as an ordinary level-1 heading, or straight
  with its first chapter.
* Chapters stand at the top content level: 1, or 2 below a title. Below a
  chapter the headings follow a random walk that goes one level deeper, stays,
  or comes back up, so chapters range from flat to deeply branched; one
  chapter always dives to the document's deepest level (4 to 6), so every
  level in between occurs.
* About a fifth of the documents skip a level somewhere, as real documents do
  when someone picks "Heading 3" straight after "Heading 1": the subheadings
  of one heading are moved a level deeper. Skips are measured on the tree and
  tagged ``feature:skipped-heading-level``, as in every category
  (:func:`docularity.corpus.categories.base.document_tags`).
* Numbering, where a document has it, is typed text ("2.3.1 Wartungsplan",
  "§ 4 Nachtruhe") and part of the heading like everything a reader sees. It
  follows the intended outline, also where a skip moved a heading.
* Chapters follow the order of the genre's chapters (a manual starts with
  its safety notes and ends with its technical data), and the sections below
  a chapter belong to its topic.
* Heading texts are distinct within a document; some carry emphasis, bold or
  a link, and a few are ten words long or more.

Every draw comes from a child stream of the document's :class:`Rng` named
after what it decides, as in the prose category. The building blocks are
public so that other categories can compose documents from them:
:func:`plan_outline_style`, :func:`outline_levels`, :func:`skip_levels`,
:func:`heading_languages`, :func:`section_labels`, :func:`chapter_positions`,
:class:`HeadingWriter`, :func:`document_sentences`, :func:`outline_paragraph` and
:func:`outline_blocks`.

The sentences of a document are dealt from its pools (ADR 0024): a template
comes back only once its pool is used up, and a paragraph in a chapter draws
on the sentences that belong to that chapter.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final, Literal

from docularity.corpus.build import heading
from docularity.corpus.categories.base import BuiltDocument, document_tags
from docularity.corpus.categories.inline import SpanKind, format_text
from docularity.corpus.content import LANGUAGES, MARKDOWN_SENTENCE_RATE, Language, sentence
from docularity.corpus.content.links import href
from docularity.corpus.content.outline import (
    OutlineSentences,
    Tier,
    chapter_count,
    chapter_sections,
    continuation_word,
    outline_chapter,
    outline_heading,
    outline_title,
    phrase_key,
    section_label,
)
from docularity.corpus.content.outline_model import GENRES, Genre
from docularity.corpus.content.stress import EMOJI, plain_typography
from docularity.corpus.tree import Block, DocTree, Heading, Paragraph, RenderHints
from docularity.rng import Rng

type LanguagePlan = Literal["de", "en", "mixed"]
type Opening = Literal["title-style", "title", "chapters"]
type Numbering = Literal["none", "decimal", "section-sign"]

MAX_LEVEL: Final = 6
MIN_HEADINGS: Final = 8
MIN_LEVELS: Final = 4
MAX_HEADINGS: Final = 160
MAX_CHAPTERS: Final = 12
#: A sentence does not come back within this many sentences of a document,
#: about one and a half pages.
RECENT_SENTENCES: Final = 60

#: (name, weight, min words, max words). About 450 words make a page.
LENGTH_BUCKETS: Final = (
    ("short", 52, 300, 899),
    ("medium", 39, 900, 2999),
    ("long", 9, 3000, 7000),
)
LANGUAGE_PLANS: Final[tuple[tuple[LanguagePlan, int], ...]] = (("de", 2), ("en", 2), ("mixed", 1))
OPENINGS: Final[tuple[tuple[Opening, int], ...]] = (
    ("title-style", 1),
    ("title", 1),
    ("chapters", 1),
)
DEEPEST_LEVELS: Final = ((4, 7), (5, 7), (6, 6))
SKIP_SHARE: Final = 0.2
SKIP_COUNTS: Final = ((1, 4), (2, 1))
NUMBERING: Final[Mapping[Genre, tuple[tuple[Numbering, int], ...]]] = MappingProxyType(
    {
        "manual": (("none", 1), ("decimal", 1)),
        "specification": (("none", 1), ("decimal", 4)),
        "rules": (("none", 3), ("decimal", 2), ("section-sign", 5)),
        "handbook": (("none", 3), ("decimal", 2)),
    }
)

#: Paragraphs after a heading that has subheadings: often none.
_INTRO_PARAGRAPHS: Final = ((0, 10), (1, 7), (2, 2))
#: Paragraphs after a heading without subheadings, one distribution per document.
_LEAF_PARAGRAPHS: Final = (
    (((1, 7), (2, 3)), 1),
    (((1, 5), (2, 4), (3, 1)), 2),
    (((1, 3), (2, 4), (3, 2), (4, 1)), 1),
)
_EMPTY_SECTION_SHARE: Final = 0.04
_SENTENCES_PER_PARAGRAPH: Final = ((1, 30), (2, 34), (3, 22), (4, 10), (5, 4))
_SENTENCE_REDRAWS: Final = 10
#: No two sentences of one paragraph share this many opening words.
_OPENING_WORDS: Final = 3

#: Sizing: the words a heading brings with it, as measured on generated documents.
_HEADING_WORDS: Final = 3.5
_PARAGRAPH_WORDS: Final = 24.0
_LEAF_SHARE: Final = 0.55

_SPAN_COUNTS: Final = (
    ((0, 1),),
    ((0, 6), (1, 3), (2, 1)),
    ((0, 3), (1, 4), (2, 2)),
)
_SPAN_COUNT_WEIGHTS: Final = (2, 5, 3)
_PLAIN_KINDS: Final[tuple[tuple[SpanKind, int], ...]] = (
    ("emphasis", 6),
    ("strong", 6),
    ("strong-emphasis", 2),
)
_LINK_KINDS: Final[tuple[tuple[SpanKind, int], ...]] = (("link", 4), ("link-strong", 2))
_HEADING_KINDS: Final[tuple[tuple[SpanKind, int], ...]] = (
    ("emphasis", 4),
    ("strong", 4),
    ("strong-emphasis", 1),
)
_HEADING_LINK_KINDS: Final[tuple[tuple[SpanKind, int], ...]] = (("link", 2), ("link-strong", 1))
_LINKS_SHARE: Final = 0.65
_HEADING_FORMAT_RATES: Final = ((0.0, 2), (0.1, 2), (0.25, 1))
_LONG_HEADING_RATES: Final = ((0.0, 1), (0.05, 1))
_EMOJI_RATES: Final = ((0.0, 3), (1 / 12, 2))
_HEADING_EMOJI_RATE: Final = 0.05
_PLAIN_TYPOGRAPHY_SHARE: Final = 0.2
_NO_BREAK_LABEL_SHARE: Final = 0.85
_LANGUAGE_RUN_CONTINUES: Final = 0.5

#: The walk below a chapter, by the current depth (0 is the chapter itself).
_DOWN_WEIGHTS: Final = (1, 6, 4, 3, 3)
_SAME_WEIGHT: Final = 5
_UP_ONE_WEIGHT: Final = 3
_UP_FURTHER_WEIGHT: Final = 1

#: Which vocabulary tier a heading draws from, by its depth below the chapter level.
_TIERS_BY_DEPTH: Final[tuple[tuple[tuple[Tier, int], ...], ...]] = (
    (("chapter", 19), ("section", 1)),
    (("section", 16), ("detail", 4)),
    (("detail", 3), ("section", 1)),
)
#: Share of documents whose first chapter is the genre's opening chapter.
_OPENING_CHAPTER_SHARE: Final = 0.75
#: An unused heading phrase is drawn from its own tier this often, then from
#: the other tiers in turn up to ``_DRAWS`` times, then numbered ("Teil 2").
_DRAWS_PER_TIER: Final = 12
_DRAWS: Final = 40
_FALLBACK_TIERS: Final[tuple[Tier, ...]] = ("detail", "section", "chapter")


@dataclass(frozen=True, slots=True)
class OutlineStyle:
    """How the headings and paragraphs of one document are written."""

    genre: Genre
    numbering: Numbering
    no_break_labels: bool
    """Join "§" and its number with a no-break space."""
    leaf_paragraphs: tuple[tuple[int, int], ...]
    """(count, weight): paragraphs after a heading without subheadings."""
    span_counts: tuple[tuple[int, int], ...]
    kinds: tuple[tuple[SpanKind, int], ...]
    heading_kinds: tuple[tuple[SpanKind, int], ...]
    heading_format_rate: float
    """Share of headings with one formatted run."""
    long_heading_rate: float
    """Share of headings below the chapters drawn from the long headings."""
    emoji_rate: float
    heading_emoji_rate: float
    plain_typography: bool
    """Written with ASCII quotes, dashes and spaces only, as in the prose category."""

    def typeset(self, text: str) -> str:
        return plain_typography(text) if self.plain_typography else text


def plan_outline_style(rng: Rng, genre: Genre | None = None) -> OutlineStyle:
    """Draw how one document looks; its genre too, unless ``genre`` is given."""
    chosen = rng.choice(GENRES) if genre is None else genre
    links = rng.chance(_LINKS_SHARE)
    emoji_rate = rng.weighted_choice(_EMOJI_RATES)
    span_counts = rng.weighted_choice(list(zip(_SPAN_COUNTS, _SPAN_COUNT_WEIGHTS, strict=True)))
    return OutlineStyle(
        genre=chosen,
        numbering=rng.weighted_choice(NUMBERING[chosen]),
        no_break_labels=rng.chance(_NO_BREAK_LABEL_SHARE),
        leaf_paragraphs=rng.weighted_choice(_LEAF_PARAGRAPHS),
        span_counts=span_counts,
        kinds=_PLAIN_KINDS + (_LINK_KINDS if links else ()),
        heading_kinds=_HEADING_KINDS + (_HEADING_LINK_KINDS if links else ()),
        heading_format_rate=rng.weighted_choice(_HEADING_FORMAT_RATES),
        long_heading_rate=rng.weighted_choice(_LONG_HEADING_RATES),
        emoji_rate=emoji_rate,
        heading_emoji_rate=_HEADING_EMOJI_RATE if emoji_rate else 0.0,
        plain_typography=rng.chance(_PLAIN_TYPOGRAPHY_SHARE),
    )


@dataclass(frozen=True, slots=True)
class DeepHeadingsPlan:
    language: LanguagePlan
    opening: Opening
    deepest: int
    target_words: int
    headings: int
    """All headings, the title included."""
    chapters: int
    skips: int
    style: OutlineStyle

    @property
    def titled(self) -> bool:
        return self.opening != "chapters"

    @property
    def top(self) -> int:
        """The level of the chapters: below the title, if there is one."""
        return 2 if self.titled else 1


def _mean(distribution: Sequence[tuple[int, int]]) -> float:
    return sum(value * weight for value, weight in distribution) / sum(
        weight for _, weight in distribution
    )


def _words_per_heading(style: OutlineStyle) -> float:
    leaf = _mean(style.leaf_paragraphs) * (1 - _EMPTY_SECTION_SHARE)
    intro = _mean(_INTRO_PARAGRAPHS)
    return _HEADING_WORDS + _PARAGRAPH_WORDS * (_LEAF_SHARE * leaf + (1 - _LEAF_SHARE) * intro)


def plan_deep_headings(rng: Rng) -> DeepHeadingsPlan:
    """Draw the shape of one document; the heading count follows from its target length."""
    style = plan_outline_style(rng.derive("style"))
    _, _, low, high = rng.weighted_choice([(bucket, bucket[1]) for bucket in LENGTH_BUCKETS])
    target_words = rng.randint(low, high)
    opening = rng.weighted_choice(OPENINGS)
    titled = opening != "chapters"
    top = 2 if titled else 1
    deepest = rng.weighted_choice(DEEPEST_LEVELS)
    estimate = round(target_words / _words_per_heading(style))
    headings = min(MAX_HEADINGS, max(MIN_HEADINGS, estimate))
    content = headings - (1 if titled else 0)
    most = min(MAX_CHAPTERS, max(2, content // 4))
    fewest = min(most, max(2, content // 15))
    chapters = min(rng.randint(fewest, most), content - (deepest - top))
    skips = rng.weighted_choice(SKIP_COUNTS) if rng.chance(SKIP_SHARE) else 0
    return DeepHeadingsPlan(
        language=rng.weighted_choice(LANGUAGE_PLANS),
        opening=opening,
        deepest=deepest,
        target_words=target_words,
        headings=headings,
        chapters=chapters,
        skips=skips,
        style=style,
    )


# --------------------------------------------------------------------------
# Outline shape
# --------------------------------------------------------------------------


def _step(rng: Rng, depth: int, reach: int) -> int:
    """The depth of the next heading below a chapter: one deeper, the same, or higher."""
    options: list[tuple[int, int]] = []
    if depth < reach:
        options.append((depth + 1, _DOWN_WEIGHTS[depth]))
    if depth >= 1:
        options.append((depth, _SAME_WEIGHT))
        options.extend(
            (target, _UP_ONE_WEIGHT if target == depth - 1 else _UP_FURTHER_WEIGHT)
            for target in range(1, depth)
        )
    return rng.weighted_choice(options)


def _chapter_depths(rng: Rng, size: int, reach: int, *, dive: bool) -> list[int]:
    """Depths (1 = section) of a chapter's ``size`` subheadings.

    A diving chapter goes straight down to ``reach`` from a random point, early
    enough for the dive to fit.
    """
    dive_at = rng.randint(0, size - reach) if dive else None
    depths: list[int] = []
    current = 0
    diving = False
    for position in range(size):
        diving = diving or position == dive_at
        if diving and current < reach:
            current += 1
        else:
            diving = False
            current = _step(rng, current, reach)
        depths.append(current)
    return depths


def outline_levels(
    rng: Rng, *, headings: int, chapters: int, top: int, deepest: int
) -> tuple[int, ...]:
    """The levels of ``headings`` headings forming ``chapters`` chapters, in document order.

    Chapters stand at ``top`` and the first heading is a chapter. Every heading
    is at most one level below the heading before it, and one chapter reaches
    ``deepest``, so every level from ``top`` to ``deepest`` occurs. Raises
    ``ValueError`` if the numbers leave no room for that.
    """
    if not 1 <= top < deepest <= MAX_LEVEL:
        raise ValueError(
            f"need 1 <= top < deepest <= {MAX_LEVEL}, got top={top} and deepest={deepest}"
        )
    reach = deepest - top
    if chapters < 1 or headings < chapters + reach:
        raise ValueError(
            f"{headings} headings cannot form {chapters} chapters and reach {reach} levels "
            "below them"
        )
    sizes_rng = rng.derive("sizes")
    diver = sizes_rng.below(chapters)
    sizes = [reach if index == diver else 0 for index in range(chapters)]
    weights = [(index, sizes_rng.randint(1, 4)) for index in range(chapters)]
    for _ in range(headings - chapters - reach):
        sizes[sizes_rng.weighted_choice(weights)] += 1
    levels: list[int] = []
    for index, size in enumerate(sizes):
        levels.append(top)
        depths = _chapter_depths(rng.derive("chapter", index), size, reach, dive=index == diver)
        levels.extend(top + depth for depth in depths)
    return tuple(levels)


def _subheadings(levels: Sequence[int], index: int) -> range:
    """Positions of the headings below the heading at ``index`` (its section)."""
    end = index + 1
    while end < len(levels) and levels[end] > levels[index]:
        end += 1
    return range(index + 1, end)


def skip_levels(rng: Rng, levels: Sequence[int], *, count: int) -> tuple[int, ...]:
    """``levels`` with up to ``count`` deliberately skipped levels.

    Each skip moves all subheadings of one heading a level deeper, so that its
    first subheading is two levels below it: what happens when a writer picks
    "Heading 3" straight after "Heading 1". Only headings whose first
    subheading is exactly one level below them qualify, and nothing moves
    below level 6, so every skip is a jump of exactly two levels. If no heading
    qualifies, fewer skips are made.
    """
    shifted = list(levels)
    for _ in range(count):
        sections = [
            _subheadings(shifted, index)
            for index in range(len(shifted) - 1)
            if shifted[index + 1] == shifted[index] + 1
        ]
        candidates = [
            section for section in sections if max(shifted[i] for i in section) < MAX_LEVEL
        ]
        if not candidates:
            break
        for position in rng.choice(candidates):
            shifted[position] += 1
    return tuple(shifted)


def _chapter_language(
    rng: Rng, plan: LanguagePlan, chapter: int, previous: Language | None
) -> Language:
    if plan != "mixed":
        return plan
    if previous is None:
        return rng.choice(LANGUAGES)
    other: Language = "en" if previous == "de" else "de"
    if chapter == 1 or not rng.chance(_LANGUAGE_RUN_CONTINUES):
        return other
    return previous


def heading_languages(rng: Rng, plan: LanguagePlan, levels: Sequence[int]) -> tuple[Language, ...]:
    """The language of each heading of an outline whose first heading is a chapter.

    A chapter (a heading at the lowest level) and everything under it share
    one language. Mixed documents switch between chapters: the first two
    differ, and each later one keeps the language of the one before it or
    switches.
    """
    top = min(levels)
    if levels[0] != top:
        raise ValueError("an outline starts with a chapter")
    languages: list[Language] = []
    current: Language | None = None
    chapter = 0
    for level in levels:
        if level == top:
            current = _chapter_language(rng, plan, chapter, current)
            chapter += 1
        assert current is not None
        languages.append(current)
    return tuple(languages)


def section_labels(
    levels: Sequence[int],
    *,
    numbering: Numbering,
    languages: Sequence[Language],
    no_break: bool,
) -> tuple[str | None, ...]:
    """The typed number of each heading of an outline, or None where it has none.

    ``levels`` is the intended outline (before :func:`skip_levels`); its lowest
    level is the chapter level. Decimal numbers count every level ("2",
    "2.1", "2.1.3"); section signs number the chapters only ("§ 2").
    """
    if numbering == "none":
        return (None,) * len(levels)
    top = min(levels)
    counters: list[int] = []
    labels: list[str | None] = []
    for level, language in zip(levels, languages, strict=True):
        depth = level - top
        if depth > len(counters):
            raise ValueError("the outline skips a level: number the intended outline")
        del counters[depth + 1 :]
        if depth == len(counters):
            counters.append(0)
        counters[depth] += 1
        if numbering == "decimal":
            labels.append(".".join(str(counter) for counter in counters))
        elif depth == 0:
            labels.append(section_label(language, counters[0], no_break=no_break))
        else:
            labels.append(None)
    return tuple(labels)


# --------------------------------------------------------------------------
# Text
# --------------------------------------------------------------------------


def _tier(rng: Rng, depth: int, long_rate: float) -> Tier:
    if depth >= 1 and rng.chance(long_rate):
        return "long"
    return rng.weighted_choice(_TIERS_BY_DEPTH[min(depth, len(_TIERS_BY_DEPTH) - 1)])


class HeadingWriter:
    """Writes the headings of one document, each with words no other heading of it has.

    Distinctness is decided on :func:`~docularity.corpus.content.outline.phrase_key`
    of the heading's phrase, without its number: "2.1 Wartung" and "3.4
    Wartung" would still be the same heading twice.
    """

    def __init__(self, style: OutlineStyle) -> None:
        self._style = style
        self._used: set[tuple[str, ...]] = set()

    def _claim(self, phrase: str) -> bool:
        key = phrase_key(phrase)
        if key in self._used:
            return False
        self._used.add(key)
        return True

    def _phrase(self, rng: Rng, language: Language, tier: Tier | Literal["title"]) -> str:
        """A phrase of ``tier`` not used yet: redrawn, then from other tiers, then numbered."""
        genre = self._style.genre
        phrase = ""
        for attempt in range(_DRAWS):
            current = (
                tier
                if attempt < _DRAWS_PER_TIER
                else _FALLBACK_TIERS[attempt % len(_FALLBACK_TIERS)]
            )
            if current == "title":
                phrase = outline_title(rng, language, genre)
            else:
                phrase = outline_heading(rng, language, genre, current)
            if self._claim(phrase):
                return phrase
        number = 2
        while not self._claim(candidate := f"{phrase}, {continuation_word(language)} {number}"):
            number += 1
        return candidate

    def _from_chapter(
        self, rng: Rng, language: Language, tier: Tier, depth: int, chapter: int
    ) -> str | None:
        """The chapter's own heading at depth 0, or an unused section of it below.

        A chapter heading always names its chapter, whatever its tier; below
        it, only the ``section`` tier draws from the chapter's sections.
        """
        genre = self._style.genre
        if depth == 0:
            candidates = (outline_chapter(rng, language, genre, chapter),)
        elif tier == "section":
            candidates = chapter_sections(rng, language, genre, chapter)
        else:
            return None
        for candidate in candidates:
            if self._claim(candidate):
                return candidate
        return None

    def title(self, rng: Rng, language: Language) -> Heading:
        """The document title, a level-1 heading."""
        return heading(1, self._style.typeset(self._phrase(rng, language, "title")))

    def heading(
        self,
        rng: Rng,
        *,
        language: Language,
        level: int,
        depth: int,
        label: str | None,
        chapter: int | None = None,
    ) -> Heading:
        """One heading at ``level``, ``depth`` levels below the chapters, numbered ``label``.

        ``chapter`` is the position, in the genre's chapter list, of the chapter
        the heading belongs to (see :func:`chapter_positions`): a chapter
        heading then names that chapter, and its sections are drawn from the
        sections that belong to it, then from the topic-neutral detail headings.
        Without it, headings are drawn from the whole genre.
        """
        style = self._style
        tier = _tier(rng.derive("tier"), depth, style.long_heading_rate)
        text_rng = rng.derive("text")
        text = None
        if chapter is not None:
            text = self._from_chapter(text_rng, language, tier, depth, chapter)
            if text is None and tier == "section":
                tier = "detail"
        if text is None:
            text = self._phrase(text_rng, language, tier)
        if label is not None:
            text = f"{label} {text}"
        decoration = rng.derive("emoji")
        if decoration.chance(style.heading_emoji_rate):
            text = f"{text} {decoration.choice(EMOJI)}"
        format_rng = rng.derive("format")
        span_count = 1 if format_rng.chance(style.heading_format_rate) else 0
        inlines = format_text(
            format_rng,
            style.typeset(text),
            span_count=span_count,
            kinds=style.heading_kinds,
            href=href,
        )
        return Heading(type="heading", level=level, inlines=inlines)


def opening(text: str) -> tuple[str, ...]:
    """The first words of a sentence, which no two sentences of a paragraph share."""
    return tuple(text.split()[:_OPENING_WORDS])


def document_sentences(rng: Rng, style: OutlineStyle) -> OutlineSentences:
    """The sentence supply of one document: its pools dealt, its last
    :data:`RECENT_SENTENCES` sentences kept from coming back."""
    return OutlineSentences(rng, style.genre, recent=RECENT_SENTENCES)


def _sentence(
    rng: Rng,
    language: Language,
    style: OutlineStyle,
    said: OutlineSentences,
    chapter: int | None,
    openings: set[tuple[str, ...]],
) -> str:
    """A sentence of the genre (of ``chapter`` where it can), or now and then a
    Markdown stress sentence, opening unlike every sentence in ``openings``.

    The stress sentences come from the prose pool at their corpus-wide rate
    (about one in forty), dealt like the others; the prose pool's other
    sentences (recipes, travel notes) would not belong in a manual.
    """
    if rng.chance(MARKDOWN_SENTENCE_RATE):
        text = sentence(rng, language, markdown_rate=1.0, decks=said.decks)
        for _ in range(_SENTENCE_REDRAWS):
            if opening(text) not in openings:
                break
            text = sentence(rng, language, markdown_rate=1.0, decks=said.decks)
    else:
        text = said.sentence(
            rng, language, chapter=chapter, accept=lambda text: opening(text) not in openings
        )
    said.remember(text)
    if rng.chance(style.emoji_rate):
        return f"{text} {rng.choice(EMOJI)}"
    return text


def outline_paragraph(
    rng: Rng,
    language: Language,
    style: OutlineStyle,
    *,
    sentences: OutlineSentences | None = None,
    chapter: int | None = None,
    openings: set[tuple[str, ...]] | None = None,
) -> Paragraph:
    """A short paragraph, one to five sentences, that belongs under a heading of the genre.

    No two sentences of a paragraph open with the same three words, so a
    template never repeats within it with only its slots changed; pass
    ``openings`` to continue a paragraph (the new sentences' openings are
    added to it). ``sentences`` is the document's supply (see
    :func:`document_sentences`; a fresh one if None): it deals the templates,
    keeps the last sentences said from coming back, and gives a paragraph in
    ``chapter`` that chapter's own sentences.
    """
    count = rng.derive("length").weighted_choice(_SENTENCES_PER_PARAGRAPH)
    text_rng = rng.derive("text")
    said = sentences if sentences is not None else document_sentences(rng.derive("deck"), style)
    used = openings if openings is not None else set[tuple[str, ...]]()
    written: list[str] = []
    for _ in range(count):
        text = _sentence(text_rng, language, style, said, chapter, used)
        written.append(text)
        used.add(opening(text))
    text = style.typeset(" ".join(written))
    format_rng = rng.derive("format")
    inlines = format_text(
        format_rng,
        text,
        span_count=format_rng.weighted_choice(style.span_counts),
        kinds=style.kinds,
        href=href,
    )
    return Paragraph(type="paragraph", inlines=inlines)


def chapter_positions(rng: Rng, genre: Genre, count: int) -> tuple[int | None, ...]:
    """Which of the genre's chapters ``count`` chapters of a document are, in order.

    Chapters keep the order the genre gives them, so a manual starts with its
    safety notes and ends with its technical data; most documents start with
    the genre's opening chapter. Chapters beyond what the genre has get None.
    """
    available = chapter_count(genre)
    if count >= available:
        return (*range(available), *(None,) * (count - available))
    if count >= 1 and rng.chance(_OPENING_CHAPTER_SHARE):
        return (0, *sorted(rng.sample(range(1, available), count - 1)))
    return tuple(sorted(rng.sample(range(available), count)))


def outline_blocks(
    rng: Rng,
    *,
    levels: Sequence[int],
    labels: Sequence[str | None],
    languages: Sequence[Language],
    style: OutlineStyle,
    writer: HeadingWriter,
    sentences: OutlineSentences | None = None,
) -> list[Heading | Paragraph]:
    """Headings at ``levels``, each followed by its paragraphs.

    The headings at the lowest level are chapters, named after the genre's
    chapters in order (:func:`chapter_positions`), and the headings below one
    belong to its topic, as do the paragraphs, which draw on the chapter's
    own sentences. A heading with subheadings gets an introduction of zero
    to two paragraphs, so a chapter is often followed straight by its first
    section. A heading without subheadings gets as many paragraphs as
    ``style`` says, rarely none, but never none where it closes a chapter:
    every chapter has text, and the blocks end with a paragraph.
    ``sentences`` is the document's sentence supply (see
    :func:`outline_paragraph`); pass the same one to every call for one
    document.
    """
    said = sentences if sentences is not None else document_sentences(rng.derive("deck"), style)
    top = min(levels)
    positions = iter(
        chapter_positions(
            rng.derive("chapters"), style.genre, sum(1 for level in levels if level == top)
        )
    )
    chapter: int | None = None
    blocks: list[Heading | Paragraph] = []
    rows = zip(levels, labels, languages, strict=True)
    for index, (level, label, language) in enumerate(rows):
        following = levels[index + 1] if index + 1 < len(levels) else top
        if level == top:
            chapter = next(positions)
        blocks.append(
            writer.heading(
                rng.derive("heading", index),
                language=language,
                level=level,
                depth=level - top,
                label=label,
                chapter=chapter,
            )
        )
        count_rng = rng.derive("paragraphs", index)
        if following > level:
            count = count_rng.weighted_choice(_INTRO_PARAGRAPHS)
        elif following > top and count_rng.chance(_EMPTY_SECTION_SHARE):
            count = 0
        else:
            count = count_rng.weighted_choice(style.leaf_paragraphs)
        blocks.extend(
            outline_paragraph(
                rng.derive("paragraph", index, number),
                language,
                style,
                sentences=said,
                chapter=chapter,
            )
            for number in range(count)
        )
    return blocks


# --------------------------------------------------------------------------
# The category
# --------------------------------------------------------------------------


def build_deep_headings(rng: Rng, index: int) -> BuiltDocument:
    """Build deep-headings document number ``index`` from its own stream ``rng``."""
    del index  # the stream already depends on the index; the category has no fixed variants
    plan = plan_deep_headings(rng.derive("plan"))
    style = plan.style
    titles = (1,) if plan.titled else ()
    content = outline_levels(
        rng.derive("outline"),
        headings=plan.headings - len(titles),
        chapters=plan.chapters,
        top=plan.top,
        deepest=plan.deepest,
    )
    languages = heading_languages(rng.derive("languages"), plan.language, content)
    labels = section_labels(
        content,
        numbering=style.numbering,
        languages=languages,
        no_break=style.no_break_labels,
    )
    levels = skip_levels(rng.derive("skips"), (*titles, *content), count=plan.skips)

    writer = HeadingWriter(style)
    said = document_sentences(rng.derive("sentences"), style)
    blocks: list[Block] = []
    if plan.titled:
        blocks.append(writer.title(rng.derive("title"), languages[0]))
        preamble = rng.derive("preamble")
        blocks.extend(
            outline_paragraph(
                preamble.derive("paragraph", number), languages[0], style, sentences=said
            )
            for number in range(preamble.weighted_choice(_INTRO_PARAGRAPHS))
        )
    blocks.extend(
        outline_blocks(
            rng.derive("body"),
            levels=levels[len(titles) :],
            labels=labels,
            languages=languages,
            style=style,
            writer=writer,
            sentences=said,
        )
    )
    tree = DocTree(
        schema_version="1",
        blocks=tuple(blocks),
        render=RenderHints(title_style=plan.opening == "title-style"),
    )
    return BuiltDocument(tree=tree, tags=document_tags(tree))
