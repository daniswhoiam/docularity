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

from docularity.canonical import pretty_json, write_text_atomic
from docularity.jsonl import JsonlError, describe_error
from docularity.report.limitations import known_limitations
from docularity.report.markdown import render_markdown
from docularity.report.model import CorpusSummary, EngineReport, Report
from docularity.runner.context import RunContext, RunLoadError, load_run
from docularity.scoring.aggregate import AggregationError, aggregate
from docularity.scoring.records import ScoreRecord, read_scores
from docularity.versions import REPORT_SCHEMA_VERSION


class ReportError(Exception):
    """The run cannot be reported on as it stands."""


@dataclass(frozen=True)
class ReportOutcome:
    run_dir: Path
    report: Report


def check_scores_match_attempts(context: RunContext, scores: list[ScoreRecord]) -> None:
    """Raise unless every attempt has exactly one score record with the same outcome."""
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
        if record.status != attempt.status:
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


def build_report(context: RunContext, scores: list[ScoreRecord]) -> Report:
    """Assemble the report model. Raises :class:`ReportError` on inconsistent inputs."""
    receipt = context.receipt
    if receipt.scoring is None:
        raise ReportError("the run has not been scored: run `docularity score` first")
    check_scores_match_attempts(context, scores)

    spec = context.spec.spec
    try:
        aggregates = aggregate(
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
            )
        )

    corpus = corpus_summary(context)
    return Report(
        schema_version=REPORT_SCHEMA_VERSION,
        run_id=receipt.run_id,
        spec_version=receipt.spec_version,
        policy_version=receipt.scoring.policy_version,
        metrics=spec.metrics,
        repetitions=spec.repetitions,
        timeout_s=spec.timeout_s,
        corpus=corpus,
        engines=tuple(engines),
        receipt=receipt,
        known_limitations=known_limitations(corpus, receipt),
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
