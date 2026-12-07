"""V6, baselines and the oracle (SPEC 3.8; S1 remainder spec, section 4).

    "Baselines are within their bounds."

SPEC 3.7 adds: "If a baseline leaves its bounds, the scorers are suspect and
verify fails." The two baselines are instruments for the scorers, with the
bounds of :mod:`docularity.baselines`: ``empty`` outputs nothing and scores
within 0.01 of every metric's worst value (at most 0.01 where higher is better);
``raw-text`` dumps the plain text and scores at least 0.9 on text_f1, at most 0.1
on heading_f1, at most 0 on table_cell_f1, at least 0.9 on region_recall and
footnote_recall (decision D2), and at most 0.01 on teds, teds_s, grits_con and
grits_top (question S15-Q8). The S1 remainder spec (section 4, decision D3)
adds the oracle row: every document's reference rendering, scored, within 0.01
of the best value of every metric that applies (at least 0.99 where higher is
better). Each metric's direction, and with it its best and worst value, comes
from the scorer registry (question S15-Q4). The check:

1. **Both baselines ran.** The run spec lists ``empty`` and ``raw-text``, each
   with config ``default``.
2. **Every bound can be measured.** The run spec names every metric SPEC 3.7
   bounds a baseline on: every registered metric for ``empty``, and for
   ``raw-text`` the metrics named above.
3. **The baselines ran cleanly.** Every attempt of every engine whose adapter
   is a baseline (in any config) is recorded once and succeeded: a failed
   attempt scores the worst value of every metric without any scorer running,
   so it says nothing about the scorers. An ``unscorable`` attempt, an ``ok``
   output beyond a published output limit, is treated as a failed one, with a
   finding of the same form (question Q114, decided (b) on 2026-12-04, audit
   finding 9): it too scores the worst values without its output being
   compared with the ground truth, and they could otherwise pull a mean back
   inside ``empty``'s bound, which lies at the worst end. V6 learns it from
   the attempt's score record
   (its ``status`` in ``scores.jsonl``); the attempt log knows only ``ok``.
   Every attempt of ``empty`` output the empty string, which is what "outputs
   nothing" means.
4. **Every attempt is scored**, by exactly one score record that has a score
   for every bounded metric.
5. **The bounds hold.** Each bound is judged on the baseline's overall mean,
   computed here from ``attempts.jsonl`` and ``scores.jsonl``: a document's
   score is the mean over its repetitions, with a failed attempt (and anything
   point 3 or 4 finds) at the metric's worst value; the mean is over the
   documents the metric applies to, in manifest order, with :func:`math.fsum`.
   A metric scored per table (the registry says which; ADR 0022, decision B1)
   is judged on its mean over reference tables instead: a document counts with
   as many values as the score records of all engines give it tables, the
   largest number any of them gives, and a table a record holds no value for
   counts at the worst value.
   Whether a metric applies to a
   document is what the score records of all engines say; records that
   disagree are a finding, and the document then counts as one the metric
   applies to. A metric that applies to no document leaves nothing to judge.
6. **The report agrees.** If ``report.json`` can be read, none of its baseline
   rows says that a bound holds which is found violated here.
7. **The oracle row is there** (decision D3): ``oracle.jsonl`` exists and holds
   exactly one record per document of the manifest (key ``oracle``, ``default``,
   the document, repetition 0), none missing, none repeated, none unexpected.
8. **The oracle row is what the scorers give.** ``oracle.jsonl`` is, byte for
   byte, what scoring every document's reference rendering again with the
   installed scorers writes (:func:`docularity.scoring.run.compute_oracle_scores`).
   Otherwise a row edited up to its bound would pass rule 9.
9. **The oracle keeps its bound.** On every metric of the run, the oracle's
   mean over the documents the metric applies to, from ``oracle.jsonl`` (a
   document without a usable record at the metric's worst value), is within
   0.01 of the metric's best value: at least 0.99 where higher is better, at
   most 0.01 where lower is better (:func:`docularity.baselines.oracle_bounds`).
10. **The report agrees** on the oracle as on the baselines (rule 6).

The aggregation is written here, on purpose not shared with the report builder
or with V4: the verdict comes from the scores, not from what the report says
about them. Only bounds on registered metrics are judged; a metric without a
scorer cannot have been scored (V5).

Not checked here: whether the stored scores of the baselines are right. V6
judges them as stored, so a score edited back under its bound passes here, and
so does a score record whose ``unscorable`` status was edited to ``ok``; V4
scores the stored outputs again (its link 2: the fresh records, status
included, must equal the stored ones) and recomputes the report's baseline
rows. The oracle's records have no attempt behind them for V4 to re-score, so
rule 8 re-scores them here. Nor whether the adapters that ran under the names
``empty`` and ``raw-text`` are the harness's own baselines (ADR 0009): which
images ran is V2's question.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Final

from docularity.adapters.contract import DEFAULT_CONFIG, OK_STATUS, UNSCORABLE_STATUS
from docularity.baselines import (
    BASELINE_ADAPTERS,
    EMPTY,
    RAW_TEXT,
    Bound,
    baseline_bounds,
    is_baseline,
    oracle_bounds,
)
from docularity.canonical import sha256_text
from docularity.report.model import Report
from docularity.runner.attempts import AttemptKey, AttemptRecord
from docularity.scoring.aggregate import DocRef, EngineKey
from docularity.scoring.oracle import ORACLE_ROW, oracle_keys, oracle_text
from docularity.scoring.records import ScoreRecord
from docularity.scoring.registry import SCORERS
from docularity.scoring.run import ScoreError, compute_oracle_scores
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
    n_values: int
    """The values the mean is taken over: one per document, or one per reference table."""

    @property
    def over(self) -> str:
        return _over(self.n_docs, self.n_values)


def _over(n_docs: int, n_values: int) -> str:
    """What a mean was taken over, for a finding."""
    if n_values == n_docs:
        return f"{n_docs} document(s)"
    return f"{n_values} table(s) of {n_docs} document(s)"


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
    oracle = _judge_oracle(context, docs, metrics, scores, report)
    outcome.findings.extend(oracle.findings)

    outcome.checked = (
        f"baselines in the run: {names}; {judgement.judged} bound(s) judged on "
        f"{len(docs)} document(s) x {repetitions} repetition(s); the oracle row: "
        f"{oracle.judged} bound(s) judged"
    )
    if judgement.nothing_to_judge:
        outcome.checked += (
            f"; nothing to judge (the metric applies to no document) for "
            f"{', '.join(judgement.nothing_to_judge)}"
        )
    return outcome


def _judge_oracle(
    context: VerifyContext,
    docs: Sequence[DocRef],
    metrics: Sequence[str],
    scores: Sequence[ScoreRecord],
    report: Report | None,
) -> _Judgement:
    """Rules 7 to 10: the oracle row (decision D3; question Q119: it lives in oracle.jsonl)."""
    judgement = _Judgement()
    try:
        written = context.oracle_bytes()
        stored = context.oracle()
    except UnavailableError as exc:
        judgement.findings.append(
            f"the run has no oracle row: {exc}. Without it the scorers are not shown to give "
            "the ground truth's own rendering its full score (decision D3)"
        )
        return judgement

    # Rule 7: one record per document.
    expected = oracle_keys(docs)
    wanted = set(expected)
    counts = Counter(record.key for record in stored)
    missing = [describe(key) for key in expected if key not in counts]
    repeated = [describe(key) for key in sorted(counts) if key in wanted and counts[key] > 1]
    unexpected = [describe(key) for key in sorted(counts) if key not in wanted]
    if missing:
        judgement.findings.append(summarize("document(s) without an oracle record", missing))
    if repeated:
        judgement.findings.append(
            summarize("document(s) with more than one oracle record", repeated)
        )
    if unexpected:
        judgement.findings.append(
            summarize("oracle record(s) that match no document of the manifest", unexpected)
        )

    # Rule 8: the records are what the installed scorers give the reference renderings.
    try:
        # Only metrics with a scorer: one without cannot have been scored (V5 says so).
        fresh = compute_oracle_scores(
            context.run(), [m for m in metrics if m in SCORERS], jobs=context.jobs
        )
    except (UnavailableError, ScoreError) as exc:
        judgement.findings.append(f"the oracle row cannot be computed again: {exc}")
    else:
        if written != oracle_text(fresh).encode("utf-8"):
            judgement.findings.append(
                "oracle.jsonl is not what scoring every document's reference rendering again "
                "with the installed scorers writes: the oracle row says nothing about these "
                "scorers"
            )

    # Rule 9: the bound of decision D3 on the stored row.
    by_key: dict[AttemptKey, list[ScoreRecord]] = {}
    for record in stored:
        by_key.setdefault(record.key, []).append(record)
    bounds = [bound for bound in oracle_bounds(metrics) if bound.metric in SCORERS]
    everything = [*scores, *stored]
    applies, _ = _applicability(docs, [bound.metric for bound in bounds], everything)
    tables = _table_counts(docs, [bound.metric for bound in bounds], everything)
    for bound in bounds:
        per_document = [
            _oracle_samples(
                by_key.get(key, []), bound.metric, tables.get((doc.doc_id, bound.metric))
            )
            for key, doc in zip(expected, docs, strict=True)
            if applies[(doc.doc_id, bound.metric)]
        ]
        values = [value for samples in per_document for value in samples]
        if not values:
            continue
        judgement.judged += 1
        observed = math.fsum(values) / len(values)
        if not bound.holds(observed):
            violation = _Violation(ORACLE_ROW, bound, observed, len(per_document), len(values))
            judgement.violations.append(violation)
            judgement.findings.append(
                f"the oracle row leaves its bound on {bound.metric}: its mean over "
                f"{violation.over} is {observed!r}, decision D3 requires "
                f"{bound.kind} {bound.limit:g}: the scorers are suspect"
            )

    # Rule 10: the report does not call a violated bound kept.
    if report is not None:
        for violation in judgement.violations:
            if any(
                check.metric == violation.bound.metric and check.within is True
                for check in report.oracle.checks
            ):
                judgement.findings.append(
                    f"report.json says the oracle row keeps its bound on "
                    f"{violation.bound.metric}, but its scores give a mean of "
                    f"{violation.observed!r}, which leaves it"
                )
    return judgement


def _oracle_samples(records: Sequence[ScoreRecord], metric: str, tables: int | None) -> list[float]:
    """One document's oracle values: anything but one record with a value is the metric's worst
    value (rule 7 says why), for each of its ``tables`` where the metric is scored per table."""
    return _samples(records[0] if len(records) == 1 else None, metric, tables)


def _samples(record: ScoreRecord | None, metric: str, tables: int | None) -> list[float]:
    """The values one score record holds for a metric: its value, or with ``tables`` one value
    per reference table. Whatever the record does not hold counts at the metric's worst value."""
    worst = SCORERS[metric].worst
    score = record.metrics.get(metric) if record is not None else None
    if tables is None:
        return [score.value if score is not None and score.value is not None else worst]
    held = score.per_table if score is not None and score.per_table is not None else ()
    return [held[index] if index < len(held) else worst for index in range(tables)]


def _table_counts(
    docs: Sequence[DocRef], metrics: Sequence[str], scores: Sequence[ScoreRecord]
) -> dict[tuple[str, str], int]:
    """How many reference tables each document has for each of ``metrics`` scored per table.

    The number of tables is a property of the document, the same for every engine, so the
    records of every engine are consulted and the largest number counts: one record cannot
    make a document weigh less in a mean. A document no record gives a table counts with one.
    """
    per_table = {metric for metric in metrics if metric in SCORERS and SCORERS[metric].per_table}
    counts = {(doc.doc_id, metric): 1 for doc in docs for metric in per_table}
    for record in scores:
        for metric in per_table:
            score = record.metrics.get(metric)
            pair = (record.doc_id, metric)
            if pair in counts and score is not None and score.per_table is not None:
                counts[pair] = max(counts[pair], len(score.per_table))
    return counts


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
    tables = _table_counts(docs, bounded, scores)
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
            documents: list[list[float]] = []
            for doc in docs:
                if not applies[(doc.doc_id, bound.metric)]:
                    continue
                per_repetition = [
                    _repetition_samples(
                        AttemptKey(engine.engine, engine.config, doc.doc_id, repetition),
                        bound.metric,
                        attempts_of,
                        scores_of,
                        tables.get((doc.doc_id, bound.metric)),
                    )
                    for repetition in range(repetitions)
                ]
                documents.append(
                    [
                        math.fsum(sample) / repetitions
                        for sample in zip(*per_repetition, strict=True)
                    ]
                )
            values = [value for samples in documents for value in samples]
            if not values:
                judgement.nothing_to_judge.append(f"{engine.engine}/{engine.config} {bound.metric}")
                continue
            judgement.judged += 1
            observed = math.fsum(values) / len(values)
            if not bound.holds(observed):
                judgement.violations.append(
                    _Violation(engine, bound, observed, len(documents), len(values))
                )
    return judgement


def _repetition_samples(
    key: AttemptKey,
    metric: str,
    attempts_of: Mapping[AttemptKey, list[AttemptRecord]],
    scores_of: Mapping[AttemptKey, list[ScoreRecord]],
    tables: int | None,
) -> list[float]:
    """One repetition's values: anything but one successful attempt with one score record is the
    metric's worst value, which a failed attempt scores (S15-Q4), for each of the document's
    ``tables`` where the metric is scored per table.

    Every way of not being that is a finding of its own (rules 3 and 4), so the
    worst value never decides whether the check passes.
    """
    recorded = attempts_of.get(key, [])
    scored = scores_of.get(key, [])
    clean = len(recorded) == 1 and recorded[0].status == OK_STATUS and len(scored) == 1
    return _samples(scored[0] if clean else None, metric, tables)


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
    unscorable: list[str] = []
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
        else:
            if len(scored) == 1 and scored[0].status == UNSCORABLE_STATUS:
                unscorable.append(describe(key))
            if engine.engine == EMPTY and recorded[0].output_sha256 != EMPTY_OUTPUT_SHA256:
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
            + ": failed attempts score the worst value of every metric without any scorer "
            "running, so its bounds say nothing about the scorers"
        )
    if unscorable:
        findings.append(
            summarize(f"unscorable attempt(s) of the baseline {where}", unscorable)
            + ": unscorable attempts score the worst value of every metric without their "
            "output being compared, so its bounds say nothing about the scorers"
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
        f"{bound.metric}: its mean over {violation.over} is {violation.observed!r}, "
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
