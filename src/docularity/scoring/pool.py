"""Scoring outputs document by document, on one process or on several (ADR 0036).

Scoring an output is a function of three things: the ground-truth tree, the
output's text and the metrics. Nothing else enters it, so documents can be scored
in any order and in separate processes, and the scores are the same. This module
is that function, :func:`score_document`, and the one place that decides where
it runs, :func:`score_documents`.

What holds for any number of processes:

- **Same results, same order.** :func:`score_documents` returns one result per
  task, in the order of the tasks. Its callers build their records from those
  results in the order they always had, so ``scores.jsonl`` and ``oracle.jsonl``
  are the same bytes for one process and for many. A test compares them.
- **Nothing is dropped and nothing is guessed.** Every task is scored. A stored
  output that cannot be read, and a failure of the scorers, come back as values
  that name the output; the caller turns the first of them, in its own order,
  into the error it always raised. A worker process that dies is
  :class:`WorkerLostError`, never a missing score.
- **No state is shared.** A task carries everything its document needs. A worker
  process is started fresh (``spawn``, the default on macOS and Windows and the
  safe choice elsewhere: the Python documentation calls forking a process that
  has threads "problematic"), reads no global set by its parent, and keeps
  nothing between tasks.

One task is one document with all its outputs, so that the reference views of a
tree, the most expensive thing the outputs of a document share, are built once.
"""

from __future__ import annotations

import multiprocessing
import os
import warnings
from collections.abc import Callable, Sequence
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from docularity.adapters.contract import parse_result
from docularity.canonical import sha256_text
from docularity.corpus.tree import DocTree
from docularity.jsonl import FileReadError, read_regular_file
from docularity.runner.execute import MAX_RESULT_BYTES
from docularity.scoring.candidate import Candidate, project_markdown
from docularity.scoring.html_dom import ProjectionError
from docularity.scoring.records import MetricScore
from docularity.scoring.reference import Reference, build_reference
from docularity.scoring.registry import score_failure, score_output

#: A worker process is started only for this many documents or more. Starting one costs
#: about as much as scoring a few documents, so a small run is scored in the calling process.
DOCUMENTS_PER_WORKER: Final = 4


class OutputReadError(Exception):
    """A stored output cannot be read as it stands; the message names it."""


class WorkerLostError(Exception):
    """A scoring process stopped without returning its results. No score was produced."""


@dataclass(frozen=True, slots=True)
class StoredOutput:
    """The ``result.json`` of an ``ok`` attempt, to be read and held to its attempt record."""

    path: Path
    sha256: str
    """The hash of the output's content, as the attempt record states it."""
    what: str
    """How error messages name the output."""


@dataclass(frozen=True, slots=True)
class GivenOutput:
    """An output whose content the caller already holds."""

    content: str


#: What to score for one attempt: a stored output, a given one, or nothing (``None``, a
#: failed attempt, which scores each metric's worst value wherever the metric applies).
type Source = StoredOutput | GivenOutput | None


@dataclass(frozen=True, slots=True)
class DocumentTask:
    """One document's ground truth and everything to be scored against it."""

    tree: DocTree
    metrics: tuple[str, ...]
    sources: tuple[Source, ...]


@dataclass(frozen=True, slots=True)
class Scored:
    """The scores of one source."""

    scores: dict[str, MetricScore]
    limit: str | None = None
    """Set when the output exceeds a published output limit: which one. The scores are
    then those of a failure, and the caller records the attempt as ``unscorable``."""


@dataclass(frozen=True, slots=True)
class Unreadable:
    """A stored output could not be read or does not match its attempt record."""

    message: str


@dataclass(frozen=True, slots=True)
class Defect:
    """The scorers raised something other than a published limit: a defect of docularity."""

    kind: str
    """The exception's type name."""
    text: str
    """The exception's message."""


type Outcome = Scored | Unreadable | Defect


@dataclass(frozen=True, slots=True)
class DocumentResult:
    """What came of one :class:`DocumentTask`."""

    outcomes: tuple[Outcome, ...]
    """One per source, in the order of the task's sources."""
    reference_defect: Defect | None = None
    """Set when the reference views of the tree could not be built; ``outcomes`` is then
    empty."""


def read_stored_output(source: StoredOutput) -> str:
    """The Markdown an ``ok`` attempt produced, checked against the hash in its record.

    Raises :class:`OutputReadError`. The file is read long after it was written, from a
    directory that may have changed since, so nothing is assumed about what is there now.
    """
    try:
        data = read_regular_file(source.path, limit=MAX_RESULT_BYTES)
    except FileReadError as exc:
        raise OutputReadError(f"{source.what} cannot be read: {exc}") from exc
    if data is None:
        raise OutputReadError(f"{source.what} is missing: {source.path}")
    try:
        result = parse_result(data)
    except ValueError as exc:
        raise OutputReadError(f"{source.what} is invalid: {exc}") from exc
    if result.output is None or sha256_text(result.output.content) != source.sha256:
        raise OutputReadError(f"{source.what} does not match the hash in its attempt record")
    return result.output.content


def score_document(task: DocumentTask) -> DocumentResult:
    """Score every source of one document. Never raises for a reason the result can state.

    An output beyond a published output limit is scored as a failure and says which
    limit (ADR 0022, decision B4). The scorers raise :class:`ProjectionError` exactly
    there, and nowhere else. Anything else they raise is a defect of docularity: it is
    never charged to the engine, never scored on a guess and never dropped; it comes
    back as a :class:`Defect` for the caller to stop on.
    """
    try:
        reference = build_reference(task.tree)
    except Exception as exc:
        return DocumentResult(outcomes=(), reference_defect=_defect(exc))
    # Output hash -> its projection, or which limit it exceeds. Repetitions of a
    # deterministic engine write the same output, which is projected once.
    projections: dict[str, Candidate | str] = {}
    return DocumentResult(
        outcomes=tuple(
            _score_source(task.metrics, reference, source, projections) for source in task.sources
        )
    )


def _score_source(
    metrics: tuple[str, ...],
    reference: Reference,
    source: Source,
    projections: dict[str, Candidate | str],
) -> Outcome:
    try:
        if source is None:
            return Scored(scores=score_failure(metrics, reference))
        if isinstance(source, StoredOutput):
            try:
                content = read_stored_output(source)
            except OutputReadError as exc:
                return Unreadable(message=str(exc))
        else:
            content = source.content
        digest = sha256_text(content)
        try:
            if digest not in projections:
                projections[digest] = project_markdown(content)
            candidate = projections[digest]
            if isinstance(candidate, str):
                return Scored(scores=score_failure(metrics, reference), limit=candidate)
            return Scored(scores=score_output(metrics, reference, candidate))
        except ProjectionError as exc:
            if digest not in projections:
                projections[digest] = str(exc)
            # Decision B4: scored at each metric's worst value wherever it applies, and kept.
            return Scored(scores=score_failure(metrics, reference), limit=str(exc))
    except Exception as exc:
        return _defect(exc)


def _defect(exc: Exception) -> Defect:
    return Defect(kind=type(exc).__name__, text=str(exc))


def default_jobs() -> int:
    """How many processes the command line uses when it is not told: one per processor."""
    return os.cpu_count() or 1


def worker_count(jobs: int, documents: int) -> int:
    """How many processes score ``documents`` documents when ``jobs`` are allowed.

    At most ``jobs``, and at most one per :data:`DOCUMENTS_PER_WORKER` documents. One
    means the calling process scores them itself.
    """
    if jobs < 1:
        raise ValueError(f"jobs must be at least 1, got {jobs}")
    return max(1, min(jobs, documents // DOCUMENTS_PER_WORKER))


def score_documents(
    tasks: Sequence[DocumentTask],
    *,
    jobs: int = 1,
    score: Callable[[DocumentTask], DocumentResult] = score_document,
) -> list[DocumentResult]:
    """Score every task, on up to ``jobs`` processes. One result per task, in task order.

    With one process (see :func:`worker_count`) the tasks are scored here, one after the
    other. With several, each is scored in a fresh worker process; the results are the
    same, because a task holds everything its scores depend on. Every task is scored
    before anything is returned, whatever the others gave, so what a caller sees does not
    depend on which process finished first.

    Several processes need the program's main module to be importable without side
    effects (a script must guard its body with ``if __name__ == "__main__"``), as
    ``multiprocessing`` requires of every program that starts processes afresh.

    ``score`` is :func:`score_document`; the tests replace it to break a worker.

    Where the system does not let a program start worker processes at all (a sandbox
    without semaphores, for one), the tasks are scored here instead, with a warning that
    says so. The results are the same, so nothing but time is lost.

    Raises :class:`WorkerLostError` if a worker process stops without an answer (killed,
    or out of memory): no result is returned then, not even those that were finished.
    """
    workers = worker_count(jobs, len(tasks))
    if workers < 2:
        return [score(task) for task in tasks]
    try:
        executor = ProcessPoolExecutor(
            max_workers=workers, mp_context=multiprocessing.get_context("spawn")
        )
    except (OSError, NotImplementedError) as exc:
        warnings.warn(
            f"scoring in one process: this system does not let docularity start worker "
            f"processes ({type(exc).__name__}: {exc}). The scores are the same.",
            RuntimeWarning,
            stacklevel=2,
        )
        return [score(task) for task in tasks]
    try:
        with executor as pool:
            return list(pool.map(score, tasks))
    except BrokenProcessPool as exc:
        raise WorkerLostError(
            f"a scoring process stopped before it returned its scores ({exc}); "
            "nothing was scored. Run it again; with --jobs 1 every document is scored "
            "in one process"
        ) from exc
