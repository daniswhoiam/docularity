"""V4, denominator integrity (SPEC 3.8).

    "Recomputing aggregates from attempts.jsonl plus scores reproduces the
    report, failures included."

The check rebuilds the chain from the bottom and compares each link with what
is stored:

1. every stored output still has the hash in its attempt record;
2. scoring the stored outputs again gives exactly the records in ``scores.jsonl``,
   one per attempt, failed attempts at 0;
3. aggregating those scores gives exactly the numbers in ``report.json``.

Step 3 uses an aggregation written here, on purpose not shared with
:mod:`docularity.scoring.aggregate`: two implementations of one definition have
to agree. Its denominators come from the corpus manifest and the run spec, so a
failure that was dropped anywhere along the chain shows up as a difference.
"""

from __future__ import annotations

import math
from collections import Counter

from docularity.adapters.contract import ATTEMPT_STATUSES, OK_STATUS
from docularity.report.model import Report
from docularity.runner.attempts import AttemptKey, AttemptRecord
from docularity.scoring.aggregate import DocRef, EngineKey
from docularity.scoring.records import ScoreRecord
from docularity.scoring.registry import UnknownMetricError, scorer_versions
from docularity.scoring.run import ScoreError, compute_scores
from docularity.verify.checks import Outcome
from docularity.verify.context import UnavailableError, VerifyContext, describe
from docularity.verify.model import summarize


def check(context: VerifyContext) -> Outcome:
    outcome = Outcome()
    try:
        run = context.run()
        stored = context.scores()
        report = context.report()
    except UnavailableError as exc:
        outcome.findings.append(f"cannot check denominators: {exc}")
        return outcome

    spec = run.spec.spec
    outcome.checked = (
        f"{len(stored)} score records and the report against {len(run.attempts)} attempts "
        f"over {len(run.docs)} document(s)"
    )

    _check_scorer_versions(context, outcome)
    _check_scores(context, stored, outcome)
    _check_report(
        report=report,
        docs=run.docs,
        engines=run.engines,
        repetitions=spec.repetitions,
        metrics=spec.metrics,
        attempts=list(run.attempts),
        scores=stored,
        outcome=outcome,
    )
    return outcome


def _check_scorer_versions(context: VerifyContext, outcome: Outcome) -> None:
    run = context.run()
    if run.receipt.scoring is None:
        outcome.findings.append("the receipt has no scoring part: the run was not scored")
        return
    try:
        current = scorer_versions(run.spec.spec.metrics)
    except UnknownMetricError as exc:
        outcome.findings.append(str(exc))
        return
    if run.receipt.scoring.scorer_versions != current:
        outcome.findings.append(
            f"scores were produced by scorer versions {run.receipt.scoring.scorer_versions}, "
            f"but this harness has {current}: the scores cannot be reproduced"
        )


def _check_scores(context: VerifyContext, stored: list[ScoreRecord], outcome: Outcome) -> None:
    """Links 1 and 2: stored outputs match their hashes and re-score to the stored records."""
    try:
        recomputed = compute_scores(context.run())
    except ScoreError as exc:
        outcome.findings.append(f"scores cannot be recomputed: {exc}")
        return

    counts = Counter(record.key for record in stored)
    duplicated = [describe(key) for key in sorted(counts) if counts[key] > 1]
    if duplicated:
        outcome.findings.append(summarize("attempt(s) with more than one score record", duplicated))
    by_key = {record.key: record for record in stored}
    fresh_keys = {record.key for record in recomputed}

    missing = [describe(record.key) for record in recomputed if record.key not in by_key]
    if missing:
        outcome.findings.append(summarize("attempt(s) without a score record", missing))
    unexpected = [describe(key) for key in sorted(by_key) if key not in fresh_keys]
    if unexpected:
        outcome.findings.append(summarize("score record(s) matching no attempt", unexpected))
    different = [
        describe(record.key)
        for record in recomputed
        if record.key in by_key and by_key[record.key] != record
    ]
    if different:
        outcome.findings.append(
            summarize(
                "score record(s) differing from a fresh scoring of the stored output", different
            )
        )


def _applicability(
    docs: tuple[DocRef, ...], metrics: tuple[str, ...], scores: list[ScoreRecord]
) -> dict[tuple[str, str], bool]:
    """Whether each metric applies to each document, as the score records say.

    Applicability is a property of the document, the same for every engine. A
    metric counts as applying unless every record of the document says it does
    not, so a single doctored record cannot take a document out of a mean.
    """
    says_applicable: dict[tuple[str, str], bool] = {}
    seen: set[tuple[str, str]] = set()
    for record in scores:
        for metric, score in record.metrics.items():
            pair = (record.doc_id, metric)
            seen.add(pair)
            says_applicable[pair] = says_applicable.get(pair, False) or score.value is not None
    return {
        (doc.doc_id, metric): says_applicable.get((doc.doc_id, metric), False)
        or (doc.doc_id, metric) not in seen
        for doc in docs
        for metric in metrics
    }


def _document_score(
    engine: EngineKey,
    doc: DocRef,
    metric: str,
    repetitions: int,
    scores: dict[AttemptKey, ScoreRecord],
) -> float:
    """Mean of a metric over a document's repetitions.

    A repetition without a usable score counts as 0: nothing can leave the
    denominator by going missing.
    """
    values: list[float] = []
    for repetition in range(repetitions):
        record = scores.get(AttemptKey(engine.engine, engine.config, doc.doc_id, repetition))
        score = record.metrics.get(metric) if record is not None else None
        values.append(score.value if score is not None and score.value is not None else 0.0)
    return math.fsum(values) / repetitions


def _check_report(
    *,
    report: Report,
    docs: tuple[DocRef, ...],
    engines: tuple[EngineKey, ...],
    repetitions: int,
    metrics: tuple[str, ...],
    attempts: list[AttemptRecord],
    scores: list[ScoreRecord],
    outcome: Outcome,
) -> None:
    """Link 3: the report's numbers follow from attempts, scores, manifest and spec."""
    status_of = {attempt.key: attempt.status for attempt in attempts}
    score_of = {record.key: record for record in scores}
    applies = _applicability(docs, metrics, scores)
    reported = {(entry.adapter, entry.config): entry for entry in report.engines}
    categories = sorted({doc.category for doc in docs})
    differences: list[str] = []

    if [tuple(engine) for engine in engines] != [
        (entry.adapter, entry.config) for entry in report.engines
    ]:
        differences.append("the report does not list exactly the engines of the run spec")
    if tuple(report.metrics) != tuple(metrics):
        differences.append("the report does not list exactly the metrics of the run spec")
    if report.corpus.n_documents != len(docs):
        differences.append(
            f"the report counts {report.corpus.n_documents} documents, the manifest has {len(docs)}"
        )

    for engine in engines:
        entry = reported.get((engine.engine, engine.config))
        if entry is None:
            continue
        groups = [("overall", list(docs), entry.overall)]
        for category in categories:
            members = [doc for doc in docs if doc.category == category]
            group = entry.by_category.get(category)
            if group is None:
                differences.append(f"{engine.engine}: category {category} is not in the report")
                continue
            groups.append((category, members, group))
        if sorted(entry.by_category) != categories:
            differences.append(f"{engine.engine}: the report's categories differ from the corpus")

        for label, members, group in groups:
            where = f"{engine.engine}/{engine.config} {label}"
            n_attempts = len(members) * repetitions
            statuses = Counter(
                status_of.get(AttemptKey(engine.engine, engine.config, doc.doc_id, repetition))
                for doc in members
                for repetition in range(repetitions)
            )
            n_ok = statuses[OK_STATUS]
            n_failed = n_attempts - n_ok
            expected_counts = {status: statuses[status] for status in ATTEMPT_STATUSES}

            if group.n_docs != len(members):
                differences.append(f"{where}: n_docs {group.n_docs}, recomputed {len(members)}")
            if group.n_attempts != n_attempts:
                differences.append(
                    f"{where}: n_attempts {group.n_attempts}, recomputed {n_attempts}"
                )
            if group.n_failed != n_failed:
                differences.append(f"{where}: n_failed {group.n_failed}, recomputed {n_failed}")
            if group.status_counts != expected_counts:
                differences.append(f"{where}: status counts differ from the attempt log")
            failure_rate = n_failed / n_attempts if n_attempts else 0.0
            if group.failure_rate != failure_rate:
                differences.append(
                    f"{where}: failure rate {group.failure_rate!r}, recomputed {failure_rate!r}"
                )

            if sorted(group.metrics) != sorted(metrics):
                differences.append(f"{where}: metrics differ from the run spec")
                continue
            for metric in metrics:
                values = [
                    _document_score(engine, doc, metric, repetitions, score_of)
                    for doc in members
                    if applies[(doc.doc_id, metric)]
                ]
                mean = math.fsum(values) / len(values) if values else None
                shown = group.metrics[metric]
                if shown.n_docs != len(values):
                    differences.append(
                        f"{where}: {metric} averaged over {shown.n_docs} documents, "
                        f"recomputed {len(values)}"
                    )
                if shown.mean != mean:
                    differences.append(
                        f"{where}: {metric} mean {shown.mean!r}, recomputed {mean!r}"
                    )

    if differences:
        outcome.findings.append(
            summarize("number(s) in the report that recomputation does not reproduce", differences)
        )
