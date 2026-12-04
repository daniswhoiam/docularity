"""A reference Markdown rendering of a document tree.

This is the harness's own example of *one* faithful output for a tree. It
exists so the scorers can be checked against themselves (a tree's reference
rendering must score 1.0 on every metric, SPEC 3.6) and so fixtures can be
derived from trees.

It is never ground truth and it is never compared with engine output. The
ground truth is the tree. Many other outputs are equally faithful.

Robustness over beauty: all ASCII punctuation in text is backslash-escaped, and
emphasis falls back to inline HTML wherever CommonMark's delimiter rules would
not parse ``*`` reliably, so that the rendering round-trips for any tree.
"""

from __future__ import annotations

import html
from collections.abc import Sequence

from docularity.corpus.tree import (
    DocTree,
    Emphasis,
    FootnoteRef,
    Heading,
    Inline,
    Link,
    ListBlock,
    Paragraph,
    Strong,
    Table,
    Text,
    cell_blocks,
    inline_text,
    iter_inline_runs,
    iter_inlines,
)

_ASCII_PUNCTUATION = frozenset("!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~")
_MARKDOWN_SAFE_SCHEMES = ("http://", "https://", "mailto:")


def escape_markdown(text: str) -> str:
    """Backslash-escape every ASCII punctuation character (CommonMark allows all of them)."""
    return "".join(f"\\{char}" if char in _ASCII_PUNCTUATION else char for char in text)


class _Renderer:
    def __init__(self, tree: DocTree) -> None:
        self._numbers = {footnote.id: index for index, footnote in enumerate(tree.footnotes, 1)}
        # Footnotes referenced from inside a table cannot use Markdown footnote
        # syntax (table cells are rendered as raw HTML), so they are rendered as
        # a superscript number and a plain paragraph at the end instead.
        self._html_footnotes = {
            inline.id
            for block in tree.blocks
            if isinstance(block, Table)
            for run in iter_inline_runs((block,))
            for inline in iter_inlines(run)
            if isinstance(inline, FootnoteRef)
        }
        # A Markdown footnote definition needs content. A footnote without any
        # visible text is rendered the same plain way.
        self._html_footnotes |= {
            footnote.id
            for footnote in tree.footnotes
            if not "".join(inline_text(run) for run in iter_inline_runs(footnote.blocks)).strip()
        }
        self._tree = tree

    # ---------------------------------------------------------------- inlines

    def markdown_inlines(self, inlines: Sequence[Inline], *, nested: bool = False) -> str:
        parts: list[str] = []
        for index, inline in enumerate(inlines):
            if isinstance(inline, Text):
                parts.append(escape_markdown(inline.text))
            elif isinstance(inline, FootnoteRef):
                if inline.id in self._html_footnotes:
                    parts.append(f"<sup>{self._numbers[inline.id]}</sup>")
                else:
                    parts.append(f"[^{inline.id}]")
            elif isinstance(inline, Link):
                parts.append(self._markdown_link(inline))
            else:
                before = inlines[index - 1] if index > 0 else None
                after = inlines[index + 1] if index + 1 < len(inlines) else None
                crowded = isinstance(before, Emphasis | Strong) or isinstance(
                    after, Emphasis | Strong
                )
                parts.append(self._markdown_emphasis(inline, plain=not (nested or crowded)))
        return "".join(parts)

    def _markdown_emphasis(self, node: Emphasis | Strong, *, plain: bool) -> str:
        inner = self.markdown_inlines(node.inlines, nested=True)
        content = inline_text(node.inlines)
        flat = all(isinstance(child, Text) for child in node.inlines)
        # "*" delimiters are only used where they are certain to parse: flat
        # content that starts and ends with a letter or digit. Everything else
        # (leading or trailing space, punctuation at the edge, nesting, adjacent
        # emphasis) uses inline HTML, which CommonMark passes through verbatim.
        if plain and flat and content and content[0].isalnum() and content[-1].isalnum():
            mark = "*" if isinstance(node, Emphasis) else "**"
            return f"{mark}{inner}{mark}"
        tag = "em" if isinstance(node, Emphasis) else "strong"
        return f"<{tag}>{inner}</{tag}>"

    def _markdown_link(self, node: Link) -> str:
        inner = self.markdown_inlines(node.inlines, nested=True)
        has_footnote = any(isinstance(child, FootnoteRef) for child in iter_inlines(node.inlines))
        if node.href.startswith(_MARKDOWN_SAFE_SCHEMES) and not has_footnote:
            target = node.href.replace("\\", "\\\\").replace("<", "\\<").replace(">", "\\>")
            return f"[{inner}](<{target}>)"
        return f'<a href="{html.escape(node.href, quote=True)}">{inner}</a>'

    def html_inlines(self, inlines: Sequence[Inline]) -> str:
        parts: list[str] = []
        for inline in inlines:
            if isinstance(inline, Text):
                parts.append(html.escape(inline.text, quote=False))
            elif isinstance(inline, FootnoteRef):
                parts.append(f"<sup>{self._numbers[inline.id]}</sup>")
            elif isinstance(inline, Link):
                href = html.escape(inline.href, quote=True)
                parts.append(f'<a href="{href}">{self.html_inlines(inline.inlines)}</a>')
            else:
                tag = "em" if isinstance(inline, Emphasis) else "strong"
                parts.append(f"<{tag}>{self.html_inlines(inline.inlines)}</{tag}>")
        return "".join(parts)

    # ----------------------------------------------------------------- blocks

    def _line(self, inlines: Sequence[Inline]) -> str:
        # Leading spaces would turn into an indented code block; they carry no
        # meaning at the edge of a block, so they are dropped.
        return self.markdown_inlines(inlines).strip(" ")

    def _list(self, block: ListBlock, indent: str) -> list[str]:
        lines: list[str] = []
        for number, item in enumerate(block.items, 1):
            marker = f"{number}. " if block.ordered else "- "
            # An empty list item cannot interrupt a paragraph (CommonMark), and
            # would be read as more of it; an HTML comment shows nothing.
            text = self._line(item.inlines) or "<!-- -->"
            lines.append(f"{indent}{marker}{text}")
            for sublist in item.sublists:
                lines.extend(self._list(sublist, indent + " " * len(marker)))
        return lines

    def _html_list(self, block: ListBlock) -> str:
        tag = "ol" if block.ordered else "ul"
        items = "".join(
            f"<li>{self.html_inlines(item.inlines)}"
            f"{''.join(self._html_list(sublist) for sublist in item.sublists)}</li>"
            for item in block.items
        )
        return f"<{tag}>{items}</{tag}>"

    def _table(self, table: Table) -> str:
        lines = ["<table>"]
        for row in table.rows:
            cells: list[str] = []
            for cell in row.cells:
                tag = "th" if cell.is_header else "td"
                attributes = ""
                if cell.rowspan > 1:
                    attributes += f' rowspan="{cell.rowspan}"'
                if cell.colspan > 1:
                    attributes += f' colspan="{cell.colspan}"'
                if cell.inlines is not None:
                    content = self.html_inlines(cell.inlines)
                else:
                    content = "".join(
                        f"<p>{self.html_inlines(block.inlines)}</p>"
                        if isinstance(block, Paragraph)
                        else self._html_list(block)
                        for block in cell_blocks(cell)
                    )
                cells.append(f"<{tag}{attributes}>{content}</{tag}>")
            lines.append(f"<tr>{''.join(cells)}</tr>")
        lines.append("</table>")
        return "\n".join(lines)

    def render(self) -> str:
        chunks: list[str] = []
        tree = self._tree

        for region in tree.regions:
            if region.kind == "header":
                chunks.extend(self._line(block.inlines) for block in region.blocks)

        previous_was_list = False
        for block in tree.blocks:
            if isinstance(block, Heading):
                chunks.append(f"{'#' * block.level} {self._line(block.inlines)}".rstrip(" "))
            elif isinstance(block, Paragraph):
                chunks.append(self._line(block.inlines))
            elif isinstance(block, ListBlock):
                if previous_was_list:
                    chunks.append("<!-- -->")  # keeps two adjacent lists apart
                chunks.append("\n".join(self._list(block, "")))
            else:
                chunks.append(self._table(block))
            previous_was_list = isinstance(block, ListBlock)

        for footnote in tree.footnotes:
            if footnote.id in self._html_footnotes:
                first, *rest = footnote.blocks
                number = self._numbers[footnote.id]
                chunks.append(f"<sup>{number}</sup> {self._line(first.inlines)}")
                chunks.extend(self._line(block.inlines) for block in rest)

        for region in tree.regions:
            if region.kind == "footer":
                chunks.extend(self._line(block.inlines) for block in region.blocks)

        for footnote in tree.footnotes:
            if footnote.id not in self._html_footnotes:
                first, *rest = footnote.blocks
                paragraphs = [f"[^{footnote.id}]: {self._line(first.inlines)}"]
                paragraphs.extend(f"    {self._line(block.inlines)}" for block in rest)
                chunks.append("\n\n".join(paragraphs))

        return "\n\n".join(chunk for chunk in chunks if chunk) + "\n"


def render_reference_markdown(tree: DocTree) -> str:
    """Render ``tree`` as Markdown: headers first, body, footers, then footnotes."""
    return _Renderer(tree).render()
