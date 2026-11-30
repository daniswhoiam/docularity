"""Projections of a ground-truth tree into the views the scorers compare (SPEC 3.5).

Only the tree is read. Nothing an engine produced can reach this module, so a
reference, and with it the question of which metrics apply to a document, is a
function of the ground truth alone.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Final

from docularity.corpus.tree import (
    DocTree,
    Inline,
    Table,
    cell_blocks,
    inline_text,
    iter_inline_runs,
)
from docularity.scoring.normalize import normalize_text
from docularity.scoring.tokens import tokenize

#: Bump when a reference view would differ for any tree.
REFERENCE_PROJECTION_VERSION: Final = "1"


@dataclass(frozen=True)
class TextReference:
    """The text view of a document (policy sections 2, 4.1 and 5)."""

    tokens: tuple[str, ...]
    """Every token that must appear, in document order: body, then footnotes,
    then each distinct header or footer text once."""

    optional: Mapping[str, int]
    """Tokens that may appear this many extra times at no cost. A merged cell
    covering k grid positions may have its value repeated in each of them
    (policy 4.1, "duplicated"), so its tokens are optional k - 1 more times."""

    repeatable: tuple[tuple[str, ...], ...]
    """The distinct header and footer texts as token sequences. An engine may
    repeat one any number of times; it counts once (policy section 2)."""

    has_footnotes: bool
    """Whether the document has footnotes, and with them reference markers that
    an engine may or may not render (policy section 2)."""


@dataclass(frozen=True)
class Reference:
    """All views of one ground-truth document."""

    text: TextReference


def run_tokens(inlines: Sequence[Inline]) -> list[str]:
    """Tokens of one text-bearing unit. Footnote references contribute nothing:
    the marker is optional and neither rewarded nor penalized (policy section 2)."""
    return tokenize(normalize_text(inline_text(inlines)))


def build_text_reference(tree: DocTree) -> TextReference:
    tokens: list[str] = []
    optional: Counter[str] = Counter()

    for block in tree.blocks:
        if isinstance(block, Table):
            for placed in block.grid().cells:
                cell_tokens = [
                    token
                    for run in iter_inline_runs(cell_blocks(placed.cell))
                    for token in run_tokens(run)
                ]
                tokens.extend(cell_tokens)
                covered = placed.cell.rowspan * placed.cell.colspan - 1
                if covered:
                    for token in cell_tokens:
                        optional[token] += covered
        else:
            for run in iter_inline_runs((block,)):
                tokens.extend(run_tokens(run))

    for footnote in tree.footnotes:
        for run in iter_inline_runs(footnote.blocks):
            tokens.extend(run_tokens(run))

    repeatable: list[tuple[str, ...]] = []
    for region in tree.regions:
        region_tokens = tuple(
            token for run in iter_inline_runs(region.blocks) for token in run_tokens(run)
        )
        if region_tokens and region_tokens not in repeatable:
            repeatable.append(region_tokens)
            tokens.extend(region_tokens)

    return TextReference(
        tokens=tuple(tokens),
        optional=dict(sorted(optional.items())),
        repeatable=tuple(repeatable),
        has_footnotes=len(tree.footnotes) > 0,
    )


def build_reference(tree: DocTree) -> Reference:
    return Reference(text=build_text_reference(tree))
