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
from collections.abc import Iterator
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
#: for any input. Version 5: block boundaries say where a typed list label may
#: begin a line (ADR 0022 A4).
MARKDOWN_PROJECTION_VERSION: Final = "5"

#: Elements whose content a browser does not show by default (WHATWG HTML,
#: "Rendering"): those the user agent style sheet of section 15.3.1 sets to
#: ``display: none``; ``noscript``, because the document is read as a browser with
#: scripting reads it; and the replaced elements of section 15.4 whose content is
#: fallback content a browser does not render (``audio``, ``video``, ``iframe``,
#: ``embed``, and ``canvas``, which represents embedded content where scripting is
#: enabled); and the widgets of section 15.5 that depict a gauge (``meter``) or a
#: progress bar (``progress``) instead of their content. ``object`` is handled in
#: :func:`is_invisible`.
_INVISIBLE: Final = frozenset(
    {
        "area", "audio", "base", "basefont", "canvas", "datalist", "embed", "head",
        "iframe", "link", "meta", "meter", "noembed", "noframes", "noscript", "param",
        "progress", "rp", "script", "style", "template", "title", "video",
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

# What "marker-shaped" means. This is the one statement of it; the metrics
# refer to it (ADR 0006).
#
# Footnote reference markers (policy section 2: "The reference marker in the body
# is optional and neither rewarded nor penalized"). Output text is *marker-shaped*
# if its markup or its characters say so. There are exactly three shapes:
#   * a <sup> element whose whole visible text, normalized, is a marker
#     (_MARKER_TEXT);
#   * a link to a fragment of the same document (href="#...") whose whole visible
#     text, normalized, is a marker or a back-reference arrow (_BACKREF_TEXT);
#   * a run of Unicode superscript digits, optionally in superscript parentheses,
#     wherever it stands: the plain-text way of writing a marker. A run longer
#     than three digits is cut, from its start, into pieces of at most three
#     digits, and each piece is an element of its own (_SUPERSCRIPT_RUN). Unicode
#     digits carry no element boundary, so two adjacent references such as notes
#     10 and 11 ("¹⁰¹¹") cannot be told from one number; <sup> says where an
#     element ends (Q76, decided (c) on 2026-12-03). Each piece counts against
#     the marker allowance where a metric has one, and a run that matches content
#     is still read as content.
# Markdown footnote syntax ([^label]) renders to the first two shapes. A marker's
# text is one to three digits, optionally followed by a colon and one to three more
# (a repeated Markdown reference renders as "[1:1]"),
# one letter, a roman numeral of up to seven letters in one case, one to three of
# the symbols * † ‡ § ¶, or one to three superscript digits, or up to eight of
# these joined by commas, semicolons or hyphens ("1,2", "1-3"), optionally in
# brackets or parentheses. A <sup> or a link whose text is longer is not
# marker-shaped: "<sup>1011</sup>" is content. Class attributes play no part:
# raw HTML in an output can set any class. Ordinary digits and letters in running
# text are never guessed to be markers.
# Nesting (Q58, decided (c), ADR 0022 B6): a marker-shaped element may hold
# another, a link into the document whose text is a number and a footnote marker,
# <a href="#a1">2<sup>1</sup></a>. The inner element is an element of its own
# inside the outer one: the outer one is set apart as a whole or kept, and if
# kept, the inner one is decided on its own. An element whose whole text is one
# element inside it (a Markdown footnote reference, a link inside a superscript)
# is that one element.
# Marker-shaped does not mean "is a marker": a table of contents links page
# numbers the same way, and "m²" is a unit. So such text is never thrown away. It
# is tagged, and each metric decides with the ground truth in hand. A metric
# lets a marker-shaped element be a marker only in a document whose ground truth
# has footnotes; the output's own footnotes play no part in that.
# (See docularity.scoring.metrics.text_f1 and docularity.scoring.pieces.)
_SUPERSCRIPT_DIGITS: Final = "⁰¹²³⁴⁵⁶⁷⁸⁹"
_ONE_MARKER: Final = (
    r"(?:\d{1,3}(?::\d{1,3})?|[*†‡§¶]{1,3}|[A-Za-z]|[ivxlcdm]{1,7}|[IVXLCDM]{1,7}"
    rf"|[{_SUPERSCRIPT_DIGITS}]{{1,3}})"
)
_MARKER_TEXT: Final = re.compile(rf"^[\[(]?{_ONE_MARKER}(?: ?[,;-] ?{_ONE_MARKER}){{0,7}}[\])]?$")
_BACKREF_TEXT: Final = re.compile(r"^[↑↩↵⏎⤴^][\ufe0e\ufe0f]?$")
_SUPERSCRIPT_RUN: Final = re.compile(rf"(⁽?[{_SUPERSCRIPT_DIGITS}]{{1,3}}⁾?)")

#: Kinds of block boundary (:attr:`Segment.boundary`). A typed list label
#: (:mod:`docularity.scoring.labels`) may begin the text after the start of a
#: list item and after any boundary inside a table cell; the start of a heading
#: cancels that, and any other boundary leaves it as it is.
BOUNDARY: Final = 1
OPENS_ITEM: Final = 2
OPENS_HEADING: Final = 3

_CELLS: Final = frozenset({"td", "th"})
_HEADINGS: Final = frozenset({"h1", "h2", "h3", "h4", "h5", "h6"})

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

#: The most work the parser may spend on depth: the sum, over every token the
#: tree builder processes (start tags, end tags, text, comments), of the number of
#: elements open when it is processed. Tree construction walks the stack of open
#: elements for end tags and scope checks as well as for pushes, so each token
#: costs up to that much. A megabyte of ordinary markup stays below a tenth of
#: this; a megabyte of tags hundreds of levels deep exceeds it.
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

    The bounds are exact: they see every element the parser really opens,
    whatever tags it closes or opens by itself, and every token it processes.
    Counting tags in the source cannot do that, because which elements stay open
    is decided during tree construction.
    """

    work = 0

    def charge(self) -> None:
        """Account for one token processed with this stack open."""
        self.work += len(self)
        if self.work > MAX_NESTING_WORK:
            raise ProjectionError(
                "the output nests too many elements too deeply to be parsed in reasonable time"
            )

    def _admit(self) -> None:
        if len(self) >= MAX_HTML_NESTING:
            raise ProjectionError(
                f"HTML elements nest deeper than {MAX_HTML_NESTING} levels; "
                "parsing would take time that grows with the depth"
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


class _ChargedTokens:
    """The tokenizer as the tree builder sees it: every token it hands over is
    charged to the stack of open elements first (see :data:`MAX_NESTING_WORK`).

    Everything else (the tokenizer's state, which tree construction switches for
    ``title``, ``textarea`` and the like) is the tokenizer's own.
    """

    def __init__(self, tokenizer: object, tree: object) -> None:
        object.__setattr__(self, "_tokenizer", tokenizer)
        object.__setattr__(self, "_tree", tree)

    def __iter__(self) -> Iterator[object]:
        tokens = cast("Iterator[object]", iter(object.__getattribute__(self, "_tokenizer")))
        tree = object.__getattribute__(self, "_tree")
        for token in tokens:
            cast("_OpenElements", tree.openElements).charge()
            yield token

    def __getattr__(self, name: str) -> object:
        return getattr(object.__getattribute__(self, "_tokenizer"), name)

    def __setattr__(self, name: str, value: object) -> None:
        setattr(object.__getattribute__(self, "_tokenizer"), name, value)


@cache
def _parser_class() -> type:
    """html5lib's parser, with every token charged before tree construction sees it."""
    base = cast("type", html5lib.HTMLParser)

    def main_loop(self: object) -> None:
        tokenizer = cast("object", getattr(self, "tokenizer"))  # noqa: B009
        if not isinstance(tokenizer, _ChargedTokens):
            tree = cast("object", getattr(self, "tree"))  # noqa: B009
            setattr(self, "tokenizer", _ChargedTokens(tokenizer, tree))  # noqa: B010
        base.mainLoop(self)  # pyright: ignore[reportAttributeAccessIssue,reportUnknownMemberType]

    return type("BoundedHTMLParser", (base,), {"mainLoop": main_loop})


def parse_markdown(markdown: str) -> Element:
    """Parse engine output and return the ``<body>`` element of the resulting document.

    The HTML is parsed the way a browser with scripting enabled parses it, so the
    content of ``noscript`` is text nobody sees. Raises :class:`ProjectionError`
    if the output cannot be interpreted faithfully.
    """
    parser = _parser_class()(tree=_tree_builder(), namespaceHTMLElements=False)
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
    without any interaction. An ``object`` with a ``data`` attribute shows the
    resource it names, not its content (the content is fallback content, WHATWG
    HTML 4.8.7); one without shows its content.
    """
    tag = tag_of(element)
    if tag is None or tag in _INVISIBLE:
        return True
    if element.get("hidden") is not None:
        return True
    if tag == "object":
        return bool(element.get("data"))
    return tag == "dialog" and element.get("open") is None


def is_collapsed(element: Element) -> bool:
    """True for a ``details`` element that is not open: only its first summary is shown,
    and none of the text around it."""
    return tag_of(element) == "details" and element.get("open") is None


def shown_children(element: Element) -> list[Element]:
    """The children of a visible element that a browser shows by default.

    The text that follows a shown child (its ``tail``) is shown as well, except
    inside a collapsed ``details`` element (:func:`is_collapsed`).
    """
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
    #: (element, entering, whether the text after it is shown)
    stack: list[tuple[Element, bool, bool]] = [(element, True, False)]
    while stack:
        current, entering, tail_shown = stack.pop()
        text: str | None
        if entering:
            visited += 1
            if limit is not None and visited > _MARKER_NODE_LIMIT:
                return None
            stack.append((current, False, tail_shown))
            if is_invisible(current):
                continue
            collapsed = is_collapsed(current)
            text = None if collapsed else current.text
            stack.extend(
                (child, True, not collapsed) for child in reversed(shown_children(current))
            )
        else:
            text = current.tail if tail_shown else None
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
    element: int | None = None
    """Which marker-shaped element the text belongs to: the innermost one around
    it. Segments cut from one element (where its text holds whitespace, or where
    another marker-shaped element stands inside it) share the number; None stands
    for an element of its own."""
    outer: tuple[int, ...] = ()
    """The marker-shaped elements around :attr:`element`, outermost first: empty
    unless the element stands inside another marker-shaped element."""
    boundary: int = 0
    """For the line break of a block boundary: :data:`BOUNDARY`, or
    :data:`OPENS_ITEM` where a typed list label may begin the text that follows,
    or :data:`OPENS_HEADING` where a heading begins (a heading has none). 0 for
    text."""
    label: bool = False
    """True for a typed list label (:mod:`docularity.scoring.labels`); set by
    :func:`docularity.scoring.pieces.text_pieces`, never here."""


@dataclass
class _MarkerNode:
    """The visible content of a marker-shaped element: its own text, and the
    marker-shaped elements inside it."""

    items: list[str | _MarkerNode]


def _split_runs(text: str, node: _MarkerNode) -> None:
    """Add text to ``node``, each run of superscript digits as an element of its own."""
    for index, part in enumerate(_SUPERSCRIPT_RUN.split(text)):
        if part:
            node.items.append(_MarkerNode([part]) if index % 2 == 1 else part)


def _marker_node(element: Element) -> _MarkerNode:
    """The content of a marker-shaped element as a tree (Q58, ADR 0006).

    Text is read the way :func:`_visible_raw_text` reads it, which decided that
    the element is marker-shaped. A descendant that is marker-shaped itself, and
    a run of superscript digits, become nodes of their own. An element is small
    (at most :data:`_MARKER_NODE_LIMIT` nodes), so recursion is bounded.
    """
    node = _MarkerNode([])

    def visit(current: Element, into: _MarkerNode) -> None:
        collapsed = is_collapsed(current)
        if current.text and not collapsed:
            _split_runs(current.text, into)
        for child in shown_children(current):
            if not is_invisible(child):
                if is_marker_shaped(child):
                    into.items.append(_marker_node(child))
                else:
                    visit(child, into)
            if child.tail and not collapsed:
                _split_runs(child.tail, into)

    visit(element, node)
    return _simplified(node)


def _simplified(node: _MarkerNode) -> _MarkerNode:
    """Merge neighbouring text, drop elements without text, and read an element
    whose whole content is one element inside it as that element: the two have
    the same readings (a Markdown footnote reference is a link in a superscript)."""
    items: list[str | _MarkerNode] = []
    for item in node.items:
        if isinstance(item, _MarkerNode):
            inner = _simplified(item)
            if inner.items:
                items.append(inner)
        elif items and isinstance(items[-1], str):
            items[-1] += item
        else:
            items.append(item)
    if len(items) == 1 and isinstance(items[0], _MarkerNode):
        return items[0]
    return _MarkerNode(items)


def extract_segments(root: Element) -> list[Segment]:
    """Read the visible text under ``root`` in document order.

    Block boundaries appear as ``"\\n"`` segments, so words on either side of one
    never run together. Invisible elements are left out. Each marker-shaped
    element is numbered in document order; its text is one segment unless
    marker-shaped elements stand inside it, which are numbered after it and carry
    it in :attr:`Segment.outer`. Iterative, so arbitrarily deep markup cannot
    exhaust the stack.
    """
    segments: list[Segment] = []
    elements = 0

    def add_marker(text: str) -> None:
        nonlocal elements
        segments.append(Segment(text, marker=True, element=elements))
        elements += 1

    def add_node(node: _MarkerNode, outer: tuple[int, ...]) -> None:
        nonlocal elements
        number = elements
        elements += 1
        for item in node.items:
            if isinstance(item, str):
                segments.append(Segment(item, marker=True, element=number, outer=outer))
            else:
                add_node(item, (*outer, number))

    def add_text(text: str) -> None:
        """Running text, with runs of superscript digits tagged as marker-shaped."""
        for index, part in enumerate(_SUPERSCRIPT_RUN.split(text)):
            if not part:
                continue
            if index % 2 == 1:
                add_marker(part)
            else:
                segments.append(Segment(part, marker=False))

    # Each stack entry is (element, entering, tail shown): entering=True visits the
    # element, entering=False emits what follows it (its closing boundary and,
    # unless it stands in a collapsed details element, its tail).
    stack: list[tuple[Element, bool, bool]] = [(root, True, False)]
    #: how many table cells the current element stands in, itself included
    cells = 0
    while stack:
        element, entering, tail_shown = stack.pop()
        tag = tag_of(element)
        is_block = tag in _BLOCK
        if not entering:
            if tag in _CELLS:
                cells -= 1
            if is_block:
                after = OPENS_ITEM if cells else BOUNDARY
                segments.append(Segment("\n", marker=False, boundary=after))
            if tail_shown and element.tail:
                add_text(element.tail)
            continue
        stack.append((element, False, tail_shown))
        if tag in _CELLS:
            cells += 1
        if is_invisible(element):
            continue
        if is_marker_shaped(element):
            add_node(_marker_node(element), ())
            continue
        if is_block:
            if tag in _HEADINGS:
                kind = OPENS_HEADING
            elif tag == "li" or cells:
                kind = OPENS_ITEM
            else:
                kind = BOUNDARY
            segments.append(Segment("\n", marker=False, boundary=kind))
        collapsed = is_collapsed(element)
        if element.text and not collapsed:
            add_text(element.text)
        stack.extend((child, True, not collapsed) for child in reversed(shown_children(element)))
    return segments


def visible_text(root: Element) -> str:
    """The running text under ``root`` with marker-shaped elements left out."""
    return "".join(segment.text for segment in extract_segments(root) if not segment.marker)
