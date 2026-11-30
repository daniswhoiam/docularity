"""V4, denominator integrity (SPEC 3.8).

    "Recomputing aggregates from attempts.jsonl plus scores reproduces the
    report, failures included."

The check rebuilds the chain from the bottom and compares each link with what
is stored:

1. every attempt's status and output hash follow from what is stored: for every
   attempt except a timeout (which a stored file cannot show), classifying the
   stored ``result.json`` the way the runner does gives exactly the status and
   hash in the attempt record; and the evidence says who assigned the status,
   because the harness notes why whenever it assigns ``timeout`` or
   ``malformed`` itself and never otherwise;
2. scoring the stored outputs again gives exactly the records in ``scores.jsonl``,
   one per attempt, failed attempts at 0;
3. aggregating those scores gives exactly the numbers in ``report.json``: the
   engines, metrics, document and category counts, attempt and failure counts,
   failure rates and means;
4. what ``report.json`` says those numbers mean follows from the run: run id,
   spec and policy versions, repetitions, timeout, the corpus summary, each
   engine's identity as pinned in the receipt, and the receipt it embeds.

Step 3 uses an aggregation written here, on purpose not shared with
:mod:`docularity.scoring.aggregate`: two implementations of one definition have
to agree. Its denominators come from the corpus manifest and the run spec, so a
failure that was dropped anywhere along the chain shows up as a difference.
Step 4 likewise derives each value from the run spec, the manifest and the
receipt, not from the report builder.

Not checked here: ``known_limitations`` and ``report.md``. Both are covered by
V9's byte-identical regeneration of the report (milestone M2).
"""

from __future__ import annotations

import math
from collections import Counter
from typing import get_args

from docularity.adapters.contract import ATTEMPT_STATUSES, OK_STATUS, ResultStatus
from docularity.jsonl import describe_error
from docularity.report.model import Report
from docularity.runner.attempts import AttemptKey, AttemptRecord, ContainerEvidence
from docularity.runner.context import RunContext
from docularity.runner.execute import classify_result
from docularity.scoring.aggregate import DocRef, EngineKey
from docularity.scoring.records import ScoreRecord
from docularity.scoring.registry import UnknownMetricError, scorer_versions
from docularity.scoring.run import ScoreError, compute_scores
from docularity.verify.checks import Outcome
from docularity.verify.context import UnavailableError, VerifyContext, describe
from docularity.verify.model import summarize

#: Statuses only the harness assigns; an adapter can report only the others.
HARNESS_STATUSES = frozenset(ATTEMPT_STATUSES) - frozenset(get_args(ResultStatus))

#: The one status a stored result file cannot confirm: the container may have
#: written a complete result and then hung.
_TIMEOUT = "timeout"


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

    _check_scorer_versions(run, outcome)
    _check_outcomes(run, outcome)
    _check_assigners(context, run, outcome)
    _check_statements(run, report, outcome)

    total = len(run.engines) * len(run.docs) * spec.repetitions
    if len(run.attempts) != total:
        outcome.findings.append(
            f"the attempt log holds {len(run.attempts)} attempt records, the run calls for "
            f"{total}: scores and report cannot be recomputed"
        )
        return outcome

    _check_scores(run, stored, outcome)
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


def _check_scorer_versions(run: RunContext, outcome: Outcome) -> None:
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


def _check_outcomes(run: RunContext, outcome: Outcome) -> None:
    """Link 1: each recorded status and hash is what the stored result file gives."""
    contradicted: list[str] = []
    for attempt in run.attempts:
        if attempt.status == _TIMEOUT:
            continue
        status, digest, _ = classify_result(run.layout.result_file(attempt.key))
        if (status, digest) == (attempt.status, attempt.output_sha256):
            continue
        stored = status if status != attempt.status else f"{status} with another output hash"
        contradicted.append(
            f"{describe(attempt.key)} (attempt log: {attempt.status}, result.json: {stored})"
        )
    if contradicted:
        outcome.findings.append(
            summarize("attempt record(s) contradicting the stored result.json", contradicted)
        )


def _check_assigners(context: VerifyContext, run: RunContext, outcome: Outcome) -> None:
    """Link 1: the evidence shows the harness assigned exactly the statuses only it assigns."""
    try:
        evidence = context.evidence()
    except UnavailableError as exc:
        outcome.findings.append(f"cannot confirm who assigned each status: {exc}")
        return
    by_key: dict[AttemptKey, list[ContainerEvidence]] = {}
    for item in evidence:
        by_key.setdefault(item.key, []).append(item)

    unconfirmed: list[str] = []
    unnoted: list[str] = []
    noted: list[str] = []
    for attempt in run.attempts:
        items = by_key.get(attempt.key, [])
        if len(items) != 1:
            unconfirmed.append(describe(attempt.key))
            continue
        has_note = items[0].harness_note is not None
        if attempt.status in HARNESS_STATUSES and not has_note:
            unnoted.append(f"{describe(attempt.key)} ({attempt.status})")
        elif attempt.status not in HARNESS_STATUSES and has_note:
            noted.append(f"{describe(attempt.key)} ({attempt.status})")
    if unconfirmed:
        outcome.findings.append(
            summarize(
                "attempt(s) whose status cannot be confirmed: not exactly one evidence record",
                unconfirmed,
            )
        )
    if unnoted:
        outcome.findings.append(
            summarize(
                "attempt(s) recorded with a status assigned by the harness without a harness "
                "note in their evidence",
                unnoted,
            )
        )
    if noted:
        outcome.findings.append(
            summarize(
                "attempt(s) recorded with a status reported by the adapter but with a harness "
                "note in their evidence",
                noted,
            )
        )


def _check_statements(run: RunContext, report: Report, outcome: Outcome) -> None:
    """Step 4: what the report says about its numbers, against the run itself."""
    spec = run.spec.spec
    documents = run.manifest.manifest.documents
    statements: list[str] = []

    def compare(name: str, shown: object, actual: object) -> None:
        if shown != actual:
            statements.append(f"report.json says {name} {shown!r}, the run has {actual!r}")

    def compare_counts(name: str, shown: dict[str, int], counted: Counter[str]) -> None:
        actual = dict(sorted(counted.items()))
        if list(shown.items()) != list(actual.items()):
            statements.append(f"report.json says {name} {shown!r}, the manifest has {actual!r}")

    compare("run_id", report.run_id, run.state.run_id)
    compare("spec_version", report.spec_version, spec.spec_version)
    if run.receipt.scoring is not None:
        compare("policy_version", report.policy_version, run.receipt.scoring.policy_version)
    compare("repetitions", report.repetitions, spec.repetitions)
    compare("timeout_s", report.timeout_s, spec.timeout_s)
    compare("corpus.manifest_sha256", report.corpus.manifest_sha256, run.manifest.sha256)
    compare_counts(
        "corpus.categories", report.corpus.categories, Counter(d.category for d in documents)
    )
    compare_counts(
        "corpus.producers",
        report.corpus.producers,
        Counter(d.provenance.producer for d in documents),
    )

    pinned = {(entry.adapter, entry.config): entry for entry in run.receipt.engines}
    for entry in report.engines:
        where = f"{entry.adapter}/{entry.config}"
        receipt_entry = pinned.get((entry.adapter, entry.config))
        if receipt_entry is None:
            statements.append(f"{where}: report.json lists an engine receipt.json does not")
            continue
        identity: tuple[tuple[str, object, object], ...] = (
            ("engine", entry.engine, receipt_entry.engine),
            ("engine_version", entry.engine_version, receipt_entry.engine_version),
            ("license", entry.license, receipt_entry.license),
            ("nondeterministic", entry.nondeterministic, receipt_entry.nondeterministic),
            ("image_digest", entry.image_digest, receipt_entry.image_digest),
        )
        for name, shown, actual in identity:
            if shown != actual:
                statements.append(
                    f"{where}: report.json says {name} {shown!r}, receipt.json has {actual!r}"
                )
    if report.receipt != run.receipt:
        statements.append("the receipt embedded in report.json differs from receipt.json")

    if statements:
        outcome.findings.append(
            summarize("statement(s) in report.json that the run does not support", statements)
        )


def _check_scores(run: RunContext, stored: list[ScoreRecord], outcome: Outcome) -> None:
    """Link 2: the stored outputs re-score to the stored records."""
    try:
        recomputed = compute_scores(run)
    except ScoreError as exc:
        outcome.findings.append(f"scores cannot be recomputed: {exc}")
        return
    except (OSError, ValueError) as exc:
        outcome.findings.append(f"scores cannot be recomputed: {describe_error(exc)}")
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
