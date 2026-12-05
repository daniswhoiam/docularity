"""Building a report from a scored run.

Inputs are the receipt, the attempt log and the score records, plus the two
files they are pinned to (run spec and corpus manifest). The same inputs give a
byte-identical report: nothing here reads a clock, the environment or anything
outside the run.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from docularity.adapters.contract import OK_STATUS, UNSCORABLE_STATUS
from docularity.baselines import baseline_bounds, is_baseline, oracle_bounds
from docularity.canonical import pretty_json, write_text_atomic
from docularity.jsonl import JsonlError, describe_error
from docularity.report.limitations import known_limitations
from docularity.report.markdown import render_markdown
from docularity.report.model import (
    BaselineCheck,
    BaselineReport,
    BootstrapSummary,
    CorpusSummary,
    EngineReport,
    MetricDetail,
    OracleReport,
    Report,
)
from docularity.runner.context import RunContext, RunLoadError, load_run
from docularity.scoring.aggregate import (
    AggregationError,
    EngineAggregate,
    aggregate,
    check_trees,
    pairwise_differences,
)
from docularity.scoring.bootstrap import (
    BOOTSTRAP_RESAMPLES,
    BOOTSTRAP_SEED,
    BOOTSTRAP_VERSION,
    CONFIDENCE,
)
from docularity.scoring.oracle import ORACLE_ROW, OracleError, read_oracle
from docularity.scoring.records import ScoreRecord, read_scores
from docularity.scoring.registry import UnknownMetricError, resolve
from docularity.versions import REPORT_SCHEMA_VERSION


class ReportError(Exception):
    """The run cannot be reported on as it stands."""


@dataclass(frozen=True)
class ReportOutcome:
    run_dir: Path
    report: Report


def check_scores_match_attempts(context: RunContext, scores: list[ScoreRecord]) -> None:
    """Raise unless every attempt has exactly one score record with the same outcome.

    The one difference allowed is ``unscorable`` for an ``ok`` attempt: the score
    step assigns it, and the attempt record stays as the runner wrote it (ADR
    0022, decision B4). Whether the output really exceeds a limit is not judged
    here; ``verify`` scores it again (V4).
    """
    attempts = {attempt.key: attempt for attempt in context.attempts}
    counts = Counter(record.key for record in scores)
    if len(attempts) != len(context.attempts):
        raise ReportError("attempt log contains duplicate attempts")
    for key in attempts:
        if counts[key] != 1:
            raise ReportError(
                f"attempt {tuple(key)} has {counts[key]} score records (expected exactly 1)"
            )
    for record in scores:
        attempt = attempts.get(record.key)
        if attempt is None:
            raise ReportError(f"score record {tuple(record.key)} matches no attempt")
        assigned_by_scoring = record.status == UNSCORABLE_STATUS and attempt.status == OK_STATUS
        if record.status != attempt.status and not assigned_by_scoring:
            raise ReportError(
                f"score record {tuple(record.key)} says {record.status!r} but the attempt "
                f"log says {attempt.status!r}"
            )
        if record.run_id != attempt.run_id:
            raise ReportError(f"score record {tuple(record.key)} belongs to another run")


def corpus_summary(context: RunContext) -> CorpusSummary:
    documents = context.manifest.manifest.documents
    categories = Counter(entry.category for entry in documents)
    producers = Counter(entry.provenance.producer for entry in documents)
    return CorpusSummary(
        manifest_sha256=context.manifest.sha256,
        n_documents=len(documents),
        categories=dict(sorted(categories.items())),
        producers=dict(sorted(producers.items())),
    )


def baseline_reports(
    aggregates: tuple[EngineAggregate, ...], metrics: tuple[str, ...]
) -> tuple[BaselineReport, ...]:
    """The baselines of SPEC 3.7 among the engines of a run, each bound next to its score."""
    reports: list[BaselineReport] = []
    for item in aggregates:
        bounds = baseline_bounds(item.engine, metrics)
        if not bounds:
            continue
        checks: list[BaselineCheck] = []
        for bound in bounds:
            shown = item.overall.metrics[bound.metric]
            checks.append(
                BaselineCheck(
                    metric=bound.metric,
                    kind=bound.kind,
                    limit=bound.limit,
                    observed=shown.mean,
                    n_docs=shown.n_docs,
                    n_samples=shown.n_samples,
                    within=None if shown.mean is None else bound.holds(shown.mean),
                )
            )
        reports.append(
            BaselineReport(adapter=item.engine, config=item.config, checks=tuple(checks))
        )
    return tuple(reports)


def oracle_report(context: RunContext, metrics: tuple[str, ...]) -> OracleReport:
    """The oracle row (decision D3) from ``oracle.jsonl`` (question Q119)."""
    try:
        records = read_oracle(context.layout)
    except OracleError as exc:
        raise ReportError(str(exc)) from exc
    except JsonlError as exc:
        raise ReportError(str(exc)) from exc
    foreign = [record for record in records if record.run_id != context.receipt.run_id]
    if foreign:
        raise ReportError(f"oracle record {tuple(foreign[0].key)} belongs to another run")
    try:
        (item,) = aggregate(context.docs, (ORACLE_ROW,), 1, metrics, records)
    except AggregationError as exc:
        raise ReportError(f"oracle.jsonl does not hold one record per document: {exc}") from exc
    checks: list[BaselineCheck] = []
    for bound in oracle_bounds(metrics):
        shown = item.overall.metrics[bound.metric]
        checks.append(
            BaselineCheck(
                metric=bound.metric,
                kind=bound.kind,
                limit=bound.limit,
                observed=shown.mean,
                n_docs=shown.n_docs,
                n_samples=shown.n_samples,
                within=None if shown.mean is None else bound.holds(shown.mean),
            )
        )
    return OracleReport(
        overall=item.overall,
        by_category=item.by_category,
        by_producer=item.by_producer,
        checks=tuple(checks),
    )


def metric_details(metrics: tuple[str, ...]) -> dict[str, MetricDetail]:
    """Each metric's family, direction and unit, from the scorer registry (S15-Q7)."""
    try:
        scorers = resolve(metrics)
    except UnknownMetricError as exc:
        raise ReportError(str(exc)) from exc
    return {
        scorer.name: MetricDetail(
            family=scorer.family.value,
            direction=scorer.direction.value,
            per="table" if scorer.per_table else "document",
        )
        for scorer in scorers
    }


def bootstrap_summary() -> BootstrapSummary:
    return BootstrapSummary(
        version=BOOTSTRAP_VERSION,
        resamples=BOOTSTRAP_RESAMPLES,
        seed=BOOTSTRAP_SEED,
        confidence=CONFIDENCE,
    )


def build_report(context: RunContext, scores: list[ScoreRecord]) -> Report:
    """Assemble the report model. Raises :class:`ReportError` on inconsistent inputs."""
    receipt = context.receipt
    if receipt.scoring is None:
        raise ReportError("the run has not been scored: run `docularity score` first")
    check_scores_match_attempts(context, scores)

    spec = context.spec.spec
    try:
        # Decision D4: the renderings of a tree are resampled together, so they must be one tree.
        check_trees(context.manifest.manifest.documents)
        aggregates = aggregate(
            context.docs, context.engines, spec.repetitions, spec.metrics, scores
        )
        pairwise = pairwise_differences(
            context.docs, context.engines, spec.repetitions, spec.metrics, scores
        )
    except AggregationError as exc:
        raise ReportError(str(exc)) from exc

    by_engine = {(entry.adapter, entry.config): entry for entry in receipt.engines}
    engines: list[EngineReport] = []
    for item in aggregates:
        pinned = by_engine.get((item.engine, item.config))
        if pinned is None:
            raise ReportError(f"receipt has no entry for engine {item.engine} ({item.config})")
        engines.append(
            EngineReport(
                adapter=item.engine,
                config=item.config,
                engine=pinned.engine,
                engine_version=pinned.engine_version,
                license=pinned.license,
                nondeterministic=pinned.nondeterministic,
                image_digest=pinned.image_digest,
                overall=item.overall,
                by_category=item.by_category,
                by_producer=item.by_producer,
            )
        )

    corpus = corpus_summary(context)
    return Report(
        schema_version=REPORT_SCHEMA_VERSION,
        run_id=receipt.run_id,
        spec_version=receipt.spec_version,
        policy_version=receipt.scoring.policy_version,
        metrics=spec.metrics,
        metric_details=metric_details(spec.metrics),
        repetitions=spec.repetitions,
        timeout_s=spec.timeout_s,
        corpus=corpus,
        engines=tuple(engines),
        pairwise=pairwise,
        baselines=baseline_reports(aggregates, spec.metrics),
        oracle=oracle_report(context, spec.metrics),
        bootstrap=bootstrap_summary(),
        receipt=receipt,
        known_limitations=known_limitations(
            corpus,
            receipt,
            spec.metrics,
            {
                item.engine: (item.overall.n_failed, item.overall.n_attempts)
                for item in aggregates
                if is_baseline(item.engine)
            },
            {
                item.engine: item.overall.n_unscorable
                for item in aggregates
                if is_baseline(item.engine)
            },
        ),
    )


def load_scores(context: RunContext) -> list[ScoreRecord]:
    path = context.layout.scores
    try:
        if not path.exists():
            raise ReportError("the run has not been scored: run `docularity score` first")
        return read_scores(path)
    except JsonlError as exc:
        raise ReportError(str(exc)) from exc
    except OSError as exc:
        raise ReportError(f"{path} cannot be read: {describe_error(exc)}") from exc


def report_files(report: Report) -> tuple[str, str]:
    """The exact contents of ``report.json`` and ``report.md`` for a report."""
    return pretty_json(report), render_markdown(report)


def report_run(run_dir: Path, *, corpus_manifest: Path | None = None) -> ReportOutcome:
    """Write ``report.json`` and ``report.md`` for a scored run."""
    try:
        context = load_run(run_dir, corpus_manifest=corpus_manifest)
    except RunLoadError as exc:
        raise ReportError(str(exc)) from exc
    report = build_report(context, load_scores(context))
    as_json, as_markdown = report_files(report)
    write_text_atomic(context.layout.report_json, as_json)
    write_text_atomic(context.layout.report_md, as_markdown)
    return ReportOutcome(run_dir=context.layout.root, report=report)
