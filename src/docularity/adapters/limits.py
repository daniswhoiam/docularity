"""The output limits of the adapter contract (SPEC 3.3; ADR 0022, decision B4).

An adapter's output is read and scored within fixed limits on its size, on how
deep its structure nests and on how large its tables are. They are part of the
contract, published here and in ``docs/adapter-contract.md`` ("Output limits"),
so that exceeding one is a property of the engine's output that anyone can
check, never a surprise of the scorers:

* a ``result.json`` larger than :data:`MAX_RESULT_BYTES` is ``malformed``,
  assigned by the runner (ADR 0004, rule 3);
* a valid output that exceeds any other limit is ``unscorable``, assigned by
  ``docularity score``. It scores 0 on every metric that applies and stays in
  every denominator, with a rate of its own in the report (decision D8 of the
  S1 remainder spec).

The values are the ones the scorers have always used (``scoring/grid.py``,
``scoring/html_dom.py`` and the ``teds_policy`` scorer), unchanged. They are
defined here, and the scorers read them from here. Changing a value, or adding
or removing a limit, or what a limit covers, changes which outputs can be
scored, so it bumps :data:`OUTPUT_LIMITS_VERSION`, which every scoring receipt
records.

Versions: 1, the limits as slice 1 published them. 2 (S15-Q15, slice 1.5):
:data:`MAX_TABLE_NODE_PAIRS` also covers ``teds``, ``teds_s``, ``grits_con`` and
``grits_top``; no value changed. The values are fixed: no run can set one.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final, Literal

#: Bump on any change to a value below, or to the set of limits.
OUTPUT_LIMITS_VERSION: Final = "2"

#: The largest ``result.json`` the harness reads, in bytes (64 MiB).
MAX_RESULT_BYTES: Final = 64 * 1024 * 1024

#: How deep Markdown block structure (quotes, list items, footnote definitions)
#: may nest. The Markdown parser silently discards whatever lies deeper than its
#: limit, so output that reaches the limit is refused instead of being scored on
#: partial text.
MAX_BLOCK_NESTING: Final = 200

#: How deep elements may nest in the parsed document. HTML5 tree construction
#: walks the stack of open elements for most tags, so its cost grows with the
#: depth. Markdown nested as deep as :data:`MAX_BLOCK_NESTING` allows gives about
#: 400 open elements; nothing a converter writes comes near this.
MAX_HTML_NESTING: Final = 512

#: The most work the parser may spend on depth: the sum, over every token the
#: tree builder processes (start tags, end tags, text, comments), of the number of
#: elements open when it is processed. Tree construction walks the stack of open
#: elements for end tags and scope checks as well as for pushes, so each token
#: costs up to that much. A megabyte of ordinary markup stays below a tenth of
#: this; a megabyte of tags hundreds of levels deep exceeds it.
MAX_NESTING_WORK: Final = 20_000_000

#: How deep tables may stand inside the cells of other tables. The text of a
#: nested table is also text of every cell around it, so each level reads it again.
MAX_TABLE_NESTING: Final = 8

#: The largest table the scorers lay out, in grid positions (rows times columns,
#: after spans). A table of a few hundred rows has a few thousand positions;
#: spans can declare millions in a few bytes.
MAX_GRID_POSITIONS: Final = 200_000

#: The largest pair of tables a metric compares, as the product of the two tables'
#: sizes in that metric's reading: the nodes of their trees for ``teds_policy``,
#: ``teds`` and ``teds_s`` (the table, its rows and its cells), their grid
#: positions for ``grits_con`` and ``grits_top``. Each of these metrics takes time
#: proportional to it, and ``teds`` memory as well: at this limit about 15 seconds
#: for ``teds_policy``, about 25 seconds and 0.6 GB for ``teds``, about a minute for
#: ``grits_con``. A table of 280 rows and 6 columns has 1,961 nodes and 1,680
#: positions. Two tables that are the same in a metric's reading are recognized
#: without comparing them, at any size. Only a run that computes one of these
#: metrics applies the limit, each metric to its own reading of the pair.
MAX_TABLE_NODE_PAIRS: Final = 4_000_000

type Consequence = Literal["malformed", "unscorable"]


@dataclass(frozen=True)
class OutputLimit:
    """One published limit, as the adapter documentation states it."""

    name: str
    """The constant in this module."""
    value: int
    measure: str
    """What is measured, and in which unit."""
    consequence: Consequence
    """The status of an attempt whose output exceeds the limit."""


#: Every limit, in the order the documentation lists them.
OUTPUT_LIMITS: Final[tuple[OutputLimit, ...]] = (
    OutputLimit(
        "MAX_RESULT_BYTES",
        MAX_RESULT_BYTES,
        "size of `result.json`, in bytes",
        "malformed",
    ),
    OutputLimit(
        "MAX_BLOCK_NESTING",
        MAX_BLOCK_NESTING,
        "nesting depth of Markdown blocks (block quotes, list items, footnote definitions)",
        "unscorable",
    ),
    OutputLimit(
        "MAX_HTML_NESTING",
        MAX_HTML_NESTING,
        "nesting depth of elements in the parsed document",
        "unscorable",
    ),
    OutputLimit(
        "MAX_NESTING_WORK",
        MAX_NESTING_WORK,
        "parsing work on depth: the sum, over every token parsed, of the elements open at it",
        "unscorable",
    ),
    OutputLimit(
        "MAX_TABLE_NESTING",
        MAX_TABLE_NESTING,
        "tables nested inside the cells of other tables, in levels",
        "unscorable",
    ),
    OutputLimit(
        "MAX_GRID_POSITIONS",
        MAX_GRID_POSITIONS,
        "size of one table, in grid positions after spans",
        "unscorable",
    ),
    OutputLimit(
        "MAX_TABLE_NODE_PAIRS",
        MAX_TABLE_NODE_PAIRS,
        "size of a pair of tables that differ, as the product of their sizes: tree nodes for "
        "`teds_policy`, `teds` and `teds_s`, grid positions for `grits_con` and `grits_top`",
        "unscorable",
    ),
)


def limits_table() -> str:
    """The Markdown table of every limit, exactly as ``docs/adapter-contract.md`` holds it."""
    lines = [
        f"Output limits, version {OUTPUT_LIMITS_VERSION} (`src/docularity/adapters/limits.py`):",
        "",
        "| Limit | Value | What is measured | Exceeding it makes the attempt |",
        "|---|---|---|---|",
    ]
    lines += [
        f"| `{limit.name}` | {limit.value:,} | {limit.measure} | `{limit.consequence}` |"
        for limit in OUTPUT_LIMITS
    ]
    return "\n".join(lines) + "\n"
