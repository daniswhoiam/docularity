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

Rendering must not lose text that the output contains and the policy does not
call syntax. A stock renderer loses it in two places, and both are corrected
here (see the core rules below):

* a footnote definition nobody refers to is dropped, although the policy makes
  the reference marker optional (section 2);
* cells of a pipe-table row beyond the header row's width are dropped, although
  "strip ... pipes" (section 5) keeps what stands between them.

Nothing here knows which engine produced the output.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cache
from typing import Final, SupportsIndex, cast
from xml.etree.ElementTree import Element

import html5lib
from markdown_it import MarkdownIt
from markdown_it.rules_block.table import escapedSplit
from markdown_it.rules_core import StateCore
from markdown_it.token import Token
from mdit_py_plugins.footnote import footnote_plugin

from docularity.scoring.normalize import normalize_text

#: Bump when the parsed tree, the visible-text rules or the marker rules change
#: for any input.
MARKDOWN_PROJECTION_VERSION: Final = "3"

#: Elements whose content a browser does not show by default.
_INVISIBLE: Final = frozenset(
    {
        "canvas", "datalist", "head", "iframe", "noembed", "noframes", "noscript",
        "script", "style", "template", "title",
    }
)  # fmt: skip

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
# is optional and neither rewarded nor penalized"). Text is *marker-shaped* if
# its markup or its characters say so:
#   * a <sup> element whose whole text is a marker;
#   * a link to a fragment of the same document (href="#...") whose whole text is
#     a marker or a back-reference arrow;
#   * a run of Unicode superscript digits, optionally in superscript parentheses,
#     wherever it stands: the plain-text way of writing a marker.
# Markdown footnote syntax ([^label]) renders to the first two shapes. A marker's
# text is a number, a letter, a roman numeral or one to three of the symbols
# * † ‡ § ¶, or several of these separated by commas, semicolons or hyphens
# ("1,2", "1-3"), optionally in brackets or parentheses; a repeated Markdown
# reference renders as "[1:1]". Class attributes play no part: raw HTML in an
# output can set any class. Ordinary digits and letters in running text are
# never guessed to be markers.
# Marker-shaped does not mean "is a marker": a table of contents links page
# numbers the same way, and "m²" is a unit. So such text is never thrown away. It
# is tagged, and the scorers decide with the ground truth in hand
# (see docularity.scoring.metrics.text_f1 and docularity.scoring.pieces).
_SUPERSCRIPT_DIGITS: Final = "⁰¹²³⁴⁵⁶⁷⁸⁹"
_ONE_MARKER: Final = (
    r"(?:\d{1,3}(?::\d{1,3})?|[*†‡§¶]{1,3}|[A-Za-z]|[ivxlcdm]{1,7}|[IVXLCDM]{1,7}"
    rf"|[{_SUPERSCRIPT_DIGITS}]{{1,3}})"
)
_MARKER_TEXT: Final = re.compile(rf"^[\[(]?{_ONE_MARKER}(?: ?[,;-] ?{_ONE_MARKER}){{0,7}}[\])]?$")
_BACKREF_TEXT: Final = re.compile(r"^[↑↩↵⏎⤴^][\ufe0e\ufe0f]?$")
_SUPERSCRIPT_RUN: Final = re.compile(rf"(⁽?[{_SUPERSCRIPT_DIGITS}]{{1,3}}⁾?)")

#: No marker is longer than this many characters or spread over more than this
#: many nodes, so a candidate element is read only this far.
_MARKER_TEXT_LIMIT: Final = 32
_MARKER_NODE_LIMIT: Final = 32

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

#: The most work the parser may spend on depth: the sum, over all elements, of
#: the depth at which each one is opened. A megabyte of ordinary markup stays
#: below a tenth of this; a megabyte nested hundreds of levels deep exceeds it.
MAX_NESTING_WORK: Final = 20_000_000

#: Tokens that open a container whose content is parsed as blocks one level down.
_CONTAINER_OPENERS: Final = frozenset(
    {"blockquote_open", "list_item_open", "footnote_reference_open"}
)

_BYTE_ORDER_MARK: Final = "\ufeff"


class ProjectionError(ValueError):
    """Engine output exceeds what the scorers can interpret faithfully."""


# --------------------------------------------------------------------------
# Markdown: two corrections to what a stock renderer would drop
# --------------------------------------------------------------------------


def _cell_tokens(content: str, line: int, level: int) -> list[Token]:
    opening = Token("td_open", "td", 1)
    opening.block = True
    opening.level = level
    inline = Token("inline", "", 0)
    inline.block = True
    inline.level = level + 1
    inline.content = content
    inline.map = [line, line + 1]
    inline.children = []
    closing = Token("td_close", "td", -1)
    closing.block = True
    closing.level = level
    return [opening, inline, closing]


def _keep_overflow_cells(state: StateCore) -> None:
    """Keep the cells of a pipe-table row that lie beyond the header row's width.

    GFM renders only as many cells per row as the header row has and drops the
    rest. The text between the pipes is not syntax, so it is kept: the row
    simply becomes longer than the header.
    """
    lines = state.src.split("\n")
    tokens: list[Token] = []
    width = 0
    in_head = False
    in_body = False
    pending: list[Token] = []
    for token in state.tokens:
        if token.type == "thead_open":
            in_head, width = True, 0
        elif token.type == "thead_close":
            in_head = False
        elif token.type == "tbody_open":
            in_body = True
        elif token.type == "tbody_close":
            in_body = False
        elif token.type == "th_open" and in_head:
            width += 1
        elif token.type == "tr_open" and in_body and token.map is not None:
            line = token.map[0]
            # Inside a quote or a list item the source line still carries the
            # container's prefix; a table row itself never starts with one.
            cells = escapedSplit(lines[line].lstrip(" \t>")) if line < len(lines) else []
            if cells and cells[0] == "":
                cells.pop(0)
            if cells and cells[-1] == "":
                cells.pop()
            pending = [
                cell_token
                for cell in cells[width:]
                for cell_token in _cell_tokens(cell.strip(), line, token.level + 1)
            ]
        elif token.type == "tr_close" and pending:
            tokens.extend(pending)
            pending = []
        tokens.append(token)
    state.tokens = tokens


def _keep_every_footnote_definition(state: StateCore) -> None:
    """Render every footnote definition where it stands, referenced or not.

    The footnote extension moves the definitions that a reference points at to
    the end and deletes all others, including all but the last of several
    definitions that share a label. The policy makes the reference optional, so
    a definition's text is content whether or not something refers to it.
    Turning each definition into a plain block before the extension's own
    post-processing keeps all of them. Placement is free (policy section 2).

    This rule also holds the nesting check, because it is the last point at
    which a definition's real nesting level is still visible.
    """
    for token in state.tokens:
        if token.type in _CONTAINER_OPENERS and token.level >= MAX_BLOCK_NESTING - 1:
            # The content of a container that opens at level L is parsed at
            # level L + 1, and the parser skips everything at the limit or deeper.
            raise ProjectionError(
                f"Markdown block structure nests deeper than {MAX_BLOCK_NESTING} levels; "
                "the parser would drop the text inside"
            )
        if token.type == "footnote_reference_open":
            token.type = "footnote_definition_open"
            token.tag = "div"
            token.block = True
            token.attrSet("class", "footnote-definition")
        elif token.type == "footnote_reference_close":
            token.type = "footnote_definition_close"
            token.tag = "div"
            token.block = True


@cache
def _markdown_parser() -> MarkdownIt:
    parser = MarkdownIt("commonmark", {"html": True, "maxNesting": MAX_BLOCK_NESTING})
    parser.enable(["table", "strikethrough"])
    parser.use(footnote_plugin)
    parser.core.ruler.after("block", "docularity_overflow_cells", _keep_overflow_cells)
    parser.core.ruler.before(
        "footnote_tail", "docularity_footnote_definitions", _keep_every_footnote_definition
    )
    return parser


def markdown_to_html(markdown: str) -> str:
    """Render Markdown to HTML. Raises :class:`ProjectionError` at the Markdown nesting limit.

    One leading U+FEFF is removed first: at the start of a text it is a byte
    order signature, not content, and left in place it would turn the first
    line's Markdown into literal text.
    """
    return _markdown_parser().render(markdown.removeprefix(_BYTE_ORDER_MARK))


class _OpenElements(list[object]):
    """The parser's stack of open elements, with a bound on depth and on depth-work.

    The bound is exact: it sees every element the parser really opens, whatever
    tags it closes or opens by itself. Counting tags in the source cannot do
    that, because which elements stay open is decided during tree construction.
    """

    work = 0

    def _admit(self) -> None:
        if len(self) >= MAX_HTML_NESTING:
            raise ProjectionError(
                f"HTML elements nest deeper than {MAX_HTML_NESTING} levels; "
                "parsing would take time that grows with the depth"
            )
        self.work += len(self)
        if self.work > MAX_NESTING_WORK:
            raise ProjectionError(
                "the output nests too many elements too deeply to be parsed in reasonable time"
            )

    def append(self, item: object) -> None:
        self._admit()
        super().append(item)

    def insert(self, index: SupportsIndex, item: object) -> None:
        self._admit()
        super().insert(index, item)


@cache
def _tree_builder() -> type:
    """html5lib's ElementTree builder with :class:`_OpenElements` as its stack."""
    base = cast("type", html5lib.getTreeBuilder("etree"))  # pyright: ignore[reportUnknownMemberType]

    def reset(self: object) -> None:
        base.reset(self)  # pyright: ignore[reportAttributeAccessIssue,reportUnknownMemberType]
        # The one place where the parser creates its stack; it only ever pushes
        # with append() and insert() afterwards.
        setattr(self, "openElements", _OpenElements())  # noqa: B010

    return type("BoundedTreeBuilder", (base,), {"reset": reset})


def parse_markdown(markdown: str) -> Element:
    """Parse engine output and return the ``<body>`` element of the resulting document.

    The HTML is parsed the way a browser with scripting enabled parses it, so the
    content of ``noscript`` is text nobody sees. Raises :class:`ProjectionError`
    if the output cannot be interpreted faithfully.
    """
    parser = html5lib.HTMLParser(tree=_tree_builder(), namespaceHTMLElements=False)  # pyright: ignore[reportUnknownMemberType]
    document = cast(
        "Element",
        parser.parse(markdown_to_html(markdown), scripting=True),  # pyright: ignore[reportUnknownMemberType]
    )
    body = document.find("body")
    if body is None:
        # A frameset document has no body, and a browser shows none of its text.
        return Element("body")
    return body


# --------------------------------------------------------------------------
# Reading the parsed document
# --------------------------------------------------------------------------


def tag_of(element: Element) -> str | None:
    """The lower-case tag name, or None for comments and processing instructions."""
    # Comments are elements whose tag is a function, whatever the stubs say.
    tag = cast("object", element.tag)
    return tag.lower() if isinstance(tag, str) else None


def is_invisible(element: Element) -> bool:
    """True if a browser does not show this element or anything inside it.

    By default, that is: without style sheets (CSS is not interpreted) and
    without any interaction.
    """
    tag = tag_of(element)
    if tag is None or tag in _INVISIBLE:
        return True
    if element.get("hidden") is not None:
        return True
    return tag == "dialog" and element.get("open") is None


def is_collapsed(element: Element) -> bool:
    """True for a ``details`` element that is not open: only its summary is shown."""
    return tag_of(element) == "details" and element.get("open") is None


def shown_children(element: Element) -> list[Element]:
    """The children of a visible element that a browser shows by default."""
    if is_collapsed(element):
        return [child for child in element if tag_of(child) == "summary"][:1]
    return list(element)


def _visible_raw_text(element: Element, limit: int | None = None) -> str | None:
    """All visible text under an element, nested markers included.

    With ``limit``, reading stops as soon as the text is longer than that many
    characters, or spread over more than :data:`_MARKER_NODE_LIMIT` nodes, and
    None is returned: the caller only cares about short texts, and must not pay
    for long or deep ones.
    """
    pieces: list[str] = []
    length = 0
    visited = 0
    stack: list[tuple[Element, bool]] = [(element, True)]
    while stack:
        current, entering = stack.pop()
        text: str | None
        if entering:
            visited += 1
            if limit is not None and visited > _MARKER_NODE_LIMIT:
                return None
            stack.append((current, False))
            if is_invisible(current):
                continue
            text = None if is_collapsed(current) else current.text
            stack.extend((child, True) for child in reversed(shown_children(current)))
        else:
            text = current.tail if current is not element else None
        if text:
            pieces.append(text)
            length += len(text)
            if limit is not None and length > limit:
                return None
    return "".join(pieces)


def is_marker_shaped(element: Element) -> bool:
    """True if ``element`` has the markup and the text of a footnote marker."""
    tag = tag_of(element)
    if tag == "sup":
        arrows = False
    elif tag == "a" and element.get("href", "").startswith("#"):
        arrows = True
    else:
        return False
    raw = _visible_raw_text(element, _MARKER_TEXT_LIMIT)
    if raw is None:
        return False
    text = normalize_text(raw)
    if _MARKER_TEXT.match(text) is not None:
        return True
    return arrows and _BACKREF_TEXT.match(text) is not None


@dataclass(frozen=True)
class Segment:
    """A stretch of visible text, not yet normalized."""

    text: str
    marker: bool
    """True if the text sits inside a marker-shaped element."""


def extract_segments(root: Element) -> list[Segment]:
    """Read the visible text under ``root`` in document order.

    Block boundaries appear as ``"\\n"`` segments, so words on either side of one
    never run together. Invisible elements are left out. Iterative, so
    arbitrarily deep markup cannot exhaust the stack.
    """
    segments: list[Segment] = []

    def add_text(text: str) -> None:
        """Running text, with runs of superscript digits tagged as marker-shaped."""
        for index, part in enumerate(_SUPERSCRIPT_RUN.split(text)):
            if part:
                segments.append(Segment(part, marker=index % 2 == 1))

    # Each stack entry is (element, entering): entering=True visits the element,
    # entering=False emits what follows it (its closing boundary and its tail).
    stack: list[tuple[Element, bool]] = [(root, True)]
    while stack:
        element, entering = stack.pop()
        is_block = tag_of(element) in _BLOCK
        if not entering:
            if is_block:
                segments.append(Segment("\n", marker=False))
            if element is not root and element.tail:
                add_text(element.tail)
            continue
        stack.append((element, False))
        if is_invisible(element):
            continue
        if is_marker_shaped(element):
            segments.append(Segment(_visible_raw_text(element) or "", marker=True))
            continue
        if is_block:
            segments.append(Segment("\n", marker=False))
        if element.text and not is_collapsed(element):
            add_text(element.text)
        stack.extend((child, True) for child in reversed(shown_children(element)))
    return segments


def visible_text(root: Element) -> str:
    """The running text under ``root`` with marker-shaped elements left out."""
    return "".join(segment.text for segment in extract_segments(root) if not segment.marker)
