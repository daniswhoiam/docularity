"""Tables in the python-docx producer: geometry, spans, cell content and header rows.

Every document is read back with the independent reader in
``support.docx_text`` and compared with its tree node by node (grid positions,
spans, anchor content, empty continuation cells, header rows, borders); the
tests here add table-specific expectations on top.
"""

from __future__ import annotations

import io
from collections.abc import Sequence
from typing import Final

import docx
import pytest

from docularity.corpus.build import em, link, para, strong
from docularity.corpus.build import inlines as make_inlines
from docularity.corpus.producers import PythonDocxProducer
from docularity.corpus.tree import (
    Block,
    CellBlock,
    DocTree,
    ListBlock,
    ListItem,
    Table,
    TableCell,
    TableRow,
    inline_text,
)
from support.docx_text import (
    DocxPackage,
    DocxParagraph,
    DocxTable,
    assert_matches_tree,
    read_package,
    table_layout,
)

PRODUCER: Final = PythonDocxProducer()

type Layout = Sequence[Sequence[str | TableCell]]


def cell(value: str = "", *, rows: int = 1, cols: int = 1, header: bool = False) -> TableCell:
    return TableCell(inlines=make_inlines([value]), rowspan=rows, colspan=cols, is_header=header)


def block_cell(*blocks: CellBlock, rows: int = 1, cols: int = 1) -> TableCell:
    return TableCell(blocks=blocks, rowspan=rows, colspan=cols)


def table(rows: Layout) -> Table:
    return Table(
        type="table",
        rows=tuple(
            TableRow(cells=tuple(cell(c) if isinstance(c, str) else c for c in row)) for row in rows
        ),
    )


def tree_of(*blocks: Block) -> DocTree:
    return DocTree(schema_version="1", blocks=blocks)


def render(tree: DocTree) -> DocxPackage:
    package = read_package(PRODUCER.render(tree))
    assert_matches_tree(tree, package)
    return package


def only_table(package: DocxPackage) -> DocxTable:
    (found,) = [block for block in package.body if isinstance(block, DocxTable)]
    return found


def test_a_simple_table() -> None:
    package = render(
        tree_of(
            para("Preisliste"),
            table(
                [["Artikel", "Menge", "Preis"], ["Äpfel", "2 kg", "3,50 €"], ["Birnen", "1 kg", ""]]
            ),
        )
    )
    found = only_table(package)
    assert found.grid_columns == 3
    assert [[c.paragraphs[0].text for c in row.cells] for row in found.rows] == [
        ["Artikel", "Menge", "Preis"],
        ["Äpfel", "2 kg", "3,50 €"],
        ["Birnen", "1 kg", ""],
    ]
    assert found.style_id == "TableGrid"
    assert found.bordered


SPAN_LAYOUTS: Final[dict[str, Layout]] = {
    "one-cell": [["allein"]],
    "colspan-at-the-left-edge": [[cell("A", cols=2), "B"], ["C", "D", "E"]],
    "colspan-at-the-right-edge": [["A", cell("B", cols=2)], ["C", "D", "E"]],
    "full-width-row": [[cell("Titelzeile", cols=3)], ["a", "b", "c"], ["d", "e", "f"]],
    "rowspan-in-the-first-column": [[cell("A", rows=3), "B"], ["C"], ["D"]],
    "rowspan-at-the-bottom-edge": [["A", "B", "C"], ["D", cell("E", rows=2), "F"], ["G", "H"]],
    "rowspan-in-the-last-column": [["A", cell("B", rows=2)], ["C"], ["D", "E"]],
    "full-height-column": [["a", cell("Mitte", rows=3), "b"], ["c", "d"], ["e", "f"]],
    "two-by-two-in-the-middle": [
        ["a", "b", "c", "d"],
        ["e", cell("2x2", rows=2, cols=2), "f"],
        ["g", "h"],
        ["i", "j", "k", "l"],
    ],
    "two-by-two-at-the-bottom-right": [["a", "b", "c"], ["d", cell("Ecke", rows=2, cols=2)], ["e"]],
    "two-by-two-at-the-top-left": [[cell("Ecke", rows=2, cols=2), "a"], ["b"], ["c", "d", "e"]],
    "colspans-side-by-side": [
        [cell("A", cols=2), cell("B", cols=2)],
        ["a", "b", "c", "d"],
    ],
    "rowspans-side-by-side": [
        [cell("A", rows=2), cell("B", rows=2), "x"],
        ["y"],
        ["a", "b", "c"],
    ],
    "row-of-only-continuation-cells": [
        [cell("A", rows=2), cell("B", rows=2), cell("C", rows=2)],
        [],
        ["a", "b", "c"],
    ],
    "the-whole-table-merged": [[cell("Alles", rows=2, cols=2)], []],
    "staircase": [
        [cell("A", cols=2), "B", "C"],
        ["D", cell("E", cols=2), "F"],
        ["G", "H", cell("I", cols=2)],
    ],
    "merges-next-to-merges": [
        [cell("A", rows=2, cols=2), cell("B", cols=2)],
        [cell("C", rows=2), "y"],
        ["D", "E", "z"],
    ],
    "empty-anchor-and-empty-cells": [[cell("", cols=2), ""], ["", "x", ""]],
}


@pytest.mark.parametrize("name", SPAN_LAYOUTS)
def test_span_layouts(name: str) -> None:
    block = table(SPAN_LAYOUTS[name])
    package = render(tree_of(para("Vorher"), block, para("Nachher")))
    layout = table_layout(only_table(package))
    grid = block.grid()
    assert len(layout.cells) == len(grid.cells)
    assert len(layout.continuations) == sum(placed.cell.rowspan - 1 for placed in grid.cells)
    for continuation in layout.continuations:
        assert [p.text for p in continuation.paragraphs] == [""]
        assert continuation.paragraphs[0].runs == ()


@pytest.mark.parametrize("name", SPAN_LAYOUTS)
def test_python_docx_sees_the_same_grid(name: str) -> None:
    """python-docx resolves spans itself: every covered position yields its anchor's text."""
    block = table(SPAN_LAYOUTS[name])
    document = docx.Document(io.BytesIO(PRODUCER.render(tree_of(block))))
    (rendered,) = document.tables
    grid = block.grid()
    expected = [[""] * grid.n_cols for _ in range(grid.n_rows)]
    for placed in grid.cells:
        for row in range(placed.row, placed.row + placed.cell.rowspan):
            for col in range(placed.col, placed.col + placed.cell.colspan):
                expected[row][col] = inline_text(placed.cell.inlines or ())
    assert [
        [rendered.cell(row, col).text for col in range(grid.n_cols)] for row in range(grid.n_rows)
    ] == expected


def test_cells_with_several_paragraphs_and_lists() -> None:
    bullets = ListBlock(
        type="list",
        ordered=False,
        items=(
            ListItem(
                inlines=make_inlines(["Akku"]),
                sublists=(
                    ListBlock(
                        type="list",
                        ordered=True,
                        items=(
                            ListItem(inlines=make_inlines(["laden"])),
                            ListItem(inlines=make_inlines(["prüfen"])),
                        ),
                    ),
                ),
            ),
            ListItem(inlines=make_inlines(["Kabel"])),
        ),
    )
    block = Table(
        type="table",
        rows=(
            TableRow(cells=(cell("Bauteil", header=True), cell("Hinweise", header=True))),
            TableRow(
                cells=(
                    cell("Gerät"),
                    block_cell(
                        para("Vor dem ", strong("ersten"), " Einsatz:"),
                        bullets,
                        para("Siehe ", link("https://example.org/h", em("Handbuch")), "."),
                    ),
                )
            ),
            TableRow(cells=(block_cell(para("zwei"), para("Absätze"), cols=2),)),
        ),
    )
    package = render(tree_of(block))
    hints = table_layout(only_table(package)).cells[3]
    assert [p.text for p in hints.paragraphs] == [
        "Vor dem ersten Einsatz:",
        "Akku",
        "laden",
        "prüfen",
        "Kabel",
        "Siehe Handbuch.",
    ]
    levels = [None if p.numbering is None else p.numbering.level for p in hints.paragraphs]
    assert levels == [None, 0, 1, 1, 0, None]


def test_an_empty_cell_is_one_empty_paragraph() -> None:
    package = render(tree_of(table([["", "x"]])))
    empty = only_table(package).rows[0].cells[0]
    assert len(empty.paragraphs) == 1
    assert empty.paragraphs[0].runs == ()


def _header_flags(package: DocxPackage) -> list[bool]:
    return [row.is_header for row in only_table(package).rows]


def test_a_row_of_header_cells_is_a_header_row() -> None:
    tree = tree_of(
        table(
            [
                [cell("Name", header=True), cell("Wert", header=True)],
                [cell("Zeile", header=True), "1"],
                ["a", "b"],
            ]
        )
    )
    assert _header_flags(render(tree)) == [True, False, False]


def test_header_cells_are_not_bolded() -> None:
    package = render(tree_of(table([[cell("Kopf", header=True)], ["Inhalt"]])))
    (run,) = only_table(package).rows[0].cells[0].paragraphs[0].runs
    assert not run.bold


def test_a_header_cell_spanning_two_rows_makes_both_header_rows() -> None:
    tree = tree_of(
        table(
            [
                [cell("Gruppe", rows=2, header=True), cell("Jahr", cols=2, header=True)],
                [cell("2025", header=True), cell("2026", header=True)],
                ["a", "1", "2"],
            ]
        )
    )
    assert _header_flags(render(tree)) == [True, True, False]


def test_a_body_cell_reaching_into_a_row_keeps_it_from_being_a_header_row() -> None:
    tree = tree_of(
        table(
            [
                [cell("Gruppe", rows=2), cell("Jahr", header=True)],
                [cell("2026", header=True)],
            ]
        )
    )
    assert _header_flags(render(tree)) == [False, False]


def test_adjacent_tables_are_kept_apart_by_an_empty_paragraph() -> None:
    package = render(tree_of(table([["a"]]), table([["b"]]), table([["c"]])))
    kinds = [type(block).__name__ for block in package.body]
    assert kinds == ["DocxTable", "DocxParagraph", "DocxTable", "DocxParagraph", "DocxTable"]
    separators = [block for block in package.body if isinstance(block, DocxParagraph)]
    assert all(p.runs == () and p.style_id is None for p in separators)


def test_a_table_may_open_and_close_the_document() -> None:
    package = render(tree_of(table([["erste"]]), para("Mitte"), table([["letzte"]])))
    assert isinstance(package.body[0], DocxTable)
    assert isinstance(package.body[-1], DocxTable)


def test_a_wide_and_long_table() -> None:
    rows = [[f"Z{r}S{c} Größe" for c in range(8)] for r in range(30)]
    package = render(tree_of(table(rows)))
    found = only_table(package)
    assert found.grid_columns == 8
    assert len(found.rows) == 30
