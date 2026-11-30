"""Tests for the tree-building helpers."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from docularity.corpus.build import em, fn_ref, heading, inlines, link, para, strong, text
from docularity.corpus.tree import (
    Emphasis,
    FootnoteRef,
    Heading,
    Link,
    Paragraph,
    Strong,
    Text,
)


def test_strings_become_text_nodes() -> None:
    assert para("Hallo") == Paragraph(type="paragraph", inlines=(Text(type="text", text="Hallo"),))
    assert text("x") == Text(type="text", text="x")


def test_empty_strings_are_dropped_and_adjacent_text_merges() -> None:
    built = para("", "Eins ", "", "zwei", text(" drei"), strong("fett"), "", " vier")
    assert built.inlines == (
        Text(type="text", text="Eins zwei drei"),
        Strong(type="strong", inlines=(Text(type="text", text="fett"),)),
        Text(type="text", text=" vier"),
    )


def test_whitespace_is_kept_exactly() -> None:
    built = para("  zwei  Leerzeichen\u00a0", em(" kursiv "))
    assert built.inlines[0] == Text(type="text", text="  zwei  Leerzeichen\u00a0")
    assert built.inlines[1] == Emphasis(
        type="emphasis", inlines=(Text(type="text", text=" kursiv "),)
    )


def test_nesting() -> None:
    built = link("https://example.org/", "vor ", strong("fett ", em("beides")), " nach")
    assert built == Link(
        type="link",
        href="https://example.org/",
        inlines=(
            Text(type="text", text="vor "),
            Strong(
                type="strong",
                inlines=(
                    Text(type="text", text="fett "),
                    Emphasis(type="emphasis", inlines=(Text(type="text", text="beides"),)),
                ),
            ),
            Text(type="text", text=" nach"),
        ),
    )


def test_heading_and_footnote_ref() -> None:
    assert heading(2, "Titel") == Heading(
        type="heading", level=2, inlines=(Text(type="text", text="Titel"),)
    )
    assert fn_ref("fn1") == FootnoteRef(type="footnote_ref", id="fn1")
    assert inlines(["a", fn_ref("x"), "b"]) == (
        Text(type="text", text="a"),
        FootnoteRef(type="footnote_ref", id="x"),
        Text(type="text", text="b"),
    )


def test_the_tree_rules_still_apply() -> None:
    with pytest.raises(ValidationError):
        para("")
    with pytest.raises(ValidationError):
        heading(7, "zu tief")
    with pytest.raises(ValidationError):
        strong()
