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
"""

from __future__ import annotations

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
