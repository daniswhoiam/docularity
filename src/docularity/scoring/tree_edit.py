"""Ordered tree edit distance (Zhang-Shasha) and string edit distance.

TEDS, "Tree Edit Distance-based Similarity", is what the secondary table metric
``teds_policy`` of SPEC 3.5 builds on. This module supplies the distance and
nothing more: it knows labelled ordered trees, not tables or HTML.

Definitions
-----------
A tree is a :class:`Node` with a label and an ordered tuple of children. The
edit operations on a single node are:

* **delete** ``x``: remove ``x``; its children take its place, in order, among
  the children of its parent;
* **insert** ``y``: the inverse, adding ``y`` and making a consecutive run of
  siblings its children;
* **rename** ``x`` to ``y``: change the node in place, keeping its position.

The caller prices each operation by the nodes involved, so a cost can depend on
a node's label. The distance from ``a`` to ``b`` is the least total cost of a
*mapping* (Tai 1979): a one-to-one correspondence between some nodes of ``a``
and some nodes of ``b`` that preserves ancestorship and left-to-right sibling
order. Each mapped pair costs ``rename(x, y)``, each unmapped node of ``a``
costs ``delete(x)`` and each unmapped node of ``b`` costs ``insert(y)``. Every
mapping is carried out by such a sequence of operations, and when the costs
obey the triangle inequality (no rename dearer than two steps through another
node or through deleting and inserting; unit costs qualify) no sequence of
operations is cheaper than the best mapping. Roots need not map to each other,
so two single nodes with different labels are at distance ``min(rename, delete
+ insert)``.

Costs must be finite and non-negative; anything else is a ``ValueError``: a NaN
would silently lose every comparison in the minimization, and a negative cost
would make an edit a reward.

Algorithm
---------
Zhang and Shasha compute the distance between every pair of subtrees from the
forest distances along the leftmost paths of the *keyroots* (the root and every
node with a left sibling), in time ``O(|a| |b| min(depth_a, leaves_a)
min(depth_b, leaves_b))`` and space ``O(|a| |b|)``. Every traversal here is an
explicit loop, never recursion, so a degenerate chain of any length is safe.
Each cost callable is called once per node or once per node pair.

Sources: K. Zhang and D. Shasha, "Simple fast algorithms for the editing
distance between trees and related problems", SIAM Journal on Computing 18(6)
(1989) 1245-1262; K.-C. Tai, "The tree-to-tree correction problem", Journal of
the ACM 26(3) (1979) 422-433, for edit mappings; R. A. Wagner and M. J. Fischer,
"The string-to-string correction problem", Journal of the ACM 21(1) (1974)
168-173, for :func:`levenshtein`.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Hashable, Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class Node:
    """An immutable node of a labelled ordered tree.

    Equality, hashing and ``repr`` are structural, like a dataclass's own, but
    written as loops: the generated ones recurse once per level and overflow the
    interpreter stack on a chain a few hundred nodes deep.
    """

    label: Hashable
    children: tuple[Node, ...] = ()

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Node):
            return NotImplemented
        pending: list[tuple[Node, Node]] = [(self, other)]
        while pending:
            left, right = pending.pop()
            if left is right:
                continue
            if left.label != right.label or len(left.children) != len(right.children):
                return False
            pending.extend(zip(left.children, right.children, strict=True))
        return True

    def __hash__(self) -> int:
        hashes: list[int] = []
        stack: list[tuple[Node, bool]] = [(self, False)]
        while stack:
            node, children_done = stack.pop()
            if children_done:
                split = len(hashes) - len(node.children)
                hashes[split:] = [hash((node.label, tuple(hashes[split:])))]
            else:
                stack.append((node, True))
                stack.extend((child, False) for child in reversed(node.children))
        return hashes[0]

    def __repr__(self) -> str:
        parts: list[str] = []
        stack: list[Node | str] = [self]
        while stack:
            item = stack.pop()
            if isinstance(item, str):
                parts.append(item)
                continue
            parts.append(f"Node(label={item.label!r}, children=(")
            stack.append(",))" if len(item.children) == 1 else "))")
            for index in range(len(item.children) - 1, -1, -1):
                stack.append(item.children[index])
                if index:
                    stack.append(", ")
        return "".join(parts)


def size(node: Node) -> int:
    """The number of nodes in the tree rooted at ``node``."""
    count = 0
    stack = [node]
    while stack:
        current = stack.pop()
        count += 1
        stack.extend(current.children)
    return count


def tree_edit_distance(
    a: Node,
    b: Node,
    *,
    insert: Callable[[Node], float],
    delete: Callable[[Node], float],
    rename: Callable[[Node, Node], float],
) -> float:
    """The least cost of a mapping from ``a`` to ``b`` under the given node costs.

    ``delete(x)`` prices removing node ``x`` of ``a``, ``insert(y)`` adding node
    ``y`` of ``b`` and ``rename(x, y)`` turning ``x`` into ``y`` (0 when the
    caller considers them equal). See the module docstring for the definition.
    """
    nodes_a, leftmost_a, keyroots_a = _postorder(a)
    nodes_b, leftmost_b, keyroots_b = _postorder(b)
    delete_cost = [_checked(delete(x), "delete") for x in nodes_a]
    insert_cost = [_checked(insert(y), "insert") for y in nodes_b]
    rename_cost = [[_checked(rename(x, y), "rename") for y in nodes_b] for x in nodes_a]

    tree_distance: list[list[float]] = [[0.0] * len(nodes_b) for _ in nodes_a]
    for x in keyroots_a:
        first_a = leftmost_a[x]
        for y in keyroots_b:
            first_b = leftmost_b[y]
            width = y - first_b + 1
            # forest[i][j]: distance between the first i nodes of a[first_a..x]
            # and the first j nodes of b[first_b..y], in post-order.
            offsets_b = [leftmost_b[first_b + j] - first_b for j in range(width)]
            top = [0.0] * (width + 1)
            for j in range(width):
                top[j + 1] = top[j] + insert_cost[first_b + j]
            forest = [top]
            for i in range(x - first_a + 1):
                node_a = first_a + i
                offset_a = leftmost_a[node_a] - first_a
                cost_delete = delete_cost[node_a]
                above = forest[i]
                row = [above[0] + cost_delete]
                distances = tree_distance[node_a]
                if offset_a == 0:
                    renames = rename_cost[node_a]
                    for j in range(width):
                        node_b = first_b + j
                        best = above[j + 1] + cost_delete
                        candidate = row[j] + insert_cost[node_b]
                        if candidate < best:
                            best = candidate
                        offset_b = offsets_b[j]
                        if offset_b == 0:
                            candidate = above[j] + renames[node_b]
                            if candidate < best:
                                best = candidate
                            distances[node_b] = best
                        else:
                            candidate = top[offset_b] + distances[node_b]
                            if candidate < best:
                                best = candidate
                        row.append(best)
                else:
                    before = forest[offset_a]
                    for j in range(width):
                        node_b = first_b + j
                        best = above[j + 1] + cost_delete
                        candidate = row[j] + insert_cost[node_b]
                        if candidate < best:
                            best = candidate
                        candidate = before[offsets_b[j]] + distances[node_b]
                        if candidate < best:
                            best = candidate
                        row.append(best)
                forest.append(row)
    return tree_distance[-1][-1]


def unit_cost_distance(a: Node, b: Node) -> int:
    """The tree edit distance with unit insert and delete, and rename 0 for equal labels, else 1."""
    return int(
        tree_edit_distance(
            a,
            b,
            insert=_one,
            delete=_one,
            rename=lambda x, y: 0 if x.label == y.label else 1,
        )
    )


def levenshtein(a: Sequence[Hashable], b: Sequence[Hashable]) -> int:
    """The least number of single-item insertions, deletions and substitutions turning a into b."""
    if len(a) < len(b):
        a, b = b, a
    previous = list(range(len(b) + 1))
    for i, item_a in enumerate(a, start=1):
        current = [i]
        for j, item_b in enumerate(b, start=1):
            substitute = previous[j - 1] + (0 if item_a == item_b else 1)
            current.append(min(previous[j] + 1, current[j - 1] + 1, substitute))
        previous = current
    return previous[-1]


def _one(_: Node) -> int:
    return 1


def _checked(cost: float, operation: str) -> float:
    if not math.isfinite(cost) or cost < 0:
        raise ValueError(f"{operation} cost must be finite and non-negative, got {cost!r}")
    return cost


def _postorder(root: Node) -> tuple[list[Node], list[int], list[int]]:
    """The nodes in post-order, the post-order index of each node's leftmost leaf, the keyroots.

    A keyroot is the highest node with a given leftmost leaf: the root and every
    node that has a left sibling. Keyroots come in increasing post-order, so
    every subtree distance a keyroot needs is computed before it.
    """
    nodes: list[Node] = []
    leftmost: list[int] = []
    stack: list[tuple[Node, int]] = [(root, 0)]
    pending_leftmost: list[int | None] = [None]
    while stack:
        node, next_child = stack[-1]
        if next_child < len(node.children):
            stack[-1] = (node, next_child + 1)
            stack.append((node.children[next_child], 0))
            pending_leftmost.append(None)
            continue
        stack.pop()
        index = len(nodes)
        own_leftmost = pending_leftmost.pop()
        if own_leftmost is None:
            own_leftmost = index
        nodes.append(node)
        leftmost.append(own_leftmost)
        if pending_leftmost and pending_leftmost[-1] is None:
            pending_leftmost[-1] = own_leftmost
    highest: dict[int, int] = {}
    for index, first in enumerate(leftmost):
        highest[first] = index
    return nodes, leftmost, sorted(highest.values())
