"""The output limits are published once, versioned, and are the limits the harness applies.

SPEC 3.3 and ADR 0022, decision B4: the limits on result size, nesting and table
size are part of the adapter contract, so that an output exceeding one is a
property of the engine's output. WP3 of the S1 remainder spec: one versioned
module and a section in the adapter documentation publish them, with the values
the scorers have always used.
"""

from __future__ import annotations

import ast
from pathlib import Path

from docularity.adapters import limits
from docularity.paths import repo_root
from docularity.runner import execute
from docularity.scoring import grid, grits_tables, html_dom, registry, teds_reading
from docularity.scoring.metrics import teds_policy

SOURCE = repo_root() / "src" / "docularity"
DOCUMENTATION = repo_root() / "docs" / "adapter-contract.md"


def test_the_published_values_are_the_ones_the_harness_has_always_used() -> None:
    """A change to any value, or to the set of limits, bumps OUTPUT_LIMITS_VERSION.

    Update this table together with the version; the old values are those of
    scoring/grid.py, scoring/html_dom.py, the teds_policy scorer and the runner
    before the limits were published. Version 2 (S15-Q15) changed no value: the pair
    limit now also covers ``teds``, ``teds_s``, ``grits_con`` and ``grits_top``.
    """
    assert limits.OUTPUT_LIMITS_VERSION == "2"
    assert {limit.name: limit.value for limit in limits.OUTPUT_LIMITS} == {
        "MAX_RESULT_BYTES": 64 * 1024 * 1024,
        "MAX_BLOCK_NESTING": 200,
        "MAX_HTML_NESTING": 512,
        "MAX_NESTING_WORK": 20_000_000,
        "MAX_TABLE_NESTING": 8,
        "MAX_GRID_POSITIONS": 200_000,
        "MAX_TABLE_NODE_PAIRS": 4_000_000,
    }


def test_each_entry_is_the_constant_it_names() -> None:
    for limit in limits.OUTPUT_LIMITS:
        assert getattr(limits, limit.name) == limit.value, limit.name


def test_only_the_result_size_is_judged_by_the_runner() -> None:
    """A result.json too large to read is malformed; any other limit makes output unscorable."""
    consequences = {limit.name: limit.consequence for limit in limits.OUTPUT_LIMITS}
    assert consequences.pop("MAX_RESULT_BYTES") == "malformed"
    assert set(consequences.values()) == {"unscorable"}


def test_the_harness_applies_the_published_limits() -> None:
    assert execute.MAX_RESULT_BYTES == limits.MAX_RESULT_BYTES
    assert html_dom.MAX_BLOCK_NESTING == limits.MAX_BLOCK_NESTING
    assert html_dom.MAX_HTML_NESTING == limits.MAX_HTML_NESTING
    assert html_dom.MAX_NESTING_WORK == limits.MAX_NESTING_WORK
    assert grid.MAX_TABLE_NESTING == limits.MAX_TABLE_NESTING
    assert grid.MAX_GRID_POSITIONS == limits.MAX_GRID_POSITIONS
    # Every scorer that compares a pair of tables reads the one published pair limit.
    assert teds_policy.MAX_TABLE_NODE_PAIRS == limits.MAX_TABLE_NODE_PAIRS
    assert teds_reading.MAX_TABLE_NODE_PAIRS == limits.MAX_TABLE_NODE_PAIRS
    assert grits_tables.MAX_TABLE_NODE_PAIRS == limits.MAX_TABLE_NODE_PAIRS
    assert not hasattr(teds_policy, "MAX_NODE_PAIRS")


def test_the_pair_limit_names_every_metric_that_applies_it() -> None:
    """S15-Q15 (a): one limit for the five metrics that compare a pair of tables."""
    (pair,) = (limit for limit in limits.OUTPUT_LIMITS if limit.name == "MAX_TABLE_NODE_PAIRS")
    for metric in ("teds_policy", "teds", "teds_s", "grits_con", "grits_top"):
        assert f"`{metric}`" in pair.measure, metric


def test_the_adapter_documentation_publishes_exactly_these_limits() -> None:
    assert limits.limits_table() in DOCUMENTATION.read_text(encoding="utf-8")


def test_every_receipt_records_the_version_of_the_limits() -> None:
    assert registry.component_versions()["output_limits"] == limits.OUTPUT_LIMITS_VERSION


def _refusals(path: Path) -> list[set[str]]:
    """For every ``raise ProjectionError(...)`` in ``path``, the names its ``if`` tests."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    parents: dict[ast.AST, ast.AST] = {
        child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)
    }
    found: list[set[str]] = []
    for node in ast.walk(tree):
        if not (
            isinstance(node, ast.Raise)
            and isinstance(node.exc, ast.Call)
            and isinstance(node.exc.func, ast.Name)
            and node.exc.func.id == "ProjectionError"
        ):
            continue
        enclosing: ast.AST | None = parents.get(node)
        while enclosing is not None and not isinstance(enclosing, ast.If):
            enclosing = parents.get(enclosing)
        tested: set[str] = set()
        if isinstance(enclosing, ast.If):
            tested = {name.id for name in ast.walk(enclosing.test) if isinstance(name, ast.Name)}
        found.append(tested)
    return found


def test_the_scorers_refuse_an_output_only_at_a_published_limit() -> None:
    """``ProjectionError`` is what makes an attempt unscorable, so it may be raised only
    where an output exceeds a published limit. A new refusal fails here until its
    limit is published in docularity.adapters.limits and the documentation."""
    published = {limit.name for limit in limits.OUTPUT_LIMITS}
    sites = {
        path.relative_to(SOURCE).as_posix(): _refusals(path)
        for path in sorted(SOURCE.rglob("*.py"))
        if _refusals(path)
    }
    assert {name: len(tests) for name, tests in sites.items()} == {
        "scoring/grid.py": 2,
        "scoring/grits_tables.py": 1,
        "scoring/html_dom.py": 3,
        "scoring/metrics/teds_policy.py": 1,
        "scoring/teds_reading.py": 1,
    }
    for name, tests in sites.items():
        for tested in tests:
            assert tested & published, f"{name}: a refusal tests none of {sorted(published)}"
