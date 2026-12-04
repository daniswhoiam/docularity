"""Maximum matching between items and the slots they could fill.

``heading_f1`` counts how many output headings can be paired with ground-truth
headings when an output heading may be read in more than one way (see
:mod:`docularity.scoring.pieces`). That is a bipartite matching in which several
ground-truth headings can share a text and a level. This module is that
matching and nothing more: it knows items and slots, not headings.

Each item lists the slot kinds it could fill; each kind has a capacity. The
result is the largest number of items that can be placed with no kind filled
beyond its capacity. It is found with augmenting paths (H. W. Kuhn, "The
Hungarian method for the assignment problem", Naval Research Logistics
Quarterly 2 (1955); L. R. Ford and D. R. Fulkerson, "Maximal flow through a
network", Canadian Journal of Mathematics 8 (1956)): an item that finds its
kinds full may push an item placed earlier on to another of that item's kinds.
Every search is a loop, never recursion.

:func:`best_placement` is the weighted form, which ``text_f1`` uses to decide
how words are read: each option has a profit, and the placement with the
largest total profit is found by successive shortest augmenting paths (J.
Edmonds and R. M. Karp, "Theoretical improvements in algorithmic efficiency for
network flow problems", Journal of the ACM 19 (1972); node potentials keep the
edge costs non-negative for Dijkstra's algorithm).
"""

from __future__ import annotations

import heapq
from collections import deque
from collections.abc import Sequence


def max_matching(options: Sequence[Sequence[int]], capacity: Sequence[int]) -> int:
    """How many items can be placed at most.

    ``options[i]`` lists the kinds item ``i`` could fill (indexes into
    ``capacity``); ``capacity[k]`` is how many items kind ``k`` takes.
    """
    for kinds in options:
        for kind in kinds:
            if not 0 <= kind < len(capacity):
                raise ValueError(f"unknown kind {kind}")
    if any(amount < 0 for amount in capacity):
        raise ValueError("capacities must not be negative")

    placed_in: list[list[int]] = [[] for _ in capacity]
    kind_of: list[int] = [-1] * len(options)
    matched = 0
    for item, kinds in enumerate(options):
        # Breadth-first search over kinds: from a full kind, on to the other
        # kinds of the items placed in it.
        reached_from: dict[int, int] = {}
        queue: deque[int] = deque()
        for kind in kinds:
            if kind not in reached_from:
                reached_from[kind] = item
                queue.append(kind)
        free = -1
        while queue:
            kind = queue.popleft()
            if len(placed_in[kind]) < capacity[kind]:
                free = kind
                break
            for other in placed_in[kind]:
                for alternative in options[other]:
                    if alternative not in reached_from:
                        reached_from[alternative] = other
                        queue.append(alternative)
        if free < 0:
            continue
        # Shift every item on the path one kind along, ending with ``item``.
        kind = free
        while True:
            mover = reached_from[kind]
            previous = kind_of[mover]
            kind_of[mover] = kind
            placed_in[kind].append(mover)
            if mover == item:
                break
            placed_in[previous].remove(mover)
            kind = previous
        matched += 1
    return matched


def best_placement(
    options: Sequence[Sequence[tuple[int, int]]], capacity: Sequence[int]
) -> list[int]:
    """The placement with the largest total profit: the kind of each item, or -1.

    ``options[i]`` lists ``(kind, profit)`` pairs for item ``i``, profits positive
    integers; an item may also stay unplaced, for nothing. Items are added one by
    one, in order, each along a cheapest augmenting path, which keeps the
    placement of the items so far the most profitable one. Among equally
    profitable ways to add an item, the one that moves the fewest items placed
    before is taken, and then the one through the lowest-numbered nodes: an
    earlier item keeps its kind unless moving it gains something.
    """
    n_items, n_kinds = len(options), len(capacity)
    for kinds in options:
        for kind, profit in kinds:
            if not 0 <= kind < n_kinds:
                raise ValueError(f"unknown kind {kind}")
            if profit <= 0:
                raise ValueError("profits must be positive")
    if any(amount < 0 for amount in capacity):
        raise ValueError("capacities must not be negative")

    sink = n_items + n_kinds
    profit_of: list[dict[int, int]] = []
    for kinds in options:
        table: dict[int, int] = {}
        for kind, profit in kinds:
            table[kind] = max(profit, table.get(kind, 0))
        profit_of.append(table)
    signature = [tuple(sorted(table.items())) for table in profit_of]
    kind_of = [-1] * n_items
    #: per kind: the items placed there, grouped by their options. Items with the
    #: same options are interchangeable, so a search visits one of each group:
    #: the one placed last, so that earlier items keep their kinds.
    occupants: list[dict[tuple[tuple[int, int], ...], list[int]]] = [{} for _ in range(n_kinds)]
    load = [0] * n_kinds
    # Reduced costs cost(u, v) - pi(u) + pi(v) stay non-negative on every
    # residual edge and zero on every placed item's edge. pi of a kind or the
    # sink is base[...] - shift; pi of a placed item follows from its kind
    # (pi(kind) - profit), which is what makes interchangeable items one node.
    base = [0] * (n_kinds + 1)
    shift = 0

    def potential(node: int, newcomer: int, own: int) -> int:
        if node == newcomer:
            return own
        if node < n_items:
            kind = kind_of[node]
            return base[kind] - shift - profit_of[node][kind]
        return base[node - n_items] - shift

    def edges(node: int, newcomer: int) -> list[tuple[int, int]]:
        """(target, cost) of the residual edges leaving ``node``."""
        if node < n_items:
            out = [
                (n_items + kind, -profit)
                for kind, profit in sorted(profit_of[node].items())
                if kind != kind_of[node]
            ]
            out.append((sink, 0))
            return out
        kind = node - n_items
        out = [(group[-1], profit_of[group[-1]][kind]) for group in occupants[kind].values()]
        if load[kind] < capacity[kind]:
            out.append((sink, 0))
        return out

    for item in range(n_items):
        own = min(
            [
                base[n_kinds] - shift,
                *(base[kind] - shift - profit for kind, profit in profit_of[item].items()),
            ]
        )
        # Dijkstra over reduced costs, ties to fewer edges, then to lower nodes.
        best: dict[int, tuple[int, int]] = {item: (0, 0)}
        before: dict[int, int] = {}
        done: set[int] = set()
        heap: list[tuple[int, int, int]] = [(0, 0, item)]
        while heap:
            distance, hops, node = heapq.heappop(heap)
            if node in done:
                continue
            done.add(node)
            if node == sink:
                break
            here = potential(node, item, own)
            for target, cost in edges(node, item):
                if target in done:
                    continue
                reduced = cost - here + potential(target, item, own)
                candidate = (distance + reduced, hops + 1)
                known = best.get(target)
                if known is None or candidate < known:
                    best[target] = candidate
                    before[target] = node
                    heapq.heappush(heap, (*candidate, target))
        to_sink = best[sink][0]
        for node in done:
            if node >= n_items:
                base[node - n_items] += to_sink - best[node][0]
        shift += to_sink
        # Walk the path back from the sink and move every item on it.
        node = before[sink]
        if node >= n_items:  # a kind with room took one more
            kind = node - n_items
            node = before[node]
        else:  # an item gave up its kind
            kind = -1
        while True:
            previous_kind = kind_of[node]
            if previous_kind >= 0:
                group = occupants[previous_kind][signature[node]]
                group.remove(node)
                if not group:
                    del occupants[previous_kind][signature[node]]
                load[previous_kind] -= 1
            kind_of[node] = kind
            if kind >= 0:
                occupants[kind].setdefault(signature[node], []).append(node)
                load[kind] += 1
            if node == item:
                break
            kind = before[node] - n_items
            node = before[before[node]]
    return kind_of
