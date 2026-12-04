"""The XML the python-docx producer writes sits where ECMA-376 puts it.

WordprocessingML is mostly sequences: ``w:abstractNum`` before every
``w:num``, ``w:footnotePr`` before ``w:compat`` in the settings, ``w:numPr``
right after ``w:pStyle``, ``w:titlePg`` after ``w:cols``. Word processors
reject or silently repair packages that break these sequences, and the
independent reader in ``support.docx_text`` finds elements by name, so it
cannot see a misplaced one. These tests check the order of the children of
every container the producer writes into, against sequences transcribed from
the ECMA-376 Part 1 schema, using nothing but :mod:`zipfile` and
:mod:`xml.etree`.
"""

from __future__ import annotations

import io
import zipfile
from collections.abc import Iterator, Sequence
from typing import Final
from xml.etree import ElementTree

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
from support.trees import doc_trees

PRODUCER: Final = PythonDocxProducer()

W: Final = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
M: Final = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
SL: Final = "{http://schemas.openxmlformats.org/schemaLibrary/2006/main}"


def _w(*names: str) -> tuple[str, ...]:
    return tuple(W + name for name in names)


_RUN_PROPERTIES: Final = _w(
    "ins",
    "del",
    "moveFrom",
    "moveTo",
    "rStyle",
    "rFonts",
    "b",
    "bCs",
    "i",
    "iCs",
    "caps",
    "smallCaps",
    "strike",
    "dstrike",
    "outline",
    "shadow",
    "emboss",
    "imprint",
    "noProof",
    "snapToGrid",
    "vanish",
    "webHidden",
    "color",
    "spacing",
    "w",
    "kern",
    "position",
    "sz",
    "szCs",
    "highlight",
    "u",
    "effect",
    "bdr",
    "shd",
    "fitText",
    "vertAlign",
    "rtl",
    "cs",
    "em",
    "lang",
    "eastAsianLayout",
    "specVanish",
    "oMath",
    "rPrChange",
)

_PARAGRAPH_PROPERTIES: Final = _w(
    "pStyle",
    "keepNext",
    "keepLines",
    "pageBreakBefore",
    "framePr",
    "widowControl",
    "numPr",
    "suppressLineNumbers",
    "pBdr",
    "shd",
    "tabs",
    "suppressAutoHyphens",
    "kinsoku",
    "wordWrap",
    "overflowPunct",
    "topLinePunct",
    "autoSpaceDE",
    "autoSpaceDN",
    "bidi",
    "adjustRightInd",
    "snapToGrid",
    "spacing",
    "ind",
    "contextualSpacing",
    "mirrorIndents",
    "suppressOverlap",
    "jc",
    "textDirection",
    "textAlignment",
    "textboxTightWrap",
    "outlineLvl",
    "divId",
    "cnfStyle",
    "rPr",
    "sectPr",
    "pPrChange",
)

_SETTINGS: Final = (
    *_w(
        "writeProtection",
        "view",
        "zoom",
        "removePersonalInformation",
        "removeDateAndTime",
        "doNotDisplayPageBoundaries",
        "displayBackgroundShape",
        "printPostScriptOverText",
        "printFractionalCharacterWidth",
        "printFormsData",
        "embedTrueTypeFonts",
        "embedSystemFonts",
        "saveSubsetFonts",
        "saveFormsData",
        "mirrorMargins",
        "alignBordersAndEdges",
        "bordersDoNotSurroundHeader",
        "bordersDoNotSurroundFooter",
        "gutterAtTop",
        "hideSpellingErrors",
        "hideGrammaticalErrors",
        "activeWritingStyle",
        "proofState",
        "formsDesign",
        "attachedTemplate",
        "linkStyles",
        "stylePaneFormatFilter",
        "stylePaneSortMethod",
        "documentType",
        "mailMerge",
        "revisionView",
        "trackRevisions",
        "doNotTrackMoves",
        "doNotTrackFormatting",
        "documentProtection",
        "autoFormatOverride",
        "styleLockTheme",
        "styleLockQFSet",
        "defaultTabStop",
        "autoHyphenation",
        "consecutiveHyphenLimit",
        "hyphenationZone",
        "doNotHyphenateCaps",
        "showEnvelope",
        "summaryLength",
        "clickAndTypeStyle",
        "defaultTableStyle",
        "evenAndOddHeaders",
        "bookFoldRevPrinting",
        "bookFoldPrinting",
        "bookFoldPrintingSheets",
        "drawingGridHorizontalSpacing",
        "drawingGridVerticalSpacing",
        "displayHorizontalDrawingGridEvery",
        "displayVerticalDrawingGridEvery",
        "doNotUseMarginsForDrawingGridOrigin",
        "drawingGridHorizontalOrigin",
        "drawingGridVerticalOrigin",
        "doNotShadeFormData",
        "noPunctuationKerning",
        "characterSpacingControl",
        "printTwoOnOne",
        "strictFirstAndLastChars",
        "noLineBreaksAfter",
        "noLineBreaksBefore",
        "savePreviewPicture",
        "doNotValidateAgainstSchema",
        "saveInvalidXml",
        "ignoreMixedContent",
        "alwaysShowPlaceholderText",
        "doNotDemarcateInvalidXml",
        "saveXmlDataOnly",
        "useXSLTWhenSaving",
        "saveThroughXslt",
        "showXMLTags",
        "alwaysMergeEmptyNamespace",
        "updateFields",
        "hdrShapeDefaults",
        "footnotePr",
        "endnotePr",
        "compat",
        "docVars",
        "rsids",
    ),
    M + "mathPr",
    *_w(
        "attachedSchema",
        "themeFontLang",
        "clrSchemeMapping",
        "doNotIncludeSubdocsInStats",
        "doNotAutoCompressPictures",
        "forceUpgrade",
        "captions",
        "readModeInkLockDown",
        "smartTagType",
    ),
    SL + "schemaLibrary",
    *_w("shapeDefaults", "doNotEmbedSmartTags", "decimalSymbol", "listSeparator"),
)

_SECTION: Final = (
    W + "headerReference",
    W + "footerReference",
    *_w(
        "footnotePr",
        "endnotePr",
        "type",
        "pgSz",
        "pgMar",
        "paperSrc",
        "pgBorders",
        "lnNumType",
        "pgNumType",
        "cols",
        "formProt",
        "vAlign",
        "noEndnote",
        "titlePg",
        "textDirection",
        "bidi",
        "rtlGutter",
        "docGrid",
        "printerSettings",
        "sectPrChange",
    ),
)

#: Header and footer references may come in any order among themselves.
_SAME_RANK: Final = {W + "footerReference": W + "headerReference"}

#: Container -> the order its children must follow. A child of the WordprocessingML
#: namespace that is not listed is an error; children of extension namespaces
#: (``w14:`` and the like) are not ordered by the base schema and are skipped.
SEQUENCES: Final[dict[str, tuple[str, ...]]] = {
    W + "numbering": _w("numPicBullet", "abstractNum", "num", "numIdMacAtCleanup"),
    W + "abstractNum": _w(
        "nsid", "multiLevelType", "tmpl", "name", "styleLink", "numStyleLink", "lvl"
    ),
    W + "lvl": _w(
        "start",
        "numFmt",
        "lvlRestart",
        "pStyle",
        "isLgl",
        "suff",
        "lvlText",
        "lvlPicBulletId",
        "legacy",
        "lvlJc",
        "pPr",
        "rPr",
    ),
    W + "num": _w("abstractNumId", "lvlOverride"),
    W + "settings": _SETTINGS,
    W + "footnotePr": _w("pos", "numFmt", "numStart", "numRestart", "footnote"),
    W + "sectPr": _SECTION,
    W + "pPr": _PARAGRAPH_PROPERTIES,
    W + "rPr": _RUN_PROPERTIES,
    W + "styles": _w("docDefaults", "latentStyles", "style"),
    W + "style": _w(
        "name",
        "aliases",
        "basedOn",
        "next",
        "link",
        "autoRedefine",
        "hidden",
        "uiPriority",
        "semiHidden",
        "unhideWhenUsed",
        "qFormat",
        "locked",
        "personal",
        "personalCompose",
        "personalReply",
        "rsid",
        "pPr",
        "rPr",
        "tblPr",
        "trPr",
        "tcPr",
        "tblStylePr",
    ),
    W + "tbl": _w("tblPr", "tblGrid", "tr"),
    W + "tblPr": _w(
        "tblStyle",
        "tblpPr",
        "tblOverlap",
        "bidiVisual",
        "tblStyleRowBandSize",
        "tblStyleColBandSize",
        "tblW",
        "jc",
        "tblCellSpacing",
        "tblInd",
        "tblBorders",
        "shd",
        "tblLayout",
        "tblCellMar",
        "tblLook",
        "tblCaption",
        "tblDescription",
        "tblPrChange",
    ),
    W + "tr": _w("tblPrEx", "trPr", "tc"),
    W + "tcPr": _w(
        "cnfStyle",
        "tcW",
        "gridSpan",
        "hMerge",
        "vMerge",
        "tcBorders",
        "shd",
        "noWrap",
        "tcMar",
        "textDirection",
        "tcFitText",
        "vAlign",
        "hideMark",
        "headers",
        "cellIns",
        "cellDel",
        "cellMerge",
        "tcPrChange",
    ),
}

#: Containers whose properties element must come first and whose last child
#: must be a paragraph (a story ends with a paragraph mark).
_PROPERTIES_FIRST: Final = {W + "p": W + "pPr", W + "r": W + "rPr", W + "tc": W + "tcPr"}

#: The parts the producer writes into; the template's other parts are left as they come.
STORY_AND_SETTINGS_PARTS: Final = ("document", "numbering", "settings", "styles", "footnotes")


def _parts(data: bytes) -> Iterator[tuple[str, ElementTree.Element]]:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for name in archive.namelist():
            directory, _, base = name.rpartition("/")
            stem = base.removesuffix(".xml")
            if directory == "word" and (
                stem in STORY_AND_SETTINGS_PARTS or stem.startswith(("header", "footer"))
            ):
                yield name, ElementTree.fromstring(archive.read(name))


def _sequence_errors(element: ElementTree.Element, order: Sequence[str]) -> list[str]:
    errors: list[str] = []
    last = -1
    for child in element:
        tag = _SAME_RANK.get(child.tag, child.tag)
        if tag not in order:
            if tag.startswith(W):
                errors.append(f"{element.tag} holds an unexpected {child.tag}")
            continue
        rank = order.index(tag)
        if rank < last:
            errors.append(f"{element.tag}: {child.tag} comes after {order[last]}")
        last = max(last, rank)
    return errors


def order_errors(data: bytes) -> list[str]:
    """Every child of a checked container that is out of schema order, by part."""
    errors: list[str] = []
    for name, root in _parts(data):
        for element in root.iter():
            order = SEQUENCES.get(element.tag)
            if order is not None:
                errors += [f"{name}: {error}" for error in _sequence_errors(element, order)]
            properties = _PROPERTIES_FIRST.get(element.tag)
            if properties is not None:
                children = list(element)
                found = [index for index, child in enumerate(children) if child.tag == properties]
                if found not in ([], [0]):
                    errors.append(f"{name}: {properties} is not the first child of {element.tag}")
                if element.tag == W + "tc" and (not children or children[-1].tag != W + "p"):
                    errors.append(f"{name}: a table cell does not end with a paragraph")
            if element.tag == W + "body":
                tags = [child.tag for child in element]
                if tags[-1:] != [W + "sectPr"] or tags.count(W + "sectPr") != 1:
                    errors.append(f"{name}: the body does not end with its one sectPr")
    return errors


def _items(*texts: str, sublists: tuple[ListBlock, ...] = ()) -> tuple[ListItem, ...]:
    *first, last = texts
    return (
        *(ListItem(inlines=make_inlines([text])) for text in first),
        ListItem(inlines=make_inlines([last]), sublists=sublists),
    )


def _cell(text: str, *, rows: int = 1, cols: int = 1, header: bool = False) -> TableCell:
    return TableCell(inlines=make_inlines([text]), rowspan=rows, colspan=cols, is_header=header)


#: Every node type, every page slot and both settings the producer writes.
EVERYTHING: Final = DocTree(
    schema_version="1",
    blocks=(
        heading(1, "Betriebsanleitung", fn_ref("titel")),
        para("Vor dem ", strong("ersten"), " Einsatz ", link("https://example.org/a", em("lesen"))),
        ListBlock(
            type="list",
            ordered=True,
            items=_items(
                "Gerät auspacken",
                "Akku laden",
                sublists=(ListBlock(type="list", ordered=False, items=_items("rot", "grün")),),
            ),
        ),
        Table(
            type="table",
            rows=(
                TableRow(cells=(_cell("Teil", rows=2, header=True), _cell("Maße", header=True))),
                TableRow(cells=(_cell("cm", header=True),)),
                TableRow(
                    cells=(
                        TableCell(
                            blocks=(
                                para("Deckel", fn_ref("deckel")),
                                ListBlock(type="list", ordered=True, items=_items("a", "b")),
                            )
                        ),
                        _cell("12"),
                    )
                ),
            ),
        ),
        Table(type="table", rows=(TableRow(cells=(_cell("Anhang"),)),)),
    ),
    footnotes=(
        Footnote(type="footnote", id="titel", blocks=(para("Ausgabe 2026."), para("Zweiter."))),
        Footnote(type="footnote", id="deckel", blocks=(para("Ersatzteil Nr. 7"),)),
    ),
    regions=(
        Region(type="region", kind="header", blocks=(para("Kopf"),)),
        Region(type="region", kind="header", blocks=(para("Titelseite"),)),
        Region(type="region", kind="header", blocks=(para("Gerade"),)),
        Region(type="region", kind="footer", blocks=(para("Fuß"),)),
        Region(type="region", kind="footer", blocks=(para("Erste"),)),
        Region(type="region", kind="footer", blocks=(para("Gerade Fußzeile"),)),
    ),
    render=RenderHints(title_style=True),
)


def test_a_document_with_everything_follows_the_schema_order() -> None:
    assert order_errors(PRODUCER.render(EVERYTHING)) == []


@settings(max_examples=40, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(tree=doc_trees())
def test_every_valid_tree_follows_the_schema_order(tree: DocTree) -> None:
    assert order_errors(PRODUCER.render(tree)) == []


def _moved(data: bytes, part: str, tag: str, *, to_end: bool) -> bytes:
    """``data`` with the first ``tag`` child under ``part``'s root moved to the end or start."""
    output = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(data)) as source,
        zipfile.ZipFile(output, "w") as target,
    ):
        for info in source.infolist():
            content = source.read(info)
            if info.filename == part:
                root = ElementTree.fromstring(content)
                parent = next(e for e in root.iter() if any(c.tag == tag for c in e))
                child = next(c for c in parent if c.tag == tag)
                parent.remove(child)
                if to_end:
                    parent.append(child)
                else:
                    parent.insert(0, child)
                content = ElementTree.tostring(root)
            target.writestr(info.filename, content)
    return output.getvalue()


def test_the_order_check_fires() -> None:
    data = PRODUCER.render(EVERYTHING)
    for part, tag, to_end in (
        ("word/numbering.xml", W + "abstractNum", True),
        ("word/settings.xml", W + "footnotePr", True),
        ("word/settings.xml", W + "evenAndOddHeaders", True),
        ("word/document.xml", W + "numPr", False),
        ("word/document.xml", W + "titlePg", False),
        ("word/document.xml", W + "tcPr", True),
        ("word/styles.xml", W + "style", False),
    ):
        assert order_errors(_moved(data, part, tag, to_end=to_end)), (part, tag)
