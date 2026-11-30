"""Headers and footers in the python-docx producer: page slots and the settings for them.

The tree assigns regions of one kind to slots by position: default, first
page, even pages. Every document is read back with the independent reader in
``support.docx_text`` and compared with its tree (slots, ``w:titlePg``,
``w:evenAndOddHeaders``, paragraph text); the tests here add
region-specific expectations on top.
"""

from __future__ import annotations

import io
import zipfile
from typing import Final, Literal

import pytest

from docularity.corpus.build import em, link, para, strong
from docularity.corpus.producers import PythonDocxProducer
from docularity.corpus.tree import DocTree, Paragraph, Region
from support.docx_text import DocxPackage, assert_matches_tree, read_package

PRODUCER: Final = PythonDocxProducer()


def region(kind: Literal["header", "footer"], *paragraphs: Paragraph) -> Region:
    return Region(type="region", kind=kind, blocks=paragraphs)


def tree_of(*regions: Region) -> DocTree:
    return DocTree(schema_version="1", blocks=(para("Inhalt der Seite."),), regions=regions)


def render(tree: DocTree) -> DocxPackage:
    package = read_package(PRODUCER.render(tree))
    assert_matches_tree(tree, package)
    return package


def slot_texts(package: DocxPackage, kind: Literal["header", "footer"]) -> dict[str, list[str]]:
    slots = package.headers if kind == "header" else package.footers
    return {slot: [p.text for p in paragraphs] for slot, paragraphs in slots.items()}


HEADER_TEXTS: Final = ("Müller & Söhne GmbH – Quartalsbericht", "Vertraulich", "Seite für Notizen")
FOOTER_TEXTS: Final = ("Stand: März 2026", "Erste Seite", "Gerade Seiten")


@pytest.mark.parametrize(("headers", "footers"), [(h, f) for h in range(4) for f in range(4)])
def test_slots_and_settings_for_every_combination(headers: int, footers: int) -> None:
    tree = tree_of(
        *(region("header", para(text)) for text in HEADER_TEXTS[:headers]),
        *(region("footer", para(text)) for text in FOOTER_TEXTS[:footers]),
    )
    package = render(tree)
    slots = ("default", "first", "even")
    assert slot_texts(package, "header") == {
        slot: [text] for slot, text in zip(slots, HEADER_TEXTS[:headers], strict=False)
    }
    assert slot_texts(package, "footer") == {
        slot: [text] for slot, text in zip(slots, FOOTER_TEXTS[:footers], strict=False)
    }
    assert package.title_page == (max(headers, footers) >= 2)
    assert package.even_and_odd_headers == (max(headers, footers) == 3)


def test_regions_with_several_paragraphs_formatting_and_a_link() -> None:
    tree = tree_of(
        region(
            "header",
            para(strong("Projekt „Nordlicht“"), " – ", em("Entwurf")),
            para("Rückfragen: ", link("mailto:team@example.org", "team@example.org")),
        ),
        region("footer", para("Zeile eins"), para("Zeile zwei")),
    )
    data = PRODUCER.render(tree)
    package = render(tree)
    assert [p.style_name for p in package.headers["default"]] == ["header", "header"]
    assert [p.style_name for p in package.footers["default"]] == ["footer", "footer"]
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        header_rels = [
            archive.read(name).decode()
            for name in archive.namelist()
            if name.startswith("word/_rels/header")
        ]
    assert any("mailto:team@example.org" in rels for rels in header_rels)


def test_regions_hold_no_fields_and_no_default_text() -> None:
    data = PRODUCER.render(tree_of(region("header", para("Kopf")), region("footer", para("Fuß"))))
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        parts = [
            archive.read(name)
            for name in archive.namelist()
            if name.startswith(("word/header", "word/footer"))
        ]
    assert len(parts) == 2
    for part in parts:
        for marker in (b"fldSimple", b"fldChar", b"instrText", b"PAGE"):
            assert marker not in part


def test_documents_without_regions_have_no_header_or_footer_parts() -> None:
    data = PRODUCER.render(DocTree(schema_version="1", blocks=(para("Nur Text."),)))
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        names = archive.namelist()
        settings = archive.read("word/settings.xml")
        document = archive.read("word/document.xml")
    assert not [name for name in names if name.startswith(("word/header", "word/footer"))]
    assert b"evenAndOddHeaders" not in settings
    assert b"titlePg" not in document
