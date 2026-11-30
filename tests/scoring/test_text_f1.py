"""``text_f1``: definition, policy-sanctioned representations, and monotonicity."""

from __future__ import annotations

import pytest
from hypothesis import assume, given, settings
from hypothesis import strategies as st

from docularity.corpus.tree import DocTree
from docularity.scoring.candidate import project_markdown
from docularity.scoring.metrics import text_f1
from docularity.scoring.records import MetricScore
from docularity.scoring.reference import TextReference, build_text_reference
from docularity.scoring.reference_markdown import render_reference_markdown
from support.trees import doc_trees


def reference(
    tokens: str,
    *,
    optional: dict[str, int] | None = None,
    repeatable: tuple[str, ...] = (),
    has_footnotes: bool = False,
) -> TextReference:
    return TextReference(
        tokens=tuple(tokens.split()),
        optional=optional or {},
        repeatable=tuple(tuple(text.split()) for text in repeatable),
        has_footnotes=has_footnotes,
    )


def score(ref: TextReference, output: str, markers: str = "") -> MetricScore:
    return text_f1.score_tokens(ref, output.split(), markers.split())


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


def test_counts_are_reported() -> None:
    result = score(reference("a b c", optional={"c": 1}), "a b c c x")
    assert result.counts == {
        "matched": 3,
        "reference": 3,
        "output": 5,
        "absorbed": 1,
        "markers": 0,
        "markers_matched": 0,
        "markers_ignored": 0,
    }


def test_metric_does_not_apply_without_reference_tokens() -> None:
    empty = reference("")
    assert not text_f1.applies(empty)
    assert score(empty, "anything").value is None
    assert score(empty, "").value is None


# ---------------------------------------------------------------------------
# Policy 4.1: duplicated merged-cell values are neither rewarded nor penalized
# ---------------------------------------------------------------------------


def test_duplicated_merged_cell_value_is_absorbed() -> None:
    merged = reference("Total 10 20", optional={"Total": 2})
    assert prf(score(merged, "Total 10 20")) == (1.0, 1.0, 1.0)
    assert prf(score(merged, "Total Total 10 20")) == (1.0, 1.0, 1.0)
    assert prf(score(merged, "Total Total Total 10 20")) == (1.0, 1.0, 1.0)


def test_duplicates_beyond_the_span_are_extra_content() -> None:
    merged = reference("Total 10 20", optional={"Total": 2})
    precision, recall, _ = prf(score(merged, "Total Total Total Total 10 20"))
    assert recall == 1.0
    assert precision == pytest.approx(3 / 4)


def test_optional_tokens_never_count_as_matches() -> None:
    merged = reference("Total 10 20", optional={"Total": 2})
    precision, recall, _ = prf(score(merged, "Total Total"))
    assert (precision, recall) == (1.0, pytest.approx(1 / 3))


# ---------------------------------------------------------------------------
# Policy section 2: a repeated header or footer counts once
# ---------------------------------------------------------------------------


def test_repeated_header_is_not_penalized() -> None:
    doc = reference("body text ACME Report", repeatable=("ACME Report",))
    assert prf(score(doc, "ACME Report body text")) == (1.0, 1.0, 1.0)
    assert prf(score(doc, "ACME Report body ACME Report text ACME Report")) == (1.0, 1.0, 1.0)


def test_missing_header_is_a_miss() -> None:
    doc = reference("body text ACME Report", repeatable=("ACME Report",))
    precision, recall, _ = prf(score(doc, "body text"))
    assert (precision, recall) == (1.0, 0.5)


def test_only_whole_repetitions_are_forgiven() -> None:
    doc = reference("body text ACME Report", repeatable=("ACME Report",))
    # "Report" on its own is not a repetition of the header "ACME Report".
    precision, recall, _ = prf(score(doc, "ACME Report body text Report"))
    assert recall == 1.0
    assert precision == pytest.approx(4 / 5)


def test_header_text_that_also_occurs_in_the_body_is_counted_in_the_body() -> None:
    # The body says "Draft" twice and the header says it once: three in total.
    doc = reference("Draft a Draft b Draft", repeatable=("Draft",))
    assert prf(score(doc, "Draft a Draft b Draft")) == (1.0, 1.0, 1.0)
    # Without the header occurrence there are only two.
    assert prf(score(doc, "Draft a Draft b"))[1] == pytest.approx(4 / 5)
    # Extra repetitions are still forgiven.
    assert prf(score(doc, "Draft Draft Draft a Draft b Draft")) == (1.0, 1.0, 1.0)


def test_nested_header_texts_are_not_budgeted_twice() -> None:
    doc = reference("x ACME Report Report", repeatable=("ACME Report", "Report"))
    # One surplus "ACME Report": its two tokens are absorbed, nothing more.
    result = score(doc, "x ACME Report Report ACME Report")
    assert prf(result) == (1.0, 1.0, 1.0)
    assert result.counts["absorbed"] == 2
    surplus = score(doc, "x ACME Report Report ACME Report zzz")
    assert prf(surplus)[0] == pytest.approx(4 / 5)


def test_find_occurrences_is_non_overlapping() -> None:
    assert text_f1.find_occurrences(["a", "a", "a"], ["a", "a"]) == [0]
    assert text_f1.find_occurrences(["a", "b", "a", "b"], ["a", "b"]) == [0, 2]
    assert text_f1.find_occurrences(["a"], []) == []
    assert text_f1.find_occurrences([], ["a"]) == []
    assert text_f1.find_occurrences(["a", None, "a"], ["a", "a"]) == []


# ---------------------------------------------------------------------------
# Policy section 2: footnote reference markers are optional
# ---------------------------------------------------------------------------


def test_markers_are_ignored_when_the_document_has_footnotes() -> None:
    doc = reference("body text note", has_footnotes=True)
    assert prf(score(doc, "body text note")) == (1.0, 1.0, 1.0)
    assert prf(score(doc, "body text note", markers="[ 1 ] ↩")) == (1.0, 1.0, 1.0)


def test_markers_are_not_rewarded() -> None:
    doc = reference("body text note", has_footnotes=True)
    with_markers = score(doc, "body text", markers="[ 1 ]")
    without = score(doc, "body text")
    assert prf(with_markers) == prf(without)


def test_marker_shaped_text_is_added_content_in_a_document_without_footnotes() -> None:
    doc = reference("body text", has_footnotes=False)
    precision, recall, _ = prf(score(doc, "body text", markers="1 2"))
    assert recall == 1.0
    assert precision == 0.5


def test_marker_shaped_text_the_ground_truth_contains_is_content() -> None:
    # A table of contents links page numbers exactly the way footnote markers are linked.
    for has_footnotes in (False, True):
        contents = reference("Intro 3 Method 7", has_footnotes=has_footnotes)
        assert prf(score(contents, "Intro Method", markers="3 7")) == (1.0, 1.0, 1.0)
        missing = prf(score(contents, "Intro Method"))
        assert missing[1] == 0.5


def test_running_text_is_matched_before_marker_text() -> None:
    doc = reference("page 1", has_footnotes=True)
    result = score(doc, "page 1", markers="1")
    assert prf(result) == (1.0, 1.0, 1.0)
    assert result.counts["markers_matched"] == 0
    assert result.counts["markers_ignored"] == 1


# ---------------------------------------------------------------------------
# Properties (SPEC 3.6)
# ---------------------------------------------------------------------------

_VOCABULARY = ["a", "b", "c", "d", "H1", "H2", ".", ","]
_FOREIGN = ["zz1", "zz2", "zz3"]
_token_lists = st.lists(st.sampled_from(_VOCABULARY), max_size=30)


@st.composite
def references(draw: st.DrawFn) -> TextReference:
    body = draw(st.lists(st.sampled_from(_VOCABULARY), min_size=1, max_size=30))
    repeatable = draw(
        st.lists(
            st.lists(st.sampled_from(_VOCABULARY), min_size=1, max_size=3).map(tuple),
            max_size=2,
            unique=True,
        )
    )
    tokens = body + [token for pattern in repeatable for token in pattern]
    optional = draw(st.dictionaries(st.sampled_from(body), st.integers(1, 3), max_size=3))
    return TextReference(
        tokens=tuple(tokens),
        optional=optional,
        repeatable=tuple(repeatable),
        has_footnotes=draw(st.booleans()),
    )


_marker_lists = st.lists(st.sampled_from(["1", "2", "[", "]", "a", "↩"]), max_size=6)


@given(references(), _token_lists, _marker_lists)
def test_scores_stay_in_the_unit_interval(
    ref: TextReference, output: list[str], markers: list[str]
) -> None:
    precision, recall, f1 = prf(text_f1.score_tokens(ref, output, markers))
    for value in (precision, recall, f1):
        assert 0.0 <= value <= 1.0
    assert min(precision, recall) <= f1 <= max(precision, recall)


@given(references(), _marker_lists)
def test_the_reference_itself_scores_one(ref: TextReference, markers: list[str]) -> None:
    assert prf(text_f1.score_tokens(ref, ref.tokens)) == (1.0, 1.0, 1.0)
    if ref.has_footnotes:
        assert prf(text_f1.score_tokens(ref, ref.tokens, markers)) == (1.0, 1.0, 1.0)


@given(references(), _token_lists, _marker_lists, st.data())
def test_deleting_content_never_increases_recall(
    ref: TextReference, output: list[str], markers: list[str], data: st.DataObject
) -> None:
    def thin(tokens: list[str]) -> list[str]:
        keep = data.draw(st.lists(st.booleans(), min_size=len(tokens), max_size=len(tokens)))
        return [token for token, kept in zip(tokens, keep, strict=True) if kept]

    before = prf(text_f1.score_tokens(ref, output, markers))[1]
    assert prf(text_f1.score_tokens(ref, thin(output), thin(markers)))[1] <= before


@given(references(), _token_lists, _marker_lists, st.data())
def test_adding_content_never_decreases_recall(
    ref: TextReference, output: list[str], markers: list[str], data: st.DataObject
) -> None:
    extra = data.draw(st.lists(st.sampled_from(_VOCABULARY + _FOREIGN), max_size=10))
    extra_markers = data.draw(_marker_lists)
    before = prf(text_f1.score_tokens(ref, output, markers))[1]
    assert prf(text_f1.score_tokens(ref, output + extra, markers + extra_markers))[1] >= before


@given(references(), _token_lists, _marker_lists, st.data())
def test_adding_content_the_document_lacks_never_increases_precision(
    ref: TextReference, output: list[str], markers: list[str], data: st.DataObject
) -> None:
    longer = list(output)
    for token in data.draw(st.lists(st.sampled_from(_FOREIGN), min_size=1, max_size=5)):
        longer.insert(data.draw(st.integers(0, len(longer))), token)
    more_markers = markers + data.draw(st.lists(st.sampled_from(_FOREIGN), max_size=3))
    before = prf(text_f1.score_tokens(ref, output, markers))[0]
    assert prf(text_f1.score_tokens(ref, longer, more_markers))[0] <= before


@given(references(), _token_lists, _marker_lists, st.data())
def test_recall_ignores_output_order(
    ref: TextReference, output: list[str], markers: list[str], data: st.DataObject
) -> None:
    shuffled = data.draw(st.permutations(output))
    before = prf(text_f1.score_tokens(ref, output, markers))[1]
    assert prf(text_f1.score_tokens(ref, shuffled, markers))[1] == before


# ---------------------------------------------------------------------------
# Whole pipeline: a tree against Markdown
# ---------------------------------------------------------------------------


def _score_markdown(tree: DocTree, markdown: str) -> MetricScore:
    return text_f1.score(build_text_reference(tree), project_markdown(markdown).text)


@settings(max_examples=300, deadline=None)
@given(doc_trees())
def test_a_trees_own_reference_rendering_scores_one(tree: DocTree) -> None:
    ref = build_text_reference(tree)
    assume(text_f1.applies(ref))
    markdown = render_reference_markdown(tree)
    produced = project_markdown(markdown)
    result = text_f1.score(ref, produced.text)
    assert prf(result) == (1.0, 1.0, 1.0), (markdown, ref.tokens, produced)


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
