"""Category ``mixed-long``: long documents that combine everything.

A mixed-long document is an operating manual, a requirements specification,
a set of house rules or a staff handbook of eight to twenty pages, written the
way such documents are: a title, chapters and sections three to five levels
deep, running text in every part, and inside the sections the lists and
tables the topic calls for, with footnotes and a page header or footer. Every
difficulty of the other categories meets in one document, as it does in an
annual report or a handbook.

The documents are composed from the building blocks of the other categories:

* the outline (genre, chapters in the genre's order, levels, numbering,
  heading texts, the paragraphs under the headings) from :mod:`.deep_headings`;
* lists, their lead-ins and the remarks after them from :mod:`.nested_lists`;
* tables and the sentences that introduce them from :mod:`.table_blocks`;
* footnotes from :mod:`.footnotes`, which leaves references in table cells to
  the table categories, so :func:`add_cell_footnotes` adds those here;
* headers and footers from :mod:`.header_footer`.

How the parts are arranged
--------------------------
Tables and lists stand inside the sections, never piled up at the end. Each
*group* (a table, a list, or a list and a table directly after one another)
goes into a section of its own, drawn uniformly over the whole outline, and
sits at the start of its section (straight after the heading), in its middle,
or at its end (straight before the next heading). A list in the middle or at
the end is often announced by a lead-in ending in a colon and now and then
followed by a remark; a table there is often introduced by a sentence about
it. So every block type comes directly after every other one somewhere in the
category (a heading before a table, a table before a list, a list before a
heading, and so on), while two lists or two tables never touch.

Sizes are planned in words. Every document has 3,500 to 9,000 words; the
target is drawn from the bucket the document's index rotates through
(:data:`LENGTH_BUCKETS`), so every five consecutive documents span the range
whatever the seed. Headings, tables and lists are built first, and the
paragraphs under the headings then fill the rest of the target, leaving room
for the footnotes and the page regions. The paragraphs are planned from an
average length, so now and then a document comes out longer than 9,000
words; it is then built again from a target lowered by the excess.

Every draw comes from a child stream of the document's :class:`Rng` named
after what it decides, as in the other categories.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from types import MappingProxyType
from typing import Final, Literal, cast

from docularity.corpus.build import Part, inlines
from docularity.corpus.categories.base import (
    BuiltDocument,
    document_tags,
    references_after_digits,
    word_count,
)
from docularity.corpus.categories.deep_headings import (
    HeadingWriter,
    OutlineStyle,
    chapter_positions,
    document_sentences,
    heading_languages,
    outline_levels,
    outline_paragraph,
    plan_outline_style,
    section_labels,
)
from docularity.corpus.categories.footnotes import (
    MAX_REFERENCES_AFTER_DIGITS,
    NoteStyle,
    Placement,
    Unit,
    add_footnotes,
    build_footnote,
    footnote_id,
    insert_references,
    plan_note_style,
    unit_anchors,
)
from docularity.corpus.categories.header_footer import (
    REGION_KINDS,
    Letterhead,
    RegionPlan,
    build_regions,
    draw_letterhead,
)
from docularity.corpus.categories.inline import LINK_KINDS
from docularity.corpus.categories.nested_lists import (
    DEEP_FALLBACK_KIND,
    KIND_MAX_DEPTH,
    SentenceDeck,
    TextStyle,
    build_list,
    lead_in_paragraph,
    remark_paragraph,
)
from docularity.corpus.categories.note_blocks import Passage, body_words
from docularity.corpus.categories.prose import LANGUAGE_PLANS, LanguagePlan
from docularity.corpus.categories.table_blocks import GENRE_MERGES, TableSpec, table_section
from docularity.corpus.categories.table_blocks import Genre as TableGenre
from docularity.corpus.content import LANGUAGES, Language
from docularity.corpus.content.deal import Decks
from docularity.corpus.content.lists import ListKind
from docularity.corpus.content.notes import NOTES_POOLS
from docularity.corpus.content.outline import OutlineSentences, chapter_count
from docularity.corpus.content.outline_model import Genre
from docularity.corpus.content.stress import plain_typography
from docularity.corpus.tree import (
    Block,
    DocTree,
    Footnote,
    FootnoteRef,
    Heading,
    Paragraph,
    RenderHints,
    Table,
    TableCell,
    TableRow,
    inline_text,
    iter_inline_runs,
    iter_inlines,
)
from docularity.rng import Rng

type GroupKind = Literal["table", "list", "list-table", "table-list"]
"""What one group holds: a table, a list, or both directly after one another."""

type GroupPlace = Literal["lead", "middle", "end"]
"""Where a group sits in its section: straight after the heading, between
paragraphs, or straight before the next heading."""

MIN_WORDS: Final = 3500
MAX_WORDS: Final = 9000

#: Target words of the whole document (footnotes and regions included), one
#: bucket per document index modulo five. About 450 words make a page.
LENGTH_BUCKETS: Final = ((3500, 4400), (4400, 5300), (5300, 6200), (6200, 7300), (7300, 8500))

TITLE_STYLE_SHARE: Final = 0.4
#: The deepest heading level, the title being level 1 and chapters level 2.
DEEPEST_LEVELS: Final = ((3, 3), (4, 5), (5, 2))
#: Words per heading below the title, drawn per document: some documents have
#: many short sections, others fewer long ones.
WORDS_PER_HEADING: Final = (170, 270)
MIN_HEADINGS: Final = 12
#: Chapters run from one in eight headings to one in four, at least three and
#: at most as many as the genre has.
CHAPTERS_EVERY: Final = (8, 4)
MIN_CHAPTERS: Final = 3

#: A document gets about one table per 2,200 words and one list per 2,000
#: words, give or take one.
WORDS_PER_TABLE: Final = 2200
WORDS_PER_LIST: Final = 2000
MIN_TABLES: Final = 2
MAX_TABLES: Final = 5
MIN_LISTS: Final = 2
MAX_LISTS: Final = 5
#: Share of documents in which a list and a table follow each other directly.
PAIR_SHARE: Final = 0.5
#: Share of documents with a table that merges cells, and the share of their
#: other tables that merge cells too.
MERGED_SHARE: Final = 0.8
OTHER_MERGED_SHARE: Final = 0.2
#: The depth of the one list of a document that surely nests.
NESTED_DEPTHS: Final = ((2, 40), (3, 35), (4, 18), (5, 7))

GROUP_PLACES: Final[tuple[tuple[GroupPlace, int], ...]] = (
    ("lead", 25),
    ("middle", 45),
    ("end", 30),
)
LEAD_IN_SHARE: Final = 0.6
REMARK_SHARE: Final = 0.3
TABLE_INTRO_SHARE: Final = 0.6

#: Footnotes per 1000 words, as ((fewest, most), weight).
FOOTNOTE_DENSITIES: Final = (((1, 2), 30), ((2, 4), 45), ((4, 6), 25))
MIN_FOOTNOTES: Final = 3
MAX_FOOTNOTES: Final = 30
#: Share of documents with one or two references at the end of a table cell.
CELL_NOTE_SHARE: Final = 0.5

#: Page slots in use (1: default only, 2: with a first-page variant, 3: with
#: first-page and even-page variants). Every document is long enough to show all three.
REGION_SLOTS: Final = ((1, 50), (2, 30), (3, 20))
#: Share of the documents with a header whose default header repeats the title.
RUNNING_TITLE_SHARE: Final = 0.5

#: How often list items carry inline formatting, as nested-lists documents draw it.
LIST_FORMATTING: Final = ((0.0, 2), (0.15, 4), (0.35, 3))

#: How long a document's paragraphs are, in outline paragraphs of one to five
#: sentences joined into one (:func:`joined_paragraph`), as (parts, weight):
#: short paragraphs as in a manual, or longer ones as in a report.
PARAGRAPH_SIZES: Final = (
    (((1, 1),), 25),
    (((1, 2), (2, 3), (3, 1)), 45),
    (((2, 2), (3, 3), (4, 1)), 30),
)

#: The lists each genre has, only kinds whose vocabulary fits it (ADR 0024):
#: steps in a manual, requirements in a specification, procedures and
#: checklists in house rules, a packing list for an outing in a handbook. The
#: office checklists, agendas and trade-fair packing lists would not belong
#: in a device manual.
GENRE_LISTS: Final[Mapping[Genre, tuple[tuple[ListKind, int], ...]]] = MappingProxyType(
    {
        "manual": (("procedure", 1),),
        "specification": (("requirements", 5), ("checklist", 2), ("agenda", 2), ("procedure", 1)),
        "rules": (("procedure", 4), ("checklist", 4)),
        "handbook": (("checklist", 4), ("procedure", 3), ("agenda", 2), ("packing", 1)),
    }
)
#: The tables each genre has, only kinds whose settings fit it (ADR 0024):
#: technical data, readings and service contacts in a manual; tasks, a budget
#: and quotes in a specification; room bookings, contacts and the events of a
#: venue in house rules; contacts, courses and a training budget in a
#: handbook. A café price list, a programme of community courses or an
#: office to-do table would not belong in a device manual, and no genre gets a
#: school timetable (:func:`table_specs`).
GENRE_TABLES: Final[Mapping[Genre, tuple[tuple[TableGenre, int], ...]]] = MappingProxyType(
    {
        "manual": (("facts", 4), ("measurements", 3), ("contacts", 2)),
        "specification": (
            ("tasks", 3),
            ("budget", 3),
            ("comparison", 2),
            ("facts", 2),
            ("contacts", 1),
            ("timetable", 1),
        ),
        "rules": (("timetable", 3), ("contacts", 2), ("facts", 2), ("events", 1)),
        "handbook": (
            ("contacts", 3),
            ("timetable", 2),
            ("events", 2),
            ("facts", 2),
            ("budget", 1),
            ("tasks", 1),
        ),
    }
)

#: Paragraphs after the title, and between a heading with subheadings and its
#: first subheading.
_INTRO_PARAGRAPHS: Final = ((0, 10), (1, 7), (2, 2))
#: Words of an outline paragraph on average, as measured. The paragraphs are
#: planned to fill this share of what the target leaves, and topped up after.
_PART_WORDS: Final = 24.0
_PLANNED_SHARE: Final = 0.95
#: What a sentence ends with; a join after anything else (an emoji) is no
#: place for a footnote reference.
_SENTENCE_FINAL: Final = frozenset(".!?…)\"'“”‘’«»")
#: Words of a footnote and of the page regions on average, as measured: the
#: body leaves room for them.
_NOTE_WORDS: Final = 15
_REGION_WORDS: Final = 20
#: How many times more paragraphs one section may get than another.
_SECTION_WEIGHTS: Final = (1, 4)
_NOTE_REDRAWS: Final = 20
#: A document longer than :data:`MAX_WORDS` is built again from a target
#: lowered by its excess and this margin, at most this many times.
_SHORTEN_MARGIN: Final = 100
_SHORTENINGS: Final = 5


@dataclass(frozen=True, slots=True)
class MixedLongPlan:
    """Everything about a mixed-long document that is decided up front."""

    genre: Genre
    language: LanguagePlan
    target_words: int
    """Words of the whole document, footnotes and regions included."""
    title_style: bool
    deepest: int
    """The deepest heading level (the title is 1, chapters are 2)."""
    headings: int
    """Headings below the title."""
    chapters: int
    tables: int
    lists: int
    pairs: int
    """Groups in which a list and a table follow each other directly."""
    merged: bool
    """One table surely merges cells."""
    nested_depth: int
    """The depth of the one list that surely nests."""
    footnotes: int
    cell_notes: int
    """References at the end of table cells, among ``footnotes``."""
    regions: RegionPlan
    style: OutlineStyle
    list_style: TextStyle
    paragraph_parts: tuple[tuple[int, int], ...]
    """(outline paragraphs joined into one paragraph, weight)."""

    @property
    def paragraph_words(self) -> float:
        """Words a paragraph of this document has on average."""
        total = sum(weight for _, weight in self.paragraph_parts)
        return _PART_WORDS * sum(parts * weight for parts, weight in self.paragraph_parts) / total

    @property
    def body_target(self) -> int:
        """Words the body is filled to, leaving room for footnotes and regions."""
        room = self.footnotes * _NOTE_WORDS + _REGION_WORDS
        return max(MIN_WORDS, self.target_words - room)


def _clamped(value: int, low: int, high: int) -> int:
    return max(low, min(high, value))


def plan_mixed_long(rng: Rng, index: int) -> MixedLongPlan:
    """Draw everything about document ``index`` that is decided up front.

    The length comes from the bucket the index rotates through; the numbers
    of headings, chapters, tables, lists and footnotes follow from it.
    """
    style = plan_outline_style(rng.derive("style"))
    low, high = LENGTH_BUCKETS[index % len(LENGTH_BUCKETS)]
    target = rng.derive("words").randint(low, high)
    deepest = rng.derive("deepest").weighted_choice(DEEPEST_LEVELS)
    headings = max(MIN_HEADINGS, round(target / rng.derive("density").randint(*WORDS_PER_HEADING)))
    sparse, dense = CHAPTERS_EVERY
    most = min(chapter_count(style.genre), max(MIN_CHAPTERS, headings // dense))
    fewest = min(most, max(MIN_CHAPTERS, headings // sparse))
    chapters = min(rng.derive("chapters").randint(fewest, most), headings - (deepest - 2))
    counts = rng.derive("counts")
    tables = round(target / WORDS_PER_TABLE) + counts.randint(-1, 1)
    lists = round(target / WORDS_PER_LIST) + counts.randint(-1, 1)
    notes = rng.derive("footnotes")
    density = notes.randint(*notes.weighted_choice(FOOTNOTE_DENSITIES))
    region_rng = rng.derive("regions")
    kinds = region_rng.weighted_choice(REGION_KINDS)
    regions = RegionPlan(
        kinds=kinds,
        slots=region_rng.weighted_choice(REGION_SLOTS),
        running_title=kinds != "footer" and region_rng.chance(RUNNING_TITLE_SHARE),
    )
    list_style = TextStyle(
        plain_typography=style.plain_typography,
        emoji_rate=style.emoji_rate,
        formatting=rng.derive("list-style").weighted_choice(LIST_FORMATTING),
        links=any(kind in LINK_KINDS for kind, _ in style.kinds),
    )
    return MixedLongPlan(
        genre=style.genre,
        language=rng.derive("language").weighted_choice(LANGUAGE_PLANS),
        target_words=target,
        title_style=rng.derive("title-style").chance(TITLE_STYLE_SHARE),
        deepest=deepest,
        headings=headings,
        chapters=chapters,
        tables=_clamped(tables, MIN_TABLES, MAX_TABLES),
        lists=_clamped(lists, MIN_LISTS, MAX_LISTS),
        pairs=1 if rng.derive("pairs").chance(PAIR_SHARE) else 0,
        merged=rng.derive("merged").chance(MERGED_SHARE),
        nested_depth=rng.derive("nested").weighted_choice(NESTED_DEPTHS),
        footnotes=_clamped(round(target * density / 1000), MIN_FOOTNOTES, MAX_FOOTNOTES),
        cell_notes=notes.randint(1, 2) if notes.chance(CELL_NOTE_SHARE) else 0,
        regions=regions,
        style=style,
        list_style=list_style,
        paragraph_parts=rng.derive("paragraphs").weighted_choice(PARAGRAPH_SIZES),
    )


# --------------------------------------------------------------------------
# Groups: the tables and lists inside the sections
# --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class GroupSpec:
    """One group of a document: what it holds and where in its section it sits."""

    kind: GroupKind
    place: GroupPlace
    table: TableSpec | None = None
    list_kind: ListKind | None = None
    list_depth: int | None = None
    """The exact depth of the list, or None to draw it (up to ``max_depth``)."""
    max_depth: int = 1


def table_specs(rng: Rng, genre: Genre, count: int, *, merged: int | None) -> tuple[TableSpec, ...]:
    """The ``count`` tables of a document of ``genre``: kinds that belong in it,
    no kind twice while the genre has others left, and no timetable of a
    school (the genres are about devices, systems, buildings and workplaces).

    Table number ``merged`` merges cells, built around a merge its kind
    allows, and the others then merge cells now and then
    (:data:`OTHER_MERGED_SHARE`). With ``merged`` None no table merges cells,
    so documents with merged cells keep their stated share.
    """
    every = GENRE_TABLES[genre]
    used: set[TableGenre] = set()
    specs: list[TableSpec] = []
    for position in range(count):
        draw = rng.derive("table", position)
        must_merge = position == merged
        fitting = [pair for pair in every if not must_merge or GENRE_MERGES[pair[0]]]
        kind = draw.weighted_choice([pair for pair in fitting if pair[0] not in used] or fitting)
        used.add(kind)
        mergeable = merged is not None and bool(GENRE_MERGES[kind])
        merges = must_merge or (mergeable and draw.chance(OTHER_MERGED_SHARE))
        specs.append(TableSpec(kind, merged=merges, school=False))
    return tuple(specs)


def list_kinds(rng: Rng, genre: Genre, count: int) -> tuple[ListKind, ...]:
    """The kinds of the ``count`` lists of a document of ``genre``."""
    return tuple(
        rng.derive("list", position).weighted_choice(GENRE_LISTS[genre])
        for position in range(count)
    )


def plan_groups(rng: Rng, plan: MixedLongPlan) -> tuple[GroupSpec, ...]:
    """The groups of a document, in document order.

    ``plan.pairs`` groups hold a list and a table directly after one another
    (in either order); the other tables and lists stand alone. One list nests
    exactly ``plan.nested_depth`` levels, as a checklist if its own kind
    cannot nest that deep; one table merges cells if the plan says so.
    """
    kinds: list[GroupKind] = [
        *(rng.derive("pair", n).choice(("list-table", "table-list")) for n in range(plan.pairs)),
        *("table" for _ in range(plan.tables - plan.pairs)),
        *("list" for _ in range(plan.lists - plan.pairs)),
    ]
    merged = rng.derive("merged").below(plan.tables) if plan.merged else None
    tables = iter(table_specs(rng.derive("tables"), plan.genre, plan.tables, merged=merged))
    lists = iter(list_kinds(rng.derive("lists"), plan.genre, plan.lists))
    nested = rng.derive("nested").below(plan.lists)
    groups: list[GroupSpec] = []
    list_number = 0
    for position, kind in enumerate(rng.derive("order").shuffled(kinds)):
        list_kind: ListKind | None = None
        depth: int | None = None
        if "list" in kind:
            list_kind = next(lists)
            if list_number == nested:
                depth = plan.nested_depth
                if KIND_MAX_DEPTH[list_kind] < depth:
                    list_kind = DEEP_FALLBACK_KIND
            list_number += 1
        groups.append(
            GroupSpec(
                kind=kind,
                place=rng.derive("place", position).weighted_choice(GROUP_PLACES),
                table=next(tables) if "table" in kind else None,
                list_kind=list_kind,
                list_depth=depth,
                max_depth=plan.nested_depth,
            )
        )
    return tuple(groups)


def group_blocks(
    rng: Rng,
    language: Language,
    group: GroupSpec,
    *,
    style: TextStyle,
    sentences: SentenceDeck,
) -> list[Block]:
    """The blocks of one group, in ``language``.

    A group at the start of its section stands straight after the heading.
    Elsewhere a list is often announced by a lead-in ending in a colon, and a
    table by a sentence about it. A list that ends its group is now and then
    followed by a remark. In a pair, the second part follows the first
    directly. With ``style.plain_typography`` the tables and their sentences
    are typed plainly too.
    """
    parts = group.kind.split("-")
    blocks: list[Block] = []
    announce = group.place != "lead"
    for position, part in enumerate(parts):
        part_rng = rng.derive(part)
        first = position == 0
        if part == "table":
            assert group.table is not None
            intro = first and announce and part_rng.derive("intro").chance(TABLE_INTRO_SHARE)
            built = table_section(part_rng, language, group.table, heading_level=None, intro=intro)
            plain = style.plain_typography
            blocks.extend(rewrite_block(block, plain=True) if plain else block for block in built)
            continue
        assert group.list_kind is not None
        kind = group.list_kind
        if first and announce and part_rng.derive("lead-in").chance(LEAD_IN_SHARE):
            lead_rng = part_rng.derive("lead-in", "paragraph")
            blocks.append(lead_in_paragraph(lead_rng, language, kind, style, sentences=sentences))
        blocks.append(
            build_list(
                part_rng.derive("list"),
                language,
                group.max_depth,
                kind=kind,
                depth=group.list_depth,
                style=style,
                sentences=sentences,
            )
        )
        if position == len(parts) - 1 and part_rng.derive("remark").chance(REMARK_SHARE):
            remark_rng = part_rng.derive("remark", "paragraph")
            blocks.append(remark_paragraph(remark_rng, language, kind, style, sentences=sentences))
    return blocks


# --------------------------------------------------------------------------
# Paragraphs and sections
# --------------------------------------------------------------------------


def joined_paragraph(
    rng: Rng,
    language: Language,
    style: OutlineStyle,
    *,
    parts: int,
    sentences: OutlineSentences | None = None,
    chapter: int | None = None,
) -> Passage:
    """One paragraph of ``parts`` outline paragraphs (each of one to five sentences).

    Reports and handbooks write longer paragraphs than a manual's notes under
    a heading; joining outline paragraphs gives them, each part with its own
    inline formatting. As within one outline paragraph, no two sentences of
    the joined paragraph open with the same words: each part continues the
    openings of the parts before it. The joins are sentence ends, which the
    passage records for footnote references, unless a part ends in an emoji.
    ``sentences`` is the document's sentence supply and ``chapter`` the
    genre chapter the paragraph stands in (see
    :func:`~.deep_headings.outline_paragraph`).
    """
    if parts < 1:
        raise ValueError(f"a paragraph needs at least one part, got {parts}")
    said = sentences if sentences is not None else document_sentences(rng.derive("deck"), style)
    openings: set[tuple[str, ...]] = set()
    joined: list[Part] = []
    ends: list[int] = []
    offset = 0
    for number in range(parts):
        piece = outline_paragraph(
            rng.derive("part", number),
            language,
            style,
            sentences=said,
            chapter=chapter,
            openings=openings,
        )
        if joined:
            joined.append(" ")
            offset += 1
        joined.extend(piece.inlines)
        text = inline_text(piece.inlines)
        offset += len(text)
        if number < parts - 1 and text[-1] in _SENTENCE_FINAL:
            ends.append(offset)
    paragraph = Paragraph(type="paragraph", inlines=inlines(joined))
    return Passage(language, paragraph, tuple(ends))


@dataclass(slots=True)
class _Section:
    """One heading below the title and what stands under it before the next heading."""

    index: int
    heading: Heading
    language: Language
    chapter: int | None
    """The genre chapter the section belongs to (None beyond the genre's chapters)."""
    leaf: bool
    """No subheadings: the section is filled with paragraphs."""
    weight: int
    """How many paragraphs the section gets, relative to the others."""
    group: list[Block] = field(default_factory=list[Block])
    place: GroupPlace | None = None
    planned: tuple[int, int] = (0, 0)
    """Paragraphs to write before and after the group."""
    before: list[Passage] = field(default_factory=list[Passage])
    after: list[Passage] = field(default_factory=list[Passage])

    def grow(self, passage: Passage) -> None:
        """Add a paragraph where it keeps the group in its place."""
        (self.before if self.place == "end" else self.after).append(passage)

    def content(self) -> list[Block | Passage]:
        return [self.heading, *self.before, *self.group, *self.after]


@dataclass(frozen=True, slots=True)
class _Outline:
    title: Heading
    sections: list[_Section]
    first: Language
    """The language of the title and the first chapter."""


def _outline(rng: Rng, plan: MixedLongPlan, writer: HeadingWriter) -> _Outline:
    """The title, and the headings below it as sections still without content."""
    style = plan.style
    levels = outline_levels(
        rng.derive("levels"),
        headings=plan.headings,
        chapters=plan.chapters,
        top=2,
        deepest=plan.deepest,
    )
    languages = heading_languages(rng.derive("languages"), plan.language, levels)
    labels = section_labels(
        levels, numbering=style.numbering, languages=languages, no_break=style.no_break_labels
    )
    title = writer.title(rng.derive("title"), languages[0])
    positions = iter(chapter_positions(rng.derive("chapters"), style.genre, plan.chapters))
    weights = rng.derive("weights")
    chapter: int | None = None
    sections: list[_Section] = []
    for index, (level, label, language) in enumerate(zip(levels, labels, languages, strict=True)):
        if level == 2:
            chapter = next(positions)
        head = writer.heading(
            rng.derive("heading", index),
            language=language,
            level=level,
            depth=level - 2,
            label=label,
            chapter=chapter,
        )
        leaf = index + 1 == len(levels) or levels[index + 1] <= level
        weight = weights.randint(*_SECTION_WEIGHTS)
        sections.append(_Section(index, head, language, chapter, leaf, weight))
    return _Outline(title, sections, languages[0])


def _place_groups(
    rng: Rng,
    plan: MixedLongPlan,
    sections: Sequence[_Section],
    decks: Mapping[Language, SentenceDeck],
) -> None:
    """Build the groups into sections drawn uniformly over the outline, one per section."""
    groups = plan_groups(rng.derive("groups"), plan)
    hosts = sorted(rng.derive("hosts").sample(range(len(sections)), len(groups)))
    for host, group in zip(hosts, groups, strict=True):
        section = sections[host]
        section.place = group.place
        section.group = group_blocks(
            rng.derive("group", host),
            section.language,
            group,
            style=plan.list_style,
            sentences=decks[section.language],
        )


def _plan_paragraphs(rng: Rng, sections: Sequence[_Section], paragraphs: int) -> None:
    """Decide how many of about ``paragraphs`` paragraphs each section gets.

    A section with subheadings gets an introduction of zero to two paragraphs.
    A section without gets at least one (two if its group sits in its middle)
    and a share of the rest by its weight. A group keeps its place: no
    paragraph comes before a group at the start or after one at the end, and
    a group in the middle of a section too short for that moves to its start.
    """
    counts: dict[int, int] = {}
    for section in sections:
        if not section.leaf:
            draw = rng.derive("count", section.index)
            counts[section.index] = draw.weighted_choice(_INTRO_PARAGRAPHS)
        else:
            counts[section.index] = 2 if section.place == "middle" else 1
    leaves = [(section.index, section.weight) for section in sections if section.leaf]
    spread = rng.derive("spread")
    for _ in range(max(0, paragraphs - sum(counts.values()))):
        counts[spread.weighted_choice(leaves)] += 1
    for section in sections:
        count = counts[section.index]
        if section.place == "end":
            section.planned = (count, 0)
        elif section.place == "middle" and count >= 2:
            split = rng.derive("split", section.index).randint(1, count - 1)
            section.planned = (split, count - split)
        else:
            if section.place == "middle":
                section.place = "lead"
            section.planned = (0, count)


@dataclass(frozen=True, slots=True)
class _Body:
    """The body of a mixed-long document before its footnotes."""

    blocks: tuple[Block, ...]
    sentence_ends: Mapping[int, tuple[int, ...]]
    """Known sentence ends inside paragraphs, by block index."""
    table_languages: Mapping[int, Language]
    """The language of every table, by its block index."""
    first: Language
    """The language of the title and the first chapter."""


def _body(rng: Rng, plan: MixedLongPlan) -> _Body:
    """Title, preamble and sections, the paragraphs filling what headings and
    groups leave of the body's words."""
    style = plan.style
    said = document_sentences(rng.derive("outline-sentences"), style)
    outline = _outline(rng.derive("outline"), plan, HeadingWriter(style))
    sections, first = outline.sections, outline.first
    decks: dict[Language, SentenceDeck] = {
        language: SentenceDeck(rng.derive("sentences", language), language)
        for language in LANGUAGES
    }
    _place_groups(rng.derive("groups"), plan, sections, decks)

    def paragraph(draw: Rng, language: Language, chapter: int | None) -> Passage:
        parts = draw.derive("parts").weighted_choice(plan.paragraph_parts)
        return joined_paragraph(draw, language, style, parts=parts, sentences=said, chapter=chapter)

    preamble_rng = rng.derive("preamble")
    preamble = [
        paragraph(preamble_rng.derive("paragraph", number), first, None)
        for number in range(preamble_rng.weighted_choice(_INTRO_PARAGRAPHS))
    ]
    words = body_words([outline.title]) + sum(passage.words for passage in preamble)
    words += sum(body_words([section.heading, *section.group]) for section in sections)
    budget = (plan.body_target - words) * _PLANNED_SHARE
    _plan_paragraphs(rng.derive("paragraphs"), sections, round(budget / plan.paragraph_words))

    for section in sections:
        before, after = section.planned
        written = [
            paragraph(
                rng.derive("paragraph", section.index, number), section.language, section.chapter
            )
            for number in range(before + after)
        ]
        section.before, section.after = written[:before], written[before:]
        words += sum(passage.words for passage in written)

    growing = [(section, section.weight) for section in sections if section.leaf]
    extra = rng.derive("extra")
    added = 0
    while words < plan.body_target:
        section = extra.weighted_choice(growing)
        passage = paragraph(extra.derive("paragraph", added), section.language, section.chapter)
        section.grow(passage)
        words += passage.words
        added += 1

    blocks: list[Block] = [outline.title]
    ends: dict[int, tuple[int, ...]] = {}
    tables: dict[int, Language] = {}
    pieces: list[tuple[Language, Block | Passage]] = [
        *((first, passage) for passage in preamble),
        *((section.language, part) for section in sections for part in section.content()),
    ]
    for language, part in pieces:
        if isinstance(part, Passage):
            ends[len(blocks)] = part.sentence_ends
            blocks.append(part.paragraph)
            continue
        if isinstance(part, Table):
            tables[len(blocks)] = language
        blocks.append(part)
    return _Body(tuple(blocks), ends, tables, first)


# --------------------------------------------------------------------------
# Footnotes in table cells, footnote numbering, plain typography
# --------------------------------------------------------------------------


def _rewritten(node: object, *, plain: bool, refs: Mapping[str, str]) -> object:
    """A dumped tree node with plain typography and/or renamed footnote references."""
    if isinstance(node, dict):
        fields = cast(dict[str, object], node)
        kind = fields.get("type")
        if kind == "text" and plain:
            return {**fields, "text": plain_typography(cast(str, fields["text"]))}
        if kind == "footnote_ref":
            old = cast(str, fields["id"])
            return {**fields, "id": refs.get(old, old)}
        return {key: _rewritten(value, plain=plain, refs=refs) for key, value in fields.items()}
    if isinstance(node, list):
        return [_rewritten(item, plain=plain, refs=refs) for item in cast(list[object], node)]
    return node


def rewrite_block(
    block: Block, *, plain: bool = False, refs: Mapping[str, str] | None = None
) -> Block:
    """``block`` with its text in plain typography (if ``plain``) and its
    footnote references renamed by ``refs``.

    Tables have no plain-typography option of their own, so a document typed
    on a plain keyboard passes its tables through here.
    """
    dumped = _rewritten(block.model_dump(mode="json"), plain=plain, refs=refs or {})
    return type(block).model_validate(dumped)


def _reference_ids(blocks: Sequence[Block]) -> list[str]:
    return [
        inline.id
        for run in iter_inline_runs(blocks)
        for inline in iter_inlines(run)
        if isinstance(inline, FootnoteRef)
    ]


def number_footnotes(
    blocks: Sequence[Block], footnotes: Sequence[Footnote]
) -> tuple[tuple[Block, ...], tuple[Footnote, ...]]:
    """Rename the footnotes ``fn-1``, ``fn-2``, ... in the order a reader meets
    their references, and return them in that order.

    References placed in several passes (running text first, table cells
    after) end up numbered as in the footnotes category. Every footnote must
    be referenced from ``blocks``.
    """
    order = _reference_ids(blocks)
    by_id = {note.id: note for note in footnotes}
    if sorted(by_id) != sorted(order):
        raise ValueError("every footnote must be referenced exactly once from the blocks")
    names = {old: footnote_id(number) for number, old in enumerate(order, start=1)}
    renamed = tuple(
        rewrite_block(block, refs=names) if _reference_ids([block]) else block for block in blocks
    )
    notes = tuple(
        Footnote(type="footnote", id=names[old], blocks=by_id[old].blocks) for old in order
    )
    return renamed, notes


@dataclass(frozen=True, slots=True)
class CellAnchor:
    """The end of a table cell's text, where a footnote reference reads naturally."""

    block: int
    row: int
    cell: int
    """The cell's position in its row's ``cells``."""
    offset: int
    after_digit: bool = False
    """The cell's text ends in a digit (an amount, a date, a room number)."""


def cell_anchors(blocks: Sequence[Block]) -> list[CellAnchor]:
    """The end of every table cell of ``blocks`` written as one run of text that
    does not end in a space or an emoji, and holds no reference yet."""
    anchors: list[CellAnchor] = []
    for block_index, block in enumerate(blocks):
        if not isinstance(block, Table):
            continue
        for row_index, row in enumerate(block.rows):
            for cell_index, cell in enumerate(row.cells):
                if not cell.inlines or any(
                    isinstance(inline, FootnoteRef) for inline in iter_inlines(cell.inlines)
                ):
                    continue
                for anchor in unit_anchors(0, Unit("item", block_index, cell.inlines)):
                    anchors.append(
                        CellAnchor(
                            block_index, row_index, cell_index, anchor.offset, anchor.after_digit
                        )
                    )
    return anchors


def _with_reference(table: Table, anchor: CellAnchor, identifier: str) -> Table:
    rows: list[TableRow] = []
    for row_index, row in enumerate(table.rows):
        cells: list[TableCell] = []
        for cell_index, cell in enumerate(row.cells):
            if (row_index, cell_index) == (anchor.row, anchor.cell) and cell.inlines:
                placed = insert_references(cell.inlines, [Placement(anchor.offset, (identifier,))])
                cell = TableCell(
                    inlines=placed,
                    rowspan=cell.rowspan,
                    colspan=cell.colspan,
                    is_header=cell.is_header,
                )
            cells.append(cell)
        rows.append(TableRow(cells=tuple(cells)))
    return Table(type="table", rows=tuple(rows))


def _note_text(note: Footnote) -> tuple[str, ...]:
    return tuple(inline_text(block.inlines) for block in note.blocks)


def add_cell_footnotes(
    rng: Rng,
    blocks: Sequence[Block],
    *,
    count: int,
    languages: Mapping[int, Language],
    fallback: Language,
    style: NoteStyle | None = None,
    start: int = 1,
    avoid: Sequence[Footnote] = (),
    decks: Decks | None = None,
    digit_budget: int = MAX_REFERENCES_AFTER_DIGITS,
) -> tuple[tuple[Block, ...], tuple[Footnote, ...]]:
    """Give ``count`` table cells of ``blocks`` a footnote reference at the end of their text.

    A note on a column label, a row label or a value ("inkl. MwSt.", "as of
    March") is how tables carry footnotes. The references go to the cells of
    :func:`cell_anchors`, each into another table while some table has none
    yet. Each note is written in the language of its table (``languages``
    by block index, else ``fallback``) and never says what a note of
    ``avoid`` or an earlier one says; its templates are dealt from ``decks``
    (pass the document's, as given to ``add_footnotes``). At most
    ``digit_budget`` of the references follow a digit: pass what the
    document's running text left of :data:`~.footnotes.MAX_REFERENCES_AFTER_DIGITS`.
    Ids run
    ``footnote_id(start)``, ``footnote_id(start + 1)``, ...;
    :func:`number_footnotes` numbers them in reading order. Raises
    ``ValueError`` if fewer cells than ``count`` take a reference.
    """
    if count < 0:
        raise ValueError(f"count must be >= 0, got {count}")
    dealt = decks if decks is not None else Decks(rng.derive("decks"))
    new = list(blocks)
    notes: list[Footnote] = []
    written = {_note_text(note) for note in avoid}
    noted: set[int] = set()
    budget = digit_budget
    for number in range(count):
        anchors = [anchor for anchor in cell_anchors(new) if budget > 0 or not anchor.after_digit]
        if not anchors:
            raise ValueError(f"no table cell left for {count - number} more reference(s)")
        draw = rng.derive("cell", number)
        tables = sorted({anchor.block for anchor in anchors})
        table = draw.choice([block for block in tables if block not in noted] or tables)
        anchor = draw.choice([anchor for anchor in anchors if anchor.block == table])
        identifier = footnote_id(start + number)
        current = new[table]
        assert isinstance(current, Table)
        new[table] = _with_reference(current, anchor, identifier)
        budget -= anchor.after_digit
        noted.add(table)
        language = languages.get(table, fallback)
        note_rng = rng.derive("note", number)
        note = build_footnote(note_rng, identifier, language, style=style, decks=dealt)
        for attempt in range(_NOTE_REDRAWS):
            if _note_text(note) not in written:
                break
            redraw = note_rng.derive("redraw", attempt)
            note = build_footnote(redraw, identifier, language, style=style, decks=dealt)
        written.add(_note_text(note))
        notes.append(note)
    return tuple(new), tuple(notes)


# --------------------------------------------------------------------------
# Regions and the category
# --------------------------------------------------------------------------


def letterhead_for(rng: Rng, language: Language, title: str) -> Letterhead:
    """A letterhead in ``language`` whose organisation is the one ``title`` names, if any.

    A staff handbook of one organisation carries that organisation's name in
    its header and footer, never another's.
    """
    drawn = draw_letterhead(rng, language)
    named = [org for org in NOTES_POOLS[language].organisations if org in title]
    if not named:
        return drawn
    organisation = max(named, key=len)
    sender = organisation + drawn.sender[len(drawn.organisation) :]
    return replace(drawn, organisation=organisation, sender=sender)


def _texts(blocks: Sequence[Block], footnotes: Sequence[Footnote]) -> set[str]:
    runs = [*iter_inline_runs(blocks), *(b.inlines for note in footnotes for b in note.blocks)]
    return {inline_text(run) for run in runs}


def build_mixed_long(rng: Rng, index: int) -> BuiltDocument:
    """Build mixed-long document number ``index`` from its own stream ``rng``.

    A document that comes out longer than :data:`MAX_WORDS` is built again
    from a target lowered by its excess; raises ``RuntimeError`` if it stays
    too long.
    """
    plan = plan_mixed_long(rng.derive("plan"), index)
    for _ in range(_SHORTENINGS):
        tree = _document(rng, plan)
        excess = word_count(tree) - MAX_WORDS
        if excess <= 0:
            return BuiltDocument(tree=tree, tags=document_tags(tree))
        plan = replace(plan, target_words=plan.target_words - excess - _SHORTEN_MARGIN)
    raise RuntimeError(f"mixed-long document {index} stays longer than {MAX_WORDS} words")


def _document(rng: Rng, plan: MixedLongPlan) -> DocTree:
    """The tree of the document ``plan`` describes, from the document's stream ``rng``."""
    body = _body(rng.derive("body"), plan)
    note_style = plan_note_style(
        rng.derive("note-style"), document_kind="report", plain=plan.style.plain_typography
    )
    cells = min(plan.cell_notes, len(cell_anchors(body.blocks)))
    note_decks = Decks(rng.derive("note-decks"))
    blocks, notes = add_footnotes(
        rng.derive("footnotes"),
        body.blocks,
        count=plan.footnotes - cells,
        language=body.first,
        style=note_style,
        sentence_ends=body.sentence_ends,
        decks=note_decks,
    )
    blocks, more = add_cell_footnotes(
        rng.derive("cell-notes"),
        blocks,
        count=cells,
        languages=body.table_languages,
        fallback=body.first,
        style=note_style,
        start=len(notes) + 1,
        avoid=notes,
        decks=note_decks,
        digit_budget=MAX_REFERENCES_AFTER_DIGITS - references_after_digits(blocks),
    )
    blocks, footnotes = number_footnotes(blocks, (*notes, *more))
    title = blocks[0]
    assert isinstance(title, Heading)
    title_text = inline_text(title.inlines)
    regions = build_regions(
        rng.derive("regions"),
        body.first,
        plan.regions,
        body_words=body_words(blocks),
        title=title_text,
        avoid=_texts(blocks, footnotes),
        letterhead=letterhead_for(rng.derive("letterhead"), body.first, title_text),
        plain=plan.style.plain_typography,
    )
    return DocTree(
        schema_version="1",
        blocks=blocks,
        footnotes=footnotes,
        regions=regions,
        render=RenderHints(title_style=plan.title_style),
    )
