"""Scorer fixtures (SPEC 3.6): every declared expectation holds for the current scorers."""

from __future__ import annotations

from pathlib import Path

import pytest

from docularity.scoring import fixtures as fx
from docularity.scoring.allocation import Allocation
from docularity.scoring.allocation_reference import AllocationReference
from docularity.scoring.metrics import text_f1
from docularity.scoring.records import MetricScore

FIXTURE_ROOT = Path(__file__).resolve().parents[1] / "fixtures" / "scorers"

_RESULTS = fx.run_fixtures(FIXTURE_ROOT)


@pytest.mark.parametrize("result", _RESULTS, ids=[result.label for result in _RESULTS])
def test_fixture_expectation_holds(result: fx.CaseResult) -> None:
    assert result.passed, f"{result.label}: {result.detail}"


def test_every_fixture_file_loads() -> None:
    loaded = fx.load_fixtures(FIXTURE_ROOT)
    assert loaded, "no scorer fixtures found"
    assert len({fixture.name for fixture in loaded}) == len(loaded)


def test_fixture_bounds_must_fit_the_kind(tmp_path: Path) -> None:
    template = """
schema_version: 1
author: implementer
description: d
tree:
  schema_version: "1"
  blocks:
    - {{type: paragraph, inlines: [{{type: text, text: "a b"}}]}}
cases:
  - id: c
    kind: {kind}
    policy: "5"
    description: d
    output: "a b"
    expect:
      text_f1: {{value: {value}}}
"""
    for kind, value in (
        ("perfect", "[0.9, 1.0]"),
        ("equivalence", "[0.5, 0.5]"),
        ("known-bad", "[0.5, 1.0]"),
        ("known-bad", "[0.6, 0.5]"),
        ("known-bad", "[1.0, 1.0]"),
    ):
        path = tmp_path / f"{kind}-{value.replace(' ', '')}.yaml"
        path.write_text(template.format(kind=kind, value=value), encoding="utf-8")
        with pytest.raises(fx.FixtureError):
            fx.load_fixture(path, tmp_path)


_MIXED = """
schema_version: 1
author: implementer
description: d
tree:
  schema_version: "1"
  blocks:
    - {type: heading, level: 1, inlines: [{type: text, text: "Titel"}]}
    - {type: paragraph, inlines: [{type: text, text: "a b"}]}
cases:
  - id: bold-instead-of-heading
    kind: known-bad
    policy: "3"
    description: The heading is missing as a heading; its text is all there.
    output: "**Titel**\n\na b\n"
    expect:
      text_f1: {value: [1.0, 1.0]}
      heading_f1: {value: [0.0, 0.0]}
      table_cell_f1: {applicable: false}
  - id: perfect
    kind: perfect
    policy: "3"
    description: d
    output: "# Titel\n\na b\n"
    expect:
      text_f1: {value: [1.0, 1.0]}
      heading_f1: {value: [1.0, 1.0]}
      teds_policy: {applicable: false}
"""


def test_a_known_bad_case_may_leave_other_metrics_untouched(tmp_path: Path) -> None:
    path = tmp_path / "mixed.yaml"
    path.write_text(_MIXED, encoding="utf-8")
    results = fx.run_fixture(fx.load_fixture(path, tmp_path))
    assert all(result.passed for result in results), [r.detail for r in results]
    covers = {(result.case, result.metric): result.covers for result in results}
    assert covers == {
        ("bold-instead-of-heading", "text_f1"): None,
        ("bold-instead-of-heading", "heading_f1"): "known-bad",
        ("bold-instead-of-heading", "table_cell_f1"): None,
        ("perfect", "text_f1"): "perfect",
        ("perfect", "heading_f1"): "perfect",
        ("perfect", "teds_policy"): None,
    }
    # The known-bad case says nothing bad about text_f1, and nobody covers the
    # table metrics, which do not apply to this document.
    gaps = fx.coverage_gaps(results, ["text_f1", "heading_f1", "teds_policy"])
    assert "text_f1: no known-bad fixture" in gaps
    assert "heading_f1: no known-bad fixture" not in gaps
    assert "teds_policy: no perfect fixture" in gaps
    assert "teds_policy: no fixture written by the implementer" in gaps


def test_a_missing_fixture_directory_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(fx.FixtureError):
        fx.load_fixtures(tmp_path / "nowhere")


def test_coverage_gaps_are_reported() -> None:
    assert fx.coverage_gaps([], ["text_f1"]) == [
        "text_f1: no perfect fixture",
        "text_f1: no equivalence fixture",
        "text_f1: no known-bad fixture",
        "text_f1: no fixture written by the implementer",
        "text_f1: no fixture written by the reviewer",
    ]


# ---------------------------------------------------------------------------
# The fixtures have teeth: scorers made lenient in typical ways fail them.
# (The mutation test of verify check V5 builds on the same idea.)
# ---------------------------------------------------------------------------


def _failures() -> list[str]:
    return [result.label for result in fx.run_fixtures(FIXTURE_ROOT) if not result.passed]


def test_current_scorers_pass_all_fixtures() -> None:
    assert _failures() == []


def test_a_scorer_that_always_returns_one_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    def lenient(*_args: object, **_kwargs: object) -> MetricScore:
        return MetricScore(value=1.0, precision=1.0, recall=1.0)

    monkeypatch.setattr(text_f1, "score_body", lenient)  # the entry point since ADR 0028
    failed = _failures()
    assert any("empty-output" in label for label in failed)
    assert any("duplicated-content" in label for label in failed)


def test_a_scorer_that_ignores_added_content_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    original = text_f1.score_body

    def recall_only(reference: AllocationReference, allocation: Allocation) -> MetricScore:
        result = original(reference, allocation)
        if result.value is None:
            return result
        return MetricScore(value=result.recall, precision=1.0, recall=result.recall)

    # the entry point since ADR 0028 (text_f1 on the body alone)
    monkeypatch.setattr(text_f1, "score_body", recall_only)
    failed = _failures()
    assert any("duplicated-content" in label for label in failed)
    assert any("url-leaked-into-text" in label for label in failed)


def test_a_scorer_that_ignores_case_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    from docularity.scoring import pieces, reference

    def folded(text: str) -> list[str]:
        return [token.casefold() for token in original(text)]

    original = pieces.tokenize
    monkeypatch.setattr(pieces, "tokenize", folded)
    monkeypatch.setattr(reference, "tokenize", folded)
    assert any("uppercased" in label for label in _failures())
