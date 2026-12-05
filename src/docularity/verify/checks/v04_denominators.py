"""V4, denominator integrity (SPEC 3.8).

    "Recomputing aggregates from attempts.jsonl plus scores reproduces the
    report, failures included."

The check rebuilds the chain from the bottom and compares each link with what
is stored:

1. every attempt record follows from what is stored: for every attempt except a
   timeout (which a stored file cannot show), classifying the stored
   ``result.json`` the way the runner does gives exactly the status and hash in
   the attempt record; the evidence says who assigned the status, because the
   harness notes why whenever it assigns ``timeout`` or ``malformed`` itself
   and never otherwise; and the whole record, measurements included, is the
   one the runner derives from the attempt's evidence record and stored result
   (:func:`docularity.runner.execute.attempt_from_evidence`);
2. scoring the stored outputs again gives exactly the records in ``scores.jsonl``,
   one per attempt, failed attempts at each metric's worst value, and
   ``unscorable`` exactly where an ``ok`` output exceeds a published output
   limit;
3. aggregating those scores gives exactly the numbers in ``report.json``: the
   engines, metrics, document and category counts, attempt and failure counts,
   failure rates, unscorable counts and rates, means and their confidence
   intervals, the pairwise differences with their intervals, and each
   baseline's bounds, observed means and verdicts. A repetition without a
   usable score counts at its metric's worst value, which the scorer registry
   gives (question S15-Q4: 0 where higher is better, 1 where lower is better);
   the numbers of a metric without a scorer cannot be recomputed, and that is
   a finding. A metric scored per table (the registry says which; ADR 0022,
   decision B1) is averaged over reference tables: each document counts with
   as many values as its ground truth has tables for the metric, read from
   the ground truth here and never from the score records (audit of
   2026-12-05, finding 1: a record must not say how much its document weighs,
   nor how long this check runs). A score record, of an engine or of the
   oracle, that holds another number of tables is a finding, and a
   repetition that holds no value for a table counts at the worst value
   there. If the ground truth cannot be read, the numbers of these metrics
   are not recomputed, and that is a finding. An ``unscorable`` attempt
   counts at the worst value in every
   denominator, exactly like a failure (ADR 0022, decision B4; the change to V4
   approved in section 4 of the S1 remainder spec): it is never left out and
   never counted as a success. The groups are
   the engine's overall group, one per category and one per producer
   (``by_producer``; a document's producer is its manifest provenance's), all
   with the same definitions (question Q121, decided (a) on 2026-12-04, audit
   finding 10). The oracle row (``report.json``'s ``oracle``: overall, by
   category, by producer, and its bound checks of decision D3) is aggregated
   the same way from ``oracle.jsonl``, as an engine with one repetition, over
   the manifest's documents. The links of the oracle row are split: V6 shows
   that ``oracle.jsonl`` holds one record per document and is what the scorers
   give every reference rendering (its rules 7 and 8) and judges the row
   against its bound (rule 9); V4 takes the records as they are and shows that
   the report's aggregates and verdicts follow from them; V9 shows that the
   report step, run again, writes the same bytes;
4. what ``report.json`` says those numbers mean follows from the run: run id,
   spec and policy versions, each metric's family, direction and unit as the
   scorer registry states them (question S15-Q7), repetitions, timeout, the corpus summary, each
   engine's identity as pinned in the receipt, and the receipt it embeds;
5. ``report.json`` and every record of ``attempts.jsonl``, ``evidence.jsonl``
   and ``scores.jsonl`` are written in their one canonical form, so that no
   other reader of these files sees values that differ from the ones compared
   here.

Step 3 uses an aggregation written here, on purpose not shared with
:mod:`docularity.scoring.aggregate`: two implementations of one definition have
to agree. Its denominators come from the corpus manifest and the run spec, so a
failure that was dropped anywhere along the chain shows up as a difference.
The resampling itself (:mod:`docularity.scoring.bootstrap`) and the bounds of
SPEC 3.7 (:mod:`docularity.baselines`) are definitions, not aggregation, and are
used as they are: what is rebuilt here is which documents and which scores go
into them, and which tree each document was rendered from, since the
renderings of a tree are resampled together (decision D4; question Q120: V4
passes the trees, and checks nothing else because of them).
Step 4 likewise derives each value from the run spec, the manifest and the
receipt, not from the report builder.

Not checked here: ``known_limitations`` and ``report.md``. Both are covered by
V9's byte-identical regeneration of the report (milestone M2).

:func:`check_without_outputs` runs the same code without links 1 and 2, for a run
whose stored outputs are not at hand (a golden run without its archive, ADR 0033).
It is not V4's verdict on a run directory; ``verify`` runs :func:`check`.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from typing import get_args

from docularity.adapters.contract import (
    ATTEMPT_STATUSES,
    OK_STATUS,
    SCORE_STATUSES,
    UNSCORABLE_STATUS,
    ResultStatus,
)
from docularity.baselines import baseline_bounds, oracle_bounds
from docularity.canonical import pretty_json
from docularity.jsonl import JsonlError, describe_error, lines_not_as_written
from docularity.report.model import BaselineCheck, Report
from docularity.runner.attempts import AttemptKey, AttemptRecord, ContainerEvidence
from docularity.runner.context import RunContext
from docularity.runner.execute import attempt_from_evidence, classify_result
from docularity.scoring.aggregate import DocRef, EngineKey, GroupAggregate
from docularity.scoring.bootstrap import (
    BOOTSTRAP_RESAMPLES,
    BOOTSTRAP_SEED,
    BOOTSTRAP_VERSION,
    CONFIDENCE,
    mean_interval,
    paired_difference,
)
from docularity.scoring.oracle import ORACLE_ROW
from docularity.scoring.records import UNPAIRED_OUTPUT_TABLES, MetricScore, ScoreRecord
from docularity.scoring.reference import build_reference
from docularity.scoring.registry import (
    SCORERS,
    UnknownMetricError,
    component_versions,
    scorer_versions,
)
from docularity.scoring.run import ScoreError, compute_scores, load_trees
from docularity.verify.checks import Outcome
from docularity.verify.context import UnavailableError, VerifyContext, describe
from docularity.verify.model import summarize

#: Statuses only the harness assigns; an adapter can report only the others.
HARNESS_STATUSES = frozenset(ATTEMPT_STATUSES) - frozenset(get_args(ResultStatus))

#: The one status a stored result file cannot confirm: the container may have
#: written a complete result and then hung.
_TIMEOUT = "timeout"


def check(context: VerifyContext) -> Outcome:
    return _check(context, stored_outputs=True)


def check_without_outputs(context: VerifyContext) -> Outcome:
    """V4 for a run whose stored outputs are not at hand, such as a golden run without its
    archive (ADR 0033): links 3 to 5 and the scorer and component versions, as :func:`check`
    runs them and words their findings. Links 1 and 2, which read the stored outputs, are left
    out, so this passes runs that :func:`check` fails there; it is never V4's verdict on a run
    directory, which ``verify`` gives with :func:`check`."""
    return _check(context, stored_outputs=False)


def _check(context: VerifyContext, *, stored_outputs: bool) -> Outcome:
    outcome = Outcome()
    try:
        run = context.run()
        stored = context.scores()
        report = context.report()
    except UnavailableError as exc:
        outcome.findings.append(f"cannot check denominators: {exc}")
        return outcome

    oracle: list[ScoreRecord] | None
    try:
        oracle = context.oracle()
    except UnavailableError as exc:
        oracle = None
        outcome.findings.append(f"cannot check the oracle row's aggregates: {exc}")

    spec = run.spec.spec
    outcome.checked = (
        f"{len(stored)} score records and the report against {len(run.attempts)} attempts "
        f"over {len(run.docs)} document(s)"
        + (f"; the oracle row from {len(oracle)} record(s)" if oracle is not None else "")
        + ("" if stored_outputs else "; links 1 and 2 left out, the stored outputs not read")
    )

    _check_scorer_versions(run, outcome)
    if stored_outputs:
        _check_outcomes(run, outcome)
        _check_assigners(context, run, outcome)
    _check_form(context, report, outcome)
    _check_statements(run, report, outcome)

    total = len(run.engines) * len(run.docs) * spec.repetitions
    if len(run.attempts) != total:
        outcome.findings.append(
            f"the attempt log holds {len(run.attempts)} attempt records, the run calls for "
            f"{total}: scores and report cannot be recomputed"
        )
        return outcome

    if stored_outputs:
        _check_scores(run, stored, outcome, context.jobs)
    tables = _reference_tables(run, spec.metrics, outcome)
    if tables is not None:
        _check_table_counts(tables, stored, oracle, outcome)
    _check_report(
        report=report,
        docs=run.docs,
        engines=run.engines,
        repetitions=spec.repetitions,
        metrics=spec.metrics,
        attempts=list(run.attempts),
        scores=stored,
        oracle=oracle,
        tables=tables,
        outcome=outcome,
    )
    return outcome


def _reference_tables(
    run: RunContext, metrics: tuple[str, ...], outcome: Outcome
) -> dict[tuple[str, str], int] | None:
    """How many reference tables each document has for each metric scored per table, from
    the ground truth: 0 where the metric does not apply to the document.

    The scorer registry says which metrics are scored per table and counts a reference's
    tables, as it does for a failed attempt (:func:`docularity.scoring.registry.score_failure`).
    None, with a finding, if the ground truth cannot be read: the number is then not known
    here, and nothing a score record says stands in for it.
    """
    per_table = [SCORERS[metric] for metric in metrics if metric in SCORERS]
    per_table = [scorer for scorer in per_table if scorer.tables is not None]
    if not per_table:
        return {}
    try:
        trees = load_trees(run)
    except ScoreError as exc:
        reason = str(exc)
    except (OSError, ValueError) as exc:
        reason = describe_error(exc)
    else:
        counts: dict[tuple[str, str], int] = {}
        for doc in run.docs:
            reference = build_reference(trees[doc.doc_id])
            for scorer in per_table:
                assert scorer.tables is not None
                counts[(doc.doc_id, scorer.name)] = (
                    scorer.tables(reference) if scorer.applies(reference) else 0
                )
        return counts
    names = ", ".join(scorer.name for scorer in per_table)
    outcome.findings.append(
        f"the ground truth cannot be read ({reason}), so the number of reference tables of each "
        f"document is not known: the numbers of {names} are not recomputed"
    )
    return None


def _check_table_counts(
    tables: dict[tuple[str, str], int],
    scores: list[ScoreRecord],
    oracle: list[ScoreRecord] | None,
    outcome: Outcome,
) -> None:
    """Every score record, of an engine or of the oracle, holds as many values of a metric
    scored per table as its document's ground truth has tables (none where the metric does not
    apply). A record with another number says its document weighs more or less in a mean
    than it does; the recomputation below does not follow it."""
    differing: list[str] = []
    for record in (*scores, *(oracle or ())):
        for metric, score in record.metrics.items():
            expected = tables.get((record.doc_id, metric))
            if expected is None:
                continue
            held = len(score.per_table) if score.per_table is not None else 0
            if held != expected:
                differing.append(
                    f"{describe(record.key)} ({metric}: {held}, the ground truth has {expected})"
                )
    if differing:
        outcome.findings.append(
            summarize(
                "score record(s) holding another number of tables than the ground truth",
                differing,
            )
        )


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
    components = component_versions()
    if run.receipt.scoring.component_versions != components:
        outcome.findings.append(
            f"scores were produced with component versions "
            f"{run.receipt.scoring.component_versions}, but this harness has {components}: "
            "the scores and their aggregates cannot be reproduced"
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
    underived: list[str] = []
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
        derived = attempt_from_evidence(items[0], run.layout.result_file(attempt.key))
        differing = [
            name
            for name in type(attempt).model_fields
            if getattr(attempt, name) != getattr(derived, name)
        ]
        if differing:
            underived.append(f"{describe(attempt.key)} ({', '.join(differing)})")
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
    if underived:
        outcome.findings.append(
            summarize(
                "attempt record(s) that do not follow from their evidence and stored result "
                "(differing fields in brackets)",
                underived,
            )
        )


def _check_form(context: VerifyContext, report: Report, outcome: Outcome) -> None:
    """``report.json`` is written the one way the report step writes it.

    Everything below compares the report as this harness reads it. A reader
    that parses JSON differently must not see another report: a verdict
    written as the text "false" is false here and true to most programs, and
    of two entries with the same key some readers take the first. The file
    therefore has to be, byte for byte, the canonical form of what was read
    from it, which admits neither.
    """
    try:
        written = context.report_bytes()
    except UnavailableError as exc:
        outcome.findings.append(f"cannot check the form of report.json: {exc}")
        return
    if written != pretty_json(report).encode("utf-8"):
        outcome.findings.append(
            "report.json is not written the way the report step writes it: it holds a value "
            "of another type, a repeated key or other text that another reader may take "
            "differently from this check"
        )
    layout = context.layout
    for path, model in (
        (layout.attempts, AttemptRecord),
        (layout.evidence, ContainerEvidence),
        (layout.scores, ScoreRecord),
    ):
        try:
            numbers = lines_not_as_written(path, model)
        except JsonlError:
            continue  # Unreadable logs are findings of the links that read them.
        if numbers:
            lines = summarize("line(s)", [str(number) for number in numbers])
            outcome.findings.append(
                f"{path.name} holds records that are not written the way the harness writes "
                f"them ({lines}): a value of another type, a repeated key or other text that "
                "another reader may take differently from this check"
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
    # S15-Q7: each metric's family, direction and unit are the registry's; a metric without a
    # scorer has none, and link 3 says so.
    compare(
        "metric_details",
        {name: detail.model_dump() for name, detail in report.metric_details.items()},
        {
            metric: {
                "family": SCORERS[metric].family.value,
                "direction": SCORERS[metric].direction.value,
                "per": "table" if SCORERS[metric].per_table else "document",
            }
            for metric in spec.metrics
            if metric in SCORERS
        },
    )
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


def _check_scores(run: RunContext, stored: list[ScoreRecord], outcome: Outcome, jobs: int) -> None:
    """Link 2: the stored outputs re-score to the stored records.

    ``jobs`` processes may score; the records they give do not depend on the number.
    """
    try:
        recomputed = compute_scores(run, jobs=jobs)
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


@dataclass(frozen=True)
class _TableCounts:
    """Each document's number of reference tables for the metrics scored per table, as the
    ground truth has it (:func:`_reference_tables`)."""

    tables: dict[tuple[str, str], int]

    def of(self, doc: DocRef, metric: str) -> int | None:
        """How many values a document holds for a metric scored per table; None for a metric
        with one value per document. A document the score records count as one the metric
        applies to, while its ground truth has no table for it, counts with one value: the
        records are a finding (:func:`_check_table_counts`), and nothing leaves a mean."""
        count = self.tables.get((doc.doc_id, metric))
        return None if count is None else max(count, 1)


def _document_samples(
    engine: EngineKey,
    doc: DocRef,
    metric: str,
    repetitions: int,
    scores: dict[AttemptKey, ScoreRecord],
    worst: float,
    tables: int | None,
) -> list[float]:
    """The values of a document on a metric, each the mean over the document's repetitions:
    one value, or one per reference table where ``tables`` gives their number.

    A repetition without a usable score counts at the metric's ``worst`` value,
    as a failed attempt does (S15-Q4): nothing can leave the denominator by
    going missing, and nothing missing counts for more than a failure. The same
    holds for a table a repetition gives no value for.
    """
    held: list[MetricScore | None] = []
    for repetition in range(repetitions):
        record = scores.get(AttemptKey(engine.engine, engine.config, doc.doc_id, repetition))
        held.append(record.metrics.get(metric) if record is not None else None)
    if tables is None:
        values = [
            score.value if score is not None and score.value is not None else worst
            for score in held
        ]
        return [math.fsum(values) / repetitions]
    samples: list[float] = []
    for index in range(tables):
        values = [
            score.per_table[index]
            if score is not None and score.per_table is not None and index < len(score.per_table)
            else worst
            for score in held
        ]
        samples.append(math.fsum(values) / repetitions)
    return samples


def _unpaired_output_tables(
    engine: EngineKey,
    members: list[DocRef],
    metric: str,
    repetitions: int,
    scores: dict[AttemptKey, ScoreRecord],
    n_docs: int,
) -> int | None:
    """How many output tables without a partner the group's attempts hold for a metric scored
    per table, as their score records count them; None for every other metric and where the
    metric applies to none of the ``n_docs`` documents. The tables are counted, not charged
    (S15-Q6), so nothing here enters a mean."""
    if metric not in SCORERS or not SCORERS[metric].per_table or n_docs == 0:
        return None
    total = 0
    for doc in members:
        for repetition in range(repetitions):
            record = scores.get(AttemptKey(engine.engine, engine.config, doc.doc_id, repetition))
            score = record.metrics.get(metric) if record is not None else None
            if score is not None:
                total += score.counts.get(UNPAIRED_OUTPUT_TABLES, 0)
    return total


def _worst_values(metrics: tuple[str, ...]) -> dict[str, float]:
    """The worst value of each of ``metrics`` that has a scorer, from the registry (S15-Q4)."""
    return {metric: SCORERS[metric].worst for metric in metrics if metric in SCORERS}


def _check_report(
    *,
    report: Report,
    docs: tuple[DocRef, ...],
    engines: tuple[EngineKey, ...],
    repetitions: int,
    metrics: tuple[str, ...],
    attempts: list[AttemptRecord],
    scores: list[ScoreRecord],
    oracle: list[ScoreRecord] | None,
    tables: dict[tuple[str, str], int] | None,
    outcome: Outcome,
) -> None:
    """Link 3: the report's numbers follow from attempts, scores, oracle row, manifest and spec.

    A metric's numbers are recomputed only where the registry gives its worst value, which a
    repetition without a usable score counts at; a metric without a scorer is a difference.
    ``tables`` gives each document's number of reference tables for the metrics scored per
    table (:func:`_reference_tables`); without it those metrics are not recomputed, which the
    caller has reported.
    """
    status_of = {attempt.key: attempt.status for attempt in attempts}
    score_of = {record.key: record for record in scores}
    applies = _applicability(docs, metrics, scores)
    worst = _worst_values(metrics)
    known = tuple(metric for metric in metrics if metric in worst)
    recomputed = tuple(
        metric for metric in known if tables is not None or not SCORERS[metric].per_table
    )
    counts = _TableCounts(tables or {})

    def counted_as(key: AttemptKey) -> str | None:
        """What an attempt counts as: the runner's status, or ``unscorable`` where the
        score step found an ``ok`` output beyond a published output limit. That the
        score record is right is link 2's to show; here it is counted, at the worst
        value in every denominator (ADR 0022, decision B4; S1 remainder spec, section 4)."""
        status = status_of.get(key)
        record = score_of.get(key)
        if status == OK_STATUS and record is not None and record.status == UNSCORABLE_STATUS:
            return UNSCORABLE_STATUS
        return status

    def document_values(engine: EngineKey, members: list[DocRef], metric: str) -> list[float]:
        """The values a mean is taken over: for each document the metric applies to, one
        value, or one per reference table for a metric scored per table."""
        return [
            value
            for doc in members
            if applies[(doc.doc_id, metric)]
            for value in _document_samples(
                engine,
                doc,
                metric,
                repetitions,
                score_of,
                worst[metric],
                counts.of(doc, metric),
            )
        ]

    def document_trees(members: list[DocRef], metric: str) -> list[str]:
        """The tree of each value :func:`document_values` gives, in its order.

        The bootstrap resamples trees and carries their renderings (decision D4, Q120), and
        with a rendering every one of its values.
        """
        return [
            doc.tree_key
            for doc in members
            if applies[(doc.doc_id, metric)]
            for _ in range(counts.of(doc, metric) or 1)
        ]

    def documents(members: list[DocRef], metric: str) -> int:
        """How many of ``members`` the metric applies to."""
        return sum(1 for doc in members if applies[(doc.doc_id, metric)])

    reported = {(entry.adapter, entry.config): entry for entry in report.engines}
    differences: list[str] = []

    if [tuple(engine) for engine in engines] != [
        (entry.adapter, entry.config) for entry in report.engines
    ]:
        differences.append("the report does not list exactly the engines of the run spec")
    if tuple(report.metrics) != tuple(metrics):
        differences.append("the report does not list exactly the metrics of the run spec")
    if len(known) != len(metrics):
        differences.append(
            f"{len(metrics) - len(known)} metric(s) of the run spec have no scorer in this "
            "harness, so what a failed attempt scores on them is not known here: their numbers "
            "are not recomputed"
        )
    if report.corpus.n_documents != len(docs):
        differences.append(
            f"the report counts {report.corpus.n_documents} documents, the manifest has {len(docs)}"
        )

    for engine in engines:
        entry = reported.get((engine.engine, engine.config))
        if entry is None:
            continue
        groups = _named_groups(
            engine.engine, docs, entry.overall, entry.by_category, entry.by_producer, differences
        )

        def counted(doc: DocRef, repetition: int, engine: EngineKey = engine) -> str | None:
            return counted_as(AttemptKey(engine.engine, engine.config, doc.doc_id, repetition))

        def values_of(
            members: list[DocRef], metric: str, engine: EngineKey = engine
        ) -> list[float]:
            return document_values(engine, members, metric)

        def unpaired_of(
            members: list[DocRef], metric: str, engine: EngineKey = engine
        ) -> int | None:
            return _unpaired_output_tables(
                engine, members, metric, repetitions, score_of, documents(members, metric)
            )

        for label, members, group in groups:
            differences += _group_differences(
                f"{engine.engine}/{engine.config} {label}",
                members,
                group,
                repetitions=repetitions,
                metrics=metrics,
                recomputed=recomputed,
                counted=counted,
                statuses_from="the attempt log",
                values_of=values_of,
                trees_of=document_trees,
                documents_of=documents,
                unpaired_of=unpaired_of,
            )

    if oracle is not None:
        differences += _oracle_differences(report, docs, metrics, worst, oracle, counts, recomputed)
    differences += _pairwise_differences(
        report, engines, metrics, recomputed, list(docs), document_values, document_trees, documents
    )
    differences += _baseline_differences(
        report, engines, metrics, list(docs), document_values, documents
    )
    bootstrap = (BOOTSTRAP_VERSION, BOOTSTRAP_RESAMPLES, BOOTSTRAP_SEED, CONFIDENCE)
    shown_bootstrap = (
        report.bootstrap.version,
        report.bootstrap.resamples,
        report.bootstrap.seed,
        report.bootstrap.confidence,
    )
    if shown_bootstrap != bootstrap:
        differences.append(
            f"the report describes its intervals as {shown_bootstrap}, this harness computes "
            f"them as {bootstrap} (version, resamples, seed, confidence)"
        )

    if differences:
        outcome.findings.append(
            summarize("number(s) in the report that recomputation does not reproduce", differences)
        )


type _Values = Callable[[EngineKey, list[DocRef], str], list[float]]
type _Trees = Callable[[list[DocRef], str], list[str]]
type _Documents = Callable[[list[DocRef], str], int]

#: The groups of one row of the report: label, the documents it must hold, what it shows.
type _Groups = list[tuple[str, list[DocRef], GroupAggregate]]


def _named_groups(
    who: str,
    docs: tuple[DocRef, ...],
    overall: GroupAggregate,
    by_category: dict[str, GroupAggregate],
    by_producer: dict[str, GroupAggregate],
    differences: list[str],
) -> _Groups:
    """The groups a row of the report shows, each with the documents it must hold.

    Overall, then one group per category and one per producer of the corpus, in
    sorted order. The category and the producer of a document come from the
    corpus manifest (its category and its provenance's producer), not from the
    report. A group the report leaves out, or one the corpus does not have, is
    a difference.
    """
    groups: _Groups = [("overall", list(docs), overall)]
    tables: tuple[tuple[str, str, dict[str, GroupAggregate], Callable[[DocRef], str]], ...] = (
        ("category", "categories", by_category, lambda doc: doc.category),
        ("producer", "producers", by_producer, lambda doc: doc.producer),
    )
    for kind, plural, table, key in tables:
        names = sorted({key(doc) for doc in docs})
        for name in names:
            group = table.get(name)
            if group is None:
                differences.append(f"{who}: {kind} {name} is not in the report")
                continue
            label = name if kind == "category" else f"{kind} {name}"
            groups.append((label, [doc for doc in docs if key(doc) == name], group))
        if sorted(table) != names:
            differences.append(f"{who}: the report's {plural} differ from the corpus")
    return groups


def _group_differences(
    where: str,
    members: list[DocRef],
    group: GroupAggregate,
    *,
    repetitions: int,
    metrics: tuple[str, ...],
    recomputed: tuple[str, ...],
    counted: Callable[[DocRef, int], str | None],
    statuses_from: str,
    values_of: Callable[[list[DocRef], str], list[float]],
    trees_of: _Trees,
    documents_of: _Documents,
    unpaired_of: Callable[[list[DocRef], str], int | None],
) -> list[str]:
    """One group of the report against the same group recomputed here.

    ``counted`` says what each repetition of a document counts as (None if
    nothing records it, which counts as a failure); ``values_of`` gives the
    values a mean is taken over, ``trees_of`` their trees and ``documents_of``
    the number of documents they belong to. The group must show ``metrics``,
    those of the run spec; the means of ``recomputed``, those with a scorer, are
    compared.
    """
    differences: list[str] = []
    n_attempts = len(members) * repetitions
    statuses = Counter(
        counted(doc, repetition) for doc in members for repetition in range(repetitions)
    )
    n_ok = statuses[OK_STATUS]
    n_unscorable = statuses[UNSCORABLE_STATUS]
    n_failed = n_attempts - n_ok - n_unscorable
    expected_counts = {status: statuses[status] for status in SCORE_STATUSES}

    if group.n_docs != len(members):
        differences.append(f"{where}: n_docs {group.n_docs}, recomputed {len(members)}")
    if group.n_attempts != n_attempts:
        differences.append(f"{where}: n_attempts {group.n_attempts}, recomputed {n_attempts}")
    if group.n_failed != n_failed:
        differences.append(f"{where}: n_failed {group.n_failed}, recomputed {n_failed}")
    if group.n_unscorable != n_unscorable:
        differences.append(f"{where}: n_unscorable {group.n_unscorable}, recomputed {n_unscorable}")
    if group.status_counts != expected_counts:
        differences.append(f"{where}: status counts differ from {statuses_from}")
    failure_rate = n_failed / n_attempts if n_attempts else 0.0
    if group.failure_rate != failure_rate:
        differences.append(
            f"{where}: failure rate {group.failure_rate!r}, recomputed {failure_rate!r}"
        )
    unscorable_rate = n_unscorable / n_attempts if n_attempts else 0.0
    if group.unscorable_rate != unscorable_rate:
        differences.append(
            f"{where}: unscorable rate {group.unscorable_rate!r}, recomputed {unscorable_rate!r}"
        )

    if sorted(group.metrics) != sorted(metrics):
        differences.append(f"{where}: metrics differ from the run spec")
        return differences
    for metric in recomputed:
        values = values_of(members, metric)
        mean = math.fsum(values) / len(values) if values else None
        interval = mean_interval(values, trees_of(members, metric)) if values else None
        shown = group.metrics[metric]
        if shown.interval != interval:
            differences.append(
                f"{where}: {metric} interval {_brief(shown.interval)}, "
                f"recomputed {_brief(interval)}"
            )
        n_docs = documents_of(members, metric)
        if shown.n_docs != n_docs:
            differences.append(
                f"{where}: {metric} averaged over {shown.n_docs} documents, recomputed {n_docs}"
            )
        # Said only where it adds to the line above: for a metric with one value per document
        # the two numbers are the same.
        if shown.n_samples != len(values) and (shown.n_samples, len(values)) != (
            shown.n_docs,
            n_docs,
        ):
            differences.append(
                f"{where}: {metric} averaged over {shown.n_samples} values, "
                f"recomputed {len(values)}"
            )
        if shown.mean != mean:
            differences.append(f"{where}: {metric} mean {shown.mean!r}, recomputed {mean!r}")
        unpaired = unpaired_of(members, metric)
        if shown.unpaired_output_tables != unpaired:
            differences.append(
                f"{where}: {metric} with {_brief(shown.unpaired_output_tables)} output tables "
                f"without a partner, recomputed {_brief(unpaired)}"
            )
    return differences


#: How the oracle row is named in a finding.
_ORACLE = "the oracle row"


def _oracle_differences(
    report: Report,
    docs: tuple[DocRef, ...],
    metrics: tuple[str, ...],
    worst: dict[str, float],
    oracle: list[ScoreRecord],
    counts: _TableCounts,
    recomputed: tuple[str, ...],
) -> list[str]:
    """The oracle row's groups and bound checks against those recomputed from its records.

    The records are taken as they are: that ``oracle.jsonl`` is what the
    scorers give every reference rendering, one record per document, is V6's to
    show (rules 7 and 8). Here the row is aggregated like an engine with one
    repetition, with the same definitions and over the manifest's documents, so
    a document without a record counts as a failure, at the metric's ``worst``
    value, instead of leaving a group. Whether a metric applies to a document is
    what the oracle's records say.
    """
    by_key = {record.key: record for record in oracle}
    applies = _applicability(docs, metrics, oracle)

    def counted(doc: DocRef, repetition: int) -> str | None:
        record = by_key.get(AttemptKey(ORACLE_ROW.engine, ORACLE_ROW.config, doc.doc_id, 0))
        return None if record is None or repetition != 0 else record.status

    def values_of(members: list[DocRef], metric: str) -> list[float]:
        return [
            value
            for doc in members
            if applies[(doc.doc_id, metric)]
            for value in _document_samples(
                ORACLE_ROW, doc, metric, 1, by_key, worst[metric], counts.of(doc, metric)
            )
        ]

    def trees_of(members: list[DocRef], metric: str) -> list[str]:
        return [
            doc.tree_key
            for doc in members
            if applies[(doc.doc_id, metric)]
            for _ in range(counts.of(doc, metric) or 1)
        ]

    def documents_of(members: list[DocRef], metric: str) -> int:
        return sum(1 for doc in members if applies[(doc.doc_id, metric)])

    def unpaired_of(members: list[DocRef], metric: str) -> int | None:
        return _unpaired_output_tables(
            ORACLE_ROW, members, metric, 1, by_key, documents_of(members, metric)
        )

    shown = report.oracle
    differences: list[str] = []
    groups = _named_groups(
        _ORACLE, docs, shown.overall, shown.by_category, shown.by_producer, differences
    )
    for label, members, group in groups:
        differences += _group_differences(
            f"{_ORACLE} {label}",
            members,
            group,
            repetitions=1,
            metrics=metrics,
            recomputed=recomputed,
            counted=counted,
            statuses_from="oracle.jsonl",
            values_of=values_of,
            trees_of=trees_of,
            documents_of=documents_of,
            unpaired_of=unpaired_of,
        )

    expected: list[BaselineCheck] = []
    for bound in oracle_bounds(metrics):
        values = values_of(list(docs), bound.metric)
        observed = math.fsum(values) / len(values) if values else None
        expected.append(
            BaselineCheck(
                metric=bound.metric,
                kind=bound.kind,
                limit=bound.limit,
                observed=observed,
                n_docs=documents_of(list(docs), bound.metric),
                n_samples=len(values),
                within=None if observed is None else bound.holds(observed),
            )
        )
    if [check.metric for check in shown.checks] != [check.metric for check in expected]:
        differences.append(
            f"{_ORACLE}: the report's bound checks do not list exactly the metrics of the run spec"
        )
        return differences
    differences.extend(
        f"{_ORACLE}: its check on {theirs.metric} says {_check_text(theirs)}; "
        f"recomputed {_check_text(ours)}"
        for ours, theirs in zip(expected, shown.checks, strict=True)
        if ours != theirs
    )
    return differences


def _check_text(check: BaselineCheck) -> str:
    over = (
        f"{check.n_docs} documents"
        if check.n_samples == check.n_docs
        else f"{check.n_samples} values of {check.n_docs} documents"
    )
    return (
        f"{check.kind} {check.limit:g}, observed {check.observed!r} over {over}, "
        f"within {check.within}"
    )


def _brief(value: object) -> str:
    return "none" if value is None else repr(value)


def _pairwise_differences(
    report: Report,
    engines: tuple[EngineKey, ...],
    metrics: tuple[str, ...],
    recomputed: tuple[str, ...],
    docs: list[DocRef],
    document_values: _Values,
    document_trees: _Trees,
    documents: _Documents,
) -> list[str]:
    """The pairwise table: every pair once, in run-spec order, with paired intervals.

    Every pair must show ``metrics``; the differences of ``recomputed`` are compared. A
    difference is the first engine's mean minus the second's, whichever way a metric points.
    """
    expected = [
        (first, second) for index, first in enumerate(engines) for second in engines[index + 1 :]
    ]
    listed = [
        (EngineKey(pair.engine, pair.config), EngineKey(pair.other_engine, pair.other_config))
        for pair in report.pairwise
    ]
    if listed != expected:
        return ["the report's pairwise table does not list exactly the pairs of the run spec"]
    differences: list[str] = []
    for (first, second), pair in zip(expected, report.pairwise, strict=True):
        where = f"{first.engine}/{first.config} - {second.engine}/{second.config}"
        if sorted(pair.metrics) != sorted(metrics):
            differences.append(f"{where}: metrics differ from the run spec")
            continue
        for metric in recomputed:
            ours = document_values(first, docs, metric)
            theirs = document_values(second, docs, metric)
            shown = pair.metrics[metric]
            n_docs = documents(docs, metric)
            if shown.n_docs != n_docs:
                differences.append(
                    f"{where}: {metric} compared over {shown.n_docs} documents, recomputed {n_docs}"
                )
            if shown.n_samples != len(ours) and (shown.n_samples, len(ours)) != (
                shown.n_docs,
                n_docs,
            ):
                differences.append(
                    f"{where}: {metric} compared over {shown.n_samples} values, "
                    f"recomputed {len(ours)}"
                )
            trees = document_trees(docs, metric)
            difference = paired_difference(ours, theirs, trees) if ours else None
            if shown.difference != difference:
                differences.append(
                    f"{where}: {metric} difference {_brief(shown.difference)}, "
                    f"recomputed {_brief(difference)}"
                )
    return differences


def _baseline_differences(
    report: Report,
    engines: tuple[EngineKey, ...],
    metrics: tuple[str, ...],
    docs: list[DocRef],
    document_values: _Values,
    documents: _Documents,
) -> list[str]:
    """The baseline rows: the bounds of SPEC 3.7 next to means recomputed here."""
    expected: list[tuple[EngineKey, tuple[BaselineCheck, ...]]] = []
    for engine in engines:
        bounds = baseline_bounds(engine.engine, metrics)
        if not bounds:
            continue
        checks: list[BaselineCheck] = []
        for bound in bounds:
            values = document_values(engine, docs, bound.metric)
            observed = math.fsum(values) / len(values) if values else None
            checks.append(
                BaselineCheck(
                    metric=bound.metric,
                    kind=bound.kind,
                    limit=bound.limit,
                    observed=observed,
                    n_docs=documents(docs, bound.metric),
                    n_samples=len(values),
                    within=None if observed is None else bound.holds(observed),
                )
            )
        expected.append((engine, tuple(checks)))
    listed = [(EngineKey(row.adapter, row.config), row.checks) for row in report.baselines]
    if [engine for engine, _ in listed] != [engine for engine, _ in expected]:
        return ["the report's baseline rows do not list exactly the baselines of the run spec"]
    return [
        f"{engine.engine}/{engine.config}: the report's baseline row differs from the bounds "
        "and means recomputed here"
        for (engine, checks), (_, shown) in zip(expected, listed, strict=True)
        if checks != shown
    ]
