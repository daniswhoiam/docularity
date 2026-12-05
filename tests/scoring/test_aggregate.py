"""Aggregation: per document, then per category, then overall (SPEC 3.5)."""

from __future__ import annotations

import pytest

from docularity.adapters.contract import AttemptStatus
from docularity.corpus.manifest import ManifestEntry, Provenance
from docularity.scoring.aggregate import (
    AggregationError,
    DocRef,
    EngineKey,
    aggregate,
    check_trees,
    document_refs,
    document_scores,
    expected_keys,
    pairwise_differences,
)
from docularity.scoring.bootstrap import Interval, mean_interval, paired_difference
from docularity.scoring.records import MetricScore, ScoreRecord
from docularity.versions import GENERATOR_VERSION, POLICY_VERSION

DOCS = (DocRef("a", "prose", "p"), DocRef("b", "prose", "p"), DocRef("c", "tables", "p"))
ENGINE = EngineKey("one", "default")
OTHER = EngineKey("two", "default")


def record(
    doc_id: str,
    value: float | None,
    *,
    engine: EngineKey = ENGINE,
    repetition: int = 0,
    status: AttemptStatus = "ok",
    metric: str = "m",
) -> ScoreRecord:
    return ScoreRecord(
        run_id="run",
        engine=engine.engine,
        config=engine.config,
        doc_id=doc_id,
        repetition=repetition,
        status=status,
        metrics={metric: MetricScore(value=value)},
    )


def test_expected_keys_are_engines_times_documents_times_repetitions() -> None:
    keys = expected_keys(DOCS, (ENGINE, OTHER), 2)
    assert len(keys) == 2 * 3 * 2
    assert len(set(keys)) == len(keys)
    assert keys[0] == ("one", "default", "a", 0)
    assert keys[-1] == ("two", "default", "c", 1)


def test_overall_is_the_mean_over_documents_not_over_categories() -> None:
    scores = [record("a", 1.0), record("b", 1.0), record("c", 0.0)]
    (result,) = aggregate(DOCS, (ENGINE,), 1, ("m",), scores)
    assert result.overall.metrics["m"].mean == pytest.approx(2 / 3)  # not (1.0 + 0.0) / 2
    assert result.by_category["prose"].metrics["m"].mean == 1.0
    assert result.by_category["tables"].metrics["m"].mean == 0.0
    assert result.overall.n_docs == 3
    assert result.by_category["prose"].n_docs == 2


def test_failed_attempts_score_zero_and_stay_in_the_mean() -> None:
    scores = [
        record("a", 1.0),
        record("b", 0.0, status="timeout"),
        record("c", 0.0, status="error"),
    ]
    (result,) = aggregate(DOCS, (ENGINE,), 1, ("m",), scores)
    assert result.overall.metrics["m"].mean == pytest.approx(1 / 3)
    assert result.overall.metrics["m"].n_docs == 3
    assert (result.overall.n_attempts, result.overall.n_failed) == (3, 2)
    assert result.overall.failure_rate == pytest.approx(2 / 3)
    assert result.overall.status_counts == {
        "ok": 1, "error": 1, "unsupported": 0, "timeout": 1, "malformed": 0, "unscorable": 0,
    }  # fmt: skip


def test_repetitions_are_averaged_within_a_document_first() -> None:
    scores = [
        record("a", 1.0, repetition=0),
        record("a", 0.0, repetition=1, status="malformed"),
        record("b", 0.5, repetition=0),
        record("b", 0.5, repetition=1),
        record("c", 0.25, repetition=0),
        record("c", 0.75, repetition=1),
    ]
    per_doc = document_scores(DOCS, (ENGINE,), 2, ("m",), scores)[ENGINE]
    assert per_doc == {"a": {"m": (0.5,)}, "b": {"m": (0.5,)}, "c": {"m": (0.5,)}}
    (result,) = aggregate(DOCS, (ENGINE,), 2, ("m",), scores)
    assert result.overall.metrics["m"].mean == 0.5
    assert (result.overall.n_attempts, result.overall.n_failed) == (6, 1)
    assert result.overall.failure_rate == pytest.approx(1 / 6)


def test_documents_a_metric_does_not_apply_to_leave_its_mean_only() -> None:
    scores = [record("a", 1.0), record("b", None), record("c", 0.0, status="error")]
    (result,) = aggregate(DOCS, (ENGINE,), 1, ("m",), scores)
    metric = result.overall.metrics["m"]
    assert (metric.mean, metric.n_docs) == (0.5, 2)
    # The attempt on "b" still counts as an attempt.
    assert (result.overall.n_docs, result.overall.n_attempts) == (3, 3)


def test_a_metric_that_applies_nowhere_has_no_mean() -> None:
    scores = [record("a", None), record("b", None), record("c", None)]
    (result,) = aggregate(DOCS, (ENGINE,), 1, ("m",), scores)
    assert result.overall.metrics["m"].mean is None
    assert result.overall.metrics["m"].n_docs == 0


def test_engines_are_reported_in_the_given_order() -> None:
    scores = [record(doc.doc_id, 0.1, engine=engine) for engine in (ENGINE, OTHER) for doc in DOCS]
    results = aggregate(DOCS, (OTHER, ENGINE), 1, ("m",), scores)
    assert [result.engine for result in results] == ["two", "one"]


@pytest.mark.parametrize(
    ("scores", "message"),
    [
        ([record("a", 1.0), record("b", 1.0)], "have no score record"),
        ([record("a", 1.0), record("a", 1.0), record("b", 1.0), record("c", 1.0)], "duplicate"),
        (
            [record("a", 1.0), record("b", 1.0), record("c", 1.0), record("zzz", 1.0)],
            "match no expected attempt",
        ),
        (
            [record("a", 1.0), record("b", 1.0), record("c", 1.0, metric="other")],
            "has metrics",
        ),
    ],
)
def test_incomplete_or_inconsistent_records_are_refused(
    scores: list[ScoreRecord], message: str
) -> None:
    with pytest.raises(AggregationError, match=message):
        aggregate(DOCS, (ENGINE,), 1, ("m",), scores)


def test_records_that_disagree_on_applicability_are_refused() -> None:
    scores = [
        record("a", 1.0),
        record("b", 1.0),
        record("c", 1.0),
        record("a", None, engine=OTHER),
        record("b", 1.0, engine=OTHER),
        record("c", 1.0, engine=OTHER),
    ]
    with pytest.raises(AggregationError, match="disagree on whether m applies to a"):
        aggregate(DOCS, (ENGINE, OTHER), 1, ("m",), scores)


def test_an_empty_corpus_is_refused() -> None:
    with pytest.raises(AggregationError):
        aggregate((), (ENGINE,), 1, ("m",), [])


def test_a_failed_attempt_cannot_carry_a_score() -> None:
    with pytest.raises(ValueError, match="other than the worst value"):
        record("a", 0.5, status="error")


# ---------------------------------------------------------------------------
# Confidence intervals and pairwise differences (SPEC 3.5)
# ---------------------------------------------------------------------------

FOUR = tuple(DocRef(name, "prose", "p") for name in "abcd")


def test_every_mean_comes_with_the_bootstrap_interval_of_its_document_scores() -> None:
    values = {"a": 0.0, "b": 0.25, "c": 0.5, "d": 1.0}
    scores = [record(doc, value) for doc, value in values.items()]
    (result,) = aggregate(FOUR, (ENGINE,), 1, ("m",), scores)
    shown = result.overall.metrics["m"]
    assert shown.mean == 0.4375
    assert shown.interval == mean_interval(list(values.values()))
    assert shown.interval is not None
    assert shown.interval.low <= 0.4375 <= shown.interval.high
    assert result.by_category["prose"].metrics["m"].interval == shown.interval


def test_the_interval_of_a_category_uses_only_its_documents() -> None:
    scores = [record("a", 1.0), record("b", 0.0), record("c", 0.5)]
    (result,) = aggregate(DOCS, (ENGINE,), 1, ("m",), scores)
    assert result.by_category["prose"].metrics["m"].interval == mean_interval([1.0, 0.0])
    assert result.by_category["tables"].metrics["m"].interval == mean_interval([0.5])
    assert result.overall.metrics["m"].interval == mean_interval([1.0, 0.0, 0.5])


def test_identical_document_scores_give_an_interval_of_no_width() -> None:
    scores = [record(doc.doc_id, 0.75) for doc in FOUR]
    (result,) = aggregate(FOUR, (ENGINE,), 1, ("m",), scores)
    interval = result.overall.metrics["m"].interval
    assert interval is not None
    assert (interval.low, interval.high) == (0.75, 0.75)


def test_a_metric_that_applies_to_no_document_has_no_interval() -> None:
    scores = [record(doc.doc_id, None) for doc in FOUR]
    (result,) = aggregate(FOUR, (ENGINE,), 1, ("m",), scores)
    assert result.overall.metrics["m"].mean is None
    assert result.overall.metrics["m"].interval is None


def test_the_interval_is_taken_over_documents_not_over_repetitions() -> None:
    """Two repetitions are averaged first: the interval sees one score per document."""
    scores = [
        record("a", 1.0, repetition=0),
        record("a", 0.0, repetition=1, status="timeout"),
        record("b", 1.0, repetition=0),
        record("b", 1.0, repetition=1),
        record("c", 0.0, repetition=0, status="error"),
        record("c", 0.0, repetition=1, status="error"),
    ]
    (result,) = aggregate(DOCS, (ENGINE,), 2, ("m",), scores)
    assert result.overall.metrics["m"].interval == mean_interval([0.5, 1.0, 0.0])


def test_pairwise_differences_list_every_pair_once_in_run_spec_order() -> None:
    third = EngineKey("three", "tuned")
    engines = (OTHER, ENGINE, third)
    scores = [record(doc.doc_id, 0.5, engine=engine) for engine in engines for doc in FOUR]
    pairs = pairwise_differences(FOUR, engines, 1, ("m",), scores)
    assert [(p.engine, p.config, p.other_engine, p.other_config) for p in pairs] == [
        ("two", "default", "one", "default"),
        ("two", "default", "three", "tuned"),
        ("one", "default", "three", "tuned"),
    ]
    assert pairwise_differences(FOUR, (ENGINE,), 1, ("m",), scores[4:8]) == ()


def test_a_pairwise_difference_is_first_minus_second_on_the_same_documents() -> None:
    ours = {"a": 1.0, "b": 0.5, "c": 0.5, "d": 0.0}
    theirs = {"a": 0.5, "b": 0.5, "c": 0.0, "d": 0.25}
    scores = [record(doc, value) for doc, value in ours.items()]
    scores += [record(doc, value, engine=OTHER) for doc, value in theirs.items()]
    (pair,) = pairwise_differences(FOUR, (ENGINE, OTHER), 1, ("m",), scores)
    shown = pair.metrics["m"]
    assert shown.n_docs == 4
    assert shown.difference == paired_difference(list(ours.values()), list(theirs.values()))
    assert shown.difference is not None
    assert shown.difference.mean == 0.1875

    (reverse,) = pairwise_differences(FOUR, (OTHER, ENGINE), 1, ("m",), scores)
    mirrored = reverse.metrics["m"].difference
    assert mirrored is not None
    assert mirrored.mean == -0.1875
    assert (mirrored.interval.low, mirrored.interval.high) == (
        -shown.difference.interval.high,
        -shown.difference.interval.low,
    )


def test_a_pair_is_compared_only_on_documents_the_metric_applies_to() -> None:
    scores = [
        record("a", 1.0),
        record("b", None),
        record("c", 0.0),
        record("a", 0.5, engine=OTHER),
        record("b", None, engine=OTHER),
        record("c", 0.5, engine=OTHER),
    ]
    (pair,) = pairwise_differences(DOCS, (ENGINE, OTHER), 1, ("m",), scores)
    assert pair.metrics["m"].n_docs == 2
    assert pair.metrics["m"].difference == paired_difference([1.0, 0.0], [0.5, 0.5])


def test_a_pair_on_a_metric_that_applies_nowhere_has_no_difference() -> None:
    scores = [record(doc.doc_id, None, engine=engine) for engine in (ENGINE, OTHER) for doc in FOUR]
    (pair,) = pairwise_differences(FOUR, (ENGINE, OTHER), 1, ("m",), scores)
    assert pair.metrics["m"].n_docs == 0
    assert pair.metrics["m"].difference is None


def test_two_engines_with_the_same_scores_differ_by_exactly_nothing() -> None:
    values = [0.25, 1.0, 0.0, 0.75]
    scores = [
        record(doc.doc_id, value, engine=engine)
        for engine in (ENGINE, OTHER)
        for doc, value in zip(FOUR, values, strict=True)
    ]
    (pair,) = pairwise_differences(FOUR, (ENGINE, OTHER), 1, ("m",), scores)
    difference = pair.metrics["m"].difference
    assert difference is not None
    assert (difference.mean, difference.interval.low, difference.interval.high) == (0.0, 0.0, 0.0)


def test_pairwise_differences_refuse_incomplete_records() -> None:
    scores = [record(doc.doc_id, 1.0) for doc in FOUR]
    with pytest.raises(AggregationError):
        pairwise_differences(FOUR, (ENGINE, OTHER), 1, ("m",), scores)
    with pytest.raises(AggregationError):
        pairwise_differences((), (ENGINE,), 1, ("m",), [])


# ---------------------------------------------------------------------------
# Trees and producers (decision D4; S1 remainder spec, WP5)
# ---------------------------------------------------------------------------

#: Five trees, each rendered by two producers, as the generator lists them: tree by tree.
PAIRED = tuple(
    DocRef(f"prose-{tree:03d}-{producer}", "prose", producer, f"prose-{tree:03d}")
    for tree in range(5)
    for producer in ("x", "y")
)
#: Scores whose renderings of one tree are alike, so that drawing trees matters.
OURS = (1.0, 0.75, 0.25, 0.0, 0.5, 0.5, 1.0, 1.0, 0.0, 0.25)
THEIRS = (0.5, 0.25, 0.25, 0.25, 0.75, 0.5, 0.25, 0.5, 0.25, 0.0)


def paired_scores(values: tuple[float, ...], engine: EngineKey = ENGINE) -> list[ScoreRecord]:
    return [
        record(doc.doc_id, value, engine=engine) for doc, value in zip(PAIRED, values, strict=True)
    ]


def test_a_document_without_a_tree_name_is_a_tree_of_its_own() -> None:
    assert DocRef("a", "prose", "p").tree_key == "a"
    assert PAIRED[1].tree_key == "prose-000"


def test_the_interval_resamples_trees_and_carries_both_renderings() -> None:
    """D4: means are unchanged; the interval is the bootstrap over the five trees."""
    (result,) = aggregate(PAIRED, (ENGINE,), 1, ("m",), paired_scores(OURS))
    overall = result.overall.metrics["m"]
    assert overall.mean == pytest.approx(0.525)
    assert overall.interval == mean_interval(OURS, [doc.tree_key for doc in PAIRED])
    assert overall.interval == Interval(low=0.2, high=0.85)
    # Documents as the unit: narrower, because both renderings of a tree count as evidence.
    assert mean_interval(OURS) == Interval(low=0.3, high=0.775)


def test_the_producer_breakdown_groups_documents_by_producer() -> None:
    (result,) = aggregate(PAIRED, (ENGINE,), 1, ("m",), paired_scores(OURS))
    assert sorted(result.by_producer) == ["x", "y"]
    x, y = result.by_producer["x"], result.by_producer["y"]
    assert (x.n_docs, y.n_docs) == (5, 5)
    assert x.metrics["m"].mean == pytest.approx(0.55)
    assert y.metrics["m"].mean == pytest.approx(0.5)
    # One rendering per tree in a producer's group: there, trees and documents are the same.
    assert x.metrics["m"].interval == mean_interval(OURS[::2])
    assert sorted(result.by_category) == ["prose"]


def test_a_pairwise_difference_resamples_the_same_trees_for_both_engines() -> None:
    scores = paired_scores(OURS) + paired_scores(THEIRS, OTHER)
    (pair,) = pairwise_differences(PAIRED, (ENGINE, OTHER), 1, ("m",), scores)
    trees = [doc.tree_key for doc in PAIRED]
    assert pair.metrics["m"].difference == paired_difference(OURS, THEIRS, trees)
    assert pair.metrics["m"].difference != paired_difference(OURS, THEIRS)


def entry(doc_id: str, producer: str, gt_sha256: str) -> ManifestEntry:
    return ManifestEntry(
        id=doc_id,
        path=f"documents/{doc_id}.docx",
        sha256="0" * 64,
        format="docx",
        license="MIT",
        category="prose",
        tags=(),
        gt_path=f"ground-truth/{doc_id}.json",
        gt_sha256=gt_sha256,
        provenance=Provenance(
            producer=producer,
            producer_version="1",
            generator_version=GENERATOR_VERSION,
            seed=1,
            policy_version=POLICY_VERSION,
        ),
    )


def test_document_refs_name_the_generators_trees_and_producers() -> None:
    entries = [
        entry("prose-000-python-docx", "python-docx", "a" * 64),
        entry("prose-000-libreoffice", "libreoffice", "a" * 64),
        entry("hand-made", "python-docx", "b" * 64),
    ]
    assert document_refs(entries) == (
        DocRef("prose-000-python-docx", "prose", "python-docx", "prose-000"),
        DocRef("prose-000-libreoffice", "prose", "libreoffice", "prose-000"),
        DocRef("hand-made", "prose", "python-docx", None),
    )
    check_trees(entries)


def test_two_renderings_of_one_tree_with_different_ground_truths_are_refused() -> None:
    """The renderings of a tree are paired by its name and confirmed by equal ground truth."""
    entries = [
        entry("prose-000-python-docx", "python-docx", "a" * 64),
        entry("prose-000-libreoffice", "libreoffice", "c" * 64),
    ]
    with pytest.raises(
        AggregationError,
        match=(
            "documents prose-000-python-docx and prose-000-libreoffice are renderings of tree "
            "prose-000, but their ground truths differ"
        ),
    ):
        check_trees(entries)


# ---------------------------------------------------------------------------
# A metric scored per table (ADR 0022, decision B1; S15-Q6)
# ---------------------------------------------------------------------------


def table_record(
    doc_id: str,
    tables: tuple[float, ...] | None,
    *,
    engine: EngineKey = ENGINE,
    repetition: int = 0,
    status: AttemptStatus = "ok",
) -> ScoreRecord:
    """A record of the metric "t", which holds one value per reference table."""
    score = (
        MetricScore(value=None)
        if tables is None
        else MetricScore(value=sum_of(tables) / len(tables), per_table=tables)
    )
    return ScoreRecord(
        run_id="run",
        engine=engine.engine,
        config=engine.config,
        doc_id=doc_id,
        repetition=repetition,
        status=status,
        metrics={"t": score},
    )


def sum_of(values: tuple[float, ...]) -> float:
    import math

    return math.fsum(values)


def test_a_metric_scored_per_table_is_averaged_over_tables_not_documents() -> None:
    """Document a has three tables, c has one, b none: the mean is over the four tables."""
    scores = [
        table_record("a", (1.0, 1.0, 0.0)),
        table_record("b", None),
        table_record("c", (0.0,)),
    ]
    (result,) = aggregate(DOCS, (ENGINE,), 1, ("t",), scores)
    overall = result.overall.metrics["t"]
    assert overall.mean == 0.5  # not (2/3 + 0) / 2, the mean over documents
    assert (overall.n_docs, overall.n_samples) == (2, 4)
    prose = result.by_category["prose"].metrics["t"]
    assert (prose.mean, prose.n_docs, prose.n_samples) == (pytest.approx(2 / 3), 1, 3)
    tables = result.by_category["tables"].metrics["t"]
    assert (tables.mean, tables.n_docs, tables.n_samples) == (0.0, 1, 1)


def test_a_metric_with_one_value_per_document_counts_its_documents_as_samples() -> None:
    scores = [record("a", 1.0), record("b", None), record("c", 0.0)]
    (result,) = aggregate(DOCS, (ENGINE,), 1, ("m",), scores)
    overall = result.overall.metrics["m"]
    assert (overall.mean, overall.n_docs, overall.n_samples) == (0.5, 2, 2)


def test_a_tables_repetitions_are_averaged_before_the_tables_are() -> None:
    scores = [
        table_record("a", (1.0, 0.0), repetition=0),
        table_record("a", (0.0, 0.0), repetition=1, status="error"),
        table_record("b", None, repetition=0),
        table_record("b", None, repetition=1),
        table_record("c", (0.5,), repetition=0),
        table_record("c", (1.0,), repetition=1),
    ]
    per_engine = document_scores(DOCS, (ENGINE,), 2, ("t",), scores)
    assert per_engine[ENGINE]["a"]["t"] == (0.5, 0.0)
    assert per_engine[ENGINE]["b"]["t"] is None
    assert per_engine[ENGINE]["c"]["t"] == (0.75,)
    (result,) = aggregate(DOCS, (ENGINE,), 2, ("t",), scores)
    assert result.overall.metrics["t"].mean == pytest.approx(1.25 / 3)
    assert result.overall.metrics["t"].n_samples == 3


def test_the_interval_of_a_per_table_mean_draws_a_tree_with_all_its_tables() -> None:
    docs = (
        DocRef("a", "prose", "p", "tree-1"),
        DocRef("b", "prose", "q", "tree-1"),
        DocRef("c", "tables", "p", "tree-2"),
    )
    scores = [
        table_record("a", (1.0, 0.0)),
        table_record("b", (1.0, 0.5)),
        table_record("c", (0.25,)),
    ]
    (result,) = aggregate(docs, (ENGINE,), 1, ("t",), scores)
    values = [1.0, 0.0, 1.0, 0.5, 0.25]
    trees = ["tree-1", "tree-1", "tree-1", "tree-1", "tree-2"]
    assert result.overall.metrics["t"].interval == mean_interval(values, trees)


def test_records_that_disagree_on_the_number_of_tables_are_refused() -> None:
    """The number of tables is the ground truth's: no engine can hold fewer or more."""
    scores = [
        *(table_record(doc, (1.0, 1.0)) for doc in ("a", "b", "c")),
        table_record("a", (1.0,), engine=OTHER),
        *(table_record(doc, (1.0, 1.0), engine=OTHER) for doc in ("b", "c")),
    ]
    with pytest.raises(AggregationError, match="how many tables t has in a"):
        aggregate(DOCS, (ENGINE, OTHER), 1, ("t",), scores)


def test_a_record_with_one_value_where_others_hold_tables_is_refused() -> None:
    scores = [
        table_record("a", (1.0, 1.0)),
        table_record("b", (1.0,)),
        table_record("c", (1.0,)),
        ScoreRecord(
            run_id="run", engine="two", config="default", doc_id="a", repetition=0, status="ok",
            metrics={"t": MetricScore(value=1.0)},
        ),
        *(table_record(doc, (1.0,), engine=OTHER) for doc in ("b", "c")),
    ]  # fmt: skip
    with pytest.raises(AggregationError, match="how many tables"):
        aggregate(DOCS, (ENGINE, OTHER), 1, ("t",), scores)


def test_a_pairwise_difference_of_a_per_table_metric_is_taken_over_tables() -> None:
    ours = [table_record("a", (1.0, 1.0, 0.0)), table_record("b", None), table_record("c", (1.0,))]
    theirs = [
        table_record("a", (0.0, 1.0, 0.0), engine=OTHER),
        table_record("b", None, engine=OTHER),
        table_record("c", (0.0,), engine=OTHER),
    ]
    (pair,) = pairwise_differences(DOCS, (ENGINE, OTHER), 1, ("t",), [*ours, *theirs])
    compared = pair.metrics["t"]
    assert (compared.n_docs, compared.n_samples) == (2, 4)
    assert compared.difference == paired_difference(
        [1.0, 1.0, 0.0, 1.0], [0.0, 1.0, 0.0, 0.0], ["a", "a", "a", "c"]
    )
    assert compared.difference is not None
    assert compared.difference.mean == 0.5
