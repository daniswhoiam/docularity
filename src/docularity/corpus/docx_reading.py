"""Reading what a DOCX shows: an independent reader for the fidelity check.

The fidelity check (:mod:`docularity.corpus.fidelity`) reads every document a
producer that is not ours to control writes, and refuses it unless it shows
exactly its tree's content. This is its reader. It shares no code with either
producer, nor with the reader the tests use for the python-docx producer
(``tests/support/docx_text.py``), so that each can be a second opinion on the
other. It is written from ECMA-376, *Office Open XML File Formats*, 5th
edition (2021), Part 1, *Fundamentals and Markup Language Reference*:

* §11.3: the parts of a WordprocessingML package and the relationships that
  reach them (main document, styles, numbering, footnotes, endnotes, header,
  footer, settings, comments, glossary);
* §17.2 and §17.3: the body, paragraphs ``w:p``, runs ``w:r`` and their
  content (``w:t`` and every other run content element), hyperlinks;
* §17.3.2: run properties, in particular the toggles that hide or re-case text
  (``w:vanish``, ``w:specVanish``, ``w:webHidden``, ``w:caps``,
  ``w:smallCaps``) and ``w:b`` and ``w:i``; §17.7.3 for toggle values;
* §17.4: tables, ``w:gridSpan`` and ``w:vMerge``, header rows
  ``w:tblHeader``, and the row properties that hide or skip grid columns;
* §17.7: styles, their inheritance (``w:basedOn``) and the document defaults;
* §17.9: numbering, ``w:num`` with ``w:lvlOverride`` (``w:startOverride`` and
  a whole ``w:lvl``) over ``w:abstractNum``;
* §17.10 and §17.11: headers, footers, the section's ``w:headerReference`` and
  ``w:footerReference``, ``w:titlePg`` and ``w:evenAndOddHeaders``, footnotes
  with ``w:footnoteReference``, ``w:footnoteRef`` and the separators;
* §17.16 and §17.13: fields and revisions, which are refused.

It is **tolerant of formatting and strict about content.** Properties that only
change how text looks (fonts, sizes, spacing, indentation, alignment, borders,
shading, tab stops) are ignored. Anything that could show text the reader does
not report, or hide text it reports, is a :class:`DocxReadError`: hidden or
re-cased text, fields, symbols, breaks and tabs, drawings and text boxes,
content controls, tracked changes, comments, endnotes with content, a second
section, rows that skip grid columns, nested tables, and any relationship from
the document whose part could carry text.
"""

from __future__ import annotations

import io
import posixpath
import zipfile
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Final, Literal
from xml.etree import ElementTree

W: Final = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_R: Final = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_PACKAGE_RELATIONSHIPS: Final = "{http://schemas.openxmlformats.org/package/2006/relationships}"
_XML_SPACE: Final = "{http://www.w3.org/XML/1998/namespace}space"

_OFFICE: Final = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
_MAIN_DOCUMENT: Final = _OFFICE + "officeDocument"
_HYPERLINK: Final = _OFFICE + "hyperlink"
_HEADER: Final = _OFFICE + "header"
_FOOTER: Final = _OFFICE + "footer"
_FOOTNOTES: Final = _OFFICE + "footnotes"
_ENDNOTES: Final = _OFFICE + "endnotes"
_NUMBERING: Final = _OFFICE + "numbering"
_STYLES: Final = _OFFICE + "styles"
_SETTINGS: Final = _OFFICE + "settings"

#: Relationships of the main document whose parts carry no text a reader shows,
#: besides the story parts read here. Anything else (comments, glossary, images,
#: embedded objects, alternative format chunks, ...) is refused.
_PLAIN_RELATIONSHIPS: Final = frozenset(
    {
        _STYLES,
        _SETTINGS,
        _NUMBERING,
        _OFFICE + "fontTable",
        _OFFICE + "theme",
        _OFFICE + "webSettings",
        _OFFICE + "customXml",
        "http://schemas.microsoft.com/office/2007/relationships/stylesWithEffects",
    }
)
_STORY_RELATIONSHIPS: Final = frozenset({_HYPERLINK, _HEADER, _FOOTER, _FOOTNOTES, _ENDNOTES})

#: Run properties under which ``w:t`` is not what a reader sees (§17.3.2).
HIDING_OR_RECASING: Final = ("vanish", "specVanish", "webHidden", "caps", "smallCaps")

#: Elements a paragraph may hold besides runs and hyperlinks that show nothing.
_INVISIBLE_MARKERS: Final = frozenset(
    {"bookmarkStart", "bookmarkEnd", "proofErr", "permStart", "permEnd"}
)
#: Run content the reader understands. Everything else a run may hold (breaks,
#: tabs, symbols, fields, drawings, deleted text, other references) is refused.
_RUN_CONTENT: Final = frozenset(
    {"t", "footnoteReference", "footnoteRef", "separator", "continuationSeparator"}
)
#: Run content that is shown nowhere and changes nothing.
_RUN_INVISIBLE: Final = frozenset({"lastRenderedPageBreak"})
#: Paragraph and run properties that record revisions or start a section.
_REFUSED_PARAGRAPH_PROPERTIES: Final = frozenset({"sectPr", "pPrChange"})
_REFUSED_RUN_PROPERTIES: Final = frozenset({"rPrChange", "del", "ins", "moveFrom", "moveTo"})
#: Row properties that hide a row or leave grid columns out of it (§17.4.79, §17.4.13-15).
_REFUSED_ROW_PROPERTIES: Final = frozenset(
    {"hidden", "gridBefore", "gridAfter", "ins", "del", "trPrChange"}
)
_REFUSED_CELL_PROPERTIES: Final = frozenset(
    {"hMerge", "cellIns", "cellDel", "cellMerge", "tcPrChange"}
)

SLOTS: Final = ("default", "first", "even")


class DocxReadError(ValueError):
    """The package holds something the reader does not accept, or is not a package."""


# ---------------------------------------------------------------------------
# What a document shows
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Run:
    """One run's visible content: its text, or one reference or mark."""

    text: str
    bold: bool = False
    italic: bool = False
    href: str | None = None
    footnote: int | None = None
    """The id of the footnote a ``w:footnoteReference`` here points at."""
    mark: bool = False
    """The run is a footnote's automatic mark (``w:footnoteRef``)."""
    separator: bool = False
    """The run is a footnote separator (``w:separator``, ``w:continuationSeparator``)."""


@dataclass(frozen=True, slots=True)
class Level:
    """The numbering a paragraph shows, resolved through ``w:num`` and ``w:abstractNum``."""

    num_id: int
    abstract_id: int
    level: int
    number_format: str
    level_text: str
    start: int
    start_override: int | None

    @property
    def visible(self) -> bool:
        """Whether the paragraph shows a label at all (§17.9.17: ``none`` shows nothing)."""
        return not (self.number_format == "none" and not self.level_text)


@dataclass(frozen=True, slots=True)
class Para:
    style_id: str | None
    """The paragraph style (``w:pStyle``), or None for the document's default."""
    style_names: tuple[str, ...]
    """Names of the paragraph's style and of every style it is based on, nearest first."""
    runs: tuple[Run, ...]
    numbering: Level | None

    @property
    def text(self) -> str:
        return "".join(run.text for run in self.runs)

    @property
    def blank(self) -> bool:
        """Shows nothing: no text, no reference or mark, and no numbering label."""
        return (
            not self.text
            and all(run.footnote is None and not run.mark for run in self.runs)
            and (self.numbering is None or not self.numbering.visible)
        )


@dataclass(frozen=True, slots=True)
class Cell:
    grid_span: int
    v_merge: Literal["restart", "continue"] | None
    paragraphs: tuple[Para, ...]


@dataclass(frozen=True, slots=True)
class Row:
    cells: tuple[Cell, ...]
    header: bool
    """The row repeats as a header row (``w:tblHeader``)."""


@dataclass(frozen=True, slots=True)
class Tbl:
    grid_columns: int
    rows: tuple[Row, ...]


type Block = Para | Tbl


@dataclass(frozen=True, slots=True)
class Note:
    id: int
    kind: str
    """``normal``, ``separator`` or ``continuationSeparator``."""
    paragraphs: tuple[Para, ...]


@dataclass(frozen=True, slots=True)
class DocxContent:
    body: tuple[Block, ...]
    footnotes: tuple[Note, ...]
    headers: Mapping[str, tuple[Para, ...]]
    """The paragraphs of every header slot the section names (``default``, ``first``, ``even``)."""
    footers: Mapping[str, tuple[Para, ...]]
    title_page: bool
    """The section turns the first page's own header and footer on (``w:titlePg``)."""
    even_and_odd: bool
    """The settings turn the even pages' own header and footer on (``w:evenAndOddHeaders``)."""


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _on(properties: ElementTree.Element | None, name: str) -> bool:
    """Whether a toggle property is on (§17.7.3: absent ``w:val`` means on)."""
    if properties is None:
        return False
    toggle = properties.find(f"{W}{name}")
    return toggle is not None and toggle.get(f"{W}val", "true") not in {"0", "false", "off"}


def _number(element: ElementTree.Element | None, default: int) -> int:
    if element is None:
        return default
    value = element.get(f"{W}val")
    if value is None:
        return default
    try:
        return int(value)
    except ValueError:
        raise DocxReadError(
            f"{_local(element.tag)} has the value {value!r}, not a number"
        ) from None


@dataclass(frozen=True, slots=True)
class _Relationship:
    type: str
    target: str
    external: bool


@dataclass(frozen=True, slots=True)
class _Style:
    type: str
    name: str
    based_on: str | None
    element: ElementTree.Element


@dataclass(frozen=True, slots=True)
class _LevelDefinition:
    number_format: str
    level_text: str
    start: int


class _Reader:
    def __init__(self, data: bytes) -> None:
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                names = [info.filename for info in archive.infolist()]
                if len(set(names)) != len(names):
                    raise DocxReadError("the package has duplicate entry names")
                self.parts = {name: archive.read(name) for name in names}
        except (zipfile.BadZipFile, OSError) as exc:
            raise DocxReadError(f"not a ZIP package: {exc}") from None
        main = [rel for rel in self.relationships("").values() if rel.type == _MAIN_DOCUMENT]
        if len(main) != 1:
            raise DocxReadError(f"the package names {len(main)} main documents, not one")
        self.document = main[0].target
        self.document_rels = self.relationships(self.document)
        for rel in self.document_rels.values():
            if rel.type not in _PLAIN_RELATIONSHIPS | _STORY_RELATIONSHIPS:
                raise DocxReadError(f"the document relates to a part of type {rel.type}")
            if rel.type == _HYPERLINK and not rel.external:
                raise DocxReadError("a hyperlink relationship points into the package")
        self.styles = self.read_styles()
        self.default_paragraph_style = next(
            (
                style_id
                for style_id, style in self.styles.items()
                if style.type == "paragraph" and style.element.get(f"{W}default") in {"1", "true"}
            ),
            None,
        )
        self.levels, self.nums = self.read_numbering()
        self.checked_styles: set[str] = set()

    # -- package ------------------------------------------------------------

    def xml(self, name: str) -> ElementTree.Element:
        data = self.parts.get(name)
        if data is None:
            raise DocxReadError(f"the package has no part {name!r}")
        try:
            return ElementTree.fromstring(data)
        except ElementTree.ParseError as exc:
            raise DocxReadError(f"{name} is not well-formed XML: {exc}") from None

    def relationships(self, part: str) -> dict[str, _Relationship]:
        directory, base = posixpath.split(part)
        name = posixpath.join(directory, "_rels", f"{base}.rels")
        if name not in self.parts:
            return {}
        found: dict[str, _Relationship] = {}
        for element in self.xml(name).iter(f"{_PACKAGE_RELATIONSHIPS}Relationship"):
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

    def related(self, rel_type: str) -> list[_Relationship]:
        return [rel for rel in self.document_rels.values() if rel.type == rel_type]

    def story_relationships(self, part: str) -> dict[str, _Relationship]:
        """A header, footer or notes part may relate to external hyperlinks only."""
        found = self.relationships(part)
        for rel in found.values():
            if rel.type != _HYPERLINK or not rel.external:
                raise DocxReadError(f"{part} relates to a part of type {rel.type}")
        return found

    # -- styles and numbering -------------------------------------------------

    def read_styles(self) -> dict[str, _Style]:
        rels = self.related(_STYLES)
        if len(rels) != 1:
            raise DocxReadError(f"the document has {len(rels)} styles parts, not one")
        root = self.xml(rels[0].target)
        defaults = root.find(f"{W}docDefaults/{W}rPrDefault/{W}rPr")
        for toggle in HIDING_OR_RECASING:
            if _on(defaults, toggle):
                raise DocxReadError(f"the document defaults turn on {toggle}")
        styles: dict[str, _Style] = {}
        for element in root.findall(f"{W}style"):
            name = element.find(f"{W}name")
            based_on = element.find(f"{W}basedOn")
            styles[element.get(f"{W}styleId", "")] = _Style(
                type=element.get(f"{W}type", "paragraph"),
                name="" if name is None else name.get(f"{W}val", ""),
                based_on=None if based_on is None else based_on.get(f"{W}val"),
                element=element,
            )
        return styles

    def chain(self, style_id: str) -> list[_Style]:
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

    def check_style(self, style_id: str) -> None:
        """No style a paragraph or run uses, nor one it is based on, hides or re-cases text."""
        if style_id in self.checked_styles:
            return
        for style in self.chain(style_id):
            for toggle in HIDING_OR_RECASING:
                if _on(style.element.find(f"{W}rPr"), toggle):
                    raise DocxReadError(f"style {style_id!r} turns on {toggle}")
        self.checked_styles.add(style_id)

    @staticmethod
    def level_definition(element: ElementTree.Element) -> _LevelDefinition:
        number_format = element.find(f"{W}numFmt")
        text = element.find(f"{W}lvlText")
        return _LevelDefinition(
            number_format="decimal" if number_format is None else number_format.get(f"{W}val", ""),
            level_text="" if text is None else text.get(f"{W}val", ""),
            start=_number(element.find(f"{W}start"), 0),
        )

    def read_numbering(
        self,
    ) -> tuple[
        dict[int, dict[int, _LevelDefinition]],
        dict[int, tuple[int, dict[int, _LevelDefinition], dict[int, int]]],
    ]:
        """Abstract definitions by id, and every ``w:num`` as (abstract id, level
        overrides, start overrides)."""
        rels = self.related(_NUMBERING)
        if not rels:
            return {}, {}
        if len(rels) > 1:
            raise DocxReadError("the document has more than one numbering part")
        root = self.xml(rels[0].target)
        abstracts: dict[int, dict[int, _LevelDefinition]] = {}
        for abstract in root.findall(f"{W}abstractNum"):
            if abstract.find(f"{W}numStyleLink") is not None:
                raise DocxReadError("numbering through a numbering style is not read")
            abstracts[_number_attribute(abstract, "abstractNumId")] = {
                _number_attribute(level, "ilvl"): self.level_definition(level)
                for level in abstract.findall(f"{W}lvl")
            }
        nums: dict[int, tuple[int, dict[int, _LevelDefinition], dict[int, int]]] = {}
        for num in root.findall(f"{W}num"):
            abstract_id = num.find(f"{W}abstractNumId")
            if abstract_id is None:
                raise DocxReadError("a w:num without w:abstractNumId")
            levels: dict[int, _LevelDefinition] = {}
            starts: dict[int, int] = {}
            for override in num.findall(f"{W}lvlOverride"):
                index = _number_attribute(override, "ilvl")
                level = override.find(f"{W}lvl")
                if level is not None:
                    levels[index] = self.level_definition(level)
                start = override.find(f"{W}startOverride")
                if start is not None:
                    starts[index] = _number(start, 0)
            nums[_number_attribute(num, "numId")] = (_number(abstract_id, -1), levels, starts)
        return abstracts, nums

    def level(self, num_id: int, index: int) -> Level | None:
        """The numbering of ``num_id`` at ``index``; numId 0 means no numbering (§17.9.18)."""
        if num_id == 0:
            return None
        found = self.nums.get(num_id)
        if found is None:
            raise DocxReadError(f"a paragraph refers to undefined numbering {num_id}")
        abstract_id, overrides, starts = found
        definition = overrides.get(index) or self.levels.get(abstract_id, {}).get(index)
        if definition is None:
            raise DocxReadError(f"numbering {num_id} defines no level {index}")
        return Level(
            num_id=num_id,
            abstract_id=abstract_id,
            level=index,
            number_format=definition.number_format,
            level_text=definition.level_text,
            start=definition.start,
            start_override=starts.get(index),
        )

    def numbering(
        self, properties: ElementTree.Element | None, style_id: str | None
    ) -> Level | None:
        """Direct numbering first, then the nearest style in the chain that numbers (§17.9.23)."""
        direct = None if properties is None else properties.find(f"{W}numPr")
        if direct is not None and direct.find(f"{W}numId") is not None:
            return self.level(
                _number(direct.find(f"{W}numId"), 0), _number(direct.find(f"{W}ilvl"), 0)
            )
        if style_id is None:
            return None
        for style in self.chain(style_id):
            inherited = style.element.find(f"{W}pPr/{W}numPr")
            if inherited is not None and inherited.find(f"{W}numId") is not None:
                return self.level(
                    _number(inherited.find(f"{W}numId"), 0),
                    _number(inherited.find(f"{W}ilvl"), 0),
                )
        return None

    # -- stories ----------------------------------------------------------------

    def paragraph(self, element: ElementTree.Element, rels: Mapping[str, _Relationship]) -> Para:
        properties = element.find(f"{W}pPr")
        if properties is not None:
            for child in properties:
                if _local(child.tag) in _REFUSED_PARAGRAPH_PROPERTIES:
                    raise DocxReadError(f"a paragraph property {_local(child.tag)}")
        style = None if properties is None else properties.find(f"{W}pStyle")
        style_id = None if style is None else style.get(f"{W}val")
        effective = style_id if style_id is not None else self.default_paragraph_style
        names: tuple[str, ...] = ()
        if effective is not None:
            self.check_style(effective)
            names = tuple(style.name for style in self.chain(effective))
        runs: list[Run] = []
        for child in element:
            tag = _local(child.tag)
            if tag == "pPr" or tag in _INVISIBLE_MARKERS:
                continue
            if tag == "r":
                runs.append(self.run(child, None))
            elif tag == "hyperlink":
                runs.extend(self.hyperlink(child, rels))
            else:
                raise DocxReadError(f"a paragraph holds {tag}")
        return Para(
            style_id=style_id,
            style_names=names,
            runs=tuple(runs),
            numbering=self.numbering(properties, style_id),
        )

    def hyperlink(
        self, element: ElementTree.Element, rels: Mapping[str, _Relationship]
    ) -> list[Run]:
        if element.get(f"{W}anchor") is not None:
            raise DocxReadError("a hyperlink to a place inside the document")
        rel = rels.get(element.get(f"{_R}id", ""))
        if rel is None or rel.type != _HYPERLINK or not rel.external:
            raise DocxReadError("a hyperlink without an external hyperlink relationship")
        runs: list[Run] = []
        for child in element:
            tag = _local(child.tag)
            if tag in _INVISIBLE_MARKERS:
                continue
            if tag != "r":
                raise DocxReadError(f"a hyperlink holds {tag}")
            runs.append(self.run(child, rel.target))
        return runs

    def run(self, element: ElementTree.Element, href: str | None) -> Run:
        properties = element.find(f"{W}rPr")
        if properties is not None:
            for child in properties:
                if _local(child.tag) in _REFUSED_RUN_PROPERTIES:
                    raise DocxReadError(f"a run property {_local(child.tag)}")
            for toggle in HIDING_OR_RECASING:
                if _on(properties, toggle):
                    raise DocxReadError(f"a run turns on {toggle}")
            style = properties.find(f"{W}rStyle")
            if style is not None and style.get(f"{W}val") is not None:
                self.check_style(style.get(f"{W}val", ""))
        texts: list[str] = []
        footnote: int | None = None
        mark = separator = False
        content = [
            child
            for child in element
            if _local(child.tag) != "rPr" and _local(child.tag) not in _RUN_INVISIBLE
        ]
        for child in content:
            tag = _local(child.tag)
            if tag not in _RUN_CONTENT:
                raise DocxReadError(f"a run holds {tag}")
            if tag == "t":
                value = child.text or ""
                if child.get(_XML_SPACE) != "preserve" and value != value.strip():
                    # Without xml:space="preserve" a consumer may drop these spaces.
                    raise DocxReadError("text with leading or trailing spaces that may be dropped")
                texts.append(value)
            elif tag == "footnoteReference":
                if child.get(f"{W}customMarkFollows") not in {None, "0", "false", "off"}:
                    raise DocxReadError("a footnote reference with a custom mark")
                footnote = _number_attribute(child, "id")
            elif tag == "footnoteRef":
                mark = True
            else:
                separator = True
        if (footnote is not None or mark or separator) and len(content) != 1:
            raise DocxReadError("a footnote reference, mark or separator shares its run")
        return Run(
            text="".join(texts),
            bold=_on(properties, "b"),
            italic=_on(properties, "i"),
            href=href,
            footnote=footnote,
            mark=mark,
            separator=separator,
        )

    def paragraphs(
        self, children: Iterable[ElementTree.Element], rels: Mapping[str, _Relationship]
    ) -> tuple[Para, ...]:
        """A story of paragraphs only: a cell, a note, a header or a footer."""
        found: list[Para] = []
        for child in children:
            tag = _local(child.tag)
            if tag in _INVISIBLE_MARKERS:
                continue
            if tag != "p":
                raise DocxReadError(f"{tag} where only paragraphs are read")
            found.append(self.paragraph(child, rels))
        return tuple(found)

    def table(self, element: ElementTree.Element, rels: Mapping[str, _Relationship]) -> Tbl:
        grid = element.find(f"{W}tblGrid")
        if grid is None:
            raise DocxReadError("a table without w:tblGrid")
        rows: list[Row] = []
        for child in element:
            tag = _local(child.tag)
            if tag in {"tblPr", "tblGrid"} or tag in _INVISIBLE_MARKERS:
                continue
            if tag != "tr":
                raise DocxReadError(f"a table holds {tag}")
            rows.append(self.row(child, rels))
        return Tbl(grid_columns=len(grid.findall(f"{W}gridCol")), rows=tuple(rows))

    def row(self, element: ElementTree.Element, rels: Mapping[str, _Relationship]) -> Row:
        properties = element.find(f"{W}trPr")
        if properties is not None:
            for child in properties:
                tag = _local(child.tag)
                if tag in _REFUSED_ROW_PROPERTIES and (
                    tag not in {"gridBefore", "gridAfter"} or _number(child, 0) != 0
                ):
                    raise DocxReadError(f"a row property {tag}")
        cells: list[Cell] = []
        for child in element:
            tag = _local(child.tag)
            if tag in {"trPr", "tblPrEx"} or tag in _INVISIBLE_MARKERS:
                continue
            if tag != "tc":
                raise DocxReadError(f"a row holds {tag}")
            cells.append(self.cell(child, rels))
        return Row(cells=tuple(cells), header=_on(properties, "tblHeader"))

    def cell(self, element: ElementTree.Element, rels: Mapping[str, _Relationship]) -> Cell:
        properties = element.find(f"{W}tcPr")
        span = 1
        merge: Literal["restart", "continue"] | None = None
        if properties is not None:
            for child in properties:
                if _local(child.tag) in _REFUSED_CELL_PROPERTIES:
                    raise DocxReadError(f"a cell property {_local(child.tag)}")
            span = _number(properties.find(f"{W}gridSpan"), 1)
            vertical = properties.find(f"{W}vMerge")
            if vertical is not None:
                value = vertical.get(f"{W}val", "continue")
                if value not in {"restart", "continue"}:
                    raise DocxReadError(f"a vertical merge {value!r}")
                merge = "restart" if value == "restart" else "continue"
        if span < 1:
            raise DocxReadError(f"a cell spans {span} grid columns")
        content = [child for child in element if _local(child.tag) != "tcPr"]
        paragraphs = self.paragraphs(content, rels)
        if not paragraphs:
            raise DocxReadError("a table cell without a paragraph")
        return Cell(grid_span=span, v_merge=merge, paragraphs=paragraphs)

    def body(self) -> tuple[tuple[Block, ...], ElementTree.Element]:
        body = self.xml(self.document).find(f"{W}body")
        if body is None:
            raise DocxReadError("the document has no body")
        children = [child for child in body if _local(child.tag) not in _INVISIBLE_MARKERS]
        if not children or _local(children[-1].tag) != "sectPr":
            raise DocxReadError("the body does not end with its section properties")
        blocks: list[Block] = []
        for child in children[:-1]:
            tag = _local(child.tag)
            if tag == "p":
                blocks.append(self.paragraph(child, self.document_rels))
            elif tag == "tbl":
                blocks.append(self.table(child, self.document_rels))
            else:
                raise DocxReadError(f"the body holds {tag}")
        return tuple(blocks), children[-1]

    def regions(
        self, section: ElementTree.Element, kind: Literal["header", "footer"]
    ) -> dict[str, tuple[Para, ...]]:
        slots: dict[str, tuple[Para, ...]] = {}
        rel_type, root_tag = (_HEADER, "hdr") if kind == "header" else (_FOOTER, "ftr")
        for reference in section.findall(f"{W}{kind}Reference"):
            slot = reference.get(f"{W}type", "")
            if slot not in SLOTS or slot in slots:
                raise DocxReadError(f"the {kind} slot {slot!r} is unknown or named twice")
            rel = self.document_rels.get(reference.get(f"{_R}id", ""))
            if rel is None or rel.type != rel_type or rel.external:
                raise DocxReadError(f"the {slot} {kind} reference does not resolve")
            root = self.xml(rel.target)
            if _local(root.tag) != root_tag:
                raise DocxReadError(f"{rel.target} is not a {kind} part")
            slots[slot] = self.paragraphs(root, self.story_relationships(rel.target))
        return slots

    def notes(self, rel_type: str, tag: str) -> tuple[Note, ...]:
        rels = self.related(rel_type)
        if not rels:
            return ()
        if len(rels) > 1:
            raise DocxReadError(f"the document has more than one {tag}s part")
        part = rels[0].target
        part_rels = self.story_relationships(part)
        notes: list[Note] = []
        for element in self.xml(part):
            if _local(element.tag) != tag:
                raise DocxReadError(f"the {tag}s part holds {_local(element.tag)}")
            notes.append(
                Note(
                    id=_number_attribute(element, "id"),
                    kind=element.get(f"{W}type", "normal"),
                    paragraphs=self.paragraphs(element, part_rels),
                )
            )
        if len({note.id for note in notes}) != len(notes):
            raise DocxReadError(f"two {tag}s share an id")
        return tuple(notes)

    def read(self) -> DocxContent:
        body, section = self.body()
        for child in section:
            if _local(child.tag) == "sectPrChange":
                raise DocxReadError("a tracked change of the section")
        endnotes = self.notes(_ENDNOTES, "endnote")
        if any(note.kind == "normal" for note in endnotes):
            raise DocxReadError("the document has endnotes")
        settings = self.related(_SETTINGS)
        even_and_odd = len(settings) == 1 and _on(self.xml(settings[0].target), "evenAndOddHeaders")
        return DocxContent(
            body=body,
            footnotes=self.notes(_FOOTNOTES, "footnote"),
            headers=self.regions(section, "header"),
            footers=self.regions(section, "footer"),
            title_page=_on(section, "titlePg"),
            even_and_odd=even_and_odd,
        )


def _number_attribute(element: ElementTree.Element, name: str) -> int:
    value = element.get(f"{W}{name}")
    try:
        return int(value or "")
    except ValueError:
        raise DocxReadError(f"{_local(element.tag)} has {name}={value!r}, not a number") from None


def read_docx(data: bytes) -> DocxContent:
    """What the DOCX ``data`` shows, or :class:`DocxReadError`."""
    return _Reader(data).read()
