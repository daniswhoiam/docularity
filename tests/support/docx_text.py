"""An independent DOCX reader for tests, and the comparison of a package with its tree.

The reader uses nothing but :mod:`zipfile` and :mod:`xml.etree`: never
python-docx and never the producer, so a mistake in how the producer writes
WordprocessingML cannot hide itself in the way the result is read back.

It is deliberately strict. Anything it does not understand (fields, tabs,
breaks, hidden or re-cased text, a second section, a table in a header, an
endnotes or comments part) is a :class:`DocxReadError`, because unknown
content is exactly what could make a document show more or less than its
tree. What it accepts it reports in structured form: the body as paragraphs
(with style, text, runs and list numbering) and tables (rows of cells with
``gridSpan`` and ``vMerge``), the footnotes by id, and the header and footer
paragraphs per page slot together with the settings that enable those slots.

The second half, :func:`assert_matches_tree`, compares such a package with the
tree it was rendered from, node by node.
"""

from __future__ import annotations

import io
import posixpath
import re
import zipfile
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Final, Literal
from xml.etree import ElementTree

from docularity.corpus.tree import (
    DocTree,
    Emphasis,
    FootnoteRef,
    Heading,
    Inline,
    Link,
    ListBlock,
    Paragraph,
    Strong,
    Table,
    Text,
    cell_blocks,
    inline_text,
    iter_inline_runs,
    iter_inlines,
)

W: Final = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
R: Final = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
PACKAGE_RELATIONSHIPS: Final = "{http://schemas.openxmlformats.org/package/2006/relationships}"
CONTENT_TYPES_NS: Final = "{http://schemas.openxmlformats.org/package/2006/content-types}"
XML_SPACE: Final = "{http://www.w3.org/XML/1998/namespace}space"

_RELATIONSHIP: Final = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
OFFICE_DOCUMENT_REL: Final = _RELATIONSHIP + "officeDocument"
HYPERLINK_REL: Final = _RELATIONSHIP + "hyperlink"
HEADER_REL: Final = _RELATIONSHIP + "header"
FOOTER_REL: Final = _RELATIONSHIP + "footer"
FOOTNOTES_REL: Final = _RELATIONSHIP + "footnotes"
NUMBERING_REL: Final = _RELATIONSHIP + "numbering"
STYLES_REL: Final = _RELATIONSHIP + "styles"
SETTINGS_REL: Final = _RELATIONSHIP + "settings"

_WML: Final = "application/vnd.openxmlformats-officedocument.wordprocessingml."
#: The content type each story-bearing part must be declared with.
PART_CONTENT_TYPES: Final = {
    HEADER_REL: _WML + "header+xml",
    FOOTER_REL: _WML + "footer+xml",
    FOOTNOTES_REL: _WML + "footnotes+xml",
    NUMBERING_REL: _WML + "numbering+xml",
    STYLES_REL: _WML + "styles+xml",
    SETTINGS_REL: _WML + "settings+xml",
}

#: Relationship types of the main document part that carry no visible text of
#: their own. Anything else (endnotes, comments, glossary, images) is refused.
_KNOWN_DOCUMENT_RELATIONSHIPS: Final = frozenset(
    {
        HYPERLINK_REL,
        HEADER_REL,
        FOOTER_REL,
        FOOTNOTES_REL,
        NUMBERING_REL,
        STYLES_REL,
        SETTINGS_REL,
        _RELATIONSHIP + "webSettings",
        _RELATIONSHIP + "fontTable",
        _RELATIONSHIP + "theme",
        _RELATIONSHIP + "customXml",
        "http://schemas.microsoft.com/office/2007/relationships/stylesWithEffects",
    }
)

#: Run properties under which ``w:t`` text is not what a reader sees.
HIDING_OR_RECASING: Final = ("vanish", "specVanish", "webHidden", "caps", "smallCaps")
SLOTS: Final = ("default", "first", "even")
_BORDERS: Final = ("top", "left", "bottom", "right", "insideH", "insideV")

_PARAGRAPH_PROPERTIES: Final = frozenset({"pStyle", "numPr", "spacing", "rPr"})
_RUN_CONTENT: Final = frozenset(
    {"rPr", "t", "footnoteReference", "footnoteRef", "separator", "continuationSeparator"}
)
_ROW_PROPERTIES: Final = frozenset({"tblHeader"})
_CELL_PROPERTIES: Final = frozenset({"tcW", "gridSpan", "vMerge"})


class DocxReadError(ValueError):
    """The package holds something this reader does not accept."""


# --------------------------------------------------------------------------
# What a package says
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class DocxRun:
    text: str
    bold: bool = False
    italic: bool = False
    href: str | None = None
    footnote_reference: int | None = None
    """Id of the footnote a ``w:footnoteReference`` in this run points at."""
    footnote_mark: bool = False
    """The run holds ``w:footnoteRef``: the automatic mark inside a footnote."""
    mark_space: bool = False
    """The run is the single plain space that follows the automatic mark. It
    separates the mark from the note's text and is part of neither, so it is
    left out of the paragraph's ``text``."""
    separator: str | None = None
    """``separator`` or ``continuationSeparator`` in a separator footnote."""
    style_id: str | None = None


@dataclass(frozen=True)
class ListLevel:
    """The numbering a list paragraph gets, resolved through the numbering part."""

    num_id: int
    abstract_num_id: int
    level: int
    num_format: str
    level_text: str
    start: int
    start_override: int | None

    @property
    def is_bullet(self) -> bool:
        return self.num_format == "bullet"


@dataclass(frozen=True)
class DocxParagraph:
    style_id: str | None
    style_name: str
    text: str
    """Visible text: every ``w:t`` in document order, hyperlink runs included."""
    runs: tuple[DocxRun, ...]
    numbering: ListLevel | None

    @property
    def footnote_references(self) -> tuple[tuple[int, int], ...]:
        """(footnote id, offset in ``text``) of every footnote reference, in order."""
        found: list[tuple[int, int]] = []
        offset = 0
        for run in self.runs:
            if run.footnote_reference is not None:
                found.append((run.footnote_reference, offset))
            offset += len(run.text)
        return tuple(found)

    @property
    def is_empty(self) -> bool:
        return not self.runs and self.numbering is None


@dataclass(frozen=True)
class DocxCell:
    grid_span: int
    v_merge: Literal["restart", "continue"] | None
    paragraphs: tuple[DocxParagraph, ...]


@dataclass(frozen=True)
class DocxRow:
    cells: tuple[DocxCell, ...]
    is_header: bool
    """The row carries ``w:tblHeader``."""


@dataclass(frozen=True)
class DocxTable:
    style_id: str | None
    grid_columns: int
    rows: tuple[DocxRow, ...]
    bordered: bool
    """All six borders are drawn, directly or through the table style."""


type DocxBlock = DocxParagraph | DocxTable


@dataclass(frozen=True)
class DocxFootnote:
    id: int
    kind: str
    """``normal``, ``separator`` or ``continuationSeparator``."""
    paragraphs: tuple[DocxParagraph, ...]


@dataclass(frozen=True)
class DocxPackage:
    body: tuple[DocxBlock, ...]
    footnotes: tuple[DocxFootnote, ...]
    """Every ``w:footnote`` of the footnotes part, separators included, in part order."""
    footnote_settings: tuple[int, ...]
    """Footnote ids listed under ``w:footnotePr`` in the settings part."""
    headers: Mapping[str, tuple[DocxParagraph, ...]]
    """Paragraphs of each header slot the section defines (``default``, ``first``, ``even``)."""
    footers: Mapping[str, tuple[DocxParagraph, ...]]
    title_page: bool
    """The section enables its first-page header and footer (``w:titlePg``)."""
    even_and_odd_headers: bool
    """The settings enable even-page headers and footers (``w:evenAndOddHeaders``)."""

    @property
    def normal_footnotes(self) -> dict[int, DocxFootnote]:
        return {note.id: note for note in self.footnotes if note.kind == "normal"}


# --------------------------------------------------------------------------
# Reading
# --------------------------------------------------------------------------


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _is_on(properties: ElementTree.Element | None, name: str) -> bool:
    if properties is None:
        return False
    toggle = properties.find(f"{W}{name}")
    return toggle is not None and toggle.get(f"{W}val") not in {"0", "false", "off"}


def _int_value(element: ElementTree.Element | None, default: int) -> int:
    if element is None:
        return default
    return int(element.get(f"{W}val", str(default)))


@dataclass(frozen=True)
class _Relationship:
    type: str
    target: str
    external: bool


@dataclass(frozen=True)
class _Style:
    type: str
    name: str
    based_on: str | None
    element: ElementTree.Element


@dataclass(frozen=True)
class _NumDefinition:
    abstract_num_id: int
    start_overrides: Mapping[int, int]


@dataclass(frozen=True)
class _Level:
    num_format: str
    level_text: str
    start: int


class _Reader:
    def __init__(self, data: bytes) -> None:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = [info.filename for info in archive.infolist()]
            if len(set(names)) != len(names):
                raise DocxReadError("the package has duplicate entry names")
            self.entries = {name: archive.read(name) for name in names}
        types = self.xml("[Content_Types].xml")
        self.defaults = {
            element.get("Extension", "").lower(): element.get("ContentType", "")
            for element in types.iter(f"{CONTENT_TYPES_NS}Default")
        }
        self.overrides = {
            element.get("PartName", ""): element.get("ContentType", "")
            for element in types.iter(f"{CONTENT_TYPES_NS}Override")
        }
        (main,) = [
            rel for rel in self.relationships("").values() if rel.type == OFFICE_DOCUMENT_REL
        ]
        self.document_name = main.target
        self.document_rels = self.relationships(self.document_name)
        for rel in self.document_rels.values():
            if rel.type not in _KNOWN_DOCUMENT_RELATIONSHIPS:
                raise DocxReadError(f"unexpected relationship from the document: {rel.type}")
            if not rel.external:
                self.check_part(rel)
        self.styles = self._read_styles()
        self.default_paragraph_style = next(
            (
                style_id
                for style_id, style in self.styles.items()
                if style.type == "paragraph" and style.element.get(f"{W}default") == "1"
            ),
            None,
        )
        defaults = self.xml_of(STYLES_REL).find(f"{W}docDefaults/{W}rPrDefault/{W}rPr")
        for toggle in HIDING_OR_RECASING:
            if _is_on(defaults, toggle):
                raise DocxReadError(f"the document defaults turn on {toggle}")
        self.nums, self.abstract_nums = self._read_numbering()
        self.checked_styles: set[str] = set()

    # -- package plumbing --------------------------------------------------

    def xml(self, name: str) -> ElementTree.Element:
        try:
            return ElementTree.fromstring(self.entries[name])
        except KeyError:
            raise DocxReadError(f"the package has no part {name!r}") from None

    def relationships(self, part: str) -> dict[str, _Relationship]:
        directory, base = posixpath.split(part)
        rels_name = posixpath.join(directory, "_rels", f"{base}.rels")
        if rels_name not in self.entries:
            return {}
        found: dict[str, _Relationship] = {}
        for element in self.xml(rels_name).iter(f"{PACKAGE_RELATIONSHIPS}Relationship"):
            external = element.get("TargetMode") == "External"
            target = element.get("Target", "")
            if not external:
                target = (
                    target.lstrip("/")
                    if target.startswith("/")
                    else posixpath.normpath(posixpath.join(directory, target))
                )
            found[element.get("Id", "")] = _Relationship(element.get("Type", ""), target, external)
        return found

    def content_type(self, name: str) -> str | None:
        override = self.overrides.get(f"/{name}")
        if override is not None:
            return override
        return self.defaults.get(posixpath.splitext(name)[1].lstrip(".").lower())

    def check_part(self, rel: _Relationship) -> None:
        if rel.target not in self.entries:
            raise DocxReadError(f"relationship target {rel.target!r} is missing")
        expected = PART_CONTENT_TYPES.get(rel.type)
        actual = self.content_type(rel.target)
        if actual is None or (expected is not None and actual != expected):
            raise DocxReadError(f"{rel.target!r} has content type {actual!r}, not {expected!r}")

    def story_relationships(self, part: str) -> dict[str, _Relationship]:
        """Relationships of a header, footer or footnotes part: hyperlinks only."""
        found = self.relationships(part)
        for rel in found.values():
            if rel.type != HYPERLINK_REL:
                raise DocxReadError(f"unexpected relationship from {part}: {rel.type}")
        return found

    def related(self, rel_type: str) -> list[_Relationship]:
        return [rel for rel in self.document_rels.values() if rel.type == rel_type]

    def xml_of(self, rel_type: str) -> ElementTree.Element:
        (rel,) = self.related(rel_type)
        return self.xml(rel.target)

    # -- styles and numbering ----------------------------------------------

    def _read_styles(self) -> dict[str, _Style]:
        styles: dict[str, _Style] = {}
        for element in self.xml_of(STYLES_REL).iter(f"{W}style"):
            name = element.find(f"{W}name")
            based_on = element.find(f"{W}basedOn")
            styles[element.get(f"{W}styleId", "")] = _Style(
                type=element.get(f"{W}type", ""),
                name="" if name is None else name.get(f"{W}val", ""),
                based_on=None if based_on is None else based_on.get(f"{W}val"),
                element=element,
            )
        return styles

    def style_chain(self, style_id: str) -> list[_Style]:
        chain: list[_Style] = []
        current: str | None = style_id
        while current is not None:
            style = self.styles.get(current)
            if style is None:
                raise DocxReadError(f"style {current!r} is used but not defined")
            if style in chain:
                raise DocxReadError(f"style {current!r} is based on itself")
            chain.append(style)
            current = style.based_on
        return chain

    def check_style_visibility(self, style_id: str) -> None:
        """No style a paragraph or run uses (nor its ancestors) hides or re-cases text."""
        if style_id in self.checked_styles:
            return
        for style in self.style_chain(style_id):
            for toggle in HIDING_OR_RECASING:
                if _is_on(style.element.find(f"{W}rPr"), toggle):
                    raise DocxReadError(f"style {style_id!r} turns on {toggle}")
        self.checked_styles.add(style_id)

    def _read_numbering(self) -> tuple[dict[int, _NumDefinition], dict[int, dict[int, _Level]]]:
        rels = self.related(NUMBERING_REL)
        if not rels:
            return {}, {}
        numbering = self.xml(rels[0].target)
        abstract_nums: dict[int, dict[int, _Level]] = {}
        for abstract in numbering.findall(f"{W}abstractNum"):
            if abstract.find(f"{W}numStyleLink") is not None:
                raise DocxReadError("numbering through a numbering style is not supported")
            levels: dict[int, _Level] = {}
            for level in abstract.findall(f"{W}lvl"):
                fmt = level.find(f"{W}numFmt")
                text = level.find(f"{W}lvlText")
                levels[int(level.get(f"{W}ilvl", "0"))] = _Level(
                    num_format="decimal" if fmt is None else fmt.get(f"{W}val", ""),
                    level_text="" if text is None else text.get(f"{W}val", ""),
                    start=_int_value(level.find(f"{W}start"), 0),
                )
            abstract_nums[int(abstract.get(f"{W}abstractNumId", ""))] = levels
        nums: dict[int, _NumDefinition] = {}
        for num in numbering.findall(f"{W}num"):
            overrides: dict[int, int] = {}
            for override in num.findall(f"{W}lvlOverride"):
                if override.find(f"{W}lvl") is not None:
                    raise DocxReadError("level definitions inside w:num are not supported")
                start = override.find(f"{W}startOverride")
                if start is not None:
                    overrides[int(override.get(f"{W}ilvl", ""))] = _int_value(start, 0)
            abstract_id = num.find(f"{W}abstractNumId")
            if abstract_id is None:
                raise DocxReadError("a w:num without w:abstractNumId")
            nums[int(num.get(f"{W}numId", ""))] = _NumDefinition(
                abstract_num_id=_int_value(abstract_id, -1), start_overrides=overrides
            )
        return nums, abstract_nums

    def list_level(self, num_id: int, level: int) -> ListLevel | None:
        if num_id == 0:
            return None
        definition = self.nums.get(num_id)
        if definition is None:
            raise DocxReadError(f"paragraph refers to undefined numbering {num_id}")
        levels = self.abstract_nums.get(definition.abstract_num_id)
        if levels is None or level not in levels:
            raise DocxReadError(f"numbering {num_id} defines no level {level}")
        found = levels[level]
        return ListLevel(
            num_id=num_id,
            abstract_num_id=definition.abstract_num_id,
            level=level,
            num_format=found.num_format,
            level_text=found.level_text,
            start=found.start,
            start_override=definition.start_overrides.get(level),
        )

    def paragraph_numbering(
        self, properties: ElementTree.Element | None, style_id: str | None
    ) -> ListLevel | None:
        direct = None if properties is None else properties.find(f"{W}numPr")
        if direct is not None:
            num_id = direct.find(f"{W}numId")
            if num_id is not None:
                return self.list_level(
                    _int_value(num_id, 0), _int_value(direct.find(f"{W}ilvl"), 0)
                )
        if style_id is None:
            return None
        for style in self.style_chain(style_id):
            inherited = style.element.find(f"{W}pPr/{W}numPr")
            if inherited is not None and inherited.find(f"{W}numId") is not None:
                return self.list_level(
                    _int_value(inherited.find(f"{W}numId"), 0),
                    _int_value(inherited.find(f"{W}ilvl"), 0),
                )
        return None

    # -- stories -------------------------------------------------------------

    def read_paragraph(
        self, element: ElementTree.Element, rels: Mapping[str, _Relationship]
    ) -> DocxParagraph:
        properties = element.find(f"{W}pPr")
        if properties is not None:
            for child in properties:
                if _local(child.tag) not in _PARAGRAPH_PROPERTIES:
                    raise DocxReadError(f"unexpected paragraph property {_local(child.tag)}")
        style = None if properties is None else properties.find(f"{W}pStyle")
        style_id = None if style is None else style.get(f"{W}val")
        effective = style_id if style_id is not None else self.default_paragraph_style
        if effective is not None:
            self.check_style_visibility(effective)
        runs: list[DocxRun] = []
        for child in element:
            tag = _local(child.tag)
            if tag == "pPr":
                continue
            if tag == "r":
                runs.append(self.read_run(child, None))
            elif tag == "hyperlink":
                if child.get(f"{W}anchor") is not None:
                    raise DocxReadError("internal hyperlinks are not expected")
                rel = rels.get(child.get(f"{R}id", ""))
                if rel is None or rel.type != HYPERLINK_REL or not rel.external:
                    raise DocxReadError("a hyperlink without an external hyperlink relationship")
                for run in child:
                    if _local(run.tag) != "r":
                        raise DocxReadError(f"unexpected hyperlink content {_local(run.tag)}")
                    runs.append(self.read_run(run, rel.target))
            else:
                raise DocxReadError(f"unexpected paragraph content {tag}")
        if len(runs) > 1 and runs[0].footnote_mark and _is_mark_space(runs[1]):
            runs[1] = replace(runs[1], mark_space=True)
        return DocxParagraph(
            style_id=style_id,
            style_name="" if effective is None else self.styles[effective].name,
            text="".join(run.text for run in runs if not run.mark_space),
            runs=tuple(runs),
            numbering=self.paragraph_numbering(properties, style_id),
        )

    def read_run(self, element: ElementTree.Element, href: str | None) -> DocxRun:
        properties = element.find(f"{W}rPr")
        for toggle in HIDING_OR_RECASING:
            if _is_on(properties, toggle):
                raise DocxReadError(f"run property {toggle} changes the visible text")
        style = None if properties is None else properties.find(f"{W}rStyle")
        style_id = None if style is None else style.get(f"{W}val")
        if style_id is not None:
            self.check_style_visibility(style_id)
        texts: list[str] = []
        reference: int | None = None
        mark = False
        separator: str | None = None
        content = [child for child in element if _local(child.tag) != "rPr"]
        for child in content:
            tag = _local(child.tag)
            if tag not in _RUN_CONTENT:
                raise DocxReadError(f"unexpected run content {tag}")
            if tag == "t":
                if child.get(XML_SPACE) != "preserve":
                    raise DocxReadError("w:t without xml:space='preserve'")
                texts.append(child.text or "")
            elif tag == "footnoteReference":
                reference = int(child.get(f"{W}id", ""))
            elif tag == "footnoteRef":
                mark = True
            else:
                separator = tag
        if (reference is not None or mark or separator is not None) and len(content) != 1:
            raise DocxReadError("footnote references, marks and separators stand alone in a run")
        return DocxRun(
            text="".join(texts),
            bold=_is_on(properties, "b"),
            italic=_is_on(properties, "i"),
            href=href,
            footnote_reference=reference,
            footnote_mark=mark,
            separator=separator,
            style_id=style_id,
        )

    def read_paragraphs(
        self, children: Iterable[ElementTree.Element], rels: Mapping[str, _Relationship]
    ) -> tuple[DocxParagraph, ...]:
        """A story that may hold paragraphs only: a cell, footnote, header or footer."""
        paragraphs: list[DocxParagraph] = []
        for child in children:
            if _local(child.tag) != "p":
                raise DocxReadError(f"unexpected block {_local(child.tag)} in a paragraph story")
            paragraphs.append(self.read_paragraph(child, rels))
        return tuple(paragraphs)

    def read_table(
        self, element: ElementTree.Element, rels: Mapping[str, _Relationship]
    ) -> DocxTable:
        rows: list[DocxRow] = []
        properties = element.find(f"{W}tblPr")
        grid = element.find(f"{W}tblGrid")
        if properties is None or grid is None:
            raise DocxReadError("a table needs w:tblPr and w:tblGrid")
        for child in element:
            tag = _local(child.tag)
            if tag in {"tblPr", "tblGrid"}:
                continue
            if tag != "tr":
                raise DocxReadError(f"unexpected table content {tag}")
            row_properties = child.find(f"{W}trPr")
            if row_properties is not None:
                for prop in row_properties:
                    if _local(prop.tag) not in _ROW_PROPERTIES:
                        raise DocxReadError(f"unexpected row property {_local(prop.tag)}")
            cells: list[DocxCell] = []
            for cell in child:
                cell_tag = _local(cell.tag)
                if cell_tag == "trPr":
                    continue
                if cell_tag != "tc":
                    raise DocxReadError(f"unexpected row content {cell_tag}")
                cells.append(self.read_cell(cell, rels))
            rows.append(DocxRow(cells=tuple(cells), is_header=_is_on(row_properties, "tblHeader")))
        style = properties.find(f"{W}tblStyle")
        style_id = None if style is None else style.get(f"{W}val")
        return DocxTable(
            style_id=style_id,
            grid_columns=len(grid.findall(f"{W}gridCol")),
            rows=tuple(rows),
            bordered=self.table_bordered(properties, style_id),
        )

    def read_cell(
        self, element: ElementTree.Element, rels: Mapping[str, _Relationship]
    ) -> DocxCell:
        properties = element.find(f"{W}tcPr")
        merge: Literal["restart", "continue"] | None = None
        span = 1
        if properties is not None:
            for prop in properties:
                if _local(prop.tag) not in _CELL_PROPERTIES:
                    raise DocxReadError(f"unexpected cell property {_local(prop.tag)}")
            span = _int_value(properties.find(f"{W}gridSpan"), 1)
            v_merge = properties.find(f"{W}vMerge")
            if v_merge is not None:
                value = v_merge.get(f"{W}val", "continue")
                if value not in {"restart", "continue"}:
                    raise DocxReadError(f"unexpected vMerge value {value!r}")
                merge = "restart" if value == "restart" else "continue"
        content = [child for child in element if _local(child.tag) != "tcPr"]
        paragraphs = self.read_paragraphs(content, rels)
        if not paragraphs:
            raise DocxReadError("a table cell needs at least one paragraph")
        return DocxCell(grid_span=span, v_merge=merge, paragraphs=paragraphs)

    def table_bordered(self, properties: ElementTree.Element, style_id: str | None) -> bool:
        sources = [properties]
        if style_id is not None:
            sources += [
                tbl_pr
                for style in self.style_chain(style_id)
                if (tbl_pr := style.element.find(f"{W}tblPr")) is not None
            ]
        drawn: dict[str, bool] = {}
        for source in sources:
            borders = source.find(f"{W}tblBorders")
            if borders is None:
                continue
            for side in _BORDERS:
                border = borders.find(f"{W}{side}")
                if border is not None and side not in drawn:
                    drawn[side] = border.get(f"{W}val") not in {"nil", "none"}
        return all(drawn.get(side, False) for side in _BORDERS)

    def read_body(self) -> tuple[tuple[DocxBlock, ...], ElementTree.Element]:
        body = self.xml(self.document_name).find(f"{W}body")
        if body is None:
            raise DocxReadError("the document has no body")
        children = list(body)
        if not children or _local(children[-1].tag) != "sectPr":
            raise DocxReadError("the body must end with its section properties")
        blocks: list[DocxBlock] = []
        for child in children[:-1]:
            tag = _local(child.tag)
            if tag == "p":
                blocks.append(self.read_paragraph(child, self.document_rels))
            elif tag == "tbl":
                blocks.append(self.read_table(child, self.document_rels))
            else:
                raise DocxReadError(f"unexpected body element {tag}")
        return tuple(blocks), children[-1]

    def read_regions(
        self, section: ElementTree.Element, kind: Literal["header", "footer"]
    ) -> dict[str, tuple[DocxParagraph, ...]]:
        slots: dict[str, tuple[DocxParagraph, ...]] = {}
        root_tag = "hdr" if kind == "header" else "ftr"
        for reference in section.findall(f"{W}{kind}Reference"):
            slot = reference.get(f"{W}type", "")
            if slot not in SLOTS or slot in slots:
                raise DocxReadError(f"{kind} slot {slot!r} is unknown or defined twice")
            rel = self.document_rels.get(reference.get(f"{R}id", ""))
            if rel is None or rel.type != (HEADER_REL if kind == "header" else FOOTER_REL):
                raise DocxReadError(f"the {slot} {kind} reference does not resolve")
            root = self.xml(rel.target)
            if _local(root.tag) != root_tag:
                raise DocxReadError(f"{rel.target} is not a {kind} part")
            slots[slot] = self.read_paragraphs(root, self.story_relationships(rel.target))
        return slots

    def read_footnotes(self) -> tuple[DocxFootnote, ...]:
        rels = self.related(FOOTNOTES_REL)
        if not rels:
            return ()
        if len(rels) > 1:
            raise DocxReadError("more than one footnotes part")
        root = self.xml(rels[0].target)
        part_rels = self.story_relationships(rels[0].target)
        notes: list[DocxFootnote] = []
        for element in root:
            if _local(element.tag) != "footnote":
                raise DocxReadError(f"unexpected footnotes content {_local(element.tag)}")
            notes.append(
                DocxFootnote(
                    id=int(element.get(f"{W}id", "")),
                    kind=element.get(f"{W}type", "normal"),
                    paragraphs=self.read_paragraphs(element, part_rels),
                )
            )
        if len({note.id for note in notes}) != len(notes):
            raise DocxReadError("footnote ids are not unique")
        return tuple(notes)

    def read(self) -> DocxPackage:
        body, section = self.read_body()
        settings = self.xml_of(SETTINGS_REL)
        return DocxPackage(
            body=body,
            footnotes=self.read_footnotes(),
            footnote_settings=tuple(
                int(note.get(f"{W}id", ""))
                for note in settings.findall(f"{W}footnotePr/{W}footnote")
            ),
            headers=self.read_regions(section, "header"),
            footers=self.read_regions(section, "footer"),
            title_page=_is_on(section, "titlePg"),
            even_and_odd_headers=_is_on(settings, "evenAndOddHeaders"),
        )


def read_package(data: bytes) -> DocxPackage:
    """What the DOCX ``data`` says, or :class:`DocxReadError`."""
    return _Reader(data).read()


# --------------------------------------------------------------------------
# Tables as grids, numbering as labels
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class GridCell:
    """A table cell resolved onto the grid: its anchor position and spans."""

    row: int
    col: int
    rowspan: int
    colspan: int
    paragraphs: tuple[DocxParagraph, ...]


@dataclass(frozen=True)
class TableLayout:
    cells: tuple[GridCell, ...]
    """Every cell at its anchor, row by row."""
    continuations: tuple[DocxCell, ...]
    """The ``vMerge="continue"`` cells, whose content no reader shows."""


def table_layout(table: DocxTable) -> TableLayout:
    """Resolve ``gridSpan`` and ``vMerge`` into anchored cells, the way word processors do.

    Raises :class:`DocxReadError` if a row does not fill the grid exactly, or a
    continuation cell has no vertically merged cell of the same columns above.
    """
    cells: list[GridCell] = []
    continuations: list[DocxCell] = []
    open_spans: dict[tuple[int, int], int] = {}
    for row_index, row in enumerate(table.rows):
        col = 0
        still_open: dict[tuple[int, int], int] = {}
        for cell in row.cells:
            key = (col, cell.grid_span)
            if cell.v_merge == "continue":
                if key not in open_spans:
                    raise DocxReadError(
                        f"row {row_index}, column {col}: a continuation cell with nothing to "
                        "continue above it"
                    )
                index = open_spans[key]
                anchor = cells[index]
                cells[index] = GridCell(
                    anchor.row, anchor.col, anchor.rowspan + 1, anchor.colspan, anchor.paragraphs
                )
                still_open[key] = index
                continuations.append(cell)
            else:
                cells.append(GridCell(row_index, col, 1, cell.grid_span, cell.paragraphs))
                if cell.v_merge == "restart":
                    still_open[key] = len(cells) - 1
            col += cell.grid_span
        if col != table.grid_columns:
            raise DocxReadError(
                f"row {row_index} covers {col} grid columns, the grid has {table.grid_columns}"
            )
        open_spans = still_open
    cells.sort(key=lambda cell: (cell.row, cell.col))
    return TableLayout(tuple(cells), tuple(continuations))


def iter_paragraphs(blocks: Sequence[DocxBlock]) -> Iterator[DocxParagraph]:
    """Every paragraph in document order, table cells row by row (continuations included)."""
    for block in blocks:
        if isinstance(block, DocxParagraph):
            yield block
        else:
            for row in block.rows:
                for cell in row.cells:
                    yield from cell.paragraphs


type CounterScope = Literal["num", "abstract"]


def list_labels(package: DocxPackage, *, scope: CounterScope) -> list[tuple[DocxParagraph, str]]:
    """The label (``"2."``, a bullet) every list paragraph of the body displays.

    Consumers disagree on whether two ``w:num`` instances of one abstract
    definition share counters (``scope="abstract"``, with ``startOverride``
    restarting a level on its first use) or not (``scope="num"``). A document
    whose labels come out the same under both does not depend on the choice.
    A level restarts whenever a lower level of the same counters is used.
    """
    counters: dict[int, list[int | None]] = {}
    used: set[tuple[int, int]] = set()
    labels: list[tuple[DocxParagraph, str]] = []
    for paragraph in iter_paragraphs(package.body):
        level = paragraph.numbering
        if level is None:
            continue
        key = level.num_id if scope == "num" else level.abstract_num_id
        values = counters.setdefault(key, [None] * 9)
        first_use = (level.num_id, level.level) not in used
        used.add((level.num_id, level.level))
        current = values[level.level]
        if scope == "num":
            start = level.start if level.start_override is None else level.start_override
            value = start if current is None else current + 1
        elif first_use and level.start_override is not None:
            value = level.start_override
        else:
            value = level.start if current is None else current + 1
        values[level.level] = value
        for deeper in range(level.level + 1, 9):
            values[deeper] = None
        labels.append((paragraph, _label(level, values)))
    return labels


def _label(level: ListLevel, values: Sequence[int | None]) -> str:
    if level.is_bullet:
        return level.level_text
    if level.num_format != "decimal":
        raise DocxReadError(f"number format {level.num_format!r} is not supported")

    def substitute(match: re.Match[str]) -> str:
        value = values[int(match.group(1)) - 1]
        if value is None:
            raise DocxReadError(f"level text {level.level_text!r} refers to an unused level")
        return str(value)

    return re.sub(r"%([1-9])", substitute, level.level_text)


# --------------------------------------------------------------------------
# Comparing a package with the tree it was rendered from
# --------------------------------------------------------------------------


type Comparable = tuple[str, bool, bool, str | None, int | None]


def _is_mark_space(run: DocxRun) -> bool:
    """Exactly one space, with no formatting, style or link: what follows a footnote's mark."""
    return run == DocxRun(text=" ")


def _paragraphs_of(blocks: Iterator[DocxBlock]) -> Iterator[DocxParagraph]:
    """Draw paragraphs from ``blocks`` one at a time; a table where a paragraph belongs fails."""
    for block in blocks:
        assert isinstance(block, DocxParagraph), f"expected a paragraph, found {block}"
        yield block


def _comparable(runs: Sequence[DocxRun]) -> list[Comparable]:
    """Runs as (text, bold, italic, href, footnote), neighbouring text runs of equal
    formatting joined: two producers may split text into runs differently."""
    merged: list[Comparable] = []
    for run in runs:
        if run.footnote_mark or run.mark_space or run.separator is not None:
            raise AssertionError(f"unexpected run {run}")
        item: Comparable = (run.text, run.bold, run.italic, run.href, run.footnote_reference)
        previous = merged[-1] if merged else None
        if (
            previous is not None
            and previous[4] is None
            and item[4] is None
            and previous[1:4] == item[1:4]
        ):
            merged[-1] = (previous[0] + item[0], *item[1:])
        else:
            merged.append(item)
    return [item for item in merged if item[0] or item[4] is not None]


def _expected(
    inlines: Sequence[Inline],
    footnote_ids: Mapping[str, int],
    *,
    bold: bool = False,
    italic: bool = False,
    href: str | None = None,
) -> list[DocxRun]:
    runs: list[DocxRun] = []
    for inline in inlines:
        if isinstance(inline, Text):
            runs.append(DocxRun(inline.text, bold, italic, href))
        elif isinstance(inline, Emphasis):
            runs += _expected(inline.inlines, footnote_ids, bold=bold, italic=True, href=href)
        elif isinstance(inline, Strong):
            runs += _expected(inline.inlines, footnote_ids, bold=True, italic=italic, href=href)
        elif isinstance(inline, Link):
            runs += _expected(
                inline.inlines, footnote_ids, bold=bold, italic=italic, href=inline.href
            )
        else:
            runs.append(DocxRun("", bold, italic, href, footnote_reference=footnote_ids[inline.id]))
    return runs


def expected_reference_offsets(inlines: Sequence[Inline]) -> list[tuple[str, int]]:
    """(tree footnote id, offset in the run's text) of every reference in ``inlines``."""
    found: list[tuple[str, int]] = []
    offset = 0
    for inline in iter_inlines(inlines):
        if isinstance(inline, Text):
            offset += len(inline.text)
        elif isinstance(inline, FootnoteRef):
            found.append((inline.id, offset))
    return found


def footnote_id_mapping(tree: DocTree, package: DocxPackage) -> dict[str, int]:
    """Tree footnote id -> DOCX footnote id, from the references in document order."""
    tree_refs = [
        inline.id
        for run in iter_inline_runs(tree.blocks)
        for inline in iter_inlines(run)
        if isinstance(inline, FootnoteRef)
    ]
    docx_refs = [
        footnote
        for paragraph in iter_paragraphs(package.body)
        for footnote, _ in paragraph.footnote_references
    ]
    assert len(tree_refs) == len(docx_refs), (tree_refs, docx_refs)
    assert len(set(docx_refs)) == len(docx_refs), "a DOCX footnote is referenced twice"
    return dict(zip(tree_refs, docx_refs, strict=True))


def _heading_style(block: Heading, *, title_style: bool) -> str:
    if title_style:
        return "Title" if block.level == 1 else f"Heading{block.level - 1}"
    return f"Heading{block.level}"


@dataclass
class _ListTracker:
    num_ids: dict[int, int] = field(default_factory=dict[int, int])
    ordered: dict[int, bool] = field(default_factory=dict[int, bool])
    items: dict[int, list[DocxParagraph]] = field(default_factory=dict[int, list[DocxParagraph]])


class _Comparison:
    def __init__(self, tree: DocTree, package: DocxPackage) -> None:
        self.tree = tree
        self.package = package
        self.footnote_ids = footnote_id_mapping(tree, package)
        self.lists = _ListTracker()

    def paragraph(self, inlines: Sequence[Inline], paragraph: DocxParagraph) -> None:
        assert paragraph.text == inline_text(inlines)
        assert _comparable(paragraph.runs) == _comparable(_expected(inlines, self.footnote_ids))
        expected_offsets = [
            (self.footnote_ids[ref], offset) for ref, offset in expected_reference_offsets(inlines)
        ]
        assert list(paragraph.footnote_references) == expected_offsets

    def plain(self, inlines: Sequence[Inline], paragraph: DocxParagraph) -> None:
        assert paragraph.numbering is None, paragraph
        assert paragraph.style_id is None, paragraph
        self.paragraph(inlines, paragraph)

    def list_block(
        self, block: ListBlock, paragraphs: Iterator[DocxParagraph], level: int = 0
    ) -> None:
        """Items are paragraphs in pre-order: an item, then its sublists one level deeper."""
        index = len(self.lists.ordered)
        self.lists.ordered[index] = block.ordered
        self.lists.items[index] = []
        for item in block.items:
            paragraph = next(paragraphs)
            numbering = paragraph.numbering
            assert numbering is not None, f"list item {paragraph.text!r} is not numbered"
            assert numbering.level == level
            assert numbering.is_bullet == (not block.ordered)
            assert self.lists.num_ids.setdefault(index, numbering.num_id) == numbering.num_id
            self.lists.items[index].append(paragraph)
            self.paragraph(item.inlines, paragraph)
            for sublist in item.sublists:
                self.list_block(sublist, paragraphs, level + 1)

    def cell_content(
        self, blocks: Sequence[Paragraph | ListBlock], paragraphs: Sequence[DocxParagraph]
    ) -> None:
        if not blocks:
            assert len(paragraphs) == 1, paragraphs
            assert paragraphs[0].is_empty
            assert paragraphs[0].style_id is None
            return
        remaining = iter(paragraphs)
        for block in blocks:
            if isinstance(block, Paragraph):
                self.plain(block.inlines, next(remaining))
            else:
                self.list_block(block, remaining)
        assert next(remaining, None) is None, "the cell holds more paragraphs than its tree"

    def table(self, block: Table, table: DocxTable) -> None:
        grid = block.grid()
        layout = table_layout(table)
        assert table.grid_columns == grid.n_cols
        assert len(table.rows) == grid.n_rows
        assert table.bordered
        assert [(c.row, c.col, c.rowspan, c.colspan) for c in layout.cells] == [
            (placed.row, placed.col, placed.cell.rowspan, placed.cell.colspan)
            for placed in grid.cells
        ]
        for placed, cell in zip(grid.cells, layout.cells, strict=True):
            self.cell_content(cell_blocks(placed.cell), cell.paragraphs)
        for continuation in layout.continuations:
            assert len(continuation.paragraphs) == 1
            assert continuation.paragraphs[0].is_empty, "a continuation cell holds content"
        for row_index, row in enumerate(table.rows):
            covering = [
                placed.cell.is_header
                for placed in grid.cells
                if placed.row <= row_index < placed.row + placed.cell.rowspan
            ]
            assert row.is_header == all(covering), f"row {row_index} header flag"

    def body(self) -> None:
        """Body blocks in order. Two adjacent tables are kept apart by one empty
        paragraph, without which word processors show them as a single table."""
        blocks = iter(self.package.body)
        paragraphs = _paragraphs_of(blocks)
        previous_table = False
        for block in self.tree.blocks:
            if isinstance(block, Table) and previous_table:
                separator = next(paragraphs)
                assert separator.is_empty, separator
                assert separator.style_id is None, separator
            previous_table = isinstance(block, Table)
            if isinstance(block, Heading):
                paragraph = next(paragraphs)
                assert paragraph.numbering is None
                assert paragraph.style_id == _heading_style(
                    block, title_style=self.tree.render.title_style
                )
                self.paragraph(block.inlines, paragraph)
            elif isinstance(block, Paragraph):
                self.plain(block.inlines, next(paragraphs))
            elif isinstance(block, ListBlock):
                self.list_block(block, paragraphs)
            else:
                table = next(blocks)
                assert isinstance(table, DocxTable), table
                self.table(block, table)
        assert next(blocks, None) is None, "the body holds more blocks than the tree"

    def numbering(self) -> None:
        num_ids = list(self.lists.num_ids.values())
        assert len(set(num_ids)) == len(num_ids), "two lists share one numbering instance"
        for scope in ("num", "abstract"):
            labels = {
                id(paragraph): label for paragraph, label in list_labels(self.package, scope=scope)
            }
            for index, items in self.lists.items.items():
                shown = [labels[id(paragraph)] for paragraph in items]
                if self.lists.ordered[index]:
                    assert shown == [f"{n}." for n in range(1, len(items) + 1)], (scope, shown)
                else:
                    assert all(label and not any(c.isalnum() for c in label) for label in shown)

    def footnotes(self) -> None:
        if not self.tree.footnotes:
            assert self.package.footnotes == ()
            return
        kinds = sorted(note.kind for note in self.package.footnotes if note.kind != "normal")
        assert kinds == ["continuationSeparator", "separator"]
        assert sorted(self.package.footnote_settings) == sorted(
            note.id for note in self.package.footnotes if note.kind != "normal"
        )
        normal = self.package.normal_footnotes
        assert sorted(normal) == sorted(self.footnote_ids.values())
        for footnote in self.tree.footnotes:
            note = normal[self.footnote_ids[footnote.id]]
            assert len(note.paragraphs) == len(footnote.blocks)
            for index, (block, paragraph) in enumerate(
                zip(footnote.blocks, note.paragraphs, strict=True)
            ):
                runs = paragraph.runs
                if index == 0:
                    assert runs, "the footnote does not start with its mark"
                    assert runs[0].footnote_mark, "the footnote does not start with its mark"
                    assert len(runs) > 1, "the mark is not followed by its space"
                    assert runs[1].mark_space, "the mark is not followed by its space"
                    runs = runs[2:]
                assert not any(run.footnote_mark or run.mark_space for run in runs)
                assert paragraph.numbering is None
                assert "".join(run.text for run in runs) == inline_text(block.inlines)
                assert _comparable(runs) == _comparable(_expected(block.inlines, {}))

    def regions(self) -> None:
        counts: dict[str, int] = {}
        for kind, slots in (("header", self.package.headers), ("footer", self.package.footers)):
            regions = [region for region in self.tree.regions if region.kind == kind]
            counts[kind] = len(regions)
            assert set(slots) == set(SLOTS[: len(regions)]), (kind, sorted(slots))
            for slot, region in zip(SLOTS, regions, strict=False):
                paragraphs = slots[slot]
                assert len(paragraphs) == len(region.blocks), (kind, slot)
                for block, paragraph in zip(region.blocks, paragraphs, strict=True):
                    assert paragraph.numbering is None
                    self.paragraph(block.inlines, paragraph)
        assert self.package.title_page == any(count >= 2 for count in counts.values())
        assert self.package.even_and_odd_headers == any(count >= 3 for count in counts.values())


def assert_matches_tree(tree: DocTree, package: DocxPackage) -> None:
    """The package shows exactly the tree: every text once, in order, with its structure."""
    comparison = _Comparison(tree, package)
    comparison.body()
    comparison.numbering()
    comparison.footnotes()
    comparison.regions()
