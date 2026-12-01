"""The ODT writer: a valid package that holds exactly its tree, the same bytes every time.

The file is read back here with the standard library and the white space rules
of ODF 1.3 (Part 3, §6.1.2), independently of the writer's own code. Trees are
chosen by what they contain, never by their index.
"""

from __future__ import annotations

import io
import re
import zipfile
from collections.abc import Callable, Iterator
from xml.etree import ElementTree

import pytest

from docularity.corpus.categories import CATEGORY_ORDER
from docularity.corpus.generator import build_tree
from docularity.corpus.producers.base import UnsupportedNodeError
from docularity.corpus.producers.odt import MIMETYPE, text_content, write_odt
from docularity.corpus.tree import (
    DocTree,
    Footnote,
    FootnoteRef,
    Heading,
    ListBlock,
    Paragraph,
    RenderHints,
    Table,
    TableCell,
    TableRow,
    Text,
    cell_blocks,
    inline_text,
    iter_inline_runs,
    iter_inlines,
)

SEED = 2026
OFFICE = "{urn:oasis:names:tc:opendocument:xmlns:office:1.0}"
TEXT = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
TABLE = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"
STYLE = "{urn:oasis:names:tc:opendocument:xmlns:style:1.0}"
XML_ID = "{http://www.w3.org/XML/1998/namespace}id"


def trees() -> Iterator[DocTree]:
    for category in CATEGORY_ORDER:
        for index in range(3):
            yield build_tree(SEED, category, index)[0]


def tree_where(test: Callable[[DocTree], bool]) -> DocTree:
    for index in range(25):
        for category in CATEGORY_ORDER:
            tree = build_tree(SEED, category, index)[0]
            if test(tree):
                return tree
    raise LookupError("no generated tree has this feature")


def parts(data: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return {info.filename: archive.read(info) for info in archive.infolist()}


def content(tree: DocTree) -> ElementTree.Element:
    return ElementTree.fromstring(parts(write_odt(tree))["content.xml"])


def styles(tree: DocTree) -> ElementTree.Element:
    return ElementTree.fromstring(parts(write_odt(tree))["styles.xml"])


# ---------------------------------------------------------------------------
# Reading ODF text the way the specification says
# ---------------------------------------------------------------------------


def odf_text(paragraph: ElementTree.Element) -> str:
    """What a paragraph shows (§6.1.2): white space in character data collapses, a
    ``text:s`` is its spaces, leading white space goes; notes are not the paragraph's."""
    out: list[str] = []

    def data(value: str | None) -> None:
        for char in value or "":
            if char not in " \t\r\n":
                out.append(char)
            elif out and out[-1] != " ":
                out.append(" ")

    def walk(element: ElementTree.Element) -> None:
        data(element.text)
        for child in element:
            if child.tag == f"{TEXT}s":
                out.extend(" " * int(child.get(f"{TEXT}c", "1")))
            elif child.tag == f"{TEXT}note":
                pass
            else:
                walk(child)
            data(child.tail)

    walk(paragraph)
    return "".join(out)


def body_paragraphs(root: ElementTree.Element) -> list[ElementTree.Element]:
    """Every text:p and text:h of the body, notes excluded, in document order."""
    found: list[ElementTree.Element] = []

    def walk(element: ElementTree.Element) -> None:
        for child in element:
            if child.tag in {f"{TEXT}p", f"{TEXT}h"}:
                found.append(child)
            elif child.tag != f"{TEXT}note":
                walk(child)

    office_text = root.find(f"{OFFICE}body/{OFFICE}text")
    assert office_text is not None
    walk(office_text)
    return found


def tree_paragraph_texts(tree: DocTree) -> list[str]:
    """The text of every paragraph the tree's body shows, in document order."""
    texts: list[str] = []

    def list_texts(block: ListBlock) -> None:
        for item in block.items:
            texts.append(inline_text(item.inlines))
            for sublist in item.sublists:
                list_texts(sublist)

    previous_table = False
    for block in tree.blocks:
        if isinstance(block, Table) and previous_table:
            texts.append("")
        previous_table = isinstance(block, Table)
        if isinstance(block, Heading | Paragraph):
            texts.append(inline_text(block.inlines))
        elif isinstance(block, ListBlock):
            list_texts(block)
        else:
            grid = block.grid()
            for placed in grid.cells:
                blocks = cell_blocks(placed.cell)
                if not blocks:
                    texts.append("")
                for inner in blocks:
                    if isinstance(inner, Paragraph):
                        texts.append(inline_text(inner.inlines))
                    else:
                        list_texts(inner)
    return texts


# ---------------------------------------------------------------------------
# The package
# ---------------------------------------------------------------------------


def test_the_package_starts_with_its_mimetype_stored() -> None:
    """Part 2, §3.3: ``mimetype`` first, uncompressed, without extra fields."""
    data = write_odt(next(trees()))
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        first = archive.infolist()[0]
        assert first.filename == "mimetype"
        assert first.compress_type == zipfile.ZIP_STORED
        assert first.extra == b""
        assert archive.read(first) == MIMETYPE.encode()
        names = [info.filename for info in archive.infolist()]
    assert data[30:38] == b"mimetype"
    assert names == [
        "mimetype",
        "META-INF/manifest.xml",
        "content.xml",
        "styles.xml",
        "meta.xml",
        "settings.xml",
    ]


def test_every_part_is_well_formed_and_listed_in_the_manifest() -> None:
    for tree in trees():
        found = parts(write_odt(tree))
        manifest = ElementTree.fromstring(found["META-INF/manifest.xml"])
        listed = {
            entry.get("{urn:oasis:names:tc:opendocument:xmlns:manifest:1.0}full-path")
            for entry in manifest
        }
        assert listed == {
            "/",
            *(name for name in found if name not in {"mimetype", "META-INF/manifest.xml"}),
        }
        for name, data in found.items():
            if name.endswith(".xml"):
                ElementTree.fromstring(data)


def test_equal_trees_give_equal_bytes_and_others_other_bytes() -> None:
    written = [write_odt(tree) for tree in trees()]
    again = [write_odt(tree) for tree in trees()]
    assert written == again
    assert len(set(written)) == len(written)


def test_no_time_or_host_is_written() -> None:
    found = parts(write_odt(next(trees())))
    meta = found["meta.xml"].decode()
    assert "2026-01-01T00:00:00" in meta
    assert "docularity" in meta
    with zipfile.ZipFile(io.BytesIO(write_odt(next(trees())))) as archive:
        assert {info.date_time for info in archive.infolist()} == {(1980, 1, 1, 0, 0, 0)}


# ---------------------------------------------------------------------------
# Text
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "written"),
    [
        ("a b", "a b"),
        (" a", "<text:s/>a"),
        ("a ", "a<text:s/>"),
        ("a  b", 'a<text:s text:c="2"/>b'),
        (" ", "<text:s/>"),
        ("a & <b>", "a &amp; &lt;b&gt;"),
        ("a b", "a b"),
    ],
)
def test_spaces_that_white_space_processing_would_touch_are_written_as_elements(
    value: str, written: str
) -> None:
    assert text_content(value) == written


def test_every_body_paragraph_shows_exactly_its_tree_text() -> None:
    """Read with the specification's white space rules, every paragraph is its tree text."""
    for tree in trees():
        shown = [odf_text(paragraph) for paragraph in body_paragraphs(content(tree))]
        assert shown == tree_paragraph_texts(tree)


def test_text_full_of_spaces_survives() -> None:
    tree = DocTree.model_validate(
        {
            "schema_version": "1",
            "blocks": [
                {
                    "type": "paragraph",
                    "inlines": [
                        {"type": "text", "text": "  two  spaces "},
                        {"type": "strong", "inlines": [{"type": "text", "text": " bold "}]},
                        {"type": "text", "text": " end  "},
                    ],
                }
            ],
        }
    )
    (paragraph,) = body_paragraphs(content(tree))
    assert odf_text(paragraph) == "  two  spaces  bold  end  "


# ---------------------------------------------------------------------------
# Structure
# ---------------------------------------------------------------------------


def test_headings_carry_their_level_and_the_title_its_style() -> None:
    titled = tree_where(lambda tree: tree.render.title_style)
    plain = tree_where(
        lambda tree: (
            not tree.render.title_style
            and any(isinstance(block, Heading) and block.level > 1 for block in tree.blocks)
        )
    )
    for tree in (titled, plain):
        shown = [
            (element.tag, element.get(f"{TEXT}style-name"), element.get(f"{TEXT}outline-level"))
            for element in body_paragraphs(content(tree))
            if element.tag == f"{TEXT}h" or element.get(f"{TEXT}style-name") == "Title"
        ]
        wanted: list[tuple[str, str, str | None]] = []
        for block in tree.blocks:
            if not isinstance(block, Heading):
                continue
            if tree.render.title_style and block.level == 1:
                wanted.append((f"{TEXT}p", "Title", None))
            else:
                level = block.level - 1 if tree.render.title_style else block.level
                wanted.append((f"{TEXT}h", f"Heading_20_{level}", str(level)))
        assert shown == wanted


def _list_items(root: ElementTree.Element) -> list[tuple[str, int, str]]:
    """(list style, depth, text) of every list paragraph, in document order."""
    items: list[tuple[str, int, str]] = []

    def walk(element: ElementTree.Element, style: str | None, depth: int) -> None:
        for child in element:
            if child.tag == f"{TEXT}list":
                own = child.get(f"{TEXT}style-name")
                walk(child, own if own is not None else style, depth + 1)
            elif child.tag == f"{TEXT}list-item":
                walk(child, style, depth)
            elif child.tag == f"{TEXT}p" and style is not None:
                items.append((style, depth - 1, odf_text(child)))
            elif child.tag != f"{TEXT}note":
                walk(child, style, depth)

    walk(root, None, 0)
    return items


def test_every_list_has_a_style_of_its_own_and_every_item_its_depth() -> None:
    """Nested lists are written as lists of their own at their depth, right after their
    item, so each is numbered or bulleted as itself; an interrupted list continues."""
    tree = tree_where(
        lambda tree: any(
            isinstance(block, ListBlock) and any(len(item.sublists) > 1 for item in block.items)
            for block in tree.blocks
        )
    )
    root = content(tree)
    wanted: list[tuple[int, int, str]] = []
    ordered: dict[int, bool] = {}

    def walk(block: ListBlock, depth: int) -> None:
        number = len(ordered) + 1
        ordered[number] = block.ordered
        for item in block.items:
            wanted.append((number, depth, inline_text(item.inlines)))
            for sublist in item.sublists:
                walk(sublist, depth + 1)

    for block in tree.blocks:
        if isinstance(block, ListBlock):
            walk(block, 0)
    shown = _list_items(root)
    assert [(depth, text) for _, depth, text in shown] == [
        (depth, text) for _, depth, text in wanted
    ]
    assert [int(style.removeprefix("L")) for style, _, _ in shown] == [
        number for number, _, _ in wanted
    ]
    for list_style in root.iter(f"{TEXT}list-style"):
        number = int(list_style.get(f"{STYLE}name", "L0").removeprefix("L"))
        kinds = {child.tag for child in list_style}
        assert kinds == {
            f"{TEXT}list-level-style-number"
            if ordered[number]
            else f"{TEXT}list-level-style-bullet"
        }
    ids = {element.get(XML_ID) for element in root.iter(f"{TEXT}list") if element.get(XML_ID)}
    continued = {
        element.get(f"{TEXT}continue-list")
        for element in root.iter(f"{TEXT}list")
        if element.get(f"{TEXT}continue-list")
    }
    assert continued
    assert continued <= ids


def test_tables_have_their_grid_spans_and_header_rows() -> None:
    tree = tree_where(
        lambda tree: any(
            isinstance(block, Table)
            and any(
                cell.rowspan > 1 or cell.colspan > 1 for row in block.rows for cell in row.cells
            )
            for block in tree.blocks
        )
    )
    tables = list(content(tree).iter(f"{TABLE}table"))
    blocks = [block for block in tree.blocks if isinstance(block, Table)]
    assert len(tables) == len(blocks)
    for element, block in zip(tables, blocks, strict=True):
        grid = block.grid()
        rows = list(element.iter(f"{TABLE}table-row"))
        assert len(rows) == grid.n_rows
        for row in rows:
            assert len([cell for cell in row if cell.tag.endswith("table-cell")]) == grid.n_cols
        anchors = [
            (
                int(cell.get(f"{TABLE}number-rows-spanned", "1")),
                int(cell.get(f"{TABLE}number-columns-spanned", "1")),
            )
            for row in rows
            for cell in row
            if cell.tag == f"{TABLE}table-cell"
        ]
        assert anchors == [(placed.cell.rowspan, placed.cell.colspan) for placed in grid.cells]
        head = element.find(f"{TABLE}table-header-rows")
        header_rows = 0 if head is None else len(list(head))
        leading = 0
        for row in block.rows:
            if not all(cell.is_header for cell in row.cells):
                break
            leading += 1
        assert header_rows <= leading


def test_a_header_row_group_never_cuts_through_a_span() -> None:
    """A header cell reaching into the body keeps its rows out of the header group."""
    cell = TableCell(inlines=(Text(type="text", text="h"),), is_header=True)
    spanning = TableCell(inlines=(Text(type="text", text="s"),), rowspan=2, is_header=True)
    body = TableCell(inlines=(Text(type="text", text="b"),))
    tree = DocTree(
        schema_version="1",
        blocks=(
            Table(
                type="table",
                rows=(
                    TableRow(cells=(spanning, cell)),
                    TableRow(cells=(body,)),
                ),
            ),
        ),
    )
    assert content(tree).find(f".//{TABLE}table-header-rows") is None


def test_footnotes_sit_at_their_reference_with_one_space_after_the_mark() -> None:
    tree = tree_where(lambda tree: len(tree.footnotes) >= 2)
    notes = list(content(tree).iter(f"{TEXT}note"))
    assert [note.findtext(f"{TEXT}note-citation") for note in notes] == [
        str(number) for number in range(1, len(tree.footnotes) + 1)
    ]
    order = [inline.id for block in tree.blocks for inline in _refs(block)]
    by_id = {footnote.id: footnote for footnote in tree.footnotes}
    for note, identifier in zip(notes, order, strict=True):
        paragraphs = note.findall(f"{TEXT}note-body/{TEXT}p")
        texts = [odf_text(paragraph) for paragraph in paragraphs]
        wanted = [inline_text(block.inlines) for block in by_id[identifier].blocks]
        assert texts == [" " + wanted[0], *wanted[1:]]


def _refs(block: Heading | Paragraph | ListBlock | Table) -> Iterator[FootnoteRef]:
    for run in iter_inline_runs((block,)):
        for inline in iter_inlines(run):
            if isinstance(inline, FootnoteRef):
                yield inline


def test_regions_fill_the_page_slots_in_order() -> None:
    tree = tree_where(lambda tree: sum(region.kind == "header" for region in tree.regions) == 3)
    master = styles(tree).find(f".//{STYLE}master-page")
    assert master is not None
    for kind in ("header", "footer"):
        regions = [region for region in tree.regions if region.kind == kind]
        slots = (f"{STYLE}{kind}", f"{STYLE}{kind}-first", f"{STYLE}{kind}-left")
        for index, slot in enumerate(slots):
            element = master.find(slot)
            if index < len(regions):
                assert element is not None
                texts = [odf_text(paragraph) for paragraph in element.findall(f"{TEXT}p")]
                assert texts == [inline_text(block.inlines) for block in regions[index].blocks]
            elif regions:
                assert element is not None, "a slot of a kind with regions is written blank"
                assert [odf_text(p) for p in element.findall(f"{TEXT}p")] == [""]


def test_formatting_in_headers_uses_styles_of_the_styles_part() -> None:
    """Automatic styles are seen only by the part that defines them (Part 3, §3.15.3)."""
    root = styles(tree_where(lambda tree: bool(tree.regions)))
    names = {element.get(f"{STYLE}name") for element in root.iter(f"{STYLE}style")}
    used = {element.get(f"{TEXT}style-name") for element in root.iter(f"{TEXT}span")}
    assert used <= names


# ---------------------------------------------------------------------------
# Refusals
# ---------------------------------------------------------------------------


def _with_footnotes(refs: list[str], footnotes: list[str]) -> DocTree:
    """A tree built without validation, as a forged ground truth could be."""
    inlines = [Text(type="text", text="x")] + [
        FootnoteRef(type="footnote_ref", id=ref) for ref in refs
    ]
    return DocTree.model_construct(
        schema_version="1",
        blocks=(Paragraph.model_construct(type="paragraph", inlines=tuple(inlines)),),
        footnotes=tuple(
            Footnote.model_construct(
                type="footnote",
                id=name,
                blocks=(Paragraph(type="paragraph", inlines=(Text(type="text", text="n"),)),),
            )
            for name in footnotes
        ),
        regions=(),
        render=RenderHints(),
    )


@pytest.mark.parametrize(
    ("refs", "footnotes", "message"),
    [
        (["a", "a"], ["a"], "more than once"),
        (["b"], ["a"], "unknown footnote"),
        ([], ["a"], "never referenced"),
        (["a"], ["a", "a"], "unique"),
    ],
)
def test_footnotes_that_do_not_resolve_once_are_refused(
    refs: list[str], footnotes: list[str], message: str
) -> None:
    with pytest.raises(UnsupportedNodeError, match=message):
        write_odt(_with_footnotes(refs, footnotes))


def test_the_writer_reads_no_hint_that_changes_content() -> None:
    """``render`` hints change styles only: the text of a titled tree is the same."""
    tree = tree_where(lambda tree: tree.render.title_style)
    untitled = tree.model_copy(
        update={"render": tree.render.model_copy(update={"title_style": False})}
    )
    shown = [odf_text(p) for p in body_paragraphs(content(tree))]
    assert shown == [odf_text(p) for p in body_paragraphs(content(untitled))]
    assert re.search(r"Heading_20_\d", parts(write_odt(tree))["content.xml"].decode())
