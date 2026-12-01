"""The fidelity check: it accepts documents that show their tree and refuses all others.

The documents here are python-docx's, which the strict test reader
(``support.docx_text``) proves hold their trees. Every test below that breaks one
changes exactly one thing a reader would see, and the check must refuse it: that
is the mutation test of the check. What LibreOffice writes is checked with
Docker in ``test_libreoffice_docker.py``.

Trees are chosen by what they contain, never by their index, so the tests hold
whatever content the generator writes.
"""

from __future__ import annotations

import io
import zipfile
from collections.abc import Callable
from functools import cache
from xml.etree import ElementTree

import pytest

from docularity.corpus.categories import CATEGORY_ORDER
from docularity.corpus.docx_reading import DocxReadError, read_docx
from docularity.corpus.fidelity import FidelityError, check_fidelity
from docularity.corpus.generator import build_tree
from docularity.corpus.producers.python_docx import PythonDocxProducer
from docularity.corpus.tree import (
    DocTree,
    Heading,
    Link,
    ListBlock,
    Paragraph,
    Strong,
    Table,
    iter_inline_runs,
    iter_inlines,
)
from support.docx_text import assert_matches_tree, read_package

SEED = 2026
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"
PRODUCER = PythonDocxProducer()


@cache
def tree_where(test: Callable[[DocTree], bool]) -> DocTree:
    for index in range(25):
        for category in CATEGORY_ORDER:
            tree, _ = build_tree(SEED, category, index)
            if test(tree):
                return tree
    raise LookupError("no generated tree has this feature")


def rendered(tree: DocTree) -> bytes:
    return PRODUCER.render(tree)


def _has_ordered_nested_list(tree: DocTree) -> bool:
    return any(
        isinstance(block, ListBlock)
        and block.ordered
        and any(item.sublists for item in block.items)
        for block in tree.blocks
    )


def _has_merged_table_with_header(tree: DocTree) -> bool:
    return any(
        isinstance(block, Table)
        and any(cell.rowspan > 1 for row in block.rows for cell in row.cells)
        and any(cell.colspan > 1 for row in block.rows for cell in row.cells)
        and all(cell.is_header for cell in block.rows[0].cells)
        for block in tree.blocks
    )


def _has_link(tree: DocTree) -> bool:
    return any(
        isinstance(inline, Link)
        for run in iter_inline_runs(tree.blocks)
        for inline in iter_inlines(run)
    )


def _has_headings_and_paragraphs(tree: DocTree) -> bool:
    return (
        not tree.render.title_style
        and any(isinstance(block, Heading) and block.level == 1 for block in tree.blocks)
        and any(isinstance(block, Paragraph) for block in tree.blocks)
    )


def _has_footnotes(tree: DocTree) -> bool:
    return len(tree.footnotes) >= 2


def _has_first_page_regions(tree: DocTree) -> bool:
    """A kind with a first-page region, and so a first-page slot."""
    return any(
        sum(region.kind == kind for region in tree.regions) >= 2 for kind in ("header", "footer")
    )


def _has_strong(tree: DocTree) -> bool:
    return any(
        isinstance(inline, Strong)
        for run in iter_inline_runs(tree.blocks)
        for inline in iter_inlines(run)
    )


FOOTNOTES = (_has_footnotes, "footnotes")
REGIONS = (_has_first_page_regions, "regions")
LISTS = (_has_ordered_nested_list, "lists")
TABLES = (_has_merged_table_with_header, "tables")
LINKS = (_has_link, "links")
HEADINGS = (_has_headings_and_paragraphs, "headings")


_DOCUMENTS: dict[str, tuple[DocTree, bytes]] = {}


def document(feature: tuple[Callable[[DocTree], bool], str]) -> tuple[DocTree, bytes]:
    """The first generated tree with ``feature``, and python-docx's document of it."""
    if feature[1] not in _DOCUMENTS:
        tree = tree_where(feature[0])
        _DOCUMENTS[feature[1]] = (tree, rendered(tree))
    return _DOCUMENTS[feature[1]]


# ---------------------------------------------------------------------------
# Editing a package
# ---------------------------------------------------------------------------


def _parts(data: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return {info.filename: archive.read(info) for info in archive.infolist()}


def _package(parts: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in parts.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def edit_text(data: bytes, part: str, old: str, new: str) -> bytes:
    """Replace the first ``old`` in ``part``; it must be there."""
    parts = _parts(data)
    text = parts[part].decode("utf-8")
    assert old in text, f"{old!r} is not in {part}"
    parts[part] = text.replace(old, new, 1).encode("utf-8")
    return _package(parts)


def edit_xml(data: bytes, part: str, change: Callable[[ElementTree.Element], None]) -> bytes:
    parts = _parts(data)
    root = ElementTree.fromstring(parts[part])
    change(root)
    parts[part] = ElementTree.tostring(root, encoding="utf-8", xml_declaration=True)
    return _package(parts)


def refused(tree: DocTree, data: bytes, match: str) -> None:
    with pytest.raises(FidelityError, match=match):
        check_fidelity(tree, data)


def body(root: ElementTree.Element) -> ElementTree.Element:
    found = root.find(f"{W}body")
    assert found is not None
    return found


def paragraphs_with_style(root: ElementTree.Element, style: str) -> list[ElementTree.Element]:
    return [
        paragraph
        for paragraph in root.iter(f"{W}p")
        if any(element.get(f"{W}val") == style for element in paragraph.iter(f"{W}pStyle"))
    ]


def plain_text_paragraph(root: ElementTree.Element) -> ElementTree.Element:
    """The first body paragraph without a style that holds text."""
    for paragraph in body(root).findall(f"{W}p"):
        if paragraph.find(f"{W}pPr/{W}pStyle") is None and any(
            (t.text or "").strip() for t in paragraph.iter(f"{W}t")
        ):
            return paragraph
    raise LookupError("no plain paragraph")


def first_text(paragraph: ElementTree.Element) -> ElementTree.Element:
    return next(t for t in paragraph.iter(f"{W}t") if (t.text or "").strip())


# ---------------------------------------------------------------------------
# What the check accepts
# ---------------------------------------------------------------------------


def test_every_kind_of_tree_the_generator_writes_is_accepted() -> None:
    """python-docx documents of four trees of each category hold their content."""
    for category in CATEGORY_ORDER:
        for index in range(4):
            tree, _ = build_tree(SEED, category, index)
            check_fidelity(tree, rendered(tree))


@pytest.mark.parametrize("feature", [FOOTNOTES, REGIONS, LISTS, TABLES, LINKS, HEADINGS])
def test_the_strict_test_reader_agrees(feature: tuple[Callable[[DocTree], bool], str]) -> None:
    """The documents the tests' own reader proves faithful are the ones accepted here."""
    tree, data = document(feature)
    assert_matches_tree(tree, read_package(data))
    check_fidelity(tree, data)


def test_runs_split_differently_are_the_same_content() -> None:
    tree, data = document(HEADINGS)

    def split(root: ElementTree.Element) -> None:
        paragraph = plain_text_paragraph(root)
        run = next(r for r in paragraph.findall(f"{W}r") if r.find(f"{W}t") is not None)
        text = run.find(f"{W}t")
        assert text is not None
        assert text.text is not None
        assert len(text.text) > 2
        second = ElementTree.fromstring(ElementTree.tostring(run))
        second_text = second.find(f"{W}t")
        assert second_text is not None
        text.text, second_text.text = text.text[:2], text.text[2:]
        paragraph.insert(list(paragraph).index(run) + 1, second)

    check_fidelity(tree, edit_xml(data, "word/document.xml", split))


def test_formatting_bookmarks_and_empty_paragraphs_change_no_content() -> None:
    tree, data = document(HEADINGS)

    def decorate(root: ElementTree.Element) -> None:
        paragraph = plain_text_paragraph(root)
        properties = ElementTree.SubElement(paragraph, f"{W}pPr")
        paragraph.remove(properties)
        paragraph.insert(0, properties)
        ElementTree.SubElement(properties, f"{W}jc", {f"{W}val": "both"})
        ElementTree.SubElement(properties, f"{W}spacing", {f"{W}after": "120"})
        paragraph.insert(1, ElementTree.Element(f"{W}bookmarkStart", {f"{W}id": "0"}))
        paragraph.append(ElementTree.Element(f"{W}proofErr", {f"{W}type": "spellStart"}))
        position = list(body(root)).index(paragraph)
        body(root).insert(position, ElementTree.Element(f"{W}p"))

    check_fidelity(tree, edit_xml(data, "word/document.xml", decorate))


def test_text_without_preserved_spaces_is_accepted_when_it_has_none_at_its_ends() -> None:
    tree, data = document(HEADINGS)

    def unpreserve(root: ElementTree.Element) -> None:
        for text in root.iter(f"{W}t"):
            if text.text and text.text == text.text.strip():
                text.attrib.pop(XML_SPACE, None)

    check_fidelity(tree, edit_xml(data, "word/document.xml", unpreserve))


# ---------------------------------------------------------------------------
# Body text
# ---------------------------------------------------------------------------


def test_a_changed_character_is_refused() -> None:
    tree, data = document(HEADINGS)

    def change(root: ElementTree.Element) -> None:
        text = first_text(plain_text_paragraph(root))
        assert text.text is not None
        text.text = ("X" if text.text[0] != "X" else "Y") + text.text[1:]

    refused(tree, edit_xml(data, "word/document.xml", change), "the text differs")


def test_a_dropped_paragraph_is_refused() -> None:
    tree, data = document(HEADINGS)
    refused(
        tree,
        edit_xml(
            data, "word/document.xml", lambda root: body(root).remove(plain_text_paragraph(root))
        ),
        "body block",
    )


def test_an_added_paragraph_is_refused() -> None:
    tree, data = document(HEADINGS)

    def add(root: ElementTree.Element) -> None:
        paragraph = ElementTree.fromstring(ElementTree.tostring(plain_text_paragraph(root)))
        body(root).insert(len(body(root)) - 1, paragraph)

    refused(tree, edit_xml(data, "word/document.xml", add), "more than the tree")


def test_hidden_text_is_refused() -> None:
    tree, data = document(HEADINGS)

    def hide(root: ElementTree.Element) -> None:
        run = first_text(plain_text_paragraph(root))
        parent = next(r for r in root.iter(f"{W}r") if run in list(r))
        properties = parent.find(f"{W}rPr")
        if properties is None:
            properties = ElementTree.Element(f"{W}rPr")
            parent.insert(0, properties)
        ElementTree.SubElement(properties, f"{W}vanish")

    refused(tree, edit_xml(data, "word/document.xml", hide), "vanish")


@pytest.mark.parametrize("toggle", ["caps", "vanish"])
def test_a_style_or_the_defaults_that_hide_or_recase_text_are_refused(toggle: str) -> None:
    tree, data = document(HEADINGS)

    def recase(root: ElementTree.Element) -> None:
        defaults = root.find(f"{W}docDefaults/{W}rPrDefault/{W}rPr")
        assert defaults is not None
        ElementTree.SubElement(defaults, f"{W}{toggle}")

    refused(tree, edit_xml(data, "word/styles.xml", recase), toggle)


@pytest.mark.parametrize("element", ["tab", "br", "sym", "fldChar", "instrText", "drawing"])
def test_run_content_that_shows_more_than_text_is_refused(element: str) -> None:
    tree, data = document(HEADINGS)

    def insert(root: ElementTree.Element) -> None:
        text = first_text(plain_text_paragraph(root))
        run = next(r for r in root.iter(f"{W}r") if text in list(r))
        run.append(ElementTree.Element(f"{W}{element}"))

    refused(tree, edit_xml(data, "word/document.xml", insert), element)


@pytest.mark.parametrize("element", ["fldSimple", "sdt", "ins", "smartTag"])
def test_paragraph_content_that_is_no_run_is_refused(element: str) -> None:
    tree, data = document(HEADINGS)

    def insert(root: ElementTree.Element) -> None:
        plain_text_paragraph(root).append(ElementTree.Element(f"{W}{element}"))

    refused(tree, edit_xml(data, "word/document.xml", insert), element)


def test_text_whose_edge_spaces_a_reader_may_drop_is_refused() -> None:
    tree, data = document((_has_strong, "strong"))

    def unpreserve(root: ElementTree.Element) -> None:
        for text in root.iter(f"{W}t"):
            if text.text and text.text != text.text.strip():
                text.attrib.pop(XML_SPACE)
                return
        raise LookupError("no text with spaces at its ends")

    refused(tree, edit_xml(data, "word/document.xml", unpreserve), "spaces that may be dropped")


def test_lost_emphasis_is_refused() -> None:
    tree, data = document((_has_strong, "strong"))

    def unbold(root: ElementTree.Element) -> None:
        for properties in root.iter(f"{W}rPr"):
            bold = properties.find(f"{W}b")
            if bold is not None:
                properties.remove(bold)
                return
        raise LookupError("nothing bold")

    refused(tree, edit_xml(data, "word/document.xml", unbold), "formatting")


def test_a_changed_link_target_is_refused() -> None:
    tree, data = document(LINKS)
    parts = _parts(data)
    rels = parts["word/_rels/document.xml.rels"].decode()
    start = rels.index('TargetMode="External"')
    target = rels.rfind('Target="', 0, start) + len('Target="')
    changed = rels[:target] + "https://elsewhere.example.org/" + rels[target:]
    parts["word/_rels/document.xml.rels"] = changed.encode()
    refused(tree, _package(parts), "href")


def test_a_second_section_is_refused() -> None:
    tree, data = document(HEADINGS)

    def section(root: ElementTree.Element) -> None:
        paragraph = plain_text_paragraph(root)
        properties = paragraph.find(f"{W}pPr")
        if properties is None:
            properties = ElementTree.Element(f"{W}pPr")
            paragraph.insert(0, properties)
        ElementTree.SubElement(properties, f"{W}sectPr")

    refused(tree, edit_xml(data, "word/document.xml", section), "sectPr")


# ---------------------------------------------------------------------------
# Headings
# ---------------------------------------------------------------------------


def test_a_heading_of_another_level_is_refused() -> None:
    tree, data = document(HEADINGS)
    refused(
        tree,
        edit_text(data, "word/document.xml", 'w:val="Heading1"', 'w:val="Heading2"'),
        "a heading of level 1 has the style",
    )


def test_a_paragraph_styled_as_a_heading_is_refused() -> None:
    tree, data = document(HEADINGS)

    def promote(root: ElementTree.Element) -> None:
        paragraph = plain_text_paragraph(root)
        properties = ElementTree.Element(f"{W}pPr")
        ElementTree.SubElement(properties, f"{W}pStyle", {f"{W}val": "Heading3"})
        paragraph.insert(0, properties)

    refused(tree, edit_xml(data, "word/document.xml", promote), "heading style")


# ---------------------------------------------------------------------------
# Lists
# ---------------------------------------------------------------------------


def _list_paragraphs(root: ElementTree.Element) -> list[ElementTree.Element]:
    return [p for p in body(root).findall(f"{W}p") if p.find(f"{W}pPr/{W}numPr") is not None]


def test_an_item_that_lost_its_numbering_is_refused() -> None:
    tree, data = document(LISTS)

    def unnumber(root: ElementTree.Element) -> None:
        properties = _list_paragraphs(root)[0].find(f"{W}pPr")
        assert properties is not None
        number = properties.find(f"{W}numPr")
        assert number is not None
        properties.remove(number)

    refused(tree, edit_xml(data, "word/document.xml", unnumber), "not numbered")


def test_an_item_at_another_level_is_refused() -> None:
    tree, data = document(LISTS)

    def deepen(root: ElementTree.Element) -> None:
        level = _list_paragraphs(root)[0].find(f"{W}pPr/{W}numPr/{W}ilvl")
        assert level is not None
        level.set(f"{W}val", "2")

    refused(tree, edit_xml(data, "word/document.xml", deepen), "list level")


def test_an_ordered_list_shown_with_bullets_is_refused() -> None:
    tree, data = document(LISTS)

    def bullets(root: ElementTree.Element) -> None:
        for number_format in root.iter(f"{W}numFmt"):
            if number_format.get(f"{W}val") == "decimal":
                number_format.set(f"{W}val", "bullet")

    refused(tree, edit_xml(data, "word/numbering.xml", bullets), "ordered item")


def test_an_ordered_list_that_does_not_count_from_one_is_refused() -> None:
    tree, data = document(LISTS)

    def restart(root: ElementTree.Element) -> None:
        for level in root.iter(f"{W}lvl"):
            number_format = level.find(f"{W}numFmt")
            start = level.find(f"{W}start")
            if number_format is not None and number_format.get(f"{W}val") == "decimal":
                assert start is not None
                start.set(f"{W}val", "3")

    refused(tree, edit_xml(data, "word/numbering.xml", restart), "labelled")


# ---------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------


def _first_table(root: ElementTree.Element) -> ElementTree.Element:
    """The first table with a vertical merge."""
    return next(
        table
        for table in body(root).findall(f"{W}tbl")
        if any(True for _ in table.iter(f"{W}vMerge"))
    )


def test_a_span_lost_is_refused() -> None:
    tree, data = document(TABLES)

    def unspan(root: ElementTree.Element) -> None:
        for properties in _first_table(root).iter(f"{W}tcPr"):
            merge = properties.find(f"{W}vMerge")
            if merge is not None and merge.get(f"{W}val") == "restart":
                properties.remove(merge)
                return
        raise LookupError("no vertical merge")

    refused(tree, edit_xml(data, "word/document.xml", unspan), "table")


def test_a_covered_cell_that_shows_content_is_refused() -> None:
    tree, data = document(TABLES)

    def fill(root: ElementTree.Element) -> None:
        for cell in _first_table(root).iter(f"{W}tc"):
            merge = cell.find(f"{W}tcPr/{W}vMerge")
            if merge is not None and merge.get(f"{W}val", "continue") == "continue":
                paragraph = cell.find(f"{W}p")
                assert paragraph is not None
                run = ElementTree.SubElement(paragraph, f"{W}r")
                ElementTree.SubElement(run, f"{W}t").text = "Duplicate"
                return
        raise LookupError("no covered cell")

    refused(tree, edit_xml(data, "word/document.xml", fill), "covered by a merge")


def test_a_body_row_marked_as_header_row_is_refused() -> None:
    tree, data = document(TABLES)

    def mark(root: ElementTree.Element) -> None:
        row = _first_table(root).findall(f"{W}tr")[-1]
        properties = row.find(f"{W}trPr")
        if properties is None:
            properties = ElementTree.Element(f"{W}trPr")
            row.insert(0, properties)
        ElementTree.SubElement(properties, f"{W}tblHeader")

    refused(tree, edit_xml(data, "word/document.xml", mark), "header row")


def test_a_row_that_skips_grid_columns_is_refused() -> None:
    tree, data = document(TABLES)

    def skip(root: ElementTree.Element) -> None:
        row = _first_table(root).findall(f"{W}tr")[0]
        properties = row.find(f"{W}trPr")
        if properties is None:
            properties = ElementTree.Element(f"{W}trPr")
            row.insert(0, properties)
        ElementTree.SubElement(properties, f"{W}gridBefore", {f"{W}val": "1"})

    refused(tree, edit_xml(data, "word/document.xml", skip), "gridBefore")


# ---------------------------------------------------------------------------
# Footnotes
# ---------------------------------------------------------------------------


def _normal_notes(root: ElementTree.Element) -> list[ElementTree.Element]:
    return [note for note in root.findall(f"{W}footnote") if note.get(f"{W}type") is None]


def test_a_changed_footnote_is_refused() -> None:
    tree, data = document(FOOTNOTES)

    def change(root: ElementTree.Element) -> None:
        texts = [t for t in _normal_notes(root)[0].iter(f"{W}t") if (t.text or "").strip()]
        texts[-1].text = (texts[-1].text or "") + " more"

    refused(tree, edit_xml(data, "word/footnotes.xml", change), "footnote")


def test_a_footnote_without_its_mark_space_is_refused() -> None:
    tree, data = document(FOOTNOTES)

    def glue(root: ElementTree.Element) -> None:
        for text in _normal_notes(root)[0].iter(f"{W}t"):
            if text.text == " ":
                text.text = ""
                return
        raise LookupError("no mark space")

    refused(tree, edit_xml(data, "word/footnotes.xml", glue), "one space")


def test_a_footnote_without_its_mark_is_refused() -> None:
    tree, data = document(FOOTNOTES)

    def unmark(root: ElementTree.Element) -> None:
        for run in _normal_notes(root)[0].iter(f"{W}r"):
            mark = run.find(f"{W}footnoteRef")
            if mark is not None:
                run.remove(mark)
                return

    refused(tree, edit_xml(data, "word/footnotes.xml", unmark), "mark")


def test_a_lost_footnote_reference_is_refused() -> None:
    tree, data = document(FOOTNOTES)

    def drop(root: ElementTree.Element) -> None:
        for run in root.iter(f"{W}r"):
            reference = run.find(f"{W}footnoteReference")
            if reference is not None:
                run.remove(reference)
                return

    refused(tree, edit_xml(data, "word/document.xml", drop), "references")


def test_a_footnote_nobody_references_is_refused() -> None:
    tree, data = document(FOOTNOTES)

    def add(root: ElementTree.Element) -> None:
        extra = ElementTree.fromstring(ElementTree.tostring(_normal_notes(root)[0]))
        extra.set(f"{W}id", "999")
        root.append(extra)

    refused(tree, edit_xml(data, "word/footnotes.xml", add), "does not reference")


def test_endnotes_with_content_are_refused() -> None:
    tree, data = document(FOOTNOTES)
    parts = _parts(data)
    parts["word/endnotes.xml"] = (
        f'<w:endnotes xmlns:w="{W[1:-1]}"><w:endnote w:id="1"><w:p><w:r><w:t>A note</w:t>'
        "</w:r></w:p></w:endnote></w:endnotes>"
    ).encode()
    rels = (
        parts["word/_rels/document.xml.rels"]
        .decode()
        .replace(
            "</Relationships>",
            '<Relationship Id="rId99" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
            'relationships/endnotes" Target="endnotes.xml"/></Relationships>',
        )
    )
    parts["word/_rels/document.xml.rels"] = rels.encode()
    refused(tree, _package(parts), "endnotes")


@pytest.mark.parametrize("kind", ["comments", "glossaryDocument", "image", "aFChunk"])
def test_parts_that_may_hold_text_are_refused(kind: str) -> None:
    tree, data = document(HEADINGS)
    parts = _parts(data)
    rels = (
        parts["word/_rels/document.xml.rels"]
        .decode()
        .replace(
            "</Relationships>",
            '<Relationship Id="rId99" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
            f'relationships/{kind}" Target="extra.xml"/></Relationships>',
        )
    )
    parts["word/_rels/document.xml.rels"] = rels.encode()
    refused(tree, _package(parts), kind)


# ---------------------------------------------------------------------------
# Headers and footers
# ---------------------------------------------------------------------------


def test_regions_in_swapped_slots_are_refused() -> None:
    tree, data = document(REGIONS)

    def swap(root: ElementTree.Element) -> None:
        section = body(root).find(f"{W}sectPr")
        assert section is not None
        for kind in ("header", "footer"):
            references = {
                reference.get(f"{W}type"): reference
                for reference in section.findall(f"{W}{kind}Reference")
            }
            if "first" in references:
                references["first"].set(f"{W}type", "default")
                references["default"].set(f"{W}type", "first")
                return

    refused(tree, edit_xml(data, "word/document.xml", swap), "the (default|first)")


def test_a_first_page_slot_switched_off_is_refused() -> None:
    tree, data = document(REGIONS)

    def switch_off(root: ElementTree.Element) -> None:
        section = body(root).find(f"{W}sectPr")
        assert section is not None
        title_page = section.find(f"{W}titlePg")
        assert title_page is not None
        section.remove(title_page)

    refused(tree, edit_xml(data, "word/document.xml", switch_off), "first page")


def test_header_text_that_the_tree_does_not_have_is_refused() -> None:
    tree, data = document(REGIONS)
    name = next(n for n in _parts(data) if n.startswith("word/header"))

    def add(root: ElementTree.Element) -> None:
        paragraph = ElementTree.SubElement(root, f"{W}p")
        run = ElementTree.SubElement(paragraph, f"{W}r")
        ElementTree.SubElement(run, f"{W}t").text = "Page"

    refused(tree, edit_xml(data, name, add), "paragraph|content")


# ---------------------------------------------------------------------------
# Not a package at all
# ---------------------------------------------------------------------------


def test_bytes_that_are_no_package_are_refused() -> None:
    tree, _ = document(HEADINGS)
    refused(tree, b"PK\x03\x04 not really", "cannot be read")
    with pytest.raises(DocxReadError):
        read_docx(b"")


def test_a_package_without_a_main_document_is_refused() -> None:
    tree, data = document(HEADINGS)
    parts = _parts(data)
    del parts["_rels/.rels"]
    refused(tree, _package(parts), "main document")
