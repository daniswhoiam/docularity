"""Whole documents through the python-docx producer: every node type at once.

* a property test: every tree the strategy in ``support.trees`` builds renders
  and reads back (with the independent reader) to the same text and structure;
* determinism: byte-identical output on a second render, for a deep copy, and
  in fresh processes under different ``PYTHONHASHSEED`` values;
* mutation tests for the comparison itself: a package changed in one of the
  ways a broken producer could change it must fail the comparison, so a green
  comparison means something.
"""

from __future__ import annotations

import hashlib
import io
import os
import re
import subprocess
import sys
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Final

import pytest
from hypothesis import HealthCheck, given, settings

from docularity.corpus.build import em, fn_ref, heading, link, para, strong
from docularity.corpus.build import inlines as make_inlines
from docularity.corpus.producers import PythonDocxProducer
from docularity.corpus.tree import (
    DocTree,
    Footnote,
    ListBlock,
    ListItem,
    Region,
    RenderHints,
    Table,
    TableCell,
    TableRow,
)
from docularity.corpus.zipdet import FIXED_DATE_TIME
from support.docx_text import DocxReadError, assert_matches_tree, read_package
from support.trees import doc_trees

PRODUCER: Final = PythonDocxProducer()


def _cell(text: str, *, rows: int = 1, cols: int = 1, header: bool = False) -> TableCell:
    return TableCell(inlines=make_inlines([text]), rowspan=rows, colspan=cols, is_header=header)


def _items(*texts: str, sublists: tuple[ListBlock, ...] = ()) -> tuple[ListItem, ...]:
    *first, last = texts
    return (
        *(ListItem(inlines=make_inlines([text])) for text in first),
        ListItem(inlines=make_inlines([last]), sublists=sublists),
    )


#: A small report that uses every node type of the tree at once.
REPORT: Final = DocTree(
    schema_version="1",
    blocks=(
        heading(1, "Jahresbericht 2025"),
        para("Der Umsatz stieg um 12\u00a0% ", fn_ref("umsatz"), "– mehr als „erwartet“."),
        heading(2, "Maßnahmen"),
        ListBlock(
            type="list",
            ordered=True,
            items=_items(
                "Neue Filiale in Köln",
                "Schulungen",
                sublists=(
                    ListBlock(
                        type="list",
                        ordered=False,
                        items=_items("Tabellenkalkulation", "Datenschutz", "Erste Hilfe 🚑"),
                    ),
                ),
            ),
        ),
        para(
            strong("Ergebnis:"), " siehe ", link("https://example.org/bericht", em("Anhang")), "."
        ),
        Table(
            type="table",
            rows=(
                TableRow(
                    cells=(
                        _cell("Region", rows=2, header=True),
                        _cell("Umsatz", cols=2, header=True),
                    )
                ),
                TableRow(cells=(_cell("2024", header=True), _cell("2025", header=True))),
                TableRow(
                    cells=(
                        _cell("Nord"),
                        _cell("1,2 Mio. €"),
                        TableCell(inlines=make_inlines(["1,4 Mio. €", fn_ref("schaetzung")])),
                    )
                ),
                TableRow(cells=(_cell("Süd"), _cell("keine Angabe", cols=2))),
            ),
        ),
        Table(type="table", rows=(TableRow(cells=(_cell("Anhang"),)),)),
        heading(2, "Ausblick"),
        para("The outlook for 2026 is cautious but stable."),
    ),
    footnotes=(
        Footnote(type="footnote", id="umsatz", blocks=(para("Bereinigt um Sondereffekte."),)),
        Footnote(
            type="footnote",
            id="schaetzung",
            blocks=(para("Vorläufige Zahl."), para("Endgültig im ", em("Mai"), ".")),
        ),
    ),
    regions=(
        Region(type="region", kind="header", blocks=(para("Muster AG – intern"),)),
        Region(type="region", kind="header", blocks=(para("Muster AG"), para("Jahresbericht"))),
        Region(type="region", kind="header", blocks=(para("Gerade Seite"),)),
        Region(type="region", kind="footer", blocks=(para("Vertraulich"),)),
        Region(type="region", kind="footer", blocks=(para("Titelblatt"),)),
    ),
    render=RenderHints(title_style=True),
)


def test_a_report_with_every_node_type() -> None:
    assert_matches_tree(REPORT, read_package(PRODUCER.render(REPORT)))


@settings(max_examples=150, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(tree=doc_trees())
def test_every_valid_tree_renders_and_reads_back(tree: DocTree) -> None:
    assert_matches_tree(tree, read_package(PRODUCER.render(tree)))


# --------------------------------------------------------------------------
# Package hygiene and determinism
# --------------------------------------------------------------------------


def test_the_package_is_canonical() -> None:
    with zipfile.ZipFile(io.BytesIO(PRODUCER.render(REPORT))) as archive:
        infos = archive.infolist()
        names = archive.namelist()
    assert {info.date_time for info in infos} == {FIXED_DATE_TIME}
    assert {info.compress_type for info in infos} == {zipfile.ZIP_STORED}
    assert names[0] == "[Content_Types].xml"
    assert {"word/footnotes.xml", "word/header1.xml", "word/footer1.xml"} <= set(names)


def test_rendering_twice_and_rendering_a_copy_give_identical_bytes() -> None:
    first = PRODUCER.render(REPORT)
    assert PRODUCER.render(REPORT) == first
    assert PythonDocxProducer().render(REPORT.model_copy(deep=True)) == first
    reloaded = DocTree.model_validate_json(REPORT.model_dump_json())
    assert PRODUCER.render(reloaded) == first


_SUBPROCESS_SCRIPT: Final = """
import hashlib, sys
from pathlib import Path
from docularity.corpus.producers import get_producer
from docularity.corpus.tree import DocTree

producer = get_producer("python-docx")
for line in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines():
    print(hashlib.sha256(producer.render(DocTree.model_validate_json(line))).hexdigest())
"""


def _sample_trees() -> list[DocTree]:
    found: list[DocTree] = []

    @settings(max_examples=6, database=None)
    @given(tree=doc_trees())
    def collect(tree: DocTree) -> None:
        found.append(tree)

    collect()
    return [REPORT, *found]


def test_rendering_is_identical_across_processes_and_hash_seeds(tmp_path: Path) -> None:
    trees = _sample_trees()
    source = tmp_path / "trees.jsonl"
    source.write_text("\n".join(tree.model_dump_json() for tree in trees), encoding="utf-8")
    expected = [hashlib.sha256(PRODUCER.render(tree)).hexdigest() for tree in trees]
    for hash_seed in ("0", "1", "4242"):
        completed = subprocess.run(
            [sys.executable, "-c", _SUBPROCESS_SCRIPT, str(source)],
            capture_output=True,
            text=True,
            env=dict(os.environ, PYTHONHASHSEED=hash_seed),
            cwd=tmp_path,
            check=True,
            timeout=300,
        )
        assert completed.stdout.split() == expected


# --------------------------------------------------------------------------
# The comparison fires on broken packages
# --------------------------------------------------------------------------


def _rewrite(data: bytes, part: str, change: Callable[[str], str]) -> bytes:
    output = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(data)) as source,
        zipfile.ZipFile(output, "w") as target,
    ):
        for info in source.infolist():
            content = source.read(info)
            if info.filename == part:
                changed = change(content.decode("utf-8"))
                assert changed != content.decode("utf-8"), f"the mutation did not apply to {part}"
                content = changed.encode("utf-8")
            target.writestr(info.filename, content)
    return output.getvalue()


def _once(pattern: str, replacement: str) -> Callable[[str], str]:
    return lambda xml: re.sub(pattern, replacement, xml, count=1)


_TYPED_RUN: Final = '<w:r><w:t xml:space="preserve">{}</w:t></w:r>'
_PAGE_FIELD: Final = '<w:fldSimple w:instr="PAGE">' + _TYPED_RUN.format("1") + "</w:fldSimple>"

MUTATIONS: Final[dict[str, tuple[str, Callable[[str], str]]]] = {
    "a typed footnote number": (
        "word/footnotes.xml",
        _once(r"(<w:footnoteRef/></w:r>)", r"\1" + _TYPED_RUN.format("1 ")),
    ),
    "the space after a footnote's mark dropped": (
        "word/footnotes.xml",
        _once(r"(<w:footnoteRef/></w:r>)" + re.escape(_TYPED_RUN.format(" ")), r"\1"),
    ),
    "a second space after a footnote's mark": (
        "word/footnotes.xml",
        _once(r"(<w:footnoteRef/></w:r>)", r"\1" + _TYPED_RUN.format(" ")),
    ),
    "the space after a footnote's mark in bold": (
        "word/footnotes.xml",
        _once(
            r"(<w:footnoteRef/></w:r>)<w:r>(<w:t xml:space=\"preserve\"> </w:t>)",
            r"\1<w:r><w:rPr><w:b/></w:rPr>\2",
        ),
    ),
    "a footnote reference dropped": (
        "word/document.xml",
        _once(
            r"<w:r><w:rPr><w:rStyle w:val=\"FootnoteReference\"/></w:rPr>"
            r"<w:footnoteReference w:id=\"1\"/></w:r>",
            "",
        ),
    ),
    "a vertical merge undone": ("word/document.xml", _once(r"<w:vMerge/>", "")),
    "text in a continuation cell": (
        "word/document.xml",
        _once(r"(<w:vMerge/></w:tcPr>)<w:p/>", r"\1<w:p>" + _TYPED_RUN.format("Nord") + "</w:p>"),
    ),
    "a list item without numbering": (
        "word/document.xml",
        _once(r"<w:numPr>.*?</w:numPr>", ""),
    ),
    "a typed list number": (
        "word/document.xml",
        _once(r"(<w:numPr>.*?</w:numPr></w:pPr>)", r"\1" + _TYPED_RUN.format("1. ")),
    ),
    "a page number field in the footer": (
        "word/footer1.xml",
        _once(r"(</w:pPr>)", r"\1" + _PAGE_FIELD),
    ),
    "hidden text": (
        "word/document.xml",
        _once(
            r"(</w:p>)",
            r'<w:r><w:rPr><w:vanish/></w:rPr><w:t xml:space="preserve">x</w:t></w:r>\1',
        ),
    ),
    "the first-page setting dropped": ("word/document.xml", _once(r"<w:titlePg/>", "")),
    "the even-page setting dropped": ("word/settings.xml", _once(r"<w:evenAndOddHeaders/>", "")),
    "adjacent tables joined": ("word/document.xml", _once(r"(</w:tbl>)<w:p/>(<w:tbl>)", r"\1\2")),
    "a header row flag dropped": (
        "word/document.xml",
        _once(r"<w:trPr><w:tblHeader/></w:trPr>", ""),
    ),
}


@pytest.mark.parametrize("name", MUTATIONS)
def test_the_comparison_catches(name: str) -> None:
    part, change = MUTATIONS[name]
    broken = _rewrite(PRODUCER.render(REPORT), part, change)
    with pytest.raises((AssertionError, DocxReadError)):
        assert_matches_tree(REPORT, read_package(broken))


def test_two_lists_sharing_numbering_are_caught() -> None:
    tree = DocTree(
        schema_version="1",
        blocks=(
            ListBlock(type="list", ordered=True, items=_items("a", "b")),
            para("Zwischen"),
            ListBlock(type="list", ordered=True, items=_items("c")),
        ),
    )
    data = PRODUCER.render(tree)
    num_ids = re.findall(r'<w:numId w:val="(\d+)"/>', _part(data, "word/document.xml"))
    assert len(set(num_ids)) == 2
    first, second = num_ids[0], num_ids[-1]
    broken = _rewrite(
        data,
        "word/document.xml",
        lambda xml: xml.replace(f'<w:numId w:val="{second}"/>', f'<w:numId w:val="{first}"/>'),
    )
    with pytest.raises(AssertionError):
        assert_matches_tree(tree, read_package(broken))


def _part(data: bytes, name: str) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return archive.read(name).decode("utf-8")
