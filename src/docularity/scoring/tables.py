"""Pairing the tables of an output with the tables of the ground truth (SPEC 3.5).

"Tables aligned GT <-> output by best matching (Hungarian algorithm on content
similarity), then cell-level F1 over (row, col, normalized text), span-aware per
policy section 4. Unmatched tables count fully as misses or false positives."

Judging the cells of a pair
---------------------------
Every table is a canonical grid (:mod:`docularity.scoring.grid`). Each output
cell that holds text is judged by where its anchor falls in the ground-truth
grid:

1. *On the anchor of a ground-truth cell.* If the output cell's text is a text
   that cell accepts, the cell is **matched**, or, if the ground-truth cell has no
   text of its own (it holds only a footnote reference), counted as nothing.
   Otherwise it is **wrong**.
2. *On a position covered by a merged ground-truth cell, away from its anchor.*
   If the output cell's text is a text the merged cell accepts, it is a
   sanctioned repetition (policy 4.1, "duplicated") and counts as nothing:
   **repeated** if the merged cell has text of its own. A different value "is
   an error": **wrong**.
3. *Outside the ground-truth grid.* **Wrong**.

A ground-truth cell accepts its own text, and with every combination of the
notes it refers to placed inline (policy section 2); an output cell's text is
read in every reading that is open, each marker-shaped element kept or set apart
as a whole (:meth:`docularity.scoring.pieces.UnitText.spells`). A cell that
matches nothing is wrong only if it has content (its text with every
marker-shaped element taken for a marker where it can be one).

Fitting
-------
An output table is compared with a ground-truth table in the form that agrees
best (:mod:`docularity.scoring.grid` says why there is more than one). The rows
of the two tables are paired index by index after some are left out: an empty
output row may be left out, or kept where it is paired with a spanned or soft
ground-truth row; a soft ground-truth row may be left out; every other row stays.
Columns likewise. A form is ranked by the most matched cells, then the fewest
wrong cells, then the smallest difference in the numbers of rows and columns,
then the most repeated cells. Repeated cells count for nothing in
``table_cell_f1``, so they only break ties: a form that shifts the table to turn
markers into a match and the real value into a repetition (two marker-shaped
``1`` and ``2`` kept as ``12`` above a merged ``12``) ranks below the form that
leaves the table where it stands.

For a given pairing of the columns, the rows are fitted by dynamic programming
over the output's rows: the ground-truth row an output row can be paired with
lies at most as many rows ahead as the ground truth has spanned and soft rows,
so this costs time proportional to the output's rows times that number. Columns
are fitted the same way for a given pairing of the rows. A direction has
*options* if a soft ground-truth line may be left out or an empty output line may
meet a spanned or soft ground-truth line; a direction without options is paired
canonically whatever the other does. Where at most one direction has options
(the common case), one fitting of that direction gives the best form. Where both
have, rows and columns are fitted in turn until neither changes, from two
starting points (rows first, columns first); that finds a form that no change of
rows alone or columns alone improves, not necessarily the best of all.

Among forms with the same rank, the one that leaves out the most optional lines
is used for ``table_cell_f1``; ``teds_policy`` is given every form of that rank that the
fitting found (leaving out the most, and keeping the most optional lines) and
uses the one it scores highest. An empty output line that is kept is compared as
empty cells, however its cells were divided, so where it stands cannot matter.

An output row span that reaches past the end of its row group is read both ways
(:meth:`docularity.scoring.grid.Layout.extended_to`): cut there, as a browser
draws it, and extended by the rows it names, as the WHATWG table model forms the
table, but to at most the ground-truth table's number of rows; the better form
is used.

Pairing
-------
Content similarity between a ground-truth table and an output table is, in this
order: the number of matched cells of the pair; the number of repeated cells;
the Dice coefficient of their token multisets, ``2 * |A & B| / (|A| + |B|)``. The
pairing is the assignment of ``min(p, q)`` pairs among ``p`` ground-truth and
``q`` output tables that is best in that order
(:mod:`docularity.scoring.assignment`, on exact integers); among several such
assignments, the lexicographically first. A pair of that assignment that shares
no content (no matched cell, no repeated cell and a token similarity of 0) is
then not made: tables that share no content stay unpaired (decision B3, ADR
0022, with the smallest threshold there is, so there is no tuning knob). Tables
left over on either side are unmatched. Both table metrics use this one
pairing, computed once per document (:func:`compare_tables`). Dropping such
pairs changes no other pair: their weight is 0, so the assignment is also a
best one among those that leave them out.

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
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from fractions import Fraction

from docularity.scoring.assignment import max_similarity_assignment
from docularity.scoring.grid import Grid, GridCell, Layout, LineKind, canonical, reading_tokens

#: (matched, repeated, -wrong): what an output line contributes in one pairing.
type _Score = tuple[int, int, int]
#: (matched, -wrong, -difference in shape, repeated)
type _Rank = tuple[int, int, int, int]


@dataclass(frozen=True)
class CellTally:
    matched: int
    wrong: int
    repeated: int
    """Sanctioned repetitions of a merged cell's value: counted as nothing."""


@dataclass(frozen=True)
class TablePair:
    reference: Grid
    """The ground-truth table in the form used (soft lines possibly left out)."""
    output: Grid
    """The output table in the canonical form that agrees best with ``reference``."""
    tally: CellTally
    forms: tuple[tuple[Grid, Grid], ...] = ()
    """Every (ground truth, output) form of the same rank that the fitting found,
    the one above first."""


@dataclass(frozen=True)
class Alignment:
    pairs: tuple[TablePair, ...]
    """In ground-truth order."""
    missing: tuple[Grid, ...]
    """Ground-truth tables without a partner."""
    extra: tuple[Grid, ...]
    """Output tables without a partner."""
    partners: tuple[int | None, ...] = ()
    """For each ground-truth table, in order, the position of its partner among the output
    tables, or None where it has none. ``pairs`` holds the pairs as they were fitted, which
    may be a form of the output table and not the table itself; this says which table."""


def accepts(reference: GridCell, output: GridCell, *, markers_possible: bool) -> bool:
    """True if ``output`` holds a text that ``reference`` accepts."""
    return output.text.spells(reference.target, markers_possible=markers_possible)


def _judge(
    reference: Grid, row: int | None, col: int | None, cell: GridCell, *, markers_possible: bool
) -> _Score:
    """What one output cell with text contributes where its anchor lands."""
    content = bool(cell.text.content(markers_possible=markers_possible))
    if row is None or col is None:
        return (0, 0, -1) if content else (0, 0, 0)
    owner = reference.owner(row, col)
    if accepts(owner, cell, markers_possible=markers_possible):
        if not owner.text.tokens:
            return (0, 0, 0)
        return (1, 0, 0) if owner.anchor == (row, col) else (0, 1, 0)
    return (0, 0, -1) if content else (0, 0, 0)


def judge_cells(reference: Grid, output: Grid, *, markers_possible: bool) -> CellTally:
    """Judge every output cell of one pair of tables."""
    matched = wrong = repeated = 0
    for cell in output.cells:
        if cell.text.blank:
            continue
        inside = cell.row < reference.n_rows and cell.col < reference.n_cols
        got = _judge(
            reference,
            cell.row if inside else None,
            cell.col if inside else None,
            cell,
            markers_possible=markers_possible,
        )
        matched += got[0]
        repeated += got[1]
        wrong -= got[2]
    return CellTally(matched=matched, wrong=wrong, repeated=repeated)


# --------------------------------------------------------------------------
# Fitting
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class _Lines:
    """How the lines of one direction are paired: ``out[k]`` with ``ref[k]``.

    Output lines kept beyond the end of ``ref`` land outside the ground truth;
    ground-truth lines beyond the end of ``out`` have no partner.
    """

    out: tuple[int, ...]
    ref: tuple[int, ...]
    kept_blank: frozenset[int]
    """Empty output lines kept as placeholders."""

    def partner(self) -> dict[int, int]:
        """Output line -> the ground-truth line it is paired with (lines landing
        outside are not in it)."""
        return dict(zip(self.out, self.ref, strict=False))

    @property
    def shape(self) -> int:
        return abs(len(self.out) - len(self.ref))


def _add(a: tuple[int, ...], b: tuple[int, ...]) -> tuple[int, ...]:
    return tuple(x + y for x, y in zip(a, b, strict=True))


def _fit_lines(
    held: Sequence[bool],
    kinds: Sequence[LineKind],
    score: Callable[[int, int], _Score],
    outside: Sequence[int],
    *,
    keep_optional: bool,
) -> _Lines:
    """The best pairing of one direction's lines, by dynamic programming.

    ``held[i]`` says whether output line ``i`` holds anything; ``kinds`` are the
    ground-truth lines. ``score(i, q)`` is what output line ``i`` contributes when
    paired with ground-truth line ``q``, ``outside[i]`` how many wrong cells it has
    when it lands outside. Ties go to the pairing that keeps the fewest optional
    lines, or the most with ``keep_optional``.

    The state after output line ``i`` is the ground-truth line ``j`` reached;
    ``j - i`` moves only where lines are left out or kept as placeholders, so
    there are at most as many states per output line as the ground truth has
    spanned and soft lines, plus one.
    """
    n, m = len(held), len(kinds)
    tail_hard = [0] * (m + 1)
    for q in range(m - 1, -1, -1):
        tail_hard[q] = tail_hard[q + 1] + (kinds[q] != LineKind.SOFT)
    rest_wrong = [0] * (n + 1)
    rest_held = [0] * (n + 1)
    for i in range(n - 1, -1, -1):
        rest_wrong[i] = rest_wrong[i + 1] + (outside[i] if held[i] else 0)
        rest_held[i] = rest_held[i + 1] + held[i]
    sign = 1 if keep_optional else -1
    #: state (i, j): output lines < i and ground-truth lines < j are decided.
    #: value: (rank: matched, -wrong, -shape, repeated, preference; previous state; action)
    best: list[dict[int, tuple[tuple[int, ...], tuple[int, int] | None, str]]] = [
        {} for _ in range(n + 1)
    ]
    best[0][0] = ((0, 0, 0, 0, 0), None, "")

    def offer(
        i: int, j: int, rank: tuple[int, ...], previous: tuple[int, int], action: str
    ) -> None:
        known = best[i].get(j)
        if known is None or rank > known[0]:
            best[i][j] = (rank, previous, action)

    def expand(i: int, j: int) -> None:
        rank = best[i][j][0]
        if j < m and kinds[j] == LineKind.SOFT:
            offer(i, j + 1, _add(rank, (0, 0, 0, 0, -sign)), (i, j), "drop-ref")
        if i == n:
            return
        if not held[i]:
            offer(i + 1, j, rank, (i, j), "drop-out")
            if j < m and kinds[j] != LineKind.HARD:
                offer(i + 1, j + 1, _add(rank, (0, 0, 0, 0, sign)), (i, j), "keep")
        elif j < m:
            matched, repeated, wrong = score(i, j)
            offer(i + 1, j + 1, _add(rank, (matched, wrong, 0, repeated, 0)), (i, j), "pair")
        else:
            offer(i + 1, j, _add(rank, (0, -outside[i], -1, 0, 0)), (i, j), "outside")

    for i in range(n + 1):
        if i < n and list(best[i]) == [m]:
            # Past the end of the ground truth: the rest lands outside.
            rank = _add(best[i][m][0], (0, -rest_wrong[i], -rest_held[i], 0, 0))
            best[n][m] = (rank, (i, m), "rest")
            break
        # Leaving out a soft line adds a state with the same i and a larger j, so
        # the states of one i are taken in increasing j, including those added.
        for j in range(min(best[i], default=m + 1), m + 1):
            if j in best[i]:
                expand(i, j)

    final_j = max(best[n], key=lambda j: (_add(best[n][j][0], (0, 0, -tail_hard[j], 0, 0)), -j))
    unpaired = [q for q in range(final_j, m) if kinds[q] != LineKind.SOFT]
    kept_blank: set[int] = set()
    state: tuple[int, int] | None = (n, final_j)
    paired_out: list[int] = []
    paired_ref: list[int] = []
    outside_out: list[int] = []
    while state is not None:
        i, j = state
        _, previous, action = best[i][j]
        if action in ("pair", "keep"):
            paired_out.append(i - 1)
            paired_ref.append(j - 1)
            if action == "keep":
                kept_blank.add(i - 1)
        elif action == "outside":
            outside_out.append(i - 1)
        elif action == "rest" and previous is not None:
            outside_out.extend(line for line in range(n - 1, previous[0] - 1, -1) if held[line])
        state = previous
    return _Lines(
        out=tuple(paired_out[::-1] + outside_out[::-1]),
        ref=tuple(paired_ref[::-1] + unpaired),
        kept_blank=frozenset(kept_blank),
    )


def _has_options(held: Sequence[bool], kinds: Sequence[LineKind]) -> bool:
    """True if a pairing of these lines can differ from :func:`_canonical_lines`:
    a soft ground-truth line may be left out, or an empty output line kept where
    a spanned or soft ground-truth line is. Otherwise :func:`_fit_lines` has one
    path only, the canonical one, whatever the scores."""
    return LineKind.SOFT in kinds or (not all(held) and any(k != LineKind.HARD for k in kinds))


def _canonical_lines(held: Sequence[bool], kinds: Sequence[LineKind]) -> _Lines:
    """Every line that holds something, paired in order; soft ground-truth lines left out."""
    return _Lines(
        out=tuple(line for line, holds in enumerate(held) if holds),
        ref=tuple(q for q, kind in enumerate(kinds) if kind != LineKind.SOFT),
        kept_blank=frozenset(),
    )


class _Fitter:
    """Fitting one output table to one ground-truth table.

    Cells that land outside the ground truth are wrong wherever they land, so
    they are counted, not judged: the work per pairing is proportional to the
    output cells in rows and columns that are paired.
    """

    def __init__(self, reference: Grid, layout: Layout, *, markers_possible: bool) -> None:
        self.reference = reference
        self.layout = layout
        self.markers_possible = markers_possible
        self.held_rows = [row in layout.held_rows for row in range(layout.n_rows)]
        self.held_cols = [col in layout.held_cols for col in range(layout.n_cols)]
        self.cells = layout.text_cells
        self.content = layout.content(markers_possible=markers_possible)
        self.at = layout.text_at
        self.by_row = layout.text_by_row
        self.row_content = layout.content_per_line(markers_possible=markers_possible, rows=True)
        self.col_content = layout.content_per_line(markers_possible=markers_possible, rows=False)
        self.total_content = sum(self.row_content)
        self._judged: dict[tuple[int, int, int], _Score] = {}

    def judge(self, index: int, row: int | None, col: int | None) -> _Score:
        if row is None or col is None:
            return (0, 0, -1) if self.content[index] else (0, 0, 0)
        key = (index, row, col)
        known = self._judged.get(key)
        if known is None:
            known = _judge(
                self.reference, row, col, self.cells[index], markers_possible=self.markers_possible
            )
            self._judged[key] = known
        return known

    def rows_given(self, cols: _Lines, *, keep_optional: bool) -> _Lines:
        partner = cols.partner()

        def score(row: int, q: int) -> _Score:
            matched = repeated = wrong = 0
            for index in self.by_row.get(row, ()):
                got = self.judge(index, q, partner.get(self.cells[index].col))
                matched, repeated, wrong = matched + got[0], repeated + got[1], wrong + got[2]
            return matched, repeated, wrong

        return _fit_lines(
            self.held_rows,
            self.reference.row_kinds,
            score,
            self.row_content,
            keep_optional=keep_optional,
        )

    def cols_given(self, rows: _Lines, *, keep_optional: bool) -> _Lines:
        paired = list(rows.partner().items())

        def score(col: int, p: int) -> _Score:
            matched = repeated = 0
            wrong = -self.col_content[col]
            for row, q in paired:
                index = self.at.get((row, col))
                if index is None:
                    continue
                got = self.judge(index, q, p)
                matched, repeated = matched + got[0], repeated + got[1]
                wrong += got[2] + self.content[index]
            return matched, repeated, wrong

        return _fit_lines(
            self.held_cols,
            self.reference.col_kinds,
            score,
            self.col_content,
            keep_optional=keep_optional,
        )

    def rank(self, rows: _Lines, cols: _Lines) -> _Rank:
        col_partner = cols.partner()
        matched = repeated = 0
        wrong = -self.total_content
        for row, q in rows.partner().items():
            for index in self.by_row.get(row, ()):
                got = self.judge(index, q, col_partner.get(self.cells[index].col))
                matched, repeated = matched + got[0], repeated + got[1]
                wrong += got[2] + self.content[index]
        return matched, wrong, -(rows.shape + cols.shape), repeated

    def ascend(self, *, rows_first: bool, keep_optional: bool) -> tuple[_Rank, _Lines, _Lines]:
        """Fit rows and columns in turn until neither changes."""
        rows = _canonical_lines(self.held_rows, self.reference.row_kinds)
        cols = _canonical_lines(self.held_cols, self.reference.col_kinds)
        if rows_first:
            rows = self.rows_given(cols, keep_optional=keep_optional)
        current = self.rank(rows, cols)
        while True:
            # Each step is the best for the other direction as it stands, so the
            # rank never falls; it stops when it no longer rises.
            new_cols = self.cols_given(rows, keep_optional=keep_optional)
            new_rows = self.rows_given(new_cols, keep_optional=keep_optional)
            rank = self.rank(new_rows, new_cols)
            improved = rank > current
            rows, cols, current = new_rows, new_cols, rank
            if not improved:
                return current, rows, cols

    def form(self, rows: _Lines, cols: _Lines) -> tuple[Grid, Grid]:
        """The (ground truth, output) grids of a pairing."""
        reference = self.reference
        if rows.ref != tuple(range(reference.n_rows)) or cols.ref != tuple(range(reference.n_cols)):
            reference = canonical(
                reference,
                {line: index for index, line in enumerate(rows.ref)},
                {line: index for index, line in enumerate(cols.ref)},
            )
        plain_rows = tuple(line for line, holds in enumerate(self.held_rows) if holds)
        plain_cols = tuple(line for line, holds in enumerate(self.held_cols) if holds)
        if (rows.out, cols.out) == (plain_rows, plain_cols) and not (
            rows.kept_blank or cols.kept_blank
        ):
            return reference, self.layout.grid
        output = canonical(
            self.layout,
            {line: index for index, line in enumerate(rows.out)},
            {line: index for index, line in enumerate(cols.out)},
            dissolve_rows=rows.kept_blank,
            dissolve_cols=cols.kept_blank,
        )
        return reference, output


def fit(reference: Grid, output: Layout, *, markers_possible: bool) -> TablePair:
    """The form of ``output`` (and of ``reference``) that agrees best (see "Fitting")."""
    layouts = [output]
    extended = output.extended_to(reference.n_rows)
    if extended is not None:
        layouts.append(extended)
    #: Every form found, with its rank. The rank holds the form's matched,
    #: repeated and wrong cells: the fitting judges each output cell where the
    #: form puts it, as judge_cells() would.
    found: list[tuple[_Rank, _Fitter, _Lines, _Lines]] = []
    for layout in layouts:
        fitter = _Fitter(reference, layout, markers_possible=markers_possible)
        row_options = _has_options(fitter.held_rows, reference.row_kinds)
        col_options = _has_options(fitter.held_cols, reference.col_kinds)
        if not (row_options and col_options):
            # A direction without options is fitted canonically whatever the other
            # does, so one fitting of the other direction is the best form, and
            # both starts of ascend() would find it.
            for keep_optional in (False, True) if row_options or col_options else (False,):
                rows = _canonical_lines(fitter.held_rows, reference.row_kinds)
                cols = _canonical_lines(fitter.held_cols, reference.col_kinds)
                if row_options:
                    rows = fitter.rows_given(cols, keep_optional=keep_optional)
                elif col_options:
                    cols = fitter.cols_given(rows, keep_optional=keep_optional)
                found.append((fitter.rank(rows, cols), fitter, rows, cols))
            continue
        for keep_optional in (False, True):
            for rows_first in (True, False):
                rank, rows, cols = fitter.ascend(rows_first=rows_first, keep_optional=keep_optional)
                found.append((rank, fitter, rows, cols))
    top = max(rank for rank, _, _, _ in found)
    forms: list[tuple[Grid, Grid]] = []
    built: list[tuple[_Fitter, _Lines, _Lines]] = []
    for rank, fitter, rows, cols in found:
        if rank != top or (fitter, rows, cols) in built:
            continue
        built.append((fitter, rows, cols))
        form = fitter.form(rows, cols)
        if form not in forms:
            forms.append(form)
    grid_reference, grid_output = forms[0]
    tally = CellTally(matched=top[0], wrong=-top[1], repeated=top[3])
    return TablePair(reference=grid_reference, output=grid_output, tally=tally, forms=tuple(forms))


# --------------------------------------------------------------------------
# Pairing
# --------------------------------------------------------------------------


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
            pairs=(),
            missing=tuple(reference),
            extra=tuple(layout.grid for layout in output),
            partners=(None,) * len(reference),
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
    # B3 (ADR 0022): a pair with nothing in common (no matched cell, no repeated
    # cell, no token in common in any reading) is not made.
    assigned = {
        index: partner
        for index, partner in max_similarity_assignment(weights)
        if weights[index][partner] > 0
    }
    taken = set(assigned.values())
    return Alignment(
        pairs=tuple(
            fitted[index][assigned[index]] for index in range(len(reference)) if index in assigned
        ),
        missing=tuple(grid for index, grid in enumerate(reference) if index not in assigned),
        extra=tuple(layout.grid for index, layout in enumerate(output) if index not in taken),
        partners=tuple(assigned.get(index) for index in range(len(reference))),
    )


class _Shared:
    """The last alignment computed, so that both table metrics use the same one."""

    key: tuple[object, object, bool] | None = None
    value: Alignment | None = None


def compare_tables(
    reference: Sequence[Grid], output: Sequence[Layout], *, markers_possible: bool
) -> Alignment:
    """:func:`align`, computed once for the same ground truth and output objects.

    The two table metrics score the same document one after the other; the
    second gets the first's alignment instead of computing it again. The
    objects themselves are kept, so the identity check cannot be fooled by an
    address reused after a free.
    """
    key = (reference, output, markers_possible)
    if (
        _Shared.key is not None
        and _Shared.key[0] is reference
        and _Shared.key[1] is output
        and _Shared.key[2] == markers_possible
        and _Shared.value is not None
    ):
        return _Shared.value
    value = align(reference, output, markers_possible=markers_possible)
    _Shared.key, _Shared.value = key, value
    return value
