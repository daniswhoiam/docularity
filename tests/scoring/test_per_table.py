"""The field-standard table metrics are scored per reference table (ADR 0022 B1; S15-Q6).

A score record of ``teds``, ``teds_s``, ``grits_con`` or ``grits_top`` holds one value per
reference table, and the document's value is their mean. A failed or unscorable attempt gets
the worst value for every table, so that the number of tables a mean is taken over never
depends on what an engine produced. An output table without a partner is counted and not
charged.
"""

from __future__ import annotations

import math

import pytest
from pydantic import ValidationError

from docularity.scoring.candidate import project_markdown
from docularity.scoring.records import MetricScore, ScoreRecord, failed_metric_score
from docularity.scoring.reference import build_reference
from docularity.scoring.reference_markdown import render_reference_markdown
from docularity.scoring.registry import SCORERS, Family, score_failure, score_output
from support.tables import document, paragraph, pipe_table, table

FIELD_TABLE_METRICS = ("teds", "teds_s", "grits_con", "grits_top")
FIELD_METRICS = ("ned", *FIELD_TABLE_METRICS)
SLICE_ONE = (
    "text_f1",
    "region_recall",
    "footnote_recall",
    "heading_f1",
    "table_cell_f1",
    "teds_policy",
)

TWO_TABLES = document(
    *(
        paragraph("Bestand"),
        table(["Ort", "Menge"], ["Ulm", "12"]),
        paragraph("Preise"),
        table(["Ware", "Preis"], ["Brot", "3"], ["Salz", "1"]),
    )
)
NO_TABLE = document(paragraph("Bestand"))


# ---------------------------------------------------------------------------
# The registry
# ---------------------------------------------------------------------------


def test_the_registry_holds_the_two_families() -> None:
    assert tuple(SCORERS) == (*SLICE_ONE, *FIELD_METRICS)
    for name in SLICE_ONE:
        assert SCORERS[name].family is Family.DOCULARITY, name
        assert not SCORERS[name].per_table, name
    for name in FIELD_METRICS:
        assert SCORERS[name].family is Family.FIELD_STANDARD, name
    assert not SCORERS["ned"].per_table
    for name in FIELD_TABLE_METRICS:
        assert SCORERS[name].per_table, name


def test_ned_is_a_distance_and_the_table_metrics_are_similarities() -> None:
    assert SCORERS["ned"].lower_is_better
    assert (SCORERS["ned"].best, SCORERS["ned"].worst) == (0.0, 1.0)
    for name in FIELD_TABLE_METRICS:
        assert (SCORERS[name].best, SCORERS[name].worst) == (1.0, 0.0), name


# ---------------------------------------------------------------------------
# One value per reference table
# ---------------------------------------------------------------------------


def test_a_faithful_output_scores_the_best_value_for_every_table() -> None:
    reference = build_reference(TWO_TABLES)
    scores = score_output(
        FIELD_METRICS, reference, project_markdown(render_reference_markdown(TWO_TABLES))
    )
    assert scores["ned"].value == 0.0
    assert scores["ned"].per_table is None
    for name in FIELD_TABLE_METRICS:
        assert scores[name].per_table == (1.0, 1.0), name
        assert scores[name].value == 1.0, name
        assert scores[name].counts == {"reference_tables": 2, "unpaired_output_tables": 0}, name


def test_a_table_without_a_partner_scores_zero_and_stays_in_the_mean() -> None:
    """S15-Q6 (a): the second table is missing; the document's value is the mean over both."""
    reference = build_reference(TWO_TABLES)
    output = "Bestand\n\n" + pipe_table(["Ort", "Menge"], ["Ulm", "12"]) + "\nPreise\n"
    scores = score_output(FIELD_TABLE_METRICS, reference, project_markdown(output))
    for name in FIELD_TABLE_METRICS:
        assert scores[name].per_table == (1.0, 0.0), name
        assert scores[name].value == 0.5, name
        assert scores[name].counts["unpaired_output_tables"] == 0, name


def test_an_output_table_without_a_partner_is_counted_and_not_charged() -> None:
    reference = build_reference(TWO_TABLES)
    foreign = "\n" + pipe_table(["zzqx", "qqzx"], ["xqzz", "zxqq"])
    output = render_reference_markdown(TWO_TABLES) + foreign
    scores = score_output(FIELD_TABLE_METRICS, reference, project_markdown(output))
    for name in FIELD_TABLE_METRICS:
        assert scores[name].per_table == (1.0, 1.0), name
        assert scores[name].counts == {"reference_tables": 2, "unpaired_output_tables": 1}, name


def test_the_table_metrics_do_not_apply_without_a_table() -> None:
    reference = build_reference(NO_TABLE)
    scores = score_output(FIELD_TABLE_METRICS, reference, project_markdown("| a |\n|---|\n| b |\n"))
    for name in FIELD_TABLE_METRICS:
        assert scores[name] == MetricScore(value=None), name


# ---------------------------------------------------------------------------
# A failed attempt
# ---------------------------------------------------------------------------


def test_a_failed_attempt_scores_the_worst_value_for_every_table() -> None:
    failed = score_failure(FIELD_METRICS, build_reference(TWO_TABLES))
    assert failed["ned"] == MetricScore(value=1.0)
    for name in FIELD_TABLE_METRICS:
        assert failed[name] == MetricScore(value=0.0, per_table=(0.0, 0.0)), name
    absent = score_failure(FIELD_METRICS, build_reference(NO_TABLE))
    for name in FIELD_TABLE_METRICS:
        assert absent[name] == MetricScore(value=None), name


def test_the_score_of_a_failure_is_built_from_the_number_of_tables() -> None:
    assert failed_metric_score(True, 0.0, tables=3) == MetricScore(
        value=0.0, per_table=(0.0, 0.0, 0.0)
    )
    assert failed_metric_score(False, 0.0, tables=3) == MetricScore(value=None)
    assert failed_metric_score(True, 1.0) == MetricScore(value=1.0)
    with pytest.raises(ValueError, match="at least one table"):
        failed_metric_score(True, 0.0, tables=0)


# ---------------------------------------------------------------------------
# The record
# ---------------------------------------------------------------------------


def test_a_records_value_is_the_mean_of_its_tables() -> None:
    values = (0.1, 0.7, 0.7)
    mean = math.fsum(values) / 3
    assert MetricScore(value=mean, per_table=values).per_table == values
    with pytest.raises(ValidationError, match="mean of its tables"):
        MetricScore(value=0.7, per_table=values)
    with pytest.raises(ValidationError, match="mean of its tables"):
        MetricScore(value=math.nextafter(mean, 1.0), per_table=values)


def test_a_record_cannot_hold_tables_without_a_value_or_no_table_at_all() -> None:
    with pytest.raises(ValidationError, match="does not apply"):
        MetricScore(value=None, per_table=(1.0,))
    with pytest.raises(ValidationError, match="at least one table"):
        MetricScore(value=0.0, per_table=())
    with pytest.raises(ValidationError):
        MetricScore(value=0.5, per_table=(1.5, -0.5))


def _record(status: str, score: MetricScore, metric: str = "teds") -> ScoreRecord:
    return ScoreRecord.model_validate(
        {
            "run_id": "r",
            "engine": "e",
            "config": "default",
            "doc_id": "d-000",
            "repetition": 0,
            "status": status,
            "metrics": {metric: score.model_dump()},
        }
    )


def test_a_failed_attempt_cannot_hold_a_table_above_the_worst_value() -> None:
    _record("error", MetricScore(value=0.0, per_table=(0.0, 0.0)))
    with pytest.raises(ValidationError, match="worst value"):
        _record("error", MetricScore(value=0.5, per_table=(1.0, 0.0)))


def test_a_metric_scored_per_table_cannot_be_recorded_without_its_tables() -> None:
    """A value alone would hide how many tables the mean was taken over."""
    with pytest.raises(ValidationError, match="per table"):
        _record("ok", MetricScore(value=1.0))
    with pytest.raises(ValidationError, match="per table"):
        _record("error", MetricScore(value=0.0))
    with pytest.raises(ValidationError, match="per table"):
        _record("ok", MetricScore(value=1.0, per_table=(1.0,)), metric="text_f1")
    _record("ok", MetricScore(value=None))
