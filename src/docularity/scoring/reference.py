"""Projections of a ground-truth tree into the views the scorers compare (SPEC 3.5).

Only the tree is read. Nothing an engine produced can reach this module, so a
reference, and with it the question of which metrics apply to a document, is a
function of the ground truth alone.
"""

from __future__ import annotations

import itertools
from collections.abc import Sequence, Set
from dataclasses import dataclass
from typing import Final

from docularity.corpus.tree import (
    DocTree,
    FootnoteRef,
    Heading,
    Inline,
    Table,
    Text,
    cell_blocks,
    inline_text,
    iter_inline_runs,
    iter_inlines,
)
from docularity.scoring.grid import Grid, GridCell, Layout
from docularity.scoring.normalize import normalize_text
from docularity.scoring.pieces import UnitText
from docularity.scoring.tokens import tokenize

#: Bump when a reference view would differ for any tree.
REFERENCE_PROJECTION_VERSION: Final = "4"


@dataclass(frozen=True)
class Repeatable:
    """A text the policy lets an output repeat as a whole.

    * A header or footer text may be repeated any number of times and still
      counts once (policy section 2): ``extra`` is None.
    * The value of a merged cell covering k grid positions may be written into
      each of them (policy 4.1, "duplicated"): ``extra`` is k - 1, added up over
      all merged cells holding the same value.
    """

    tokens: tuple[str, ...]
    extra: int | None
    """How many occurrences beyond the reference's own are allowed; None for any number."""
    in_reference: int
    """How often the token sequence occurs in the reference tokens."""


@dataclass(frozen=True)
class TextReference:
    """The text view of a document (policy sections 2, 4.1 and 5)."""

    tokens: tuple[str, ...]
    """Every token that must appear, in document order: body, then footnotes,
    then each distinct header or footer text once."""

    repeatable: tuple[Repeatable, ...]
    """Texts an output may repeat as a whole, longest first."""

    n_footnotes: int
    """How many footnotes the document has. Each comes with reference markers
    that an engine may or may not render (policy section 2)."""


#: A unit with at most this many footnote references gets a variant for every
#: choice of notes placed inline; beyond that only "none" and "all".
MAX_INLINE_NOTES: Final = 3


@dataclass(frozen=True)
class ReferenceHeading:
    level: int
    tokens: tuple[str, ...]
    variants: tuple[tuple[str, ...], ...] = ()
    """Every token sequence that is this heading's text: ``tokens`` first, then,
    if the heading holds footnote references, the text with the notes placed
    inline at their references (policy section 2: "Inline placement of the
    footnote text is also accepted")."""

    @property
    def accepted(self) -> tuple[tuple[str, ...], ...]:
        return self.variants or (self.tokens,)


@dataclass(frozen=True)
class HeadingReference:
    """The heading view of a document (policy section 3)."""

    headings: tuple[ReferenceHeading, ...]
    """Every heading of the body that has text, in document order."""

    region_texts: frozenset[tuple[str, ...]] = frozenset()
    """Header and footer texts: each region as a whole and each of its
    paragraphs. They are "not part of the heading sequence" (policy section 2),
    whatever markup an engine gives them."""

    n_footnotes: int = 0
    """How many footnotes the document has (see :class:`TextReference`)."""


@dataclass(frozen=True)
class TableReference:
    """The table view of a document (policy section 4)."""

    tables: tuple[Grid, ...]
    """Every table that holds text, as a canonical grid, in document order."""

    n_footnotes: int
    """How many footnotes the document has (see :class:`TextReference`)."""

    @property
    def n_cells(self) -> int:
        """How many cells with text the tables have: the units of ``table_cell_f1``."""
        return sum(1 for table in self.tables for cell in table.cells if cell.text.tokens)


@dataclass(frozen=True)
class Reference:
    """All views of one ground-truth document."""

    text: TextReference
    headings: HeadingReference
    tables: TableReference


def run_tokens(inlines: Sequence[Inline]) -> list[str]:
    """Tokens of one text-bearing unit. Footnote references contribute nothing:
    the marker is optional and neither rewarded nor penalized (policy section 2)."""
    return tokenize(normalize_text(inline_text(inlines)))


def count_occurrences(tokens: Sequence[str], pattern: Sequence[str]) -> int:
    """How often ``pattern`` occurs in ``tokens``, not overlapping, left to right."""
    size = len(pattern)
    if size == 0:
        return 0
    wanted = tuple(pattern)
    count = 0
    index = 0
    last = len(tokens) - size
    while index <= last:
        if tuple(tokens[index : index + size]) == wanted:
            count += 1
            index += size
        else:
            index += 1
    return count


def build_text_reference(tree: DocTree) -> TextReference:
    tokens: list[str] = []
    #: token sequence -> extra occurrences allowed (None: any number)
    allowances: dict[tuple[str, ...], int | None] = {}

    for block in tree.blocks:
        if isinstance(block, Table):
            for placed in block.grid().cells:
                cell_tokens = tuple(
                    token
                    for run in iter_inline_runs(cell_blocks(placed.cell))
                    for token in run_tokens(run)
                )
                tokens.extend(cell_tokens)
                covered = placed.cell.rowspan * placed.cell.colspan - 1
                if covered and cell_tokens:
                    allowances[cell_tokens] = (allowances.get(cell_tokens) or 0) + covered
        else:
            for run in iter_inline_runs((block,)):
                tokens.extend(run_tokens(run))

    for footnote in tree.footnotes:
        for run in iter_inline_runs(footnote.blocks):
            tokens.extend(run_tokens(run))

    regions_seen: set[tuple[str, ...]] = set()
    for region in tree.regions:
        region_tokens = tuple(
            token for run in iter_inline_runs(region.blocks) for token in run_tokens(run)
        )
        if not region_tokens or region_tokens in regions_seen:
            continue  # each distinct header or footer text counts once
        regions_seen.add(region_tokens)
        tokens.extend(region_tokens)
        allowances[region_tokens] = None

    repeatable = tuple(
        Repeatable(tokens=pattern, extra=extra, in_reference=count_occurrences(tokens, pattern))
        for pattern, extra in sorted(allowances.items(), key=lambda item: -len(item[0]))
    )
    return TextReference(
        tokens=tuple(tokens), repeatable=repeatable, n_footnotes=len(tree.footnotes)
    )


def _note_texts(tree: DocTree) -> dict[str, str]:
    """The text of each footnote, its paragraphs separated by spaces."""
    return {
        footnote.id: " ".join(inline_text(block.inlines) for block in footnote.blocks)
        for footnote in tree.footnotes
    }


def _text_with_notes(inlines: Sequence[Inline], notes: dict[str, str], inline: Set[str]) -> str:
    """The text of a run with the notes in ``inline`` written out at their references."""
    parts: list[str] = []
    for node in iter_inlines(inlines):
        if isinstance(node, Text):
            parts.append(node.text)
        elif isinstance(node, FootnoteRef) and node.id in inline:
            # Spaces keep the note's first and last word from running into the unit's own.
            parts.append(f" {notes[node.id]} ")
    return "".join(parts)


def unit_variants(
    runs: Sequence[Sequence[Inline]], notes: dict[str, str]
) -> tuple[tuple[str, ...], ...]:
    """Every token sequence that is the text of a unit made of ``runs``.

    The first is the text itself, in which footnote references contribute
    nothing. If the unit holds references, the others have the text of some or
    all of the referenced notes placed inline at the reference.
    """
    referenced = [
        node.id for run in runs for node in iter_inlines(run) if isinstance(node, FootnoteRef)
    ]
    if len(referenced) <= MAX_INLINE_NOTES:
        choices = [
            frozenset(chosen)
            for size in range(len(referenced) + 1)
            for chosen in itertools.combinations(referenced, size)
        ]
    else:
        choices = [frozenset[str](), frozenset(referenced)]
    variants: dict[tuple[str, ...], None] = {}
    for choice in choices:
        tokens = tuple(
            token
            for run in runs
            for token in tokenize(normalize_text(_text_with_notes(run, notes, choice)))
        )
        variants.setdefault(tokens)
    return tuple(variants)


def build_heading_reference(tree: DocTree) -> HeadingReference:
    notes = _note_texts(tree)
    headings: list[ReferenceHeading] = []
    for block in tree.blocks:
        if not isinstance(block, Heading):
            continue
        variants = unit_variants((block.inlines,), notes)
        if variants[0]:
            headings.append(
                ReferenceHeading(level=block.level, tokens=variants[0], variants=variants)
            )
    region_texts: set[tuple[str, ...]] = set()
    for region in tree.regions:
        paragraphs = [tuple(run_tokens(block.inlines)) for block in region.blocks]
        region_texts.update(paragraphs)
        region_texts.add(tuple(token for paragraph in paragraphs for token in paragraph))
    region_texts.discard(())
    return HeadingReference(
        headings=tuple(headings),
        region_texts=frozenset(region_texts),
        n_footnotes=len(tree.footnotes),
    )


def table_grid(table: Table, notes: dict[str, str] | None = None) -> Grid:
    """The canonical grid of a ground-truth table."""
    layout = table.grid()
    cells: list[GridCell] = []
    for placed in layout.cells:
        variants = unit_variants(tuple(iter_inline_runs(cell_blocks(placed.cell))), notes or {})
        cells.append(
            GridCell(
                row=placed.row,
                col=placed.col,
                rowspan=placed.cell.rowspan,
                colspan=placed.cell.colspan,
                text=UnitText.plain(variants[0]),
                variants=variants,
            )
        )
    return Layout(n_rows=layout.n_rows, n_cols=layout.n_cols, cells=tuple(cells)).grid


def build_table_reference(tree: DocTree) -> TableReference:
    notes = _note_texts(tree)
    grids = (table_grid(block, notes) for block in tree.blocks if isinstance(block, Table))
    return TableReference(
        tables=tuple(grid for grid in grids if not grid.blank),
        n_footnotes=len(tree.footnotes),
    )


def build_reference(tree: DocTree) -> Reference:
    return Reference(
        text=build_text_reference(tree),
        headings=build_heading_reference(tree),
        tables=build_table_reference(tree),
    )
