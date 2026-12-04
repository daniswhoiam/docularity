"""V9, the receipt is complete and the report regenerates (SPEC 3.8).

    "The receipt is complete. The report regenerates byte-identically from
    receipt + attempts + scores."

A result is only meaningful together with its receipt (SPEC principle 4), and
SPEC 3.4 says what a receipt holds: "run spec hash, corpus manifest hash, image
digests as actually pulled, harness version (git SHA plus dirty flag), scorer
versions, policy version, host info (OS, CPU, RAM, Docker version), and
timestamps". The first part of the check reads ``receipt.json`` against the
files that say what the run was:

1. **Form.** The file is, byte for byte, the canonical form of the receipt read
   from it (:func:`docularity.canonical.pretty_json`), the one way the runner
   and the scoring step write it. A value of another type, a repeated key or
   other formatting would let another reader see another receipt than the one
   judged here.
2. **Pins.** Its run id is the one in ``run.json``. It pins the SHA-256 of
   ``run.yaml`` and of the corpus manifest in use, and the spec version of
   ``run.yaml``. Its policy version is not blank and is the one its scoring
   part and every document of the corpus record.
3. **Harness.** The harness that executed the run and the harness that scored
   it are each pinned to a commit: the receipt records a version, a full commit
   id and that the checkout had no uncommitted changes. Otherwise the receipt
   does not say which code produced the result. The executing harness is the one
   ``run.json`` recorded when the run started; the runner refuses to resume a
   run with any other and copies that record into the receipt.
4. **Scoring.** The scoring part exists. It records a version for exactly the
   metrics of the run spec, for exactly the scoring components of this harness
   and, in its scoring environment, for the interpreter, its Unicode database
   and exactly the parsers the scorers use. No version is blank.
5. **Engines.** Every engine records a ``sha256:`` image digest, the declared
   image, the image id the runtime resolved, the engine, its version and its
   licence, none of them blank.
6. **Host.** No descriptive host fact (OS, machine, CPU, Python and Unicode
   versions, the container runtime with its client and server versions, the
   container OS and architecture) is blank or the value the runner records
   when a machine hides it (:data:`UNKNOWN`); the CPU count, the RAM and the
   CPUs and memory of the container runtime are positive.
7. **Timestamps.** ``started_at`` and ``finished_at`` are written exactly as
   the runner writes timestamps (:func:`docularity.runner.execute.format_timestamp`),
   the run did not finish before it started, ``started_at`` is the
   ``created_at`` of ``run.json``, and the run id begins with the second it
   names. The runner writes the moment the run first started into all three,
   also when the receipt is written by an invocation that resumed the run;
   ``finished_at`` is when the invocation that completed the run wrote the
   receipt.

A value counts as blank, and a host fact as :data:`UNKNOWN`, as a person reads
it: after compatibility folding and without invisible characters, so neither a
zero-width space nor "unknown" in full-width letters passes for a fact.

The second part builds the report again from the run as the report step loads
it, with the report step's own code (:func:`docularity.report.build.build_report`
and :func:`~docularity.report.build.report_files`), and compares the result
byte for byte with what is stored:

8. **Report.** ``report.json`` and ``report.md`` exist and are exactly the files
   the report step writes for the receipt, attempts and scores of the run; a
   run the report step would refuse to report on fails, and so does a run
   spec naming a metric this harness has no scorer for, which no scoring step
   of this harness accepts. This is what protects the report's known
   limitations and its Markdown, which V4 does not compare (ADR 0008).
   Nothing is written to the run directory.

Not checked here: that the pinned digests are the images that ran (V2), that
the receipt lists the engines of the run spec (V3), that the scorer and
component versions are this harness's and the report's numbers follow from the
stored outputs (V4), and that a host fact or a commit id that shows something
is true. Every check reads only the run directory and the corpus,
so a forger who rewrites the receipt, ``run.json`` and the report consistently
is not caught here (ADR 0008).
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

from docularity.canonical import pretty_json
from docularity.corpus.manifest import LoadedManifest
from docularity.jsonl import FileReadError, describe_error, read_regular_file
from docularity.report.build import ReportError, build_report, report_files
from docularity.runner.context import RunContext
from docularity.runner.execute import format_timestamp
from docularity.runner.layout import RunState
from docularity.runner.receipt import HarnessVersion, HostInfo, Receipt, ScoringReceipt
from docularity.runner.spec import LoadedRunSpec
from docularity.scoring.records import ScoreRecord
from docularity.scoring.registry import SCORERS, component_versions
from docularity.scoring.run import SCORING_PACKAGES
from docularity.verify.checks import Outcome
from docularity.verify.context import UnavailableError, VerifyContext, describe
from docularity.verify.model import summarize

#: What :mod:`docularity.runner.host` records for a fact the machine does not reveal.
UNKNOWN = "unknown"

#: A full SHA-1 or SHA-256 git object name: what a known commit looks like in a receipt.
_COMMIT_ID = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")

#: An image digest as adapter.yaml pins one.
_IMAGE_DIGEST = re.compile(r"sha256:[0-9a-f]{64}")

#: How :func:`format_timestamp` writes a moment; it is parsed back with this.
_TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"

#: Where a finding says the report was rebuilt from.
_REBUILT = "the report rebuilt from the receipt, the attempts and the scores"

#: The section headings of ``report.md``, as
#: :func:`docularity.report.markdown.render_markdown` writes them.
REPORT_SECTIONS = (
    "Engines",
    "By category",
    "By producer",
    "Pairwise differences",
    "Baselines",
    "Oracle",
    "Attempt outcomes",
    "Receipt",
    "Known limitations",
)

#: How many times the size of the rebuilt report a differing ``report.json`` may
#: have and still be parsed to say which of its fields differ.
_SIZE_FACTOR = 2

#: Unicode categories of characters that show nothing: controls and formatting
#: marks such as a zero-width space or a byte order mark.
_INVISIBLE = frozenset({"Cc", "Cf"})

#: How many characters of a value are read to tell whether it shows anything.
_LEGIBLE_PREFIX = 1024


def check(context: VerifyContext) -> Outcome:
    receipt_checked, receipt_findings = _check_receipt(context)
    report_checked, report_findings = _check_report(context)
    return Outcome(
        checked="; ".join(part for part in (receipt_checked, report_checked) if part),
        findings=[_placeless(context, finding) for finding in receipt_findings + report_findings],
    )


def _placeless(context: VerifyContext, finding: str) -> str:
    """``finding`` without the path of the run directory, also where it names it bare.

    The runner leaves out the run directory's path where it leads to a file
    inside (:meth:`VerifyContext.within_run`). A loader's message about the
    run directory itself ("<run dir> has no receipt") names it bare, and the
    finding would then depend on where the run lies.
    """
    return context.within_run(finding).replace(f"{context.layout.root} ", "the directory ")


def _legible(text: str) -> str:
    """The start of ``text`` as a person reads it: folded, without invisible characters.

    A value made of a zero-width space says no more than a blank one, and
    "unknown" in full-width letters no more than "unknown". Only the first
    :data:`_LEGIBLE_PREFIX` characters are read, one by one: a value whose
    start shows nothing is judged by that start, and a receipt holding values
    of millions of characters is judged in no more time than one holding
    short ones.
    """
    folded = unicodedata.normalize("NFKC", text[:_LEGIBLE_PREFIX])
    return "".join(c for c in folded if unicodedata.category(c) not in _INVISIBLE).strip()


def _blank(text: str) -> bool:
    return not _legible(text)


# ---------------------------------------------------------------------------
# Part 1: the receipt is complete
# ---------------------------------------------------------------------------


def _check_receipt(context: VerifyContext) -> tuple[str, list[str]]:
    reasons: list[str] = []

    def load[T](accessor: Callable[[], T]) -> T | None:
        try:
            return accessor()
        except UnavailableError as exc:
            reasons.append(str(exc))
            return None

    written = load(lambda: _read(context.layout.receipt, "the run did not complete"))
    receipt = load(context.receipt)
    state = load(context.state)
    spec = load(context.spec)
    manifest = load(context.manifest)
    findings = [f"cannot check the receipt: {reason}" for reason in dict.fromkeys(reasons)]
    if receipt is None:
        return "", findings

    if written is not None and written != pretty_json(receipt).encode("utf-8"):
        findings.append(
            "receipt.json is not written the way the runner writes it: it holds a value of "
            "another type, a repeated key or other text that another reader may take "
            "differently from this check"
        )
    findings += _pin_findings(receipt, state, spec, manifest)
    findings += _harness_findings(receipt, state)
    findings += _scoring_findings(receipt.scoring, spec)
    findings += _engine_findings(receipt)
    findings += _host_findings(receipt.host)
    findings += _timestamp_findings(receipt, state)
    scoring = "present" if receipt.scoring is not None else "missing"
    checked = (
        f"receipt.json ({len(receipt.engines)} engine(s), scoring part {scoring}) against "
        "run.json, run.yaml and the corpus manifest"
    )
    return checked, findings


def _read(path: Path, hint: str) -> bytes:
    """A file of the run as it is written, read within the bound every run file has."""
    try:
        data = read_regular_file(path)
    except FileReadError as exc:
        raise UnavailableError(str(exc)) from exc
    if data is None:
        raise UnavailableError(f"{path.name} is missing: {hint}")
    return data


def _pin_findings(
    receipt: Receipt,
    state: RunState | None,
    spec: LoadedRunSpec | None,
    manifest: LoadedManifest | None,
) -> list[str]:
    """The receipt names this run, this run spec, this corpus and one policy version."""
    findings: list[str] = []
    if state is not None and receipt.run_id != state.run_id:
        findings.append("receipt.json carries another run id than run.json")
    if spec is not None:
        if receipt.run_spec_sha256 != spec.sha256:
            findings.append(
                f"receipt.json pins another run spec than run.yaml, which hashes to {spec.sha256}"
            )
        if receipt.spec_version != spec.spec.spec_version:
            findings.append(
                f"receipt.json records another spec version than run.yaml, which has "
                f"{spec.spec.spec_version}"
            )
    if manifest is not None and receipt.corpus_manifest_sha256 != manifest.sha256:
        findings.append(
            "receipt.json pins another corpus manifest than the one in use, which hashes to "
            f"{manifest.sha256}"
        )
    if _blank(receipt.policy_version):
        findings.append("receipt.json records no policy version")
    if receipt.scoring is not None and receipt.scoring.policy_version != receipt.policy_version:
        findings.append(
            "the scoring part of receipt.json records another policy version than the run"
        )
    if manifest is not None:
        others = [
            entry.id
            for entry in manifest.manifest.documents
            if entry.provenance.policy_version != receipt.policy_version
        ]
        if others:
            findings.append(
                summarize(
                    "corpus document(s) generated under another policy version than "
                    "receipt.json records",
                    others,
                )
            )
    return findings


def _harness_findings(receipt: Receipt, state: RunState | None) -> list[str]:
    """Both harnesses are pinned to a commit, and the executing one is run.json's."""
    findings = _commit_findings(receipt.harness, "the harness that executed the run")
    if receipt.scoring is not None:
        findings += _commit_findings(receipt.scoring.harness, "the harness that scored the run")
    if state is not None and receipt.harness != state.harness:
        findings.append(
            "receipt.json records another harness than run.json, where the runner recorded "
            "the harness that started the run"
        )
    return findings


def _commit_findings(harness: HarnessVersion, which: str) -> list[str]:
    """``harness`` names a version and a commit, and nothing beyond that commit ran."""
    findings: list[str] = []
    if _blank(harness.version):
        findings.append(f"receipt.json records no version for {which}")
    if harness.git_sha is None:
        findings.append(
            f"receipt.json records no commit for {which}: it did not run from a git checkout, "
            "so the receipt does not say which code produced the result"
        )
    elif not _COMMIT_ID.fullmatch(harness.git_sha):
        findings.append(f"receipt.json records something other than a full commit id for {which}")
    if harness.dirty:
        findings.append(
            f"{which} had uncommitted changes: its commit does not describe the code that "
            "produced the result"
        )
    elif harness.dirty is None and harness.git_sha is not None:
        findings.append(f"receipt.json does not say whether {which} had uncommitted changes")
    return findings


def _scoring_findings(scoring: ScoringReceipt | None, spec: LoadedRunSpec | None) -> list[str]:
    """What scored the run is recorded: every scorer, component and parser, with a version."""
    if scoring is None:
        return [
            "receipt.json has no scoring part: the run was not scored, so nothing records what "
            "scored it"
        ]
    findings: list[str] = []
    if spec is not None:
        missing, blank, surplus = _coverage(scoring.scorer_versions, spec.spec.metrics)
        findings += _named(
            "metric(s) of the run spec without a scorer version in receipt.json", missing
        )
        findings += _named(
            "metric(s) of the run spec whose scorer version in receipt.json is blank", blank
        )
        if surplus:
            findings.append(
                f"receipt.json records scorer versions for {surplus} metric(s) the run spec "
                "does not name"
            )
    missing, blank, surplus = _coverage(scoring.component_versions, tuple(component_versions()))
    findings += _named("scoring component(s) without a version in receipt.json", missing)
    findings += _named("scoring component(s) with a blank version in receipt.json", blank)
    if surplus:
        findings.append(
            f"receipt.json records versions for {surplus} scoring component(s) this harness "
            "does not have"
        )

    environment = scoring.environment
    unnamed = [
        name
        for name, value in (
            ("python", environment.python),
            ("unicode_data", environment.unicode_data),
        )
        if _blank(value)
    ]
    if unnamed:
        findings.append(
            f"the scoring environment in receipt.json does not record {' and '.join(unnamed)}"
        )
    missing, blank, surplus = _coverage(environment.packages, SCORING_PACKAGES)
    findings += _named(
        "parser(s) the scorers use without a version in the scoring environment of receipt.json",
        missing,
    )
    findings += _named(
        "parser(s) the scorers use with a blank version in the scoring environment of receipt.json",
        blank,
    )
    if surplus:
        findings.append(
            f"the scoring environment in receipt.json records {surplus} package(s) the scorers "
            "do not use"
        )
    return findings


def _coverage(
    recorded: Mapping[str, str], wanted: Sequence[str]
) -> tuple[list[str], list[str], int]:
    """Which of ``wanted`` have no version or a blank one, and how many others are recorded."""
    missing = [name for name in wanted if name not in recorded]
    blank = [name for name in wanted if name in recorded and _blank(recorded[name])]
    surplus = sum(1 for name in recorded if name not in wanted)
    return missing, blank, surplus


def _named(label: str, names: list[str]) -> list[str]:
    """A finding naming ``names``, if there are any.

    Only names this harness defines are written out (registered metrics, its
    components, its parsers); any other name was read from a file of the run
    and is counted instead of quoted.
    """
    if not names:
        return []
    known = {*SCORERS, *component_versions(), *SCORING_PACKAGES}
    return [summarize(label, [name if name in known else "an unregistered name" for name in names])]


def _engine_findings(receipt: Receipt) -> list[str]:
    """Every engine is recorded with its pinned image and its identity."""
    incomplete: list[str] = []
    for engine in receipt.engines:
        problems: list[str] = []
        if engine.image_digest is None:
            problems.append("no image digest")
        elif not _IMAGE_DIGEST.fullmatch(engine.image_digest):
            problems.append("an image digest that is not a sha256 digest")
        blank = [
            name
            for name, value in (
                ("image_declared", engine.image_declared),
                ("image_id", engine.image_id),
                ("engine", engine.engine),
                ("engine_version", engine.engine_version),
                ("license", engine.license),
            )
            if _blank(value)
        ]
        if blank:
            problems.append(f"blank {', '.join(blank)}")
        if problems:
            incomplete.append(f"{engine.adapter}/{engine.config} ({'; '.join(problems)})")
    if not incomplete:
        return []
    return [summarize("engine(s) recorded incompletely in receipt.json", incomplete)]


def _host_findings(host: HostInfo) -> list[str]:
    """Every host fact is known: none blank, none ``unknown``, no count below one."""
    hidden = [
        name
        for name, value in (
            ("os", host.os),
            ("machine", host.machine),
            ("cpu", host.cpu),
            ("python", host.python),
            ("unicode_data", host.unicode_data),
            ("container_runtime", host.container_runtime),
            ("container_client_version", host.container_client_version),
            ("container_server_version", host.container_server_version),
            ("container_os", host.container_os),
            ("container_arch", host.container_arch),
        )
        if _legible(value).casefold() in ("", UNKNOWN)
    ]
    uncounted = [
        name
        for name, count in (
            ("cpu_count", host.cpu_count),
            ("ram_bytes", host.ram_bytes),
            ("container_cpus", host.container_cpus),
            ("container_mem_bytes", host.container_mem_bytes),
        )
        if count <= 0
    ]
    findings: list[str] = []
    if hidden:
        findings.append(
            f"receipt.json does not record these host facts (blank or {UNKNOWN}): "
            f"{', '.join(hidden)}"
        )
    if uncounted:
        findings.append(
            f"receipt.json records these host counts as zero or less: {', '.join(uncounted)}"
        )
    return findings


def _timestamp_findings(receipt: Receipt, state: RunState | None) -> list[str]:
    """Both timestamps are the runner's, in order, and the start is the run id's and run.json's.

    The runner takes one reading of the clock when a run first starts and
    derives three things from it: ``created_at`` in ``run.json``, the run id
    (:func:`docularity.runner.execute.new_run_id`, to the second) and, through
    ``created_at``, the receipt's ``started_at``.
    """
    findings: list[str] = []
    started = _moment(receipt.started_at)
    finished = _moment(receipt.finished_at)
    unparsed = [
        name
        for name, moment in (("started_at", started), ("finished_at", finished))
        if moment is None
    ]
    if unparsed:
        findings.append(
            f"receipt.json does not write {' and '.join(unparsed)} the way the runner writes "
            "timestamps (UTC, with milliseconds and a trailing Z)"
        )
    if started is not None and finished is not None and finished < started:
        findings.append("receipt.json says the run finished before it started")
    if started is not None and not receipt.run_id.startswith(f"{started:%Y%m%dT%H%M%SZ}-"):
        findings.append(
            "the run id of receipt.json does not begin with the second its started_at names, "
            "as the runner names a run after the moment it started"
        )
    if state is not None and receipt.started_at != state.created_at:
        findings.append(
            "the started_at of receipt.json is not the created_at of run.json, where the runner "
            "recorded when the run started"
        )
    return findings


def _moment(text: str) -> datetime | None:
    """The moment ``text`` names, if it is written exactly as the runner writes one."""
    try:
        moment = datetime.strptime(text, _TIMESTAMP_FORMAT).replace(tzinfo=UTC)
    except ValueError:
        return None
    return moment if format_timestamp(moment) == text else None


# ---------------------------------------------------------------------------
# Part 2: the report regenerates byte-identically
# ---------------------------------------------------------------------------


class _RebuildError(Exception):
    """The report step would refuse to build a report from the run as it stands."""


def _check_report(context: VerifyContext) -> tuple[str, list[str]]:
    try:
        run = context.run()
        scores = context.scores()
    except UnavailableError as exc:
        return "", [f"cannot rebuild the report: {exc}"]
    checked = (
        f"report.json and report.md against the report rebuilt from {len(run.attempts)} "
        f"attempt record(s) and {len(scores)} score record(s)"
    )
    try:
        rebuilt_json, rebuilt_markdown = _rebuild(run, scores)
    except _RebuildError as exc:
        return checked, [f"cannot rebuild the report: {exc}"]

    findings: list[str] = []
    try:
        written_json = context.report_bytes()
    except UnavailableError as exc:
        findings.append(f"cannot compare report.json with the rebuilt report: {exc}")
    else:
        if written_json != rebuilt_json:
            findings.append(_json_difference(written_json, rebuilt_json))
    try:
        written_markdown = _read(context.layout.report_md, "run `docularity report`")
    except UnavailableError as exc:
        findings.append(f"cannot compare report.md with the rebuilt report: {exc}")
    else:
        if written_markdown != rebuilt_markdown:
            findings.append(_markdown_difference(written_markdown, rebuilt_markdown))
    return checked, findings


def _rebuild(run: RunContext, scores: list[ScoreRecord]) -> tuple[bytes, bytes]:
    """The bytes of ``report.json`` and ``report.md`` as the report step writes them.

    Three refusals are made here first, in words that name no content of the
    run: an attempt log of the wrong size, which the report step would
    otherwise refuse only after enumerating every expected attempt; score
    records for other metrics, whose refusal would quote the metric names
    written in ``scores.jsonl``; and a run spec naming a metric this harness
    has no scorer for, which its scoring step refuses to score and whose name
    the report step's refusals would quote.
    """
    spec = run.spec.spec
    total = len(run.engines) * len(run.docs) * spec.repetitions
    if len(run.attempts) != total:
        raise _RebuildError(
            f"the attempt log holds {len(run.attempts)} attempt records, the run calls for {total}"
        )
    metrics = set(spec.metrics)
    other = [describe(record.key) for record in scores if set(record.metrics) != metrics]
    if other:
        raise _RebuildError(
            summarize("score record(s) for other metrics than those of the run spec", other)
        )
    unscored = sum(1 for metric in spec.metrics if metric not in SCORERS)
    if unscored:
        raise _RebuildError(
            f"the run spec names {unscored} metric(s) this harness has no scorer for, so no "
            "scoring step of this harness wrote its scores"
        )
    try:
        as_json, as_markdown = report_files(build_report(run, scores))
    except ReportError as exc:
        raise _RebuildError(str(exc)) from exc
    except ValueError as exc:
        raise _RebuildError(describe_error(exc)) from exc
    return as_json.encode("utf-8"), as_markdown.encode("utf-8")


def _json_difference(written: bytes, rebuilt: bytes) -> str:
    """Where ``report.json`` departs from the rebuilt report, by the fields of the rebuilt one.

    Field names come from the rebuilt report, never from the file, and values
    are compared as text, so ``1`` and ``true`` differ as they do on disk. A
    file more than :data:`_SIZE_FACTOR` times the size of the rebuilt report is
    not parsed: what it holds is not a report that went slightly wrong, and
    parsing a file of hundreds of megabytes takes minutes and gigabytes.
    """
    if len(written) > _SIZE_FACTOR * len(rebuilt):
        return (
            f"report.json differs from {_REBUILT}: it holds {len(written)} bytes, more than "
            f"{_SIZE_FACTOR} times the {len(rebuilt)} of the rebuilt report"
        )
    expected = cast(dict[str, object], json.loads(rebuilt))
    try:
        found: object = json.loads(written)
        if not isinstance(found, dict):
            return f"report.json differs from {_REBUILT}: it does not hold a JSON object"
        fields = cast(dict[str, object], found)
        differing = [
            name
            for name, value in expected.items()
            if name not in fields or _as_text(fields[name]) != _as_text(value)
        ]
    except (ValueError, RecursionError):
        return f"report.json differs from {_REBUILT}: it is not valid JSON"
    extra = sum(1 for name in fields if name not in expected)
    if not differing and not extra:
        return (
            f"report.json holds the values of {_REBUILT}, but it is not written the way the "
            "report step writes it: another layout, key order, repeated keys or escapes"
        )
    parts: list[str] = []
    if differing:
        parts.append(f"in {', '.join(differing)}")
    if extra:
        parts.append(f"with {extra} field(s) the rebuilt report does not have")
    return f"report.json differs from {_REBUILT}: {' and '.join(parts)}"


def _as_text(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _markdown_difference(written: bytes, rebuilt: bytes) -> str:
    """The first line of ``report.md`` that departs from the rebuilt report, and its section.

    The section is the last heading of :data:`REPORT_SECTIONS` the rebuilt
    report has up to that line. Only those headings are named: a line of the
    rebuilt report that merely looks like one may carry text of the receipt
    (a host fact holding a line break and "## ..."). The file is compared
    byte by byte and never split, so its size costs nothing beyond the
    rebuilt report's.
    """
    offset = next(
        (index for index, (a, b) in enumerate(zip(rebuilt, written, strict=False)) if a != b),
        min(len(rebuilt), len(written)),
    )
    end = rebuilt.find(b"\n", offset)
    lines = rebuilt[: len(rebuilt) if end < 0 else end].split(b"\n")
    headings = {f"## {title}".encode(): title for title in REPORT_SECTIONS}
    sections = [headings[line] for line in lines if line in headings]
    where = f" (section {sections[-1]})" if sections else ""
    return f"report.md differs from {_REBUILT}, first on line {len(lines)}{where}"
