"""Document tags describe the finished tree: every structural feature it really has."""

from __future__ import annotations

from typing import Final, Literal

import pytest

from docularity.corpus.build import fn_ref, heading, para
from docularity.corpus.build import inlines as make_inlines
from docularity.corpus.categories.base import document_tags, references_after_digits
from docularity.corpus.categories.prose import build_prose
from docularity.corpus.content.stress import EMOJI, contains_pictograph
from docularity.corpus.tree import (
    Block,
    DocTree,
    Footnote,
    FootnoteRef,
    ListBlock,
    ListItem,
    Region,
    RenderHints,
    Table,
    TableCell,
    TableRow,
)
from docularity.rng import Rng

GERMAN: Final = "Das Team hat den Bericht über die Inventur vorgelegt und ist zufrieden."
ENGLISH: Final = "The team has presented its report on the inventory and is happy."

STRUCTURE: Final = frozenset(
    {
        "feature:lists",
        "feature:ordered-lists",
        "feature:nested-lists",
        "feature:tables",
        "feature:merged-cells",
        "feature:footnotes",
        "feature:header",
        "feature:footer",
        "feature:title-style",
    }
)


def tree_of(
    *blocks: Block,
    footnotes: tuple[Footnote, ...] = (),
    regions: tuple[Region, ...] = (),
    title_style: bool = False,
) -> DocTree:
    return DocTree(
        schema_version="1",
        blocks=(para(GERMAN), *blocks),
        footnotes=footnotes,
        regions=regions,
        render=RenderHints(title_style=title_style),
    )


def structure(tree: DocTree) -> set[str]:
    return set(document_tags(tree)) & STRUCTURE


def items(*texts: str, sublists: tuple[ListBlock, ...] = ()) -> tuple[ListItem, ...]:
    *first, last = texts
    return (
        *(ListItem(inlines=make_inlines([text])) for text in first),
        ListItem(inlines=make_inlines([last]), sublists=sublists),
    )


def bullets(*texts: str, sublists: tuple[ListBlock, ...] = ()) -> ListBlock:
    return ListBlock(type="list", ordered=False, items=items(*texts, sublists=sublists))


def numbers(*texts: str, sublists: tuple[ListBlock, ...] = ()) -> ListBlock:
    return ListBlock(type="list", ordered=True, items=items(*texts, sublists=sublists))


def cell(text: str = "", *, rows: int = 1, cols: int = 1) -> TableCell:
    return TableCell(inlines=make_inlines([text]), rowspan=rows, colspan=cols)


def table(*rows: tuple[TableCell, ...]) -> Table:
    return Table(type="table", rows=tuple(TableRow(cells=row) for row in rows))


def region(kind: Literal["header", "footer"]) -> Region:
    return Region(type="region", kind=kind, blocks=(para(ENGLISH),))


#: The tags of prose documents 0 to 4 for seed 2026, pinned when the structural
#: tags were introduced: the prose category's output must not change within a
#: generator version. Re-pinned for generator 0.3.0 (ADR 0024: sentences are
#: dealt per document), which changed document 4.
PROSE_2026: Final = (
    ("feature:emphasis", "feature:markdown-chars", "feature:strong", "lang:en", "length:short"),
    (
        "feature:emoji",
        "feature:emphasis",
        "feature:headings",
        "feature:links",
        "feature:markdown-chars",
        "feature:strong",
        "lang:en",
        "length:short",
    ),
    (
        "feature:emoji",
        "feature:headings",
        "feature:markdown-chars",
        "feature:nbsp",
        "feature:typographic-quotes",
        "lang:en",
        "length:medium",
    ),
    (
        "feature:emoji",
        "feature:emphasis",
        "feature:headings",
        "feature:markdown-chars",
        "feature:nbsp",
        "feature:strong",
        "feature:typographic-quotes",
        "lang:en",
        "length:long",
    ),
    (
        "feature:headings",
        "feature:nbsp",
        "feature:strong",
        "lang:en",
        "length:short",
    ),
)


@pytest.mark.parametrize("index", range(5))
def test_prose_tags_are_unchanged(index: int) -> None:
    built = build_prose(Rng.from_labels("docularity-corpus", 2026, "prose", index), index)
    assert built.tags == PROSE_2026[index]
    assert document_tags(built.tree) == PROSE_2026[index]


def test_a_plain_document_has_no_structural_tags() -> None:
    assert structure(tree_of(heading(1, "Titel"), para(ENGLISH))) == set()


def test_a_flat_bulleted_list() -> None:
    assert structure(tree_of(bullets("eins", "zwei"))) == {"feature:lists"}


def test_a_flat_numbered_list() -> None:
    assert structure(tree_of(numbers("eins"))) == {"feature:lists", "feature:ordered-lists"}


def test_a_numbered_sublist_makes_a_document_have_ordered_and_nested_lists() -> None:
    tree = tree_of(bullets("eins", sublists=(numbers("a", "b"),)))
    assert structure(tree) == {"feature:lists", "feature:ordered-lists", "feature:nested-lists"}


def test_an_item_with_an_empty_sublist_tuple_is_not_nested() -> None:
    assert "feature:nested-lists" not in structure(tree_of(bullets("eins", sublists=())))


def test_a_simple_table() -> None:
    tree = tree_of(table((cell("a"), cell("b")), (cell("c"), cell())))
    assert structure(tree) == {"feature:tables"}


@pytest.mark.parametrize(
    "spanning", [cell("breit", cols=2), cell("hoch", rows=2), cell("beides", rows=2, cols=2)]
)
def test_any_span_makes_merged_cells(spanning: TableCell) -> None:
    width = spanning.colspan
    rows = [(spanning, *(cell(str(i)) for i in range(2 - width)))]
    rows += [tuple(cell(str(i)) for i in range(2 - width)) for _ in range(spanning.rowspan - 1)]
    rows.append((cell("x"), cell("y")))
    assert structure(tree_of(table(*rows))) == {"feature:tables", "feature:merged-cells"}


def test_lists_inside_table_cells_count_as_lists() -> None:
    nested = numbers("Schritt", sublists=(bullets("Detail"),))
    tree = tree_of(table((TableCell(blocks=(para("Hinweis"), nested)), cell("b"))))
    assert structure(tree) == {
        "feature:tables",
        "feature:lists",
        "feature:ordered-lists",
        "feature:nested-lists",
    }


def test_footnotes() -> None:
    tree = tree_of(
        para(ENGLISH, fn_ref("n1")),
        footnotes=(Footnote(type="footnote", id="n1", blocks=(para("Quelle."),)),),
    )
    assert structure(tree) == {"feature:footnotes"}


@pytest.mark.parametrize(
    ("kinds", "expected"),
    [
        (("header",), {"feature:header"}),
        (("footer",), {"feature:footer"}),
        (("header", "footer", "footer"), {"feature:header", "feature:footer"}),
    ],
)
def test_regions(kinds: tuple[Literal["header", "footer"], ...], expected: set[str]) -> None:
    tree = tree_of(regions=tuple(region(kind) for kind in kinds))
    assert structure(tree) == expected


def test_region_and_footnote_text_counts_for_the_text_features() -> None:
    tree = tree_of(
        para(ENGLISH, fn_ref("n1")),
        footnotes=(Footnote(type="footnote", id="n1", blocks=(para("„Zitat“"),)),),
        regions=(Region(type="region", kind="footer", blocks=(para("Seite\u00a0eins"),)),),
    )
    tags = set(document_tags(tree))
    assert {"feature:typographic-quotes", "feature:nbsp"} <= tags


def test_title_style() -> None:
    tree = DocTree(
        schema_version="1",
        blocks=(heading(1, "Titel"), para(GERMAN)),
        render=RenderHints(title_style=True),
    )
    assert structure(tree) == {"feature:title-style"}


def test_everything_at_once_and_sorted() -> None:
    tree = DocTree(
        schema_version="1",
        blocks=(
            heading(1, "Titel"),
            para(GERMAN, fn_ref("n1")),
            bullets("a", sublists=(numbers("b"),)),
            table((cell("x", cols=2),), (cell("y"), cell("z"))),
        ),
        footnotes=(Footnote(type="footnote", id="n1", blocks=(para("Quelle."),)),),
        regions=(region("header"), region("footer")),
        render=RenderHints(title_style=True),
    )
    tags = document_tags(tree)
    assert set(tags) >= STRUCTURE
    assert list(tags) == sorted(tags)


# --------------------------------------------------------------------------
# Emoji are pictographs (Q57, ADR 0024)
# --------------------------------------------------------------------------

EMOJI_TAG: Final = "feature:emoji"


@pytest.mark.parametrize(
    "mark",
    [
        "\u2713",  # check mark
        "\u2714",  # heavy check mark, text style by default
        "\u2718",  # heavy ballot x
        "\u2717",  # ballot x
        "\u2610",  # ballot box
        "\u2764",  # heavy black heart without the emoji selector
    ],
)
def test_text_style_marks_are_not_emoji(mark: str) -> None:
    tree = tree_of(table((cell("Rampe"), cell(mark)), (cell("Aufzug"), cell("–"))))
    assert EMOJI_TAG not in document_tags(tree)


@pytest.mark.parametrize(
    "pictograph",
    [
        "\u2705",  # white heavy check mark: emoji presentation by default
        "\U0001f44d",  # thumbs up
        "\U0001f44d\U0001f3fd",  # with a skin tone
        "\U0001f469\u200d\U0001f4bb",  # ZWJ sequence
        "\U0001f1e9\U0001f1ea",  # flag
        "\u2615\ufe0f",  # hot beverage with the emoji selector
        "\u2764\ufe0f",  # heart with the emoji selector
        "\U0001f327\ufe0f",  # cloud with rain, text style without the selector
        "1\ufe0f\u20e3",  # keycap
    ],
)
def test_pictographs_are_emoji(pictograph: str) -> None:
    tree = tree_of(para(f"Danke für die Hilfe {pictograph}"))
    assert EMOJI_TAG in document_tags(tree)


def test_every_emoji_the_corpus_draws_is_a_pictograph() -> None:
    for emoji in EMOJI:
        assert contains_pictograph(emoji), emoji
        assert contains_pictograph(f"Text {emoji}"), emoji


# --------------------------------------------------------------------------
# A footnote reference right after a digit (ADR 0021 finding 5, ADR 0024)
# --------------------------------------------------------------------------

AFTER_DIGIT: Final = "feature:footnote-after-digit"


def _noted(*parts: str | FootnoteRef) -> DocTree:
    return tree_of(
        para(*parts),
        footnotes=(Footnote(type="footnote", id="n1", blocks=(para("Quelle."),)),),
    )


def test_a_reference_right_after_a_digit_is_tagged() -> None:
    assert AFTER_DIGIT in document_tags(_noted("Der Preis beträgt 944", fn_ref("n1"), " Euro."))


def test_a_reference_after_a_digit_in_a_table_cell_is_tagged() -> None:
    noted = TableCell(inlines=make_inlines(["944", fn_ref("n1")]))
    tree = tree_of(
        table((cell("Posten"), cell("Betrag")), (cell("Miete"), noted)),
        footnotes=(Footnote(type="footnote", id="n1", blocks=(para("Quelle."),)),),
    )
    assert AFTER_DIGIT in document_tags(tree)


@pytest.mark.parametrize(
    "parts",
    [
        ("Der Preis beträgt 944 Euro", fn_ref("n1"), "."),
        ("Der Preis beträgt 944 Euro.", fn_ref("n1")),
        ("Stand 2024,", fn_ref("n1"), " geprüft."),
    ],
)
def test_a_reference_after_anything_else_is_not(parts: tuple[str | FootnoteRef, ...]) -> None:
    assert AFTER_DIGIT not in document_tags(_noted(*parts))


def test_references_after_digits_are_counted() -> None:
    tree = _noted("Raum 214", fn_ref("n1"), " und Raum 3.")
    assert references_after_digits(tree.blocks) == 1
    assert references_after_digits(tree_of(para(GERMAN)).blocks) == 0


# --------------------------------------------------------------------------
# Rare constructs
# --------------------------------------------------------------------------

SKIPPED: Final = "feature:skipped-heading-level"
COVERED: Final = "feature:covered-rows"


@pytest.mark.parametrize(
    ("levels", "skips"),
    [
        ((), False),
        ((3,), False),
        ((1, 2, 3, 2, 3, 1, 2), False),
        ((4, 1, 2), False),
        ((1, 3), True),
        ((1, 2, 3, 1, 2, 4), True),
        ((2, 6), True),
    ],
)
def test_a_heading_more_than_one_level_below_the_one_before_is_a_skip(
    levels: tuple[int, ...], skips: bool
) -> None:
    """Going back up is no skip, whatever the distance, and neither is the first heading's level."""
    tree = tree_of(*(heading(level, f"Abschnitt {number}") for number, level in enumerate(levels)))
    assert (SKIPPED in document_tags(tree)) == skips


def test_a_row_covered_entirely_from_above_is_tagged() -> None:
    covered = table((cell("a", rows=2), cell("b", rows=2)), (), (cell("c"), cell("d")))
    tags = document_tags(tree_of(covered))
    assert COVERED in tags
    assert "feature:merged-cells" in tags


def test_a_row_with_a_cell_of_its_own_is_not_covered() -> None:
    partly = table((cell("a", rows=2), cell("b")), (cell("c"),), (cell("d"), cell("e")))
    tags = document_tags(tree_of(partly))
    assert COVERED not in tags
    assert "feature:merged-cells" in tags


def test_a_plain_table_and_a_plain_outline_have_neither_tag() -> None:
    tree = tree_of(heading(1, "Titel"), heading(2, "Abschnitt"), table((cell("a"), cell("b"))))
    assert not {SKIPPED, COVERED} & set(document_tags(tree))
