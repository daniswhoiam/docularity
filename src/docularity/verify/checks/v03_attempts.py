"""V3, attempt completeness (SPEC 3.8).

    "Exactly engines x docs x repetitions attempt records, no duplicates, none
    missing."

The expected set comes from the run spec and the pinned corpus manifest, never
from the attempt log itself. Both are files in the run directory, so V3 also
checks what anchors them to the run that actually executed:

1. **Pins.** The run id ends with the first 8 hex characters of the SHA-256 of
   ``run.yaml`` (ADR 0004, point 10), and the receipt pins exactly this
   ``run.yaml`` and the corpus manifest in use.
2. **Engines.** The receipt lists the engines of the run spec, in order.
3. **Completeness.** The attempt log holds engines x documents x repetitions
   records: none missing, none twice, none outside the run.
4. **Evidence.** ``evidence.jsonl`` holds exactly one record per attempt record
   and none without one: the runner writes it first, so evidence of an attempt
   the log no longer shows means the log was edited.
5. **Run ids.** Every attempt record, every evidence record and the receipt
   carry the run id of ``run.json``.
6. **Containers.** Every evidence record names the container this execution
   gave that attempt: the name is built from the run id, the token ``run.json``
   fixed when the run started, and the attempt. No container stands behind two
   attempts. A run id only says when a run started and with which spec, so two
   executions started within the same second share one; the token does not: it
   is drawn at random when a run starts, so it differs even between executions
   started in the same directory at the same clock reading, and a record copied
   in from such a sibling execution is found by it.

Completeness is judged without enumerating the expected set, so its cost
depends on the attempt log, not on a repetition count written in a file.
A forger who rewrites all of these consistently is not caught here (ADR 0008).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterator, Sequence
from itertools import islice

from docularity.corpus.manifest import LoadedManifest
from docularity.runner.attempts import AttemptKey, AttemptRecord, ContainerEvidence
from docularity.runner.execute import container_name
from docularity.runner.receipt import Receipt
from docularity.runner.spec import LoadedRunSpec
from docularity.scoring.aggregate import DocRef, EngineKey
from docularity.verify.checks import Outcome
from docularity.verify.context import UnavailableError, VerifyContext, describe
from docularity.verify.model import MAX_EXAMPLES, summarize


def check(context: VerifyContext) -> Outcome:
    outcome = Outcome()
    reasons: list[str] = []

    def load[T](accessor: Callable[[], T]) -> T | None:
        try:
            return accessor()
        except UnavailableError as exc:
            reasons.append(str(exc))
            return None

    state = load(context.state)
    spec = load(context.spec)
    receipt = load(context.receipt)
    manifest = load(context.manifest)
    attempts = load(context.attempts)
    evidence = load(context.evidence)
    outcome.findings.extend(
        f"cannot check attempt completeness: {reason}" for reason in dict.fromkeys(reasons)
    )
    run_id = state.run_id if state is not None else None

    outcome.findings.extend(_pin_findings(run_id, spec, receipt, manifest))
    if spec is not None and manifest is not None and attempts is not None:
        engines = context.engines()
        docs = context.docs()
        repetitions = spec.spec.repetitions
        total = len(engines) * len(docs) * repetitions
        outcome.checked = (
            f"{len(attempts)} attempt records against {len(engines)} engine(s) x {len(docs)} "
            f"document(s) x {repetitions} repetition(s) = {total} expected"
        )
        outcome.findings.extend(completeness(attempts, engines, docs, repetitions))
    if attempts is not None and evidence is not None:
        outcome.findings.extend(_evidence_findings(attempts, [item.key for item in evidence]))
    if run_id is not None:
        outcome.findings.extend(_run_id_findings(run_id, attempts, evidence, receipt))
    if state is not None and evidence is not None:
        outcome.findings.extend(_container_findings(state.run_id, state.token, evidence))
    return outcome


def _pin_findings(
    run_id: str | None,
    spec: LoadedRunSpec | None,
    receipt: Receipt | None,
    manifest: LoadedManifest | None,
) -> list[str]:
    """The run id and the receipt name this run.yaml, this manifest and these engines."""
    findings: list[str] = []
    if spec is not None and run_id is not None and not run_id.endswith(f"-{spec.sha256[:8]}"):
        findings.append(
            f"run id {run_id!r} does not end with the first 8 hex characters of the "
            f"SHA-256 of run.yaml ({spec.sha256[:8]})"
        )
    if spec is not None and receipt is not None:
        if receipt.run_spec_sha256 != spec.sha256:
            findings.append(
                f"receipt.json pins run spec {receipt.run_spec_sha256}, but run.yaml "
                f"hashes to {spec.sha256}"
            )
        listed = [f"{engine.adapter}/{engine.config}" for engine in receipt.engines]
        wanted = [f"{engine.adapter}/{engine.config}" for engine in spec.spec.engines]
        if listed != wanted:
            findings.append(
                f"receipt.json lists the engines {', '.join(listed)}; the run spec lists "
                f"{', '.join(wanted)}"
            )
    if (
        receipt is not None
        and manifest is not None
        and receipt.corpus_manifest_sha256 != manifest.sha256
    ):
        findings.append(
            f"receipt.json pins corpus manifest {receipt.corpus_manifest_sha256}, but the "
            f"manifest in use hashes to {manifest.sha256}"
        )
    return findings


def _run_id_findings(
    run_id: str,
    attempts: Sequence[AttemptRecord] | None,
    evidence: Sequence[ContainerEvidence] | None,
    receipt: Receipt | None,
) -> list[str]:
    """Every record of the run carries the run id of run.json."""
    findings: list[str] = []
    if attempts is not None:
        foreign = [describe(attempt.key) for attempt in attempts if attempt.run_id != run_id]
        if foreign:
            findings.append(summarize("attempt(s) carrying another run id", foreign))
    if evidence is not None:
        foreign = [describe(item.key) for item in evidence if item.run_id != run_id]
        if foreign:
            findings.append(summarize("evidence record(s) carrying another run id", foreign))
    if receipt is not None and receipt.run_id != run_id:
        findings.append(f"receipt.json carries run id {receipt.run_id!r}, run.json {run_id!r}")
    return findings


def _container_findings(
    run_id: str, token: str, evidence: Sequence[ContainerEvidence]
) -> list[str]:
    """Every container is the one this execution created for its attempt, and no other's."""
    findings: list[str] = []
    foreign = [
        describe(item.key)
        for item in evidence
        if item.container_name != container_name(run_id, token, item.key)
    ]
    if foreign:
        findings.append(
            summarize(
                "evidence record(s) naming a container that this execution did not create "
                "for that attempt",
                foreign,
            )
        )
    seen = Counter(item.container_id for item in evidence)
    shared = [describe(item.key) for item in evidence if seen[item.container_id] > 1]
    if shared:
        findings.append(summarize("evidence record(s) sharing a container with another", shared))
    return findings


def completeness(
    attempts: Sequence[AttemptRecord],
    engines: Sequence[EngineKey],
    docs: Sequence[DocRef],
    repetitions: int,
) -> list[str]:
    """What is wrong with an attempt log, judged against engines x docs x repetitions.

    Time and memory are linear in the attempt log and the corpus, whatever the
    repetition count: membership is tested rather than looked up in an
    enumerated expected set, and the missing attempts are counted, with only the
    first few of them listed.
    """
    engine_set = frozenset(engines)
    doc_ids = frozenset(doc.doc_id for doc in docs)

    def expected(key: AttemptKey) -> bool:
        return (
            EngineKey(key.engine, key.config) in engine_set
            and key.doc_id in doc_ids
            and 0 <= key.repetition < repetitions
        )

    counts = Counter(attempt.key for attempt in attempts)
    total = len(engines) * len(docs) * repetitions
    n_missing = total - sum(1 for key in counts if expected(key))
    findings: list[str] = []
    if len(attempts) != total:
        findings.append(
            f"the attempt log holds {len(attempts)} records; {len(engines)} engine(s) x "
            f"{len(docs)} document(s) x {repetitions} repetition(s) call for {total}"
        )
    if n_missing:
        first = islice(
            (key for key in _in_run_order(engines, docs, repetitions) if key not in counts),
            MAX_EXAMPLES,
        )
        findings.append(
            summarize("attempt(s) missing", [describe(key) for key in first], total=n_missing)
        )
    duplicated = [describe(key) for key in sorted(counts) if counts[key] > 1]
    if duplicated:
        findings.append(summarize("attempt(s) recorded more than once", duplicated))
    unexpected = [describe(key) for key in sorted(counts) if not expected(key)]
    if unexpected:
        findings.append(
            summarize("attempt(s) for an engine, document or repetition not in the run", unexpected)
        )
    return findings


def _in_run_order(
    engines: Sequence[EngineKey], docs: Sequence[DocRef], repetitions: int
) -> Iterator[AttemptKey]:
    """Every expected attempt, generated one at a time in run-spec order."""
    for engine in engines:
        for doc in docs:
            for repetition in range(repetitions):
                yield AttemptKey(engine.engine, engine.config, doc.doc_id, repetition)


def _evidence_findings(
    attempts: Sequence[AttemptRecord], evidence: Sequence[AttemptKey]
) -> list[str]:
    """Exactly one evidence record per attempt record, and no evidence without one."""
    recorded = Counter(attempt.key for attempt in attempts)
    witnessed = Counter(evidence)
    findings: list[str] = []
    lacking = [describe(key) for key in sorted(recorded) if witnessed[key] < recorded[key]]
    if lacking:
        findings.append(summarize("attempt record(s) without an evidence record", lacking))
    surplus = [describe(key) for key in sorted(recorded) if witnessed[key] > recorded[key]]
    if surplus:
        findings.append(summarize("attempt(s) with more than one evidence record", surplus))
    orphans = [describe(key) for key in evidence if key not in recorded]
    if orphans:
        findings.append(summarize("evidence record(s) without an attempt record", orphans))
    return findings
