"""Lists in the python-docx producer: real numbering, levels, kinds and restarts.

Every document is read back with the independent reader in
``support.docx_text`` and compared with its tree node by node; the tests here
add the list-specific expectations on top.
"""

from __future__ import annotations

import io
import zipfile
from typing import Final
from xml.etree import ElementTree

import docx
import pytest

from docularity.corpus.build import em, heading, link, para, strong
from docularity.corpus.build import inlines as make_inlines
from docularity.corpus.producers import PythonDocxProducer
from docularity.corpus.tree import (
    MAX_LIST_DEPTH,
    Block,
    DocTree,
    ListBlock,
    ListItem,
)
from support.docx_text import (
    DocxPackage,
    DocxParagraph,
    assert_matches_tree,
    iter_paragraphs,
    list_labels,
    read_package,
)

PRODUCER: Final = PythonDocxProducer()
W: Final = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def item(text: str | ListItem, *sublists: ListBlock) -> ListItem:
    if isinstance(text, ListItem):
        return text
    return ListItem(inlines=make_inlines([text]), sublists=sublists)


def ul(*items: ListItem | str) -> ListBlock:
    return ListBlock(type="list", ordered=False, items=tuple(item(i) for i in items))


def ol(*items: ListItem | str) -> ListBlock:
    return ListBlock(type="list", ordered=True, items=tuple(item(i) for i in items))


def tree_of(*blocks: Block) -> DocTree:
    return DocTree(schema_version="1", blocks=blocks)


def render(tree: DocTree) -> DocxPackage:
    package = read_package(PRODUCER.render(tree))
    assert_matches_tree(tree, package)
    return package


def list_paragraphs(package: DocxPackage) -> list[DocxParagraph]:
    return [p for p in iter_paragraphs(package.body) if p.numbering is not None]


def labels(package: DocxPackage) -> list[str]:
    return [label for _, label in list_labels(package, scope="num")]


def test_a_flat_bulleted_list() -> None:
    package = render(tree_of(ul("Äpfel", "Birnen", "Kürbis")))
    items = list_paragraphs(package)
    assert [p.text for p in items] == ["Äpfel", "Birnen", "Kürbis"]
    numbering = [p.numbering for p in items if p.numbering is not None]
    assert len({level.num_id for level in numbering}) == 1
    assert all(level.is_bullet and level.level == 0 for level in numbering)


def test_a_flat_numbered_list_counts_from_one() -> None:
    package = render(tree_of(ol("Erstens", "Zweitens", "Drittens")))
    assert labels(package) == ["1.", "2.", "3."]


def test_the_number_is_never_typed_into_the_text() -> None:
    package = render(tree_of(ol("Punkt"), ul("Punkt")))
    assert [p.text for p in list_paragraphs(package)] == ["Punkt", "Punkt"]


def test_adjacent_lists_are_separate_and_both_restart() -> None:
    package = render(tree_of(ol("a", "b"), ol("c", "d", "e"), para("Zwischentext"), ol("f")))
    items = list_paragraphs(package)
    num_ids = [p.numbering.num_id for p in items if p.numbering]
    assert num_ids[0] == num_ids[1] != num_ids[2] == num_ids[3] == num_ids[4] != num_ids[5]
    assert num_ids[0] != num_ids[5]
    assert labels(package) == ["1.", "2.", "1.", "2.", "3.", "1."]


def test_a_bulleted_list_between_numbered_lists_does_not_continue_them() -> None:
    package = render(tree_of(ol("a", "b"), ul("x"), ol("c")))
    shown = labels(package)
    assert shown[:2] == ["1.", "2."]
    assert shown[3] == "1."


def test_sublists_are_one_level_deeper_and_keep_their_own_kind() -> None:
    tree = tree_of(
        ol(
            item(
                "Vorbereitung", ul(item("Räume buchen", ol("Anfrage", "Bestätigung")), "Catering")
            ),
            item("Durchführung", ol("Begrüßung", "Vortrag")),
            "Nachbereitung",
        )
    )
    package = render(tree)
    shown = [
        (p.text, p.numbering.level, p.numbering.is_bullet)
        for p in list_paragraphs(package)
        if p.numbering is not None
    ]
    assert shown == [
        ("Vorbereitung", 0, False),
        ("Räume buchen", 1, True),
        ("Anfrage", 2, False),
        ("Bestätigung", 2, False),
        ("Catering", 1, True),
        ("Durchführung", 0, False),
        ("Begrüßung", 1, False),
        ("Vortrag", 1, False),
        ("Nachbereitung", 0, False),
    ]
    assert [label for label in labels(package) if label[0].isdigit()] == [
        "1.",
        "1.",
        "2.",
        "2.",
        "1.",
        "2.",
        "3.",
    ]


def test_an_ordered_sublist_under_a_bulleted_item_and_the_reverse() -> None:
    package = render(tree_of(ul(item("Punkt", ol("eins", "zwei"))), ol(item("Schritt", ul("x")))))
    kinds = [
        (p.numbering.level, p.numbering.is_bullet)
        for p in list_paragraphs(package)
        if p.numbering is not None
    ]
    assert kinds == [(0, True), (1, False), (1, False), (0, False), (1, True)]


def test_sibling_sublists_under_one_item_each_restart() -> None:
    package = render(tree_of(ul(item("Termine", ol("a", "b"), ol("c", "d")))))
    assert labels(package)[1:] == ["1.", "2.", "1.", "2."]


def test_sublists_of_consecutive_items_restart_and_the_parent_continues() -> None:
    package = render(tree_of(ol(item("eins", ol("a", "b")), item("zwei", ol("c")), "drei")))
    assert labels(package) == ["1.", "1.", "2.", "2.", "1.", "3."]


def _nested(depth: int, *, ordered: bool) -> ListBlock:
    """``depth`` lists inside one another, alternating their kind level by level."""
    block = ListBlock(
        type="list", ordered=ordered == (depth % 2 == 1), items=(item(f"Ebene {depth}"),)
    )
    for level in range(depth - 1, 0, -1):
        block = ListBlock(
            type="list",
            ordered=ordered == (level % 2 == 1),
            items=(item(f"Ebene {level}", block),),
        )
    return block


@pytest.mark.parametrize("ordered", [True, False])
def test_lists_nest_to_the_tree_limit_on_word_levels(ordered: bool) -> None:
    assert MAX_LIST_DEPTH == 9
    package = render(tree_of(_nested(MAX_LIST_DEPTH, ordered=ordered)))
    levels = [p.numbering.level for p in list_paragraphs(package) if p.numbering]
    assert levels == list(range(9))


def test_list_items_carry_inline_formatting() -> None:
    tree = tree_of(
        ul(
            ListItem(
                inlines=make_inlines(
                    [
                        strong("Wichtig:"),
                        " bitte ",
                        em("bis Freitag"),
                        " auf ",
                        link("https://example.org/f", "der Seite"),
                        " melden.",
                    ]
                )
            ),
            "schlicht",
        ),
        heading(1, "Danach"),
    )
    render(tree)


def test_list_paragraphs_use_the_list_paragraph_style() -> None:
    package = render(tree_of(ol("a", item("b", ul("c")))))
    assert {p.style_name for p in list_paragraphs(package)} == {"List Paragraph"}


def test_every_list_has_numbering_on_all_nine_levels() -> None:
    data = PRODUCER.render(tree_of(ol("a"), ul("b")))
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        numbering = ElementTree.fromstring(archive.read("word/numbering.xml"))
    package = read_package(data)
    used = {p.numbering.abstract_num_id for p in list_paragraphs(package) if p.numbering}
    assert len(used) == 2
    for abstract in numbering.iter(f"{W}abstractNum"):
        if int(abstract.get(f"{W}abstractNumId", "")) in used:
            assert [lvl.get(f"{W}ilvl") for lvl in abstract.iter(f"{W}lvl")] == [
                str(level) for level in range(9)
            ]


def test_labels_do_not_depend_on_how_a_reader_scopes_counters() -> None:
    tree = tree_of(ol("a", "b"), ol("c"), ol(item("d", ol("e"))), para("Text"), ol("f"))
    package = render(tree)
    assert labels(package) == [label for _, label in list_labels(package, scope="abstract")]


def test_python_docx_reads_the_list_paragraphs_back() -> None:
    data = PRODUCER.render(tree_of(para("Vorher"), ul("eins", "zwei"), para("Nachher")))
    document = docx.Document(io.BytesIO(data))
    assert [p.text for p in document.paragraphs] == ["Vorher", "eins", "zwei", "Nachher"]
