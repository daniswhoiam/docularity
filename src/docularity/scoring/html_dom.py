"""From engine output to a parsed document.

An engine's output is Markdown, and Markdown may embed HTML (the representation
policy accepts HTML tables explicitly). The scorers give that output the meaning
a renderer would give it:

1. render the Markdown to HTML with a CommonMark parser plus the GFM table,
   strikethrough and footnote extensions, raw HTML passed through;
2. parse the result with an HTML5 parser, which defines a tree for any input,
   however malformed.

Every view (text, headings, tables) is then read off that one tree, so a pipe
table and an HTML table, or an ATX heading and an ``<h2>``, are the same thing to
every scorer. This is how policy section 5 steps 1 and 2 are implemented: syntax
is never "stripped" from a string, it is parsed away, and escapes and entities
are resolved by the parsers.

Nothing here knows which engine produced the output.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cache
from typing import Final, cast
from xml.etree.ElementTree import Element

import html5lib
from markdown_it import MarkdownIt
from mdit_py_plugins.footnote import footnote_plugin

from docularity.scoring.normalize import normalize_text

#: Bump when the parsed tree, the visible-text rules or the footnote-marker
#: rules change for any input.
MARKDOWN_PROJECTION_VERSION: Final = "1"

#: Elements whose content a renderer does not show.
_INVISIBLE: Final = frozenset({"head", "script", "style", "template", "title"})

#: Elements that start and end a line of their own. Text on either side of one
#: is separated by whitespace; text around any other element is not.
_BLOCK: Final = frozenset(
    {
        "address", "article", "aside", "blockquote", "body", "br", "caption", "center",
        "dd", "details", "dialog", "dir", "div", "dl", "dt", "fieldset", "figcaption",
        "figure", "footer", "form", "h1", "h2", "h3", "h4", "h5", "h6", "header",
        "hgroup", "hr", "html", "legend", "li", "main", "menu", "nav", "ol", "optgroup",
        "option", "p", "pre", "section", "summary", "table", "tbody", "td", "tfoot",
        "th", "thead", "tr", "ul",
    }
)  # fmt: skip

# Footnote reference markers (policy section 2: "The reference marker in the body
# is optional and neither rewarded nor penalized"). An element is *marker-shaped*
# if its markup says so; bare text is never guessed to be a marker:
#   * Markdown footnote syntax ([^label]), which the footnote extension renders
#     as <sup class="footnote-ref"> and, for the way back, <a class="footnote-backref">;
#   * a <sup> element whose whole text is a marker;
#   * a link to a fragment of the same document (href="#...") whose whole text is
#     a marker or a back-reference arrow.
# Marker-shaped does not mean "is a marker": a table of contents links page
# numbers the same way. So the text of such elements is never thrown away. It is
# tagged, and the scorers decide with the ground truth in hand
# (see docularity.scoring.metrics.text_f1).
_MARKER_TEXT: Final = re.compile(r"^[\[(]?(?:\d{1,3}|[*†‡§¶]{1,3})[\])]?$")
_BACKREF_TEXT: Final = re.compile(r"^[↑↩↵⏎⤴^][\ufe0e\ufe0f]?$")

#: How deep Markdown block structure (quotes, list items) may nest. The Markdown
#: parser silently discards whatever lies deeper than its limit, so output that
#: reaches the limit is refused instead of being scored on partial text.
MAX_BLOCK_NESTING: Final = 200

#: Tokens that open a container whose content is parsed as blocks one level down.
_CONTAINER_OPENERS: Final = frozenset({"blockquote_open", "list_item_open", "footnote_open"})


class ProjectionError(ValueError):
    """Engine output exceeds what the scorers can interpret faithfully."""


@cache
def _markdown_parser() -> MarkdownIt:
    parser = MarkdownIt("commonmark", {"html": True, "maxNesting": MAX_BLOCK_NESTING})
    parser.enable(["table", "strikethrough"])
    parser.use(footnote_plugin)
    return parser


def markdown_to_html(markdown: str) -> str:
    """Render Markdown to HTML. Raises :class:`ProjectionError` at the nesting limit."""
    parser = _markdown_parser()
    env: dict[str, object] = {}
    tokens = parser.parse(markdown, env)
    for token in tokens:
        # The content of a container that opens at level L is parsed at level
        # L + 1, and the parser skips everything at MAX_BLOCK_NESTING or deeper.
        if token.type in _CONTAINER_OPENERS and token.level >= MAX_BLOCK_NESTING - 1:
            raise ProjectionError(
                f"Markdown block structure nests deeper than {MAX_BLOCK_NESTING} levels; "
                "the parser would drop the text inside"
            )
    return parser.renderer.render(tokens, parser.options, env)


def parse_markdown(markdown: str) -> Element:
    """Parse engine output and return the ``<body>`` element of the resulting document.

    Raises :class:`ProjectionError` if the output cannot be interpreted faithfully.
    """
    document = html5lib.parse(  # pyright: ignore[reportUnknownMemberType]  (stubs leave **kwargs untyped)
        markdown_to_html(markdown), treebuilder="etree", namespaceHTMLElements=False
    )
    body = document.find("body")
    if body is None:  # the HTML5 parser always creates a body
        raise AssertionError("HTML parser returned a document without a body")
    return body


def tag_of(element: Element) -> str | None:
    """The lower-case tag name, or None for comments and processing instructions."""
    # Comments are elements whose tag is a function, whatever the stubs say.
    tag = cast("object", element.tag)
    return tag.lower() if isinstance(tag, str) else None


def _class_names(element: Element) -> frozenset[str]:
    return frozenset(element.get("class", "").split())


def is_marker_shaped(element: Element) -> bool:
    """True if ``element`` has the markup of a footnote marker or back-reference."""
    tag = tag_of(element)
    if tag == "sup":
        if "footnote-ref" in _class_names(element):
            return True
        return _MARKER_TEXT.match(normalize_text(_visible_raw_text(element))) is not None
    if tag == "a":
        if "footnote-backref" in _class_names(element):
            return True
        if element.get("href", "").startswith("#"):
            text = normalize_text(_visible_raw_text(element))
            return _MARKER_TEXT.match(text) is not None or _BACKREF_TEXT.match(text) is not None
    return False


@dataclass(frozen=True)
class Segment:
    """A stretch of visible text, not yet normalized."""

    text: str
    marker: bool
    """True if the text sits inside a marker-shaped element."""


def extract_segments(root: Element) -> list[Segment]:
    """Read the visible text under ``root`` in document order.

    Block boundaries appear as ``"\n"`` segments, so words on either side of one
    never run together. Invisible elements are left out. Iterative, so
    arbitrarily deep markup cannot exhaust the stack.
    """
    segments: list[Segment] = []
    # Each stack entry is (element, entering): entering=True visits the element,
    # entering=False emits what follows it (its closing boundary and its tail).
    stack: list[tuple[Element, bool]] = [(root, True)]
    while stack:
        element, entering = stack.pop()
        tag = tag_of(element)
        is_block = tag in _BLOCK
        if not entering:
            if is_block:
                segments.append(Segment("\n", marker=False))
            if element is not root and element.tail:
                segments.append(Segment(element.tail, marker=False))
            continue
        stack.append((element, False))
        if tag is None or tag in _INVISIBLE:
            continue
        if is_marker_shaped(element):
            segments.append(Segment(_visible_raw_text(element), marker=True))
            continue
        if is_block:
            segments.append(Segment("\n", marker=False))
        if element.text:
            segments.append(Segment(element.text, marker=False))
        stack.extend((child, True) for child in reversed(element))
    return segments


def _visible_raw_text(element: Element) -> str:
    """All visible text under an element, nested markers included."""
    pieces: list[str] = []
    stack: list[tuple[Element, bool]] = [(element, True)]
    while stack:
        current, entering = stack.pop()
        if not entering:
            if current is not element and current.tail:
                pieces.append(current.tail)
            continue
        stack.append((current, False))
        tag = tag_of(current)
        if tag is None or tag in _INVISIBLE:
            continue
        if current.text:
            pieces.append(current.text)
        stack.extend((child, True) for child in reversed(current))
    return "".join(pieces)


def visible_text(root: Element) -> str:
    """The running text under ``root`` with marker-shaped elements left out."""
    return "".join(segment.text for segment in extract_segments(root) if not segment.marker)
