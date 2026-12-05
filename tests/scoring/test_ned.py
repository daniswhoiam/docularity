"""``ned``, the normalized edit distance of the body text (ADR 0038).

The fixtures of ``tests/fixtures/scorer-pending/ned/`` are run here. They are in the format of
``tests/fixtures/scorers/`` and move there when ``ned`` is registered; until then the fixture
model, which expects 1.0 of a perfect case, and ``docularity verify`` (V5) do not read them.
Here a perfect or equivalence case must expect exactly 0.0 of ``ned``, its best value, and a
known-bad case must bound ``ned`` strictly above 0.0 or another metric strictly below 1.0.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import pytest
import yaml
from hypothesis import given, settings
from hypothesis import strategies as st

from docularity.corpus.tree import DocTree
from docularity.scoring import fixtures as fx
from docularity.scoring.allocation import Allocation, allocate
from docularity.scoring.allocation_reference import AllocationReference
from docularity.scoring.body_text import body_texts, reference_text
from docularity.scoring.candidate import project_markdown
from docularity.scoring.metrics import ned
from docularity.scoring.records import MetricScore
from docularity.scoring.reference import build_reference
from docularity.scoring.reference_markdown import render_reference_markdown
from docularity.scoring.registry import SCORERS
from support.forms import Form
from support.overlap_trees import in_a_p1_limit
from support.trees import doc_trees

PENDING = Path(__file__).resolve().parents[1] / "fixtures" / "scorer-pending" / "ned"
AGREED = Path(__file__).resolve().parents[1] / "fixtures" / "scorers"


def _furniture(tree: DocTree) -> AllocationReference:
    furniture = build_reference(tree).furniture
    assert furniture is not None
    return furniture


def score_ned(tree: DocTree, markdown: str) -> MetricScore:
    return ned.score(_furniture(tree), project_markdown(markdown).blocks)


# --- the pending fixtures ------------------------------------------------------------------


@dataclass(frozen=True)
class _Case:
    label: str
    kind: str
    tree: DocTree
    output: str
    expect: dict[str, fx.Expectation]


def _pending() -> list[_Case]:
    cases: list[_Case] = []
    for path in sorted(PENDING.glob("*.yaml")):
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        assert raw["schema_version"] == 1
        assert raw["author"] in ("implementer", "reviewer")
        tree = DocTree.model_validate(raw["tree"])
        for case in raw["cases"]:
            expect = {
                metric: fx.Expectation.model_validate(bounds)
                for metric, bounds in case["expect"].items()
            }
            cases.append(
                _Case(f"{path.stem}/{case['id']}", case["kind"], tree, case["output"], expect)
            )
    return cases


_CASES = _pending()


def _judge(case: _Case, metric: str, expectation: fx.Expectation) -> str | None:
    reference = build_reference(case.tree)
    candidate = project_markdown(case.output)
    if metric == ned.NAME:
        assert reference.furniture is not None
        result = ned.score(reference.furniture, candidate.blocks)
    else:
        result = SCORERS[metric].score(reference, candidate)
    if not expectation.applicable:
        return None if result.value is None else f"expected not applicable, got {result.value}"
    assert expectation.value is not None
    low, high = expectation.value
    if result.value is None or not low <= result.value <= high:
        return f"{metric} = {result.value!r}, expected [{low}, {high}]; counts {result.counts}"
    return None


@pytest.mark.parametrize(
    ("case", "metric"),
    [(case, metric) for case in _CASES for metric in case.expect],
    ids=[f"{case.label}[{metric}]" for case in _CASES for metric in case.expect],
)
def test_pending_fixture_expectation_holds(case: _Case, metric: str) -> None:
    problem = _judge(case, metric, case.expect[metric])
    assert problem is None, problem


@pytest.mark.parametrize("case", _CASES, ids=[case.label for case in _CASES])
def test_pending_fixture_bounds_fit_the_kind(case: _Case) -> None:
    """The fixture rules of ``tests/fixtures/scorers/README.md``, with ``ned``'s best value 0."""
    assert case.kind in ("perfect", "equivalence", "known-bad")
    worse = 0
    for metric, expectation in case.expect.items():
        if expectation.value is None:
            continue
        best = 0.0 if metric == ned.NAME else 1.0
        if expectation.value == (best, best):
            continue
        assert case.kind == "known-bad", f"a {case.kind} case must expect {metric} = {best}"
        low, high = expectation.value
        assert (low > best) if best == 0.0 else (high < best), (metric, expectation.value)
        worse += 1
    if case.kind == "known-bad":
        assert worse, "a known-bad case must bound a metric away from its best value"


def test_the_pending_fixtures_cover_every_kind() -> None:
    kinds = {case.kind for case in _CASES if ned.NAME in case.expect}
    assert kinds == {"perfect", "equivalence", "known-bad"}


# --- exact counts, derived by hand ---------------------------------------------------------


def _paragraphs(*texts: str) -> DocTree:
    return DocTree.model_validate(
        {
            "schema_version": "1",
            "blocks": [
                {"type": "paragraph", "inlines": [{"type": "text", "text": text}]} for text in texts
            ],
        }
    )


def test_counts_are_the_distance_and_the_two_lengths() -> None:
    # "lewenstein" for "levenshtein": substitute w by v, insert h; 2 over max(11, 10) = 11
    result = score_ned(_paragraphs("levenshtein"), "lewenstein\n")
    assert result.counts == {"distance": 2, "reference": 11, "output": 10}
    assert result.value == 2 / 11
    assert result.precision is None
    assert result.recall is None


def test_swapped_paragraphs_cost_what_text_f1_does_not_see() -> None:
    # "cd ab" for "ab cd": 4 substitutions (see order.yaml for why no fewer edits do)
    tree = _paragraphs("ab", "cd")
    result = score_ned(tree, "cd\n\nab\n")
    assert result.counts == {"distance": 4, "reference": 5, "output": 5}
    text_f1 = SCORERS["text_f1"].score(build_reference(tree), project_markdown("cd\n\nab\n"))
    assert text_f1.value == 1.0


def test_both_texts_empty_is_distance_zero() -> None:
    assert ned.NED.compare("", "") == MetricScore(
        value=0.0, counts={"distance": 0, "reference": 0, "output": 0}
    )


def test_one_text_empty_is_distance_one() -> None:
    assert ned.NED.compare("abc", "").value == 1.0
    assert ned.NED.compare("", "abc").value == 1.0


def test_a_document_of_tables_only_is_not_scored() -> None:
    """Applicability is decided by the reference alone (ADR 0007): with tables left out, a
    document of tables has no reference text."""
    tree = DocTree.model_validate(
        {
            "schema_version": "1",
            "blocks": [
                {
                    "type": "table",
                    "rows": [{"cells": [{"inlines": [{"type": "text", "text": "x"}]}]}],
                }
            ],
        }
    )
    assert not ned.applies(_furniture(tree))
    assert score_ned(tree, "x\n").value is None
    assert score_ned(tree, "").value is None


def test_the_reference_text_is_the_body_without_tables_and_furniture() -> None:
    tree = DocTree.model_validate(
        {
            "schema_version": "1",
            "blocks": [
                {"type": "heading", "level": 2, "inlines": [{"type": "text", "text": "Titel"}]},
                {
                    "type": "paragraph",
                    "inlines": [
                        {"type": "text", "text": "Ein  Satz"},
                        {"type": "footnote_ref", "id": "f"},
                        {"type": "text", "text": "."},
                    ],
                },
                {
                    "type": "table",
                    "rows": [{"cells": [{"inlines": [{"type": "text", "text": "Zelle"}]}]}],
                },
                {
                    "type": "list",
                    "ordered": True,
                    "items": [
                        {
                            "inlines": [{"type": "text", "text": "a"}],
                            "sublists": [
                                {
                                    "type": "list",
                                    "ordered": False,
                                    "items": [{"inlines": [{"type": "text", "text": "b"}]}],
                                }
                            ],
                        }
                    ],
                },
            ],
            "footnotes": [
                {
                    "type": "footnote",
                    "id": "f",
                    "blocks": [
                        {"type": "paragraph", "inlines": [{"type": "text", "text": "Notiz"}]}
                    ],
                }
            ],
            "regions": [
                {
                    "type": "region",
                    "kind": "header",
                    "blocks": [
                        {"type": "paragraph", "inlines": [{"type": "text", "text": "Kopf"}]}
                    ],
                }
            ],
        }
    )
    assert reference_text(_furniture(tree)) == "Titel Ein Satz. a b"


def test_pieces_of_one_word_stay_joined() -> None:
    """A footnote's text written inside a word is cut out of it (ADR 0028 O3); what is left of
    the word on either side stays one word on that side."""
    tree = DocTree.model_validate(
        {
            "schema_version": "1",
            "blocks": [
                {
                    "type": "paragraph",
                    "inlines": [
                        {"type": "text", "text": "x"},
                        {"type": "footnote_ref", "id": "f"},
                        {"type": "text", "text": " y"},
                    ],
                }
            ],
            "footnotes": [
                {
                    "type": "footnote",
                    "id": "f",
                    "blocks": [
                        {"type": "paragraph", "inlines": [{"type": "text", "text": "Notiz eins"}]}
                    ],
                }
            ],
        }
    )
    texts = body_texts(_furniture(tree), project_markdown("x [Notiz eins]. y\n").blocks)
    assert texts.output == "x [ ]. y"


def test_a_held_note_copy_is_read_on_its_own_reading() -> None:
    """A note written twice, the second time with its number as a link: the first copy is
    credited, the second is held on the reading that keeps the link's "2" (ADR 0028 A1), and a
    held note copy counts (Q93). Its words are read as the occurrence reads them."""
    tree = DocTree.model_validate(
        {
            "schema_version": "1",
            "blocks": [
                {
                    "type": "paragraph",
                    "inlines": [
                        {"type": "text", "text": "Text"},
                        {"type": "footnote_ref", "id": "f"},
                        {"type": "text", "text": "."},
                    ],
                }
            ],
            "footnotes": [
                {
                    "type": "footnote",
                    "id": "f",
                    "blocks": [
                        {
                            "type": "paragraph",
                            "inlines": [{"type": "text", "text": "Siehe Abschnitt 2."}],
                        }
                    ],
                }
            ],
        }
    )
    output = "Text.\n\nSiehe Abschnitt 2.\n\nSiehe Abschnitt [2](#s2).\n"
    texts = body_texts(_furniture(tree), project_markdown(output).blocks)
    held = [o for o in texts.allocation.occurrences if o.role == "held"]
    assert len(held) == 1
    assert held[0].readings
    assert texts.output == "Text. Siehe Abschnitt 2."


# --- the allocation is the allocator's own, and the text is what text_f1 counts -------------


def _agreed_outputs() -> list[tuple[str, DocTree, str]]:
    found: list[tuple[str, DocTree, str]] = []
    for fixture in fx.load_fixtures(AGREED):
        for case in fixture.content.cases:
            found.append((f"{fixture.name}/{case.id}", fixture.content.tree, case.output))
    return found


_AGREED = _agreed_outputs()


def _same(one: Allocation, other: Allocation) -> bool:
    return (
        one.matched == other.matched
        and one.extra == other.extra
        and one.neutral == other.neutral
        and one.credited == other.credited
        and one.running == other.running
        and one.counted == other.counted
        and one.region_weight == other.region_weight
        and one.footnote_weight == other.footnote_weight
        and one.copies == other.copies
        and one.header_copies == other.header_copies
        and [(o.line, o.block, o.start, o.end, o.role) for o in one.occurrences]
        == [(o.line, o.block, o.start, o.end, o.role) for o in other.occurrences]
    )


def _counted_by_text_f1(allocation: Allocation) -> Counter[str]:
    return +(allocation.matched + allocation.extra)


@pytest.mark.parametrize("item", _AGREED, ids=[label for label, _, _ in _AGREED])
def test_the_output_text_is_what_text_f1_counts(item: tuple[str, DocTree, str]) -> None:
    """On every output of the agreed scorer fixtures: the allocation ``ned`` reads is
    :func:`allocate`'s, and in an output without table cells the tokens of ``ned``'s output
    text are those ``text_f1`` counts: matched, extra, and the counted markers (ADR 0028 C)."""
    _, tree, output = item
    furniture = _furniture(tree)
    try:
        blocks = project_markdown(output).blocks
    except Exception:  # an unreadable output is unscorable; nothing to compare
        return
    texts = body_texts(furniture, blocks)
    assert _same(texts.allocation, allocate(furniture, blocks))
    # every fragment is part of an output word: no held occurrence fell back to loose tokens
    assert all(fragment.word[1] >= 0 for fragment in texts.fragments)
    if any(block.in_cell for block in blocks):
        return
    tokens: Counter[str] = Counter()
    for fragment in texts.fragments:
        tokens.update(fragment.tokens)
    allocation = texts.allocation
    assert sum(tokens.values()) == sum(_counted_by_text_f1(allocation).values()) + (
        allocation.counted
    )
    if not allocation.counted:
        assert +tokens == _counted_by_text_f1(allocation)


# --- properties ----------------------------------------------------------------------------


@settings(max_examples=200, deadline=None)
@given(doc_trees())
def test_a_trees_own_reference_rendering_is_at_distance_zero(tree: DocTree) -> None:
    """ADR 0028 P1 for ``ned``, outside the named limits of its section 8."""
    if in_a_p1_limit(tree, Form()) is not None:
        return
    result = score_ned(tree, render_reference_markdown(tree))
    assert result.value in (None, 0.0), result


@settings(max_examples=150, deadline=None)
@given(doc_trees())
def test_whether_ned_applies_is_decided_by_the_ground_truth_alone(tree: DocTree) -> None:
    applies = ned.applies(_furniture(tree))
    for output in ("", "# x\n\n| a |\n|---|\n| b |\n", render_reference_markdown(tree)):
        assert (score_ned(tree, output).value is not None) == applies


@settings(max_examples=150, deadline=None)
@given(doc_trees())
def test_an_empty_output_is_at_distance_one(tree: DocTree) -> None:
    assert score_ned(tree, "").value in (None, 1.0)


@settings(max_examples=150, deadline=None)
@given(doc_trees(), st.sampled_from(["", "# Fremd\n\n", "Text[^1]\n\n[^1]: Anm.\n", "zz qq\n"]))
def test_the_value_stays_in_the_unit_interval(tree: DocTree, extra: str) -> None:
    rendering = render_reference_markdown(tree)
    for output in (extra, rendering + "\n" + extra, extra + "\n" + rendering):
        result = score_ned(tree, output)
        if result.value is None:
            continue
        assert 0.0 <= result.value <= 1.0
        assert result.counts["distance"] <= max(result.counts["reference"], result.counts["output"])


_TEXTS = st.text(alphabet="ab .,äß", max_size=30)


@settings(max_examples=300, deadline=None)
@given(_TEXTS, _TEXTS, _TEXTS)
def test_identity_symmetry_and_the_triangle_inequality(first: str, second: str, third: str) -> None:
    one = ned.NED.compare(first, second)
    assert one.value == ned.NED.compare(second, first).value
    assert (one.value == 0.0) == (first == second)
    assert ned.NED.compare(first, first).value == 0.0
    distance = one.counts["distance"]
    assert (
        ned.NED.compare(first, third).counts["distance"]
        <= distance + (ned.NED.compare(second, third).counts["distance"])
    )
