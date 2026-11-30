"""Scoring a run: attempts, stored outputs and ground truth -> ``scores.jsonl``.

Every attempt gets a score record, failed ones included (they score 0). Scoring
refuses to proceed if anything it reads does not match its pin: a missing or
duplicated attempt, a ground-truth file whose hash differs from the manifest, or
a stored output whose hash differs from the attempt record.
"""

from __future__ import annotations

import platform
import unicodedata
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from importlib import metadata
from pathlib import Path

from pydantic import ValidationError

from docularity.adapters.contract import OK_STATUS, parse_result
from docularity.canonical import sha256_bytes, sha256_text
from docularity.corpus.tree import DocTree
from docularity.jsonl import MAX_DOCUMENT_BYTES, FileReadError, read_regular_file, write_records
from docularity.runner.attempts import AttemptRecord
from docularity.runner.context import RunContext, RunLoadError, load_run
from docularity.runner.execute import MAX_RESULT_BYTES
from docularity.runner.host import harness_version
from docularity.runner.receipt import ScoringEnvironment, ScoringReceipt, write_receipt
from docularity.scoring.candidate import Candidate, project_markdown
from docularity.scoring.html_dom import ProjectionError
from docularity.scoring.records import MetricScore, ScoreRecord
from docularity.scoring.reference import Reference, build_reference
from docularity.scoring.registry import (
    UnknownMetricError,
    component_versions,
    resolve,
    score_failure,
    score_output,
    scorer_versions,
)
from docularity.versions import POLICY_VERSION


class ScoreError(Exception):
    """The run cannot be scored as it stands."""


@dataclass(frozen=True)
class ScoreOutcome:
    run_dir: Path
    n_records: int
    n_failed: int


def check_attempts_complete(context: RunContext) -> None:
    """Raise unless the attempt log holds exactly engines x documents x repetitions."""
    expected = context.expected_keys
    counts = Counter(attempt.key for attempt in context.attempts)
    missing = [key for key in expected if key not in counts]
    duplicated = sorted(key for key, count in counts.items() if count > 1)
    unexpected = sorted(set(counts) - set(expected))
    problems: list[str] = []
    if missing:
        problems.append(f"{len(missing)} missing (e.g. {tuple(missing[0])})")
    if duplicated:
        problems.append(f"{len(duplicated)} duplicated (e.g. {tuple(duplicated[0])})")
    if unexpected:
        problems.append(f"{len(unexpected)} unexpected (e.g. {tuple(unexpected[0])})")
    if problems:
        raise ScoreError("attempt log is not complete: " + "; ".join(problems))


def _stored(path: Path, what: str, limit: int) -> bytes:
    """The bytes of a file scoring depends on, which must be a regular file within ``limit``.

    These files are read again long after they were written, from directories
    that may have changed since, so nothing is assumed about what is there now.
    """
    try:
        data = read_regular_file(path, limit=limit)
    except FileReadError as exc:
        raise ScoreError(f"{what} cannot be read: {exc}") from exc
    if data is None:
        raise ScoreError(f"{what} is missing: {path}")
    return data


def load_references(context: RunContext) -> dict[str, Reference]:
    """Build the reference views of every document, checking each ground-truth pin."""
    references: dict[str, Reference] = {}
    for entry in context.manifest.manifest.documents:
        path = context.manifest.gt_path(entry)
        data = _stored(path, f"ground truth of {entry.id}", MAX_DOCUMENT_BYTES)
        if sha256_bytes(data) != entry.gt_sha256:
            raise ScoreError(f"ground truth of {entry.id} does not match its manifest hash")
        try:
            tree = DocTree.model_validate_json(data)
        except ValidationError as exc:
            raise ScoreError(f"ground truth of {entry.id} is not a valid tree: {exc}") from exc
        references[entry.id] = build_reference(tree)
    return references


def read_output(context: RunContext, attempt: AttemptRecord) -> str:
    """The Markdown an ok attempt produced, checked against the hash in its record."""
    path = context.layout.result_file(attempt.key)
    data = _stored(path, f"stored output of {tuple(attempt.key)}", MAX_RESULT_BYTES)
    try:
        result = parse_result(data)
    except ValueError as exc:
        raise ScoreError(f"stored output of {tuple(attempt.key)} is invalid: {exc}") from exc
    if result.output is None or sha256_text(result.output.content) != attempt.output_sha256:
        raise ScoreError(
            f"stored output of {tuple(attempt.key)} does not match the hash in its attempt record"
        )
    return result.output.content


def _guarded[T](attempt: AttemptRecord, step: Callable[[], T]) -> T:
    """Run one step of scoring an output, turning any failure into a refusal that names the attempt.

    An output the scorers cannot interpret, or cannot compare within their
    limits, is never scored on a guess and never dropped: scoring stops, loudly,
    until the cause is resolved. That includes failures nobody anticipated, so
    that no parser error surfaces as a traceback.
    """
    try:
        return step()
    except ProjectionError as exc:
        raise ScoreError(
            f"output of {tuple(attempt.key)} cannot be interpreted by the scorers: {exc}"
        ) from exc
    except Exception as exc:
        raise ScoreError(
            f"the scorers failed on the output of {tuple(attempt.key)} "
            f"({type(exc).__name__}: {exc}); this is a defect in docularity, not in the engine"
        ) from exc


def compute_scores(context: RunContext) -> list[ScoreRecord]:
    """Score every attempt of a run, in run-spec order. Writes nothing."""
    metrics = context.spec.spec.metrics
    try:
        resolve(metrics)
    except UnknownMetricError as exc:
        raise ScoreError(str(exc)) from exc
    check_attempts_complete(context)
    references = load_references(context)
    by_key = {attempt.key: attempt for attempt in context.attempts}

    candidates: dict[str, Candidate] = {}
    records: list[ScoreRecord] = []
    for key in context.expected_keys:
        attempt = by_key[key]
        reference = references[attempt.doc_id]
        scores: dict[str, MetricScore]
        if attempt.status == OK_STATUS:
            content = read_output(context, attempt)
            digest = sha256_text(content)
            if digest not in candidates:
                candidates[digest] = _guarded(attempt, partial(project_markdown, content))
            scores = _guarded(
                attempt, partial(score_output, metrics, reference, candidates[digest])
            )
        else:
            scores = score_failure(metrics, reference)
        records.append(
            ScoreRecord(
                run_id=attempt.run_id,
                engine=attempt.engine,
                config=attempt.config,
                doc_id=attempt.doc_id,
                repetition=attempt.repetition,
                status=attempt.status,
                metrics=scores,
            )
        )
    return records


#: Distributions whose behaviour the scores depend on.
SCORING_PACKAGES: tuple[str, ...] = ("html5lib", "markdown-it-py", "mdit-py-plugins")


def scoring_environment() -> ScoringEnvironment:
    """The interpreter and parser versions the scorers run on right now."""
    return ScoringEnvironment(
        python=platform.python_version(),
        unicode_data=unicodedata.unidata_version,
        packages={name: metadata.version(name) for name in SCORING_PACKAGES},
    )


def scoring_receipt(context: RunContext, repo: Path | None) -> ScoringReceipt:
    return ScoringReceipt(
        harness=harness_version(repo),
        policy_version=POLICY_VERSION,
        scorer_versions=scorer_versions(context.spec.spec.metrics),
        component_versions=component_versions(),
        environment=scoring_environment(),
    )


def score_run(
    run_dir: Path, *, corpus_manifest: Path | None = None, repo: Path | None = None
) -> ScoreOutcome:
    """Score a completed run. Writes ``scores.jsonl`` and the receipt's scoring part."""
    try:
        context = load_run(run_dir, corpus_manifest=corpus_manifest)
    except RunLoadError as exc:
        raise ScoreError(str(exc)) from exc
    records = compute_scores(context)
    write_records(context.layout.scores, records)
    receipt = context.receipt.model_copy(update={"scoring": scoring_receipt(context, repo)})
    write_receipt(context.layout.receipt, receipt)
    return ScoreOutcome(
        run_dir=context.layout.root,
        n_records=len(records),
        n_failed=sum(1 for record in records if record.status != OK_STATUS),
    )
