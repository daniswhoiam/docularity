"""The raw-text dump, rule by rule, on DOCX packages built here with python-docx.

The dump is defined in ``docs/decisions/0009-baseline-adapters.md``. Every test
builds a small package, runs the entrypoint's ``dump`` on it and compares the
exact string, so any change to what the baseline emits shows up here first.
Where python-docx has no API for a construct (footnotes, revisions, fields, text
boxes, alternate content) the WordprocessingML is written by hand, either into
the document body or as a part of its package.
"""

from __future__ import annotations

import importlib.util
import io
import sys
import zipfile
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Literal
from xml.etree.ElementTree import ParseError

import docx
import pytest
from docx.document import Document
from docx.opc.constants import CONTENT_TYPE, RELATIONSHIP_TYPE
from docx.opc.packuri import PackURI
from docx.opc.part import Part
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.document import CT_Document
from docx.oxml.ns import qn
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

ADAPTER_DIR = Path(__file__).resolve().parents[1]
ENTRYPOINT = ADAPTER_DIR / "entrypoint.py"

NAMESPACES = " ".join(
    (
        'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"',
        'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"',
        'xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape"',
        'xmlns:v="urn:schemas-microsoft-com:vml"',
    )
)

NBSP = "\N{NO-BREAK SPACE}"
NARROW_NBSP = "\N{NARROW NO-BREAK SPACE}"
EMOJI = "\N{GRINNING FACE}"

type Members = dict[str, bytes]


@pytest.fixture
def entrypoint(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """A fresh copy of the entrypoint, loaded by path because it is a script, not a package."""
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    module_spec = importlib.util.spec_from_file_location("adapter_entrypoint", ENTRYPOINT)
    assert module_spec is not None
    assert module_spec.loader is not None
    module = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(module)
    return module


def save(document: Document, path: Path) -> Path:
    document.save(str(path))
    return path


def dump_of(entrypoint: ModuleType, document: Document, tmp_path: Path) -> str:
    text: str = entrypoint.dump(save(document, tmp_path / "input.docx"))
    return text


def add_body_xml(document: Document, xml: str) -> None:
    """Insert one hand-written body element (a paragraph, a content control) at the end."""
    root = document.element
    assert isinstance(root, CT_Document)
    section = root.body.find(qn("w:sectPr"))
    assert section is not None
    section.addprevious(parse_xml(xml))


def paragraph_xml(content: str) -> str:
    return f"<w:p {NAMESPACES}>{content}</w:p>"


def run_xml(content: str) -> str:
    return f"<w:r>{content}</w:r>"


def text_xml(text: str) -> str:
    return f'<w:t xml:space="preserve">{text}</w:t>'


def notes_xml(kind: Literal["footnote", "endnote"], *notes: tuple[str | None, str]) -> str:
    """A footnotes or endnotes part; each note is (w:type or None, paragraph content)."""
    bodies = "".join(
        f'<w:{kind} w:id="{index}"{f" w:type={kind_type!r}" if kind_type else ""}>'
        f"{paragraph_xml(content)}</w:{kind}>"
        for index, (kind_type, content) in enumerate(notes, start=-1)
    )
    return f"<w:{kind}s {NAMESPACES}>{bodies}</w:{kind}s>"


def add_notes_part(document: Document, kind: Literal["footnote", "endnote"], xml: str) -> None:
    """Add a footnotes or endnotes part and relate it from the main document part."""
    content_type, relationship = {
        "footnote": (CONTENT_TYPE.WML_FOOTNOTES, RELATIONSHIP_TYPE.FOOTNOTES),
        "endnote": (CONTENT_TYPE.WML_ENDNOTES, RELATIONSHIP_TYPE.ENDNOTES),
    }[kind]
    package = document.part.package
    part = Part(PackURI(f"/word/{kind}s.xml"), content_type, xml.encode("utf-8"), package)
    document.part.relate_to(part, relationship)


def reference_run(kind: Literal["footnote", "endnote"], note_id: str) -> str:
    return run_xml(f'<w:{kind}Reference w:id="{note_id}"/>')


def rewrite(path: Path, edit: Callable[[Members], object]) -> Path:
    """Replace the members of the ZIP package at ``path`` with ``edit``'s result."""
    with zipfile.ZipFile(path) as package:
        members = {name: package.read(name) for name in package.namelist()}
    edit(members)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as package:
        for name, data in members.items():
            package.writestr(name, data)
    return path


def with_paragraphs(*texts: str) -> Document:
    document = docx.Document()
    for text in texts:
        document.add_paragraph(text)
    return document


# --------------------------------------------------------------------------
# Paragraphs and runs
# --------------------------------------------------------------------------


def test_paragraphs_are_separated_by_one_blank_line_and_blank_ones_are_left_out(
    entrypoint: ModuleType, tmp_path: Path
) -> None:
    document = with_paragraphs("Erster Absatz.", "", "   \t ", "Zweiter Absatz.", f"{NBSP}")

    assert dump_of(entrypoint, document, tmp_path) == "Erster Absatz.\n\nZweiter Absatz."


def test_a_document_without_text_dumps_to_the_empty_string(
    entrypoint: ModuleType, tmp_path: Path
) -> None:
    document = with_paragraphs("", " ")

    assert dump_of(entrypoint, document, tmp_path) == ""


def test_headings_are_plain_paragraphs(entrypoint: ModuleType, tmp_path: Path) -> None:
    document = docx.Document()
    document.add_heading("Jahresbericht", level=0)
    document.add_heading("Überblick", level=1)
    document.add_paragraph("Einleitender Text.")
    document.add_heading("Details", level=3)

    assert dump_of(entrypoint, document, tmp_path) == (
        "Jahresbericht\n\nÜberblick\n\nEinleitender Text.\n\nDetails"
    )


def test_runs_are_concatenated_and_their_formatting_is_dropped(
    entrypoint: ModuleType, tmp_path: Path
) -> None:
    document = docx.Document()
    paragraph = document.add_paragraph("Ein ")
    paragraph.add_run("fetter").bold = True
    paragraph.add_run(" und ein ")
    paragraph.add_run("kursiver").italic = True
    paragraph.add_run(" Teil, ")
    both = paragraph.add_run("beides")
    both.bold = True
    both.italic = True
    paragraph.add_run(".")

    assert dump_of(entrypoint, document, tmp_path) == "Ein fetter und ein kursiver Teil, beides."


def test_a_hyperlink_contributes_its_text_and_never_its_target(
    entrypoint: ModuleType, tmp_path: Path
) -> None:
    document = docx.Document()
    paragraph = document.add_paragraph("Mehr auf der ")
    relationship = document.part.relate_to(
        "https://example.org/projekt", RELATIONSHIP_TYPE.HYPERLINK, is_external=True
    )
    hyperlink = OxmlElement("w:hyperlink", attrs={qn("r:id"): relationship})
    link_run = paragraph.add_run("Projektseite")
    link_run.element.addprevious(hyperlink)
    hyperlink.append(link_run.element)
    paragraph.add_run(", bitte.")

    text = dump_of(entrypoint, document, tmp_path)

    assert text == "Mehr auf der Projektseite, bitte."
    assert "example.org" not in text


def test_tabs_and_line_breaks_become_tab_and_newline_characters(
    entrypoint: ModuleType, tmp_path: Path
) -> None:
    document = docx.Document()
    paragraph = document.add_paragraph("Name:\tWert\nzweite Zeile")
    paragraph.add_run("dritte").add_break()
    paragraph.add_run("vierte Zeile")
    document.add_page_break()
    document.add_paragraph("Ende.")

    assert dump_of(entrypoint, document, tmp_path) == (
        "Name:\tWert\nzweite Zeiledritte\nvierte Zeile\n\nEnde."
    )


def test_text_passes_through_without_normalisation_or_escaping(
    entrypoint: ModuleType, tmp_path: Path
) -> None:
    texts = (
        f"Größenmaß: 5{NBSP}km, „Grüße“ und ‚Zitat‘ – Straße{NARROW_NBSP}1 {EMOJI}",
        "  # kein Titel, *nicht kursiv*, _auch nicht_ ",
        "| a | b |",
        "<b>&amp;</b> \\ [Text](ziel) `Code` 1. keine Liste",
        "Ünïcödé: ÄÖÜäöüß é ñ 中文 עברית …",
    )
    document = with_paragraphs(*texts)

    assert dump_of(entrypoint, document, tmp_path) == "\n\n".join(texts)


# --------------------------------------------------------------------------
# Tables, content controls, text boxes
# --------------------------------------------------------------------------


def test_a_table_is_flattened_to_its_cell_paragraphs_in_row_order(
    entrypoint: ModuleType, tmp_path: Path
) -> None:
    document = docx.Document()
    document.add_paragraph("Vor der Tabelle.")
    table = document.add_table(rows=3, cols=3)
    table.cell(0, 0).merge(table.cell(0, 1)).text = "Kopf A und B"
    table.cell(0, 2).text = "Kopf C"
    table.cell(1, 0).text = "Größe"
    table.cell(1, 1).text = "Wert"
    table.cell(1, 1).add_paragraph("zweite Zeile")
    table.cell(1, 2).merge(table.cell(2, 2)).text = "Spalte C"
    table.cell(2, 0).text = "Länge"
    table.cell(2, 1).text = f"5{NBSP}m"
    document.add_paragraph("Nach der Tabelle.")

    assert dump_of(entrypoint, document, tmp_path) == "\n\n".join(
        (
            "Vor der Tabelle.",
            "Kopf A und B",
            "Kopf C",
            "Größe",
            "Wert",
            "zweite Zeile",
            "Spalte C",
            "Länge",
            f"5{NBSP}m",
            "Nach der Tabelle.",
        )
    )


def test_a_nested_table_is_read_where_it_sits(entrypoint: ModuleType, tmp_path: Path) -> None:
    document = docx.Document()
    table = document.add_table(rows=1, cols=2)
    outer = table.cell(0, 0)
    outer.text = "außen"
    inner = outer.add_table(rows=1, cols=2)
    inner.cell(0, 0).text = "innen links"
    inner.cell(0, 1).text = "innen rechts"
    table.cell(0, 1).text = "daneben"

    assert dump_of(entrypoint, document, tmp_path) == (
        "außen\n\ninnen links\n\ninnen rechts\n\ndaneben"
    )


def test_a_content_control_is_read_where_it_sits(entrypoint: ModuleType, tmp_path: Path) -> None:
    document = with_paragraphs("Davor.")
    add_body_xml(
        document,
        f"<w:sdt {NAMESPACES}><w:sdtPr><w:alias w:val='Feld'/></w:sdtPr><w:sdtContent>"
        f"{paragraph_xml(run_xml(text_xml('Im Steuerelement.')))}</w:sdtContent></w:sdt>",
    )
    document.add_paragraph("Danach.")

    assert dump_of(entrypoint, document, tmp_path) == "Davor.\n\nIm Steuerelement.\n\nDanach."


def text_box(choice: str | None, fallback: str | None) -> str:
    """A run holding a text box as Word writes one: a shape, and a VML fallback."""
    branches = ""
    if choice is not None:
        branches += (
            '<mc:Choice Requires="wps"><w:drawing><wps:wsp><wps:txbx><w:txbxContent>'
            f"{paragraph_xml(run_xml(text_xml(choice)))}"
            "</w:txbxContent></wps:txbx></wps:wsp></w:drawing></mc:Choice>"
        )
    if fallback is not None:
        branches += (
            "<mc:Fallback><w:pict><v:shape><v:textbox><w:txbxContent>"
            f"{paragraph_xml(run_xml(text_xml(fallback)))}"
            "</w:txbxContent></v:textbox></v:shape></w:pict></mc:Fallback>"
        )
    return run_xml(f"<mc:AlternateContent>{branches}</mc:AlternateContent>")


@pytest.mark.parametrize(
    ("choice", "fallback", "boxed"),
    [
        ("Im Kasten.", "Ersatzdarstellung.", "Im Kasten."),
        (None, "Nur Ersatz.", "Nur Ersatz."),
        ("Nur Auswahl.", None, "Nur Auswahl."),
    ],
    ids=["choice-and-fallback", "fallback-only", "choice-only"],
)
def test_a_text_box_is_read_once_after_the_paragraph_that_anchors_it(
    entrypoint: ModuleType, tmp_path: Path, choice: str | None, fallback: str | None, boxed: str
) -> None:
    document = docx.Document()
    add_body_xml(
        document,
        paragraph_xml(
            run_xml(text_xml("Vor dem Kasten. "))
            + text_box(choice, fallback)
            + run_xml(text_xml("Nach dem Kasten."))
        ),
    )
    document.add_paragraph("Weiter.")

    assert dump_of(entrypoint, document, tmp_path) == (
        f"Vor dem Kasten. Nach dem Kasten.\n\n{boxed}\n\nWeiter."
    )


# --------------------------------------------------------------------------
# Run content that is not plain text
# --------------------------------------------------------------------------

REVISION = 'w:id="{}" w:author="Prüfer" w:date="2026-01-01T00:00:00Z"'


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        pytest.param(
            run_xml(text_xml("Trenn") + "<w:softHyphen/>" + text_xml("strich")),
            "Trennstrich",
            id="soft-hyphen-dropped",
        ),
        pytest.param(
            run_xml(text_xml("E") + "<w:noBreakHyphen/>" + text_xml("Mail")),
            "E\N{NON-BREAKING HYPHEN}Mail",
            id="no-break-hyphen",
        ),
        pytest.param(
            '<w:pPr><w:tabs><w:tab w:val="left" w:pos="2268"/></w:tabs></w:pPr>'
            + run_xml(text_xml("Name:") + "<w:tab/>" + text_xml("Wert")),
            "Name:\tWert",
            id="tab-stop-definitions-are-not-tabs",
        ),
        pytest.param(
            run_xml(text_xml("oben") + "<w:cr/>" + text_xml("unten")),
            "oben\nunten",
            id="carriage-return",
        ),
        pytest.param(
            run_xml(text_xml("Seite") + '<w:br w:type="page"/>' + text_xml("neu")),
            "Seite\nneu",
            id="page-break",
        ),
        pytest.param(
            run_xml("<w:t></w:t>") + run_xml(text_xml("nach leerem Text")),
            "nach leerem Text",
            id="empty-text",
        ),
        pytest.param(
            run_xml(text_xml("bleibt "))
            + f"<w:del {REVISION.format(1)}>{run_xml('<w:delText>gelöscht </w:delText>')}</w:del>"
            + f"<w:ins {REVISION.format(2)}>{run_xml(text_xml('eingefügt'))}</w:ins>",
            "bleibt eingefügt",
            id="tracked-deletion-and-insertion",
        ),
        pytest.param(
            run_xml(text_xml("A "))
            + f"<w:moveFrom {REVISION.format(3)}>{run_xml(text_xml('weg '))}</w:moveFrom>"
            + run_xml(text_xml("B "))
            + f"<w:moveTo {REVISION.format(4)}>{run_xml(text_xml('hin'))}</w:moveTo>",
            "A B hin",
            id="tracked-move",
        ),
        pytest.param(
            run_xml(text_xml("Seite "))
            + run_xml('<w:fldChar w:fldCharType="begin"/>')
            + run_xml('<w:instrText xml:space="preserve"> PAGE \\* MERGEFORMAT </w:instrText>')
            + run_xml('<w:fldChar w:fldCharType="separate"/>')
            + run_xml(text_xml("7"))
            + run_xml('<w:fldChar w:fldCharType="end"/>')
            + '<w:fldSimple w:instr=" NUMPAGES ">'
            + run_xml(text_xml(" von 9"))
            + "</w:fldSimple>",
            "Seite 7 von 9",
            id="field-results-without-instructions",
        ),
        pytest.param(
            run_xml(text_xml("Fußnote"))
            + reference_run("footnote", "1")
            + run_xml(text_xml(" und Endnote"))
            + reference_run("endnote", "1")
            + run_xml("<w:footnoteRef/><w:endnoteRef/><w:separator/><w:continuationSeparator/>"),
            "Fußnote und Endnote",
            id="reference-marks",
        ),
        pytest.param(
            run_xml('<w:sym w:font="Wingdings" w:char="F04A"/>' + text_xml("Symbol")),
            "Symbol",
            id="symbol-contributes-nothing",
        ),
    ],
)
def test_run_content(entrypoint: ModuleType, tmp_path: Path, content: str, expected: str) -> None:
    document = docx.Document()
    add_body_xml(document, paragraph_xml(content))

    assert dump_of(entrypoint, document, tmp_path) == expected


def test_a_paragraph_holding_only_deleted_text_is_left_out(
    entrypoint: ModuleType, tmp_path: Path
) -> None:
    document = with_paragraphs("Vorher.")
    add_body_xml(
        document,
        paragraph_xml(
            f"<w:del {REVISION.format(1)}>{run_xml('<w:delText>ganz weg</w:delText>')}</w:del>"
        ),
    )
    document.add_paragraph("Nachher.")

    assert dump_of(entrypoint, document, tmp_path) == "Vorher.\n\nNachher."


# --------------------------------------------------------------------------
# Footnotes, endnotes, headers and footers
# --------------------------------------------------------------------------


def document_with_notes() -> Document:
    document = docx.Document()
    add_body_xml(
        document,
        paragraph_xml(
            run_xml(text_xml("Text mit Fußnote"))
            + reference_run("footnote", "1")
            + run_xml(text_xml(" und Endnote."))
            + reference_run("endnote", "1")
        ),
    )
    add_notes_part(
        document,
        "footnote",
        notes_xml(
            "footnote",
            ("separator", run_xml("<w:separator/>") + run_xml(text_xml("TRENNER"))),
            ("continuationSeparator", run_xml(text_xml("FORTSETZUNG"))),
            (None, run_xml("<w:footnoteRef/>") + run_xml(text_xml(" Die Fußnote."))),
            ("continuationNotice", run_xml(text_xml("HINWEIS"))),
            (None, run_xml("<w:footnoteRef/>") + run_xml(text_xml(" Zweite Fußnote."))),
        ),
    )
    add_notes_part(
        document,
        "endnote",
        notes_xml(
            "endnote",
            ("separator", run_xml(text_xml("TRENNER"))),
            ("continuationSeparator", run_xml(text_xml("FORTSETZUNG"))),
            (None, run_xml("<w:endnoteRef/>") + run_xml(text_xml(" Die Endnote."))),
        ),
    )
    return document


def test_footnotes_then_endnotes_follow_the_body_without_separator_notes(
    entrypoint: ModuleType, tmp_path: Path
) -> None:
    document = document_with_notes()

    assert dump_of(entrypoint, document, tmp_path) == (
        "Text mit Fußnote und Endnote.\n\n Die Fußnote.\n\n Zweite Fußnote.\n\n Die Endnote."
    )


def test_headers_then_footers_follow_and_each_distinct_text_appears_once(
    entrypoint: ModuleType, tmp_path: Path
) -> None:
    document = with_paragraphs("Inhalt.")
    section = document.sections[0]
    section.different_first_page_header_footer = True
    section.header.paragraphs[0].text = "Kopfzeile: Entwurf"
    section.first_page_header.paragraphs[0].text = "Kopfzeile: Entwurf"
    section.footer.paragraphs[0].text = f"Fußzeile{NBSP}– vertraulich"
    section.footer.add_paragraph("Seite\t1")
    section.first_page_footer.paragraphs[0].text = "Kopfzeile: Entwurf"

    assert dump_of(entrypoint, document, tmp_path) == (
        f"Inhalt.\n\nKopfzeile: Entwurf\n\nFußzeile{NBSP}– vertraulich\n\nSeite\t1"
    )


def test_a_header_with_only_part_of_another_header_text_is_emitted_too(
    entrypoint: ModuleType, tmp_path: Path
) -> None:
    document = with_paragraphs("Inhalt.")
    section = document.sections[0]
    section.different_first_page_header_footer = True
    section.header.paragraphs[0].text = "Kopf"
    section.header.add_paragraph("zweite Kopfzeile")
    section.first_page_header.paragraphs[0].text = "Kopf"

    assert dump_of(entrypoint, document, tmp_path) == "Inhalt.\n\nKopf\n\nzweite Kopfzeile\n\nKopf"


def test_parts_are_read_in_order_body_footnotes_endnotes_headers_footers(
    entrypoint: ModuleType, tmp_path: Path
) -> None:
    document = document_with_notes()
    section = document.sections[0]
    section.footer.paragraphs[0].text = "Fuß"
    section.even_page_header.paragraphs[0].text = "Kopf gerade"
    section.header.paragraphs[0].text = "Kopf"

    assert dump_of(entrypoint, document, tmp_path) == "\n\n".join(
        (
            "Text mit Fußnote und Endnote.",
            " Die Fußnote.",
            " Zweite Fußnote.",
            " Die Endnote.",
            "Kopf gerade",
            "Kopf",
            "Fuß",
        )
    )


# --------------------------------------------------------------------------
# The package
# --------------------------------------------------------------------------


def rename_main_part(members: Members) -> None:
    """Move the main part to word/haupt.xml and leave a decoy at the conventional name."""
    members["word/haupt.xml"] = members.pop("word/document.xml")
    members["word/_rels/haupt.xml.rels"] = members.pop("word/_rels/document.xml.rels")
    members["_rels/.rels"] = members["_rels/.rels"].replace(b"word/document.xml", b"word/haupt.xml")
    members["[Content_Types].xml"] = members["[Content_Types].xml"].replace(
        b"/word/document.xml", b"/word/haupt.xml"
    )
    assert b"word/haupt.xml" in members["_rels/.rels"]
    members["word/document.xml"] = (
        f"<w:document {NAMESPACES}><w:body>"
        f"{paragraph_xml(run_xml(text_xml('Attrappe')))}</w:body></w:document>"
    ).encode()


def test_the_main_part_and_its_related_parts_are_found_through_relationships(
    entrypoint: ModuleType, tmp_path: Path
) -> None:
    document = document_with_notes()
    document.sections[0].header.paragraphs[0].text = "Kopf"
    path = rewrite(save(document, tmp_path / "input.docx"), rename_main_part)

    assert entrypoint.dump(path) == (
        "Text mit Fußnote und Endnote.\n\n Die Fußnote.\n\n Zweite Fußnote.\n\n Die Endnote."
        "\n\nKopf"
    )


def test_an_absolute_relationship_target_is_resolved(
    entrypoint: ModuleType, tmp_path: Path
) -> None:
    def absolute(members: Members) -> None:
        members["_rels/.rels"] = members["_rels/.rels"].replace(
            b'Target="word/document.xml"', b'Target="/word/document.xml"'
        )
        assert b'Target="/word/document.xml"' in members["_rels/.rels"]

    path = rewrite(save(with_paragraphs("Absolut."), tmp_path / "input.docx"), absolute)

    assert entrypoint.dump(path) == "Absolut."


def drop_package_relationships(members: Members) -> None:
    del members["_rels/.rels"]


def point_at_a_missing_part(members: Members) -> None:
    relationships = members["_rels/.rels"]
    members["_rels/.rels"] = relationships.replace(b"word/document.xml", b"word/fehlt.xml")
    assert members["_rels/.rels"] != relationships


def drop_main_part(members: Members) -> None:
    del members["word/document.xml"]


@pytest.mark.parametrize("edit", [drop_package_relationships, point_at_a_missing_part])
def test_without_a_usable_relationship_word_document_xml_is_the_main_part(
    entrypoint: ModuleType, tmp_path: Path, edit: Callable[[Members], None]
) -> None:
    path = rewrite(save(with_paragraphs("Rückfall."), tmp_path / "input.docx"), edit)

    assert entrypoint.dump(path) == "Rückfall."


def test_only_parts_related_to_the_main_part_are_read(
    entrypoint: ModuleType, tmp_path: Path
) -> None:
    def orphan_header(members: Members) -> None:
        members["word/header9.xml"] = (
            f"<w:hdr {NAMESPACES}>{paragraph_xml(run_xml(text_xml('Verwaist')))}</w:hdr>"
        ).encode()

    path = rewrite(save(with_paragraphs("Inhalt."), tmp_path / "input.docx"), orphan_header)

    assert entrypoint.dump(path) == "Inhalt."


def relate_from_main_part(members: Members, kind: str, target: str, *, external: bool) -> None:
    """Add a relationship of type ``kind`` to the main document part's relationships."""
    mode = ' TargetMode="External"' if external else ""
    relationship = (
        f'<Relationship Id="rIdTest" Target="{target}"{mode} Type='
        f'"http://schemas.openxmlformats.org/officeDocument/2006/relationships/{kind}"/>'
    )
    name = "word/_rels/document.xml.rels"
    members[name] = members[name].replace(
        b"</Relationships>", f"{relationship}</Relationships>".encode()
    )
    assert b"rIdTest" in members[name]


def test_an_external_relationship_never_names_a_part(
    entrypoint: ModuleType, tmp_path: Path
) -> None:
    def external_header(members: Members) -> None:
        members["word/header9.xml"] = (
            f"<w:hdr {NAMESPACES}>{paragraph_xml(run_xml(text_xml('Extern')))}</w:hdr>"
        ).encode()
        relate_from_main_part(members, "header", "header9.xml", external=True)

    path = rewrite(save(with_paragraphs("Inhalt."), tmp_path / "input.docx"), external_header)

    assert entrypoint.dump(path) == "Inhalt."


@pytest.mark.parametrize("kind", ["footnotes", "endnotes", "header", "footer"])
def test_a_relationship_to_a_missing_part_is_skipped(
    entrypoint: ModuleType, tmp_path: Path, kind: str
) -> None:
    def dangling(members: Members) -> None:
        relate_from_main_part(members, kind, f"fehlt-{kind}.xml", external=False)

    path = rewrite(save(with_paragraphs("Inhalt."), tmp_path / "input.docx"), dangling)

    assert entrypoint.dump(path) == "Inhalt."


def test_a_package_without_a_main_document_part_is_refused(
    entrypoint: ModuleType, tmp_path: Path
) -> None:
    path = rewrite(save(with_paragraphs("Weg."), tmp_path / "input.docx"), drop_main_part)

    with pytest.raises(entrypoint.DocxPackageError, match="no main document part"):
        entrypoint.dump(path)


def test_a_main_part_that_is_not_a_wordprocessingml_document_is_refused(
    entrypoint: ModuleType, tmp_path: Path
) -> None:
    def replace(members: Members) -> None:
        members["word/document.xml"] = b'<?xml version="1.0"?><workbook><sheet/></workbook>'

    path = rewrite(save(with_paragraphs("Weg."), tmp_path / "input.docx"), replace)

    with pytest.raises(entrypoint.DocxPackageError, match="not a WordprocessingML document"):
        entrypoint.dump(path)


@pytest.mark.parametrize(
    "data", [b"", b"PK\x03\x04 truncated", b"plain text that is not a package"]
)
def test_a_file_that_is_not_a_zip_package_is_refused(
    entrypoint: ModuleType, tmp_path: Path, data: bytes
) -> None:
    path = tmp_path / "input.docx"
    path.write_bytes(data)

    with pytest.raises(zipfile.BadZipFile):
        entrypoint.dump(path)


def test_a_main_part_that_is_not_well_formed_xml_is_refused(
    entrypoint: ModuleType, tmp_path: Path
) -> None:
    def break_xml(members: Members) -> None:
        members["word/document.xml"] = members["word/document.xml"][:-20]

    path = rewrite(save(with_paragraphs("Kaputt."), tmp_path / "input.docx"), break_xml)

    with pytest.raises(ParseError):
        entrypoint.dump(path)


# --------------------------------------------------------------------------
# Property
# --------------------------------------------------------------------------

ALPHABET = f"aZ09 .,;:!?-#*_|<>&\\\t\näöüÄÖÜß„“–…{NBSP}{NARROW_NBSP}{EMOJI}"


@settings(
    derandomize=True,
    deadline=None,
    max_examples=60,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)
@given(texts=st.lists(st.text(alphabet=ALPHABET, max_size=24), max_size=6))
def test_plain_paragraphs_dump_to_themselves(entrypoint: ModuleType, texts: list[str]) -> None:
    """Whatever python-docx writes as paragraphs comes back verbatim, blank ones left out.

    The fixture is shared by the examples on purpose: the module holds no state.
    """
    buffer = io.BytesIO()
    with_paragraphs(*texts).save(buffer)
    with zipfile.ZipFile(buffer) as package:
        dumped: str = entrypoint.dump_package(package)

    assert dumped == "\n\n".join(text for text in texts if text.strip())
