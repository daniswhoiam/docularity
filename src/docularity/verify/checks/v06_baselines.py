"""V6, baselines (SPEC 3.8).

    "Baselines are within their bounds."

SPEC 3.7 adds: "If a baseline leaves its bounds, the scorers are suspect and
verify fails." The two baselines are instruments for the scorers, with the
bounds of :mod:`docularity.baselines`: ``empty`` outputs nothing and scores at
most 0.01 on every metric; ``raw-text`` dumps the plain text and scores at least
0.9 on text_f1, at most 0.1 on heading_f1 and at most 0 on table_cell_f1. The
check:

1. **Both baselines ran.** The run spec lists ``empty`` and ``raw-text``, each
   with config ``default``.
2. **Every bound can be measured.** The run spec names every metric SPEC 3.7
   bounds a baseline on: every registered metric for ``empty``, and text_f1,
   heading_f1 and table_cell_f1 for ``raw-text``.
3. **The baselines ran cleanly.** Every attempt of every engine whose adapter
   is a baseline (in any config) is recorded once and succeeded: a failed
   attempt scores 0 without any scorer running, so it says nothing about the
   scorers. Every attempt of ``empty`` output the empty string, which is what
   "outputs nothing" means.
4. **Every attempt is scored**, by exactly one score record that has a score
   for every bounded metric.
5. **The bounds hold.** Each bound is judged on the baseline's overall mean,
   computed here from ``attempts.jsonl`` and ``scores.jsonl``: a document's
   score is the mean over its repetitions, with a failed attempt (and anything
   point 3 or 4 finds) at 0; the mean is over the documents the metric applies
   to, in manifest order, with :func:`math.fsum`. Whether a metric applies to a
   document is what the score records of all engines say; records that
   disagree are a finding, and the document then counts as one the metric
   applies to. A metric that applies to no document leaves nothing to judge.
6. **The report agrees.** If ``report.json`` can be read, none of its baseline
   rows says that a bound holds which is found violated here.

The aggregation is written here, on purpose not shared with the report builder
or with V4: the verdict comes from the scores, not from what the report says
about them. Only bounds on registered metrics are judged; a metric without a
scorer cannot have been scored (V5).

Not checked here: whether the stored scores are right. V6 judges the scores as
stored, so a score edited back under its bound passes here; V4 scores the
stored outputs again and recomputes the report's baseline rows. Nor whether the
adapters that ran under the names ``empty`` and ``raw-text`` are the harness's
own baselines (ADR 0009): which images ran is V2's question.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Final

from docularity.adapters.contract import DEFAULT_CONFIG, OK_STATUS
from docularity.baselines import (
    BASELINE_ADAPTERS,
    EMPTY,
    RAW_TEXT,
    Bound,
    baseline_bounds,
    is_baseline,
)
from docularity.canonical import sha256_text
from docularity.report.model import Report
from docularity.runner.attempts import AttemptKey, AttemptRecord
from docularity.scoring.aggregate import DocRef, EngineKey
from docularity.scoring.records import ScoreRecord
from docularity.scoring.registry import SCORERS
from docularity.verify.checks import Outcome
from docularity.verify.context import UnavailableError, VerifyContext, describe
from docularity.verify.model import summarize

#: The output hash of an attempt that output nothing.
EMPTY_OUTPUT_SHA256: Final = sha256_text("")

#: What each baseline does (SPEC 3.7, "Expected behavior").
_BEHAVIOUR: Final[Mapping[str, str]] = {
    EMPTY: "outputs nothing",
    RAW_TEXT: "dumps the plain text without any structure",
}


@dataclass(frozen=True)
class _Violation:
    engine: EngineKey
    bound: Bound
    observed: float
    n_docs: int
    """The documents the mean is taken over: those the metric applies to."""


@dataclass
class _Judgement:
    findings: list[str] = field(default_factory=list[str])
    violations: list[_Violation] = field(default_factory=list[_Violation])
    judged: int = 0
    nothing_to_judge: list[str] = field(default_factory=list[str])


def check(context: VerifyContext) -> Outcome:
    outcome = Outcome()
    reasons: list[str] = []

    def load[T](accessor: Callable[[], T]) -> T | None:
        try:
            return accessor()
        except UnavailableError as exc:
            reasons.append(str(exc))
            return None

    spec = load(context.spec)
    manifest = load(context.manifest)
    attempts = load(context.attempts)
    scores = load(context.scores)
    outcome.findings.extend(
        f"cannot judge the baselines: {reason}" for reason in dict.fromkeys(reasons)
    )
    if spec is None:
        return outcome

    engines = context.engines()
    metrics = spec.spec.metrics
    baselines = [engine for engine in engines if is_baseline(engine.engine)]
    names = ", ".join(f"{engine.engine}/{engine.config}" for engine in baselines) or "none"
    outcome.findings.extend(_presence(engines))
    outcome.findings.extend(_measurability(metrics))
    if manifest is None or attempts is None or scores is None:
        outcome.checked = f"baselines in the run: {names}; their bounds could not be judged"
        return outcome

    docs = context.docs()
    repetitions = spec.spec.repetitions
    judgement = _judge(baselines, docs, repetitions, metrics, attempts, scores)
    outcome.findings.extend(judgement.findings)
    outcome.findings.extend(_verdict(violation) for violation in judgement.violations)
    try:
        report = context.report()
    except UnavailableError:
        report = None
    if report is not None:
        outcome.findings.extend(_contradictions(report, judgement.violations))

    outcome.checked = (
        f"baselines in the run: {names}; {judgement.judged} bound(s) judged on "
        f"{len(docs)} document(s) x {repetitions} repetition(s)"
    )
    if judgement.nothing_to_judge:
        outcome.checked += (
            f"; nothing to judge (the metric applies to no document) for "
            f"{', '.join(judgement.nothing_to_judge)}"
        )
    return outcome


def _bounds_text(bounds: Sequence[Bound]) -> str:
    return ", ".join(f"{bound.metric} {bound.kind} {bound.limit:g}" for bound in bounds)


def _presence(engines: Sequence[EngineKey]) -> list[str]:
    """Rule 1: both baselines of SPEC 3.7 are engines of the run, in their default config."""
    return [
        f"the run has no {adapter} baseline (adapter {adapter}, config {DEFAULT_CONFIG}): it "
        f"{_BEHAVIOUR[adapter]}, and would have shown whether the scorers keep such output "
        f"within {_bounds_text(baseline_bounds(adapter, tuple(SCORERS)))} (SPEC 3.7)"
        for adapter in BASELINE_ADAPTERS
        if EngineKey(adapter, DEFAULT_CONFIG) not in engines
    ]


def _measurability(metrics: Sequence[str]) -> list[str]:
    """Rule 2: the run spec names every metric a baseline is bounded on."""
    findings: list[str] = []
    for adapter in BASELINE_ADAPTERS:
        missing = [
            bound.metric
            for bound in baseline_bounds(adapter, tuple(SCORERS))
            if bound.metric not in metrics
        ]
        if missing:
            findings.append(
                f"the run spec leaves out {', '.join(missing)}, on which SPEC 3.7 bounds the "
                f"{adapter} baseline: those bounds cannot be judged"
            )
    return findings


def _applicability(
    docs: Sequence[DocRef], metrics: Sequence[str], scores: Sequence[ScoreRecord]
) -> tuple[dict[tuple[str, str], bool], list[str]]:
    """Whether each metric applies to each document, and where the records disagree.

    Applicability is a property of the document, the same for every engine, so
    the records of every engine are consulted. A metric applies unless every
    record says it does not: one record cannot take a document out of a mean.
    """
    wanted = {doc.doc_id for doc in docs}
    said: dict[tuple[str, str], set[bool]] = {}
    for record in scores:
        if record.doc_id not in wanted:
            continue
        for metric in metrics:
            score = record.metrics.get(metric)
            if score is not None:
                said.setdefault((record.doc_id, metric), set()).add(score.applicable)
    applies = {
        (doc.doc_id, metric): said.get((doc.doc_id, metric)) != {False}
        for doc in docs
        for metric in metrics
    }
    disputed = [
        f"{doc.doc_id} ({metric})"
        for doc in docs
        for metric in metrics
        if len(said.get((doc.doc_id, metric), ())) > 1
    ]
    return applies, disputed


def _judge(
    baselines: Sequence[EngineKey],
    docs: Sequence[DocRef],
    repetitions: int,
    metrics: Sequence[str],
    attempts: Sequence[AttemptRecord],
    scores: Sequence[ScoreRecord],
) -> _Judgement:
    """Rules 3 to 5 for every baseline engine of the run."""
    judgement = _Judgement()
    members = set(baselines)
    attempts_of: dict[AttemptKey, list[AttemptRecord]] = {}
    for attempt in attempts:
        if EngineKey(attempt.engine, attempt.config) in members:
            attempts_of.setdefault(attempt.key, []).append(attempt)
    scores_of: dict[AttemptKey, list[ScoreRecord]] = {}
    for record in scores:
        if EngineKey(record.engine, record.config) in members:
            scores_of.setdefault(record.key, []).append(record)

    bounded = sorted(
        {
            bound.metric
            for engine in baselines
            for bound in baseline_bounds(engine.engine, metrics)
            if bound.metric in SCORERS
        }
    )
    applies, disputed = _applicability(docs, bounded, scores)
    if disputed:
        judgement.findings.append(
            summarize(
                "document(s) on which the score records disagree whether a bounded metric "
                "applies (counted as applying)",
                disputed,
            )
        )

    for engine in baselines:
        bounds = [
            bound for bound in baseline_bounds(engine.engine, metrics) if bound.metric in SCORERS
        ]
        keys = [
            AttemptKey(engine.engine, engine.config, doc.doc_id, repetition)
            for doc in docs
            for repetition in range(repetitions)
        ]
        judgement.findings.extend(
            _cleanliness(engine, keys, attempts_of, scores_of, [b.metric for b in bounds])
        )

        for bound in bounds:
            documents = [
                math.fsum(
                    _repetition_score(
                        AttemptKey(engine.engine, engine.config, doc.doc_id, repetition),
                        bound.metric,
                        attempts_of,
                        scores_of,
                    )
                    for repetition in range(repetitions)
                )
                / repetitions
                for doc in docs
                if applies[(doc.doc_id, bound.metric)]
            ]
            if not documents:
                judgement.nothing_to_judge.append(f"{engine.engine}/{engine.config} {bound.metric}")
                continue
            judgement.judged += 1
            observed = math.fsum(documents) / len(documents)
            if not bound.holds(observed):
                judgement.violations.append(_Violation(engine, bound, observed, len(documents)))
    return judgement


def _repetition_score(
    key: AttemptKey,
    metric: str,
    attempts_of: Mapping[AttemptKey, list[AttemptRecord]],
    scores_of: Mapping[AttemptKey, list[ScoreRecord]],
) -> float:
    """One repetition's score: anything but one successful attempt with one score record is 0.

    Every way of not being that is a finding of its own (rules 3 and 4), so the
    0 never decides whether the check passes.
    """
    recorded = attempts_of.get(key, [])
    scored = scores_of.get(key, [])
    if len(recorded) != 1 or recorded[0].status != OK_STATUS or len(scored) != 1:
        return 0.0
    score = scored[0].metrics.get(metric)
    return score.value if score is not None and score.value is not None else 0.0


def _cleanliness(
    engine: EngineKey,
    keys: Sequence[AttemptKey],
    attempts_of: Mapping[AttemptKey, list[AttemptRecord]],
    scores_of: Mapping[AttemptKey, list[ScoreRecord]],
    metrics: Sequence[str],
) -> list[str]:
    """Rules 3 and 4: every attempt of a baseline is one clean success, scored once in full."""
    where = f"{engine.engine}/{engine.config}"
    unrecorded: list[str] = []
    repeated: list[str] = []
    failed: list[str] = []
    not_empty: list[str] = []
    unscored: list[str] = []
    rescored: list[str] = []
    incomplete: list[str] = []
    for key in keys:
        recorded = attempts_of.get(key, [])
        scored = scores_of.get(key, [])
        if not recorded:
            unrecorded.append(describe(key))
        elif len(recorded) > 1:
            repeated.append(describe(key))
        elif recorded[0].status != OK_STATUS:
            failed.append(f"{describe(key)} ({recorded[0].status})")
        elif engine.engine == EMPTY and recorded[0].output_sha256 != EMPTY_OUTPUT_SHA256:
            not_empty.append(describe(key))
        if not scored:
            unscored.append(describe(key))
        elif len(scored) > 1:
            rescored.append(describe(key))
        else:
            lacking = [metric for metric in metrics if metric not in scored[0].metrics]
            if lacking:
                incomplete.append(f"{describe(key)} ({', '.join(lacking)})")

    findings: list[str] = []
    if unrecorded:
        findings.append(summarize(f"attempt(s) of the baseline {where} never recorded", unrecorded))
    if repeated:
        findings.append(
            summarize(f"attempt(s) of the baseline {where} recorded more than once", repeated)
        )
    if failed:
        findings.append(
            summarize(f"failed attempt(s) of the baseline {where}", failed)
            + ": failed attempts score 0 without any scorer running, so its bounds say nothing "
            "about the scorers"
        )
    if not_empty:
        findings.append(
            summarize(
                f"attempt(s) of the baseline {where} with an output that is not empty", not_empty
            )
            + f": SPEC 3.7 says it {_BEHAVIOUR[EMPTY]}"
        )
    if unscored:
        findings.append(
            summarize(f"attempt(s) of the baseline {where} without a score record", unscored)
        )
    if rescored:
        findings.append(
            summarize(
                f"attempt(s) of the baseline {where} with more than one score record", rescored
            )
        )
    if incomplete:
        findings.append(
            summarize(
                f"score record(s) of the baseline {where} without a score for a bounded metric",
                incomplete,
            )
        )
    return findings


def _verdict(violation: _Violation) -> str:
    """Rule 5: one bound that does not hold."""
    bound = violation.bound
    return (
        f"the baseline {violation.engine.engine}/{violation.engine.config} leaves its bound on "
        f"{bound.metric}: its mean over {violation.n_docs} document(s) is {violation.observed!r}, "
        f"SPEC 3.7 requires {bound.kind} {bound.limit:g}: the scorers are suspect"
    )


def _contradictions(report: Report, violations: Sequence[_Violation]) -> list[str]:
    """Rule 6: report.json does not call a violated bound kept."""
    findings: list[str] = []
    for violation in violations:
        where = f"{violation.engine.engine}/{violation.engine.config}"
        claims = [
            check
            for row in report.baselines
            if (row.adapter, row.config) == tuple(violation.engine)
            for check in row.checks
            if check.metric == violation.bound.metric and check.within is True
        ]
        if claims:
            findings.append(
                f"report.json says the baseline {where} keeps its bound on "
                f"{violation.bound.metric}, but its scores give a mean of {violation.observed!r}, "
                "which leaves it"
            )
    return findings
