"""``text_f1``: definition, policy-sanctioned representations, and monotonicity."""

from __future__ import annotations

import pytest
from hypothesis import assume, example, given, settings
from hypothesis import strategies as st

from docularity.corpus.tree import DocTree
from docularity.scoring.candidate import project_markdown
from docularity.scoring.metrics import text_f1
from docularity.scoring.records import MetricScore
from docularity.scoring.reference import (
    Repeatable,
    TextReference,
    build_text_reference,
    count_occurrences,
)
from docularity.scoring.reference_markdown import render_reference_markdown
from support.trees import doc_trees


def reference(
    tokens: str,
    *,
    headers: tuple[str, ...] = (),
    merged: dict[str, int] | None = None,
    n_footnotes: int = 0,
) -> TextReference:
    """A reference from words: ``headers`` may repeat freely, ``merged`` values
    may repeat the given number of extra times."""
    words = tuple(tokens.split())
    allowances: list[tuple[tuple[str, ...], int | None]] = [
        (tuple(text.split()), None) for text in headers
    ]
    allowances += [(tuple(text.split()), extra) for text, extra in (merged or {}).items()]
    repeatable = tuple(
        Repeatable(tokens=pattern, extra=extra, in_reference=count_occurrences(words, pattern))
        for pattern, extra in sorted(allowances, key=lambda item: -len(item[0]))
    )
    return TextReference(tokens=words, repeatable=repeatable, n_footnotes=n_footnotes)


def score(ref: TextReference, output: str, markers: str = "") -> MetricScore:
    """``markers`` lists marker elements separated by ``|``, e.g. ``"[ 1 ] | 2"``."""
    elements = [tuple(element.split()) for element in markers.split("|") if element.strip()]
    return text_f1.score_tokens(ref, output.split(), elements)


def prf(result: MetricScore) -> tuple[float, float, float]:
    assert result.value is not None
    assert result.precision is not None
    assert result.recall is not None
    return result.precision, result.recall, result.value


# ---------------------------------------------------------------------------
# The definition
# ---------------------------------------------------------------------------


def test_identical_tokens_score_one() -> None:
    assert prf(score(reference("a b c"), "a b c")) == (1.0, 1.0, 1.0)


def test_order_does_not_matter() -> None:
    assert prf(score(reference("a b c"), "c a b")) == (1.0, 1.0, 1.0)


def test_empty_output_scores_zero() -> None:
    assert prf(score(reference("a b c"), "")) == (0.0, 0.0, 0.0)


def test_disjoint_output_scores_zero() -> None:
    assert prf(score(reference("a b c"), "x y")) == (0.0, 0.0, 0.0)


def test_missing_tokens_cost_recall_only() -> None:
    precision, recall, f1 = prf(score(reference("a b c d"), "a b"))
    assert (precision, recall) == (1.0, 0.5)
    assert f1 == pytest.approx(2 / 3)


def test_extra_tokens_cost_precision_only() -> None:
    precision, recall, f1 = prf(score(reference("a b"), "a b x y"))
    assert (precision, recall) == (0.5, 1.0)
    assert f1 == pytest.approx(2 / 3)


def test_tokens_are_a_multiset() -> None:
    # Two of the three "a" are matched; the third is surplus.
    precision, recall, _ = prf(score(reference("a a b"), "a a a b"))
    assert (precision, recall) == (0.75, 1.0)
    precision, recall, _ = prf(score(reference("a a a b"), "a b"))
    assert (precision, recall) == (1.0, 0.5)


def test_duplicated_document_halves_precision() -> None:
    precision, recall, _ = prf(score(reference("a b c d"), "a b c d a b c d"))
    assert (precision, recall) == (0.5, 1.0)


def test_comparison_is_case_sensitive() -> None:
    assert prf(score(reference("Word"), "word")) == (0.0, 0.0, 0.0)


def test_f1_is_exact_for_equal_precision_and_recall() -> None:
    # 2PR/(P+R) in floats gives 0.8000000000000002 here; one division does not.
    assert prf(score(reference("a a a a a"), "a a a a x")) == (0.8, 0.8, 0.8)


def test_counts_are_reported() -> None:
    result = score(reference("a b c", merged={"c": 1}, n_footnotes=1), "a b c c x", "1 | 2")
    assert result.counts == {
        "matched": 3,
        "reference": 3,
        "output": 5,
        "absorbed": 1,
        "markers_ignored": 2,
        "markers_counted": 0,
    }


def test_metric_does_not_apply_without_reference_tokens() -> None:
    empty = reference("")
    assert not text_f1.applies(empty)
    assert score(empty, "anything").value is None
    assert score(empty, "").value is None


# ---------------------------------------------------------------------------
# Policy 4.1: a duplicated merged-cell value is neither rewarded nor penalized
# ---------------------------------------------------------------------------


def test_duplicated_merged_cell_value_is_absorbed() -> None:
    merged = reference("Total 10 20", merged={"Total": 2})
    assert prf(score(merged, "Total 10 20")) == (1.0, 1.0, 1.0)
    assert prf(score(merged, "Total Total 10 20")) == (1.0, 1.0, 1.0)
    assert prf(score(merged, "Total Total Total 10 20")) == (1.0, 1.0, 1.0)


def test_duplicates_beyond_the_span_are_extra_content() -> None:
    merged = reference("Total 10 20", merged={"Total": 2})
    precision, recall, _ = prf(score(merged, "Total Total Total Total 10 20"))
    assert recall == 1.0
    assert precision == pytest.approx(3 / 4)


def test_a_repeated_value_is_never_a_match() -> None:
    merged = reference("Total 10 20", merged={"Total": 2})
    precision, recall, _ = prf(score(merged, "Total Total"))
    assert (precision, recall) == (1.0, pytest.approx(1 / 3))


def test_only_the_whole_value_may_be_repeated() -> None:
    """Policy 4.1: a covered cell holding a different value is an error. Part of
    the value is a different value."""
    merged = reference("Summe gesamt 10 20", merged={"Summe gesamt": 1})
    assert prf(score(merged, "Summe gesamt Summe gesamt 10 20")) == (1.0, 1.0, 1.0)
    precision, recall, _ = prf(score(merged, "Summe gesamt gesamt 10 20"))
    assert recall == 1.0
    assert precision == pytest.approx(4 / 5)
    precision, _, _ = prf(score(merged, "Summe gesamt gesamt Summe 10 20"))
    assert precision == pytest.approx(4 / 6)


def test_allowances_of_cells_with_the_same_value_add_up() -> None:
    two_cells = reference("n/a x n/a y", merged={"n/a": 2})
    assert prf(score(two_cells, "n/a n/a x n/a n/a y")) == (1.0, 1.0, 1.0)
    assert prf(score(two_cells, "n/a n/a n/a x n/a n/a y"))[0] == pytest.approx(4 / 5)


# ---------------------------------------------------------------------------
# Policy section 2: a repeated header or footer counts once
# ---------------------------------------------------------------------------


def test_repeated_header_is_not_penalized() -> None:
    doc = reference("body text ACME Report", headers=("ACME Report",))
    assert prf(score(doc, "ACME Report body text")) == (1.0, 1.0, 1.0)
    assert prf(score(doc, "ACME Report body ACME Report text ACME Report")) == (1.0, 1.0, 1.0)


def test_missing_header_is_a_miss() -> None:
    doc = reference("body text ACME Report", headers=("ACME Report",))
    precision, recall, _ = prf(score(doc, "body text"))
    assert (precision, recall) == (1.0, 0.5)


def test_only_whole_repetitions_are_forgiven() -> None:
    doc = reference("body text ACME Report", headers=("ACME Report",))
    # "Report" on its own is not a repetition of the header "ACME Report".
    precision, recall, _ = prf(score(doc, "ACME Report body text Report"))
    assert recall == 1.0
    assert precision == pytest.approx(4 / 5)


def test_header_text_that_also_occurs_in_the_body_is_counted_in_the_body() -> None:
    # The body says "Draft" twice and the header says it once: three in total.
    doc = reference("Draft a Draft b Draft", headers=("Draft",))
    assert prf(score(doc, "Draft a Draft b Draft")) == (1.0, 1.0, 1.0)
    # Without the header occurrence there are only two.
    assert prf(score(doc, "Draft a Draft b"))[1] == pytest.approx(4 / 5)
    # Extra repetitions are still forgiven.
    assert prf(score(doc, "Draft Draft Draft a Draft b Draft")) == (1.0, 1.0, 1.0)


def test_nested_header_texts_are_not_budgeted_twice() -> None:
    doc = reference("x ACME Report Report", headers=("ACME Report", "Report"))
    # One surplus "ACME Report": its two tokens are absorbed, nothing more.
    result = score(doc, "x ACME Report Report ACME Report")
    assert prf(result) == (1.0, 1.0, 1.0)
    assert result.counts["absorbed"] == 2
    surplus = score(doc, "x ACME Report Report ACME Report zzz")
    assert prf(surplus)[0] == pytest.approx(4 / 5)


def test_find_occurrences_is_non_overlapping() -> None:
    assert text_f1.find_occurrences(["a", "a", "a"], ["a", "a"]) == [0]
    assert text_f1.find_occurrences(["a", "b", "a", "b"], ["a", "b"]) == [0, 2]
    assert text_f1.find_occurrences(["a", "x", "a", "b"], ["a", "b"]) == [2]
    assert text_f1.find_occurrences(["a"], []) == []
    assert text_f1.find_occurrences([], ["a"]) == []
    assert text_f1.find_occurrences(["a", None, "a"], ["a", "a"]) == []
    assert text_f1.find_occurrences(["a", "b"], ["a", "b", "c"]) == []


# ---------------------------------------------------------------------------
# Policy section 2: footnote reference markers are optional
# ---------------------------------------------------------------------------


def test_markers_are_ignored_when_the_document_has_footnotes() -> None:
    doc = reference("body text note", n_footnotes=1)
    assert prf(score(doc, "body text note")) == (1.0, 1.0, 1.0)
    assert prf(score(doc, "body text note", markers="[ 1 ] | 1 | ↩")) == (1.0, 1.0, 1.0)


def test_markers_are_not_rewarded() -> None:
    doc = reference("body text note 1", n_footnotes=1)
    with_markers = score(doc, "body text", markers="[ 1 ] | 1")
    without = score(doc, "body text")
    assert prf(with_markers) == prf(without)


def test_at_most_three_marker_elements_per_footnote_are_free() -> None:
    doc = reference("body text", n_footnotes=1)
    assert prf(score(doc, "body text", markers="1 | 1 | 1")) == (1.0, 1.0, 1.0)
    precision, recall, _ = prf(score(doc, "body text", markers="1 | 1 | 1 | [ 1 ]"))
    assert recall == 1.0
    assert precision == pytest.approx(2 / 5)  # the fourth element's three tokens count
    two_notes = reference("body text", n_footnotes=2)
    assert prf(score(two_notes, "body text", markers="1 | 1 | 1 | 2 | 2 | 2")) == (1.0, 1.0, 1.0)


def test_marker_shaped_text_is_added_content_in_a_document_without_footnotes() -> None:
    doc = reference("body text", n_footnotes=0)
    precision, recall, _ = prf(score(doc, "body text", markers="1 | 2"))
    assert recall == 1.0
    assert precision == 0.5


def test_empty_marker_elements_do_not_use_up_the_allowance() -> None:
    doc = reference("body", n_footnotes=1)
    result = text_f1.score_tokens(doc, ["body"], [(), ("1",), (), ("1",), ("1",), ()])
    assert prf(result) == (1.0, 1.0, 1.0)


# ---------------------------------------------------------------------------
# Properties (SPEC 3.6)
# ---------------------------------------------------------------------------

_VOCABULARY = ["a", "b", "c", "d", "H1", "H2", ".", ","]
_FOREIGN = ["zz1", "zz2", "zz3"]
_token_lists = st.lists(st.sampled_from(_VOCABULARY), max_size=30)
_marker_lists = st.lists(
    st.lists(st.sampled_from(["1", "2", "[", "]", "a", "↩"]), max_size=3).map(tuple),
    max_size=6,
)


@st.composite
def references(draw: st.DrawFn) -> TextReference:
    body = draw(st.lists(st.sampled_from(_VOCABULARY), min_size=1, max_size=30))
    patterns = draw(
        st.lists(
            st.lists(st.sampled_from(_VOCABULARY), min_size=1, max_size=3).map(tuple),
            max_size=3,
            unique=True,
        )
    )
    tokens = list(body)
    allowances: list[tuple[tuple[str, ...], int | None]] = []
    for pattern in patterns:
        if draw(st.booleans()):
            tokens.extend(pattern)  # a header or footer text: in the reference once
            allowances.append((pattern, None))
        else:
            allowances.append((pattern, draw(st.integers(1, 3))))
    words = tuple(tokens)
    return TextReference(
        tokens=words,
        repeatable=tuple(
            Repeatable(tokens=pattern, extra=extra, in_reference=count_occurrences(words, pattern))
            for pattern, extra in sorted(allowances, key=lambda item: -len(item[0]))
        ),
        n_footnotes=draw(st.integers(0, 2)),
    )


@given(references(), _token_lists, _marker_lists)
def test_scores_stay_in_the_unit_interval(
    ref: TextReference, output: list[str], markers: list[tuple[str, ...]]
) -> None:
    precision, recall, f1 = prf(text_f1.score_tokens(ref, output, markers))
    for value in (precision, recall, f1):
        assert 0.0 <= value <= 1.0
    assert min(precision, recall) <= f1 <= max(precision, recall)


@given(references(), _marker_lists)
def test_the_reference_itself_scores_one(
    ref: TextReference, markers: list[tuple[str, ...]]
) -> None:
    assert prf(text_f1.score_tokens(ref, ref.tokens)) == (1.0, 1.0, 1.0)
    allowed = markers[: text_f1.MARKERS_PER_FOOTNOTE * ref.n_footnotes]
    assert prf(text_f1.score_tokens(ref, ref.tokens, allowed)) == (1.0, 1.0, 1.0)


@given(references(), _token_lists, _marker_lists, st.data())
def test_deleting_content_never_increases_recall(
    ref: TextReference, output: list[str], markers: list[tuple[str, ...]], data: st.DataObject
) -> None:
    keep = data.draw(st.lists(st.booleans(), min_size=len(output), max_size=len(output)))
    shorter = [token for token, kept in zip(output, keep, strict=True) if kept]
    fewer_markers = markers[: data.draw(st.integers(0, len(markers)))]
    before = prf(text_f1.score_tokens(ref, output, markers))[1]
    assert prf(text_f1.score_tokens(ref, shorter, fewer_markers))[1] <= before


@given(references(), _token_lists, _marker_lists, st.data())
def test_adding_content_never_decreases_recall(
    ref: TextReference, output: list[str], markers: list[tuple[str, ...]], data: st.DataObject
) -> None:
    extra = data.draw(st.lists(st.sampled_from(_VOCABULARY + _FOREIGN), max_size=10))
    more_markers = markers + data.draw(_marker_lists)
    before = prf(text_f1.score_tokens(ref, output, markers))[1]
    assert prf(text_f1.score_tokens(ref, output + extra, more_markers))[1] >= before


@given(references(), _token_lists, _marker_lists, st.data())
def test_adding_content_the_document_lacks_never_increases_precision(
    ref: TextReference, output: list[str], markers: list[tuple[str, ...]], data: st.DataObject
) -> None:
    longer = list(output)
    for token in data.draw(st.lists(st.sampled_from(_FOREIGN), min_size=1, max_size=5)):
        longer.insert(data.draw(st.integers(0, len(longer))), token)
    more_markers = markers + [
        (token,) for token in data.draw(st.lists(st.sampled_from(_FOREIGN), max_size=3))
    ]
    before = prf(text_f1.score_tokens(ref, output, markers))[0]
    assert prf(text_f1.score_tokens(ref, longer, more_markers))[0] <= before


@given(references(), _token_lists, _marker_lists, st.data())
def test_recall_ignores_output_order(
    ref: TextReference, output: list[str], markers: list[tuple[str, ...]], data: st.DataObject
) -> None:
    shuffled = data.draw(st.permutations(output))
    before = prf(text_f1.score_tokens(ref, output, markers))[1]
    assert prf(text_f1.score_tokens(ref, shuffled, markers))[1] == before


# ---------------------------------------------------------------------------
# Whole pipeline: a tree against Markdown
# ---------------------------------------------------------------------------


def _score_markdown(tree: DocTree, markdown: str) -> MetricScore:
    return text_f1.score(build_text_reference(tree), project_markdown(markdown).text)


def _text(value: str) -> dict[str, object]:
    return {"type": "text", "text": value}


def _link(text: str) -> dict[str, object]:
    return {"type": "link", "href": "#anchor", "inlines": [_text(text)]}


def _tree(blocks: list[dict[str, object]], **parts: object) -> DocTree:
    return DocTree.model_validate({"schema_version": "1", "blocks": blocks, **parts})


def _note(identifier: str, text: str) -> dict[str, object]:
    return {
        "type": "footnote",
        "id": identifier,
        "blocks": [{"type": "paragraph", "inlines": [_text(text)]}],
    }


def _footer(*inlines: dict[str, object]) -> dict[str, object]:
    return {
        "type": "region",
        "kind": "footer",
        "blocks": [{"type": "paragraph", "inlines": list(inlines)}],
    }


#: Trees that broke an earlier version of the scorer. Each is a faithful document
#: whose own reference rendering did not score 1.0.
_REGRESSIONS = [
    # A link into the document whose text is a number is content, not a marker.
    _tree([{"type": "paragraph", "inlines": [_link("0")]}]),
    # ... also when it is glued to other text,
    _tree(
        [{"type": "paragraph", "inlines": [_text("0")]}],
        regions=[_footer(_text("0"), _link("0"))],
    ),
    # ... when a real footnote marker stands in the same word,
    _tree(
        [
            {
                "type": "list",
                "ordered": False,
                "items": [
                    {"inlines": [{"type": "footnote_ref", "id": "fn1"}, _text("0"), _link("0")]}
                ],
            }
        ],
        footnotes=[_note("fn1", "0")],
    ),
    # ... when two such links form one word,
    _tree(
        [{"type": "paragraph", "inlines": [_text("0")]}],
        regions=[_footer(_link("0"), _link("0"))],
    ),
    # ... and when it completes a repetition of a footer.
    _tree(
        [{"type": "paragraph", "inlines": [_text("0")]}],
        regions=[
            _footer(_text("00 0000")),
            _footer(_text("00 000"), _link("0")),
        ],
    ),
    # Two content links and two footnote markers in one table cell: no single
    # change of reading improves on either starting point.
    _tree(
        [
            {
                "type": "table",
                "rows": [
                    {
                        "cells": [
                            {
                                "inlines": [
                                    _text("Seite"),
                                    _link("1"),
                                    _link("2"),
                                    {"type": "footnote_ref", "id": "a"},
                                    {"type": "footnote_ref", "id": "b"},
                                ]
                            }
                        ]
                    }
                ],
            }
        ],
        footnotes=[_note("a", "erste"), _note("b", "zweite")],
    ),
]


@settings(max_examples=300, deadline=None)
@given(doc_trees())
@example(_REGRESSIONS[0])
@example(_REGRESSIONS[1])
@example(_REGRESSIONS[2])
@example(_REGRESSIONS[3])
@example(_REGRESSIONS[4])
@example(_REGRESSIONS[5])
def test_a_trees_own_reference_rendering_scores_one(tree: DocTree) -> None:
    ref = build_text_reference(tree)
    assume(text_f1.applies(ref))
    markdown = render_reference_markdown(tree)
    produced = project_markdown(markdown)
    result = text_f1.score(ref, produced.text)
    assert prf(result) == (1.0, 1.0, 1.0), (markdown, ref, produced)


_SENTINEL = DocTree.model_validate(
    {
        "schema_version": "1",
        "blocks": [
            {"type": "paragraph", "inlines": [{"type": "text", "text": "zzsentinel zzsentinel"}]}
        ],
    }
).blocks[0]


@settings(max_examples=100, deadline=None)
@given(doc_trees(), st.data())
def test_dropping_a_block_of_the_rendering_lowers_recall(
    tree: DocTree, data: st.DataObject
) -> None:
    position = data.draw(st.integers(0, len(tree.blocks)))
    blocks = (*tree.blocks[:position], _SENTINEL, *tree.blocks[position:])
    marked = tree.model_copy(update={"blocks": blocks})
    assume("zzsentinel" not in build_text_reference(tree).tokens)

    rendering = render_reference_markdown(marked)
    assert prf(_score_markdown(marked, rendering)) == (1.0, 1.0, 1.0)

    chunks = rendering.strip("\n").split("\n\n")
    assert chunks.count("zzsentinel zzsentinel") == 1
    without = "\n\n".join(chunk for chunk in chunks if chunk != "zzsentinel zzsentinel")
    precision, recall, _ = prf(_score_markdown(marked, without))
    # What is left is all correct, unless nothing is left: precision is 0 by
    # definition when there is no output to judge.
    anything_left = len(build_text_reference(tree).tokens) > 0
    assert precision == (1.0 if anything_left else 0.0)
    assert recall < 1.0


def test_empty_output_scores_zero_against_any_tree() -> None:
    tree = DocTree.model_validate({"schema_version": "1", "blocks": [_SENTINEL.model_dump()]})
    assert prf(_score_markdown(tree, "")) == (0.0, 0.0, 0.0)


@settings(max_examples=100, deadline=None)
@given(doc_trees(with_regions=False))
def test_appending_foreign_text_lowers_precision_and_keeps_recall(tree: DocTree) -> None:
    ref = build_text_reference(tree)
    assume(text_f1.applies(ref))
    assume("zzqx" not in ref.tokens)
    markdown = render_reference_markdown(tree) + "\n\nzzqx zzqx zzqx\n"
    precision, recall, _ = prf(_score_markdown(tree, markdown))
    assert recall == 1.0
    assert precision < 1.0
