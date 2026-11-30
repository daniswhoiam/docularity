"""Tree edit distance (behind TEDS, SPEC 3.5) and Levenshtein distance, against references.

Two references are written here from definitions, independently of the
keyroot algorithm: the minimum-cost edit mapping (Tai 1979) by enumeration, and
the recursive forest edit distance (rightmost roots: delete, insert, or match).
Costs in these tests are integers or multiples of 1/4, so every sum is exact
and results can be compared with ``==``.
"""

from __future__ import annotations

import itertools
import math
import sys
from collections.abc import Callable, Hashable, Sequence
from dataclasses import FrozenInstanceError
from functools import cache

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from docularity.scoring.tree_edit import (
    Node,
    levenshtein,
    size,
    tree_edit_distance,
    unit_cost_distance,
)

NodeCost = Callable[[Node], float]
PairCost = Callable[[Node, Node], float]


def leaf(label: Hashable) -> Node:
    return Node(label)


def tree(label: Hashable, *children: Node) -> Node:
    return Node(label, children)


@st.composite
def trees(draw: st.DrawFn, *, max_nodes: int = 6) -> Node:
    """Every ordered tree shape up to ``max_nodes``: node i (preorder) hangs below a node j < i."""
    count = draw(st.integers(1, max_nodes))
    parents = [draw(st.integers(0, index - 1)) for index in range(1, count)]
    names = [draw(st.sampled_from("abc")) for _ in range(count)]
    children: list[list[int]] = [[] for _ in range(count)]
    for index, parent in enumerate(parents, start=1):
        children[parent].append(index)
    built: list[Node] = [leaf("")] * count
    for index in range(count - 1, -1, -1):
        built[index] = Node(names[index], tuple(built[child] for child in children[index]))
    return built[0]


def _unit_rename(x: Node, y: Node) -> float:
    return 0 if x.label == y.label else 1


def _one(_: Node) -> float:
    return 1


_WEIGHT = {"a": 1.0, "b": 2.5, "c": 0.25}


def _weighted_delete(node: Node) -> float:
    return _WEIGHT[str(node.label)] + 0.5 * len(node.children)


def _weighted_insert(node: Node) -> float:
    return 2 * _WEIGHT[str(node.label)]


def _weighted_rename(x: Node, y: Node) -> float:
    return abs(_WEIGHT[str(x.label)] - _WEIGHT[str(y.label)]) * 3


def _expensive_rename(x: Node, y: Node) -> float:
    return 0 if x.label == y.label else 7


_COSTS: list[tuple[str, NodeCost, NodeCost, PairCost]] = [
    ("unit", _one, _one, _unit_rename),
    ("weighted", _weighted_insert, _weighted_delete, _weighted_rename),
    ("rename-dearer-than-delete-plus-insert", _one, _one, _expensive_rename),
]


def _positions(root: Node) -> list[tuple[Node, int, int]]:
    """Every node with its preorder and postorder index, in preorder (small trees only)."""
    preorder: list[Node] = []
    finished: list[int] = []

    def visit(node: Node) -> None:
        index = len(preorder)
        preorder.append(node)
        for child in node.children:
            visit(child)
        finished.append(index)

    visit(root)
    postorder = {index: position for position, index in enumerate(finished)}
    return [(node, index, postorder[index]) for index, node in enumerate(preorder)]


def mapping_distance(
    a: Node, b: Node, insert: NodeCost, delete: NodeCost, rename: PairCost
) -> float:
    """Tai's definition: the cheapest mapping that preserves ancestorship and sibling order.

    A valid mapping between preorder-sorted node sets is monotone in preorder,
    so it is fixed by the two sets; it is valid when it is monotone in
    postorder as well.
    """
    nodes_a, nodes_b = _positions(a), _positions(b)
    best: float | None = None
    for count in range(min(len(nodes_a), len(nodes_b)) + 1):
        for chosen_a in itertools.combinations(range(len(nodes_a)), count):
            for chosen_b in itertools.combinations(range(len(nodes_b)), count):
                pairs = list(zip(chosen_a, chosen_b, strict=True))
                if not all(
                    (nodes_a[i][2] < nodes_a[k][2]) == (nodes_b[j][2] < nodes_b[m][2])
                    for (i, j), (k, m) in itertools.combinations(pairs, 2)
                ):
                    continue
                cost = sum(rename(nodes_a[i][0], nodes_b[j][0]) for i, j in pairs)
                cost += sum(delete(nodes_a[i][0]) for i in range(len(nodes_a)) if i not in chosen_a)
                cost += sum(insert(nodes_b[j][0]) for j in range(len(nodes_b)) if j not in chosen_b)
                if best is None or cost < best:
                    best = cost
    assert best is not None
    return best


def forest_distance(
    a: Node, b: Node, insert: NodeCost, delete: NodeCost, rename: PairCost
) -> float:
    """The recursive definition on forests, by their rightmost roots."""

    @cache
    def distance(left: tuple[Node, ...], right: tuple[Node, ...]) -> float:
        if not left and not right:
            return 0
        if not right:
            return delete(left[-1]) + distance(left[:-1] + left[-1].children, right)
        if not left:
            return insert(right[-1]) + distance(left, right[:-1] + right[-1].children)
        x, y = left[-1], right[-1]
        return min(
            delete(x) + distance(left[:-1] + x.children, right),
            insert(y) + distance(left, right[:-1] + y.children),
            rename(x, y) + distance(x.children, y.children) + distance(left[:-1], right[:-1]),
        )

    return distance((a,), (b,))


def chain(length: int, label: Callable[[int], Hashable] = lambda _: "x") -> Node:
    node = Node(label(length - 1))
    for depth in range(length - 2, -1, -1):
        node = Node(label(depth), (node,))
    return node


# --- the worked example and fixed cases --------------------------------------------------


def test_zhang_shasha_worked_example() -> None:
    # Zhang and Shasha (1989), figure 1: f(d(a c(b)) e) -> f(c(d(a b)) e) costs 2 with unit
    # costs: delete c (b moves up under d), then insert c above d.
    first = tree("f", tree("d", leaf("a"), tree("c", leaf("b"))), leaf("e"))
    second = tree("f", tree("c", tree("d", leaf("a"), leaf("b"))), leaf("e"))
    assert unit_cost_distance(first, second) == 2
    assert unit_cost_distance(second, first) == 2
    assert mapping_distance(first, second, _one, _one, _unit_rename) == 2


@pytest.mark.parametrize(
    ("first", "second", "expected"),
    [
        (leaf("a"), leaf("a"), 0),
        (leaf("a"), leaf("b"), 1),
        (leaf("a"), tree("a", leaf("b")), 1),
        (tree("a", leaf("b"), leaf("c")), tree("a", leaf("c"), leaf("b")), 2),
        (tree("a", leaf("b"), leaf("c")), tree("a", tree("x", leaf("b"), leaf("c"))), 1),
        (tree("r", leaf("a"), leaf("b"), leaf("c")), tree("r", leaf("b"), leaf("c")), 1),
        (tree("a", tree("b", leaf("c"))), tree("c", tree("b", leaf("a"))), 2),
        (tree("a", leaf("b")), tree("b", leaf("a")), 2),
    ],
)
def test_known_unit_distances(first: Node, second: Node, expected: int) -> None:
    assert unit_cost_distance(first, second) == expected
    assert mapping_distance(first, second, _one, _one, _unit_rename) == expected


def test_single_nodes_rename_or_delete_and_insert() -> None:
    a, b = leaf("a"), leaf("b")
    cheap_rename = tree_edit_distance(a, b, insert=_one, delete=_one, rename=lambda x, y: 0.25)
    dear_rename = tree_edit_distance(a, b, insert=_one, delete=_one, rename=_expensive_rename)
    assert cheap_rename == 0.25
    assert dear_rename == 2


# --- properties --------------------------------------------------------------------------


@given(trees(max_nodes=12))
def test_a_tree_is_at_distance_zero_from_itself(node: Node) -> None:
    assert unit_cost_distance(node, node) == 0
    copy = Node(node.label, node.children)
    assert unit_cost_distance(node, copy) == 0


@given(trees(max_nodes=12), st.sampled_from("abcz"))
def test_distance_to_a_single_node(node: Node, label: str) -> None:
    # Keep one node (renamed if no label matches) and delete the rest.
    labels = _labels(node)
    expected = size(node) - 1 if label in labels else size(node)
    assert unit_cost_distance(node, leaf(label)) == expected
    assert unit_cost_distance(leaf(label), node) == expected


@given(trees(max_nodes=10), trees(max_nodes=10))
def test_symmetric_under_symmetric_costs(first: Node, second: Node) -> None:
    assert unit_cost_distance(first, second) == unit_cost_distance(second, first)
    forward = tree_edit_distance(
        first, second, insert=_weighted_insert, delete=_weighted_insert, rename=_weighted_rename
    )
    backward = tree_edit_distance(
        second, first, insert=_weighted_insert, delete=_weighted_insert, rename=_weighted_rename
    )
    assert forward == backward


@given(trees(max_nodes=8), trees(max_nodes=8), trees(max_nodes=8))
def test_triangle_inequality(first: Node, second: Node, third: Node) -> None:
    assert unit_cost_distance(first, third) <= unit_cost_distance(
        first, second
    ) + unit_cost_distance(second, third)


@given(trees(max_nodes=10), trees(max_nodes=10))
def test_bounds(first: Node, second: Node) -> None:
    distance = unit_cost_distance(first, second)
    assert abs(size(first) - size(second)) <= distance <= size(first) + size(second)


@given(
    st.sampled_from("rs"),
    st.sampled_from("rs"),
    st.lists(st.sampled_from("abc"), max_size=8),
    st.lists(st.sampled_from("abc"), max_size=8),
)
def test_flat_trees_reduce_to_levenshtein(
    root_a: str, root_b: str, children_a: list[str], children_b: list[str]
) -> None:
    first = Node(root_a, tuple(leaf(label) for label in children_a))
    second = Node(root_b, tuple(leaf(label) for label in children_b))
    expected = levenshtein(children_a, children_b) + (0 if root_a == root_b else 1)
    assert unit_cost_distance(first, second) == expected


@pytest.mark.parametrize(("name", "insert", "delete", "rename"), _COSTS)
@settings(max_examples=60)
@given(first=trees(max_nodes=6), second=trees(max_nodes=6))
def test_matches_the_recursive_forest_definition(
    name: str, insert: NodeCost, delete: NodeCost, rename: PairCost, first: Node, second: Node
) -> None:
    expected = forest_distance(first, second, insert, delete, rename)
    actual = tree_edit_distance(first, second, insert=insert, delete=delete, rename=rename)
    assert actual == expected, name


@pytest.mark.parametrize(("name", "insert", "delete", "rename"), _COSTS)
@settings(max_examples=40)
@given(first=trees(max_nodes=5), second=trees(max_nodes=5))
def test_matches_the_cheapest_mapping(
    name: str, insert: NodeCost, delete: NodeCost, rename: PairCost, first: Node, second: Node
) -> None:
    expected = mapping_distance(first, second, insert, delete, rename)
    actual = tree_edit_distance(first, second, insert=insert, delete=delete, rename=rename)
    assert actual == expected, name


@settings(max_examples=30)
@given(first=trees(max_nodes=14), second=trees(max_nodes=14))
def test_larger_random_trees_match_the_recursive_definition(first: Node, second: Node) -> None:
    expected = forest_distance(first, second, _one, _one, _unit_rename)
    assert unit_cost_distance(first, second) == expected


def _labels(node: Node) -> set[Hashable]:
    found: set[Hashable] = set()
    stack = [node]
    while stack:
        current = stack.pop()
        found.add(current.label)
        stack.extend(current.children)
    return found


# --- the cost callables --------------------------------------------------------------------


def test_costs_see_the_nodes_and_are_asked_once_each() -> None:
    first = tree("r", tree("p", leaf("x"), leaf("y")), leaf("z"))
    second = tree("r", leaf("x"), tree("q", leaf("z")))
    deleted: list[int] = []
    inserted: list[int] = []
    renamed: list[tuple[int, int]] = []

    def delete(node: Node) -> float:
        deleted.append(id(node))
        return 1

    def insert(node: Node) -> float:
        inserted.append(id(node))
        return 1

    def rename(x: Node, y: Node) -> float:
        renamed.append((id(x), id(y)))
        return 0 if x.label == y.label else 1

    assert tree_edit_distance(first, second, insert=insert, delete=delete, rename=rename) == 3
    ids_first = sorted(id(node) for node, _, _ in _positions(first))
    ids_second = sorted(id(node) for node, _, _ in _positions(second))
    assert sorted(deleted) == ids_first
    assert sorted(inserted) == ids_second
    assert sorted(renamed) == sorted(itertools.product(ids_first, ids_second))


def test_costs_may_depend_on_labels() -> None:
    first = tree("table", leaf(("cell", "Haus")), leaf(("cell", "Baum")))
    second = tree("table", leaf(("cell", "Haus")), leaf(("cell", "Bäume")))

    def rename(x: Node, y: Node) -> float:
        if x.label == y.label:
            return 0
        if isinstance(x.label, tuple) and isinstance(y.label, tuple):
            return 0.5
        return 1

    assert tree_edit_distance(first, second, insert=_one, delete=_one, rename=rename) == 0.5


@pytest.mark.parametrize("bad", [-1.0, math.nan, math.inf])
def test_invalid_costs_are_rejected(bad: float) -> None:
    first, second = tree("a", leaf("b")), tree("a", leaf("c"))
    with pytest.raises(ValueError, match="insert"):
        tree_edit_distance(first, second, insert=lambda _: bad, delete=_one, rename=_unit_rename)
    with pytest.raises(ValueError, match="delete"):
        tree_edit_distance(first, second, insert=_one, delete=lambda _: bad, rename=_unit_rename)
    with pytest.raises(ValueError, match="rename"):
        tree_edit_distance(first, second, insert=_one, delete=_one, rename=lambda _, __: bad)


# --- deep and large trees ------------------------------------------------------------------


def test_a_chain_of_500_nodes_does_not_recurse() -> None:
    straight = chain(500)
    bent = chain(500, lambda depth: "y" if depth == 250 else "x")
    shorter = chain(499)
    assert unit_cost_distance(straight, straight) == 0
    assert unit_cost_distance(straight, bent) == 1
    assert unit_cost_distance(straight, shorter) == 1
    assert unit_cost_distance(shorter, straight) == 1
    assert size(straight) == 500


def test_chains_deeper_than_the_recursion_limit() -> None:
    depth = sys.getrecursionlimit() + 500
    first = chain(depth)
    second = chain(depth)
    assert first == second
    assert hash(first) == hash(second)
    assert repr(first).count("Node(") == depth
    assert size(first) == depth
    assert unit_cost_distance(first, chain(depth, lambda d: "y" if d == 3 else "x")) == 1
    assert unit_cost_distance(first, leaf("x")) == depth - 1


def test_wide_trees() -> None:
    wide = Node("r", tuple(leaf(index % 5) for index in range(300)))
    shifted = Node("r", tuple(leaf((index + 1) % 5) for index in range(300)))
    assert unit_cost_distance(wide, shifted) == levenshtein(
        [index % 5 for index in range(300)], [(index + 1) % 5 for index in range(300)]
    )


def test_table_shaped_trees() -> None:
    def table(rows: int, columns: int, edit: tuple[int, int] | None = None) -> Node:
        return tree(
            "table",
            *(
                Node(
                    "tr", tuple(leaf("X" if (r, c) == edit else f"{r}.{c}") for c in range(columns))
                )
                for r in range(rows)
            ),
        )

    assert unit_cost_distance(table(10, 10), table(10, 10)) == 0
    assert unit_cost_distance(table(10, 10), table(10, 10, edit=(4, 7))) == 1
    assert unit_cost_distance(table(10, 10), table(9, 10)) == 11
    assert unit_cost_distance(table(10, 10), table(10, 9)) == 10


# --- the node type ---------------------------------------------------------------------------


def test_nodes_are_values() -> None:
    first = tree("a", leaf("b"), tree("c", leaf(1)))
    same = tree("a", leaf("b"), tree("c", leaf(1)))
    assert first == same
    assert hash(first) == hash(same)
    assert first != tree("a", leaf("b"), tree("c", leaf(2)))
    assert first != tree("a", leaf("b"))
    assert first != tree("a", tree("c", leaf(1)), leaf("b"))
    assert first.__eq__("a") is NotImplemented
    assert len({first, same}) == 1
    attribute = "label"
    with pytest.raises(FrozenInstanceError):
        setattr(first, attribute, "z")


def test_repr_reads_like_the_constructor() -> None:
    node = tree("a", leaf("b"), tree("c", leaf(1)))
    assert repr(node) == (
        "Node(label='a', children=(Node(label='b', children=()), "
        "Node(label='c', children=(Node(label=1, children=()),))))"
    )
    assert repr(leaf("x")) == "Node(label='x', children=())"


@given(trees(max_nodes=12))
def test_size_counts_every_node(node: Node) -> None:
    assert size(node) == len(_positions(node))


# --- levenshtein ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("first", "second", "expected"),
    [
        ("kitten", "sitting", 3),
        ("flaw", "lawn", 2),
        ("intention", "execution", 5),
        ("", "", 0),
        ("", "abc", 3),
        ("abc", "", 3),
        ("abc", "abc", 0),
        ("abc", "cba", 2),
        ("Straße", "Strasse", 2),
        ((1, 2, 3, 4), (2, 3, 4, 5), 2),
        (["Haus", "Baum"], ["Baum", "Haus"], 2),
    ],
)
def test_levenshtein_known_values(
    first: Sequence[Hashable], second: Sequence[Hashable], expected: int
) -> None:
    assert levenshtein(first, second) == expected


_WORDS = st.text(alphabet="abc", max_size=10)


@given(_WORDS, _WORDS)
def test_levenshtein_is_symmetric_and_bounded(first: str, second: str) -> None:
    distance = levenshtein(first, second)
    assert distance == levenshtein(second, first)
    assert abs(len(first) - len(second)) <= distance <= max(len(first), len(second))
    assert (distance == 0) == (first == second)


@given(_WORDS, _WORDS, _WORDS)
def test_levenshtein_triangle_inequality(first: str, second: str, third: str) -> None:
    assert levenshtein(first, third) <= levenshtein(first, second) + levenshtein(second, third)


@given(_WORDS, _WORDS)
def test_levenshtein_matches_the_recursive_definition(first: str, second: str) -> None:
    @cache
    def distance(i: int, j: int) -> int:
        if i == 0 or j == 0:
            return i + j
        return min(
            distance(i - 1, j) + 1,
            distance(i, j - 1) + 1,
            distance(i - 1, j - 1) + (first[i - 1] != second[j - 1]),
        )

    assert levenshtein(first, second) == distance(len(first), len(second))
