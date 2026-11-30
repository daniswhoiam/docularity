"""Pairing the tables of an output with the tables of the ground truth (SPEC 3.5).

"Tables aligned GT <-> output by best matching (Hungarian algorithm on content
similarity), then cell-level F1 over (row, col, normalized text), span-aware per
policy section 4. Unmatched tables count fully as misses or false positives."

Judging the cells of a pair
---------------------------
Every table is a canonical grid (:mod:`docularity.scoring.grid`). Each output
cell that holds text is judged by where its anchor falls in the ground-truth
grid:

1. *On the anchor of a ground-truth cell.* If the output cell's text is that
   cell's text, the cell is **matched** (if both are empty there is nothing to
   count). Otherwise it is **wrong**.
2. *On a position covered by a merged ground-truth cell, away from its anchor.*
   If the output cell's text is the merged cell's value, it is a sanctioned
   repetition (policy 4.1, "duplicated") and counts as nothing: **repeated**. A
   different value "is an error": **wrong**.
3. *Outside the ground-truth grid.* **Wrong**.

An output cell's text is compared in every reading that is open (see
:class:`docularity.scoring.pieces.UnitText`), with every text the ground-truth
cell accepts (see :attr:`docularity.scoring.grid.GridCell.accepted`). A cell that
matches nothing is wrong only if it has content.

Fitting
-------
An output table can have several canonical forms against one ground-truth table
(:meth:`docularity.scoring.grid.Layout.fits`). The form used is the one with the
most matched cells; among those, the most repeated cells; among those, the one
whose numbers of rows and columns are closest to the ground truth's; among
those, the first (the one that keeps the fewest blank rows and columns).

Pairing
-------
Content similarity between a ground-truth table and an output table is, in this
order: the number of matched cells of the pair; the number of repeated cells;
the Dice coefficient of their token multisets, ``2 * |A & B| / (|A| + |B|)``. The
pairing is the assignment of ``min(p, q)`` pairs among ``p`` ground-truth and
``q`` output tables that is best in that order
(:mod:`docularity.scoring.assignment`, on exact integers); among several such
assignments, the lexicographically first. Tables left over on either side are
unmatched. Both table metrics use this one pairing.

Matched cells come first because they are what ``table_cell_f1`` counts: no
other pairing gives the document more matched cells, so removing an output
table can never raise recall. Repeated cells come second because the three
forms of a merged cell are equally correct (policy 4.1), and a similarity that
counted tokens alone would see the duplicated form as a different table. The
token similarity decides among pairings that the cells cannot tell apart.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction

from docularity.scoring.assignment import max_similarity_assignment
from docularity.scoring.grid import Grid, GridCell, Layout, reading_tokens


@dataclass(frozen=True)
class CellTally:
    matched: int
    wrong: int
    repeated: int
    """Sanctioned repetitions of a merged cell's value: counted as nothing."""


@dataclass(frozen=True)
class TablePair:
    reference: Grid
    output: Grid
    """The output table in the canonical form that agrees best with ``reference``."""
    tally: CellTally


@dataclass(frozen=True)
class Alignment:
    pairs: tuple[TablePair, ...]
    """In ground-truth order."""
    missing: tuple[Grid, ...]
    """Ground-truth tables without a partner."""
    extra: tuple[Grid, ...]
    """Output tables without a partner."""


def accepts(reference: GridCell, output: GridCell, *, markers_possible: bool) -> bool:
    """True if ``output`` holds a text that ``reference`` accepts."""
    return any(
        output.text.matches(wanted, markers_possible=markers_possible)
        for wanted in reference.accepted
    )


def judge_cells(reference: Grid, output: Grid, *, markers_possible: bool) -> CellTally:
    """Judge every output cell of one pair of tables."""
    anchors = reference.anchors()
    covering = reference.covering()
    matched = wrong = repeated = 0
    for cell in output.cells:
        if cell.text.blank:
            continue
        expected = anchors.get(cell.anchor)
        if expected is not None:
            if accepts(expected, cell, markers_possible=markers_possible):
                matched += 1 if expected.text.tokens else 0
                continue
        else:
            owner = covering.get(cell.anchor)
            if (
                owner is not None
                and owner.text.tokens
                and accepts(owner, cell, markers_possible=markers_possible)
            ):
                repeated += 1
                continue
        if cell.text.content(markers_possible=markers_possible):
            wrong += 1
    return CellTally(matched=matched, wrong=wrong, repeated=repeated)


def fit(reference: Grid, output: Layout, *, markers_possible: bool) -> TablePair:
    """The canonical form of ``output`` that agrees best with ``reference``."""
    best: TablePair | None = None
    best_rank: tuple[int, int, int] | None = None
    for grid in output.fits(reference):
        tally = judge_cells(reference, grid, markers_possible=markers_possible)
        off_shape = abs(grid.n_rows - reference.n_rows) + abs(grid.n_cols - reference.n_cols)
        rank = (tally.matched, tally.repeated, -off_shape)
        if best_rank is None or rank > best_rank:
            best, best_rank = TablePair(reference=reference, output=grid, tally=tally), rank
    assert best is not None  # fits() always returns at least the plain canonical grid
    return best


def _overlap(a: Counter[str], b: Counter[str]) -> int:
    if len(b) < len(a):
        a, b = b, a
    return sum(min(count, b[token]) for token, count in a.items())


def token_similarity(
    reference: Sequence[Grid], output: Sequence[Layout], *, markers_possible: bool
) -> list[list[Fraction]]:
    """The Dice coefficient of the token multisets of every ground-truth table
    (rows) and every output table (columns).

    In a document with footnotes, marker-shaped elements in the output are read
    all as markers or all as content, whichever gives the higher value; in one
    without, they are content.
    """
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
    """Pair ground-truth tables with output tables (see the module docstring)."""
    if not reference or not output:
        return Alignment(
            pairs=(), missing=tuple(reference), extra=tuple(layout.grid for layout in output)
        )
    fitted = [
        [fit(grid, layout, markers_possible=markers_possible) for layout in output]
        for grid in reference
    ]
    similarity = token_similarity(reference, output, markers_possible=markers_possible)

    # One exact integer per pair that orders pairings by matched cells, then by
    # repeated cells, then by token similarity: each term outweighs the largest
    # total the terms after it can reach over a whole assignment.
    n_pairs = min(len(reference), len(output))
    common = math.lcm(*{value.denominator for row in similarity for value in row})
    per_repeated = n_pairs * common + 1
    most_repeated = max(pair.tally.repeated for row in fitted for pair in row)
    per_matched = (n_pairs * most_repeated + 1) * per_repeated
    weights = [
        [
            pair.tally.matched * per_matched
            + pair.tally.repeated * per_repeated
            + value.numerator * (common // value.denominator)
            for pair, value in zip(pairs, values, strict=True)
        ]
        for pairs, values in zip(fitted, similarity, strict=True)
    ]
    assigned = dict(max_similarity_assignment(weights))
    taken = set(assigned.values())
    return Alignment(
        pairs=tuple(
            fitted[index][assigned[index]] for index in range(len(reference)) if index in assigned
        ),
        missing=tuple(grid for index, grid in enumerate(reference) if index not in assigned),
        extra=tuple(layout.grid for index, layout in enumerate(output) if index not in taken),
    )
