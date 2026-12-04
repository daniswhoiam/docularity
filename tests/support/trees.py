"""Hypothesis strategies that build valid document trees.

Trees are assembled as plain JSON-like dictionaries and validated through the
model at the end, so every generated tree is one the corpus could contain.
The text alphabet is deliberately hostile: Markdown and HTML syntax characters,
typographic characters the normalizer maps, odd whitespace, combining marks,
emoji, and Unicode superscript digits. Texts that look like footnote markers
(single letters, digits, roman numerals, symbols, combined markers) appear on
their own and as the text of links into the document, glued to other text or
standing alone. Footnote references land in empty cells, in headings and cells
that hold nothing else, inside links (also inside a link into the document whose
text is marker-shaped), several in one place and more than three in one unit;
tables get rows and columns whose only content is a reference, merged cells and
entirely empty rows and columns.
"""

from __future__ import annotations

from typing import Any

from hypothesis import strategies as st

from docularity.corpus.tree import DocTree

type Json = dict[str, Any]

_SYNTAX = "*_#`~[]()<>&|\\!+-=.:;,\"'/^{}$%@?"
_TYPOGRAPHIC = "“”„‘’‚«»–—…§"
_SPACES = " \u00a0\u202f\u2009\u2003"
_LETTERS = "abcdefgxyzABCXYZäöüßÄÖÜéñ0123456789"
_EMOJI = "\U0001f600\U0001f44d\U0001f3fd❤\ufe0f\u200d\U0001f1e9\U0001f1ea\u20e3"
_COMBINING = "\u0301\u0308"
_SUPERSCRIPTS = "⁰¹²³⁴⁵⁶⁷⁸⁹⁽⁾"
#: Texts with the shape of a footnote marker (see docularity.scoring.html_dom).
_MARKERISH = [
    "1", "2", "12", "a", "B", "x", "iv", "XII", "*", "†", "1,2", "1, 2", "1-3", "[1]",
    "(a)", "²", "¹", "¹²", "³⁴⁵", "m²", "x¹", "⁽¹⁾", "2²",
]  # fmt: skip

_CHARACTERS: st.SearchStrategy[str] = st.one_of(
    st.sampled_from(_LETTERS),
    st.sampled_from(_LETTERS),
    st.sampled_from(_SPACES),
    st.sampled_from(_SYNTAX),
    st.sampled_from(_TYPOGRAPHIC),
    st.sampled_from(_EMOJI),
    st.sampled_from(_COMBINING),
    st.sampled_from(_SUPERSCRIPTS),
    st.characters(exclude_categories=("Cc", "Cs", "Zl", "Zp", "Cn", "Co")),
)

texts: st.SearchStrategy[str] = st.text(_CHARACTERS, min_size=1, max_size=24)

#: Text that looks like a footnote marker.
markerish_texts: st.SearchStrategy[str] = st.sampled_from(_MARKERISH)


def _join(head: str, tail: str) -> str:
    return head + tail


#: Text that is certain to produce at least one token.
wordy_texts: st.SearchStrategy[str] = st.builds(_join, st.sampled_from(_LETTERS), texts)

hrefs: st.SearchStrategy[str] = st.sampled_from(
    [
        "https://example.org/",
        "http://example.com/a_b?x=1&y=2#frag",
        "https://example.org/Straße_(Berlin)",
        "mailto:kontakt@example.org",
        "docs/readme.md",
        "#anchor",
        "#fn1",
        "ftp://example.org/file<1>.txt",
    ]
)


def _text_node(value: str) -> Json:
    return {"type": "text", "text": value}


def _one_text(value: str) -> list[Json]:
    return [_text_node(value)]


def _emphasis(items: list[Json]) -> Json:
    return {"type": "emphasis", "inlines": items}


def _strong(items: list[Json]) -> Json:
    return {"type": "strong", "inlines": items}


def _link(href: str, items: list[Json]) -> Json:
    return {"type": "link", "href": href, "inlines": items}


def _heading(level: int, inlines: list[Json]) -> Json:
    return {"type": "heading", "level": level, "inlines": inlines}


def _paragraph(inlines: list[Json]) -> Json:
    return {"type": "paragraph", "inlines": inlines}


def _list_item(inlines: list[Json], sublists: list[Json]) -> Json:
    return {"inlines": inlines, "sublists": sublists}


def _list_block(ordered: bool, items: list[Json]) -> Json:
    return {"type": "list", "ordered": ordered, "items": items}


def _containers(children: st.SearchStrategy[Json]) -> st.SearchStrategy[Json]:
    runs = st.lists(children, min_size=1, max_size=3)
    return st.one_of(st.builds(_emphasis, runs), st.builds(_strong, runs))


def inline_runs(
    *, text: st.SearchStrategy[str] = texts, max_leaves: int = 6
) -> st.SearchStrategy[list[Json]]:
    """A non-empty list of inlines with nested emphasis, strong and links."""
    leaf = st.one_of(st.builds(_text_node, text), st.builds(_text_node, markerish_texts))
    formatted = st.recursive(leaf, _containers, max_leaves=max_leaves)
    link = st.builds(_link, hrefs, st.lists(formatted, min_size=1, max_size=2))
    fragment = st.builds(
        _link,
        st.sampled_from(["#anchor", "#a1", "#seite-3"]),
        st.builds(_one_text, markerish_texts),
    )
    spaced = st.builds(_text_node, st.sampled_from([" ", " und ", "Seite", "Anhang "]))
    return st.lists(st.one_of(formatted, formatted, link, fragment, spaced), min_size=1, max_size=4)


def _lists(depth: int) -> st.SearchStrategy[Json]:
    sublists: st.SearchStrategy[list[Json]] = (
        st.lists(_lists(depth - 1), max_size=2) if depth > 0 else st.just([])
    )
    item = st.builds(_list_item, inline_runs(max_leaves=3), sublists)
    return st.builds(_list_block, st.booleans(), st.lists(item, min_size=1, max_size=3))


def _paragraphs() -> st.SearchStrategy[list[Json]]:
    return st.lists(st.builds(_paragraph, inline_runs(max_leaves=2)), min_size=1, max_size=2)


@st.composite
def tables(draw: st.DrawFn) -> Json:
    """A rectangular table in which at most one rectangle of cells is merged, and
    in which a row and a column may be left entirely empty (footnote references
    may land there later)."""
    n_rows = draw(st.integers(1, 4))
    n_cols = draw(st.integers(1, 3))
    empty_row = draw(st.integers(-n_rows, n_rows - 1))
    empty_col = draw(st.integers(-n_cols, n_cols - 1))
    merged: tuple[int, int, int, int] | None = None
    if draw(st.booleans()):
        top = draw(st.integers(0, n_rows - 1))
        left = draw(st.integers(0, n_cols - 1))
        bottom = draw(st.integers(top, n_rows - 1))
        right = draw(st.integers(left, n_cols - 1))
        if (bottom, right) != (top, left):
            merged = (top, left, bottom, right)

    cell_blocks = st.lists(
        st.one_of(st.builds(_paragraph, inline_runs(max_leaves=2)), _lists(0)),
        min_size=1,
        max_size=2,
    )
    rows: list[Json] = []
    for row in range(n_rows):
        cells: list[Json] = []
        for col in range(n_cols):
            cell: Json
            form = draw(st.integers(0, 9))
            if row == empty_row or col == empty_col:
                form = 2
            if form < 2:
                cell = {"blocks": draw(cell_blocks)}
            elif form < 4:
                cell = {"inlines": []}
            else:
                cell = {"inlines": draw(inline_runs(max_leaves=2))}
            cell["is_header"] = row == 0 and draw(st.booleans())
            if merged is not None:
                top, left, bottom, right = merged
                inside = top <= row <= bottom and left <= col <= right
                if inside and (row, col) != (top, left):
                    continue
                if (row, col) == (top, left):
                    cell["rowspan"] = bottom - top + 1
                    cell["colspan"] = right - left + 1
            cells.append(cell)
        rows.append({"cells": cells})
    return {"type": "table", "rows": rows}


def _with_links(inlines: list[Json]) -> list[list[Json]]:
    """An inline list and the inline lists of the links in it, however deep: a
    footnote reference may stand inside a link, also inside a link into the
    document whose text is marker-shaped (a marker-shaped element inside another)."""
    runs = [inlines]
    pending = list(inlines)
    while pending:
        node = pending.pop()
        children = node.get("inlines")
        if children is None:
            continue
        if node.get("type") == "link":
            runs.append(children)
        pending.extend(children)
    return runs


def _iter_runs(block: Json) -> list[list[Json]]:
    """Every mutable inline list under a body block, for placing footnote references."""
    kind: object = block.get("type")
    runs: list[list[Json]] = []
    if kind in ("heading", "paragraph"):
        runs.extend(_with_links(block["inlines"]))
    elif kind == "list":
        for item in block["items"]:
            runs.extend(_with_links(item["inlines"]))
            for sublist in item["sublists"]:
                runs.extend(_iter_runs(sublist))
    else:
        for row in block["rows"]:
            for cell in row["cells"]:
                if cell.get("blocks") is not None:
                    for inner in cell["blocks"]:
                        runs.extend(_iter_runs(inner))
                elif cell.get("inlines") is not None:
                    runs.extend(_with_links(cell["inlines"]))
    return runs


@st.composite
def doc_trees(
    draw: st.DrawFn,
    *,
    with_tables: bool = True,
    with_lists: bool = True,
    with_footnotes: bool = True,
    with_regions: bool = True,
) -> DocTree:
    """A valid document tree using every node type the options allow."""
    choices: list[st.SearchStrategy[Json]] = [
        st.builds(_heading, st.integers(1, 6), inline_runs(max_leaves=3)),
        st.builds(_paragraph, inline_runs()),
        st.builds(_paragraph, inline_runs(text=wordy_texts)),
    ]
    if with_lists:
        choices.append(_lists(2))
    if with_tables:
        choices.append(tables())
    blocks = draw(st.lists(st.one_of(choices), min_size=1, max_size=6))

    footnotes: list[Json] = []
    if with_footnotes:
        # Headings that will hold nothing but references.
        empty_headings = [
            _heading(draw(st.integers(1, 6)), []) for _ in range(draw(st.integers(0, 1)))
        ]
        for heading in empty_headings:
            blocks.insert(draw(st.integers(0, len(blocks))), heading)
        hosts = [run for block in blocks for run in _iter_runs(block)]
        count = draw(st.integers(len(empty_headings), 6)) if hosts else 0
        host: list[Json] = []
        position = 0
        for index in range(count):
            identifier = f"fn{index + 1}"
            if index < len(empty_headings):
                host, position = empty_headings[index]["inlines"], 0
            elif index == 0 or not draw(st.booleans()):
                # Otherwise the reference stands right after the previous one.
                host = hosts[draw(st.integers(0, len(hosts) - 1))]
                position = draw(st.integers(0, len(host)))
            host.insert(position, {"type": "footnote_ref", "id": identifier})
            position += 1
            footnotes.append({"type": "footnote", "id": identifier, "blocks": draw(_paragraphs())})
        for heading in empty_headings:
            if not heading["inlines"]:
                heading["inlines"].append(_text_node("Titel"))

    regions: list[Json] = []
    if with_regions:
        for kind in ("header", "footer"):
            for _ in range(draw(st.integers(0, 2))):
                regions.append({"type": "region", "kind": kind, "blocks": draw(_paragraphs())})

    return DocTree.model_validate(
        {"schema_version": "1", "blocks": blocks, "footnotes": footnotes, "regions": regions}
    )
