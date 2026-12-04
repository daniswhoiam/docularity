"""Category ``nested-lists``: documents whose point is their lists.

Checklists, procedures, meeting agendas, requirement lists and packing lists
(see :mod:`docularity.corpus.content.lists`), with a title, section headings
and some prose around the lists, the way such documents are written in an
office: a sentence that says what the document is for, a lead-in ending in a
colon, the list, now and then a closing remark.

What every document guarantees:

* at least two lists, one of which nests exactly as deep as the document's
  planned depth (two to five levels);
* two lists in a row are always told apart by their rendering: a numbered
  list followed by a bulleted one, the reverse, or two numbered lists (the
  second counts from 1 again). Two bulleted lists in a row would show as a
  single list, so they never touch, neither in the body nor as sublists of
  one item, and a section without a heading starts with a paragraph;
* no item text starts with something that looks like a list marker
  (:func:`~docularity.corpus.content.lists.starts_like_marker`): the marker
  comes from the list.

Across the category, bulleted and numbered lists nest under each other both
ways, top-level lists run from two items to thirty (a nested list may hold a
single item) and items from one word to several sentences, some with inline
formatting, links and Unicode stress.

The building blocks (:func:`build_list`, :func:`list_item`,
:func:`build_list_section` and the paragraph helpers) are public so that other
categories can compose list content. Every draw comes from a child stream of
the document's :class:`Rng` named after what it decides, so a change in how
one part is generated does not shift the content of another.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final, Literal

from docularity.corpus.build import heading, inlines, strong
from docularity.corpus.categories.base import BuiltDocument, document_tags
from docularity.corpus.categories.inline import SpanKind, format_text
from docularity.corpus.categories.prose import LANGUAGE_PLANS, LanguagePlan
from docularity.corpus.content import (
    LANGUAGES,
    MARKDOWN_SENTENCE_RATE,
    POOLS,
    Language,
    fill,
    sentence,
)
from docularity.corpus.content.deal import Decks
from docularity.corpus.content.links import href
from docularity.corpus.content.lists import (
    LIST_VOCABULARIES,
    ListKind,
    capitalize_first,
    phrase,
)
from docularity.corpus.content.stress import EMOJI, plain_typography
from docularity.corpus.tree import (
    Block,
    DocTree,
    Heading,
    Inline,
    ListBlock,
    ListItem,
    Paragraph,
    RenderHints,
    TableCell,
    cell_blocks,
    inline_text,
    iter_inline_runs,
)
from docularity.rng import Rng

type HeadingLayout = Literal["full", "sections", "title", "none"]
"""``full``: a title and section headings below it; ``sections``: section
headings only; ``title``: a title only; ``none``: no heading at all."""

#: The deepest a list of this category nests. The tree allows more
#: (``MAX_LIST_DEPTH``); office lists rarely go past five levels.
MAX_DEPTH: Final = 5

#: How deep each kind of list may nest. A packing list stops at group and thing.
KIND_MAX_DEPTH: Final[Mapping[ListKind, int]] = MappingProxyType(
    {"checklist": 5, "procedure": 5, "agenda": 5, "requirements": 5, "packing": 2}
)

#: The kind that carries a document's deepest list when its section's own kind
#: cannot nest that deep.
DEEP_FALLBACK_KIND: Final[ListKind] = "checklist"

MAX_SECTIONS: Final = 12

#: Lines on a page of the producer's default layout (Letter, 6 by 9 inches of
#: text, 11 pt at 1.15 line spacing), characters on a full-width line, and the
#: characters each list level indents by (half an inch). Lengths are planned
#: in lines, not words: a one-word item still fills a whole line, so a word
#: count would let a list document run to forty pages.
LINES_PER_PAGE: Final = 42
CHARS_PER_LINE: Final = 82
CHARS_PER_INDENT: Final = 7
#: The space after a paragraph (10 pt), in lines. List items have none
#: between them, only after the list.
PARAGRAPH_SPACING: Final = 0.65

type LengthName = Literal["short", "medium", "long"]

#: Target length in lines (fewest, most) and the number of sections (fewest,
#: most). A section stops only after the list that reaches its share of the
#: target, and every document has its deepest list wherever the target ends,
#: so documents come out longer than their target: short ones fill one to two
#: pages, medium ones two to six, long ones seven to twenty.
LENGTHS: Final[Mapping[LengthName, tuple[int, int, int, int]]] = MappingProxyType(
    {
        "short": (16, 46, 1, 3),
        "medium": (46, 120, 3, 6),
        "long": (170, 520, 6, MAX_SECTIONS),
    }
)
#: Length weights per kind. Packing lists are never long: hundreds of one-word
#: items are a stock list, not a document.
KIND_LENGTHS: Final[Mapping[ListKind, tuple[tuple[LengthName, int], ...]]] = MappingProxyType(
    {
        "checklist": (("short", 60), ("medium", 32), ("long", 8)),
        "procedure": (("short", 50), ("medium", 36), ("long", 14)),
        "agenda": (("short", 57), ("medium", 33), ("long", 10)),
        "requirements": (("short", 47), ("medium", 37), ("long", 16)),
        "packing": (("short", 70), ("medium", 30)),
    }
)
KIND_WEIGHTS: Final[tuple[tuple[ListKind, int], ...]] = (
    ("checklist", 24),
    ("procedure", 22),
    ("agenda", 20),
    ("requirements", 18),
    ("packing", 16),
)
HEADING_LAYOUTS: Final[tuple[tuple[HeadingLayout, int], ...]] = (
    ("full", 70),
    ("sections", 15),
    ("title", 8),
    ("none", 7),
)
#: The depth of a document's deepest list.
DOCUMENT_DEPTHS: Final = ((2, 42), (3, 32), (4, 18), (5, 8))
#: The depth of every other list, capped at the document's depth.
LIST_DEPTHS: Final = ((1, 30), (2, 45), (3, 18), (4, 7))

TITLE_STYLE_SHARE: Final = 0.5
PRIMARY_SECTION_SHARE: Final = 0.7
#: The kinds a document's other sections may use: a procedure has a list of
#: what to have ready, an agenda a list of tasks.
SECONDARY_KINDS: Final[Mapping[ListKind, tuple[ListKind, ...]]] = MappingProxyType(
    {
        "checklist": ("packing", "procedure"),
        "procedure": ("checklist", "packing"),
        "agenda": ("checklist",),
        "requirements": ("checklist",),
        "packing": ("checklist",),
    }
)
_LANGUAGE_RUN_CONTINUES: Final = 0.6

INTRO_SHARE: Final = 0.5
OUTRO_SHARE: Final = 0.35
ADJACENT_SHARE: Final = 0.2
#: After a numbered list, the list that follows directly is numbered too this
#: often (and then counts from 1 again); otherwise it is bulleted.
NUMBERED_AFTER_NUMBERED: Final = 0.4

#: Share of numbered top-level lists per kind.
ORDERED_SHARE: Final[Mapping[ListKind, float]] = MappingProxyType(
    {"checklist": 0.15, "procedure": 0.9, "agenda": 0.8, "requirements": 0.7, "packing": 0.05}
)
#: Share of numbered sublists per kind: (under a numbered list, under a bulleted list).
CHILD_ORDERED_SHARE: Final[Mapping[ListKind, tuple[float, float]]] = MappingProxyType(
    {
        "checklist": (0.3, 0.2),
        "procedure": (0.4, 0.35),
        "agenda": (0.15, 0.15),
        "requirements": (0.5, 0.3),
        "packing": (0.05, 0.05),
    }
)

type SizeRanges = tuple[tuple[tuple[int, int], int], ...]

#: Item counts of top-level lists: ((fewest, most), weight).
TOP_SIZES: Final[Mapping[ListKind, SizeRanges]] = MappingProxyType(
    {
        "checklist": (((2, 3), 15), ((4, 7), 47), ((8, 12), 25), ((13, 19), 8), ((20, 28), 5)),
        "procedure": (((2, 3), 10), ((4, 7), 47), ((8, 12), 30), ((13, 19), 10), ((20, 26), 3)),
        "agenda": (((2, 5), 35), ((6, 9), 45), ((10, 14), 20)),
        "requirements": (((2, 4), 15), ((5, 9), 47), ((10, 15), 28), ((20, 26), 10)),
        "packing": (((6, 12), 40), ((13, 19), 35), ((20, 30), 25)),
    }
)
GROUP_SIZES: Final[SizeRanges] = (((2, 3), 1), ((4, 6), 1))
#: Things under a group; never more than the group has.
GROUP_CONTENT_SIZES: Final[SizeRanges] = (((3, 5), 1), ((6, 9), 1))
SUBLIST_SIZES: Final[SizeRanges] = (((1, 1), 8), ((2, 3), 50), ((4, 5), 30), ((6, 8), 12))
DEEP_SUBLIST_SIZES: Final[SizeRanges] = (((1, 1), 15), ((2, 3), 60), ((4, 5), 25))

#: Chance that a top-level item carries a sublist, per kind; deeper items use
#: ``DEEPER_SUBLIST_SHARE``. Long lists nest less: the chance shrinks by
#: ``NESTING_LIST_SIZE / size`` beyond that size. A packing list nests only
#: when it is grouped, and then every group holds its things.
SUBLIST_SHARE: Final[Mapping[ListKind, float]] = MappingProxyType(
    {"checklist": 0.35, "procedure": 0.35, "agenda": 0.6, "requirements": 0.45, "packing": 0.0}
)
DEEPER_SUBLIST_SHARE: Final = 0.3
NESTING_LIST_SIZE: Final = 8
#: Chance that an item with a sublist gets a second one of the other kind.
SIBLING_SUBLIST_SHARE: Final = 0.04

#: Share of nested items that are labelled notes ("Hinweis: ...").
NOTE_SHARE: Final[Mapping[ListKind, float]] = MappingProxyType(
    {"checklist": 0.15, "procedure": 0.3, "agenda": 0.1, "requirements": 0.15, "packing": 0.05}
)
#: Share of top-level items followed by explanatory sentences; half that deeper.
ELABORATION_SHARE: Final[Mapping[ListKind, float]] = MappingProxyType(
    {"checklist": 0.12, "procedure": 0.25, "agenda": 0.08, "requirements": 0.2, "packing": 0.0}
)
#: Share of the sentences around the lists (and of the last sentence of a long
#: item) taken from the general sentence pool instead of the list vocabulary:
#: they bring that pool's other topics and its stress features, as the odd
#: aside in a real document does.
GENERAL_SENTENCE_SHARE: Final = 0.2
_LONG_ITEM_WORDS: Final = 12
#: Items shorter than this are names or labels ("Termine", "Muss-Kriterium"),
#: which nobody follows with explanatory sentences.
_ELABORATED_WORDS: Final = 3

_FORMATTING_SHARES: Final = ((0.0, 2), (0.15, 4), (0.35, 3))
_LINKS_SHARE: Final = 0.65
_EMOJI_RATES: Final = ((0.0, 3), (1 / 12, 2))
_PLAIN_TYPOGRAPHY_SHARE: Final = 0.2
_PLAIN_KINDS: Final[tuple[tuple[SpanKind, int], ...]] = (
    ("emphasis", 6),
    ("strong", 6),
    ("strong-emphasis", 2),
)
_LINK_KINDS: Final[tuple[tuple[SpanKind, int], ...]] = (("link", 4), ("link-strong", 2))
_PARAGRAPH_SPANS: Final = ((0, 5), (1, 3), (2, 1))
_LEAD_SENTENCES: Final = ((0, 6), (1, 3), (2, 1))
_REMARK_SENTENCES: Final = ((1, 4), (2, 3), (3, 2), (4, 1))


@dataclass(frozen=True, slots=True)
class TextStyle:
    """How a document sets its text: typography, emoji and inline formatting.

    A style never changes what the text says, only how it looks.
    """

    plain_typography: bool = False
    """ASCII quotes, dashes and spaces only: a control group for the
    typographic stress features."""
    emoji_rate: float = 0.0
    """Chance that a sentence or an item ends with an emoji."""
    formatting: float = 0.25
    """Chance that an item gets emphasis, bold or a link; 0 means no inline
    formatting anywhere, labels and paragraphs included."""
    links: bool = True
    """Whether formatted runs may be links."""

    def typeset(self, text: str) -> str:
        return plain_typography(text) if self.plain_typography else text

    @property
    def span_kinds(self) -> tuple[tuple[SpanKind, int], ...]:
        return _PLAIN_KINDS + (_LINK_KINDS if self.links else ())


DEFAULT_STYLE: Final = TextStyle()


# --------------------------------------------------------------------------
# Lists and their items
# --------------------------------------------------------------------------

type ItemRole = Literal["heads", "details", "deep", "markdown"]


class SentenceDeck:
    """Everything one document deals in one language: its items, the
    explanations after them, the remarks around its lists and its general
    sentences.

    Every pool is dealt (see :mod:`docularity.corpus.content.deal`), so a
    document repeats an item or a sentence only after it has used every other
    one of its pool, whichever list or section draws it. A deck serves one
    language of one document.
    """

    def __init__(self, rng: Rng, language: Language) -> None:
        self.language: Language = language
        self.decks: Decks = Decks(rng)
        self._vocabulary = LIST_VOCABULARIES[language]

    def explanation(self) -> str:
        return self.decks.draw(("explanations",), self._vocabulary.explanations)

    def remark(self, kind: ListKind) -> str:
        return self.decks.draw(("remarks", kind), self._vocabulary.kinds[kind].remarks)

    def lead_in(self, kind: ListKind) -> str:
        return self.decks.draw(("lead-ins", kind), self._vocabulary.kinds[kind].lead_ins)

    def purpose(self, kind: ListKind) -> str:
        return self.decks.draw(("purposes", kind), self._vocabulary.kinds[kind].purposes)

    def pool(self, kind: ListKind, role: ItemRole, group: str | None = None) -> tuple[str, ...]:
        """The templates of ``role`` for lists of ``kind``; ``group`` names a packing group."""
        if role == "markdown":
            return self._vocabulary.markdown_details
        if group is not None and role == "details":
            return self._vocabulary.packing_groups[group]
        words = self._vocabulary.kinds[kind]
        return {"heads": words.heads, "details": words.details, "deep": words.deep}[role]

    def item(
        self,
        kind: ListKind,
        role: ItemRole,
        *,
        group: str | None = None,
        accept: Callable[[str], bool] | None = None,
    ) -> str:
        """The next item template of ``role`` that ``accept`` takes."""
        key = ("item", "markdown") if role == "markdown" else ("item", kind, role, group or "")
        return self.decks.draw(key, self.pool(kind, role, group), accept)

    def note(
        self, kind: ListKind, *, accept: Callable[[tuple[str, str]], bool] | None = None
    ) -> tuple[str, str]:
        """(label, body template) of a labelled note among the items of ``kind``."""
        return self.decks.draw(("notes", kind), self._vocabulary.kinds[kind].notes, accept)


def _sentence_deck(rng: Rng, language: Language, sentences: SentenceDeck | None) -> SentenceDeck:
    if sentences is None:
        return SentenceDeck(rng.derive("sentences"), language)
    if sentences.language != language:
        raise ValueError(f"a {sentences.language} sentence deck cannot write {language} text")
    return sentences


class ItemDeck:
    """Where one list draws the texts of its items from: the document's
    :class:`SentenceDeck`, which deals every pool across all of the
    document's lists.

    A list never takes a template twice, and list sizes stay within the pool
    sizes, so the items of one list never repeat themselves, also where the
    document's deal of a pool starts a new round inside the list.
    """

    def __init__(
        self, sentences: SentenceDeck, kind: ListKind, *, group: str | None = None
    ) -> None:
        """``group`` names a packing group: its things replace the kind's details."""
        self.sentences: SentenceDeck = sentences
        self.language: Language = sentences.language
        self.kind: ListKind = kind
        self.group: str | None = group
        self._taken: set[str] = set()
        self._notes: set[tuple[str, str]] = set()

    def size(self, role: ItemRole) -> int:
        return len(self.sentences.pool(self.kind, role, self.group))

    def template(self, role: ItemRole) -> str:
        template = self.sentences.item(
            self.kind, role, group=self.group, accept=lambda t: t not in self._taken
        )
        self._taken.add(template)
        return template

    def note(self) -> tuple[str, str]:
        """(label, body template) of a labelled note this list does not have yet."""
        note = self.sentences.note(self.kind, accept=lambda n: n not in self._notes)
        self._notes.add(note)
        return note


def build_list(
    rng: Rng,
    language: Language,
    max_depth: int,
    *,
    kind: ListKind | None = None,
    ordered: bool | None = None,
    depth: int | None = None,
    style: TextStyle = DEFAULT_STYLE,
    sentences: SentenceDeck | None = None,
) -> ListBlock:
    """One list in ``language`` that nests at most ``max_depth`` levels (1 to 5).

    What is not given is drawn from ``rng``: the ``kind`` (its vocabulary and
    conventions), whether the top level is numbered (as the kind usually is),
    and the exact ``depth`` (mostly flat or two levels, never deeper than
    ``max_depth`` or than the kind allows; see :data:`KIND_MAX_DEPTH`). Sublists
    are numbered or bulleted by the kind's conventions, so both nest under
    each other. No two items of one list have the same text. Pass the
    document's ``sentences`` so that its lists share one supply of
    explanations.
    """
    if not 1 <= max_depth <= MAX_DEPTH:
        raise ValueError(f"max_depth must be between 1 and {MAX_DEPTH}, got {max_depth}")
    chosen = kind if kind is not None else rng.derive("kind").weighted_choice(KIND_WEIGHTS)
    limit = min(max_depth, KIND_MAX_DEPTH[chosen])
    if depth is None:
        depth = _drawn_depth(rng.derive("depth"), limit)
    elif not 1 <= depth <= limit:
        raise ValueError(
            f"depth {depth} is impossible for a {chosen} list with max_depth {max_depth}: "
            f"it nests 1 to {limit} levels"
        )
    if ordered is None:
        ordered = rng.derive("ordered").chance(ORDERED_SHARE[chosen])
    deck = _sentence_deck(rng, language, sentences)
    return _list(rng.derive("items"), deck, chosen, ordered, depth, 0, style)


def _drawn_depth(rng: Rng, limit: int) -> int:
    return min(rng.weighted_choice(LIST_DEPTHS), limit)


def _child_depth(rng: Rng, most: int) -> int:
    """Depth of an optional sublist: often flat, otherwise up to ``most``."""
    if most == 1 or rng.chance(0.5):
        return 1
    return rng.randint(1, most)


def _size(rng: Rng, kind: ListKind, level: int, *, grouped: bool) -> int:
    if grouped:
        ranges = GROUP_SIZES
    elif level == 0:
        ranges = TOP_SIZES[kind]
    elif kind == "packing":
        ranges = GROUP_CONTENT_SIZES
    elif level == 1:
        ranges = SUBLIST_SIZES
    else:
        ranges = DEEP_SUBLIST_SIZES
    fewest, most = rng.weighted_choice(ranges)
    return rng.randint(fewest, most)


def _sublist_share(kind: ListKind, level: int, size: int, *, grouped: bool) -> float:
    if grouped:
        return 1.0
    base = SUBLIST_SHARE[kind] if level == 0 else DEEPER_SUBLIST_SHARE
    return base * min(1.0, NESTING_LIST_SIZE / size)


def _list(
    rng: Rng,
    sentences: SentenceDeck,
    kind: ListKind,
    ordered: bool,
    depth: int,
    level: int,
    style: TextStyle,
    group: str | None = None,
) -> ListBlock:
    """A list of exactly ``depth`` levels: one item (the carrier) holds a
    sublist of ``depth - 1`` levels, others may hold shallower ones.

    A packing list with sublists is grouped: each top-level item names a
    group and its sublist holds the things of that ``group``.
    """
    deck = ItemDeck(sentences, kind, group=group)
    grouped = kind == "packing" and level == 0 and depth > 1
    source = item_role(kind, level, grouped=grouped)
    size = min(_size(rng.derive("size"), kind, level, grouped=grouped), deck.size(source))
    share = _sublist_share(kind, level, size, grouped=grouped)
    child_ordered = rng.derive("child-ordered").chance(
        CHILD_ORDERED_SHARE[kind][0 if ordered else 1]
    )
    carrier = rng.derive("carrier").below(size)
    items: list[ListItem] = []
    for position in range(size):
        item_rng = rng.derive("item", position)
        group_name: str | None = None
        if grouped:
            group_name = deck.template("heads")
            text = _group_name(item_rng.derive("text"), group_name, style)
        else:
            text = list_item(item_rng.derive("text"), deck, level, style=style)
        sublists: tuple[ListBlock, ...] = ()
        if depth > 1 and (position == carrier or item_rng.derive("nest").chance(share)):
            child_depth = (
                depth - 1
                if position == carrier
                else _child_depth(item_rng.derive("depth"), depth - 1)
            )
            first = _list(
                item_rng.derive("sublist"),
                sentences,
                kind,
                child_ordered,
                child_depth,
                level + 1,
                style,
                group_name,
            )
            sublists = (first,)
            if not grouped and item_rng.derive("sibling").chance(SIBLING_SUBLIST_SHARE):
                sibling = _list(
                    item_rng.derive("sibling-list"),
                    sentences,
                    kind,
                    not child_ordered,
                    _child_depth(item_rng.derive("sibling-depth"), depth - 1),
                    level + 1,
                    style,
                )
                sublists = (first, sibling)
        items.append(ListItem(inlines=text, sublists=sublists))
    return ListBlock(type="list", ordered=ordered, items=tuple(items))


def item_role(kind: ListKind, level: int, *, grouped: bool = False) -> ItemRole:
    """Which pool an item at nesting ``level`` (0 for the top) draws from.

    Top-level items (and the groups of a grouped packing list) are heads, the
    level below them details, and every level further down the fine print of
    the kind's deep pool, so a third-level item never reads like a
    second-level one. A packing list's things are its details.
    """
    if grouped or (level == 0 and kind != "packing"):
        return "heads"
    if level >= 2 and kind != "packing":
        return "deep"
    return "details"


def _filled(rng: Rng, language: Language, template: str) -> str:
    return capitalize_first(fill(template, POOLS[language], rng))


def _group_name(rng: Rng, name: str, style: TextStyle) -> tuple[Inline, ...]:
    """A group of a packing list, set in bold as often as the style formats items."""
    text = style.typeset(name)
    if rng.chance(style.formatting):
        return (strong(text),)
    return inlines([text])


def list_item(
    rng: Rng, deck: ItemDeck, level: int, *, style: TextStyle = DEFAULT_STYLE
) -> tuple[Inline, ...]:
    """The text of one item at nesting ``level`` (0 for the top) of the list ``deck`` serves.

    Top-level items say what the list is about (a task, a step, an agenda
    item, a requirement, a thing to pack); nested items are details, deeper
    ones the fine print below a detail (see :func:`item_role`), with labelled
    notes ("Hinweis: ...") among them and now and then a detail with Markdown
    characters as literal text. Some items are followed by explanatory
    sentences, end with an emoji or carry inline formatting, all as
    ``style`` says.
    """
    kind, language = deck.kind, deck.language
    if level > 0:
        role = rng.derive("role")
        if role.chance(NOTE_SHARE[kind]):
            return _note(rng.derive("note"), deck, style)
        if kind != "packing" and role.chance(MARKDOWN_SENTENCE_RATE):
            text = _filled(rng.derive("text"), language, deck.template("markdown"))
            return _formatted(rng.derive("format"), style.typeset(text), style)
    text = _filled(rng.derive("text"), language, deck.template(item_role(kind, level)))
    elaboration = ELABORATION_SHARE[kind] * (1.0 if level == 0 else 0.5)
    if len(text.split()) >= _ELABORATED_WORDS and rng.derive("elaborate").chance(elaboration):
        text = _elaborate(rng.derive("elaboration"), deck.sentences, text, style)
    emoji = rng.derive("emoji")
    if emoji.chance(style.emoji_rate):
        text = f"{text} {emoji.choice(EMOJI)}"
    return _formatted(rng.derive("format"), style.typeset(text), style)


def _note(rng: Rng, deck: ItemDeck, style: TextStyle) -> tuple[Inline, ...]:
    """A labelled note; the label is bold unless the style has no formatting."""
    label, template = deck.note()
    head = style.typeset(f"{label}:")
    body = style.typeset(fill(template, POOLS[deck.language], rng))
    if style.formatting > 0:
        return inlines([strong(head), f" {body}"])
    return inlines([f"{head} {body}"])


def _elaborate(rng: Rng, sentences: SentenceDeck, text: str, style: TextStyle) -> str:
    """``text`` as the first of two to four sentences."""
    language = sentences.language
    added = [_filled(rng, language, sentences.explanation()) for _ in range(rng.randint(1, 2))]
    if rng.chance(GENERAL_SENTENCE_SHARE):
        added.append(sentence(rng, language, emoji_rate=style.emoji_rate, decks=sentences.decks))
    first = text if text.endswith((".", "!", "?", "…")) else f"{text}."
    return " ".join((first, *added))


def _formatted(rng: Rng, text: str, style: TextStyle) -> tuple[Inline, ...]:
    if not rng.chance(style.formatting):
        return inlines([text])
    span_count = 1 if len(text.split()) < _LONG_ITEM_WORDS else rng.randint(1, 2)
    return format_text(rng, text, span_count=span_count, kinds=style.span_kinds, href=href)


# --------------------------------------------------------------------------
# Paragraphs around the lists
# --------------------------------------------------------------------------


def _paragraph(rng: Rng, text: str, style: TextStyle) -> Paragraph:
    span_count = rng.weighted_choice(_PARAGRAPH_SPANS) if style.formatting > 0 else 0
    formatted = format_text(
        rng, style.typeset(text), span_count=span_count, kinds=style.span_kinds, href=href
    )
    return Paragraph(type="paragraph", inlines=formatted)


def context_sentences(
    rng: Rng,
    sentences: SentenceDeck,
    kind: ListKind,
    count: int,
    style: TextStyle = DEFAULT_STYLE,
) -> list[str]:
    """``count`` sentences to put around lists of ``kind``.

    Remarks of the kind and explanations from the document's ``sentences``,
    now and then a sentence of the general pool (:data:`GENERAL_SENTENCE_SHARE`).
    """
    language = sentences.language
    written: list[str] = []
    for _ in range(count):
        if rng.chance(GENERAL_SENTENCE_SHARE):
            written.append(
                sentence(rng, language, emoji_rate=style.emoji_rate, decks=sentences.decks)
            )
        elif rng.chance(0.5):
            written.append(_filled(rng, language, sentences.remark(kind)))
        else:
            written.append(_filled(rng, language, sentences.explanation()))
    return written


def purpose_paragraph(
    rng: Rng,
    language: Language,
    kind: ListKind,
    style: TextStyle = DEFAULT_STYLE,
    *,
    sentences: SentenceDeck | None = None,
) -> Paragraph:
    """The opening paragraph: what the document is for, sometimes with more context."""
    deck = _sentence_deck(rng, language, sentences)
    text_rng = rng.derive("text")
    first = _filled(text_rng, language, deck.purpose(kind))
    count = text_rng.weighted_choice(_LEAD_SENTENCES)
    extra = context_sentences(text_rng, deck, kind, count, style)
    return _paragraph(rng.derive("format"), " ".join((first, *extra)), style)


def lead_in_paragraph(
    rng: Rng,
    language: Language,
    kind: ListKind,
    style: TextStyle = DEFAULT_STYLE,
    *,
    sentences: SentenceDeck | None = None,
) -> Paragraph:
    """A paragraph that announces a list: maybe a sentence or two, then a lead-in
    ending in a colon."""
    deck = _sentence_deck(rng, language, sentences)
    text_rng = rng.derive("text")
    count = text_rng.weighted_choice(_LEAD_SENTENCES)
    parts = context_sentences(text_rng, deck, kind, count, style)
    parts.append(_filled(text_rng, language, deck.lead_in(kind)))
    return _paragraph(rng.derive("format"), " ".join(parts), style)


def remark_paragraph(
    rng: Rng,
    language: Language,
    kind: ListKind,
    style: TextStyle = DEFAULT_STYLE,
    *,
    sentences: SentenceDeck | None = None,
) -> Paragraph:
    """A remark after a list: one to four sentences."""
    deck = _sentence_deck(rng, language, sentences)
    text_rng = rng.derive("text")
    count = text_rng.weighted_choice(_REMARK_SENTENCES)
    parts = context_sentences(text_rng, deck, kind, count, style)
    return _paragraph(rng.derive("format"), " ".join(parts), style)


# --------------------------------------------------------------------------
# Sections and documents
# --------------------------------------------------------------------------


def _text_lines(text: str, width: int) -> int:
    return max(1, -(-len(text) // width))


def _list_lines(block: ListBlock, level: int, width: int) -> int:
    indented = max(CHARS_PER_INDENT, width - CHARS_PER_INDENT * (level + 1))
    return sum(
        _text_lines(inline_text(item.inlines), indented)
        + sum(_list_lines(sublist, level + 1, width) for sublist in item.sublists)
        for item in block.items
    )


def estimated_lines(blocks: Sequence[Block]) -> float:
    """Roughly how many lines ``blocks`` fill in the producer's default layout.

    Each paragraph and list item takes at least one line however short it is,
    list items lose a tab's width per level, headings and the space after
    paragraphs and lists count as well. A table counts its tallest cell per
    row. Divided by :data:`LINES_PER_PAGE` it gives pages.
    """
    lines = 0.0
    for block in blocks:
        if isinstance(block, Heading):
            lines += 2
        elif isinstance(block, Paragraph):
            lines += _text_lines(inline_text(block.inlines), CHARS_PER_LINE) + PARAGRAPH_SPACING
        elif isinstance(block, ListBlock):
            lines += _list_lines(block, 0, CHARS_PER_LINE) + PARAGRAPH_SPACING
        else:
            width = max(CHARS_PER_INDENT, CHARS_PER_LINE // block.grid().n_cols)
            for row in block.rows:
                lines += max(
                    sum(_text_lines(inline_text(run), width) for run in _cell_runs(cell))
                    for cell in row.cells
                )
            lines += PARAGRAPH_SPACING
    return lines


def _cell_runs(cell: TableCell) -> list[tuple[Inline, ...]]:
    """A cell's text runs; an empty cell still takes one line."""
    return list(iter_inline_runs(cell_blocks(cell))) or [()]


def build_list_section(
    rng: Rng,
    language: Language,
    *,
    kind: ListKind,
    max_depth: int,
    lines: float,
    title: str | None = None,
    level: int = 2,
    deep_depth: int | None = None,
    min_lists: int = 1,
    intro: bool | None = None,
    style: TextStyle = DEFAULT_STYLE,
    sentences: SentenceDeck | None = None,
) -> list[Block]:
    """A section of a list document: lists of ``kind`` with prose between them.

    The section has a heading of ``level`` if ``title`` is given, then an
    introducing paragraph (always if ``intro`` is True, never if False, drawn
    if None), then lists until it holds at least ``min_lists`` lists and fills
    at least ``lines`` lines (:func:`estimated_lines`). Lists are separated by
    a lead-in paragraph, except that now and then a second list follows
    directly, numbered or bulleted so that the two stay visibly apart. With
    ``deep_depth`` the first list nests exactly that deep (as a checklist if
    ``kind`` cannot nest that deep); every list nests at most ``max_depth``
    levels. The section may end with a remark or with its last list. Pass the
    document's ``sentences`` so that its sections share one supply of
    explanations and remarks.
    """
    if deep_depth is not None and not 1 <= deep_depth <= max_depth:
        raise ValueError(f"deep_depth must be between 1 and max_depth, got {deep_depth}")
    deck = _sentence_deck(rng, language, sentences)
    blocks: list[Block] = []
    if title is not None:
        blocks.append(heading(level, style.typeset(title)))
    if intro if intro is not None else rng.derive("intro").chance(INTRO_SHARE):
        intro_rng = rng.derive("intro", "paragraph")
        blocks.append(lead_in_paragraph(intro_rng, language, kind, style, sentences=deck))
    limit = min(max_depth, KIND_MAX_DEPTH[kind])
    count = 0
    while True:
        list_rng = rng.derive("list", count)
        if count == 0 and deep_depth is not None:
            depth = deep_depth
            list_kind = kind if deep_depth <= KIND_MAX_DEPTH[kind] else DEEP_FALLBACK_KIND
        else:
            depth, list_kind = _drawn_depth(list_rng.derive("depth"), limit), kind
        block = build_list(
            list_rng,
            language,
            max_depth,
            kind=list_kind,
            depth=depth,
            style=style,
            sentences=deck,
        )
        blocks.append(block)
        count += 1
        follow = list_rng.derive("follower")
        if follow.chance(ADJACENT_SHARE):
            blocks.append(
                build_list(
                    follow.derive("list"),
                    language,
                    max_depth,
                    kind=kind,
                    ordered=not block.ordered or follow.chance(NUMBERED_AFTER_NUMBERED),
                    depth=_drawn_depth(follow.derive("depth"), limit),
                    style=style,
                    sentences=deck,
                )
            )
            count += 1
        if count >= min_lists and estimated_lines(blocks) >= lines:
            break
        between = list_rng.derive("between")
        blocks.append(lead_in_paragraph(between, language, kind, style, sentences=deck))
    if rng.derive("outro").chance(OUTRO_SHARE):
        outro_rng = rng.derive("outro", "paragraph")
        blocks.append(remark_paragraph(outro_rng, language, kind, style, sentences=deck))
    return blocks


def section_titles(rng: Rng, languages: Sequence[Language], kinds: Sequence[ListKind]) -> list[str]:
    """One heading per section, from its kind's and language's pool, no two alike.

    Each pool holds at least :data:`MAX_SECTIONS` headings, and no heading is
    shared between kinds or languages, so a document never repeats one.
    """
    used: set[str] = set()
    titles: list[str] = []
    for position, (language, kind) in enumerate(zip(languages, kinds, strict=True)):
        pool = LIST_VOCABULARIES[language].kinds[kind].sections
        title_rng = rng.derive("section", position)
        template = title_rng.choice([title for title in pool if title not in used])
        used.add(template)
        titles.append(capitalize_first(fill(template, POOLS[language], title_rng)))
    return titles


@dataclass(frozen=True, slots=True)
class NestedListsPlan:
    kind: ListKind
    """The document's kind: its title, opening, first section and most others."""
    language: LanguagePlan
    length: LengthName
    target_lines: int
    """How long the document should be, in lines (see :func:`estimated_lines`)."""
    sections: int
    layout: HeadingLayout
    title_style: bool
    max_depth: int
    """The depth of the document's deepest list."""
    deep_section: int
    """The section whose first list is the deepest. When the document's kind
    cannot nest that deep, it is a later section, written as a checklist."""
    style: TextStyle

    @property
    def has_title(self) -> bool:
        return self.layout in ("full", "title")

    @property
    def has_section_headings(self) -> bool:
        return self.layout in ("full", "sections")


def plan_nested_lists(rng: Rng) -> NestedListsPlan:
    kind = rng.weighted_choice(KIND_WEIGHTS)
    length = rng.weighted_choice(KIND_LENGTHS[kind])
    low, high, fewest, most = LENGTHS[length]
    language = rng.weighted_choice(LANGUAGE_PLANS)
    max_depth = rng.weighted_choice(DOCUMENT_DEPTHS)
    sections = rng.randint(fewest, most)
    deep_elsewhere = max_depth > KIND_MAX_DEPTH[kind]
    if language == "mixed" or deep_elsewhere:
        sections = max(sections, 2)
    layout = rng.weighted_choice(HEADING_LAYOUTS)
    style = TextStyle(
        plain_typography=rng.chance(_PLAIN_TYPOGRAPHY_SHARE),
        emoji_rate=rng.weighted_choice(_EMOJI_RATES),
        formatting=rng.weighted_choice(_FORMATTING_SHARES),
        links=rng.chance(_LINKS_SHARE),
    )
    return NestedListsPlan(
        kind=kind,
        language=language,
        length=length,
        target_lines=rng.randint(low, high),
        sections=sections,
        layout=layout,
        title_style=layout in ("full", "title") and rng.chance(TITLE_STYLE_SHARE),
        max_depth=max_depth,
        deep_section=1 + rng.below(sections - 1) if deep_elsewhere else rng.below(sections),
        style=style,
    )


def _section_languages(rng: Rng, plan: NestedListsPlan) -> list[Language]:
    """The language of each section. Mixed documents switch at section level,
    always after the first section."""
    single = plan.language
    if single != "mixed":
        return [single] * plan.sections
    languages: list[Language] = [rng.choice(LANGUAGES)]
    for position in range(1, plan.sections):
        previous = languages[-1]
        other: Language = "en" if previous == "de" else "de"
        continues = position > 1 and rng.chance(_LANGUAGE_RUN_CONTINUES)
        languages.append(previous if continues else other)
    return languages


def _section_kinds(rng: Rng, plan: NestedListsPlan) -> list[ListKind]:
    """The kind of each section: the document's own for the first and most
    others, a related kind now and then, a checklist for a deepest list its
    section's kind cannot hold, so that the heading and the lead-ins of that
    section announce the list it holds."""
    kinds: list[ListKind] = [plan.kind]
    for position in range(1, plan.sections):
        kind_rng = rng.derive("section", position)
        primary = kind_rng.chance(PRIMARY_SECTION_SHARE)
        kinds.append(plan.kind if primary else kind_rng.choice(SECONDARY_KINDS[plan.kind]))
    if KIND_MAX_DEPTH[kinds[plan.deep_section]] < plan.max_depth:
        kinds[plan.deep_section] = DEEP_FALLBACK_KIND
    return kinds


def _budgets(rng: Rng, plan: NestedListsPlan) -> list[float]:
    """Lines per section: an even share of the target, give or take 30 percent."""
    share = plan.target_lines / plan.sections
    return [share * rng.randint(70, 130) / 100 for _ in range(plan.sections)]


def build_nested_lists(rng: Rng, index: int) -> BuiltDocument:
    """Build nested-lists document number ``index`` from its own stream ``rng``."""
    del index  # the stream already depends on the index; the category has no fixed variants
    plan = plan_nested_lists(rng.derive("plan"))
    languages = _section_languages(rng.derive("languages"), plan)
    kinds = _section_kinds(rng.derive("kinds"), plan)
    titles: Sequence[str | None] = (
        section_titles(rng.derive("headings"), languages, kinds)
        if plan.has_section_headings
        else [None] * plan.sections
    )
    decks = {
        language: SentenceDeck(rng.derive("sentences", language), language)
        for language in LANGUAGES
    }
    style = plan.style

    blocks: list[Block] = []
    first = languages[0]
    if plan.has_title:
        title_pool = LIST_VOCABULARIES[first].kinds[plan.kind].titles
        blocks.append(heading(1, style.typeset(phrase(rng.derive("title"), first, title_pool))))
    purpose = purpose_paragraph(
        rng.derive("purpose"), first, plan.kind, style, sentences=decks[first]
    )
    blocks.append(purpose)
    budgets = _budgets(rng.derive("budgets"), plan)
    for position in range(plan.sections):
        starts_with_paragraph = plan.language == "mixed" or (
            not plan.has_section_headings and position > 0
        )
        blocks.extend(
            build_list_section(
                rng.derive("section", position),
                languages[position],
                kind=kinds[position],
                max_depth=plan.max_depth,
                lines=budgets[position],
                title=titles[position],
                level=2 if plan.has_title else 1,
                deep_depth=plan.max_depth if position == plan.deep_section else None,
                min_lists=2 if plan.sections == 1 else 1,
                intro=True if starts_with_paragraph else None,
                style=style,
                sentences=decks[languages[position]],
            )
        )
    tree = DocTree(
        schema_version="1",
        blocks=tuple(blocks),
        render=RenderHints(title_style=plan.title_style),
    )
    return BuiltDocument(tree=tree, tags=document_tags(tree))
