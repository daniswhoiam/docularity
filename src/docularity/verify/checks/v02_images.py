"""V2, adapter images (SPEC 3.8).

    "Every adapter image is referenced by digest, and the pulled digest equals
    the declared one."

The receipt says which image each engine was pinned to and what the runtime
resolved it to. The evidence says which image each container ran from, as the
container runtime reported it after the container ran (ADR 0004, point 1). The
check ties the two together, to the run spec, and to the adapters of the
checkout that verifies:

1. **Engines.** Every engine of the run spec has exactly one entry in the
   receipt, and the receipt pins no other.
2. **Pins.** Each entry declares its image by digest (``repo@sha256:<64 hex>``),
   records that same digest, and records the runtime's image ID. What the
   runtime said about the image when the run started ties the two together:
   the declared reference is one of the names the runtime knew the image by,
   or the image ID is the declared digest. This is the rule the runner applies
   before the first attempt, applied again to what it recorded.
3. **Containers.** Every attempt of the attempt log has exactly one evidence
   record, and the two logs are not both empty (every run has an attempt).
   Every container was created from the reference its engine declares
   and ran from the image ID the receipt records for that engine: all
   containers of an engine ran from the pinned image, and from the same one.
4. **Declarations.** Each receipt entry is what the adapter declares:
   ``adapter.yaml`` in the adapters directory names the same image, engine,
   engine version, licence and determinism, and declares the config. If it
   does not, the run was not made with the adapters of this checkout, and a
   run is verified with the checkout it was made with.

Not checked: V2 does not ask a container runtime whether the image is still
there or still resolves as recorded, so a run can be judged by V2 on a machine
that never had its images. V11 does ask, for the engines it converts again.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Sequence
from pathlib import Path

from docularity.adapters.contract import (
    ADAPTER_FILENAME,
    AdapterError,
    AdapterSpec,
    image_digest,
    load_adapter,
)
from docularity.jsonl import FileReadError, describe_error, read_regular_file
from docularity.runner.attempts import AttemptRecord, ContainerEvidence
from docularity.runner.receipt import EngineReceipt, Receipt
from docularity.runner.spec import LoadedRunSpec
from docularity.verify.checks import Outcome
from docularity.verify.context import UnavailableError, VerifyContext, describe
from docularity.verify.model import summarize
from docularity.yamlio import MAX_YAML_BYTES

#: What this check shows for an attempt, given exactly one evidence record.
_SHOWS = "the pinned image ran"

#: The explanation that follows a difference between the receipt and an adapter.
_OTHER_CHECKOUT = (
    "The run was not made with the adapters of this checkout; a run is verified with the "
    "checkout it was made with."
)

type _Engine = tuple[str, str]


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
    receipt = load(context.receipt)
    attempts = load(context.attempts)
    evidence = load(context.evidence)
    outcome.findings.extend(
        f"cannot check the images: {reason}" for reason in dict.fromkeys(reasons)
    )

    if spec is not None and receipt is not None:
        outcome.findings.extend(_engine_findings(spec, receipt))
    if receipt is not None:
        outcome.findings.extend(_pin_findings(receipt))
    if attempts is not None and evidence is not None:
        outcome.findings.extend(_coverage_findings(attempts, evidence))
    if receipt is not None and evidence is not None:
        outcome.findings.extend(_container_findings(receipt, evidence))
    if receipt is not None:
        outcome.findings.extend(_declaration_findings(context, receipt))
        compared = len(evidence) if evidence is not None else 0
        outcome.checked = (
            f"{len(receipt.engines)} engine(s) of receipt.json against the run spec and "
            f"their adapter descriptions, {compared} container(s) against their engine's pin"
        )
    return outcome


def _name(engine: _Engine) -> str:
    return f"{engine[0]}/{engine[1]}"


def _engine_findings(spec: LoadedRunSpec, receipt: Receipt) -> list[str]:
    """Rule 1: the receipt pins exactly the engines of the run spec, each once."""
    wanted = [(engine.adapter, engine.config) for engine in spec.spec.engines]
    pinned = Counter((entry.adapter, entry.config) for entry in receipt.engines)
    findings: list[str] = []
    unpinned = [_name(engine) for engine in wanted if pinned[engine] == 0]
    if unpinned:
        findings.append(
            summarize("engine(s) of the run spec without an entry in receipt.json", unpinned)
        )
    repeated = [_name(engine) for engine, count in pinned.items() if count > 1]
    if repeated:
        findings.append(summarize("engine(s) with more than one entry in receipt.json", repeated))
    listed = set(wanted)
    foreign = [_name(engine) for engine in pinned if engine not in listed]
    if foreign:
        findings.append(
            summarize("engine(s) in receipt.json that the run spec does not list", foreign)
        )
    return findings


def _pin_findings(receipt: Receipt) -> list[str]:
    """Rule 2: each entry is pinned by digest and records what that digest resolved to."""
    undeclared: list[str] = []
    unresolved: list[str] = []
    mismatched: list[str] = []
    unidentified: list[str] = []
    untied: list[str] = []
    for entry in receipt.engines:
        where = f"{entry.adapter}/{entry.config}"
        declared = image_digest(entry.image_declared)
        if declared is None:
            undeclared.append(where)
        if entry.image_digest is None:
            unresolved.append(where)
        elif entry.image_digest != declared:
            mismatched.append(where)
        if not entry.image_id:
            unidentified.append(where)
        elif declared is not None and not (
            entry.image_declared in entry.image_repo_digests or entry.image_id == declared
        ):
            untied.append(where)
    findings: list[str] = []
    if undeclared:
        findings.append(
            summarize(
                "engine(s) whose declared image is not referenced by digest (repo@sha256:<64 hex>)",
                undeclared,
            )
        )
    if unresolved:
        findings.append(
            summarize("engine(s) for which receipt.json records no resolved digest", unresolved)
        )
    if mismatched:
        findings.append(
            summarize(
                "engine(s) whose recorded digest is not the digest of the declared image",
                mismatched,
            )
        )
    if unidentified:
        findings.append(
            summarize("engine(s) for which receipt.json records no image ID", unidentified)
        )
    if untied:
        findings.append(
            summarize(
                "engine(s) whose recorded image is not tied to the declared digest: the "
                "runtime did not know the image by the declared reference, and its image ID "
                "is not the digest",
                untied,
            )
        )
    return findings


def _coverage_findings(
    attempts: Sequence[AttemptRecord], evidence: Sequence[ContainerEvidence]
) -> list[str]:
    """Every attempt of the attempt log has exactly one evidence record.

    V3 judges this as well. Here it says for which attempts the check can show
    nothing: without exactly one record, nothing tells which container ran it.
    Every run has at least one attempt, so two empty logs show nothing at all.
    """
    if not attempts and not evidence:
        return [
            f"cannot show that {_SHOWS}: neither the attempt log nor evidence.jsonl holds a record"
        ]
    witnessed = Counter(item.key for item in evidence)
    keys = list(dict.fromkeys(attempt.key for attempt in attempts))
    findings: list[str] = []
    unwitnessed = [describe(key) for key in keys if witnessed[key] == 0]
    if unwitnessed:
        findings.append(
            f"cannot show that {_SHOWS} for "
            + summarize("attempt(s) without an evidence record", unwitnessed)
        )
    ambiguous = [describe(key) for key in keys if witnessed[key] > 1]
    if ambiguous:
        findings.append(
            f"cannot show that {_SHOWS} for "
            + summarize("attempt(s) with more than one evidence record", ambiguous)
        )
    return findings


def _container_findings(receipt: Receipt, evidence: Sequence[ContainerEvidence]) -> list[str]:
    """Rule 3: every container ran from its engine's pinned image."""
    pins: dict[_Engine, EngineReceipt] = {}
    for entry in receipt.engines:
        pins.setdefault((entry.adapter, entry.config), entry)
    unpinned: list[str] = []
    other_reference: list[str] = []
    other_image: list[str] = []
    for item in evidence:
        pin = pins.get((item.engine, item.config))
        if pin is None:
            unpinned.append(describe(item.key))
            continue
        if item.image_ref != pin.image_declared:
            other_reference.append(describe(item.key))
        if item.image_id != pin.image_id:
            other_image.append(describe(item.key))
    findings: list[str] = []
    if unpinned:
        findings.append(summarize("container(s) of an engine receipt.json does not pin", unpinned))
    if other_reference:
        findings.append(
            summarize(
                "container(s) created from another image reference than their engine declares",
                other_reference,
            )
        )
    if other_image:
        findings.append(
            summarize(
                "container(s) that ran from another image than the one receipt.json records "
                "for their engine",
                other_image,
            )
        )
    return findings


def _declaration_findings(context: VerifyContext, receipt: Receipt) -> list[str]:
    """Rule 4: each receipt entry is what the adapter of this checkout declares."""
    try:
        adapters = context.adapters()
    except UnavailableError as exc:
        return [f"cannot compare receipt.json with the adapter descriptions: {exc}"]
    if not _is_directory(adapters):
        return [
            "cannot compare receipt.json with the adapter descriptions: the adapters "
            f"directory {adapters} does not exist or is not a directory"
        ]

    descriptions: dict[str, AdapterSpec | None] = {}
    unreadable: list[str] = []
    differing: list[str] = []
    for entry in receipt.engines:
        if entry.adapter not in descriptions:
            try:
                descriptions[entry.adapter] = _description(adapters / entry.adapter)
            except AdapterError as exc:
                descriptions[entry.adapter] = None
                unreadable.append(f"{entry.adapter}: the adapter description cannot be read: {exc}")
        description = descriptions[entry.adapter]
        if description is None:
            continue
        fields = _differing_fields(entry, description)
        if fields:
            differing.append(f"{entry.adapter}/{entry.config} ({', '.join(fields)})")
    findings = list(unreadable)
    if differing:
        findings.append(
            summarize(
                "engine(s) whose entry in receipt.json differs from the adapter description of "
                "this checkout (differing fields in brackets)",
                differing,
            )
            + f". {_OTHER_CHECKOUT}"
        )
    return findings


def _differing_fields(entry: EngineReceipt, description: AdapterSpec) -> list[str]:
    """The fields of a receipt entry that the adapter description does not declare."""
    pairs: tuple[tuple[str, object, object], ...] = (
        ("image", entry.image_declared, description.image),
        ("engine", entry.engine, description.engine),
        ("engine_version", entry.engine_version, description.engine_version),
        ("license", entry.license, description.license),
        ("nondeterministic", entry.nondeterministic, description.nondeterministic),
    )
    fields = [name for name, recorded, declared in pairs if recorded != declared]
    if entry.config not in description.configs:
        fields.append("config")
    return fields


def _description(adapter_dir: Path) -> AdapterSpec:
    """The adapter description in ``adapter_dir``, read the way the runner reads it.

    :func:`load_adapter` reads ``adapter.yaml`` whole and without a bound, so the
    file is first confirmed to be a regular file no larger than an adapter
    description may be: nothing in the adapters directory decides what
    verifying costs either. The YAML loader lets some values it cannot build
    escape as a plain :class:`ValueError` (a date with month 13, an integer of
    thousands of digits); those are refusals too. Raises :class:`AdapterError`
    with the reason.
    """
    path = adapter_dir / ADAPTER_FILENAME
    try:
        present = read_regular_file(path, limit=MAX_YAML_BYTES)
    except FileReadError as exc:
        raise AdapterError(str(exc)) from exc
    if present is None:
        raise AdapterError(f"there is no {path}")
    try:
        return load_adapter(adapter_dir)
    except ValueError as exc:
        raise AdapterError(
            f"{path} is not a valid adapter description: {describe_error(exc)}"
        ) from exc


def _is_directory(path: Path) -> bool:
    """Whether ``path`` is a directory; one that cannot even be examined is not."""
    try:
        return path.is_dir()
    except (OSError, ValueError):
        return False
