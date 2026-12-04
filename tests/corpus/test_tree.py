"""Tests for the canonical document tree model (``docularity.corpus.tree``).

The tree is the ground-truth format, so every rule it enforces gets a test
that proves the rule fires, next to a test that valid trees survive a JSON
round trip unchanged.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator
from pydantic import ValidationError

from docularity.corpus.tree import (
    MAX_INLINE_DEPTH,
    MAX_LIST_DEPTH,
    MAX_REGIONS_PER_KIND,
    DocTree,
    Heading,
    Paragraph,
    Table,
    Text,
    cell_blocks,
    inline_text,
    iter_inline_runs,
    layout_table,
)
from docularity.schemas import published_schemas, schema_for

SCHEMAS_DIR = Path(__file__).resolve().parents[2] / "schemas"


def t(value: str) -> dict[str, Any]:
    return {"type": "text", "text": value}


def p(*inlines: dict[str, Any]) -> dict[str, Any]:
    return {"type": "paragraph", "inlines": list(inlines)}


def h(level: int, value: str) -> dict[str, Any]:
    return {"type": "heading", "level": level, "inlines": [t(value)]}


def cell(value: str | None = None, **extra: Any) -> dict[str, Any]:
    content: dict[str, Any] = {"inlines": [t(value)] if value else []}
    return {**content, **extra}


def table(*rows: list[dict[str, Any]]) -> dict[str, Any]:
    return {"type": "table", "rows": [{"cells": row} for row in rows]}


def doc(*blocks: dict[str, Any], **extra: Any) -> dict[str, Any]:
    return {"schema_version": "1", "blocks": list(blocks), **extra}


def footnote(note_id: str, value: str = "Fußnote") -> dict[str, Any]:
    return {"type": "footnote", "id": note_id, "blocks": [p(t(value))]}


def ref(note_id: str) -> dict[str, Any]:
    return {"type": "footnote_ref", "id": note_id}


def region(kind: str, value: str = "Kopf") -> dict[str, Any]:
    return {"type": "region", "kind": kind, "blocks": [p(t(value))]}


#: A tree that uses every node type, every inline and the render hints.
FULL_SAMPLE: dict[str, Any] = doc(
    h(1, "Titel"),
    h(2, "Abschnitt"),
    p(
        t("Text mit "),
        {"type": "emphasis", "inlines": [t("Betonung")]},
        t(", "),
        {
            "type": "strong",
            "inlines": [t("Fett "), {"type": "emphasis", "inlines": [t("und kursiv")]}],
        },
        t(" und "),
        {
            "type": "link",
            "href": "https://example.org/",
            "inlines": [{"type": "strong", "inlines": [t("Link")]}],
        },
        ref("fn1"),
    ),
    {
        "type": "list",
        "ordered": True,
        "items": [
            {"inlines": [t("Eins")]},
            {
                "inlines": [t("Zwei")],
                "sublists": [
                    {"type": "list", "ordered": False, "items": [{"inlines": [t("Zwei a")]}]}
                ],
            },
        ],
    },
    table(
        [cell("A", is_header=True, colspan=2), cell("B", rowspan=2)],
        [cell("C"), {"blocks": [p(t("D1")), p(t("D2"))]}],
        [cell(), cell("E"), cell("F")],
    ),
    footnotes=[footnote("fn1")],
    regions=[region("header"), region("footer", "Seite")],
    render={"title_style": True},
)


def invalid(data: dict[str, Any], fragment: str) -> None:
    with pytest.raises(ValidationError, match=fragment):
        DocTree.model_validate(data)


# --------------------------------------------------------------------------
# Valid trees
# --------------------------------------------------------------------------


def test_full_sample_round_trips() -> None:
    tree = DocTree.model_validate(FULL_SAMPLE)
    dumped = tree.model_dump(mode="json")
    assert DocTree.model_validate(dumped) == tree
    assert DocTree.model_validate_json(tree.model_dump_json()) == tree
    assert DocTree.model_validate(json.loads(json.dumps(dumped))) == tree


def test_defaults_are_filled_in() -> None:
    tree = DocTree.model_validate(doc(p(t("x"))))
    assert tree.footnotes == ()
    assert tree.regions == ()
    assert tree.render.title_style is False
    assert tree.model_dump(mode="json")["render"] == {"title_style": False}


def test_awkward_but_legal_text_survives() -> None:
    value = "  zwei  Leerzeichen\u00a0\u202f„Grüße“ 👩\u200d💻 \u00ad\u200b e\u0301 "
    tree = DocTree.model_validate(doc(p(t(value))))
    assert DocTree.model_validate_json(tree.model_dump_json()) == tree
    paragraph = tree.blocks[0]
    assert isinstance(paragraph, Paragraph)
    assert inline_text(paragraph.inlines) == value


def test_nodes_are_frozen() -> None:
    tree = DocTree.model_validate(doc(p(t("x"))))
    with pytest.raises(ValidationError):
        tree.blocks = ()  # pyright: ignore[reportAttributeAccessIssue]


# --------------------------------------------------------------------------
# Each validator fires
# --------------------------------------------------------------------------


def test_unknown_fields_are_rejected() -> None:
    invalid(doc(p(t("x")), extra=True), "Extra inputs are not permitted")
    invalid(doc({**p(t("x")), "style": "Normal"}), "Extra inputs are not permitted")
    invalid(doc(p({**t("x"), "bold": True})), "Extra inputs are not permitted")


def test_unknown_node_type_is_rejected() -> None:
    invalid(doc({"type": "image", "src": "x.png"}), "does not match any of the expected tags")


def test_schema_version_is_fixed() -> None:
    invalid({**doc(p(t("x"))), "schema_version": "2"}, "schema_version")


@pytest.mark.parametrize("level", [0, 7, -1])
def test_bad_heading_level(level: int) -> None:
    invalid(doc(h(level, "x")), "level")


@pytest.mark.parametrize(
    "char",
    ["\t", "\n", "\r", "\x00", "\x7f", "\x85", "\u2028", "\u2029"],
)
def test_control_and_separator_characters_are_rejected(char: str) -> None:
    invalid(doc(p(t(f"a{char}b"))), "are not allowed")


def test_lone_surrogates_are_rejected() -> None:
    invalid(doc(p(t("a\ud800b"))), "valid string")


def test_empty_containers_and_text_are_rejected() -> None:
    invalid(doc(), "blocks")
    invalid(doc(p()), "inlines")
    invalid(doc(p(t(""))), "at least 1 character")
    invalid(doc(p({"type": "strong", "inlines": []})), "inlines")
    invalid(doc({"type": "list", "ordered": False, "items": []}), "items")


def test_cell_needs_exactly_one_content_form() -> None:
    both = {"inlines": [t("x")], "blocks": [p(t("y"))]}
    neither: dict[str, Any] = {}
    invalid(doc(table([both])), "exactly one of 'inlines' or 'blocks'")
    invalid(doc(table([neither])), "exactly one of 'inlines' or 'blocks'")


def test_overlapping_spans() -> None:
    invalid(
        doc(table([cell("a", rowspan=2), cell("b")], [cell("c", colspan=2)])),
        "overlap|not rectangular",
    )
    invalid(
        doc(
            table(
                [cell("a"), cell("b", rowspan=2)],
                [cell("c", colspan=2), cell("d")],
            )
        ),
        "overlap",
    )


def test_span_past_the_last_row() -> None:
    invalid(doc(table([cell("a", rowspan=2), cell("b")])), "spans past the last row")


def test_non_rectangular_table() -> None:
    invalid(doc(table([cell("a"), cell("b")], [cell("c")])), "not rectangular")


def test_span_limits() -> None:
    invalid(doc(table([cell("a", colspan=0)])), "colspan")
    invalid(doc(table([cell("a", rowspan=65)])), "rowspan")


def test_duplicate_footnote_id() -> None:
    invalid(
        doc(p(t("x"), ref("a"), ref("a")), footnotes=[footnote("a"), footnote("a")]),
        "footnote ids must be unique",
    )


def test_dangling_footnote_reference() -> None:
    invalid(doc(p(t("x"), ref("missing"))), "unknown footnote")


def test_unreferenced_footnote() -> None:
    invalid(doc(p(t("x")), footnotes=[footnote("a")]), "referenced exactly once")


def test_footnote_referenced_twice() -> None:
    invalid(
        doc(p(t("x"), ref("a"), ref("a")), footnotes=[footnote("a")]), "referenced exactly once"
    )


def test_footnote_reference_inside_a_footnote() -> None:
    inner = {"type": "footnote", "id": "b", "blocks": [p(t("y"), ref("a"))]}
    invalid(
        doc(p(t("x"), ref("b")), footnotes=[footnote("a"), inner]),
        "unknown footnote|referenced|may not contain",
    )
    nested_only = {"type": "footnote", "id": "a", "blocks": [p(t("y"), ref("a"))]}
    invalid(
        doc(p(t("x"), ref("a")), footnotes=[nested_only]),
        "footnotes may not contain footnote references",
    )


def test_footnote_reference_inside_a_region() -> None:
    header = {"type": "region", "kind": "header", "blocks": [p(t("Kopf"), ref("a"))]}
    invalid(
        doc(p(t("x"), ref("a")), footnotes=[footnote("a")], regions=[header]),
        "headers and footers may not contain footnote references",
    )


def test_footnote_ids_follow_the_id_pattern() -> None:
    invalid(doc(p(t("x"), ref("-bad")), footnotes=[footnote("-bad")]), "pattern")


@pytest.mark.parametrize("kind", ["header", "footer"])
def test_too_many_regions_of_a_kind(kind: str) -> None:
    allowed = [region(kind) for _ in range(MAX_REGIONS_PER_KIND)]
    DocTree.model_validate(doc(p(t("x")), regions=allowed))
    invalid(
        doc(p(t("x")), regions=[*allowed, region(kind)]), f"at most {MAX_REGIONS_PER_KIND} {kind}"
    )


def test_region_kind_is_closed() -> None:
    invalid(doc(p(t("x")), regions=[region("sidebar")]), "kind")


@pytest.mark.parametrize(
    "blocks",
    [
        [p(t("no headings at all"))],
        [p(t("text first")), h(1, "Title later")],
        [h(2, "Level two first"), p(t("x"))],
        [h(1, "One"), h(1, "Another one")],
    ],
)
def test_title_style_needs_a_single_leading_level_one_heading(blocks: list[dict[str, Any]]) -> None:
    invalid(
        doc(*blocks, render={"title_style": True}), "title_style needs exactly one level-1 heading"
    )
    DocTree.model_validate(doc(*blocks))


def test_link_href_must_be_one_token() -> None:
    for href in (
        "https://example.org/a b",
        "https://example.org/\tx",
        "mailto:\u00a0x@example.org",
    ):
        invalid(
            doc(p({"type": "link", "href": href, "inlines": [t("x")]})),
            "may not contain whitespace",
        )
    invalid(doc(p({"type": "link", "href": "", "inlines": [t("x")]})), "href")


def test_links_do_not_nest() -> None:
    inner = {"type": "link", "href": "https://example.org/i", "inlines": [t("innen")]}
    outer = {
        "type": "link",
        "href": "https://example.org/o",
        "inlines": [{"type": "strong", "inlines": [inner]}],
    }
    invalid(doc(p(outer)), "links may not contain links")


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------


def test_layout_table_places_cells_like_html() -> None:
    tree = DocTree.model_validate(FULL_SAMPLE)
    grid_table = next(block for block in tree.blocks if isinstance(block, Table))
    grid = grid_table.grid()
    assert (grid.n_rows, grid.n_cols) == (3, 3)
    assert [(placed.row, placed.col) for placed in grid.cells] == [
        (0, 0),
        (0, 2),
        (1, 0),
        (1, 1),
        (2, 0),
        (2, 1),
        (2, 2),
    ]
    assert layout_table(grid_table.rows) == grid


def test_traversal_helpers() -> None:
    tree = DocTree.model_validate(FULL_SAMPLE)
    runs = [inline_text(run) for run in iter_inline_runs(tree.blocks)]
    assert runs == [
        "Titel",
        "Abschnitt",
        "Text mit Betonung, Fett und kursiv und Link",
        "Eins",
        "Zwei",
        "Zwei a",
        "A",
        "B",
        "C",
        "D1",
        "D2",
        "E",
        "F",
    ]
    grid_table = next(block for block in tree.blocks if isinstance(block, Table))
    empty = grid_table.rows[2].cells[0]
    assert cell_blocks(empty) == ()
    heading = tree.blocks[0]
    assert isinstance(heading, Heading)
    assert heading.inlines == (Text(type="text", text="Titel"),)


# --------------------------------------------------------------------------
# Published JSON Schemas
# --------------------------------------------------------------------------


def test_committed_schemas_match_the_models_byte_for_byte() -> None:
    published = published_schemas()
    assert sorted(path.name for path in SCHEMAS_DIR.glob("*.json")) == sorted(published)
    for name, content in published.items():
        assert (SCHEMAS_DIR / name).read_bytes() == content.encode("utf-8"), name


def test_full_sample_validates_against_the_published_schema() -> None:
    validator = Draft202012Validator(schema_for("doctree.v1.json"))
    Draft202012Validator.check_schema(validator.schema)
    dumped = DocTree.model_validate(FULL_SAMPLE).model_dump(mode="json")
    assert list(validator.iter_errors(dumped)) == []  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
    assert list(validator.iter_errors(FULL_SAMPLE)) == []  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]


@pytest.mark.parametrize(
    "broken",
    [
        doc(h(7, "too deep")),
        doc(p(t("x")), unknown=1),
        doc(p(t(""))),
        doc({"type": "image"}),
        {"blocks": [p(t("x"))]},
    ],
)
def test_published_schema_rejects_structurally_invalid_trees(broken: dict[str, Any]) -> None:
    validator = Draft202012Validator(schema_for("doctree.v1.json"))
    assert list(validator.iter_errors(broken))  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]


# --------------------------------------------------------------------------
# Rules added by the orchestrator after the M0 reviews
# --------------------------------------------------------------------------


def _paragraph_tree(*inlines: dict[str, Any]) -> dict[str, Any]:
    return {"schema_version": "1", "blocks": [{"type": "paragraph", "inlines": list(inlines)}]}


@pytest.mark.parametrize("codepoint", [0xFFFE, 0xFFFF])
def test_characters_xml_cannot_carry_are_rejected_in_text_and_href(codepoint: int) -> None:
    char = chr(codepoint)
    with pytest.raises(ValidationError, match="XML-incompatible"):
        DocTree.model_validate(_paragraph_tree({"type": "text", "text": f"a{char}b"}))
    link = {
        "type": "link",
        "href": f"https://example.org/{char}",
        "inlines": [{"type": "text", "text": "x"}],
    }
    with pytest.raises(ValidationError, match="XML-incompatible"):
        DocTree.model_validate(_paragraph_tree(link))


def _nest(kind: str, depth: int) -> dict[str, Any]:
    inline: dict[str, Any] = {"type": "text", "text": "x"}
    for _ in range(depth):
        inline = {"type": kind, "inlines": [inline]}
    return inline


def test_inline_nesting_has_a_limit() -> None:
    DocTree.model_validate(_paragraph_tree(_nest("emphasis", MAX_INLINE_DEPTH)))
    with pytest.raises(ValidationError, match="nest at most"):
        DocTree.model_validate(_paragraph_tree(_nest("strong", MAX_INLINE_DEPTH + 1)))


def _nested_list(depth: int) -> dict[str, Any]:
    block: dict[str, Any] = {
        "type": "list",
        "ordered": False,
        "items": [{"inlines": [{"type": "text", "text": "leaf"}]}],
    }
    for _ in range(depth - 1):
        block = {
            "type": "list",
            "ordered": True,
            "items": [{"inlines": [{"type": "text", "text": "item"}], "sublists": [block]}],
        }
    return block


def test_list_nesting_has_a_limit() -> None:
    DocTree.model_validate({"schema_version": "1", "blocks": [_nested_list(MAX_LIST_DEPTH)]})
    with pytest.raises(ValidationError, match="lists may nest at most"):
        DocTree.model_validate(
            {"schema_version": "1", "blocks": [_nested_list(MAX_LIST_DEPTH + 1)]}
        )


def test_list_nesting_limit_applies_inside_table_cells() -> None:
    cell = {"blocks": [_nested_list(MAX_LIST_DEPTH + 1)]}
    table = {"type": "table", "rows": [{"cells": [cell]}]}
    with pytest.raises(ValidationError, match="lists may nest at most"):
        DocTree.model_validate({"schema_version": "1", "blocks": [table]})


_UNCOERCED: list[dict[str, Any]] = [
    {"type": "heading", "level": "2", "inlines": [{"type": "text", "text": "x"}]},
    {"type": "heading", "level": True, "inlines": [{"type": "text", "text": "x"}]},
    {"type": "paragraph", "inlines": [{"type": "text", "text": 5}]},
    {
        "type": "list",
        "ordered": "false",
        "items": [{"inlines": [{"type": "text", "text": "x"}]}],
    },
    {"type": "list", "ordered": 0, "items": [{"inlines": [{"type": "text", "text": "x"}]}]},
    {
        "type": "table",
        "rows": [{"cells": [{"inlines": [], "rowspan": "1"}]}],
    },
    {
        "type": "table",
        "rows": [{"cells": [{"inlines": [], "is_header": "yes"}]}],
    },
]


@pytest.mark.parametrize("block", _UNCOERCED)
def test_scalars_are_not_coerced(block: dict[str, Any]) -> None:
    """The model is as strict as the JSON Schema: no numbers from strings, no bools from numbers."""
    document = {"schema_version": "1", "blocks": [block]}
    with pytest.raises(ValidationError):
        DocTree.model_validate(document)
    with pytest.raises(ValidationError):
        DocTree.model_validate_json(json.dumps(document))
    validator = Draft202012Validator(schema_for("doctree.v1.json"))
    errors = list(validator.iter_errors(document))  # pyright: ignore[reportUnknownMemberType]
    assert errors, "the published schema must reject it too"
