"""Footnotes in the python-docx producer: the footnotes part, references and marks.

Every document is read back with the independent reader in
``support.docx_text`` and compared with its tree node by node (reference
positions, footnote bodies, separators, settings); the tests here add
footnote-specific expectations on top.
"""

from __future__ import annotations

import io
import zipfile
from typing import Final
from xml.etree import ElementTree

import docx

from docularity.corpus.build import em, fn_ref, heading, link, para, strong
from docularity.corpus.build import inlines as make_inlines
from docularity.corpus.producers import PythonDocxProducer
from docularity.corpus.tree import (
    Block,
    DocTree,
    Footnote,
    ListBlock,
    ListItem,
    Paragraph,
    Table,
    TableCell,
    TableRow,
)
from support.docx_text import (
    DocxPackage,
    assert_matches_tree,
    footnote_id_mapping,
    iter_paragraphs,
    read_package,
)

PRODUCER: Final = PythonDocxProducer()
W: Final = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
FOOTNOTES_TYPE: Final = (
    "application/vnd.openxmlformats-officedocument.wordprocessingml.footnotes+xml"
)


def note(identifier: str, *paragraphs: Paragraph) -> Footnote:
    return Footnote(type="footnote", id=identifier, blocks=paragraphs)


def tree_of(*blocks: Block, footnotes: tuple[Footnote, ...]) -> DocTree:
    return DocTree(schema_version="1", blocks=blocks, footnotes=footnotes)


def render(tree: DocTree) -> DocxPackage:
    package = read_package(PRODUCER.render(tree))
    assert_matches_tree(tree, package)
    return package


def entries(data: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


SIMPLE: Final = tree_of(
    para("Die Zahlen stammen aus dem Jahresbericht", fn_ref("quelle"), "."),
    footnotes=(note("quelle", para("Jahresbericht 2025, S. 14.")),),
)


def test_a_footnote_gets_a_real_footnotes_part() -> None:
    data = PRODUCER.render(SIMPLE)
    parts = entries(data)
    assert "word/footnotes.xml" in parts
    types = ElementTree.fromstring(parts["[Content_Types].xml"])
    overrides = {
        element.get("PartName"): element.get("ContentType")
        for element in types
        if element.tag.endswith("Override")
    }
    assert overrides["/word/footnotes.xml"] == FOOTNOTES_TYPE
    package = render(SIMPLE)
    assert [(n.id, n.kind) for n in package.footnotes] == [
        (-1, "separator"),
        (0, "continuationSeparator"),
        (1, "normal"),
    ]
    assert package.footnote_settings == (-1, 0)


def test_the_reference_sits_where_the_tree_puts_it() -> None:
    package = render(SIMPLE)
    assert next(iter_paragraphs(package.body)).footnote_references == (
        (1, len("Die Zahlen stammen aus dem Jahresbericht")),
    )


def test_the_footnote_starts_with_the_automatic_mark_and_no_typed_number() -> None:
    package = render(SIMPLE)
    (paragraph,) = package.normal_footnotes[1].paragraphs
    assert paragraph.runs[0].footnote_mark
    assert paragraph.text == "Jahresbericht 2025, S. 14."
    assert paragraph.style_name == "footnote text"


def test_reference_and_mark_use_the_superscript_reference_style() -> None:
    data = PRODUCER.render(SIMPLE)
    package = read_package(data)
    reference = next(
        run for run in next(iter_paragraphs(package.body)).runs if run.footnote_reference
    )
    mark = package.normal_footnotes[1].paragraphs[0].runs[0]
    assert reference.style_id == mark.style_id == "FootnoteReference"
    styles = ElementTree.fromstring(entries(data)["word/styles.xml"])
    (style,) = [s for s in styles.iter(f"{W}style") if s.get(f"{W}styleId") == "FootnoteReference"]
    vertical = style.find(f"{W}rPr/{W}vertAlign")
    assert vertical is not None
    assert vertical.get(f"{W}val") == "superscript"


REFERENCE_PLACES: Final = (
    "h",
    "start",
    "em",
    "strong",
    "link",
    "only",
    "item",
    "sub",
    "cell",
    "block",
    "a",
    "b",
)


def test_references_in_every_place_inlines_occur() -> None:
    tree = tree_of(
        heading(1, "Bericht", fn_ref("h")),
        para(fn_ref("start"), "Am Anfang, in der ", em("Mitte", fn_ref("em")), " und am Ende."),
        para(
            strong("fett", fn_ref("strong")),
            " und ",
            link("https://example.org/x", "Link", fn_ref("link"), " weiter"),
            " und ",
            link("https://example.org/y", fn_ref("only")),
        ),
        ListBlock(
            type="list",
            ordered=True,
            items=(
                ListItem(
                    inlines=make_inlines(["Punkt", fn_ref("item")]),
                    sublists=(
                        ListBlock(
                            type="list",
                            ordered=False,
                            items=(ListItem(inlines=make_inlines([fn_ref("sub"), "Unterpunkt"])),),
                        ),
                    ),
                ),
            ),
        ),
        Table(
            type="table",
            rows=(
                TableRow(
                    cells=(
                        TableCell(inlines=make_inlines(["Zelle", fn_ref("cell")])),
                        TableCell(blocks=(para("Block", fn_ref("block")),)),
                    )
                ),
            ),
        ),
        para("Zwei", fn_ref("a"), fn_ref("b"), " direkt hintereinander."),
        footnotes=tuple(
            note(identifier, para(f"Fußnote „{identifier}“.")) for identifier in REFERENCE_PLACES
        ),
    )
    package = render(tree)
    mapping = footnote_id_mapping(tree, package)
    assert list(mapping) == list(REFERENCE_PLACES)
    assert list(mapping.values()) == list(range(1, len(REFERENCE_PLACES) + 1))


def test_a_reference_inside_a_link_stays_inside_the_hyperlink() -> None:
    tree = tree_of(
        para("Siehe ", link("https://example.org/q", "Quelle", fn_ref("q")), "."),
        footnotes=(note("q", para("Abgerufen am 3. März 2026.")),),
    )
    package = render(tree)
    reference = next(
        run for run in next(iter_paragraphs(package.body)).runs if run.footnote_reference
    )
    assert reference.href == "https://example.org/q"


def test_ids_follow_the_order_of_the_references_not_of_the_footnote_list() -> None:
    tree = tree_of(
        para("Erst", fn_ref("zweite"), " dann", fn_ref("erste"), "."),
        footnotes=(note("erste", para("A")), note("zweite", para("B"))),
    )
    package = render(tree)
    assert footnote_id_mapping(tree, package) == {"zweite": 1, "erste": 2}
    assert package.normal_footnotes[1].paragraphs[0].text == "B"


def test_a_footnote_with_several_paragraphs_formatting_and_a_link() -> None:
    tree = tree_of(
        para("Text", fn_ref("lang"), "."),
        footnotes=(
            note(
                "lang",
                para("Erster Absatz mit ", strong("Betonung"), "."),
                para("Zweiter Absatz, siehe ", link("https://example.org/fn", em("Quelle")), "."),
                para("Dritter Absatz."),
            ),
        ),
    )
    data = PRODUCER.render(tree)
    package = render(tree)
    paragraphs = package.normal_footnotes[1].paragraphs
    assert [p.runs[0].footnote_mark if p.runs else False for p in paragraphs] == [
        True,
        False,
        False,
    ]
    rels = entries(data)["word/_rels/footnotes.xml.rels"].decode()
    assert "https://example.org/fn" in rels
    assert "https://example.org/fn" not in entries(data)["word/_rels/document.xml.rels"].decode()


def test_documents_without_footnotes_have_no_footnotes_part() -> None:
    data = PRODUCER.render(tree_of(para("Ohne Fußnoten."), footnotes=()))
    parts = entries(data)
    assert "word/footnotes.xml" not in parts
    assert b"footnotePr" not in parts["word/settings.xml"]
    assert b"FootnoteReference" not in parts["word/styles.xml"]


def test_python_docx_still_opens_a_document_with_footnotes() -> None:
    document = docx.Document(io.BytesIO(PRODUCER.render(SIMPLE)))
    assert document.paragraphs[0].text == "Die Zahlen stammen aus dem Jahresbericht."
