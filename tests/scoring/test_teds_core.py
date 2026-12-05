"""The TEDS computation on generic trees (layer 1 of ``teds`` and ``teds_s``, ADR 0039).

Expected values are derived by hand from the definition, with the arithmetic in a
comment. The definition is the one PubTabNet's official code computes (github.com/
ibm-aur-nlp/PubTabNet at 8ffde90, ``src/metric.py``):

* insert and delete cost 1;
* a rename costs 1 when the tags differ or when two cells' spans differ, 0 for two
  non-cell nodes of the same tag, and for two cells with equal spans the Levenshtein
  distance of their token lists divided by the longer length (0 when both are empty);
* TEDS = 1 - distance / n, with n the larger of the two trees' element counts.
"""

from __future__ import annotations

import math

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from docularity.scoring.teds_core import (
    TedsNode,
    TedsTree,
    cell,
    edit_distance,
    node,
    rename_cost,
    same_tree,
    size,
    structure_only,
    teds,
)


def table(*rows: TedsNode) -> TedsNode:
    return node("table", *rows)


def row(*cells: TedsNode) -> TedsNode:
    return node("tr", *cells)


def text(value: str, *, colspan: int = 1, rowspan: int = 1) -> TedsNode:
    """A cell whose tokens are the characters of ``value``."""
    return cell(tuple(value), colspan=colspan, rowspan=rowspan)


def plain(root: TedsNode) -> TedsTree:
    """A tree whose element count is its nodes below the root (no formatting elements)."""
    return TedsTree(root=root, elements=size(root) - 1)


#: Two rows of two cells: 2 rows + 4 cells = 6 elements below the table.
BASE = table(row(text("ab"), text("c")), row(text("d"), text("")))
BASE_ELEMENTS = 6


# ---------------------------------------------------------------------------
# The nodes
# ---------------------------------------------------------------------------


def test_only_a_cell_has_spans_and_content() -> None:
    with pytest.raises(ValueError, match="only a cell"):
        TedsNode("tr", content=("a",))
    with pytest.raises(ValueError, match="only a cell"):
        TedsNode("tr", colspan=2)
    with pytest.raises(ValueError, match="no child"):
        TedsNode("td", children=(TedsNode("b"),))


def test_the_element_count_is_an_input() -> None:
    assert plain(BASE).elements == BASE_ELEMENTS
    with pytest.raises(ValueError, match="element count"):
        TedsTree(root=BASE, elements=-1)


# ---------------------------------------------------------------------------
# Rename costs
# ---------------------------------------------------------------------------


def test_rename_costs() -> None:
    assert rename_cost(node("tr"), node("tr")) == 0.0
    assert rename_cost(node("thead"), node("tbody")) == 1.0
    assert rename_cost(node("tr"), text("")) == 1.0
    # Spans differ: 1, whatever the content.
    assert rename_cost(text("ab", colspan=2), text("ab")) == 1.0
    assert rename_cost(text("ab", rowspan=2), text("ab")) == 1.0
    # Equal spans: Levenshtein / longer length.
    assert rename_cost(text("ab"), text("ab")) == 0.0
    assert rename_cost(text("ab"), text("ax")) == 1 / 2  # one substitution of 2
    assert rename_cost(text("c"), text("zz")) == 2 / 2  # a substitution and an insertion
    assert rename_cost(text("abcd"), text("abc")) == 1 / 4  # one deletion of 4
    assert rename_cost(text(""), text("ab")) == 2 / 2  # two insertions
    assert rename_cost(text(""), text("")) == 0.0  # both empty: 0, not 0/0
    # Tokens, not characters: a formatting tag is one token.
    assert rename_cost(cell(("<b>", "a", "</b>")), cell(("a",))) == 2 / 3


# ---------------------------------------------------------------------------
# TEDS of whole trees, by hand
# ---------------------------------------------------------------------------


def test_identical_trees_score_one() -> None:
    assert teds(plain(BASE), plain(BASE)) == 1.0
    copy = table(row(text("ab"), text("c")), row(text("d"), text("")))
    assert same_tree(BASE, copy)
    assert teds(plain(BASE), plain(copy)) == 1.0


def test_one_character_changed_in_one_cell() -> None:
    # "ab" -> "ax": rename cost 1/2; distance 0.5; n = 6.
    changed = table(row(text("ax"), text("c")), row(text("d"), text("")))
    assert edit_distance(BASE, changed) == 0.5
    assert teds(plain(BASE), plain(changed)) == pytest.approx(1 - 0.5 / 6, abs=1e-15)


def test_a_cell_replaced() -> None:
    # "c" -> "zz": Levenshtein 2 over 2, so 1; renaming beats delete + insert (2).
    replaced = table(row(text("ab"), text("zz")), row(text("d"), text("")))
    assert edit_distance(BASE, replaced) == 1.0
    assert teds(plain(BASE), plain(replaced)) == pytest.approx(1 - 1 / 6, abs=1e-15)


def test_a_row_deleted() -> None:
    # The second row and its two cells deleted: 3. The smaller tree has 3 nodes fewer,
    # so no mapping costs less. n = max(6, 3) = 6.
    shorter = table(row(text("ab"), text("c")))
    assert edit_distance(BASE, shorter) == 3.0
    assert teds(plain(BASE), plain(shorter)) == pytest.approx(1 - 3 / 6, abs=1e-15)
    # The same in the other direction: the measure is symmetric.
    assert teds(plain(shorter), plain(BASE)) == teds(plain(BASE), plain(shorter))


def test_a_span_changed() -> None:
    # The first cell's colspan 1 -> 2: rename 1 (spans differ) beats delete + insert (2).
    spanned = table(row(text("ab", colspan=2), text("c")), row(text("d"), text("")))
    assert edit_distance(BASE, spanned) == 1.0
    assert teds(plain(BASE), plain(spanned)) == pytest.approx(1 - 1 / 6, abs=1e-15)


def test_a_section_renamed() -> None:
    # thead -> tbody costs 1; deleting one and inserting the other would cost 2.
    head = table(node("thead", row(text("a"))))
    body = table(node("tbody", row(text("a"))))
    assert edit_distance(head, body) == 1.0
    # 3 elements below the table (section, row, cell): 1 - 1/3.
    assert teds(plain(head), plain(body)) == pytest.approx(2 / 3, abs=1e-15)


def test_the_divisor_is_the_larger_element_count_given() -> None:
    # The official count includes formatting elements inside cells, which are not tree
    # nodes: a tree with two <b> elements in its cells counts 8, not 6.
    changed = table(row(text("ax"), text("c")), row(text("d"), text("")))
    assert teds(TedsTree(BASE, 8), plain(changed)) == pytest.approx(1 - 0.5 / 8, abs=1e-15)
    assert teds(plain(BASE), TedsTree(changed, 8)) == pytest.approx(1 - 0.5 / 8, abs=1e-15)


def test_no_elements_on_either_side() -> None:
    # The official code divides by zero here; two empty tables are the same table.
    assert teds(TedsTree(table(), 0), TedsTree(table(), 0)) == 1.0
    assert teds(TedsTree(table(), 0), TedsTree(node("tbody"), 0)) == 0.0


def test_the_value_can_fall_below_zero() -> None:
    # One row of seven cells against four rows of one cell, no text in common: 8 elements
    # each. Best: delete the row (1), insert four rows (4), map four cells (1 each, every
    # character differs) and delete three (3): 12. Keeping the row instead costs at least
    # 13 (map one cell, delete six, insert three rows and three cells). TEDS = 1 - 12/8.
    wide = table(row(*(text(char) for char in "abcdefg")))
    tall = table(*(row(text(char)) for char in "pqrs"))
    assert edit_distance(wide, tall) == 12.0
    assert teds(plain(wide), plain(tall)) == -0.5


# ---------------------------------------------------------------------------
# Structure only
# ---------------------------------------------------------------------------


def test_structure_only_empties_every_cell_and_keeps_the_count() -> None:
    stripped = structure_only(TedsTree(BASE, 8))
    assert stripped.elements == 8
    assert same_tree(stripped.root, table(row(text(""), text("")), row(text(""), text(""))))


def test_structure_only_variants() -> None:
    changed = table(row(text("ax"), text("c")), row(text("d"), text("")))
    replaced = table(row(text("ab"), text("zz")), row(text("d"), text("")))
    spanned = table(row(text("ab", colspan=2), text("c")), row(text("d"), text("")))
    shorter = table(row(text("ab"), text("c")))
    base = structure_only(plain(BASE))
    # Text changes vanish.
    assert teds(base, structure_only(plain(changed))) == 1.0
    assert teds(base, structure_only(plain(replaced))) == 1.0
    # Structure changes stay: a span (1 of 6), a row (3 of 6).
    assert teds(base, structure_only(plain(spanned))) == pytest.approx(1 - 1 / 6, abs=1e-15)
    assert teds(base, structure_only(plain(shorter))) == pytest.approx(1 - 3 / 6, abs=1e-15)


# ---------------------------------------------------------------------------
# Properties
# ---------------------------------------------------------------------------

_ALPHABET = "ab"


@st.composite
def table_trees(draw: st.DrawFn) -> TedsNode:
    """Tables of up to 3 rows of up to 3 cells, short texts over two letters, spans 1-2."""
    rows: list[TedsNode] = []
    for _ in range(draw(st.integers(0, 3))):
        cells = [
            text(
                draw(st.text(_ALPHABET, max_size=3)),
                colspan=draw(st.integers(1, 2)),
                rowspan=draw(st.integers(1, 2)),
            )
            for _ in range(draw(st.integers(0, 3)))
        ]
        rows.append(row(*cells))
    if not rows:
        rows.append(row(text("a")))
    return table(*rows)


@st.composite
def same_shape_other_text(draw: st.DrawFn, base: TedsNode) -> TedsNode:
    """``base`` with every cell's text redrawn."""
    return table(
        *(
            row(
                *(
                    text(
                        draw(st.text(_ALPHABET, max_size=3)),
                        colspan=item.colspan,
                        rowspan=item.rowspan,
                    )
                    for item in line.children
                )
            )
            for line in base.children
        )
    )


@settings(max_examples=200, deadline=None)
@given(table_trees(), table_trees())
def test_the_value_lies_between_minus_one_and_one(a: TedsNode, b: TedsNode) -> None:
    # Every node but the root can be deleted or inserted, the roots map at 0, so the
    # distance is at most (|a| - 1) + (|b| - 1) <= 2n.
    value = teds(plain(a), plain(b))
    assert -1.0 <= value <= 1.0
    assert math.isfinite(value)


@settings(max_examples=200, deadline=None)
@given(table_trees(), table_trees())
def test_symmetric(a: TedsNode, b: TedsNode) -> None:
    assert teds(plain(a), plain(b)) == pytest.approx(teds(plain(b), plain(a)), abs=1e-12)


@settings(max_examples=100, deadline=None)
@given(table_trees())
def test_a_tree_against_itself_scores_one(a: TedsNode) -> None:
    assert teds(plain(a), plain(a)) == 1.0
    assert teds(structure_only(plain(a)), structure_only(plain(a))) == 1.0


@settings(max_examples=100, deadline=None)
@given(st.data(), table_trees(), table_trees())
def test_structure_only_ignores_every_text_change(
    data: st.DataObject, a: TedsNode, b: TedsNode
) -> None:
    other = data.draw(same_shape_other_text(b))
    assert teds(structure_only(plain(a)), structure_only(plain(other))) == teds(
        structure_only(plain(a)), structure_only(plain(b))
    )
    # And a text change alone leaves the structure-only value at 1.
    assert teds(structure_only(plain(b)), structure_only(plain(other))) == 1.0


@settings(max_examples=100, deadline=None)
@given(table_trees(), table_trees())
def test_the_distance_never_exceeds_deleting_and_inserting_everything(
    a: TedsNode, b: TedsNode
) -> None:
    assert edit_distance(a, b) <= (size(a) - 1) + (size(b) - 1)


@settings(max_examples=200, deadline=None)
@given(table_trees(), table_trees())
def test_structure_only_is_never_below_the_full_value(a: TedsNode, b: TedsNode) -> None:
    """For one pair, TEDS-S >= TEDS. Proof: emptying every cell changes only the rename cost
    of two cells with equal spans, from a value >= 0 to 0, so every mapping costs no more
    than before and neither does the cheapest; the element counts stay, so the divisor is
    the same."""
    assert teds(structure_only(plain(a)), structure_only(plain(b))) >= teds(plain(a), plain(b))


# ---------------------------------------------------------------------------
# Alternative readings of a cell (docularity's reading of an output cell, S15-Q14)
# ---------------------------------------------------------------------------


def test_only_a_cell_has_alternative_readings() -> None:
    with pytest.raises(ValueError, match="only a cell"):
        TedsNode("tr", alternatives=(("a",),))


def test_a_rename_costs_the_least_over_the_readings() -> None:
    # "Nord1" or "Nord" against "Nord": the second reading costs 0.
    output = cell(tuple("Nord1"), alternatives=(tuple("Nord"),))
    assert rename_cost(text("Nord"), output) == 0.0
    assert rename_cost(output, text("Nord")) == 0.0
    # Against "Nord12": "Nord1" is one insertion of 6, "Nord" two: 1/6.
    assert rename_cost(text("Nord12"), output) == 1 / 6
    # Spans still decide first.
    assert rename_cost(text("Nord", colspan=2), output) == 1.0


def test_one_reading_costs_exactly_the_official_cost() -> None:
    for a, b in (("ab", "ax"), ("c", "zz"), ("", "ab"), ("", "")):
        assert rename_cost(text(a), cell(tuple(b), alternatives=())) == rename_cost(
            text(a), text(b)
        )


def test_alternatives_lower_the_distance_of_a_whole_tree() -> None:
    # BASE with its "ab" cell written "ab1" or "ab": the second reading is exact.
    marked = table(
        row(cell(tuple("ab1"), alternatives=(tuple("ab"),)), text("c")),
        row(text("d"), text("")),
    )
    assert edit_distance(BASE, marked) == 0.0
    assert teds(plain(BASE), plain(marked)) == 1.0
    # Without the alternative: one insertion of 3, 1/3 over n = 6.
    unmarked = table(row(text("ab1"), text("c")), row(text("d"), text("")))
    assert teds(plain(BASE), plain(unmarked)) == pytest.approx(1 - (1 / 3) / 6, abs=1e-15)


def test_structure_only_drops_the_alternatives_too() -> None:
    marked = table(row(cell(tuple("ab1"), alternatives=(tuple("ab"),))))
    assert same_tree(structure_only(plain(marked)).root, table(row(text(""))))
