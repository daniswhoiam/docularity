"""Pairing the tables of an output with the tables of the ground truth (SPEC 3.5).

"Tables aligned GT <-> output by best matching (Hungarian algorithm on content
similarity) ... Unmatched tables count fully as misses or false positives."

**Similarity** of a ground-truth table and an output table is the Dice
coefficient of their token multisets, ``2 * |A & B| / (|A| + |B|)``: 1 for the
same tokens, 0 for none in common. In a document with footnotes, marker-shaped
elements in the output are read all as markers or all as content, whichever
gives the higher value; in one without, they are content.

**Alignment** is the assignment of ``min(p, q)`` pairs among ``p`` ground-truth
and ``q`` output tables with the largest total similarity
(:mod:`docularity.scoring.assignment`), computed on exact integers; among
several such assignments, the one that is lexicographically first. Tables left
over on either side are unmatched. Both table metrics use this one alignment.

**Fitting.** Each paired output table is put into canonical form with its
ground-truth partner in hand (:meth:`docularity.scoring.grid.Layout.fitted_to`).
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction

from docularity.scoring.assignment import max_similarity_assignment
from docularity.scoring.grid import Grid, Layout, reading_tokens


@dataclass(frozen=True)
class TablePair:
    reference: Grid
    output: Grid
    """The output table, fitted to ``reference``."""


@dataclass(frozen=True)
class Alignment:
    pairs: tuple[TablePair, ...]
    """In ground-truth order."""
    missing: tuple[Grid, ...]
    """Ground-truth tables without a partner."""
    extra: tuple[Grid, ...]
    """Output tables without a partner."""


def _overlap(a: Counter[str], b: Counter[str]) -> int:
    if len(b) < len(a):
        a, b = b, a
    return sum(min(count, b[token]) for token, count in a.items())


def similarity_matrix(
    reference: Sequence[Grid], output: Sequence[Layout], *, markers_possible: bool
) -> list[list[Fraction]]:
    """The similarity of every ground-truth table (rows) to every output table (columns)."""
    wanted = [Counter(reading_tokens(grid.cells, inline=False)) for grid in reference]
    readings: list[list[Counter[str]]] = []
    for layout in output:
        cells = layout.grid.cells
        inline = reading_tokens(cells, inline=True)
        variants = [Counter(inline)]
        if markers_possible:
            apart = reading_tokens(cells, inline=False)
            if apart != inline:
                variants.append(Counter(apart))
        readings.append(variants)

    return [
        [
            max(
                Fraction(2 * _overlap(counter, tokens), counter.total() + tokens.total())
                for tokens in variants
            )
            for variants in readings
        ]
        for counter in wanted
    ]


def align(
    reference: Sequence[Grid], output: Sequence[Layout], *, markers_possible: bool
) -> Alignment:
    """Pair ground-truth tables with output tables by content similarity."""
    if not reference or not output:
        return Alignment(
            pairs=(), missing=tuple(reference), extra=tuple(layout.grid for layout in output)
        )
    similarity = similarity_matrix(reference, output, markers_possible=markers_possible)
    # One common denominator turns the similarities into integers, so that the
    # assignment sees exact values and true ties.
    common = math.lcm(*{value.denominator for row in similarity for value in row})
    scaled = [
        [value.numerator * (common // value.denominator) for value in row] for row in similarity
    ]
    assigned = dict(max_similarity_assignment(scaled))
    taken = set(assigned.values())
    return Alignment(
        pairs=tuple(
            TablePair(reference=grid, output=output[assigned[index]].fitted_to(grid))
            for index, grid in enumerate(reference)
            if index in assigned
        ),
        missing=tuple(grid for index, grid in enumerate(reference) if index not in assigned),
        extra=tuple(layout.grid for index, layout in enumerate(output) if index not in taken),
    )
