"""Small constructors that make tree-building code read like the document.

``para("Plain ", strong("bold"), ", then ", link("https://example.org", "a link"))``
builds the same :class:`~docularity.corpus.tree.Paragraph` as spelling out
every node with its ``type`` discriminator.

A *part* is either a ``str`` (wrapped into a ``Text`` node) or an inline node.
Empty strings are dropped, because the tree forbids empty text nodes, and
adjacent strings are merged into one ``Text`` node so that equal content
always produces an equal tree.
"""

from __future__ import annotations

from collections.abc import Iterable

from docularity.corpus.tree import (
    Emphasis,
    FootnoteRef,
    Heading,
    Inline,
    Link,
    Paragraph,
    Strong,
    Text,
)

type Part = str | Inline


def text(value: str) -> Text:
    return Text(type="text", text=value)


def inlines(parts: Iterable[Part]) -> tuple[Inline, ...]:
    """Normalize parts into inline nodes: drop empty strings, merge adjacent text."""
    out: list[Inline] = []
    pending: list[str] = []

    def flush() -> None:
        joined = "".join(pending)
        pending.clear()
        if joined:
            out.append(text(joined))

    for part in parts:
        if isinstance(part, str):
            pending.append(part)
        elif isinstance(part, Text):
            pending.append(part.text)
        else:
            flush()
            out.append(part)
    flush()
    return tuple(out)


def em(*parts: Part) -> Emphasis:
    return Emphasis(type="emphasis", inlines=inlines(parts))


def strong(*parts: Part) -> Strong:
    return Strong(type="strong", inlines=inlines(parts))


def link(href: str, *parts: Part) -> Link:
    return Link(type="link", href=href, inlines=inlines(parts))


def fn_ref(footnote_id: str) -> FootnoteRef:
    return FootnoteRef(type="footnote_ref", id=footnote_id)


def heading(level: int, *parts: Part) -> Heading:
    return Heading(type="heading", level=level, inlines=inlines(parts))


def para(*parts: Part) -> Paragraph:
    return Paragraph(type="paragraph", inlines=inlines(parts))
