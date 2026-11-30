"""Projections of a ground-truth tree into the views the scorers compare (SPEC 3.5).

Only the tree is read. Nothing an engine produced can reach this module, so a
reference, and with it the question of which metrics apply to a document, is a
function of the ground truth alone.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from docularity.corpus.tree import (
    DocTree,
    Heading,
    Inline,
    Table,
    cell_blocks,
    inline_text,
    iter_inline_runs,
)
from docularity.scoring.grid import Grid, GridCell, Layout
from docularity.scoring.normalize import normalize_text
from docularity.scoring.pieces import UnitText
from docularity.scoring.tokens import tokenize

#: Bump when a reference view would differ for any tree.
REFERENCE_PROJECTION_VERSION: Final = "3"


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


@dataclass(frozen=True)
class ReferenceHeading:
    level: int
    tokens: tuple[str, ...]


@dataclass(frozen=True)
class HeadingReference:
    """The heading view of a document (policy section 3)."""

    headings: tuple[ReferenceHeading, ...]
    """Every heading of the body that has text, in document order."""

    outside: frozenset[tuple[str, ...]]
    """Header and footer texts that are not also the text of a heading. They are
    "not part of the heading sequence" (policy section 2), whatever markup an
    engine gives them."""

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


def build_heading_reference(tree: DocTree) -> HeadingReference:
    headings = tuple(
        ReferenceHeading(level=block.level, tokens=tokens)
        for block in tree.blocks
        if isinstance(block, Heading) and (tokens := tuple(run_tokens(block.inlines)))
    )
    region_texts: set[tuple[str, ...]] = set()
    for region in tree.regions:
        paragraphs = [tuple(run_tokens(block.inlines)) for block in region.blocks]
        region_texts.update(paragraphs)
        region_texts.add(tuple(token for paragraph in paragraphs for token in paragraph))
    region_texts.discard(())
    return HeadingReference(
        headings=headings,
        outside=frozenset(region_texts - {heading.tokens for heading in headings}),
        n_footnotes=len(tree.footnotes),
    )


def table_grid(table: Table) -> Grid:
    """The canonical grid of a ground-truth table."""
    layout = table.grid()
    cells = tuple(
        GridCell(
            row=placed.row,
            col=placed.col,
            rowspan=placed.cell.rowspan,
            colspan=placed.cell.colspan,
            text=UnitText.plain(
                tuple(
                    token
                    for run in iter_inline_runs(cell_blocks(placed.cell))
                    for token in run_tokens(run)
                )
            ),
        )
        for placed in layout.cells
    )
    return Layout(n_rows=layout.n_rows, n_cols=layout.n_cols, cells=cells).grid


def build_table_reference(tree: DocTree) -> TableReference:
    grids = (table_grid(block) for block in tree.blocks if isinstance(block, Table))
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
