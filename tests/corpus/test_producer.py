"""Tests for the python-docx producer: fidelity, structure, metadata, determinism.

The DOCX is read back with an independent reader (``read_docx`` below, built
on ``xml.etree``), not with the producer's own code, so a bug in the producer
cannot hide itself.
"""

from __future__ import annotations

import io
import os
import subprocess
import sys
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Final
from xml.etree import ElementTree

import docx
import pytest
from docx.document import Document as DocxDocument
from docx.enum.style import WD_STYLE_TYPE
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from docularity.canonical import sha256_bytes
from docularity.corpus.build import em, fn_ref, heading, link, para, strong
from docularity.corpus.categories.prose import build_prose
from docularity.corpus.producers import (
    REGISTERED_PRODUCERS,
    PythonDocxProducer,
    UnsupportedNodeError,
    get_producer,
)
from docularity.corpus.producers.python_docx import RENDERER_REVISION
from docularity.corpus.tree import (
    DocTree,
    Emphasis,
    Footnote,
    Heading,
    Inline,
    Link,
    ListBlock,
    ListItem,
    Paragraph,
    Region,
    RenderHints,
    Strong,
    Table,
    TableCell,
    TableRow,
    Text,
    inline_text,
)
from docularity.corpus.zipdet import FIXED_DATE_TIME
from docularity.rng import Rng

W: Final = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
R: Final = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
XML_SPACE: Final = "{http://www.w3.org/XML/1998/namespace}space"
HYPERLINK_TYPE: Final = (
    "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink"
)
NBSP: Final = "\u00a0"
NNBSP: Final = "\u202f"

PRODUCER = PythonDocxProducer()


# --------------------------------------------------------------------------
# An independent DOCX reader
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class DocxRun:
    text: str
    bold: bool
    italic: bool
    href: str | None


@dataclass(frozen=True)
class DocxParagraph:
    style_id: str | None
    text: str
    """Visible text: every ``w:t`` in document order, hyperlink runs included."""
    runs: tuple[DocxRun, ...]


#: Run properties under which ``w:t`` text is not what a reader sees: hidden
#: text, or text displayed in another case.
HIDING_OR_RECASING: Final = ("vanish", "specVanish", "webHidden", "caps", "smallCaps")


def _is_on(run_properties: ElementTree.Element | None, name: str) -> bool:
    if run_properties is None:
        return False
    toggle = run_properties.find(f"{W}{name}")
    return toggle is not None and toggle.get(f"{W}val") not in {"0", "false", "off"}


def _read_run(run: ElementTree.Element, href: str | None) -> DocxRun:
    for child in run:
        assert child.tag in {f"{W}rPr", f"{W}t"}, f"unexpected run content {child.tag}"
    texts = run.findall(f"{W}t")
    for text in texts:
        assert text.get(XML_SPACE) == "preserve"
    properties = run.find(f"{W}rPr")
    for name in HIDING_OR_RECASING:
        assert not _is_on(properties, name), f"run property {name} changes the visible text"
    return DocxRun(
        text="".join(text.text or "" for text in texts),
        bold=_is_on(properties, "b"),
        italic=_is_on(properties, "i"),
        href=href,
    )


def read_docx(data: bytes) -> list[DocxParagraph]:
    """The body of a DOCX as paragraphs with style, visible text and runs."""
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        document = ElementTree.fromstring(archive.read("word/document.xml"))
        relationships = ElementTree.fromstring(archive.read("word/_rels/document.xml.rels"))
    hyperlink_targets: dict[str, str] = {}
    for relationship in relationships:
        if relationship.get("Type") == HYPERLINK_TYPE:
            assert relationship.get("TargetMode") == "External"
            hyperlink_targets[relationship.get("Id", "")] = relationship.get("Target", "")
    body = document.find(f"{W}body")
    assert body is not None
    paragraphs: list[DocxParagraph] = []
    for element in body:
        if element.tag == f"{W}sectPr":
            continue
        assert element.tag == f"{W}p", f"unexpected body element {element.tag}"
        runs: list[DocxRun] = []
        for item in element:
            if item.tag == f"{W}pPr":
                continue
            if item.tag == f"{W}r":
                runs.append(_read_run(item, None))
            else:
                assert item.tag == f"{W}hyperlink", f"unexpected paragraph content {item.tag}"
                target = hyperlink_targets[item.get(f"{R}id", "")]
                runs.extend(_read_run(run, target) for run in item)
        style = element.find(f"{W}pPr/{W}pStyle")
        paragraphs.append(
            DocxParagraph(
                style_id=None if style is None else style.get(f"{W}val"),
                text="".join(text.text or "" for text in element.iter(f"{W}t")),
                runs=tuple(runs),
            )
        )
    return paragraphs


def _merge(runs: list[DocxRun]) -> list[DocxRun]:
    """Join neighbouring runs with identical formatting: the comparable form."""
    merged: list[DocxRun] = []
    for run in runs:
        previous = merged[-1] if merged else None
        if previous and (previous.bold, previous.italic, previous.href) == (
            run.bold,
            run.italic,
            run.href,
        ):
            merged[-1] = DocxRun(previous.text + run.text, run.bold, run.italic, run.href)
        else:
            merged.append(run)
    return merged


def _expected_runs(
    inlines: tuple[Inline, ...],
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
            runs += _expected_runs(inline.inlines, bold=bold, italic=True, href=href)
        elif isinstance(inline, Strong):
            runs += _expected_runs(inline.inlines, bold=True, italic=italic, href=href)
        elif isinstance(inline, Link):
            runs += _expected_runs(inline.inlines, bold=bold, italic=italic, href=inline.href)
        else:
            raise AssertionError(f"unexpected inline {inline.type}")
    return runs


def _expected_style(block: Heading | Paragraph, *, title_style: bool) -> str | None:
    if isinstance(block, Paragraph):
        return None
    if title_style:
        return "Title" if block.level == 1 else f"Heading{block.level - 1}"
    return f"Heading{block.level}"


def assert_faithful(tree: DocTree, data: bytes) -> None:
    """The DOCX carries exactly the tree: text, formatting, links and styles."""
    paragraphs = read_docx(data)
    assert len(paragraphs) == len(tree.blocks)
    for block, paragraph in zip(tree.blocks, paragraphs, strict=True):
        assert isinstance(block, Heading | Paragraph)
        assert paragraph.text == inline_text(block.inlines)
        assert _merge(list(paragraph.runs)) == _merge(_expected_runs(block.inlines))
        assert paragraph.style_id == _expected_style(block, title_style=tree.render.title_style)


def tree_of(*blocks: Heading | Paragraph, title_style: bool = False) -> DocTree:
    return DocTree(schema_version="1", blocks=blocks, render=RenderHints(title_style=title_style))


# --------------------------------------------------------------------------
# Fidelity: hand-written edge cases
# --------------------------------------------------------------------------

EDGE_CASES: Final = {
    "whitespace": tree_of(
        para("  leading, trailing and   repeated spaces  "),
        para(f"{NBSP}no-break{NBSP}{NBSP}spaces{NNBSP}narrow{NBSP}"),
        para(" "),
    ),
    "formatting-edges": tree_of(
        para(
            strong("fett"), ", direkt am Komma; ", em(" mit Leerzeichen "), "und ", strong("Ende.")
        ),
        para(strong("ganz"), em("ohne"), strong("Lücke")),
        para(strong("fett ", em("und kursiv"), " zusammen"), " ", em(strong("umgekehrt"))),
    ),
    "links": tree_of(
        para(
            "Siehe ",
            link("https://example.org/a", "die Seite"),
            " und ",
            link("mailto:info@example.net", strong("schreib uns")),
            ", oder ",
            link("https://example.org/a", "noch einmal ", em("dieselbe"), " Seite"),
            link("http://example.com/b?x=1&y=2", "direkt daneben"),
            ".",
        ),
        para(em("Kursiv mit ", link("https://example.org/c", "Link"), " drin")),
    ),
    "unicode": tree_of(
        heading(1, "Grüße aus Lübeck – „Straße“ »Maß« “quote” ‘single’ it’s …"),
        para("👍\U0001f3fd 👩\u200d💻 🇩🇪 ☕\ufe0f 1\ufe0f\u20e3 e\u0301 Åström 中文 ٣"),
        para("*literal* _snake_case_ #42 A & B x < y C:\\Pfad\\Datei [sic] 100 % ~ `code`"),
    ),
    "headings": tree_of(
        heading(1, "Eins"),
        heading(2, "Zwei"),
        heading(3, "Drei"),
        heading(4, "Vier"),
        heading(5, "Fünf"),
        heading(6, "Sechs"),
        para("Text"),
    ),
    "title-style": tree_of(
        heading(1, "Titel"),
        heading(2, "Abschnitt"),
        heading(6, "Tief"),
        para("Text"),
        title_style=True,
    ),
}


@pytest.mark.parametrize("name", EDGE_CASES)
def test_edge_cases_render_faithfully(name: str) -> None:
    tree = EDGE_CASES[name]
    assert_faithful(tree, PRODUCER.render(tree))


def test_heading_styles_by_name() -> None:
    plain = docx.Document(io.BytesIO(PRODUCER.render(EDGE_CASES["headings"])))
    assert [p.style.name for p in plain.paragraphs if p.style is not None] == [
        "Heading 1",
        "Heading 2",
        "Heading 3",
        "Heading 4",
        "Heading 5",
        "Heading 6",
        "Normal",
    ]
    titled = docx.Document(io.BytesIO(PRODUCER.render(EDGE_CASES["title-style"])))
    assert [p.style.name for p in titled.paragraphs if p.style is not None] == [
        "Title",
        "Heading 1",
        "Heading 5",
        "Normal",
    ]


def _style_chain(styles: ElementTree.Element, style_id: str) -> list[ElementTree.Element]:
    by_id = {style.get(f"{W}styleId"): style for style in styles.iter(f"{W}style")}
    chain: list[ElementTree.Element] = []
    current: str | None = style_id
    while current is not None:
        style = by_id[current]
        assert style not in chain, f"style {current} is based on itself"
        chain.append(style)
        based_on = style.find(f"{W}basedOn")
        current = None if based_on is None else based_on.get(f"{W}val")
    return chain


def test_styles_in_use_neither_hide_nor_recase_text() -> None:
    """``w:t`` text is the visible text only if no applied style hides or re-cases it.

    The run-level check in ``read_docx`` cannot see style inheritance, so the
    styles every rendered paragraph and run uses (with their ``basedOn``
    ancestors and the document defaults) are checked here.
    """
    for name in ("headings", "title-style", "links"):
        with zipfile.ZipFile(io.BytesIO(PRODUCER.render(EDGE_CASES[name]))) as archive:
            styles = ElementTree.fromstring(archive.read("word/styles.xml"))
            document = ElementTree.fromstring(archive.read("word/document.xml"))
        used = {
            value
            for tag in ("pStyle", "rStyle")
            for element in document.iter(f"{W}{tag}")
            if (value := element.get(f"{W}val")) is not None
        }
        used |= {
            style.get(f"{W}styleId", "")
            for style in styles.iter(f"{W}style")
            if style.get(f"{W}default") == "1"
            and style.get(f"{W}type") in {"paragraph", "character"}
        }
        assert {"Normal"} <= used
        property_sets = [styles.find(f"{W}docDefaults/{W}rPrDefault/{W}rPr")]
        for style_id in sorted(used):
            property_sets += [style.find(f"{W}rPr") for style in _style_chain(styles, style_id)]
        for properties in property_sets:
            for toggle in HIDING_OR_RECASING:
                assert not _is_on(properties, toggle), (name, toggle)


def test_generated_documents_render_faithfully() -> None:
    for index in range(12):
        tree = build_prose(Rng.from_labels("docularity-corpus", 3, "prose", index), index).tree
        assert_faithful(tree, PRODUCER.render(tree))


# --------------------------------------------------------------------------
# Fidelity: property test over small random trees
# --------------------------------------------------------------------------

_AWKWARD = st.sampled_from(
    [
        " ",
        "  ",
        NBSP,
        NNBSP,
        "\u2003",
        "ß",
        "Ä",
        "„",
        "“",
        "’",
        "–",
        "…",
        "👍",
        "\U0001f3fd",
        "\u200d",
        "🇩🇪",
        "\ufe0f",
        "e\u0301",
        "*",
        "_",
        "<",
        "&",
        "\\",
        "]]>",
    ]
)
_CHARACTERS = st.characters(codec="utf-8", exclude_categories=("Cc", "Cs", "Zl", "Zp", "Cn"))
_TEXT_VALUES = st.lists(st.one_of(_AWKWARD, _CHARACTERS), min_size=1, max_size=6).map("".join)
_HREFS = st.sampled_from(
    [
        "https://example.org/a",
        "https://example.org/b",
        "http://example.com/q?x=1&y=2",
        "mailto:team@example.net",
    ]
)


def _text_node(value: str) -> Inline:
    return Text(type="text", text=value)


def _emphasis(children: list[Inline]) -> Inline:
    return Emphasis(type="emphasis", inlines=tuple(children))


def _strong(children: list[Inline]) -> Inline:
    return Strong(type="strong", inlines=tuple(children))


def _link(parts: tuple[str, list[Inline]]) -> Inline:
    return Link(type="link", href=parts[0], inlines=tuple(parts[1]))


def _formatting(children: st.SearchStrategy[Inline]) -> st.SearchStrategy[Inline]:
    lists = st.lists(children, min_size=1, max_size=3)
    return st.one_of(lists.map(_emphasis), lists.map(_strong))


_LINK_FREE = st.recursive(_TEXT_VALUES.map(_text_node), _formatting, max_leaves=6)
_LINKS = st.tuples(_HREFS, st.lists(_LINK_FREE, min_size=1, max_size=3)).map(_link)
_INLINES = st.one_of(_LINK_FREE, _LINKS, _formatting(st.one_of(_LINK_FREE, _LINKS)))


def _heading_block(parts: tuple[int, list[Inline]]) -> Heading | Paragraph:
    return Heading(type="heading", level=parts[0], inlines=tuple(parts[1]))


def _paragraph_block(children: list[Inline]) -> Heading | Paragraph:
    return Paragraph(type="paragraph", inlines=tuple(children))


_INLINE_RUNS = st.lists(_INLINES, min_size=1, max_size=4)
_BLOCKS = st.one_of(
    st.tuples(st.integers(min_value=1, max_value=6), _INLINE_RUNS).map(_heading_block),
    _INLINE_RUNS.map(_paragraph_block),
)


def _tree(parts: tuple[list[Heading | Paragraph], bool]) -> DocTree:
    blocks, want_title_style = parts
    level_one = [b for b in blocks if isinstance(b, Heading) and b.level == 1]
    first = blocks[0]
    title_style = (
        want_title_style and isinstance(first, Heading) and first.level == 1 and len(level_one) == 1
    )
    return tree_of(*blocks, title_style=title_style)


TREES = st.tuples(st.lists(_BLOCKS, min_size=1, max_size=5), st.booleans()).map(_tree)


@settings(max_examples=120, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(tree=TREES)
def test_random_trees_render_faithfully(tree: DocTree) -> None:
    assert_faithful(tree, PRODUCER.render(tree))


# --------------------------------------------------------------------------
# Hyperlinks
# --------------------------------------------------------------------------


def _hyperlink_relationships(data: bytes) -> list[ElementTree.Element]:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        relationships = ElementTree.fromstring(archive.read("word/_rels/document.xml.rels"))
    return [rel for rel in relationships if rel.get("Type") == HYPERLINK_TYPE]


def test_one_external_relationship_per_distinct_href() -> None:
    data = PRODUCER.render(EDGE_CASES["links"])
    relationships = _hyperlink_relationships(data)
    targets = sorted(rel.get("Target", "") for rel in relationships)
    assert targets == [
        "http://example.com/b?x=1&y=2",
        "https://example.org/a",
        "https://example.org/c",
        "mailto:info@example.net",
    ]
    assert all(rel.get("TargetMode") == "External" for rel in relationships)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        document = ElementTree.fromstring(archive.read("word/document.xml"))
    assert len(list(document.iter(f"{W}hyperlink"))) == 5


def test_hyperlinks_read_back_with_python_docx() -> None:
    document = docx.Document(io.BytesIO(PRODUCER.render(EDGE_CASES["links"])))
    hyperlinks = document.paragraphs[0].hyperlinks
    assert [(h.address, h.text) for h in hyperlinks] == [
        ("https://example.org/a", "die Seite"),
        ("mailto:info@example.net", "schreib uns"),
        ("https://example.org/a", "noch einmal dieselbe Seite"),
        ("http://example.com/b?x=1&y=2", "direkt daneben"),
    ]


def test_hyperlink_runs_get_direct_formatting_without_a_hyperlink_style() -> None:
    template_styles = {style.name for style in docx.Document().styles}
    assert "Hyperlink" not in template_styles
    data = PRODUCER.render(EDGE_CASES["links"])
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        document = ElementTree.fromstring(archive.read("word/document.xml"))
    runs = [run for hyperlink in document.iter(f"{W}hyperlink") for run in hyperlink]
    assert runs
    for run in runs:
        color = run.find(f"{W}rPr/{W}color")
        underline = run.find(f"{W}rPr/{W}u")
        assert color is not None
        assert color.get(f"{W}val") == "0563C1"
        assert underline is not None
        assert underline.get(f"{W}val") == "single"


def test_hyperlink_runs_use_the_template_style_when_there_is_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = docx.Document

    def template_with_hyperlink_style() -> DocxDocument:
        document = original()
        # python-docx leaves the parameters of add_style unannotated.
        document.styles.add_style("Hyperlink", WD_STYLE_TYPE.CHARACTER)  # pyright: ignore[reportUnknownMemberType]
        return document

    monkeypatch.setattr(docx, "Document", template_with_hyperlink_style)
    data = PRODUCER.render(EDGE_CASES["links"])
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        document = ElementTree.fromstring(archive.read("word/document.xml"))
    runs = [run for hyperlink in document.iter(f"{W}hyperlink") for run in hyperlink]
    assert runs
    for run in runs:
        style = run.find(f"{W}rPr/{W}rStyle")
        assert style is not None
        assert style.get(f"{W}val") == "Hyperlink"
        assert run.find(f"{W}rPr/{W}color") is None
    assert_faithful(EDGE_CASES["links"], data)


# --------------------------------------------------------------------------
# Metadata
# --------------------------------------------------------------------------


def test_core_properties_are_fixed() -> None:
    data = PRODUCER.render(EDGE_CASES["whitespace"])
    props = docx.Document(io.BytesIO(data)).core_properties
    assert props.author == "docularity"
    assert props.last_modified_by == "docularity"
    assert props.created is not None
    assert props.created.isoformat() == "2026-01-01T00:00:00+00:00"
    assert props.modified is not None
    assert props.modified.isoformat() == "2026-01-01T00:00:00+00:00"
    assert props.revision == 1
    for value in (
        props.title,
        props.subject,
        props.keywords,
        props.comments,
        props.category,
        props.content_status,
        props.identifier,
        props.language,
        props.version,
    ):
        assert value == ""
    assert props.last_printed is None
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        core = archive.read("docProps/core.xml").decode("utf-8")
    assert "python-docx" not in core
    assert "2013" not in core


def test_package_entries_carry_the_fixed_timestamp() -> None:
    with zipfile.ZipFile(io.BytesIO(PRODUCER.render(EDGE_CASES["unicode"]))) as archive:
        assert {info.date_time for info in archive.infolist()} == {FIXED_DATE_TIME}
        assert {info.compress_type for info in archive.infolist()} == {zipfile.ZIP_STORED}
        assert archive.namelist()[0] == "[Content_Types].xml"


# --------------------------------------------------------------------------
# Unsupported nodes raise instead of being skipped
# --------------------------------------------------------------------------


def _unvalidated(
    *blocks: Paragraph | ListBlock | Table,
    footnotes: tuple[Footnote, ...] = (),
    regions: tuple[Region, ...] = (),
) -> DocTree:
    """A tree the model would reject, so the producer's own guard is what fires."""
    return DocTree.model_construct(
        schema_version="1",
        blocks=blocks,
        footnotes=footnotes,
        regions=regions,
        render=RenderHints(),
    )


def _note(identifier: str, *blocks: Paragraph) -> Footnote:
    return Footnote.model_construct(type="footnote", id=identifier, blocks=blocks)


def _footnote_referenced_twice_tree() -> DocTree:
    return _unvalidated(
        para("Zweimal", fn_ref("fn1"), " dieselbe", fn_ref("fn1"), "."),
        footnotes=(_note("fn1", para("Fußnote")),),
    )


def _duplicate_footnote_ids_tree() -> DocTree:
    return _unvalidated(
        para("Text", fn_ref("fn1")),
        footnotes=(_note("fn1", para("eins")), _note("fn1", para("zwei"))),
    )


def _footnote_never_referenced_tree() -> DocTree:
    return _unvalidated(para("Ohne Verweis."), footnotes=(_note("fn1", para("Fußnote")),))


def _reference_inside_a_footnote_tree() -> DocTree:
    return _unvalidated(
        para("Text", fn_ref("fn1")),
        footnotes=(_note("fn1", para("Fußnote", fn_ref("fn1"))),),
    )


def _reference_inside_a_header_tree() -> DocTree:
    return _unvalidated(
        para("Text", fn_ref("fn1")),
        footnotes=(_note("fn1", para("Fußnote")),),
        regions=(
            Region.model_construct(
                type="region", kind="header", blocks=(para("Kopf", fn_ref("fn1")),)
            ),
        ),
    )


def _four_headers_tree() -> DocTree:
    header = Region(type="region", kind="header", blocks=(para("Kopfzeile"),))
    return _unvalidated(para("Text"), regions=(header,) * 4)


def _ten_levels_of_lists_tree() -> DocTree:
    block = ListBlock(type="list", ordered=True, items=(ListItem(inlines=(_text("tief"),)),))
    for _ in range(9):
        block = ListBlock.model_construct(
            type="list",
            ordered=False,
            items=(ListItem.model_construct(inlines=(_text("Ebene"),), sublists=(block,)),),
        )
    return _unvalidated(block)


def _ragged_table_tree() -> DocTree:
    def cell(value: str) -> TableCell:
        return TableCell(inlines=(_text(value),))

    rows = (TableRow(cells=(cell("a"), cell("b"))), TableRow(cells=(cell("c"),)))
    return _unvalidated(Table.model_construct(type="table", rows=rows))


def _text(value: str) -> Text:
    return Text(type="text", text=value)


def _forbidden(value: str) -> Text:
    return Text.model_construct(type="text", text=value + chr(0xFFFF))


def _xml_incompatible_footnote_tree() -> DocTree:
    return _unvalidated(
        para("Text", fn_ref("fn1")),
        footnotes=(
            _note("fn1", Paragraph.model_construct(type="paragraph", inlines=(_forbidden("x"),))),
        ),
    )


def _xml_incompatible_header_tree() -> DocTree:
    paragraph = Paragraph.model_construct(type="paragraph", inlines=(_forbidden("Kopf"),))
    return _unvalidated(
        para("Text"),
        regions=(Region.model_construct(type="region", kind="footer", blocks=(paragraph,)),),
    )


def _xml_incompatible_cell_tree() -> DocTree:
    cell = TableCell.model_construct(
        inlines=(_forbidden("Zelle"),), blocks=None, rowspan=1, colspan=1, is_header=False
    )
    return _unvalidated(Table.model_construct(type="table", rows=(TableRow(cells=(cell,)),)))


def _xml_incompatible_list_item_tree() -> DocTree:
    item = ListItem.model_construct(inlines=(_forbidden("Punkt"),), sublists=())
    return _unvalidated(ListBlock.model_construct(type="list", ordered=False, items=(item,)))


def _nested_link_tree() -> DocTree:
    inner = Link.model_construct(
        type="link", href="https://example.org/i", inlines=(Text(type="text", text="innen"),)
    )
    outer = Link.model_construct(type="link", href="https://example.org/o", inlines=(inner,))
    return DocTree.model_construct(
        schema_version="1",
        blocks=(Paragraph.model_construct(type="paragraph", inlines=(outer,)),),
        footnotes=(),
        regions=(),
        render=RenderHints(),
    )


def _unvalidated_tree(*inlines: Inline) -> DocTree:
    """A tree the model would reject, so the producer's own guard is what fires."""
    return DocTree.model_construct(
        schema_version="1",
        blocks=(Paragraph.model_construct(type="paragraph", inlines=inlines),),
        footnotes=(),
        regions=(),
        render=RenderHints(),
    )


def _xml_incompatible_tree() -> DocTree:
    return _unvalidated_tree(
        Text.model_construct(type="text", text="vorher " + chr(0xFFFF) + " nachher")
    )


def _xml_incompatible_href_tree() -> DocTree:
    """XML cannot carry U+FFFE, in text or in the relationships part."""
    return _unvalidated_tree(
        Link.model_construct(
            type="link",
            href="https://example.org/" + chr(0xFFFE),
            inlines=(Text(type="text", text="hier"),),
        )
    )


def _footnote_ref_without_footnotes_tree() -> DocTree:
    """Invalid as a tree, so built unvalidated: the producer's own guard must fire,
    not the tree-level footnote check."""
    paragraph = Paragraph.model_construct(
        type="paragraph", inlines=(Text(type="text", text="Text"), fn_ref("fn1"))
    )
    return DocTree.model_construct(
        schema_version="1", blocks=(paragraph,), footnotes=(), regions=(), render=RenderHints()
    )


@pytest.mark.parametrize(
    ("make_tree", "fragment"),
    [
        (_footnote_ref_without_footnotes_tree, "unknown footnote 'fn1'"),
        (_footnote_referenced_twice_tree, "footnote 'fn1' is referenced more than once"),
        (_footnote_never_referenced_tree, "footnote 'fn1' is never referenced"),
        (_duplicate_footnote_ids_tree, "footnote ids must be unique"),
        (_reference_inside_a_footnote_tree, "footnote references inside footnotes"),
        (_reference_inside_a_header_tree, "footnote references inside headers and footers"),
        (_four_headers_tree, "at most 3 header regions"),
        (_ten_levels_of_lists_tree, "nine levels"),
        (_ragged_table_tree, "table is not rectangular"),
        (_nested_link_tree, "link inside a link"),
        (_xml_incompatible_tree, r"text contains U\+FFFF"),
        (_xml_incompatible_href_tree, r"link href contains U\+FFFE"),
        (_xml_incompatible_footnote_tree, r"text contains U\+FFFF"),
        (_xml_incompatible_header_tree, r"text contains U\+FFFF"),
        (_xml_incompatible_cell_tree, r"text contains U\+FFFF"),
        (_xml_incompatible_list_item_tree, r"text contains U\+FFFF"),
    ],
)
def test_unsupported_content_raises(make_tree: Callable[[], DocTree], fragment: str) -> None:
    with pytest.raises(UnsupportedNodeError, match=fragment):
        PRODUCER.render(make_tree())


def test_unsupported_node_error_is_a_value_error() -> None:
    assert isinstance(UnsupportedNodeError("x"), ValueError)


# --------------------------------------------------------------------------
# Determinism
# --------------------------------------------------------------------------


def test_rendering_twice_gives_identical_bytes() -> None:
    for tree in EDGE_CASES.values():
        assert PRODUCER.render(tree) == PRODUCER.render(tree)
    assert PRODUCER.render(EDGE_CASES["links"]) == PythonDocxProducer().render(
        EDGE_CASES["links"].model_copy(deep=True)
    )


_SUBPROCESS_SCRIPT = """
import hashlib
from docularity.corpus.categories.prose import build_prose
from docularity.corpus.producers import get_producer
from docularity.rng import Rng

producer = get_producer("python-docx")
for index in range(4):
    tree = build_prose(Rng.from_labels("docularity-corpus", 77, "prose", index), index).tree
    print(hashlib.sha256(producer.render(tree)).hexdigest())
"""


def _hashes_in_subprocess(hash_seed: str, cwd: Path) -> list[str]:
    environment = dict(os.environ, PYTHONHASHSEED=hash_seed)
    completed = subprocess.run(
        [sys.executable, "-c", _SUBPROCESS_SCRIPT],
        capture_output=True,
        text=True,
        env=environment,
        cwd=cwd,
        check=True,
        timeout=300,
    )
    return completed.stdout.split()


def test_rendering_is_identical_across_processes_and_hash_seeds(tmp_path: Path) -> None:
    trees = [
        build_prose(Rng.from_labels("docularity-corpus", 77, "prose", index), index).tree
        for index in range(4)
    ]
    assert any(
        isinstance(inline, Link)
        for tree in trees
        for block in tree.blocks
        if isinstance(block, Paragraph)
        for inline in block.inlines
    ), "the sample should exercise hyperlinks"
    expected = [sha256_bytes(PRODUCER.render(tree)) for tree in trees]
    assert _hashes_in_subprocess("0", tmp_path) == expected
    assert _hashes_in_subprocess("4242", tmp_path) == expected


# --------------------------------------------------------------------------
# Registry
# --------------------------------------------------------------------------


def test_registry_holds_exactly_python_docx_and_libreoffice() -> None:
    """The second producer is LibreOffice (decision D5), in that order."""
    assert list(REGISTERED_PRODUCERS) == ["python-docx", "libreoffice"]
    assert get_producer("libreoffice").format == "docx"
    producer = get_producer("python-docx")
    assert producer.name == "python-docx"
    assert producer.format == "docx"


def test_the_producer_version_names_the_library_and_the_renderer() -> None:
    """Either can change the bytes of a document, so a corpus records both."""
    assert get_producer("python-docx").version() == f"{docx_version()}+r{RENDERER_REVISION}"
    assert RENDERER_REVISION >= 2


def docx_version() -> str:
    from importlib.metadata import version

    return version("python-docx")


def test_unknown_producer_is_a_value_error() -> None:
    with pytest.raises(ValueError, match="unknown producer 'typewriter'"):
        get_producer("typewriter")
