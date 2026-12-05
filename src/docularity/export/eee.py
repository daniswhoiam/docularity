"""A scored run as Every Eval Ever records (spec WP7; ADR 0027; ``docs/every-eval-ever.md``).

For every engine of the run (an adapter and one of its configs) the export
writes one aggregate record and its per-sample JSONL, in the datastore layout
Every Eval Ever documents::

    <out>/data/<collection>/<developer>/<model>/<uuid>.json
    <out>/data/<collection>/<developer>/<model>/<uuid>_samples.jsonl

What goes where, and why, is the mapping in ``docs/every-eval-ever.md``. In
short:

* one per-sample record per attempt and per metric that applies to the
  attempt's document (the schema asks for one record per aggregate result);
  a failed attempt is there like any other, scored the metric's worst value,
  with its status as the record's ``error``;
* one aggregate result per metric that applies to at least one document: the
  same mean and interval the report shows, with the attempt and failure
  counts beside it.

Each metric's direction comes from the scorer registry (question S15-Q4): it
gives ``lower_is_better``, the range and the worst value a failure scores, and
``is_correct`` keeps its meaning, the metric at its best value.

The export is a function of the run directory alone. Nothing reads a clock: the
timestamps come from the receipt, and the file names are UUIDs derived from the
evaluation id. Every record is validated against the pinned schema, and the
files are checked against each other, before anything is written.
"""

from __future__ import annotations

import calendar
import hashlib
import json
import re
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Any, Final

from docularity.adapters.contract import OK_STATUS
from docularity.baselines import is_baseline
from docularity.canonical import canonical_json, pretty_json, sha256_bytes, write_bytes_atomic
from docularity.corpus.manifest import ManifestEntry
from docularity.export.eee_schema import (
    EEE_SCHEMA_VERSION,
    EeeSchemas,
    SchemaPinError,
    load_schemas,
    schema_problems,
)
from docularity.report.build import (
    ReportError,
    bootstrap_summary,
    check_scores_match_attempts,
    load_scores,
)
from docularity.runner.attempts import AttemptRecord
from docularity.runner.context import RunContext, RunLoadError, load_run
from docularity.runner.receipt import EngineReceipt, ScoringReceipt
from docularity.scoring.aggregate import (
    AggregationError,
    EngineAggregate,
    MetricAggregate,
    aggregate,
)
from docularity.scoring.records import ScoreRecord
from docularity.scoring.registry import SCORERS, Family, Scorer
from docularity.scoring.run import ScoreError, read_output

#: The benchmark the records describe: docularity's own corpus. It is the
#: evaluation name, the dataset name and the collection directory alike. Which
#: corpus exactly is pinned by its manifest hash in ``source_data``.
EVALUATION_NAME: Final = "docularity-corpus"
#: The platform the evaluation ran on, and the library that ran it.
SOURCE_NAME: Final = "docularity"
#: Metric ids are namespaced: docularity's metrics are its own definitions.
METRIC_NAMESPACE: Final = "docularity"

#: Every attempt is one document in and one output out.
INTERACTION_TYPE: Final = "single_turn"
#: How the scorers read an output: all of it, through their projections.
EXTRACTION_METHOD: Final = "whole_output"

#: Where ``export eee`` writes when no output directory is given, inside the run directory.
DEFAULT_OUT: Final = "eee"

#: The attempt outcomes that are failures. Each scores the worst value of every
#: metric that applies, stays in every denominator and is exported with its status as the
#: per-sample ``error``. ``unscorable`` is assigned by ``docularity score`` (spec
#: WP3). A status that is neither this nor success stops the export: it is never
#: guessed at and never dropped.
FAILURE_STATUSES: Final = frozenset({"error", "unsupported", "timeout", "malformed", "unscorable"})

#: What Every Eval Ever's model fields can say about an engine (docs/every-eval-ever.md).
DEPLOYMENT_TYPE: Final = "self_deployed"
MODEL_AVAILABILITY: Final = "unknown"
#: Who published the records and how they relate to the engine's developer: docularity
#: records neither (docs/every-eval-ever.md, open question).
SOURCE_ORGANIZATION: Final = "unknown"
EVALUATOR_RELATIONSHIP: Final = "other"

#: A version as a path component of the datastore: portable on every file system.
_PORTABLE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]*")

#: How many problems an invalid export lists in its message; all of them are kept.
_SHOWN_PROBLEMS: Final = 50


class ExportError(Exception):
    """The run cannot be exported as it stands."""


class InvalidExportError(ExportError):
    """The records the run maps to do not validate. Nothing was written."""

    def __init__(self, problems: Sequence[str]) -> None:
        self.problems = tuple(problems)
        shown = [f"  {problem}" for problem in self.problems[:_SHOWN_PROBLEMS]]
        if len(self.problems) > _SHOWN_PROBLEMS:
            shown.append(f"  (+{len(self.problems) - _SHOWN_PROBLEMS} more)")
        listing = "\n".join(shown)
        super().__init__(
            f"{len(self.problems)} problem(s) with the Every Eval Ever records:\n{listing}"
        )


@dataclass(frozen=True)
class ExportFile:
    path: str
    """POSIX path relative to the output directory."""
    content: bytes


@dataclass(frozen=True)
class EeeExport:
    files: tuple[ExportFile, ...]
    """Sorted by path."""
    n_evaluations: int
    """Aggregate records: one per engine of the run."""
    n_samples: int
    """Per-sample records over all files."""
    n_attempts: int


@dataclass(frozen=True)
class ExportOutcome:
    out_dir: Path
    export: EeeExport


def error_of_status(status: str) -> str | None:
    """The per-sample ``error`` of an outcome: null for success, the status for a failure.

    Raises :class:`ExportError` for a status the mapping does not know.
    """
    if status == OK_STATUS:
        return None
    if status in FAILURE_STATUSES:
        return status
    raise ExportError(
        f"attempt status {status!r} has no Every Eval Ever representation; "
        "extend the mapping (docs/every-eval-ever.md) before exporting"
    )


# ---------------------------------------------------------------------------
# Identities
# ---------------------------------------------------------------------------


def epoch_seconds(timestamp: str) -> str:
    """A receipt timestamp (UTC ISO 8601, milliseconds, ``Z``) as Unix epoch seconds.

    Exact: no float is involved, so the same timestamp always gives the same text.
    """
    try:
        moment = datetime.strptime(timestamp, "%Y-%m-%dT%H:%M:%S.%fZ")
    except ValueError as exc:
        raise ExportError(
            "a receipt timestamp is not UTC ISO 8601 with a fraction of a second"
        ) from exc
    seconds = calendar.timegm(moment.timetuple())
    return f"{seconds}.{moment.microsecond // 1000:03d}"


def file_uuid(evaluation_id: str) -> str:
    """A version-4-shaped UUID derived from the evaluation id.

    The datastore names files by UUID v4. A random one would make two exports
    of one run differ; this one is the first 128 bits of the id's SHA-256 with
    the version and variant bits set, so it is stable and still unique per id.
    """
    raw = bytearray(hashlib.sha256(evaluation_id.encode("utf-8")).digest()[:16])
    raw[6] = (raw[6] & 0x0F) | 0x40
    raw[8] = (raw[8] & 0x3F) | 0x80
    return str(uuid.UUID(bytes=bytes(raw)))


def _portable(value: str, what: str) -> str:
    if not _PORTABLE.fullmatch(value) or value.endswith("."):
        raise ExportError(f"the {what} cannot be part of a datastore path")
    return value


def model_id(engine: EngineReceipt) -> str:
    """``<adapter>/<adapter>-<engine version>``: the adapter names the engine as packaged.

    The config is not part of it: Every Eval Ever keeps variants of one model
    apart in the evaluation id.
    """
    version = _portable(engine.engine_version, f"engine version of {engine.adapter}")
    return f"{engine.adapter}/{engine.adapter}-{version}"


def evaluation_id(context: RunContext, engine: EngineReceipt, scoring: ScoringReceipt) -> str:
    """The run, its execution token and what scored it, for one engine and config.

    Re-scoring with other scorers gives another id; exporting the same scores
    again gives the same one.
    """
    scored_by = sha256_bytes(canonical_json(scoring).encode("utf-8"))[:8]
    run = f"{context.receipt.run_id}-{context.state.token}-{scored_by}"
    return f"{EVALUATION_NAME}/{model_id(engine)}/{engine.config}/{run}"


def sample_hash(raw: str, reference: Sequence[str]) -> str:
    """Every Eval Ever's documented recipe for a hash that joins one sample across systems."""
    payload = json.dumps(
        {"raw": raw, "reference": list(reference)}, sort_keys=True, separators=(",", ":")
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _text(value: object) -> str:
    """A value for a string-only map of the schema: canonical JSON, or the string itself."""
    return value if isinstance(value, str) else canonical_json(value)


# ---------------------------------------------------------------------------
# Records
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _Engine:
    receipt: EngineReceipt
    aggregate: EngineAggregate
    model_id: str
    evaluation_id: str
    directory: str
    uuid: str

    @property
    def aggregate_path(self) -> str:
        return f"{self.directory}/{self.uuid}.json"

    @property
    def samples_path(self) -> str:
        return f"{self.directory}/{self.uuid}_samples.jsonl"


def _attempt_rows(
    context: RunContext,
    engine: _Engine,
    attempt: AttemptRecord,
    record: ScoreRecord,
    entry: ManifestEntry,
    scoring: ScoringReceipt,
) -> list[dict[str, Any]]:
    """The per-sample records of one attempt: one per metric that applies to its document."""
    error = error_of_status(record.status)
    raw = f"sha256:{entry.sha256}"
    reference = [f"sha256:{entry.gt_sha256}"]

    if attempt.output_sha256 is None:
        output: list[str] = []
        attribution: list[dict[str, Any]] = []
    else:
        try:
            output = [read_output(context, attempt)]
        except ScoreError as exc:
            raise ExportError(str(exc)) from exc
        attribution = [
            {
                "turn_idx": 0,
                "source": "output.raw",
                "extracted_value": f"sha256:{attempt.output_sha256}",
                "extraction_method": EXTRACTION_METHOD,
                "is_terminal": True,
            }
        ]

    rows: list[dict[str, Any]] = []
    for metric in context.spec.spec.metrics:
        score = record.metrics[metric]
        if score.value is None:
            continue
        scorer = SCORERS[metric]
        if error is not None and score.value != scorer.worst:
            raise ExportError(
                f"failed attempt {tuple(attempt.key)} has a {metric} score other than the worst "
                "value"
            )
        metadata = {
            "run_id": attempt.run_id,
            "adapter": attempt.engine,
            "config": attempt.config,
            "repetition": str(attempt.repetition),
            "category": entry.category,
            "producer": entry.provenance.producer,
            "input_format": entry.format,
            "attempt_status": attempt.status,
            "score_status": record.status,
            "exit_code": _text(attempt.exit_code),
            "started_at": attempt.started_at,
            "finished_at": attempt.finished_at,
            "scorer_version": scoring.scorer_versions[metric],
            "precision": _text(score.precision),
            "recall": _text(score.recall),
            "counts": _text(score.counts),
        }
        if attempt.output_sha256 is not None:
            metadata["output_sha256"] = attempt.output_sha256
        rows.append(
            {
                "schema_version": EEE_SCHEMA_VERSION,
                "evaluation_id": engine.evaluation_id,
                "model_id": engine.model_id,
                "evaluation_name": EVALUATION_NAME,
                "evaluation_result_id": metric,
                "sample_id": attempt.doc_id,
                "sample_hash": sample_hash(raw, reference),
                "interaction_type": INTERACTION_TYPE,
                "input": {"raw": raw, "reference": reference},
                "output": {"raw": output},
                "answer_attribution": attribution,
                "evaluation": {"score": score.value, "is_correct": score.value == scorer.best},
                "performance": {"latency_ms": attempt.wall_ms},
                "error": error,
                "metadata": metadata,
            }
        )
    if not rows:
        raise ExportError(
            f"no metric of the run applies to document {attempt.doc_id}: its attempt "
            f"{tuple(attempt.key)} would have no per-sample record"
        )
    return rows


def _metric_result(
    context: RunContext,
    engine: _Engine,
    metric: str,
    shown: MetricAggregate,
    scoring: ScoringReceipt,
) -> dict[str, Any]:
    assert shown.mean is not None
    assert shown.interval is not None
    overall = engine.aggregate.overall
    spec = context.spec.spec
    bootstrap = bootstrap_summary()
    version = scoring.scorer_versions[metric]
    scorer = SCORERS[metric]
    generation_args: dict[str, Any] = {"sandbox": {"type": context.receipt.host.container_runtime}}
    if spec.timeout_s.is_integer():
        generation_args["eval_limits"] = {"time_limit": int(spec.timeout_s)}
    return {
        "evaluation_result_id": metric,
        "evaluation_name": EVALUATION_NAME,
        "source_data": _source_data(context),
        "metric_config": {
            "evaluation_description": _description(scorer, version, scoring.policy_version),
            "metric_id": f"{METRIC_NAMESPACE}.{metric}",
            "metric_name": metric,
            "metric_unit": "proportion",
            "lower_is_better": scorer.lower_is_better,
            "score_type": "continuous",
            "min_score": min(scorer.best, scorer.worst),
            "max_score": max(scorer.best, scorer.worst),
            "additional_details": {
                "scorer_version": version,
                "policy_version": scoring.policy_version,
                "family": scorer.family.value,
                "mean_over": "reference tables" if scorer.per_table else "documents",
            },
        },
        "score_details": {
            "score": shown.mean,
            "details": {
                "n_docs": str(shown.n_docs),
                "n_samples": str(shown.n_samples),
                "n_attempts": str(overall.n_attempts),
                "n_failed": str(overall.n_failed),
                "failure_rate": _text(overall.failure_rate),
                "status_counts": _text(overall.status_counts),
            },
            "uncertainty": {
                "confidence_interval": {
                    "lower": shown.interval.low,
                    "upper": shown.interval.high,
                    "confidence_level": bootstrap.confidence,
                    "method": (
                        f"percentile bootstrap (docularity bootstrap {bootstrap.version}, "
                        f"seed {bootstrap.seed})"
                    ),
                },
                "num_samples": shown.n_samples,
                "num_bootstrap_samples": bootstrap.resamples,
            },
        },
        "generation_config": {
            "generation_args": generation_args,
            "additional_details": {
                "config": engine.receipt.config,
                "timeout_s": _text(spec.timeout_s),
                "repetitions": str(spec.repetitions),
            },
        },
    }


def _description(scorer: Scorer, version: str, policy_version: str) -> str:
    """What a metric's number is, in one sentence a reader of the export can rely on: the
    metric's family, what its mean is taken over, and what a failed attempt scores (questions
    S15-Q4, S15-Q6 and S15-Q7)."""
    if scorer.family is Family.DOCULARITY:
        what = (
            f"docularity {scorer.name} (scorer {version}, representation policy {policy_version})"
        )
    else:
        what = (
            f"{scorer.name} as docularity computes this field-standard metric (scorer "
            f"{version}; text normalized by representation policy {policy_version}, none of the "
            "policy's alternative forms accepted)"
        )
    if scorer.per_table:
        mean = (
            "the mean over the reference tables of the documents the metric applies to, each "
            "table's value averaged over its document's repetitions. A reference table "
            "without a partner in the output scores 0, and a failed attempt scores "
            f"{scorer.worst:g} for every table of its document and stays in the denominator."
        )
    else:
        mean = (
            "the mean over the documents the metric applies to of each document's mean over "
            f"its repetitions. A failed attempt scores {scorer.worst:g} and stays in the "
            "denominator."
        )
    return f"{what}: {mean}"


def _source_data(context: RunContext) -> dict[str, Any]:
    documents = context.manifest.manifest.documents

    def tally(values: Sequence[str]) -> str:
        return _text({value: values.count(value) for value in sorted(set(values))})

    return {
        "dataset_name": EVALUATION_NAME,
        "source_type": "other",
        "additional_details": {
            "corpus_manifest_sha256": context.manifest.sha256,
            "n_documents": str(len(documents)),
            "categories": tally([entry.category for entry in documents]),
            "producers": tally([entry.provenance.producer for entry in documents]),
            "generator_versions": tally(
                [entry.provenance.generator_version for entry in documents]
            ),
            "formats": tally([entry.format for entry in documents]),
            "licenses": tally([entry.license for entry in documents]),
        },
    }


def _aggregate_record(
    context: RunContext,
    engine: _Engine,
    scoring: ScoringReceipt,
    samples: bytes,
    n_rows: int,
) -> dict[str, Any]:
    receipt = context.receipt
    pinned = engine.receipt
    metrics = engine.aggregate.overall.metrics
    results = [
        _metric_result(context, engine, metric, metrics[metric], scoring)
        for metric in context.spec.spec.metrics
        if metrics[metric].mean is not None
    ]
    unapplied = [metric for metric in context.spec.spec.metrics if metrics[metric].mean is None]
    library_details = {
        "git_sha": _text(scoring.harness.git_sha),
        "dirty": _text(scoring.harness.dirty),
        "run_harness_version": receipt.harness.version,
        "run_harness_git_sha": _text(receipt.harness.git_sha),
        "run_harness_dirty": _text(receipt.harness.dirty),
        "python": scoring.environment.python,
        "unicode_data": scoring.environment.unicode_data,
    }
    library_details.update(
        {f"component.{name}": version for name, version in scoring.component_versions.items()}
    )
    library_details.update(
        {f"package.{name}": version for name, version in scoring.environment.packages.items()}
    )
    return {
        "schema_version": EEE_SCHEMA_VERSION,
        "evaluation_id": engine.evaluation_id,
        "evaluation_timestamp": receipt.started_at,
        "retrieved_timestamp": epoch_seconds(receipt.finished_at),
        "source_metadata": {
            "source_name": SOURCE_NAME,
            "source_type": "evaluation_run",
            "source_organization_name": SOURCE_ORGANIZATION,
            "evaluator_relationship": EVALUATOR_RELATIONSHIP,
            "additional_details": {
                "run_id": receipt.run_id,
                "run_token": context.state.token,
                "run_spec_sha256": receipt.run_spec_sha256,
                "corpus_manifest_sha256": receipt.corpus_manifest_sha256,
                "spec_version": receipt.spec_version,
                "policy_version": scoring.policy_version,
                "started_at": receipt.started_at,
                "finished_at": receipt.finished_at,
                "metrics": _text(list(context.spec.spec.metrics)),
                "metrics_without_applicable_documents": _text(unapplied),
            },
        },
        "eval_library": {
            "name": SOURCE_NAME,
            "version": scoring.harness.version,
            "additional_details": library_details,
        },
        "model_info": {
            "name": pinned.engine,
            "id": engine.model_id,
            "additional_details": {
                "deployment_type": DEPLOYMENT_TYPE,
                "model_availability": MODEL_AVAILABILITY,
                "role": "baseline" if is_baseline(pinned.adapter) else "engine",
                "adapter": pinned.adapter,
                "config": pinned.config,
                "engine_version": pinned.engine_version,
                "license": pinned.license,
                "nondeterministic": _text(pinned.nondeterministic),
                "image_declared": pinned.image_declared,
                "image_digest": _text(pinned.image_digest),
                "image_id": pinned.image_id,
            },
        },
        "evaluation_results": results,
        "detailed_evaluation_results": {
            "format": "jsonl",
            "file_path": engine.samples_path,
            "hash_algorithm": "sha256",
            "checksum": sha256_bytes(samples),
            "total_rows": n_rows,
        },
    }


def build_export(context: RunContext, scores: Sequence[ScoreRecord]) -> EeeExport:
    """Map a scored run onto Every Eval Ever records. Writes nothing and validates nothing."""
    scoring = context.receipt.scoring
    if scoring is None:
        raise ExportError("the run has not been scored: run `docularity score` first")
    for record in scores:
        error_of_status(record.status)
    try:
        check_scores_match_attempts(context, list(scores))
    except ReportError as exc:
        raise ExportError(str(exc)) from exc
    spec = context.spec.spec
    if set(scoring.scorer_versions) != set(spec.metrics):
        raise ExportError("the receipt's scorer versions do not cover the run spec's metrics")
    unknown = [metric for metric in spec.metrics if metric not in SCORERS]
    if unknown:
        raise ExportError(
            f"the run spec names {len(unknown)} metric(s) this harness has no scorer for, so "
            "which way they are better is not known (S15-Q4)"
        )
    try:
        aggregates = aggregate(
            context.docs, context.engines, spec.repetitions, spec.metrics, scores
        )
    except AggregationError as exc:
        raise ExportError(str(exc)) from exc

    pinned = {(entry.adapter, entry.config): entry for entry in context.receipt.engines}
    attempts = {attempt.key: attempt for attempt in context.attempts}
    by_key = {record.key: record for record in scores}
    entries = context.manifest.manifest.by_id()

    files: list[ExportFile] = []
    n_samples = 0
    for item in aggregates:
        receipt = pinned.get((item.engine, item.config))
        if receipt is None:
            raise ExportError(f"receipt has no entry for engine {item.engine} ({item.config})")
        identity = model_id(receipt)
        evaluation = evaluation_id(context, receipt, scoring)
        engine = _Engine(
            receipt=receipt,
            aggregate=item,
            model_id=identity,
            evaluation_id=evaluation,
            directory=str(PurePosixPath("data", EVALUATION_NAME, identity)),
            uuid=file_uuid(evaluation),
        )
        rows = [
            row
            for key in context.expected_keys
            if (key.engine, key.config) == (item.engine, item.config)
            for row in _attempt_rows(
                context, engine, attempts[key], by_key[key], entries[key.doc_id], scoring
            )
        ]
        samples = "".join(canonical_json(row) + "\n" for row in rows).encode("utf-8")
        record = _aggregate_record(context, engine, scoring, samples, len(rows))
        files.append(ExportFile(engine.aggregate_path, pretty_json(record).encode("utf-8")))
        files.append(ExportFile(engine.samples_path, samples))
        n_samples += len(rows)

    paths = [item.path for item in files]
    if len(set(paths)) != len(paths):
        raise ExportError("two engines of the run map to the same Every Eval Ever file")
    return EeeExport(
        files=tuple(sorted(files, key=lambda item: item.path)),
        n_evaluations=len(aggregates),
        n_samples=n_samples,
        n_attempts=len(context.attempts),
    )


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------


def _bound(value: Any, missing: str) -> float:
    """A ``min_score`` or ``max_score`` as a number; the schema allows ``"Infinity"`` strings."""
    return float(missing if value is None else value)


def _check_pair(
    path: str, record: Mapping[str, Any], files: Mapping[str, bytes], schemas: EeeSchemas
) -> list[str]:
    """What the documented datastore gate checks between an aggregate and its samples."""
    problems: list[str] = []
    parts = PurePosixPath(path).parts
    model = record.get("model_info", {}).get("id", "")
    if len(parts) != 5 or parts[0] != "data" or "/".join(parts[2:4]) != model:
        problems.append(f"{path}: not at data/<collection>/<model id>/<uuid>.json")
    detailed = record.get("detailed_evaluation_results", {})
    samples_path = path.removesuffix(".json") + "_samples.jsonl"
    if detailed.get("file_path") != samples_path:
        problems.append(f"{path}: detailed_evaluation_results.file_path is not {samples_path}")
    samples = files.get(samples_path)
    if samples is None:
        return [*problems, f"{path}: its samples file {samples_path} is missing"]
    if detailed.get("checksum") != sha256_bytes(samples):
        problems.append(f"{path}: checksum does not match {samples_path}")
    lines = samples.decode("utf-8").split("\n")
    if lines[-1] != "":
        problems.append(f"{samples_path}: the last line has no newline")
    rows = lines[:-1]
    if not rows or detailed.get("total_rows") != len(rows):
        problems.append(f"{path}: total_rows is not the number of lines of {samples_path}")
    result_ids = {result.get("evaluation_result_id") for result in record["evaluation_results"]}
    for result in record["evaluation_results"]:
        config = result["metric_config"]
        low = _bound(config.get("min_score"), "-Infinity")
        high = _bound(config.get("max_score"), "Infinity")
        if not low <= result["score_details"]["score"] <= high:
            problems.append(f"{path}: {result['evaluation_result_id']} lies outside its bounds")
    for number, line in enumerate(rows, start=1):
        where = f"{samples_path}:{number}"
        if not line.strip():
            problems.append(f"{where}: blank line")
            continue
        try:
            row = json.loads(line)
        except ValueError:
            problems.append(f"{where}: not JSON")
            continue
        problems.extend(f"{where}: {problem}" for problem in schema_problems(schemas.instance, row))
        if row.get("evaluation_id") != record["evaluation_id"]:
            problems.append(f"{where}: evaluation_id differs from the aggregate's")
        if row.get("model_id") != model:
            problems.append(f"{where}: model_id differs from the aggregate's")
        if row.get("evaluation_result_id") not in result_ids:
            problems.append(f"{where}: evaluation_result_id names no result of the aggregate")
    return problems


def check_export(export: EeeExport, schemas: EeeSchemas) -> list[str]:
    """Every problem of an export: schema validity of every record, and the files against
    each other as Every Eval Ever's datastore documentation describes them. Empty if none."""
    files = {item.path: item.content for item in export.files}
    problems: list[str] = []
    aggregates = sorted(path for path in files if path.endswith(".json"))
    for path in aggregates:
        record: dict[str, Any] = json.loads(files[path])
        schema = schema_problems(schemas.aggregate, record)
        problems.extend(f"{path}: {problem}" for problem in schema)
        if not schema:
            problems.extend(_check_pair(path, record, files, schemas))
    paired = {path.removesuffix(".json") + "_samples.jsonl" for path in aggregates}
    problems.extend(
        f"{path}: no aggregate record points at it"
        for path in sorted(set(files) - set(aggregates) - paired)
    )
    return problems


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------


def _check_destination(out: Path, export: EeeExport) -> None:
    """Refuse an output directory that holds anything this export would not write.

    Exporting again into the same directory replaces the same files with the
    same bytes. Anything else there (a file of another export, a link) is never
    overwritten or mixed with this one.
    """
    if not out.exists():
        return
    if out.is_symlink() or not out.is_dir():
        raise ExportError(f"{out} is not a directory")
    ours = {item.path for item in export.files}
    # Stops at the first foreign entry: a directory given by mistake is not walked in full.
    for path in out.rglob("*"):
        relative = path.relative_to(out).as_posix()
        if path.is_symlink():
            raise ExportError(f"{out} holds a link, {relative}; choose another output directory")
        if path.is_dir():
            if not any(mine.startswith(relative + "/") for mine in ours):
                raise ExportError(f"{out} holds {relative}, which this export does not write")
        elif relative not in ours:
            raise ExportError(f"{out} holds {relative}, which this export does not write")


def export_run(
    run_dir: Path,
    *,
    schema_dir: Path,
    out: Path | None = None,
    corpus_manifest: Path | None = None,
) -> ExportOutcome:
    """Export a scored run to ``out`` (default ``<run_dir>/eee``), validated first.

    Raises :class:`InvalidExportError` without writing anything if a record fails
    the pinned schema or the files disagree with each other, and
    :class:`ExportError` if the run cannot be exported at all.
    """
    try:
        schemas = load_schemas(schema_dir)
    except SchemaPinError as exc:
        raise ExportError(str(exc)) from exc
    try:
        context = load_run(run_dir, corpus_manifest=corpus_manifest)
        scores = load_scores(context)
    except (RunLoadError, ReportError) as exc:
        raise ExportError(str(exc)) from exc
    export = build_export(context, scores)
    problems = check_export(export, schemas)
    if problems:
        raise InvalidExportError(problems)

    target = out if out is not None else context.layout.root / DEFAULT_OUT
    _check_destination(target, export)
    for item in export.files:
        write_bytes_atomic(target.joinpath(*PurePosixPath(item.path).parts), item.content)
    return ExportOutcome(out_dir=target, export=export)
