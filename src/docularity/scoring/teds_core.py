"""TEDS on generic trees: the computation of the official code (layer 1 of ``teds``, ``teds_s``).

This module knows trees of tagged nodes, not documents. How a table of the ground
truth or of an output becomes such a tree is docularity's reading of a table, kept
apart in :mod:`docularity.scoring.teds_reading`. Kept apart so that this layer can
be checked against values the official code published, on trees built from its
own HTML (``tests/scoring/test_teds_official_values.py``).

Definition (ADR 0039)
---------------------
What the official implementation computes, read in github.com/ibm-aur-nlp/PubTabNet
at commit 8ffde9024bd331f5a61c3c549fdf30dd3c3e43a5, ``src/metric.py`` (Apache-2.0;
read, not copied), for X. Zhong, E. ShafieiBavani and A. Jimeno Yepes,
"Image-based table recognition: data, model, and evaluation" (ECCV 2020,
arXiv:1911.10683), section V:

* **Trees.** A node has a tag. A *cell* (tag ``td``) also has a column span, a row
  span and its content, a sequence of tokens; it has no child nodes. Every other
  node (a row, a section, anything else) has only its tag and its children.
* **Costs.** Inserting or deleting a node costs 1. Renaming a node costs 1 when
  the tags differ, or when both are cells and a span differs; 0 for two non-cell
  nodes of the same tag; and for two cells with equal spans, the Levenshtein
  distance of their token sequences divided by the longer length, 0 when both are
  empty.
* **Distance.** The least total cost of an edit mapping between the two trees
  (Tai 1979). The official code computes it with APTED (Pawlik and Augsten); this
  module uses the exact Zhang-Shasha algorithm of
  :mod:`docularity.scoring.tree_edit`, which computes the same distance: both are
  the minimum over the same mappings, roots included on the same terms (a root
  may be mapped, renamed or not, like any other node).
* **Similarity.** ``TEDS = 1 - distance / n``, with ``n`` the larger of the two
  trees' element counts. The official code counts every element below the table
  element, the table itself excluded and formatting elements inside cells
  included, although those are not tree nodes. So the count is an input of each
  tree (:attr:`TedsTree.elements`), not derived from its nodes.
* **Structure only** (TEDS-S): every cell's content emptied, nothing else
  changed; the element count stays (:func:`structure_only`).
* **Alternative readings.** A cell may carry readings of its content besides the
  first (:attr:`TedsNode.alternatives`); a rename of two cells with equal spans then
  costs the least content distance over the pairs of readings. This is docularity's
  addition for an output cell whose footnote markers are free (S15-Q14,
  :mod:`docularity.scoring.cell_readings`). A cell with one reading costs exactly the
  official cost, and the official code's reading of HTML never gives a cell more than
  one (``tests/scoring/test_teds_official_values.py``).
* **No element on either side.** The official code divides by zero. Here two such
  trees score 1 if their roots are the same (the distance is 0) and 0 otherwise
  (docularity's own answer, ADR 0039; a document's reading never builds such a tree).

No ``max(0, ...)``: like the official code, the value can fall below 0 for two
tables of very different shapes with little text in common (it never falls below
-1, since every node but the root can be deleted and inserted). Whether docularity
reports such a value as it is or at 0 is decided in the reading of a document, not
here (S15-Q13: a document's reading clamps at 0; ADR 0039).

Two identical trees are recognized without computing a distance: their distance
is 0, since every cost is non-negative and the identity mapping costs nothing.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Final, cast

from docularity.scoring.tree_edit import Node, levenshtein, tree_edit_distance

#: The tag of a cell: the only node with spans and content.
CELL: Final = "td"


@dataclass(frozen=True, slots=True, eq=False)
class TedsNode:
    """A node of a table tree. Only a cell (tag :data:`CELL`) has spans and content."""

    tag: str
    children: tuple[TedsNode, ...] = ()
    colspan: int = 1
    rowspan: int = 1
    content: tuple[str, ...] = ()
    alternatives: tuple[tuple[str, ...], ...] = ()
    """Other readings of the content (see the module docstring); none in the official code."""

    def __post_init__(self) -> None:
        if self.tag == CELL:
            if self.children:
                raise ValueError("a cell has no child nodes; its content is a sequence of tokens")
        elif self.content or self.alternatives or (self.colspan, self.rowspan) != (1, 1):
            raise ValueError("only a cell has spans and content")

    @property
    def readings(self) -> tuple[tuple[str, ...], ...]:
        """The content and its alternative readings, the content first."""
        return (self.content, *self.alternatives)


def cell(
    content: Iterable[str] = (),
    *,
    colspan: int = 1,
    rowspan: int = 1,
    alternatives: Iterable[Iterable[str]] = (),
) -> TedsNode:
    """A cell with its content as tokens, and any alternative readings of it."""
    return TedsNode(
        CELL,
        colspan=colspan,
        rowspan=rowspan,
        content=tuple(content),
        alternatives=tuple(tuple(other) for other in alternatives),
    )


def node(tag: str, *children: TedsNode) -> TedsNode:
    """A node that is not a cell."""
    return TedsNode(tag, children=children)


@dataclass(frozen=True, slots=True)
class TedsTree:
    """A table as TEDS compares it: its tree and its element count."""

    root: TedsNode
    elements: int
    """How many elements stand below the root, as the official code counts them (see
    the module docstring): the divisor of TEDS is the larger of two such counts."""

    def __post_init__(self) -> None:
        if self.elements < 0:
            raise ValueError("the element count cannot be negative")


def _nodes(root: TedsNode) -> list[TedsNode]:
    """Every node, in pre-order; iterative, so any depth is safe."""
    found: list[TedsNode] = []
    stack = [root]
    while stack:
        current = stack.pop()
        found.append(current)
        stack.extend(reversed(current.children))
    return found


def size(root: TedsNode) -> int:
    """The number of nodes of the tree rooted at ``root``."""
    return len(_nodes(root))


def same_tree(a: TedsNode, b: TedsNode) -> bool:
    """True if the two trees have the same shape, tags, spans and contents."""
    pending = [(a, b)]
    while pending:
        left, right = pending.pop()
        if left is right:
            continue
        if (
            left.tag != right.tag
            or (left.colspan, left.rowspan) != (right.colspan, right.rowspan)
            or left.readings != right.readings
            or len(left.children) != len(right.children)
        ):
            return False
        pending.extend(zip(left.children, right.children, strict=True))
    return True


def structure_only(tree: TedsTree) -> TedsTree:
    """The tree with every cell's content and readings emptied; the element count is kept."""
    built: dict[int, TedsNode] = {}
    for current in reversed(_nodes(tree.root)):
        if current.tag == CELL:
            built[id(current)] = TedsNode(CELL, colspan=current.colspan, rowspan=current.rowspan)
        else:
            children = tuple(built[id(child)] for child in current.children)
            built[id(current)] = TedsNode(current.tag, children=children)
    return TedsTree(root=built[id(tree.root)], elements=tree.elements)


def content_distance(a: tuple[str, ...], b: tuple[str, ...]) -> float:
    """The Levenshtein distance of two token sequences divided by the longer length, 0 for two
    empty ones."""
    if a == b:
        return 0.0
    return levenshtein(a, b) / max(len(a), len(b))


def readings_distance(a: tuple[tuple[str, ...], ...], b: tuple[tuple[str, ...], ...]) -> float:
    """The least :func:`content_distance` over the pairs of readings of two cells."""
    return min(content_distance(one, other) for one in a for other in b)


def rename_cost(a: TedsNode, b: TedsNode) -> float:
    """The cost of renaming ``a`` to ``b`` (see the module docstring)."""
    if a.tag != b.tag:
        return 1.0
    if a.tag != CELL:
        return 0.0
    if (a.colspan, a.rowspan) != (b.colspan, b.rowspan):
        return 1.0
    return readings_distance(a.readings, b.readings)


def _one(_: Node) -> float:
    return 1.0


def _as_labelled(root: TedsNode) -> tuple[Node, list[TedsNode]]:
    """The tree as :class:`docularity.scoring.tree_edit.Node` labelled by pre-order number,
    and the nodes by number."""
    nodes = _nodes(root)
    number = {id(current): index for index, current in enumerate(nodes)}
    built: dict[int, Node] = {}
    for current in reversed(nodes):
        children = tuple(built[id(child)] for child in current.children)
        built[id(current)] = Node(number[id(current)], children)
    return built[id(root)], nodes


class _Renames:
    """Rename costs between the nodes of two trees. Each distinct pair of cell contents is
    compared once: equal readings have equal distances to everything."""

    def __init__(self, a: list[TedsNode], b: list[TedsNode]) -> None:
        self._a = a
        self._b = b
        contents: dict[tuple[tuple[str, ...], ...], int] = {}
        self._class_a = [contents.setdefault(item.readings, len(contents)) for item in a]
        self._class_b = [contents.setdefault(item.readings, len(contents)) for item in b]
        self._known: dict[tuple[int, int], float] = {}

    def __call__(self, x: Node, y: Node) -> float:
        index_a, index_b = cast("int", x.label), cast("int", y.label)
        a, b = self._a[index_a], self._b[index_b]
        if a.tag != b.tag:
            return 1.0
        if a.tag != CELL:
            return 0.0
        if (a.colspan, a.rowspan) != (b.colspan, b.rowspan):
            return 1.0
        key = (self._class_a[index_a], self._class_b[index_b])
        known = self._known.get(key)
        if known is None:
            known = readings_distance(a.readings, b.readings)
            self._known[key] = known
        return known


def edit_distance(a: TedsNode, b: TedsNode) -> float:
    """The tree edit distance between two trees under the costs of the module docstring."""
    if same_tree(a, b):
        return 0.0
    tree_a, nodes_a = _as_labelled(a)
    tree_b, nodes_b = _as_labelled(b)
    return tree_edit_distance(
        tree_a, tree_b, insert=_one, delete=_one, rename=_Renames(nodes_a, nodes_b)
    )


def teds(a: TedsTree, b: TedsTree) -> float:
    """``1 - distance / n``: the official TEDS of two trees (see the module docstring)."""
    elements = max(a.elements, b.elements)
    distance = edit_distance(a.root, b.root)
    if elements == 0:
        # The official code divides by zero here. Nothing stands below either root, so
        # the two are the same table if their roots are the same: 1, otherwise 0.
        return 1.0 if distance == 0 else 0.0
    return 1.0 - distance / elements
