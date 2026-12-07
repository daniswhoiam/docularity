"""Projections of a ground-truth tree into the views the scorers compare (SPEC 3.5).

Only the tree is read. Nothing an engine produced can reach this module, so a
reference, and with it the question of which metrics apply to a document, is a
function of the ground truth alone.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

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
from docularity.scoring.noted import NotedRun, NotedText
from docularity.scoring.pieces import UnitText
from docularity.scoring.tokens import tokenize

if TYPE_CHECKING:
    from docularity.scoring.allocation_reference import AllocationReference

#: Bump when a reference view would differ for any tree. Version 6: the body units,
#: requirements and line texts of the allocation (ADR 0028 section 2.1).
REFERENCE_PROJECTION_VERSION: Final = "6"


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

    words: tuple[str, ...] | None = None
    """The same text as whitespace-delimited words, each normalized, in the same
    order. None: every token is a word of its own."""

    spare_words: tuple[str, ...] = ()
    """Words an output may write once more than :attr:`words` holds them: those of
    a header or footer text that the document carries more than once (it is in
    :attr:`tokens` once)."""

    @property
    def all_words(self) -> tuple[str, ...]:
        return self.tokens if self.words is None else self.words


@dataclass(frozen=True)
class ReferenceHeading:
    level: int
    tokens: tuple[str, ...]
    variants: tuple[tuple[str, ...], ...] = ()
    """Token sequences this heading's text is compared with by distance: ``tokens``
    first, then, if the heading holds footnote references, the text with notes
    placed inline (see :meth:`docularity.scoring.noted.NotedText.variants`)."""
    text: NotedText | None = None
    """The heading's text with its footnote references, for exact comparison."""

    @property
    def accepted(self) -> tuple[tuple[str, ...], ...]:
        return self.variants or (self.tokens,)

    @property
    def target(self) -> NotedText:
        """Every token sequence that is this heading's text (policy section 2:
        "Inline placement of the footnote text is also accepted")."""
        return self.text if self.text is not None else NotedText.plain(self.tokens)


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

    notes_only: tuple[NotedText, ...] = ()
    """Headings of the body that hold footnote references and no text of their own.
    They are not headings to find, but an output may write a note inline there."""


@dataclass(frozen=True)
class TableReference:
    """The table view of a document (policy section 4)."""

    tables: tuple[Grid, ...]
    """Every table that holds text, as a canonical grid, in document order."""

    n_footnotes: int
    """How many footnotes the document has (see :class:`TextReference`)."""

    written: tuple[Table, ...] = ()
    """The same tables as the ground truth writes them, one for each of ``tables`` in the
    same order: every row, cell and span, nothing made canonical. The field-standard table
    metrics read these (S15-Q5 (b)); which tables they are is decided by ``tables``."""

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
    furniture: AllocationReference | None = None
    """What the allocation of body and furniture reads (ADR 0028 section 2.1)."""


def run_tokens(inlines: Sequence[Inline]) -> list[str]:
    """Tokens of one text-bearing unit. Footnote references contribute nothing:
    the marker is optional and neither rewarded nor penalized (policy section 2)."""
    return tokenize(normalize_text(inline_text(inlines)))


def run_words(inlines: Sequence[Inline]) -> list[str]:
    """The normalized words of one text-bearing unit, references contributing nothing."""
    return [word for word in normalize_text(inline_text(inlines)).split(" ") if word]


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
    words: list[str] = []
    spare: list[str] = []
    #: token sequence -> extra occurrences allowed (None: any number)
    allowances: dict[tuple[str, ...], int | None] = {}

    for block in tree.blocks:
        if isinstance(block, Table):
            for placed in block.grid().cells:
                runs = tuple(iter_inline_runs(cell_blocks(placed.cell)))
                cell_tokens = tuple(token for run in runs for token in run_tokens(run))
                tokens.extend(cell_tokens)
                words.extend(word for run in runs for word in run_words(run))
                covered = placed.cell.rowspan * placed.cell.colspan - 1
                if covered and cell_tokens:
                    allowances[cell_tokens] = (allowances.get(cell_tokens) or 0) + covered
        else:
            for run in iter_inline_runs((block,)):
                tokens.extend(run_tokens(run))
                words.extend(run_words(run))

    for footnote in tree.footnotes:
        for run in iter_inline_runs(footnote.blocks):
            tokens.extend(run_tokens(run))
            words.extend(run_words(run))

    regions_seen: set[tuple[str, ...]] = set()
    for region in tree.regions:
        runs = tuple(iter_inline_runs(region.blocks))
        region_tokens = tuple(token for run in runs for token in run_tokens(run))
        region_words = [word for run in runs for word in run_words(run)]
        if not region_tokens:
            continue
        if region_tokens in regions_seen:
            spare.extend(region_words)  # each distinct header or footer text counts once
            continue
        regions_seen.add(region_tokens)
        tokens.extend(region_tokens)
        words.extend(region_words)
        allowances[region_tokens] = None

    repeatable = tuple(
        Repeatable(tokens=pattern, extra=extra, in_reference=count_occurrences(tokens, pattern))
        for pattern, extra in sorted(allowances.items(), key=lambda item: -len(item[0]))
    )
    return TextReference(
        tokens=tuple(tokens),
        repeatable=repeatable,
        n_footnotes=len(tree.footnotes),
        words=tuple(words),
        spare_words=tuple(spare),
    )


def _note_texts(tree: DocTree) -> dict[str, str]:
    """The text of each footnote, its paragraphs separated by spaces."""
    return {
        footnote.id: " ".join(inline_text(block.inlines) for block in footnote.blocks)
        for footnote in tree.footnotes
    }


def noted_text(runs: Sequence[Sequence[Inline]], notes: dict[str, str]) -> NotedText:
    """The text of a unit made of ``runs``, with the notes its references point to."""
    noted: list[NotedRun] = []
    for run in runs:
        texts = [""]
        referred: list[str] = []
        for node in iter_inlines(run):
            if isinstance(node, Text):
                texts[-1] += node.text
            elif isinstance(node, FootnoteRef):
                referred.append(notes[node.id])
                texts.append("")
        noted.append(NotedRun(texts=tuple(texts), notes=tuple(referred)))
    return NotedText(runs=tuple(noted))


def build_heading_reference(tree: DocTree) -> HeadingReference:
    notes = _note_texts(tree)
    headings: list[ReferenceHeading] = []
    notes_only: list[NotedText] = []
    for block in tree.blocks:
        if not isinstance(block, Heading):
            continue
        text = noted_text((block.inlines,), notes)
        if text.tokens:
            headings.append(
                ReferenceHeading(
                    level=block.level, tokens=text.tokens, variants=text.variants(), text=text
                )
            )
        elif text.n_references:
            notes_only.append(text)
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
        notes_only=tuple(notes_only),
    )


def table_grid(table: Table, notes: dict[str, str] | None = None) -> Grid:
    """The canonical grid of a ground-truth table.

    Rows and columns that hold text or a footnote reference stay; a row whose
    cells hold nothing but references is a soft row (see
    :mod:`docularity.scoring.grid`).
    """
    layout = table.grid()
    cells: list[GridCell] = []
    for placed in layout.cells:
        text = noted_text(tuple(iter_inline_runs(cell_blocks(placed.cell))), notes or {})
        cells.append(
            GridCell(
                row=placed.row,
                col=placed.col,
                rowspan=placed.cell.rowspan,
                colspan=placed.cell.colspan,
                text=UnitText.plain(text.tokens),
                variants=text.variants(),
                noted=text,
            )
        )
    grid = Layout(n_rows=layout.n_rows, n_cols=layout.n_cols, cells=tuple(cells)).grid
    if not any(cell.text.tokens for cell in grid.cells):
        return Grid(n_rows=0, n_cols=0, cells=())
    return grid


def build_table_reference(tree: DocTree) -> TableReference:
    notes = _note_texts(tree)
    kept = [
        (grid, block)
        for block in tree.blocks
        if isinstance(block, Table) and not (grid := table_grid(block, notes)).blank
    ]
    return TableReference(
        tables=tuple(grid for grid, _ in kept),
        n_footnotes=len(tree.footnotes),
        written=tuple(block for _, block in kept),
    )


def written_tables(tree: DocTree) -> tuple[Table, ...]:
    """The ground truth's tables as written, one for each table of its table view
    (:attr:`TableReference.written`)."""
    return build_table_reference(tree).written


def build_reference(tree: DocTree) -> Reference:
    from docularity.scoring.allocation_reference import build_allocation_reference

    return Reference(
        text=build_text_reference(tree),
        headings=build_heading_reference(tree),
        tables=build_table_reference(tree),
        furniture=build_allocation_reference(tree),
    )
