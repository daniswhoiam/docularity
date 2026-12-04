"""Optimal assignment on a rectangular matrix (the "Hungarian algorithm" of SPEC 3.5).

SPEC 3.5 aligns ground-truth tables with output tables "by best matching
(Hungarian algorithm on content similarity)". This module is that matching and
nothing more: it knows matrices, not tables.

The problem
-----------
Given an ``r × c`` matrix, choose ``min(r, c)`` pairs ``(row, column)``, each
row and each column in at most one pair, so that the sum of the chosen entries
is as small as possible (:func:`solve_assignment`) or as large as possible
(:func:`max_similarity_assignment`).

Which optimum is returned
-------------------------
Several assignments can share the optimal sum. The one returned is fixed by the
matrix alone, never by how the optimum was found: of all optimal assignments,
the one whose list of pairs, sorted by row, is lexicographically smallest. With
at most as many rows as columns every row is used, so this is the smallest
possible column for row 0, then for row 1, and so on. With more rows than
columns some rows stay unused; an earlier row is used whenever some optimal
assignment that agrees on the rows before it uses it.

Exact arithmetic
----------------
Every finite float is a fraction whose denominator is a power of two. The
matrix is scaled by the least common denominator of its entries and solved on
Python integers, so the result is optimal exactly, not up to rounding, and the
rule above sees true ties rather than rounding noise. A matrix mixing very large
and very small magnitudes makes the integers long and the solve slower; it does
not make it inexact.

Method
------
1. *Optimum and duals.* The matrix is oriented so that the short side ``A``
   has ``s`` vertices and the long side ``B`` has ``l >= s``. Each ``A`` vertex
   is added in turn by a shortest augmenting path (Dijkstra on reduced costs
   ``c[a][b] - u[a] - v[b]``), after which the potentials are shifted so that
   every reduced cost stays non-negative and the matching is tight. This is the
   ``O(s² l)`` form of the Kuhn-Munkres method with potentials. It ends with an
   optimal matching and an optimal dual ``(u, v)`` of the linear program in
   which every ``A`` vertex is matched exactly once and every ``B`` vertex at
   most once, so ``v <= 0``.
2. *Canonical choice.* By complementary slackness the optimal assignments are
   exactly the matchings that use only edges of reduced cost 0, match every
   ``A`` vertex and match every ``B`` vertex whose potential is negative. Padding
   ``A`` with interchangeable dummy vertices, joined to every other ``B``
   vertex, turns these into the perfect matchings of one bipartite graph, and an
   edge lies in some perfect matching exactly when it is in the current one or
   on an alternating cycle with it. Rows are then fixed in order: each takes the
   smallest column (or, when rows are the long side, is left unused only if no
   column is possible) whose edge lies on such a cycle, and the matching is
   rotated along that cycle. One breadth-first search per row, ``O(r s l)``.

Both phases are ``O(n³)`` for ``n = max(r, c)``.

Sources: H. W. Kuhn, "The Hungarian method for the assignment problem", Naval
Research Logistics Quarterly 2 (1955) 83-97; J. Munkres, "Algorithms for the
assignment and transportation problems", Journal of the SIAM 5 (1957) 32-38;
J. Edmonds and R. M. Karp, "Theoretical improvements in algorithmic efficiency
for network flow problems", Journal of the ACM 19 (1972) 248-264, for
shortest augmenting paths on reduced costs; R. Burkard, M. Dell'Amico and
S. Martello, "Assignment Problems", SIAM 2009, chapter 4, for the linear program
and its dual; L. Lovász and M. D. Plummer, "Matching Theory", North-Holland
1986, for the alternating-cycle characterization of edges in perfect matchings.
"""

from __future__ import annotations

import math
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

_NONE: Final = -1


def solve_assignment(cost: Sequence[Sequence[float]]) -> list[tuple[int, int]]:
    """The minimum-cost assignment of ``cost``, as ``(row, column)`` pairs sorted by row.

    ``min(r, c)`` pairs, each row and each column used at most once. Among
    several optimal assignments, the lexicographically smallest list of pairs
    (see the module docstring). An empty matrix gives ``[]``.

    Raises ``ValueError`` for a ragged matrix or an entry that is NaN or infinite.
    """
    return _solve(_exact_integers(cost, sign=1))


def max_similarity_assignment(similarity: Sequence[Sequence[float]]) -> list[tuple[int, int]]:
    """The maximum-similarity assignment; otherwise exactly as :func:`solve_assignment`."""
    return _solve(_exact_integers(similarity, sign=-1))


def _exact_integers(matrix: Sequence[Sequence[float]], *, sign: int) -> list[list[int]]:
    """``sign`` times ``matrix``, scaled by the least common denominator of its entries."""
    ratios: list[list[tuple[int, int]]] = []
    width = len(matrix[0]) if matrix else 0
    for row_index, row in enumerate(matrix):
        if len(row) != width:
            raise ValueError(
                f"ragged matrix: row {row_index} has {len(row)} entries, row 0 has {width}"
            )
        converted: list[tuple[int, int]] = []
        for column_index, value in enumerate(row):
            if isinstance(value, float) and not math.isfinite(value):
                raise ValueError(f"entry ({row_index}, {column_index}) is {value}, not finite")
            converted.append(value.as_integer_ratio())
        ratios.append(converted)
    denominator = math.lcm(*{den for row in ratios for _, den in row})
    return [[sign * num * (denominator // den) for num, den in row] for row in ratios]


def _solve(matrix: list[list[int]]) -> list[tuple[int, int]]:
    if not matrix or not matrix[0]:
        return []
    rows_are_short = len(matrix) <= len(matrix[0])
    oriented = matrix if rows_are_short else [list(column) for column in zip(*matrix, strict=True)]
    graph = _TightGraph(oriented, _optimal_matching(oriented))
    return graph.lexicographically_first(rows_are_short=rows_are_short)


@dataclass(frozen=True, slots=True)
class _Optimum:
    """An optimal matching of the short side ``A`` into the long side ``B``, with its dual."""

    mate_a: list[int]
    """The ``B`` vertex matched to each ``A`` vertex."""
    mate_b: list[int]
    """The ``A`` vertex matched to each ``B`` vertex, or ``_NONE``."""
    u: list[int]
    """Potentials of the ``A`` vertices."""
    v: list[int]
    """Potentials of the ``B`` vertices, never positive."""


def _optimal_matching(cost: list[list[int]]) -> _Optimum:
    """Phase 1: shortest augmenting paths with potentials. ``cost`` has no more rows than columns.

    Invariants after each row is added: every reduced cost of an added row is
    non-negative, every matched edge has reduced cost 0, ``v <= 0``, and every
    unmatched column has ``v == 0``. Together they make the final matching and
    ``(u, v)`` optimal for the primal and the dual.
    """
    short, long = len(cost), len(cost[0])
    u = [0] * short
    v = [0] * long
    mate_a = [_NONE] * short
    mate_b = [_NONE] * long
    for root in range(short):
        root_row = cost[root]
        dist = [root_row[b] - v[b] for b in range(long)]
        via = [_NONE] * long
        open_columns = list(range(long))
        settled: list[int] = []
        nearest = min(open_columns, key=dist.__getitem__)
        while mate_b[nearest] != _NONE:
            settled.append(nearest)
            open_columns.remove(nearest)
            owner = mate_b[nearest]
            owner_row = cost[owner]
            offset = dist[nearest] - u[owner]
            best = _NONE
            best_dist = 0
            for b in open_columns:
                candidate = offset + owner_row[b] - v[b]
                if candidate < dist[b]:
                    dist[b] = candidate
                    via[b] = nearest
                if best == _NONE or dist[b] < best_dist:
                    best, best_dist = b, dist[b]
            nearest = best
        reach = dist[nearest]
        u[root] += reach
        for b in settled:
            shift = reach - dist[b]
            v[b] -= shift
            u[mate_b[b]] += shift
        column = nearest
        while column != _NONE:
            previous = via[column]
            row = root if previous == _NONE else mate_b[previous]
            mate_b[column] = row
            mate_a[row] = column
            column = previous
    return _Optimum(mate_a=mate_a, mate_b=mate_b, u=u, v=v)


class _TightGraph:
    """Phase 2: the optimal assignments as perfect matchings, and the canonical one among them.

    Vertices are numbered ``a`` for the short side, ``s + b`` for the long side
    and ``s + l`` for the single vertex that stands for all dummies (they are
    interchangeable, so one vertex preserves reachability). In the directed
    alternating graph a matched edge points from ``B`` to ``A``, an unmatched
    tight edge from ``A`` to ``B``, an unmatched ``B`` vertex points to the dummy
    and the dummy points to every ``B`` vertex of potential 0. An unmatched edge
    ``a -> b`` lies on an alternating cycle exactly when ``b`` reaches ``a``.
    Fixed vertices are removed from the graph.
    """

    def __init__(self, cost: list[list[int]], optimum: _Optimum) -> None:
        self._short = len(cost)
        self._long = len(cost[0])
        self._dummy = self._short + self._long
        u, v = optimum.u, optimum.v
        self._tight_from_a = [
            [b for b in range(self._long) if row[b] - u[a] - v[b] == 0]
            for a, row in enumerate(cost)
        ]
        self._tight_to_b: list[list[int]] = [[] for _ in range(self._long)]
        for a, columns in enumerate(self._tight_from_a):
            for b in columns:
                self._tight_to_b[b].append(a)
        self._optional = [potential == 0 for potential in v]
        self._mate_a = list(optimum.mate_a)
        self._mate_b = list(optimum.mate_b)
        self._fixed_a = [False] * self._short
        self._fixed_b = [False] * self._long

    def lexicographically_first(self, *, rows_are_short: bool) -> list[tuple[int, int]]:
        if rows_are_short:
            for a in range(self._short):
                self._fix_short_vertex(a)
            return [(a, b) for a, b in enumerate(self._mate_a)]
        for b in range(self._long):
            self._fix_long_vertex(b)
        return [(b, a) for b, a in enumerate(self._mate_b) if a != _NONE]

    def _fix_short_vertex(self, a: int) -> None:
        """Give short-side vertex ``a`` the smallest long-side vertex it can have."""
        mate = self._mate_a[a]
        candidates = [b for b in self._tight_from_a[a] if b < mate and not self._fixed_b[b]]
        if candidates:
            toward = self._reverse_search(a, stop_at=self._short + candidates[0])
            chosen = next((b for b in candidates if toward[self._short + b] != _NONE), _NONE)
            if chosen != _NONE:
                path = [self._short + chosen]
                while path[-1] != a:
                    path.append(toward[path[-1]])
                self._rotate([a, *path[:-1]])
        self._fixed_a[a] = True
        self._fixed_b[self._mate_a[a]] = True

    def _fix_long_vertex(self, b: int) -> None:
        """Give long-side vertex ``b`` the smallest short-side vertex it can have, if any."""
        mate = self._mate_b[b]
        candidates = [
            a for a in self._tight_to_b[b] if not self._fixed_a[a] and (mate == _NONE or a < mate)
        ]
        if candidates:
            came_from = self._forward_search(self._short + b, stop_at=candidates[0])
            chosen = next((a for a in candidates if came_from[a] != _NONE), _NONE)
            if chosen != _NONE:
                path = [came_from[chosen]]
                while path[-1] != self._short + b:
                    path.append(came_from[path[-1]])
                self._rotate([chosen, *reversed(path)])
        self._fixed_b[b] = True
        if self._mate_b[b] != _NONE:
            self._fixed_a[self._mate_b[b]] = True

    def _rotate(self, cycle: list[int]) -> None:
        """Switch the matching along an alternating cycle ``[a, b, a', b', ...]``.

        Each ``A`` vertex (or the dummy) takes the ``B`` vertex that follows it.
        """
        for index in range(0, len(cycle), 2):
            left, right = cycle[index], cycle[index + 1] - self._short
            if left == self._dummy:
                self._mate_b[right] = _NONE
            else:
                self._mate_a[left] = right
                self._mate_b[right] = left

    def _reverse_search(self, target: int, *, stop_at: int) -> list[int]:
        """For every vertex that reaches ``target``, the next vertex on a shortest path to it."""
        toward = [_NONE] * (self._dummy + 1)
        toward[target] = target
        queue = deque([target])
        while queue:
            vertex = queue.popleft()
            for predecessor in self._predecessors(vertex):
                if toward[predecessor] == _NONE:
                    toward[predecessor] = vertex
                    if predecessor == stop_at:
                        return toward
                    queue.append(predecessor)
        return toward

    def _forward_search(self, source: int, *, stop_at: int) -> list[int]:
        """For every vertex reachable from ``source``, the previous vertex on a shortest path."""
        came_from = [_NONE] * (self._dummy + 1)
        came_from[source] = source
        queue = deque([source])
        while queue:
            vertex = queue.popleft()
            for successor in self._successors(vertex):
                if came_from[successor] == _NONE:
                    came_from[successor] = vertex
                    if successor == stop_at:
                        return came_from
                    queue.append(successor)
        return came_from

    def _predecessors(self, vertex: int) -> list[int]:
        short = self._short
        if vertex < short:
            return [short + self._mate_a[vertex]]
        if vertex == self._dummy:
            return [
                short + b
                for b in range(self._long)
                if self._mate_b[b] == _NONE and not self._fixed_b[b]
            ]
        b = vertex - short
        found = [a for a in self._tight_to_b[b] if not self._fixed_a[a] and self._mate_a[a] != b]
        if self._optional[b]:
            found.append(self._dummy)
        return found

    def _successors(self, vertex: int) -> list[int]:
        short = self._short
        if vertex < short:
            mate = self._mate_a[vertex]
            return [
                short + b for b in self._tight_from_a[vertex] if b != mate and not self._fixed_b[b]
            ]
        if vertex == self._dummy:
            return [
                short + b for b in range(self._long) if self._optional[b] and not self._fixed_b[b]
            ]
        mate = self._mate_b[vertex - short]
        return [self._dummy if mate == _NONE else mate]
