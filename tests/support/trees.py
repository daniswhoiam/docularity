"""Hypothesis strategies that build valid document trees.

Trees are assembled as plain JSON-like dictionaries and validated through the
model at the end, so every generated tree is one the corpus could contain.
The text alphabet is deliberately hostile: Markdown and HTML syntax characters,
typographic characters the normalizer maps, odd whitespace, combining marks and
emoji.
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

_CHARACTERS: st.SearchStrategy[str] = st.one_of(
    st.sampled_from(_LETTERS),
    st.sampled_from(_LETTERS),
    st.sampled_from(_SPACES),
    st.sampled_from(_SYNTAX),
    st.sampled_from(_TYPOGRAPHIC),
    st.sampled_from(_EMOJI),
    st.sampled_from(_COMBINING),
    st.characters(exclude_categories=("Cc", "Cs", "Zl", "Zp", "Cn", "Co")),
)

texts: st.SearchStrategy[str] = st.text(_CHARACTERS, min_size=1, max_size=24)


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
        "ftp://example.org/file<1>.txt",
    ]
)


def _text_node(value: str) -> Json:
    return {"type": "text", "text": value}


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
    leaf = st.builds(_text_node, text)
    formatted = st.recursive(leaf, _containers, max_leaves=max_leaves)
    link = st.builds(_link, hrefs, st.lists(formatted, min_size=1, max_size=2))
    return st.lists(st.one_of(formatted, formatted, link), min_size=1, max_size=4)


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
    """A rectangular table in which at most one rectangle of cells is merged."""
    n_rows = draw(st.integers(1, 3))
    n_cols = draw(st.integers(1, 3))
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


def _iter_runs(block: Json) -> list[list[Json]]:
    """Every mutable inline list under a body block, for placing footnote references."""
    kind: object = block.get("type")
    runs: list[list[Json]] = []
    if kind in ("heading", "paragraph"):
        runs.append(block["inlines"])
    elif kind == "list":
        for item in block["items"]:
            runs.append(item["inlines"])
            for sublist in item["sublists"]:
                runs.extend(_iter_runs(sublist))
    else:
        for row in block["rows"]:
            for cell in row["cells"]:
                if cell.get("blocks") is not None:
                    for inner in cell["blocks"]:
                        runs.extend(_iter_runs(inner))
                elif cell.get("inlines"):
                    runs.append(cell["inlines"])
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
        hosts = [run for block in blocks for run in _iter_runs(block)]
        count = draw(st.integers(0, 3)) if hosts else 0
        for index in range(count):
            identifier = f"fn{index + 1}"
            host = hosts[draw(st.integers(0, len(hosts) - 1))]
            position = draw(st.integers(0, len(host)))
            host.insert(position, {"type": "footnote_ref", "id": identifier})
            footnotes.append({"type": "footnote", "id": identifier, "blocks": draw(_paragraphs())})

    regions: list[Json] = []
    if with_regions:
        for kind in ("header", "footer"):
            for _ in range(draw(st.integers(0, 2))):
                regions.append({"type": "region", "kind": kind, "blocks": draw(_paragraphs())})

    return DocTree.model_validate(
        {"schema_version": "1", "blocks": blocks, "footnotes": footnotes, "regions": regions}
    )
