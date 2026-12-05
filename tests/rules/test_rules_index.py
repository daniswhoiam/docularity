"""The rule index stays true (question Q130 (a); S1.5 work package WP0).

The first tests hold the real index: every pointer leads somewhere, nothing that must be
indexed is left out, the list of decision records is the records' own, and the generated
pages are current. The others show that the checker fires: each breaks a copy of the index or
of the files it points at, in a temporary directory, and expects the problem it must report.
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path

import pytest

from docularity.adapters.limits import OUTPUT_LIMITS
from docularity.scoring.registry import SCORERS
from support.rules_index import (
    DECISIONS_PAGE,
    INDEX,
    ROOT,
    RULES_PAGE,
    Absent,
    Index,
    RulesIndexError,
    coverage_problems,
    defines_question,
    load_index,
    parse_index,
    pointer_problems,
    record_problems,
    render_decisions,
    render_rules,
    stale_pages,
    write_pages,
)

LIMITS = tuple(limit.name for limit in OUTPUT_LIMITS)


def _coverage(index: Index, root: Path = ROOT) -> list[str]:
    return coverage_problems(index, metrics=SCORERS, limits=LIMITS, root=root)


# --------------------------------------------------------------------------- the real index


@pytest.fixture(scope="module")
def index() -> Index:
    return load_index()


def test_every_pointer_leads_somewhere(index: Index) -> None:
    assert pointer_problems(index) == []


def test_nothing_is_left_out(index: Index) -> None:
    assert _coverage(index) == []


def test_every_decision_record_is_indexed(index: Index) -> None:
    assert record_problems(index) == []


def test_the_generated_pages_are_current(index: Index) -> None:
    assert stale_pages(index) == []


def test_every_rule_says_why_it_has_no_code_or_nothing_that_holds_it(index: Index) -> None:
    for rule in index.rules:
        for field in (rule.code, rule.held_by):
            if isinstance(field, Absent):
                assert field.reason.strip(), rule.id


def test_the_pages_are_the_same_bytes_every_time(index: Index) -> None:
    assert render_rules(index) == render_rules(load_index())
    assert render_decisions(index) == render_decisions(load_index())


# --------------------------------------------------------------------------- removed rules


def _rule_blocks(text: str) -> dict[str, str]:
    """Each rule's lines in the index, by id: ``  - id:`` and the lines indented under it."""
    rules = text[text.index("\nrules:\n") : text.index("\nrecords:\n")]
    blocks: dict[str, str] = {}
    for match in re.finditer(r"^  - id: (\S+)\n(?: {4}.*\n)*", rules, re.MULTILINE):
        blocks[match.group(1)] = match.group(0)
    return blocks


def _copy_of_index(tmp_path: Path, edit: str | None = None, *, drop: tuple[str, ...] = ()) -> Index:
    """The real index, with the rules ``drop`` taken out, written to and read from a copy."""
    text = (ROOT / INDEX).read_text(encoding="utf-8")
    blocks = _rule_blocks(text)
    for rule_id in drop:
        text = text.replace(blocks[rule_id], "", 1)
    if edit is not None:
        text = edit
    copy = tmp_path / "rules.yaml"
    copy.write_text(text, encoding="utf-8")
    return parse_index(copy.read_bytes())


def _referring(index: Index, kind: str, value: str) -> tuple[str, ...]:
    found: list[str] = []
    for rule in index.rules:
        refs = list(rule.about)
        if not isinstance(rule.held_by, Absent):
            refs += [ref for ref in rule.held_by if ref.kind == "check"]
        if kind == "adr":
            refs = [ref for ref in rule.decided if ref.kind == "adr"]
            if any(ref.value.split(" ")[0] == value for ref in refs):
                found.append(rule.id)
        elif any(ref.kind == kind and ref.value == value for ref in refs):
            found.append(rule.id)
    return tuple(found)


def test_the_rule_blocks_are_every_rule(index: Index) -> None:
    text = (ROOT / INDEX).read_text(encoding="utf-8")
    assert list(_rule_blocks(text)) == [rule.id for rule in index.rules]


@pytest.mark.parametrize(
    ("kind", "value", "expected"),
    [
        ("check", "V6", "check V6: no rule refers to it"),
        ("metric", "heading_f1", "metric heading_f1: no rule refers to it"),
        ("limit", "MAX_GRID_POSITIONS", "limit MAX_GRID_POSITIONS: no rule refers to it"),
        ("adr", "0036", "decision record 0036: no rule refers to it"),
    ],
)
def test_a_removed_rule_leaves_its_subject_unindexed(
    tmp_path: Path, index: Index, kind: str, value: str, expected: str
) -> None:
    referring = _referring(index, kind, value)
    assert referring, "the real index must refer to it"
    copy = _copy_of_index(tmp_path, drop=referring)
    assert len(copy.rules) == len(index.rules) - len(referring)
    assert expected in _coverage(copy)


def test_a_repeated_id_is_found(tmp_path: Path) -> None:
    text = (ROOT / INDEX).read_text(encoding="utf-8")
    block = _rule_blocks(text)["verify-v06-bounds"]
    copy = _copy_of_index(tmp_path, text.replace(block, block + block, 1))
    assert "verify-v06-bounds: the id is used more than once" in _coverage(copy)


def test_a_record_listed_wrongly_is_found(tmp_path: Path) -> None:
    text = (ROOT / INDEX).read_text(encoding="utf-8")
    edited = text.replace("    title: The golden run (WP9)\n", "    title: The golden run\n", 1)
    edited = edited.replace("    status: accepted for S1 (WP6)\n", "    status: rejected\n", 1)
    edited = re.sub(r'  - number: "0013"\n(?: {4}.*\n)*', "", edited, count=1)
    edited = edited[: edited.index("\ngaps:\n")] + "\n"
    unlisted = "docs/decisions/0013-assignment-and-tree-edit-distance.md is not listed"
    # Cutting the gaps leaves every listed gap unaccounted for, 0023 and any number kept for
    # a record drafted elsewhere.
    gaps = [f"record {gap.number}: neither a record nor a listed gap" for gap in load_index().gaps]
    assert record_problems(_copy_of_index(tmp_path, edited)) == [
        "record 0013: " + unlisted,
        "record 0026: the status is not how the record begins it",
        "record 0033: the title is not the record's own",
        *gaps,
    ]
    assert gaps[0] == "record 0023: neither a record nor a listed gap"


def test_a_record_whose_heading_has_another_number_is_found(tmp_path: Path) -> None:
    root = _checkout(tmp_path)
    _edit(root / _RECORD_PATH, "# 0001 —", "# 0002 —")
    assert record_problems(load_index(root), root) == [
        "record 0001: the title is not the record's own"
    ]


# --------------------------------------------------------------------------- broken pointers

_SMALL = """\
groups:
  - id: limits
    title: Limits
    about: One rule, for the tests of the checker.
rules:
  - id: limit-grid-positions
    group: limits
    rule: A table of more than 200,000 grid positions makes the output unscorable.
    decided:
      - spec: "3.3"
      - adr: "0001 B4"
      - question: Q24
    code:
      - src/docularity/scoring/grid.py::output_layout
      - src/docularity/scoring/grid.py::Layout.grid
    held_by:
      - test: tests/scoring/test_grid.py::test_a_table_declaring_too_many_positions_is_refused
      - fixture: tests/fixtures/scorers/table_cell_f1/simple-table.yaml
      - check: V5
    about:
      - limit: MAX_GRID_POSITIONS
records:
  - number: "0001"
    title: Output limits
    status: accepted for the tests
"""

#: The one decision record of the small checkout.
_RECORD_PATH = "docs/decisions/0001-output-limits.md"
_RECORD = """\
# 0001 — Output limits

- **Status:** accepted for the tests of the
  rule index
- **Date:** 2026-12-04

## Decision

B4: an output past a published limit is unscorable.
"""

#: What the small index points at, copied from this checkout into one of its own.
_FILES = (
    "SPEC.md",
    "docs/checkpoints/M1.md",
    "src/docularity/scoring/grid.py",
    "src/docularity/verify/checks/__init__.py",
    "tests/scoring/test_grid.py",
    "tests/fixtures/scorers/table_cell_f1/simple-table.yaml",
)


def _checkout(tmp_path: Path, index_text: str = _SMALL) -> Path:
    root = tmp_path / "checkout"
    for name in _FILES:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, root / name)
    (root / _RECORD_PATH).parent.mkdir(parents=True, exist_ok=True)
    (root / _RECORD_PATH).write_text(_RECORD, encoding="utf-8")
    (root / INDEX).parent.mkdir(parents=True, exist_ok=True)
    (root / INDEX).write_text(index_text, encoding="utf-8")
    return root


def _edit(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")


def test_the_small_index_resolves_in_its_checkout(tmp_path: Path) -> None:
    root = _checkout(tmp_path)
    index = load_index(root)
    assert pointer_problems(index, root) == []
    assert record_problems(index, root) == []


def test_a_renamed_function_is_found(tmp_path: Path) -> None:
    root = _checkout(tmp_path)
    _edit(root / "src/docularity/scoring/grid.py", "def output_layout(", "def table_layout(")
    assert pointer_problems(load_index(root), root) == [
        "limit-grid-positions: code 'src/docularity/scoring/grid.py::output_layout': "
        "output_layout is not defined in src/docularity/scoring/grid.py"
    ]


def test_a_renamed_method_is_found(tmp_path: Path) -> None:
    root = _checkout(tmp_path)
    _edit(root / "src/docularity/scoring/grid.py", "    def grid(", "    def canonical_grid(")
    assert pointer_problems(load_index(root), root) == [
        "limit-grid-positions: code 'src/docularity/scoring/grid.py::Layout.grid': "
        "Layout.grid is not defined in src/docularity/scoring/grid.py"
    ]


def test_a_renamed_test_is_found(tmp_path: Path) -> None:
    root = _checkout(tmp_path)
    _edit(
        root / "tests/scoring/test_grid.py",
        "def test_a_table_declaring_too_many_positions_is_refused(",
        "def test_a_large_table_is_refused(",
    )
    assert pointer_problems(load_index(root), root) == [
        "limit-grid-positions: test "
        "'tests/scoring/test_grid.py::test_a_table_declaring_too_many_positions_is_refused': "
        "no such test"
    ]


def test_a_test_that_only_a_comment_names_is_not_found(tmp_path: Path) -> None:
    root = _checkout(tmp_path)
    _edit(
        root / "tests/scoring/test_grid.py",
        "def test_a_table_declaring_too_many_positions_is_refused(",
        "# test_a_table_declaring_too_many_positions_is_refused\ndef test_renamed(",
    )
    assert len(pointer_problems(load_index(root), root)) == 1


def test_a_removed_fixture_is_found(tmp_path: Path) -> None:
    root = _checkout(tmp_path)
    (root / "tests/fixtures/scorers/table_cell_f1/simple-table.yaml").unlink()
    assert pointer_problems(load_index(root), root) == [
        "limit-grid-positions: fixture 'tests/fixtures/scorers/table_cell_f1/simple-table.yaml': "
        "no such file or directory"
    ]


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ('spec: "3.3"', 'spec: "3.33"', "decided spec '3.33': no such section in SPEC.md"),
        (
            'adr: "0001 B4"',
            'adr: "0001 B9"',
            f"decided adr '0001 B9': {_RECORD_PATH} does not name B9",
        ),
        ('adr: "0001 B4"', 'adr: "0099"', "decided adr '0099': no such decision record"),
        (
            "question: Q24",
            "question: Q9999",
            "decided question 'Q9999': no question file defines it",
        ),
        ("check: V5", "check: V13", "check 'V13': no such check of verify"),
        (
            "grid.py::output_layout\n",
            "grid.py::output_layout.missing\n",
            "code 'src/docularity/scoring/grid.py::output_layout.missing': "
            "output_layout.missing is not defined in src/docularity/scoring/grid.py",
        ),
        (
            "src/docularity/scoring/grid.py::output_layout\n",
            "src/docularity/scoring/gird.py::output_layout\n",
            "code 'src/docularity/scoring/gird.py::output_layout': no such file",
        ),
        (
            "src/docularity/scoring/grid.py::output_layout\n",
            "../outside.py::output_layout\n",
            "code '../outside.py::output_layout': not a path inside the checkout",
        ),
    ],
)
def test_a_pointer_to_nothing_is_found(tmp_path: Path, old: str, new: str, expected: str) -> None:
    assert old in _SMALL
    root = _checkout(tmp_path, _SMALL.replace(old, new, 1))
    assert pointer_problems(load_index(root), root) == [f"limit-grid-positions: {expected}"]


@pytest.mark.parametrize(
    ("text", "question", "defined"),
    [
        ("### Q130. One place that lists every rule\n", "Q130", True),
        ("### Q130. One place that lists every rule\n", "Q13", False),
        ("### Q90 to Q95. Further choices\n", "Q95", True),
        ("- **Q17. List labels an engine types**\n", "Q17", True),
        ("- **Q17. List labels an engine types**\n", "Q1", False),
        ("| Q1, header rows | (a) |\n", "Q1", True),
        ("| **Q65** | WP1 |\n", "Q65", True),
        ("## S15-Q1. Settling what the papers leave open\n", "S15-Q1", True),
        ("## S15-Q1. Settling what the papers leave open\n", "Q1", False),
        ("Text that mentions Q24 in passing.\n", "Q24", False),
        ("| D1 | Q24 is cited in a later cell |\n", "Q24", False),
    ],
)
def test_a_question_is_found_only_where_it_is_defined(
    text: str, question: str, defined: bool
) -> None:
    assert defines_question(text, question) is defined


def test_a_rule_about_an_unknown_metric_or_limit_is_found(tmp_path: Path) -> None:
    text = _SMALL.replace("limit: MAX_GRID_POSITIONS", "limit: MAX_GRID_CELLS")
    root = _checkout(tmp_path, text)
    problems = coverage_problems(load_index(root), metrics=SCORERS, limits=LIMITS, root=root)
    assert "limit-grid-positions: about limit 'MAX_GRID_CELLS': no such limit" in problems


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("    group: limits\n", "    group: limits\n    owner: nobody\n"),
        ("    rule: A table", "    rules: A table"),
        ("      - check: V5\n", "      - check: V5\n        test: also\n"),
        ('      - spec: "3.3"\n', '      - section: "3.3"\n'),
        ("  - id: limit-grid-positions\n", "  - id: Limit Grid Positions\n"),
        ("    held_by:\n", "    held_by: []\n    unused:\n"),
    ],
)
def test_an_index_of_another_shape_is_refused(old: str, new: str) -> None:
    assert old in _SMALL
    with pytest.raises(RulesIndexError):
        parse_index(_SMALL.replace(old, new, 1).encode())


def test_a_rule_without_code_must_say_why() -> None:
    code = "    code:\n      - src/docularity/scoring/grid.py::output_layout\n"
    code += "      - src/docularity/scoring/grid.py::Layout.grid\n"
    assert code in _SMALL
    parse_index(_SMALL.replace(code, "    code:\n      none: a process rule\n").encode())
    with pytest.raises(RulesIndexError):
        parse_index(_SMALL.replace(code, "    code:\n      none: ''\n").encode())
    with pytest.raises(RulesIndexError):
        parse_index(_SMALL.replace(code, "").encode())


def test_a_repeated_key_is_refused() -> None:
    with pytest.raises(RulesIndexError):
        parse_index(
            _SMALL.replace("    group: limits\n", "    group: limits\n    group: x\n").encode()
        )


# --------------------------------------------------------------------------- the pages


def test_written_pages_are_current_and_the_same_bytes_again(tmp_path: Path) -> None:
    root = _checkout(tmp_path)
    assert sorted(write_pages(root)) == sorted([RULES_PAGE, DECISIONS_PAGE])
    first = {page: (root / page).read_bytes() for page in (RULES_PAGE, DECISIONS_PAGE)}
    assert stale_pages(load_index(root), root) == []
    assert write_pages(root) == []
    assert {page: (root / page).read_bytes() for page in first} == first


def test_a_stale_page_is_found(tmp_path: Path) -> None:
    root = _checkout(tmp_path)
    write_pages(root)
    with (root / RULES_PAGE).open("a", encoding="utf-8") as page:
        page.write("An edit by hand.\n")
    (root / DECISIONS_PAGE).unlink()
    assert stale_pages(load_index(root), root) == [
        f"{RULES_PAGE}: out of date; run tests/rules/write_rules_index.py",
        f"{DECISIONS_PAGE}: out of date; run tests/rules/write_rules_index.py",
    ]


def test_a_changed_index_makes_the_pages_stale(tmp_path: Path) -> None:
    root = _checkout(tmp_path)
    write_pages(root)
    _edit(root / INDEX, "makes the output unscorable", "makes the output malformed")
    assert stale_pages(load_index(root), root) == [
        f"{RULES_PAGE}: out of date; run tests/rules/write_rules_index.py"
    ]
