"""Category ``header-footer``: letters, memos and reports with page headers and footers.

Every document has at least one page region: a header only, a footer only,
or both. Region text is what real documents put there: the organisation's
name, a letterhead with its address, a classification ("Vertraulich"), a
department, a project, a version line, a contact line, the document's title.

* **Running titles.** In a share of the documents that have a title and a
  header, the header repeats the title heading word for word, as real
  reports do. Every other region text differs from every heading and from
  every paragraph of the body, and region texts differ from one another: the
  same line shown on every page is one region, not three.
* **Page slots.** Regions fill the slots default, first page, even pages in
  that order (see :class:`~docularity.corpus.tree.Region`). A first-page or
  even-page variant is only ever built when the body is long enough for
  every slot to be shown (:func:`visible_slots`): a region the reader never
  sees would be ground truth nobody can extract.
* **No page numbers.** No region holds a page number, "Seite 1 von 3" or a
  field: the tree cannot say on which page a text stands.

Letters carry an address block, a date line, a bold subject, a salutation and
a closing; memos a title and their To/From/Date/Subject fields; reports a
title and sections. A letter's date line names the place its letterhead
gives, so the document agrees with itself.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Final, Literal

from docularity.corpus.build import heading, para, strong
from docularity.corpus.categories.base import BuiltDocument, document_tags
from docularity.corpus.categories.note_blocks import (
    Body,
    Passage,
    SentenceWriter,
    TextStyle,
    assemble_body,
    body_words,
    main_language,
    plan_text_style,
    prose_writer,
    running_text,
    section_picker,
    section_starts,
    sure_pages,
    write_passage,
)
from docularity.corpus.content import POOLS, Language
from docularity.corpus.content.deal import Decks
from docularity.corpus.content.notes import (
    NOTES_POOLS,
    REGION_ROLES,
    RegionRole,
    capitalize_first,
    fill_note,
)
from docularity.corpus.content.stress import plain_typography
from docularity.corpus.tree import (
    Block,
    DocTree,
    Heading,
    Paragraph,
    Region,
    RenderHints,
    inline_text,
    iter_inline_runs,
)
from docularity.rng import Rng

type RegionKinds = Literal["header", "footer", "both"]
type Slot = Literal["default", "first", "even"]
type DocumentKind = Literal["letter", "memo", "report"]

#: Page slots in the order regions of one kind fill them.
SLOTS: Final[tuple[Slot, ...]] = ("default", "first", "even")

REGION_KINDS: Final[tuple[tuple[RegionKinds, int], ...]] = (
    ("header", 30),
    ("footer", 25),
    ("both", 45),
)

#: Share of documents with a title heading and a header whose header repeats
#: the title (a running title).
RUNNING_TITLE_SHARE: Final = 0.65

#: Share of region lines naming the organisation that set it in bold.
BOLD_ORGANISATION_SHARE: Final = 0.4

#: Roles that say the same thing; a document uses each group once.
_ROLE_GROUPS: Final[Mapping[RegionRole, str]] = {
    "org_address": "address",
    "org_department": "department",
}

type Layout = tuple[RegionRole, ...]

#: What a region holds, by kind and slot, as weights. A two-role layout is a
#: region of two paragraphs.
LAYOUTS: Final[Mapping[tuple[str, Slot], tuple[tuple[Layout, int], ...]]] = {
    ("header", "default"): (
        (("org",), 4),
        (("project",), 2),
        (("series",), 2),
        (("department",), 2),
        (("classification",), 2),
        (("org", "department"), 1),
        (("org_department",), 1),
        (("org", "classification"), 1),
        (("project", "classification"), 1),
    ),
    ("header", "first"): (
        (("org", "address"), 4),
        (("org",), 2),
        (("org", "department"), 2),
        (("org_address",), 2),
    ),
    ("header", "even"): (
        (("org",), 3),
        (("series",), 2),
        (("project",), 2),
        (("department",), 2),
        (("classification",), 1),
    ),
    ("footer", "default"): (
        (("classification",), 3),
        (("contact",), 2),
        (("org_address",), 2),
        (("status",), 3),
        (("registration",), 1),
        (("address", "contact"), 1),
        (("status", "classification"), 1),
    ),
    ("footer", "first"): (
        (("address", "registration"), 3),
        (("address", "contact"), 3),
        (("org_address",), 2),
        (("registration", "contact"), 1),
    ),
    ("footer", "even"): (
        (("status",), 2),
        (("classification",), 2),
        (("contact",), 1),
        (("department",), 1),
        (("project",), 1),
    ),
}

DOCUMENT_KINDS: Final[tuple[tuple[DocumentKind, int], ...]] = (
    ("letter", 35),
    ("memo", 25),
    ("report", 40),
)

#: How many page slots documents use, by kind: letters have a first-page
#: letterhead at most, odd and even pages are for longer reports.
SLOT_WEIGHTS: Final[Mapping[DocumentKind, tuple[tuple[int, int], ...]]] = {
    "letter": ((1, 75), (2, 25)),
    "memo": ((1, 85), (2, 10), (3, 5)),
    "report": ((1, 65), (2, 20), (3, 15)),
}

#: Body length in words by kind and slots, as ((min, max), weight). Documents
#: with more slots are longer, with room to spare (see :func:`visible_slots`).
LENGTHS: Final[Mapping[tuple[DocumentKind, int], tuple[tuple[tuple[int, int], int], ...]]] = {
    ("letter", 1): (((150, 450), 60), ((450, 850), 40)),
    ("letter", 2): (((1000, 1800), 1),),
    ("memo", 1): (((150, 600), 55), ((600, 1300), 45)),
    ("memo", 2): (((1000, 2400), 1),),
    ("memo", 3): (((1450, 2800), 1),),
    ("report", 1): (((300, 899), 40), ((900, 2999), 45), ((3000, 6000), 15)),
    ("report", 2): (((1000, 4000), 1),),
    ("report", 3): (((1450, 4000), 70), ((4000, 9000), 30)),
}


# --------------------------------------------------------------------------
# Regions
# --------------------------------------------------------------------------


def visible_slots(words: int) -> int:
    """How many page slots surely show on a body of ``words`` words.

    A first-page variant needs two pages and an even-page one three (the
    default slot is then shown from page three on). With at most
    :data:`~.note_blocks.WORDS_PER_PAGE` words per page and one page to
    spare, that is a body of more than 900 or more than 1350 words.
    """
    return max(1, min(len(SLOTS), sure_pages(words) - 1))


@dataclass(frozen=True, slots=True)
class RegionPlan:
    kinds: RegionKinds
    slots: int
    """Page slots in use: 1 (default only), 2 (with a first-page variant) or
    3 (with first-page and even-page variants)."""
    running_title: bool
    """The default header repeats the document's title heading."""


@dataclass(frozen=True, slots=True)
class Letterhead:
    """Who the document comes from.

    Every region line and title naming the organisation, its seat or its
    project uses these values, so a report of one company never carries
    another company's letterhead.
    """

    organisation: str
    sender: str
    """The organisation as it signs: its name, often with its legal form."""
    town: str
    street: str
    house: str
    postcode: str
    codename: str

    def slots(self) -> dict[str, str]:
        """Fixed slot values for :func:`~docularity.corpus.content.notes.fill_note`."""
        return {
            "org": self.organisation,
            "sender": self.sender,
            "town": self.town,
            "street": self.street,
            "house": self.house,
            "postcode": self.postcode,
            "codename": self.codename,
        }


def draw_letterhead(rng: Rng, language: Language) -> Letterhead:
    """An organisation of the ``language`` pool, its seat, street and project."""
    pool = NOTES_POOLS[language]
    name = rng.choice(pool.organisations)
    return Letterhead(
        organisation=name,
        sender=f"{name} {pool.legal_form(rng)}" if rng.chance(0.7) else name,
        town=rng.choice(pool.cities),
        street=pool.street(rng),
        house=pool.house_number(rng),
        postcode=pool.postcode(rng) if pool.postcode is not None else "",
        codename=rng.choice(pool.codenames),
    )


def plan_regions(
    rng: Rng,
    *,
    body_words: int,
    has_title: bool,
    slot_weights: Sequence[tuple[int, int]] = ((1, 70), (2, 20), (3, 10)),
) -> RegionPlan:
    """Draw which regions a body of ``body_words`` words gets.

    Slots the body is too short to show are left out of the draw.
    """
    kinds = rng.derive("kinds").weighted_choice(REGION_KINDS)
    allowed = [
        (slots, weight) for slots, weight in slot_weights if slots <= visible_slots(body_words)
    ]
    slots = rng.derive("slots").weighted_choice(allowed) if allowed else 1
    running = has_title and kinds != "footer" and rng.derive("running").chance(RUNNING_TITLE_SHARE)
    return RegionPlan(kinds=kinds, slots=slots, running_title=running)


def _slot_counts(rng: Rng, plan: RegionPlan) -> dict[str, int]:
    """How many regions each kind gets; at least one kind uses every slot."""
    kinds = ("header", "footer") if plan.kinds == "both" else (plan.kinds,)
    counts = {kind: rng.randint(1, plan.slots) for kind in kinds}
    if max(counts.values()) < plan.slots:
        counts[rng.choice(kinds)] = plan.slots
    return counts


class _Lines:
    """Draws region lines: each role once, no line twice, none equal to body text."""

    def __init__(
        self, language: Language, letterhead: Letterhead, seen: set[str], plain: bool
    ) -> None:
        self.language: Language = language
        self.letterhead = letterhead
        self.seen = seen
        self.plain = plain
        self.used: set[str] = set()

    def group(self, role: RegionRole) -> str:
        return _ROLE_GROUPS.get(role, role)

    def free(self, layout: Layout) -> bool:
        return not any(self.group(role) in self.used for role in layout)

    def line(self, rng: Rng, role: RegionRole) -> Paragraph | None:
        templates = NOTES_POOLS[self.language].region_lines[role]
        for attempt in range(8):
            draw = rng.derive(role, attempt)
            text = fill_note(draw.choice(templates), self.language, draw, self.letterhead.slots())
            text = plain_typography(text) if self.plain else text
            if text not in self.seen:
                self.seen.add(text)
                self.used.add(self.group(role))
                if role == "org" and draw.chance(BOLD_ORGANISATION_SHARE):
                    return para(strong(text))
                return para(text)
        return None

    def region(self, rng: Rng, kind: str, slot: Slot) -> tuple[Paragraph, ...]:
        layouts = [(layout, weight) for layout, weight in LAYOUTS[kind, slot] if self.free(layout)]
        layout: Layout
        if layouts:
            layout = rng.derive("layout").weighted_choice(layouts)
        else:
            unused: list[RegionRole] = [role for role in REGION_ROLES if self.free((role,))]
            layout = (rng.derive("fallback").choice(unused),)
        paragraphs = [
            self.line(rng.derive("line", index), role) for index, role in enumerate(layout)
        ]
        found = tuple(paragraph for paragraph in paragraphs if paragraph is not None)
        if found:
            return found
        for role in REGION_ROLES:
            if self.free((role,)):
                rescue = self.line(rng.derive("rescue", role), role)
                if rescue is not None:
                    return (rescue,)
        raise RuntimeError(f"no unused {kind} line could be drawn for the {slot} slot")


def build_regions(
    rng: Rng,
    language: Language,
    plan: RegionPlan,
    *,
    body_words: int,
    title: str | None = None,
    avoid: Iterable[str] = (),
    letterhead: Letterhead | None = None,
    plain: bool = False,
) -> tuple[Region, ...]:
    """The page headers and footers of a document written in ``language``.

    ``body_words`` is the length of the body the regions go with; a plan with
    more slots than such a body surely shows is refused. ``title`` is the
    text of the document's title heading, which a running-title header
    repeats; ``avoid`` holds every other text of the document (headings,
    paragraphs), which no region line may equal. Regions of one kind come in
    slot order: default, first page, even pages. With ``plain``, lines use
    ASCII quotes, dashes and spaces only.
    """
    if not 1 <= plan.slots <= len(SLOTS):
        raise ValueError(f"a document has 1 to {len(SLOTS)} page slots, not {plan.slots}")
    if plan.slots > visible_slots(body_words):
        raise ValueError(
            f"a body of {body_words} words does not surely show {plan.slots} page slots"
        )
    if plan.running_title and (title is None or plan.kinds == "footer"):
        raise ValueError("a running title needs a title and a header")
    head = (
        letterhead
        if letterhead is not None
        else draw_letterhead(rng.derive("letterhead"), language)
    )
    seen = {*avoid, *(() if title is None else (title,))}
    lines = _Lines(language, head, seen, plain)
    counts = _slot_counts(rng.derive("counts"), plan)
    drawn: dict[tuple[str, int], tuple[Paragraph, ...]] = {}
    if plan.running_title and title is not None:
        drawn["header", 0] = (para(title),)
    order = sorted(
        ((kind, index) for kind, count in counts.items() for index in range(count)),
        key=lambda key: ((key[1] + 2) % 3, key[0]),
    )
    for kind, index in order:
        if (kind, index) not in drawn:
            drawn[kind, index] = lines.region(rng.derive(kind, index), kind, SLOTS[index])
    return tuple(
        Region(type="region", kind=kind, blocks=drawn[kind, index])
        for kind in ("header", "footer")
        for index in range(counts.get(kind, 0))
    )


# --------------------------------------------------------------------------
# Bodies
# --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class HeaderFooterPlan:
    kind: DocumentKind
    slots: int
    target_words: int
    text: TextStyle
    first: Language
    has_title: bool
    title_style: bool
    kinds: RegionKinds
    running_title: bool


def plan_header_footer(rng: Rng) -> HeaderFooterPlan:
    """Draw everything about a header-footer document that is decided up front.

    The page slots are drawn before the length, and the length is drawn from
    a range long enough for those slots to be shown.
    """
    kind = rng.derive("kind").weighted_choice(DOCUMENT_KINDS)
    slots = rng.derive("slots").weighted_choice(SLOT_WEIGHTS[kind])
    low, high = rng.derive("length").weighted_choice(LENGTHS[kind, slots])
    text = plan_text_style(rng.derive("style"))
    has_title = kind == "memo" or (kind == "report" and rng.derive("title").chance(0.85))
    kinds = rng.derive("kinds").weighted_choice(REGION_KINDS)
    return HeaderFooterPlan(
        kind=kind,
        slots=slots,
        target_words=rng.derive("words").randint(low, high),
        text=text,
        first=main_language(rng.derive("first"), text.language),
        has_title=has_title,
        title_style=has_title and rng.derive("title-style").chance(0.5),
        kinds=kinds,
        running_title=has_title
        and kinds != "footer"
        and rng.derive("running").chance(RUNNING_TITLE_SHARE),
    )


def _first_sentence(sentence: str, writer: SentenceWriter) -> SentenceWriter:
    """A writer whose first sentence is ``sentence`` and the rest ``writer``'s."""
    written = 0

    def write(rng: Rng, language: Language) -> str:
        nonlocal written
        written += 1
        return sentence if written == 1 else writer(rng, language)

    return write


def _fill(rng: Rng, templates: Sequence[str], language: Language, style: TextStyle) -> str:
    """A filled template, capitalized and typeset."""
    return style.typeset(capitalize_first(fill_note(rng.choice(templates), language, rng)))


def _sections(
    rng: Rng, passages: Sequence[Passage], count: int, level: int, style: TextStyle
) -> dict[int, Heading]:
    starts = section_starts(rng.derive("starts"), len(passages), count)
    picker = section_picker(rng.derive("titles"))
    return {
        start: heading(
            level, style.typeset(picker.pick(rng.derive("title", number), passages[start].language))
        )
        for number, start in enumerate(starts)
    }


def _letter(
    rng: Rng, plan: HeaderFooterPlan, letterhead: Letterhead, writer: SentenceWriter
) -> Body:
    """A letter. Its opener keeps the case of its pool: after the salutation's
    comma a German letter goes on in lower case, an English one does not."""
    style, language = plan.text, plan.first
    pool = NOTES_POOLS[language]
    address, salutation = pool.recipient(rng.derive("recipient"))
    day = fill_note("{day_date}", language, rng.derive("date"))
    date_line = f"{letterhead.town}, {day}"
    opener_rng = rng.derive("opener")
    opener = style.typeset(fill_note(opener_rng.choice(pool.letter_openers), language, opener_rng))
    closer = _fill(rng.derive("closer"), pool.letter_closers, language, style)
    first_count = rng.derive("first-count").randint(2, 4)
    opening = write_passage(
        rng.derive("opening"),
        language,
        style,
        sentences=first_count,
        writer=_first_sentence(opener, writer),
    )
    rest_words = plan.target_words - opening.words
    passages = [opening]
    if rest_words > 0:
        follow: Language = language
        if style.language == "mixed":
            follow = "en" if language == "de" else "de"
        passages += running_text(rng.derive("text"), style, rest_words, first=follow, writer=writer)
    passages.append(
        write_passage(
            rng.derive("closing"),
            language,
            style,
            sentences=1,
            writer=_first_sentence(closer, writer),
        )
    )
    name, role = pool.signatory(rng.derive("signatory"))
    subject = _fill(rng.derive("subject"), pool.letter_subjects, language, style)
    before: list[Block] = [
        *(para(style.typeset(line)) for line in address),
        para(style.typeset(date_line)),
        para(strong(subject)),
        para(style.typeset(salutation)),
    ]
    closing = rng.derive("closing-line").choice(pool.letter_closings)
    after: list[Block] = [para(closing), para(style.typeset(name)), para(style.typeset(role))]
    return assemble_body(passages, before=before, after=after)


def _memo(rng: Rng, plan: HeaderFooterPlan, title: str, writer: SentenceWriter) -> Body:
    style, language = plan.text, plan.first
    pool = NOTES_POOLS[language]
    to_label, from_label, date_label, subject_label = pool.memo_labels
    name, _ = pool.signatory(rng.derive("author"))
    department = fill_note("{department}", language, rng.derive("department"))
    fields: list[tuple[str, str]] = [
        (to_label, _fill(rng.derive("to"), pool.memo_recipients, language, style)),
        (from_label, style.typeset(f"{name}, {department}")),
        (date_label, style.typeset(fill_note("{day_date}", language, rng.derive("date")))),
        (subject_label, _fill(rng.derive("subject"), pool.memo_subjects, language, style)),
    ]
    before: list[Block] = [heading(1, title)]
    before += [para(strong(label), " ", value) for label, value in fields]
    passages = running_text(
        rng.derive("text"), style, plan.target_words, first=language, writer=writer
    )
    count = 0 if plan.target_words < 700 else rng.derive("sections").randint(1, 3)
    headings = _sections(rng.derive("headings"), passages, count, 2, style)
    return assemble_body(passages, before=before, headings=headings)


def _report(rng: Rng, plan: HeaderFooterPlan, title: str | None, writer: SentenceWriter) -> Body:
    style = plan.text
    passages = running_text(
        rng.derive("text"), style, plan.target_words, first=plan.first, writer=writer
    )
    count_rng = rng.derive("sections")
    count = max(1, min(10, len(passages), plan.target_words // 450 + count_rng.randint(0, 2)))
    level = 1 if title is None else 2
    headings = _sections(rng.derive("headings"), passages, count, level, style)
    before: list[Block] = [] if title is None else [heading(1, title)]
    return assemble_body(passages, before=before, headings=headings)


def _texts(blocks: Sequence[Block]) -> set[str]:
    return {inline_text(run) for run in iter_inline_runs(blocks)}


def _title(rng: Rng, plan: HeaderFooterPlan, letterhead: Letterhead) -> str | None:
    """The title heading's text; a title naming an organisation or project names
    the letterhead's."""
    if not plan.has_title:
        return None
    language = plan.first
    templates = (
        NOTES_POOLS[language].memo_titles
        if plan.kind == "memo"
        else POOLS[language].title_templates
    )
    filled = fill_note(rng.choice(templates), language, rng, letterhead.slots())
    return plan.text.typeset(capitalize_first(filled))


def build_header_footer(rng: Rng, index: int) -> BuiltDocument:
    """Build header-footer document number ``index`` from its own stream ``rng``."""
    del index  # the stream already depends on the index
    plan = plan_header_footer(rng.derive("plan"))
    letterhead = draw_letterhead(rng.derive("letterhead"), plan.first)
    title = _title(rng.derive("title"), plan, letterhead)
    body_rng = rng.derive("body")
    writer = prose_writer(plan.text, Decks(rng.derive("decks")))
    if plan.kind == "letter":
        body = _letter(body_rng, plan, letterhead, writer)
    elif plan.kind == "memo":
        assert title is not None
        body = _memo(body_rng, plan, title, writer)
    else:
        body = _report(body_rng, plan, title, writer)
    regions = build_regions(
        rng.derive("regions"),
        plan.first,
        RegionPlan(kinds=plan.kinds, slots=plan.slots, running_title=plan.running_title),
        body_words=body_words(body.blocks),
        title=title,
        avoid=_texts(body.blocks),
        letterhead=letterhead,
        plain=plan.text.plain_typography,
    )
    tree = DocTree(
        schema_version="1",
        blocks=body.blocks,
        regions=regions,
        render=RenderHints(title_style=plan.title_style),
    )
    return BuiltDocument(tree=tree, tags=document_tags(tree))
