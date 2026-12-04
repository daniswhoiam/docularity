"""Scoring a run: attempts, stored outputs and ground truth -> ``scores.jsonl``.

It also writes the oracle row (decision D3; :mod:`docularity.scoring.oracle`) to
``oracle.jsonl``: every document's reference rendering, scored the same way.

Every attempt gets a score record, failed ones included (they score 0). Scoring
refuses to proceed if anything it reads does not match its pin: a missing or
duplicated attempt, a ground-truth file whose hash differs from the manifest, or
a stored output whose hash differs from the attempt record.

An ``ok`` output that exceeds a published output limit
(:mod:`docularity.adapters.limits`) is ``unscorable`` (SPEC 3.3; ADR 0022,
decision B4): its score record carries that status and 0 on every metric that
applies, and its attempt record is left as the runner wrote it. Only a published
limit does that. Anything else the scorers raise is a defect of docularity, and
scoring stops instead of charging it to the engine.
"""

from __future__ import annotations

import platform
import unicodedata
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import partial
from importlib import metadata
from pathlib import Path

from pydantic import ValidationError

from docularity.adapters.contract import OK_STATUS, UNSCORABLE_STATUS, ScoreStatus, parse_result
from docularity.canonical import sha256_bytes, sha256_text
from docularity.corpus.tree import DocTree
from docularity.jsonl import MAX_DOCUMENT_BYTES, FileReadError, read_regular_file, write_records
from docularity.runner.attempts import AttemptKey, AttemptRecord
from docularity.runner.context import RunContext, RunLoadError, load_run
from docularity.runner.execute import MAX_RESULT_BYTES
from docularity.runner.host import harness_version
from docularity.runner.receipt import ScoringEnvironment, ScoringReceipt, write_receipt
from docularity.scoring.candidate import Candidate, project_markdown
from docularity.scoring.html_dom import ProjectionError
from docularity.scoring.oracle import OracleError, compute_oracle, write_oracle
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
class Unscorable:
    """An attempt whose output exceeds a published output limit, and why."""

    key: AttemptKey
    limit: str
    """What the scorers said about the limit the output exceeds."""


@dataclass(frozen=True)
class ScoreOutcome:
    run_dir: Path
    n_records: int
    n_failed: int
    """Attempts the runner recorded as failed: every status but ``ok``."""
    unscorable: tuple[Unscorable, ...] = ()
    """``ok`` attempts whose output exceeds a published output limit."""
    oracle: tuple[ScoreRecord, ...] = ()
    """The oracle row's records, as written to ``oracle.jsonl`` (decision D3)."""

    @property
    def n_unscorable(self) -> int:
        return len(self.unscorable)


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


def load_trees(context: RunContext) -> dict[str, DocTree]:
    """The ground-truth tree of every document, checking each ground-truth pin."""
    trees: dict[str, DocTree] = {}
    for entry in context.manifest.manifest.documents:
        path = context.manifest.gt_path(entry)
        data = _stored(path, f"ground truth of {entry.id}", MAX_DOCUMENT_BYTES)
        if sha256_bytes(data) != entry.gt_sha256:
            raise ScoreError(f"ground truth of {entry.id} does not match its manifest hash")
        try:
            trees[entry.id] = DocTree.model_validate_json(data)
        except ValidationError as exc:
            raise ScoreError(f"ground truth of {entry.id} is not a valid tree: {exc}") from exc
    return trees


def load_references(context: RunContext) -> dict[str, Reference]:
    """Build the reference views of every document, checking each ground-truth pin."""
    return {doc_id: build_reference(tree) for doc_id, tree in load_trees(context).items()}


def compute_oracle_scores(
    context: RunContext, metrics: Sequence[str] | None = None
) -> list[ScoreRecord]:
    """The oracle row's records (decision D3): every document's reference rendering, wrapped
    in a ``result.json``, read by the runner's reader and scored. Writes nothing.

    ``metrics`` are those of the run spec unless given. A failure of the scorers on a
    reference rendering is a defect of docularity, as for an attempt: scoring stops.
    """
    wanted = context.spec.spec.metrics if metrics is None else tuple(metrics)
    try:
        resolve(wanted)
    except UnknownMetricError as exc:
        raise ScoreError(str(exc)) from exc
    trees = load_trees(context)
    try:
        return compute_oracle(context.state.run_id, context.docs, trees, wanted)
    except OracleError as exc:
        raise ScoreError(f"the oracle cannot be scored: {exc}") from exc
    except Exception as exc:
        raise ScoreError(
            f"the scorers failed on the reference rendering of a ground truth "
            f"({type(exc).__name__}: {exc}); this is a defect in docularity"
        ) from exc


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


class _PastALimitError(Exception):
    """The output exceeds a published output limit; the message says which."""


def _guarded[T](attempt: AttemptRecord, step: Callable[[], T]) -> T:
    """Run one step of scoring an output.

    An output beyond a published output limit raises :class:`_PastALimitError`, and
    the attempt becomes ``unscorable`` (ADR 0022, decision B4). The scorers
    raise :class:`ProjectionError` exactly there, and nowhere else (a test
    holds every place that raises it to a published limit). Any other failure,
    including one nobody anticipated, is a defect in docularity: it is never
    charged to the engine, never scored on a guess and never dropped. Scoring
    stops, loudly and naming the attempt, until the cause is resolved.
    """
    try:
        return step()
    except ProjectionError as exc:
        raise _PastALimitError(str(exc)) from exc
    except Exception as exc:
        raise ScoreError(
            f"the scorers failed on the output of {tuple(attempt.key)} "
            f"({type(exc).__name__}: {exc}); this is a defect in docularity, not in the engine"
        ) from exc


def compute_scores(context: RunContext) -> list[ScoreRecord]:
    """Score every attempt of a run, in run-spec order. Writes nothing."""
    return _score_attempts(context)[0]


def _score_attempts(context: RunContext) -> tuple[list[ScoreRecord], list[Unscorable]]:
    metrics = context.spec.spec.metrics
    try:
        resolve(metrics)
    except UnknownMetricError as exc:
        raise ScoreError(str(exc)) from exc
    check_attempts_complete(context)
    references = load_references(context)
    by_key = {attempt.key: attempt for attempt in context.attempts}

    #: Output hash -> its projection, or why it exceeds a limit.
    candidates: dict[str, Candidate | _PastALimitError] = {}
    records: list[ScoreRecord] = []
    unscorable: list[Unscorable] = []
    for key in context.expected_keys:
        attempt = by_key[key]
        reference = references[attempt.doc_id]
        scores: dict[str, MetricScore]
        status: ScoreStatus = attempt.status
        if attempt.status == OK_STATUS:
            content = read_output(context, attempt)
            digest = sha256_text(content)
            if digest not in candidates:
                try:
                    candidates[digest] = _guarded(attempt, partial(project_markdown, content))
                except _PastALimitError as exc:
                    candidates[digest] = exc
            try:
                candidate = candidates[digest]
                if isinstance(candidate, _PastALimitError):
                    raise candidate
                scores = _guarded(attempt, partial(score_output, metrics, reference, candidate))
            except _PastALimitError as exc:
                # Decision B4: scored 0 wherever a metric applies, and kept.
                status = UNSCORABLE_STATUS
                scores = score_failure(metrics, reference)
                unscorable.append(Unscorable(key=key, limit=str(exc)))
        else:
            scores = score_failure(metrics, reference)
        records.append(
            ScoreRecord(
                run_id=attempt.run_id,
                engine=attempt.engine,
                config=attempt.config,
                doc_id=attempt.doc_id,
                repetition=attempt.repetition,
                status=status,
                metrics=scores,
            )
        )
    return records, unscorable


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
    records, unscorable = _score_attempts(context)
    oracle = compute_oracle_scores(context)
    write_records(context.layout.scores, records)
    # Question Q119, decided (a): the oracle's records go to a file of their own.
    write_oracle(context.layout, oracle)
    receipt = context.receipt.model_copy(update={"scoring": scoring_receipt(context, repo)})
    write_receipt(context.layout.receipt, receipt)
    return ScoreOutcome(
        run_dir=context.layout.root,
        n_records=len(records),
        n_failed=sum(1 for attempt in context.attempts if attempt.status != OK_STATUS),
        unscorable=tuple(unscorable),
        oracle=tuple(oracle),
    )
