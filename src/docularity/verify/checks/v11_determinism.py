"""V11, determinism (SPEC 3.8).

    "Determinism: for adapters declared deterministic, a sampled re-run yields
    identical output_sha256."

Whether an engine is declared deterministic is read from its adapter
description (``adapter.yaml`` in the adapters directory of the harness), never
from the run directory: a run directory can be edited, and an engine that the
run directory alone could declare nondeterministic would excuse itself from this
check. The check then confirms, in this order:

1. **Declarations.** Every engine of the run spec has a readable adapter
   description. The receipt lists every engine exactly once, and the
   ``nondeterministic`` flag it recorded when the run started equals the one the
   description declares now. An engine declared nondeterministic is neither
   compared nor re-run.
2. **Within the run.** For every engine declared deterministic and every
   document, all recorded repetitions ended with the same status and the same
   output hash. This needs no container.
3. **The image.** For every engine of the run, deterministic or not, the image
   the receipt pins must be the one its adapter description declares, and must
   still resolve to the image ID the receipt recorded. An image that only the
   run directory names is never resolved or run: re-running it would say
   nothing about the adapter, and a receipt re-pinned to an image that
   reproduces edited attempt records would otherwise vouch for them.
4. **The image's origin** (question Q104, decided (d2) on 2026-12-04). For
   every engine of the run, deterministic or not, the ``revision`` label of
   that image must equal the revision of its adapter's build inputs in the
   adapters directory of the harness: the comparison ``docularity run`` makes
   before it starts (:func:`docularity.adapters.build.stale_pin_problem`, ADR
   0029 section 6), called here, not repeated. It catches adapter files edited
   after the run, which no longer show what ran, and a run made on a stale pin
   by a runner whose refusal was taken out. An image without the label, or with
   an empty one, cannot be shown to come from the files and is a finding too.
5. **The sample.** For every engine declared deterministic,
   :func:`sample_documents` chooses the documents to re-run, from a seed derived
   from the run id and the engine: one document of every category, and at least
   :data:`SAMPLE_MINIMUM` documents in all when the corpus has that many. A
   verifier may add a seed of their own, which whoever made the run could not
   have known; the check says which seed it used.
6. **The re-run.** Repetition 0 of every sampled document is converted once
   more on the image of point 3 (:func:`docularity.runner.execute.rerun_attempt`):
   the same request the runner made, the corpus document checked against its
   manifest hash, the run spec's timeout, a fresh work directory outside the run
   directory, and a container name of its own. The status and output hash it
   gives must equal those of the attempt record.

Whatever keeps a sampled attempt from being re-run, or an image from being
compared with its adapter's files, is a finding, never a pass: no container
runtime, a runtime that fails or refuses the request, a pinned image that is
not the declared one, is missing or is another image here, adapter files whose
revision cannot be computed, a corpus document that no longer has its manifest
hash, a sampled attempt without exactly one attempt record. Nothing is written
into the run directory, and no attempt or evidence record is added: a re-run is
not an attempt of the run.

Not checked here: whether every container of the run ran on the pinned image
(V2), and documents outside the sample, which are compared across their
repetitions only. The ``revision`` label is metadata that whoever builds an
image can set: point 4 stops a mistake (files edited without a rebuild) and a
cheap change (a runner whose refusal was patched out), not an image built by
hand with a label copied from the files. Rebuilding the image from the files
and comparing digests would show that; it is left to the slice that publishes
images (question Q104, the ROADMAP).
"""

from __future__ import annotations

import os
import tempfile
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Final

from docularity.adapters.build import stale_pin_problem
from docularity.adapters.contract import (
    ADAPTER_FILENAME,
    AdapterError,
    AdapterSpec,
    AttemptStatus,
)
from docularity.adapters.registry import get_adapter
from docularity.adapters.runtime import ContainerRuntime, ContainerRuntimeError, ImageInfo
from docularity.corpus.manifest import LoadedManifest, ManifestEntry
from docularity.jsonl import FileReadError, describe_error, read_regular_file, sha256_regular_file
from docularity.rng import Rng
from docularity.runner.attempts import AttemptKey, AttemptRecord
from docularity.runner.execute import RunError, container_name, rerun_attempt
from docularity.runner.layout import RunState
from docularity.runner.receipt import EngineReceipt, Receipt
from docularity.runner.spec import LoadedRunSpec
from docularity.scoring.aggregate import EngineKey
from docularity.verify.checks import Outcome
from docularity.verify.context import UnavailableError, VerifyContext, describe
from docularity.verify.model import summarize
from docularity.yamlio import MAX_YAML_BYTES

#: Fewest documents re-run per engine, when the corpus has that many.
SAMPLE_MINIMUM: Final = 5

#: First label of the stream that draws the sample; no other stream starts with it.
SAMPLE_STREAM: Final = "docularity.verify.v11.sample"

#: Prefix of the name of a container that re-runs an attempt. The rest of the name
#: is that of the run's container for the attempt, so the two never collide.
RERUN_NAME_PREFIX: Final = "docularity.verify."

#: At most this many sampled attempts are converted again at once, however many jobs
#: ``verify`` is given (ADR 0036). Each re-run is a container of its own with a work
#: directory of its own, so what it gives does not depend on the number; but each is held to
#: the run's timeout, and an engine that hits it only because too many others ran beside it
#: would be reported as a difference. Four is what the LibreOffice producer runs at once.
RERUN_PARALLELISM: Final = 4

#: Stands for the temporary work directory in a finding, whose path differs per verify.
_WORK_DIRECTORY: Final = "<work directory>"

#: What an engine's pinned image is here: the image, or why it cannot be used.
type _Pinned = ImageInfo | str


class _RerunError(Exception):
    """A sampled attempt could not be converted again; the message says why."""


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
    adapters_dir = load(context.adapters)
    outcome.findings.extend(
        f"cannot check determinism: {reason}" for reason in dict.fromkeys(reasons)
    )
    if spec is None or adapters_dir is None:
        return outcome

    engines = context.engines()
    declared = _declarations(adapters_dir, engines, outcome)
    deterministic = [
        engine for engine in engines if engine in declared and not declared[engine].nondeterministic
    ]
    if receipt is not None:
        _check_receipt(receipt, engines, declared, outcome)
    compared = 0
    if attempts is not None:
        compared = _check_repetitions(attempts, deterministic, outcome)

    runtime: ContainerRuntime | None = None
    no_runtime = ""
    pinned: dict[EngineKey, _Pinned] = {}
    origins = 0
    if receipt is not None and declared:
        try:
            runtime = context.container_runtime()
        except UnavailableError as exc:
            no_runtime = str(exc)
            outcome.findings.append(
                f"cannot compare the engines' images with their adapters' files: {exc}"
            )
        else:
            pinned = _pinned_images(runtime, receipt, engines, declared)
            origins = _check_origins(adapters_dir, pinned, outcome)

    sampled = rerun = 0
    if (
        deterministic
        and state is not None
        and receipt is not None
        and manifest is not None
        and attempts is not None
    ):
        samples = [
            (
                engine,
                sample_documents(
                    state.run_id, engine, manifest.manifest.documents, seed=context.sample_seed
                ),
            )
            for engine in deterministic
        ]
        sampled = sum(len(documents) for _, documents in samples)
        if runtime is None:
            outcome.findings.append(f"cannot re-run the sampled attempts: {no_runtime}")
        else:
            rerun = _check_reruns(
                state,
                spec,
                manifest,
                attempts,
                declared,
                pinned,
                samples,
                runtime,
                outcome,
                min(context.jobs, RERUN_PARALLELISM),
            )

    unknown = len(engines) - len(declared)
    outcome.checked = (
        f"{rerun} of {sampled} sampled attempt(s) re-run for {len(deterministic)} engine(s) "
        f"declared deterministic; {len(declared) - len(deterministic)} engine(s) declared "
        f"nondeterministic, not re-run"
        + (f"; {unknown} engine(s) whose declaration cannot be read" if unknown else "")
        + f"; {compared} attempt record(s) compared across repetitions"
        + f"; {origins} of {len(engines)} engine image(s) compared with their adapter's files"
        + (
            "; sample drawn from the run alone"
            if context.sample_seed is None
            else f"; sample drawn with the verifier's seed {context.sample_seed}"
        )
    )
    return outcome


def _declarations(
    adapters_dir: Path, engines: Sequence[EngineKey], outcome: Outcome
) -> dict[EngineKey, AdapterSpec]:
    """Each engine's adapter description, which declares its determinism and its image.

    An engine whose description cannot be read is left out, with a finding: it
    is not known to be exempt, so it is not treated as exempt. Before
    :func:`~docularity.adapters.registry.get_adapter` parses the description, it
    is read once with a size bound and without blocking, so that whatever stands
    in its place is refused instead of read without end.
    """
    declared: dict[EngineKey, AdapterSpec] = {}
    descriptions: dict[str, AdapterSpec | None] = {}
    for engine in engines:
        if engine.engine not in descriptions:
            try:
                read_regular_file(
                    adapters_dir / engine.engine / ADAPTER_FILENAME, limit=MAX_YAML_BYTES
                )
                descriptions[engine.engine] = get_adapter(adapters_dir, engine.engine)
            except (FileReadError, AdapterError) as exc:
                descriptions[engine.engine] = None
                outcome.findings.append(
                    f"cannot tell whether adapter {engine.engine!r} is declared deterministic: "
                    f"{exc}"
                )
        description = descriptions[engine.engine]
        if description is not None:
            declared[engine] = description
    return declared


def _kind(nondeterministic: bool) -> str:
    return "nondeterministic" if nondeterministic else "deterministic"


def _check_receipt(
    receipt: Receipt,
    engines: Sequence[EngineKey],
    declared: dict[EngineKey, AdapterSpec],
    outcome: Outcome,
) -> None:
    """The receipt lists each engine once, with the flag its description declares."""
    for engine in engines:
        where = f"{engine.engine}/{engine.config}"
        entries = _pinned(receipt, engine)
        if len(entries) != 1:
            outcome.findings.append(
                f"receipt.json lists engine {where} {len(entries)} time(s), not once: what the "
                "run recorded about its declaration and its image is not known"
            )
            continue
        description = declared.get(engine)
        if description is not None and entries[0].nondeterministic != description.nondeterministic:
            outcome.findings.append(
                f"receipt.json records engine {where} as {_kind(entries[0].nondeterministic)}, "
                f"but its adapter description declares it {_kind(description.nondeterministic)}"
            )


def _pinned(receipt: Receipt, engine: EngineKey) -> list[EngineReceipt]:
    return [
        entry
        for entry in receipt.engines
        if (entry.adapter, entry.config) == (engine.engine, engine.config)
    ]


def _check_repetitions(
    attempts: Sequence[AttemptRecord], deterministic: Sequence[EngineKey], outcome: Outcome
) -> int:
    """Every repetition of a document by a deterministic engine ended the same way.

    Returns the number of attempt records compared.
    """
    order = {engine: index for index, engine in enumerate(deterministic)}
    groups: dict[tuple[int, str], list[AttemptRecord]] = {}
    for attempt in attempts:
        index = order.get(EngineKey(attempt.engine, attempt.config))
        if index is not None:
            groups.setdefault((index, attempt.doc_id), []).append(attempt)

    differing: list[str] = []
    for index, doc_id in sorted(groups):
        records = sorted(groups[index, doc_id], key=lambda record: record.repetition)
        first = records[0]
        others = [
            f"#{record.repetition} {record.status}"
            + (" with another output" if record.status == first.status else "")
            for record in records[1:]
            if (record.status, record.output_sha256) != (first.status, first.output_sha256)
        ]
        if others:
            engine = deterministic[index]
            differing.append(
                f"{engine.engine}/{engine.config}/{doc_id} "
                f"(#{first.repetition} {first.status}; {', '.join(others)})"
            )
    if differing:
        outcome.findings.append(
            summarize(
                "document(s) whose repetitions by an engine declared deterministic ended "
                "differently within the run",
                differing,
            )
        )
    return sum(len(records) for records in groups.values())


def sample_documents(
    run_id: str,
    engine: EngineKey,
    documents: Sequence[ManifestEntry],
    *,
    seed: int | None = None,
) -> list[ManifestEntry]:
    """The documents whose attempts V11 converts again for ``engine``, in manifest order.

    Without ``seed`` the sample follows from the run alone, so whoever made the
    run can work out which attempts will be converted again. A verifier who
    does not want that names a seed of their own (``docularity verify
    --sample-seed``): it becomes one more label of the stream, the sample stays
    a function of its inputs, and nobody could have known it when the run was
    made.

    The rule, exactly:

    1. The documents are grouped by category. Categories are taken in the order
       in which they first appear in the manifest, and the documents of each in
       manifest order.
    2. A :class:`~docularity.rng.Rng` stream is seeded from the labels
       (:data:`SAMPLE_STREAM`, run id, adapter, config). For each category it
       derives a child stream, labelled with the category, which shuffles that
       category's documents.
    3. The shuffled documents are lined up round by round: the first of every
       category, in category order; then the second of every category that has
       one; and so on.
    4. The sample is the first ``max(c, min(SAMPLE_MINIMUM, n))`` of them, for
       ``c`` categories and ``n`` documents: one document of every category, and
       at least :data:`SAMPLE_MINIMUM` documents in all when the corpus has that
       many, filled up category by category in manifest order.

    The same run and engine always give the same sample, and nobody chooses
    it. Each category has its own stream, so the documents of one category do
    not change which document of another is drawn first.
    """
    labels: tuple[str | int, ...] = (SAMPLE_STREAM, run_id, engine.engine, engine.config)
    stream = Rng.from_labels(*labels) if seed is None else Rng.from_labels(*labels, seed)
    categories: dict[str, list[ManifestEntry]] = {}
    for entry in documents:
        categories.setdefault(entry.category, []).append(entry)
    orders = [stream.derive(category).shuffled(members) for category, members in categories.items()]
    lined_up = [
        order[position]
        for position in range(max((len(order) for order in orders), default=0))
        for order in orders
        if position < len(order)
    ]
    size = max(len(orders), min(SAMPLE_MINIMUM, len(documents)))
    chosen = {entry.id for entry in lined_up[:size]}
    return [entry for entry in documents if entry.id in chosen]


def _pinned_images(
    runtime: ContainerRuntime,
    receipt: Receipt,
    engines: Sequence[EngineKey],
    declared: dict[EngineKey, AdapterSpec],
) -> dict[EngineKey, _Pinned]:
    """The image each engine ran on, as the runtime knows it here, or why it cannot be used.

    Every engine with a readable declaration that the receipt lists once, in
    the run spec's order; the others are findings of their own already.
    """
    pinned: dict[EngineKey, _Pinned] = {}
    for engine in engines:
        entries = _pinned(receipt, engine)
        if engine in declared and len(entries) == 1:
            pinned[engine] = _pinned_image(runtime, entries[0], declared[engine].image)
    return pinned


def _pinned_image(runtime: ContainerRuntime, pinned: EngineReceipt, declared: str) -> _Pinned:
    """The image the receipt pins, or why it cannot be used here.

    Only the image the adapter description declares is ever resolved: a
    reference that the run directory alone names may lead to any image, and the
    runtime may pull it. What the receipt holds is not quoted; the image ID the
    runtime reports is.
    """
    if pinned.image_declared != declared:
        return "receipt.json pins it to another image than its adapter description declares"
    try:
        image = runtime.resolve_image(declared)
    except (ContainerRuntimeError, ValueError) as exc:
        return (
            "the container runtime failed to resolve its pinned image: "
            f"{_one_line(describe_error(exc))}"
        )
    if image is None:
        return "its pinned image cannot be found by the container runtime here"
    if image.image_id != pinned.image_id:
        return (
            f"its pinned image resolves to {image.image_id} here, not to the image ID "
            "receipt.json records for the run"
        )
    return image


def _check_origins(adapters_dir: Path, pinned: dict[EngineKey, _Pinned], outcome: Outcome) -> int:
    """Each engine's image carries the revision of its adapter's files; returns how many were
    compared."""
    compared = 0
    for engine, image in pinned.items():
        where = f"{engine.engine}/{engine.config}"
        if isinstance(image, str):
            outcome.findings.append(
                f"the image of engine {where} cannot be compared with its adapter's files: {image}"
            )
            continue
        compared += 1
        problem = _origin_problem(adapters_dir / engine.engine, engine.engine, image)
        if problem is not None:
            outcome.findings.append(
                f"engine {where}: the image it ran on is not shown to be built from its "
                f"adapter's files here: {problem}"
            )
    return compared


def _origin_problem(adapter_dir: Path, name: str, image: ImageInfo) -> str | None:
    """What :func:`stale_pin_problem` says of ``image`` and the adapter's files, on one line.

    The adapter's directory is named by the adapter's name, so that the same
    run gives the same findings wherever the harness lies.
    """
    try:
        problem = stale_pin_problem(name, adapter_dir, image, advise_rebuild=False)
    except OSError as exc:
        problem = f"adapter {name!r}: its files cannot be read: {describe_error(exc)}"
    if problem is None:
        return None
    try:
        locations = (str(adapter_dir.resolve()), str(adapter_dir))
    except (OSError, RuntimeError):
        locations = (str(adapter_dir),)
    for location in dict.fromkeys(locations):
        problem = problem.replace(location, name)
    return _one_line(problem)


def _check_reruns(
    state: RunState,
    spec: LoadedRunSpec,
    manifest: LoadedManifest,
    attempts: Sequence[AttemptRecord],
    declared: dict[EngineKey, AdapterSpec],
    pinned: dict[EngineKey, _Pinned],
    samples: Sequence[tuple[EngineKey, list[ManifestEntry]]],
    runtime: ContainerRuntime,
    outcome: Outcome,
    at_once: int,
) -> int:
    """Re-run every sampled attempt and compare it with its record; returns how many ran.

    Up to ``at_once`` attempts are converted at the same time. The findings are made
    afterwards, from the results in the order of the samples, so they read the same for any
    ``at_once``.
    """
    records: dict[AttemptKey, list[AttemptRecord]] = {}
    for attempt in attempts:
        records.setdefault(attempt.key, []).append(attempt)

    #: In sample order: the attempt, and its one record or why there is nothing to compare.
    planned: list[tuple[AttemptKey, EngineKey, ManifestEntry, AttemptRecord | str]] = []
    for engine, documents in samples:
        image = pinned.get(engine)
        if image is None:
            continue
        if isinstance(image, str):
            outcome.findings.append(
                f"engine {engine.engine}/{engine.config} cannot be re-run, so its determinism "
                f"cannot be checked: {image}"
            )
            continue
        for entry in documents:
            key = AttemptKey(engine.engine, engine.config, entry.id, 0)
            recorded = records.get(key, [])
            if len(recorded) == 1:
                planned.append((key, engine, entry, recorded[0]))
            else:
                count = "no attempt record" if not recorded else f"{len(recorded)} attempt records"
                planned.append((key, engine, entry, f"{count} to compare with"))

    def convert(
        plan: tuple[AttemptKey, EngineKey, ManifestEntry, AttemptRecord | str],
    ) -> tuple[AttemptStatus, str | None] | _RerunError | None:
        key, engine, entry, record = plan
        if isinstance(record, str):
            return None
        try:
            return _rerun(
                state, key, declared[engine].image, manifest, entry, spec.spec.timeout_s, runtime
            )
        except _RerunError as exc:
            return exc

    if at_once > 1 and len(planned) > 1:
        with ThreadPoolExecutor(max_workers=at_once, thread_name_prefix="docularity-rerun") as pool:
            results = list(pool.map(convert, planned))
    else:
        results = [convert(plan) for plan in planned]

    differing: list[str] = []
    blocked: list[str] = []
    rerun = 0
    for (key, _engine, _entry, record), result in zip(planned, results, strict=True):
        if isinstance(record, str):
            blocked.append(f"{describe(key)} ({record})")
        elif isinstance(result, _RerunError):
            blocked.append(f"{describe(key)} ({result})")
        elif result is not None:
            rerun += 1
            status, output_sha256 = result
            if (status, output_sha256) != (record.status, record.output_sha256):
                shown = status if status != record.status else f"{status} with another output"
                differing.append(f"{describe(key)} (attempt log: {record.status}, re-run: {shown})")
    if differing:
        outcome.findings.append(
            summarize("sampled attempt(s) whose re-run differs from the attempt record", differing)
        )
    if blocked:
        outcome.findings.append(summarize("sampled attempt(s) that could not be re-run", blocked))
    return rerun


def _rerun(
    state: RunState,
    key: AttemptKey,
    image_ref: str,
    manifest: LoadedManifest,
    entry: ManifestEntry,
    timeout_s: float,
    runtime: ContainerRuntime,
) -> tuple[AttemptStatus, str | None]:
    """Status and output hash of a fresh conversion of ``key``'s document, made outside the run.

    The corpus document is hashed first, with a size bound and without
    blocking, so that whatever stands in its place is refused before it is
    copied. The work directory is removed whatever happens.
    """
    document = manifest.doc_path(entry)
    try:
        digest = sha256_regular_file(document)
    except FileReadError as exc:
        raise _RerunError(
            f"the corpus document cannot be read: {_located(str(exc), manifest.root)}"
        ) from exc
    if digest is None:
        raise _RerunError(f"the corpus document {entry.path} is missing")
    if digest != entry.sha256:
        raise _RerunError(f"the corpus document {entry.path} no longer has its manifest SHA-256")
    try:
        with tempfile.TemporaryDirectory(
            prefix="docularity-verify-", ignore_cleanup_errors=True
        ) as scratch:
            work = Path(scratch)
            try:
                return rerun_attempt(
                    run_id=state.run_id,
                    key=key,
                    image_ref=image_ref,
                    document=document,
                    sha256=entry.sha256,
                    fmt=entry.format,
                    timeout_s=timeout_s,
                    runtime=runtime,
                    work_dir=work / "work",
                    name=RERUN_NAME_PREFIX + container_name(state.run_id, state.token, key),
                )
            except ContainerRuntimeError as exc:
                raise _RerunError(
                    f"the container runtime failed: {_located(str(exc), manifest.root, work)}"
                ) from exc
            except RunError as exc:
                raise _RerunError(_located(str(exc), manifest.root, work)) from exc
            except (OSError, ValueError) as exc:
                problem = _located(describe_error(exc), manifest.root, work)
                raise _RerunError(f"the re-run could not be made: {problem}") from exc
    except OSError as exc:
        raise _RerunError(f"no work directory could be created: {describe_error(exc)}") from exc


def _located(text: str, corpus: Path, work: Path | None = None) -> str:
    """``text`` on one line, with the paths of the corpus and the work directory left out.

    Paths inside the corpus are written relative to it, as V1 writes them, and
    the temporary work directory, whose path differs on every verify, as
    :data:`_WORK_DIRECTORY`: the same run must give the same findings wherever
    its corpus lies.
    """
    if work is not None:
        for path in dict.fromkeys((str(work.resolve()), str(work))):
            text = text.replace(path, _WORK_DIRECTORY)
    return _one_line(text.replace(f"{corpus}{os.sep}", ""))


def _one_line(text: str) -> str:
    return " ".join(text.split())
