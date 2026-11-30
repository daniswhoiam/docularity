"""Small builders for table tests: ground-truth documents and HTML output."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from docularity.corpus.tree import DocTree

type Json = dict[str, Any]


def text(value: str) -> list[Json]:
    return [{"type": "text", "text": value}] if value else []


def cell(value: str = "", *, rowspan: int = 1, colspan: int = 1, header: bool = False) -> Json:
    return {"inlines": text(value), "rowspan": rowspan, "colspan": colspan, "is_header": header}


def table(*rows: Sequence[Json | str]) -> Json:
    """A table block. A plain string is a 1x1 cell with that text."""
    return {
        "type": "table",
        "rows": [
            {"cells": [cell(item) if isinstance(item, str) else item for item in row]}
            for row in rows
        ],
    }


def paragraph(value: str) -> Json:
    return {"type": "paragraph", "inlines": text(value)}


def document(*blocks: Json, footnotes: list[Json] | None = None) -> DocTree:
    return DocTree.model_validate(
        {"schema_version": "1", "blocks": list(blocks), "footnotes": footnotes or []}
    )


def html_table(*rows: str) -> str:
    """An HTML table from the inner HTML of its rows."""
    return "<table>\n" + "\n".join(f"<tr>{row}</tr>" for row in rows) + "\n</table>\n"


def pipe_table(*rows: Sequence[str]) -> str:
    """A GFM pipe table; the first row is the header row."""
    head, *body = rows
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    lines += ["| " + " | ".join(row) + " |" for row in body]
    return "\n".join(lines) + "\n"
