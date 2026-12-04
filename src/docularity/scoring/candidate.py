"""Projections of an engine's Markdown output into the views the scorers compare (SPEC 3.5).

The output is rendered and parsed once (:mod:`docularity.scoring.html_dom`), and
every view is read off that one tree: the text view, the heading view and the
table view. A pipe table and an HTML table, an ATX heading and an ``<h2>``
element, are therefore the same thing to every scorer.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final
from xml.etree.ElementTree import Element

from docularity.scoring.grid import Layout, output_layouts
from docularity.scoring.html_dom import (
    extract_segments,
    is_invisible,
    parse_markdown,
    shown_children,
    tag_of,
)
from docularity.scoring.pieces import (
    OutputBlock,
    Reading,
    TextPiece,
    UnitText,
    output_blocks,
    text_pieces,
    unit_text,
)

__all__ = [
    "Candidate",
    "OutputBlock",
    "OutputHeading",
    "Reading",
    "TextPiece",
    "output_headings",
    "project_markdown",
    "text_pieces",
]

_HEADING_LEVELS: Final = {f"h{level}": level for level in range(1, 7)}


@dataclass(frozen=True)
class OutputHeading:
    """A heading of the output: an ``h1`` to ``h6`` element, however it was written."""

    level: int
    text: UnitText


@dataclass(frozen=True)
class Candidate:
    """All views of one engine output."""

    text: tuple[TextPiece, ...]
    """Text view: the visible text in output order."""

    headings: tuple[OutputHeading, ...] = ()
    """Heading view: every heading that holds text, in output order."""

    tables: tuple[Layout, ...] = ()
    """Table view: every table that holds text, in output order."""

    blocks: tuple[OutputBlock, ...] = ()
    """The text view as blocks of words (ADR 0028 O1), for the allocation of body and
    furniture."""

    @property
    def text_tokens(self) -> tuple[str, ...]:
        """Tokens of the running text, every marker-shaped element set apart."""
        return tuple(token for piece in self.text for token in piece.tokens)

    @property
    def marker_tokens(self) -> tuple[str, ...]:
        """Tokens that sit inside marker-shaped elements."""
        return tuple(token for piece in self.text for token in piece.marker_tokens)


def output_headings(body: Element) -> tuple[OutputHeading, ...]:
    """Every visible heading element that holds text, in document order.

    Markdown headings and raw HTML headings are the same elements once the
    output is rendered. A heading counts wherever it stands (in a quote, a list
    item or a table cell); one without any text is not a heading of anything. A
    heading element inside another heading is part of that heading's text, not
    a heading of its own: HTML does not let headings nest.
    """
    headings: list[OutputHeading] = []
    stack: list[Element] = [body]
    while stack:
        element = stack.pop()
        if is_invisible(element):
            continue
        level = _HEADING_LEVELS.get(tag_of(element) or "")
        if level is not None:
            text = unit_text(element)
            if not text.blank:
                headings.append(OutputHeading(level=level, text=text))
            continue
        stack.extend(reversed(shown_children(element)))
    return tuple(headings)


def project_markdown(markdown: str) -> Candidate:
    """Project engine output. Raises ``ProjectionError`` if it cannot be interpreted."""
    body = parse_markdown(markdown)
    segments = extract_segments(body)
    return Candidate(
        text=text_pieces(segments),
        headings=output_headings(body),
        tables=output_layouts(body),
        blocks=output_blocks(segments),
    )
