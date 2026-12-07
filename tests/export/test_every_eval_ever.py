"""Every Eval Ever export: validity, the mapping, and determinism (spec WP7, D10).

The records are validated here against the vendored schema files directly, with
a validator built in this module: the exporter's own validation is not what
these tests trust. The mapping is checked against the run's own logs: every
attempt appears, once for every metric that applies to its document, failures
included and scored the metric's worst value (question S15-Q4), and the counts
match ``attempts.jsonl``. Each metric's direction is read from the scorer
registry, never from its name.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from dataclasses import replace
from pathlib import Path
from typing import Any, get_args

import pytest
from jsonschema import Draft7Validator
from pydantic import ValidationError
from typer.testing import CliRunner

from docularity.adapters.contract import OK_STATUS
from docularity.canonical import sha256_bytes, sha256_text
from docularity.cli import EXIT_CANNOT_RUN, EXIT_NOT_OK, app
from docularity.corpus.generator import generate_corpus
from docularity.export import eee
from docularity.export.eee import (
    EVALUATION_NAME,
    ExportError,
    InvalidExportError,
    build_export,
    check_export,
    error_of_status,
    export_run,
)
from docularity.export.eee_schema import (
    AGGREGATE_SCHEMA,
    EEE_SCHEMA_VERSION,
    INSTANCE_SCHEMA,
    eee_schema_dir,
    load_schemas,
)
from docularity.report.build import load_scores
from docularity.runner.attempts import AttemptKey, AttemptRecord, read_attempts
from docularity.runner.context import load_run
from docularity.scoring.oracle import ORACLE, ORACLE_ENGINE_NAME, read_oracle
from docularity.scoring.records import MetricScore, ScoreRecord, read_scores
from docularity.scoring.registry import SCORERS
from support.directions import DISTANCE, register
from support.factories import RunEnv, write_adapter, write_run_spec
from support.fake_runtime import FakeRuntime
from support.generated_run import (
    ENGINES,
    PRODUCERS,
    SEED,
    copy_run,
    faithful_and_failing,
    finish,
    make_generated_run,
    reference_outputs,
)
from support.pipeline import (
    ALL_METRICS,
    WITH_BASELINES,
    ScoredRun,
    baseline_behavior,
    make_scored_run,
    read_jsonl,
)

type Json = dict[str, Any]

CHECKOUT = Path(__file__).resolve().parents[2]
SCHEMA_DIR = eee_schema_dir(CHECKOUT)

#: Two configs of one adapter, and an engine that fails in every way the harness knows.
MIXED_ENGINES = ("steady", ("steady", "other"), "shaky")

runner = CliRunner()


# ---------------------------------------------------------------------------
# Runs and their exports
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def mixed_run(tmp_path_factory: pytest.TempPathFactory) -> ScoredRun:
    """Every attempt status, two repetitions, two configs of one adapter, all metrics.

    Its documents hold no tables, so the table metrics apply to none of them.
    """
    return make_scored_run(
        tmp_path_factory.mktemp("mixed"),
        engines=MIXED_ENGINES,
        repetitions=2,
        metrics=ALL_METRICS,
    )


@pytest.fixture(scope="module")
def generated_run(tmp_path_factory: pytest.TempPathFactory) -> ScoredRun:
    """A generated corpus of prose only: the table metric applies to no document."""
    return make_generated_run(
        tmp_path_factory.mktemp("generated"), metrics=("text_f1", "table_cell_f1")
    )


@pytest.fixture(scope="module")
def tables_run(tmp_path_factory: pytest.TempPathFactory) -> ScoredRun:
    """A generated corpus of prose and tables: every metric applies to some documents only."""
    root = tmp_path_factory.mktemp("tables")
    corpus = generate_corpus(
        root / "corpus",
        seed=SEED,
        size=4,
        categories=("prose", "tables-simple"),
        producers=PRODUCERS,
    )
    for engine in ENGINES:
        write_adapter(root / "adapters", engine)
    env = RunEnv(
        root=root,
        corpus=corpus,
        adapters_dir=root / "adapters",
        spec_path=write_run_spec(root / "run.yaml", corpus, ENGINES, metrics=ALL_METRICS),
        runs_root=root / "runs",
        engines=ENGINES,
    )
    acting = faithful_and_failing(reference_outputs(corpus))
    outcome = env.execute(FakeRuntime(acting))
    assert outcome.complete
    return finish(env, outcome.run_dir, acting)


@pytest.fixture(scope="module")
def baseline_run(tmp_path_factory: pytest.TempPathFactory) -> ScoredRun:
    return make_scored_run(
        tmp_path_factory.mktemp("baselines"),
        engines=WITH_BASELINES,
        behavior=baseline_behavior,
        metrics=ALL_METRICS,
    )


@pytest.fixture(scope="module", params=["mixed", "generated", "tables", "baseline"])
def any_run(request: pytest.FixtureRequest) -> ScoredRun:
    run: ScoredRun = request.getfixturevalue(f"{request.param}_run")
    return run


def tree_of(directory: Path) -> dict[str, bytes]:
    """Every file under ``directory`` by POSIX path relative to it."""
    return {
        path.relative_to(directory).as_posix(): path.read_bytes()
        for path in sorted(directory.rglob("*"))
        if path.is_file()
    }


def export_tree(run: ScoredRun, out: Path) -> dict[str, bytes]:
    export_run(run.run_dir, out=out, schema_dir=SCHEMA_DIR)
    return tree_of(out)


@pytest.fixture(scope="module")
def exported(
    any_run: ScoredRun, tmp_path_factory: pytest.TempPathFactory
) -> tuple[ScoredRun, dict[str, bytes]]:
    return any_run, export_tree(any_run, tmp_path_factory.mktemp("export"))


def aggregates_of(files: dict[str, bytes]) -> dict[str, Json]:
    return {path: json.loads(data) for path, data in files.items() if path.endswith(".json")}


def samples_of(files: dict[str, bytes], aggregate_path: str) -> list[Json]:
    data = files[aggregate_path.removesuffix(".json") + "_samples.jsonl"]
    return [json.loads(line) for line in data.decode("utf-8").splitlines()]


def all_rows(files: dict[str, bytes]) -> list[Json]:
    return [row for path in aggregates_of(files) for row in samples_of(files, path)]


def row_key(row: Json) -> tuple[str, str, str, int, str]:
    meta = row["metadata"]
    return (
        meta["adapter"],
        meta["config"],
        row["sample_id"],
        int(meta["repetition"]),
        row["evaluation_result_id"],
    )


def attempt_key(row: Json) -> AttemptKey:
    return AttemptKey(*row_key(row)[:4])


# ---------------------------------------------------------------------------
# Validation against the pinned schema
# ---------------------------------------------------------------------------


def test_exported_records_validate_against_the_pinned_schema(
    exported: tuple[ScoredRun, dict[str, bytes]],
) -> None:
    _, files = exported
    aggregate_schema = Draft7Validator(json.loads((SCHEMA_DIR / AGGREGATE_SCHEMA).read_bytes()))
    instance_schema = Draft7Validator(json.loads((SCHEMA_DIR / INSTANCE_SCHEMA).read_bytes()))
    aggregates = aggregates_of(files)
    assert aggregates
    for path, record in aggregates.items():
        errors = aggregate_schema.iter_errors(record)  # pyright: ignore[reportUnknownMemberType]
        assert [error.message for error in errors] == [], path
        assert record["schema_version"] == EEE_SCHEMA_VERSION
        rows = samples_of(files, path)
        assert rows
        for number, row in enumerate(rows, start=1):
            errors = instance_schema.iter_errors(row)  # pyright: ignore[reportUnknownMemberType]
            assert [error.message[:200] for error in errors] == [], f"{path}:{number}"
            assert row["schema_version"] == EEE_SCHEMA_VERSION


def test_files_are_laid_out_as_the_datastore_expects(
    exported: tuple[ScoredRun, dict[str, bytes]],
) -> None:
    _, files = exported
    uuid4 = r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}"
    for path in files:
        assert path.startswith(f"data/{EVALUATION_NAME}/"), path
        parts = path.split("/")
        assert len(parts) == 5, path
        name = parts[-1]
        assert re.fullmatch(uuid4 + r"(\.json|_samples\.jsonl)", name), path
    for path, record in aggregates_of(files).items():
        developer, model = path.split("/")[2:4]
        assert record["model_info"]["id"] == f"{developer}/{model}"
        assert path.removesuffix(".json") + "_samples.jsonl" in files
    assert len(files) == 2 * len(aggregates_of(files))


def test_aggregate_and_samples_point_at_each_other(
    exported: tuple[ScoredRun, dict[str, bytes]],
) -> None:
    _, files = exported
    evaluation_ids: set[str] = set()
    for path, record in aggregates_of(files).items():
        samples_path = path.removesuffix(".json") + "_samples.jsonl"
        detailed = record["detailed_evaluation_results"]
        assert detailed["file_path"] == samples_path
        assert detailed["format"] == "jsonl"
        assert detailed["hash_algorithm"] == "sha256"
        assert detailed["checksum"] == sha256_bytes(files[samples_path])
        rows = samples_of(files, path)
        assert detailed["total_rows"] == len(rows)
        result_ids = {result["evaluation_result_id"] for result in record["evaluation_results"]}
        assert len(result_ids) == len(record["evaluation_results"])
        for row in rows:
            assert row["evaluation_id"] == record["evaluation_id"]
            assert row["model_id"] == record["model_info"]["id"]
            assert row["evaluation_name"] == EVALUATION_NAME
            assert row["evaluation_result_id"] in result_ids
        evaluation_ids.add(record["evaluation_id"])
    assert len(evaluation_ids) == len(aggregates_of(files))


def test_scores_lie_inside_the_declared_bounds(
    exported: tuple[ScoredRun, dict[str, bytes]],
) -> None:
    _, files = exported
    for record in aggregates_of(files).values():
        for result in record["evaluation_results"]:
            config = result["metric_config"]
            scorer = SCORERS[result["evaluation_result_id"]]
            assert config["score_type"] == "continuous"
            assert config["lower_is_better"] is scorer.lower_is_better
            assert (config["min_score"], config["max_score"]) == (0.0, 1.0)
            assert config["min_score"] <= result["score_details"]["score"] <= config["max_score"]
            interval = result["score_details"]["uncertainty"]["confidence_interval"]
            assert interval["lower"] <= interval["upper"]


# ---------------------------------------------------------------------------
# The mapping: every attempt, every failure, the counts
# ---------------------------------------------------------------------------


def test_every_attempt_appears_once_for_every_metric_that_applies(
    exported: tuple[ScoredRun, dict[str, bytes]],
) -> None:
    run, files = exported
    rows = all_rows(files)
    keys = [row_key(row) for row in rows]
    assert len(keys) == len(set(keys)), "an attempt appears twice for one metric"
    expected = {
        (*record.key, metric)
        for record in read_scores(run.layout.scores)
        for metric, score in record.metrics.items()
        if score.applicable
    }
    assert set(keys) == expected


def test_counts_match_the_attempt_log(exported: tuple[ScoredRun, dict[str, bytes]]) -> None:
    run, files = exported
    attempts = read_attempts(run.layout.attempts)
    rows = all_rows(files)
    assert {attempt_key(row) for row in rows} == {attempt.key for attempt in attempts}
    assert len({attempt_key(row) for row in rows}) == len(attempts)

    for record in aggregates_of(files).values():
        details = record["model_info"]["additional_details"]
        mine = [
            attempt
            for attempt in attempts
            if (attempt.engine, attempt.config) == (details["adapter"], details["config"])
        ]
        assert mine
        statuses = Counter(attempt.status for attempt in mine)
        n_failed = sum(count for status, count in statuses.items() if status != OK_STATUS)
        for result in record["evaluation_results"]:
            shown = result["score_details"]["details"]
            assert int(shown["n_attempts"]) == len(mine)
            assert int(shown["n_failed"]) == n_failed
            assert json.loads(shown["failure_rate"]) == n_failed / len(mine)
            counted = {status: n for status, n in json.loads(shown["status_counts"]).items() if n}
            assert counted == dict(statuses)


def test_the_oracle_row_is_not_exported(exported: tuple[ScoredRun, dict[str, bytes]]) -> None:
    """Decision D3 and question Q119: the oracle's records live in oracle.jsonl, next to the
    score log, and the export reads attempts and scores only (mapping section 9, Q75)."""
    run, files = exported
    oracle = read_oracle(run.layout)
    assert len(oracle) == len(run.env.corpus.manifest.documents)
    assert {attempt_key(row).engine for row in all_rows(files)}.isdisjoint({ORACLE})
    for record in aggregates_of(files).values():
        assert record["model_info"]["additional_details"]["adapter"] != ORACLE
    assert not any(ORACLE_ENGINE_NAME.encode() in data for data in files.values())


def test_a_failed_attempt_is_present_and_scores_zero(
    exported: tuple[ScoredRun, dict[str, bytes]],
) -> None:
    """Scored each metric's worst value (S15-Q4): 0 where higher is better, 1 where lower is."""
    run, files = exported
    failed = [attempt for attempt in read_attempts(run.layout.attempts) if attempt.failed]
    rows_by_attempt: dict[AttemptKey, list[Json]] = {}
    for row in all_rows(files):
        rows_by_attempt.setdefault(attempt_key(row), []).append(row)
    for attempt in failed:
        rows = rows_by_attempt[attempt.key]
        assert rows
        for row in rows:
            worst = SCORERS[row["evaluation_result_id"]].worst
            assert row["evaluation"] == {"score": worst, "is_correct": False}
            assert row["error"] == attempt.status
            assert row["output"] == {"raw": []}
            assert row["answer_attribution"] == []
            assert row["metadata"]["attempt_status"] == attempt.status
            assert row["metadata"]["score_status"] == attempt.status


def test_the_mixed_run_shows_every_failure_status(mixed_run: ScoredRun, tmp_path: Path) -> None:
    files = export_tree(mixed_run, tmp_path / "out")
    errors = {row["error"] for row in all_rows(files)}
    assert errors == {None, "error", "unsupported", "timeout", "malformed"}


def test_a_successful_attempt_carries_its_output(
    exported: tuple[ScoredRun, dict[str, bytes]],
) -> None:
    run, files = exported
    attempts = {attempt.key: attempt for attempt in read_attempts(run.layout.attempts)}
    for row in all_rows(files):
        attempt = attempts[attempt_key(row)]
        if attempt.failed:
            continue
        stored = json.loads(run.layout.result_file(attempt.key).read_bytes())
        assert row["output"] == {"raw": [stored["output"]["content"]]}
        assert attempt.output_sha256 == sha256_text(row["output"]["raw"][0])
        [attribution] = row["answer_attribution"]
        assert attribution["source"] == "output.raw"
        assert attribution["extracted_value"] == f"sha256:{attempt.output_sha256}"
        assert attribution["is_terminal"] is True
        assert row["error"] is None
        best = SCORERS[row["evaluation_result_id"]].best
        assert row["evaluation"]["is_correct"] == (row["evaluation"]["score"] == best)
        assert row["performance"] == {"latency_ms": attempt.wall_ms}


def test_rows_carry_the_score_record_and_the_document(
    exported: tuple[ScoredRun, dict[str, bytes]],
) -> None:
    run, files = exported
    context = load_run(run.run_dir)
    entries = context.manifest.manifest.by_id()
    scores = {tuple(record.key): record for record in read_scores(run.layout.scores)}
    versions = context.receipt.scoring.scorer_versions if context.receipt.scoring else {}
    for row in all_rows(files):
        record = scores[attempt_key(row)]
        metric = row["evaluation_result_id"]
        score = record.metrics[metric]
        assert row["evaluation"]["score"] == score.value
        meta = row["metadata"]
        assert json.loads(meta["counts"]) == score.counts
        assert json.loads(meta["precision"]) == score.precision
        assert json.loads(meta["recall"]) == score.recall
        assert meta["scorer_version"] == versions[metric]
        entry = entries[row["sample_id"]]
        assert meta["category"] == entry.category
        assert meta["producer"] == entry.provenance.producer
        assert row["input"] == {
            "raw": f"sha256:{entry.sha256}",
            "reference": [f"sha256:{entry.gt_sha256}"],
        }
        # The recipe Every Eval Ever documents for a hash that joins one sample across systems.
        recipe = json.dumps(
            {"raw": row["input"]["raw"], "reference": row["input"]["reference"]},
            sort_keys=True,
            separators=(",", ":"),
        )
        assert row["sample_hash"] == hashlib.sha256(recipe.encode("utf-8")).hexdigest()


def test_aggregate_scores_are_the_reports(exported: tuple[ScoredRun, dict[str, bytes]]) -> None:
    run, files = exported
    report: Json = json.loads(run.layout.report_json.read_bytes())
    by_engine = {(engine["adapter"], engine["config"]): engine for engine in report["engines"]}
    for record in aggregates_of(files).values():
        details = record["model_info"]["additional_details"]
        engine = by_engine[(details["adapter"], details["config"])]
        assert record["model_info"]["name"] == engine["engine"]
        shown = {result["evaluation_result_id"]: result for result in record["evaluation_results"]}
        for metric, aggregate in engine["overall"]["metrics"].items():
            if aggregate["mean"] is None:
                assert metric not in shown
                continue
            result = shown[metric]
            assert result["score_details"]["score"] == aggregate["mean"]
            assert int(result["score_details"]["details"]["n_docs"]) == aggregate["n_docs"]
            interval = result["score_details"]["uncertainty"]["confidence_interval"]
            assert (interval["lower"], interval["upper"]) == (
                aggregate["interval"]["low"],
                aggregate["interval"]["high"],
            )
            assert interval["confidence_level"] == report["bootstrap"]["confidence"]


def results_of(record: Json) -> list[str]:
    return [result["evaluation_result_id"] for result in record["evaluation_results"]]


def test_metric_names_come_from_the_run(
    exported: tuple[ScoredRun, dict[str, bytes]],
) -> None:
    run, files = exported
    metrics = load_run(run.run_dir).spec.spec.metrics
    report: Json = json.loads(run.layout.report_json.read_bytes())
    for record in aggregates_of(files).values():
        details = record["model_info"]["additional_details"]
        [engine] = [
            engine
            for engine in report["engines"]
            if (engine["adapter"], engine["config"]) == (details["adapter"], details["config"])
        ]
        means = engine["overall"]["metrics"]
        assert results_of(record) == [name for name in metrics if means[name]["mean"] is not None]
        # A metric that applies to no document has no mean: it is named, not dropped silently.
        without = record["source_metadata"]["additional_details"]
        assert json.loads(without["metrics_without_applicable_documents"]) == [
            name for name in metrics if means[name]["mean"] is None
        ]
        for result in record["evaluation_results"]:
            name = result["evaluation_result_id"]
            assert result["metric_config"]["metric_name"] == name
            assert result["metric_config"]["metric_id"] == f"docularity.{name}"


def test_a_metric_that_applies_to_some_documents_has_rows_for_those_only(
    tables_run: ScoredRun, generated_run: ScoredRun, tmp_path: Path
) -> None:
    files = export_tree(tables_run, tmp_path / "tables")
    # the corpus of this run has no header, footer or footnote: the two recall metrics of
    # policy 0.2 apply to no document and have no result
    applying = [m for m in ALL_METRICS if m not in ("region_recall", "footnote_recall")]
    for record in aggregates_of(files).values():
        assert results_of(record) == applying
    categories = {
        metric: {
            row["metadata"]["category"] for row in all_rows(files) if row_key(row)[4] == metric
        }
        for metric in ALL_METRICS
    }
    assert categories["text_f1"] == {"prose", "tables-simple"}
    assert categories["table_cell_f1"] == {"tables-simple"}

    for record in aggregates_of(export_tree(generated_run, tmp_path / "prose")).values():
        assert results_of(record) == ["text_f1"]


def test_two_configs_of_one_adapter_are_two_evaluations(
    mixed_run: ScoredRun, tmp_path: Path
) -> None:
    records = aggregates_of(export_tree(mixed_run, tmp_path / "out"))
    steady = [
        (path, record)
        for path, record in records.items()
        if record["model_info"]["additional_details"]["adapter"] == "steady"
    ]
    assert len(steady) == 2
    (first_path, first), (second_path, second) = steady
    assert first["model_info"]["id"] == second["model_info"]["id"]
    assert first_path.rsplit("/", 1)[0] == second_path.rsplit("/", 1)[0]
    assert first["evaluation_id"] != second["evaluation_id"]
    configs = {record["model_info"]["additional_details"]["config"] for _, record in steady}
    assert configs == {"default", "other"}


def test_baselines_are_exported_and_marked(baseline_run: ScoredRun, tmp_path: Path) -> None:
    records = aggregates_of(export_tree(baseline_run, tmp_path / "out"))
    roles = {
        record["model_info"]["additional_details"]["adapter"]: record["model_info"][
            "additional_details"
        ]["role"]
        for record in records.values()
    }
    assert roles == {"steady": "engine", "empty": "baseline", "raw-text": "baseline"}


# ---------------------------------------------------------------------------
# Statuses: known ones mapped, unknown ones refused
# ---------------------------------------------------------------------------


def test_every_status_a_score_record_can_hold_is_represented() -> None:
    statuses: tuple[str, ...] = get_args(ScoreRecord.model_fields["status"].annotation)
    assert OK_STATUS in statuses
    for status in statuses:
        assert error_of_status(status) == (None if status == OK_STATUS else status)


def test_unscorable_is_represented_as_a_failure() -> None:
    """Prepared for the status the scorer will assign (spec WP3): scored the worst value, an
    error, kept."""
    assert error_of_status("unscorable") == "unscorable"


def test_an_unknown_status_is_refused() -> None:
    with pytest.raises(ExportError, match="mystery"):
        error_of_status("mystery")


def test_a_record_with_an_unknown_status_stops_the_export(mixed_run: ScoredRun) -> None:
    context = load_run(mixed_run.run_dir)
    scores = load_scores(context)

    def relabel_attempt(attempt: AttemptRecord) -> AttemptRecord:
        if attempt.key != scores[0].key:
            return attempt
        return attempt.model_copy(update={"status": "mystery"})

    relabelled = replace(context, attempts=tuple(map(relabel_attempt, context.attempts)))
    strange = scores[0].model_copy(update={"status": "mystery"})
    with pytest.raises(ExportError, match="mystery"):
        build_export(relabelled, [strange, *scores[1:]])


def test_scores_are_proportions_where_a_failure_is_at_the_worst_end() -> None:
    """The mapping declares every metric continuous on [0, 1], in the direction the registry
    gives it. That rests on the score record, which holds only proportions, and on failures
    scoring their metric's worst value, one end of [0, 1] (SPEC principle 2; S15-Q4)."""
    MetricScore(value=0.0)
    MetricScore(value=1.0)
    for outside in (-0.001, 1.001):
        with pytest.raises(ValidationError):
            MetricScore(value=outside)
    with pytest.raises(ValidationError, match="other than the worst value"):
        ScoreRecord(
            run_id="r",
            engine="e",
            config="default",
            doc_id="d",
            repetition=0,
            status="timeout",
            metrics={"m": MetricScore(value=0.5)},
        )


# ---------------------------------------------------------------------------
# A metric where lower is better (question S15-Q4, decided (a) on 2026-12-05)
# ---------------------------------------------------------------------------


@pytest.fixture
def distance_run(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> ScoredRun:
    """steady is faithful and shaky fails in every way, on text_f1 and a registered distance."""
    register(monkeypatch)
    return make_scored_run(tmp_path / "work", metrics=("text_f1", DISTANCE))


def test_the_direction_of_each_metric_comes_from_the_registry(
    distance_run: ScoredRun, tmp_path: Path
) -> None:
    files = export_tree(distance_run, tmp_path / "out")
    seen: set[str] = set()
    for record in aggregates_of(files).values():
        for result in record["evaluation_results"]:
            metric = result["evaluation_result_id"]
            config = result["metric_config"]
            seen.add(metric)
            assert config["lower_is_better"] is (metric == DISTANCE)
            assert (config["min_score"], config["max_score"]) == (0.0, 1.0)
            worst = "1" if metric == DISTANCE else "0"
            ending = f"A failed attempt scores {worst} and stays in the denominator."
            assert config["evaluation_description"].endswith(ending)
    assert seen == {"text_f1", DISTANCE}


def test_is_correct_means_the_best_value_in_either_direction(
    distance_run: ScoredRun, tmp_path: Path
) -> None:
    files = export_tree(distance_run, tmp_path / "out")
    attempts = {attempt.key: attempt for attempt in read_attempts(distance_run.layout.attempts)}
    rows = all_rows(files)
    distances = [row for row in rows if row["evaluation_result_id"] == DISTANCE]
    assert distances
    for row in rows:
        best = 0.0 if row["evaluation_result_id"] == DISTANCE else 1.0
        assert row["evaluation"]["is_correct"] == (row["evaluation"]["score"] == best)
    for row in distances:
        if attempts[attempt_key(row)].failed:
            assert row["evaluation"] == {"score": 1.0, "is_correct": False}
    assert {row["evaluation"]["is_correct"] for row in distances} == {True, False}


def test_a_failure_given_a_better_distance_stops_the_export(distance_run: ScoredRun) -> None:
    context = load_run(distance_run.run_dir)
    scores = load_scores(context)
    failed = next(index for index, record in enumerate(scores) if record.status == "timeout")
    # model_copy does not validate: a record no reader of scores.jsonl would accept.
    credited = scores[failed].model_copy(
        update={"metrics": {**scores[failed].metrics, DISTANCE: MetricScore(value=0.0)}}
    )
    scores[failed] = credited
    with pytest.raises(ExportError, match=f"{DISTANCE} score other than the worst value"):
        build_export(context, scores)


# ---------------------------------------------------------------------------
# Determinism and refusals
# ---------------------------------------------------------------------------


def test_the_export_is_byte_identical_across_exports_and_places(
    generated_run: ScoredRun, tmp_path: Path
) -> None:
    first = export_tree(generated_run, tmp_path / "first")
    second = export_tree(generated_run, tmp_path / "second")
    assert first == second
    moved = copy_run(generated_run, tmp_path / "moved")
    assert export_tree(moved, tmp_path / "third") == first
    for data in first.values():
        assert str(generated_run.env.root.resolve()).encode() not in data
        assert str(tmp_path.resolve()).encode() not in data


def test_the_timestamps_come_from_the_receipt(mixed_run: ScoredRun, tmp_path: Path) -> None:
    receipt: Json = json.loads(mixed_run.layout.receipt.read_bytes())
    for record in aggregates_of(export_tree(mixed_run, tmp_path / "out")).values():
        assert record["evaluation_timestamp"] == receipt["started_at"]
        # 2026-11-30T12:00:00.000Z, the fixed clock of the test runs.
        assert receipt["finished_at"] == "2026-11-30T12:00:00.000Z"
        assert record["retrieved_timestamp"] == "1796040000.000"
        assert receipt["run_id"] in record["evaluation_id"]


def test_exporting_again_into_the_same_directory_gives_the_same_files(
    mixed_run: ScoredRun, tmp_path: Path
) -> None:
    out = tmp_path / "out"
    first = export_tree(mixed_run, out)
    assert export_tree(mixed_run, out) == first


def test_foreign_files_in_the_output_directory_are_refused(
    mixed_run: ScoredRun, tmp_path: Path
) -> None:
    out = tmp_path / "out"
    (out / "data").mkdir(parents=True)
    (out / "data" / "notes.txt").write_text("mine\n", encoding="utf-8")
    with pytest.raises(ExportError, match=r"notes\.txt"):
        export_run(mixed_run.run_dir, out=out, schema_dir=SCHEMA_DIR)
    assert tree_of(out) == {"data/notes.txt": b"mine\n"}


def test_the_default_output_directory_is_inside_the_run(
    generated_run: ScoredRun, tmp_path: Path
) -> None:
    run = copy_run(generated_run, tmp_path / "copy")
    outcome = export_run(run.run_dir, schema_dir=SCHEMA_DIR)
    assert outcome.out_dir == run.run_dir / "eee"
    assert tree_of(outcome.out_dir) == export_tree(generated_run, tmp_path / "elsewhere")


def test_an_unscored_run_is_refused(generated_run: ScoredRun, tmp_path: Path) -> None:
    run = copy_run(generated_run, tmp_path / "copy")
    run.layout.scores.unlink()
    with pytest.raises(ExportError, match="not been scored"):
        export_run(run.run_dir, out=tmp_path / "out", schema_dir=SCHEMA_DIR)
    assert not (tmp_path / "out").exists()


def test_scores_that_disagree_with_the_attempt_log_are_refused(
    generated_run: ScoredRun, tmp_path: Path
) -> None:
    run = copy_run(generated_run, tmp_path / "copy")
    records = read_jsonl(run.layout.scores)
    run.layout.scores.write_text(
        "".join(json.dumps(record) + "\n" for record in records[1:]), encoding="utf-8"
    )
    with pytest.raises(ExportError, match="score record"):
        export_run(run.run_dir, out=tmp_path / "out", schema_dir=SCHEMA_DIR)


def test_an_invalid_record_is_refused_and_nothing_is_written(
    generated_run: ScoredRun, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(eee, "INTERACTION_TYPE", "zero_shot")
    with pytest.raises(InvalidExportError) as caught:
        export_run(generated_run.run_dir, out=tmp_path / "out", schema_dir=SCHEMA_DIR)
    assert any("interaction_type" in problem for problem in caught.value.problems)
    assert not (tmp_path / "out").exists()


def test_the_checks_between_files_fire(generated_run: ScoredRun) -> None:
    context = load_run(generated_run.run_dir)
    export = build_export(context, load_scores(context))
    schemas = load_schemas(SCHEMA_DIR)
    assert check_export(export, schemas) == []

    samples = next(item for item in export.files if item.path.endswith("_samples.jsonl"))
    shortened = replace(samples, content=samples.content.split(b"\n", 1)[1])
    broken = replace(
        export,
        files=tuple(shortened if item is samples else item for item in export.files),
    )
    problems = check_export(broken, schemas)
    assert any("total_rows" in problem for problem in problems)
    assert any("checksum" in problem for problem in problems)


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------


def test_the_command_writes_and_validates_the_export(
    generated_run: ScoredRun, tmp_path: Path
) -> None:
    out = tmp_path / "out"
    result = runner.invoke(app, ["export", "eee", str(generated_run.run_dir), "--out", str(out)])
    assert result.exit_code == 0, result.output
    assert f"Every Eval Ever {EEE_SCHEMA_VERSION}" in result.output
    assert tree_of(out) == export_tree(generated_run, tmp_path / "direct")


def test_the_command_refuses_an_unscored_run(generated_run: ScoredRun, tmp_path: Path) -> None:
    run = copy_run(generated_run, tmp_path / "copy")
    run.layout.scores.unlink()
    result = runner.invoke(app, ["export", "eee", str(run.run_dir), "--out", str(tmp_path / "o")])
    assert result.exit_code == EXIT_CANNOT_RUN
    assert "not been scored" in result.output


def test_the_command_reports_invalid_records(
    generated_run: ScoredRun, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(eee, "INTERACTION_TYPE", "zero_shot")
    result = runner.invoke(
        app, ["export", "eee", str(generated_run.run_dir), "--out", str(tmp_path / "out")]
    )
    assert result.exit_code == EXIT_NOT_OK
    assert "interaction_type" in result.output
