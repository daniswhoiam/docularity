"""``docularity adapter test``: the adapter conformance suite (SPEC 3.3).

The suite runs an adapter exactly as the runner does: the same command line
(:func:`~docularity.adapters.runtime.adapter_args`), each document staged alone
in its own input directory as ``input.<format>``, a fresh output directory for
every container, the same :class:`ContainerRuntime` and the same outcome rules
(timeout first, then :func:`~docularity.runner.execute.classify_result`). It
first runs every container it needs and then judges what happened, check by
check:

====  ==================  ====================================================
C1    descriptor          ``adapter.yaml`` is valid, named after its
                          directory, and declares ``default``
C2    image-pinned        the image is a ``repo@sha256:...`` reference,
                          resolves to exactly that image, and was built from
                          the adapter's current files (question Q104)
C3    converts            every sample in a declared format converts with
                          ``default``: status ok, exit code 0, and the engine
                          name and version ``adapter.yaml`` declares
C4    clean-output        such a conversion leaves exactly ``result.json``
C5    unknown-config      an undeclared config yields status error, exit 0
C6    unsupported-format  an undeclared format yields status unsupported
C7    timeout             a container stopped after 1 ms ends as timeout and
                          is removed
C8    offline             every container ran with network mode none, and C3
                          passed under it
C9    read-only-root      every container had a read-only root, a tmpfs at
                          ``/tmp`` and only ``/in`` (ro) and ``/out`` (rw)
C10   deterministic       three fresh conversions of each sample give one
                          output, unless the adapter declares itself
                          nondeterministic
====  ==================  ====================================================

Conformance is about the contract, not about quality: no output is compared
with anything but other outputs of the same adapter. The suite never raises for
something an adapter did; a crash, a hang, garbage or a missing image is a
failed check. A failure of the container runtime itself
(:class:`ContainerRuntimeError`) is not the adapter's doing and propagates.
A check that cannot run because something it needs failed earlier is reported
as failed with that reason, never as passed and never left out.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict

from docularity.adapters.build import stale_pin_problem
from docularity.adapters.contract import (
    DEFAULT_CONFIG,
    OK_STATUS,
    AdapterError,
    AdapterResult,
    AdapterSpec,
    AttemptStatus,
    load_adapter,
    parse_result,
)
from docularity.adapters.reproducible import REVISION_LABEL
from docularity.adapters.runtime import (
    IN_MOUNT,
    NETWORK_NONE,
    OUT_MOUNT,
    TMPFS_MOUNT,
    ContainerFacts,
    ContainerRequest,
    ContainerRuntime,
    adapter_args,
)
from docularity.adapters.samples import ConformanceSample, conformance_samples
from docularity.canonical import sha256_text
from docularity.runner.execute import classify_result
from docularity.runner.layout import RESULT_FILENAME, input_filename

CheckStatus = Literal["pass", "fail", "skip"]

#: The harness timeout of the container that C7 stops. Nothing finishes within
#: it, so the timeout path runs whatever state the container is in.
TIMEOUT_PROBE_S: Final = 0.001
#: Fresh containers per sample that C10 compares.
DETERMINISM_RUNS: Final = 3
#: The format C6 sends. No adapter declares it.
UNSUPPORTED_FORMAT: Final = "unsupportedformat"
UNSUPPORTED_DATA: Final = b"docularity conformance probe: not a document of any declared format\n"
#: The config name C5 sends, extended until the adapter does not declare it.
UNDECLARED_CONFIG: Final = "conformance-undeclared"

#: Characters of an adapter's error message or stderr shown in a detail.
_EXCERPT_CHARS: Final = 200

_TITLES: Final[dict[str, str]] = {
    "C1": "descriptor: adapter.yaml is valid, named after its directory, declares 'default'",
    "C2": "image-pinned: pinned by digest, resolves to exactly that image, built from its files",
    "C3": "converts: every sample converts with 'default' (ok, exit 0, declared engine)",
    "C4": "clean-output: a conversion leaves exactly result.json in /out",
    "C5": "unknown-config: an undeclared config yields status error and exit code 0",
    "C6": "unsupported-format: an undeclared format yields status unsupported",
    "C7": "timeout: a container stopped after 1 ms ends as timeout and is removed",
    "C8": "offline: every container ran without network, and C3 passed under it",
    "C9": "read-only-root: read-only root, tmpfs /tmp, only /in (ro) and /out (rw) mounted",
    "C10": "deterministic: three fresh conversions of each sample give one output",
}

CHECK_IDS: Final[tuple[str, ...]] = tuple(_TITLES)


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ConformanceCheck(_Model):
    id: str
    title: str
    status: CheckStatus
    detail: str
    """Why the check failed or was skipped, one finding per line; for a pass,
    what it looked at."""


class ConformanceReport(_Model):
    adapter: str
    image: str
    """The image reference ``adapter.yaml`` declares; empty if it could not be read."""
    checks: tuple[ConformanceCheck, ...]

    @property
    def passed(self) -> bool:
        """No check failed. Skipped checks are not failures, and not passes either."""
        return not self.failed_ids

    @property
    def failed_ids(self) -> tuple[str, ...]:
        return tuple(check.id for check in self.checks if check.status == "fail")


def run_conformance(
    adapter_dir: Path,
    runtime: ContainerRuntime,
    *,
    work_dir: Path,
    timeout_s: float = 60.0,
) -> ConformanceReport:
    """Run every check against the adapter in ``adapter_dir``.

    ``work_dir`` must be empty or not exist yet; staged inputs and the output
    directory of every container go there and nowhere else. ``timeout_s`` is
    the harness timeout of every conversion. Raises ``ValueError`` for a
    ``work_dir`` that is not empty or a ``timeout_s`` that is not positive, and
    lets :class:`ContainerRuntimeError` through.
    """
    if not timeout_s > 0:
        raise ValueError(f"timeout_s must be positive, got {timeout_s}")
    work_dir.mkdir(parents=True, exist_ok=True)
    if any(work_dir.iterdir()):
        raise ValueError(f"{work_dir} is not empty; the conformance suite needs an empty work_dir")

    try:
        spec = load_adapter(adapter_dir)
    except AdapterError as exc:
        # The report names the adapter, not where its directory happens to be.
        reason = str(exc).replace(str(adapter_dir), adapter_dir.name)
        return _report(
            adapter_dir.name,
            "",
            {"C1": _fail(*reason.splitlines())},
            blocked="not run: adapter.yaml could not be read (C1 failed)",
        )
    image_check, blocked = _check_image(spec, runtime, adapter_dir)
    checks = {"C1": _pass(_describe_spec(spec)), "C2": image_check}
    if checks["C2"].status == "fail":
        if spec.nondeterministic:
            checks["C10"] = _skip_nondeterministic()
        return _report(spec.name, spec.image, checks, blocked=blocked)

    evidence = _Session(spec, runtime, work_dir, timeout_s).collect()
    checks["C3"] = _check_converts(spec, evidence)
    checks["C4"] = _check_clean_output(evidence)
    checks["C5"] = _check_unknown_config(evidence)
    checks["C6"] = _check_unsupported_format(evidence)
    checks["C7"] = _check_timeout(evidence)
    checks["C8"] = _check_offline(evidence, converts=checks["C3"])
    checks["C9"] = _check_read_only_root(evidence)
    checks["C10"] = (
        _skip_nondeterministic() if spec.nondeterministic else _check_deterministic(evidence)
    )
    return _report(spec.name, spec.image, checks, blocked="")


# --------------------------------------------------------------------------
# Running containers
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class _Run:
    """One container the suite ran, and what came of it."""

    label: str
    status: AttemptStatus
    note: str | None
    """The harness's explanation of a timeout or malformed result."""
    output_sha256: str | None
    result: AdapterResult | None
    """The stored ``result.json``, if it was valid."""
    exit_code: int | None
    stderr_tail: str
    facts: ContainerFacts
    entries: tuple[str, ...] | None
    """What the output directory held afterwards, by name; None if it could not be
    listed (a container running as root can take the harness's permissions away)."""


@dataclass(frozen=True)
class _Evidence:
    conversions: tuple[tuple[str, tuple[_Run, ...]], ...]
    """Per sample in a declared format: its name and its conversions with ``default``."""
    untested_formats: tuple[str, ...]
    """Declared formats for which no sample exists."""
    unknown_config: _Run | None
    """None when no sample in a declared format exists to send it with."""
    unknown_config_name: str
    unsupported: _Run
    timeout: _Run
    runs: tuple[_Run, ...]
    """Every container, in the order they ran."""


class _Session:
    """Stages inputs and runs containers the way the runner does."""

    def __init__(
        self, spec: AdapterSpec, runtime: ContainerRuntime, work_dir: Path, timeout_s: float
    ) -> None:
        self._spec = spec
        self._runtime = runtime
        self._root = work_dir.resolve()
        self._timeout_s = timeout_s
        # Container names must not collide with another suite running at the
        # same time: the runtime removes any container that already has the name.
        self._token = sha256_text(str(self._root))[:8]
        self._runs: list[_Run] = []

    def collect(self) -> _Evidence:
        spec = self._spec
        samples = [sample for sample in conformance_samples() if sample.format in spec.supports]
        sampled = {sample.format for sample in conformance_samples()}
        untested = tuple(sorted(set(spec.supports) - sampled))
        staged = [(sample, self._stage(sample)) for sample in samples]

        first = [self._run(sample.name, where, DEFAULT_CONFIG) for sample, where in staged]
        conversions: list[tuple[str, tuple[_Run, ...]]] = []
        for (sample, where), run in zip(staged, first, strict=True):
            runs = [run]
            if not spec.nondeterministic and run.status == OK_STATUS:
                runs += [
                    self._run(f"{sample.name} #{number}", where, DEFAULT_CONFIG)
                    for number in range(2, DETERMINISM_RUNS + 1)
                ]
            conversions.append((sample.name, tuple(runs)))

        config = UNDECLARED_CONFIG
        while config in spec.configs:
            config += "-x"
        unknown = self._run("undeclared config", staged[0][1], config) if staged else None

        probe = self._stage(ConformanceSample("unsupported", UNSUPPORTED_FORMAT, UNSUPPORTED_DATA))
        unsupported = self._run("undeclared format", probe, DEFAULT_CONFIG)
        timeout = self._run(
            "1 ms timeout", staged[0][1] if staged else probe, DEFAULT_CONFIG, TIMEOUT_PROBE_S
        )
        return _Evidence(
            conversions=tuple(conversions),
            untested_formats=untested,
            unknown_config=unknown,
            unknown_config_name=config,
            unsupported=unsupported,
            timeout=timeout,
            runs=tuple(self._runs),
        )

    def _stage(self, sample: ConformanceSample) -> tuple[Path, str]:
        """The sample alone in its own input directory, readable by any container user."""
        input_dir = self._root / "inputs" / sample.name
        input_dir.mkdir(parents=True)
        name = input_filename(sample.format)
        (input_dir / name).write_bytes(sample.data)
        (input_dir / name).chmod(0o444)
        input_dir.chmod(0o755)
        return input_dir, name

    def _run(
        self,
        label: str,
        staged: tuple[Path, str],
        config: str,
        timeout_s: float | None = None,
    ) -> _Run:
        input_dir, input_name = staged
        number = len(self._runs) + 1
        output_dir = self._root / "outputs" / f"{number:02d}"
        output_dir.parent.mkdir(parents=True, exist_ok=True)
        output_dir.mkdir()
        output_dir.chmod(0o777)
        request = ContainerRequest(
            image_ref=self._spec.image,
            args=adapter_args(config, input_name),
            input_dir=input_dir,
            output_dir=output_dir,
            timeout_s=self._timeout_s if timeout_s is None else timeout_s,
            name=f"docularity-conformance.{self._token}.{self._spec.name}.{number:02d}",
            labels={"docularity.conformance": self._spec.name},
        )
        outcome = self._runtime.run(request)

        result_path = output_dir / RESULT_FILENAME
        result: AdapterResult | None = None
        if outcome.timed_out:
            status: AttemptStatus = "timeout"
            output_sha256 = None
            note: str | None = f"no result within the {request.timeout_s:g} s timeout"
        else:
            status, output_sha256, note = classify_result(result_path)
            if status != "malformed":
                result = parse_result(result_path.read_bytes())
        try:
            entries: tuple[str, ...] | None = tuple(
                sorted(entry.name for entry in output_dir.iterdir())
            )
        except OSError:
            entries = None
        run = _Run(
            label=label,
            status=status,
            # A note may quote the result path; the report must not depend on work_dir.
            note=note.replace(str(self._root), "<work_dir>") if note is not None else None,
            output_sha256=output_sha256,
            result=result,
            exit_code=outcome.exit_code,
            stderr_tail=outcome.stderr_tail,
            facts=outcome.facts,
            entries=entries,
        )
        self._runs.append(run)
        return run


# --------------------------------------------------------------------------
# Checks
# --------------------------------------------------------------------------


def _describe_spec(spec: AdapterSpec) -> str:
    return (
        f"engine {spec.engine} {spec.engine_version}; configs: {', '.join(sorted(spec.configs))}; "
        f"supports: {', '.join(spec.supports)}"
    )


_NO_IMAGE: Final = "not run: there is no pinned image to run (C2 failed)"
_STALE_IMAGE: Final = (
    "not run: the pinned image was not built from the adapter's current files (C2 failed)"
)


def _check_image(
    spec: AdapterSpec, runtime: ContainerRuntime, adapter_dir: Path
) -> tuple[ConformanceCheck, str]:
    """The same pin rules the runner applies before a run starts, and why the rest cannot run.

    That includes question Q104 (decided 2026-12-03): the pinned image must
    carry the revision of the adapter's current build inputs, or the suite
    would judge an image built from other files than the ones in front of it.
    """
    if spec.image_digest is None:
        return _fail(f"image {spec.image!r} is not a repo@sha256:<64 hex> reference"), _NO_IMAGE
    image = runtime.resolve_image(spec.image)
    if image is None:
        return _fail(f"the container runtime cannot find {spec.image}"), _NO_IMAGE
    if spec.image not in image.repo_digests and image.image_id != spec.image_digest:
        known = ", ".join(image.repo_digests) or "no digest"
        return _fail(
            f"{spec.image} resolved to image {image.image_id} (known as {known}), "
            "which is not the pinned image"
        ), _NO_IMAGE
    stale = stale_pin_problem(spec.name, adapter_dir, image)
    if stale is not None:
        # The report names the adapter, not where its directory happens to be.
        for location in {str(adapter_dir.resolve()), str(adapter_dir)}:
            stale = stale.replace(location, adapter_dir.name)
        return _fail(stale), _STALE_IMAGE
    return _pass(
        f"{spec.image} resolves to image {image.image_id}, built from the adapter's current "
        f"files (revision {image.labels[REVISION_LABEL]})"
    ), ""


def _check_converts(spec: AdapterSpec, evidence: _Evidence) -> ConformanceCheck:
    """Every conversion with ``default``, the repeats for C10 included.

    A declared format without a sample fails the check: the suite cannot show
    that it converts, and an untested format must not read as a pass. Since an
    adapter declares at least one format, there is always a conversion or an
    untested format to report.
    """
    problems: list[tuple[str, str]] = []
    for _, runs in evidence.conversions:
        for run in runs:
            problems += [(run.label, problem) for problem in _conversion_problems(spec, run)]
    findings = _grouped(problems)
    if evidence.untested_formats:
        findings.append(
            f"no conformance sample exists for the declared format(s) "
            f"{', '.join(evidence.untested_formats)}, so the suite cannot show they convert"
        )
    if findings:
        return _fail(*findings)
    names = ", ".join(name for name, _ in evidence.conversions)
    total = sum(len(runs) for _, runs in evidence.conversions)
    return _pass(f"{total} conversion(s) of {names}; engine {spec.engine} {spec.engine_version}")


def _conversion_problems(spec: AdapterSpec, run: _Run) -> list[str]:
    if run.status != OK_STATUS or run.result is None:
        return [_outcome(run)]
    problems: list[str] = []
    if run.exit_code != 0:
        problems.append(f"status ok but exit code {run.exit_code}")
    if run.result.engine.name != spec.engine:
        problems.append(
            f"result.json names engine {run.result.engine.name!r}, "
            f"adapter.yaml declares {spec.engine!r}"
        )
    if run.result.engine.version != spec.engine_version:
        problems.append(
            f"result.json reports engine version {run.result.engine.version!r}, "
            f"adapter.yaml declares {spec.engine_version!r}"
        )
    return problems


def _check_clean_output(evidence: _Evidence) -> ConformanceCheck:
    runs = [run for _, runs in evidence.conversions for run in runs]
    if not runs:
        return _fail("not run: no sample in a declared format was converted")
    finished = [run for run in runs if run.status != "timeout"]
    if not finished:
        return _fail("not run: no conversion finished before the timeout")
    problems: list[tuple[str, str]] = []
    for run in finished:
        if run.entries is None:
            problems.append((run.label, "/out could not be listed after the run"))
            continue
        if RESULT_FILENAME not in run.entries:
            problems.append((run.label, f"no {RESULT_FILENAME} in /out"))
        extra = [entry for entry in run.entries if entry != RESULT_FILENAME]
        if extra:
            problems.append((run.label, f"/out also holds {', '.join(extra)}"))
    if problems:
        return _fail(*_grouped(problems))
    return _pass(f"{len(finished)} conversion(s) left only {RESULT_FILENAME}")


def _check_unknown_config(evidence: _Evidence) -> ConformanceCheck:
    run = evidence.unknown_config
    config = evidence.unknown_config_name
    if run is None:
        return _fail("not run: no sample in a declared format to send with an undeclared config")
    error = run.result.error if run.result is not None else None
    if run.status != "error" or error is None:
        return _fail(f"config {config!r}: expected status error, got {_outcome(run)}")
    if run.exit_code != 0:
        return _fail(f"config {config!r}: status error, but exit code {run.exit_code}")
    return _pass(f"config {config!r} answered with status error ({error.type})")


def _check_unsupported_format(evidence: _Evidence) -> ConformanceCheck:
    run = evidence.unsupported
    if run.status != "unsupported":
        return _fail(
            f"format {UNSUPPORTED_FORMAT!r}: expected status unsupported, got {_outcome(run)}"
        )
    return _pass(f"format {UNSUPPORTED_FORMAT!r} answered with status unsupported")


def _check_timeout(evidence: _Evidence) -> ConformanceCheck:
    run = evidence.timeout
    problems: list[str] = []
    if run.status != "timeout":
        problems.append(
            f"the container was not stopped by the {TIMEOUT_PROBE_S * 1000:g} ms timeout: "
            f"it ended as {_outcome(run)}"
        )
    if not run.facts.removed:
        problems.append("the runtime did not report the container removed")
    if problems:
        return _fail(*problems)
    return _pass(f"stopped after {TIMEOUT_PROBE_S * 1000:g} ms, ended as timeout and was removed")


def _check_offline(evidence: _Evidence, *, converts: ConformanceCheck) -> ConformanceCheck:
    problems: list[tuple[str, str]] = []
    for run in evidence.runs:
        facts = run.facts
        if facts.network_mode != NETWORK_NONE:
            problems.append((run.label, f"network mode {facts.network_mode!r}"))
        other = [network for network in facts.networks if network != NETWORK_NONE]
        if other:
            problems.append((run.label, f"attached to network(s) {', '.join(other)}"))
    findings = _grouped(problems)
    if converts.status != "pass":
        findings.append("conversion (C3) did not pass, so the adapter is not shown to work offline")
    if findings:
        return _fail(*findings)
    return _pass(f"{len(evidence.runs)} container(s) ran with network mode none; C3 passed")


def _check_read_only_root(evidence: _Evidence) -> ConformanceCheck:
    problems: list[tuple[str, str]] = []
    for run in evidence.runs:
        problems += [(run.label, problem) for problem in _isolation_problems(run.facts)]
    if problems:
        return _fail(*_grouped(problems))
    return _pass(f"{len(evidence.runs)} container(s) had exactly the contract's filesystem")


def _isolation_problems(facts: ContainerFacts) -> list[str]:
    problems: list[str] = []
    if not facts.readonly_rootfs:
        problems.append("the root filesystem was writable")
    if facts.tmpfs != (TMPFS_MOUNT,):
        problems.append(f"tmpfs mounts were {list(facts.tmpfs)}, expected ['{TMPFS_MOUNT}']")
    mounts = {mount.destination: mount for mount in facts.mounts}
    if len(facts.mounts) != 2 or set(mounts) != {IN_MOUNT, OUT_MOUNT}:
        destinations = sorted(mount.destination for mount in facts.mounts)
        problems.append(f"mounts were {destinations}, expected ['{IN_MOUNT}', '{OUT_MOUNT}']")
    if IN_MOUNT in mounts and mounts[IN_MOUNT].read_write:
        problems.append(f"{IN_MOUNT} was writable")
    if OUT_MOUNT in mounts and not mounts[OUT_MOUNT].read_write:
        problems.append(f"{OUT_MOUNT} was read-only")
    return problems


def _check_deterministic(evidence: _Evidence) -> ConformanceCheck:
    if not evidence.conversions:
        return _fail("not run: no sample in a declared format was converted")
    findings: list[str] = []
    for name, runs in evidence.conversions:
        failed = next((run for run in runs if run.status != OK_STATUS), None)
        if failed is not None:
            findings.append(f"{name}: not compared, {failed.label} ended as {failed.status}")
            continue
        outputs = sorted({run.output_sha256 or "" for run in runs})
        if len(outputs) > 1:
            shown = ", ".join(digest[:12] for digest in outputs)
            findings.append(
                f"{name}: {len(outputs)} different outputs in {len(runs)} runs (sha256 {shown})"
            )
    if findings:
        return _fail(*findings)
    return _pass(
        f"each of {len(evidence.conversions)} sample(s) gave one output in "
        f"{DETERMINISM_RUNS} fresh containers"
    )


def _skip_nondeterministic() -> ConformanceCheck:
    return _check("skip", "adapter.yaml declares nondeterministic: true")


# --------------------------------------------------------------------------
# Building the report
# --------------------------------------------------------------------------


def _report(
    adapter: str, image: str, checks: dict[str, ConformanceCheck], *, blocked: str
) -> ConformanceReport:
    """Every check in order; those not in ``checks`` fail with the reason ``blocked``."""
    ordered: list[ConformanceCheck] = []
    for check_id in CHECK_IDS:
        check = checks.get(check_id)
        if check is None:
            if not blocked:
                raise AssertionError(f"check {check_id} was neither run nor blocked")
            check = _fail(blocked)
        ordered.append(check.model_copy(update={"id": check_id, "title": _TITLES[check_id]}))
    return ConformanceReport(adapter=adapter, image=image, checks=tuple(ordered))


def _check(status: CheckStatus, *lines: str) -> ConformanceCheck:
    """A check without its id and title yet; :func:`_report` fills them in."""
    return ConformanceCheck(
        id="", title="", status=status, detail="\n".join(_printable(line) for line in lines)
    )


def _printable(text: str) -> str:
    """``text`` with every character a terminal would act on written as an escape.

    Details quote what an adapter wrote (standard error, error messages, field
    and file names). The adapter under test must not be able to add lines to, or
    redraw, the verdict it is judged by.
    """
    return "".join(
        char if char.isprintable() else char.encode("unicode_escape").decode("ascii")
        for char in text
    )


def _pass(detail: str) -> ConformanceCheck:
    return _check("pass", detail)


def _fail(*findings: str) -> ConformanceCheck:
    return _check("fail", *findings)


def _grouped(problems: Iterable[tuple[str, str]]) -> list[str]:
    """One finding per distinct problem, naming every container it occurred in."""
    labels: dict[str, list[str]] = {}
    for label, problem in problems:
        labels.setdefault(problem, []).append(label)
    return [f"{problem} ({', '.join(where)})" for problem, where in labels.items()]


def _outcome(run: _Run) -> str:
    """What a container ended as, in one line, with what the adapter said about it."""
    head = f"status {run.status}"
    if run.note is not None:
        head += f" ({run.note})"
    elif run.result is not None and run.result.error is not None:
        head += f" ({run.result.error.type}: {_excerpt(run.result.error.message)})"
    parts = [head]
    if run.exit_code is not None:
        parts.append(f"exit code {run.exit_code}")
    stderr = run.stderr_tail.strip().splitlines()
    if stderr:
        parts.append(f"stderr ends: {_excerpt(stderr[-1])}")
    return "; ".join(parts)


def _excerpt(text: str) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= _EXCERPT_CHARS else flat[: _EXCERPT_CHARS - 3] + "..."


# --------------------------------------------------------------------------
# Terminal output
# --------------------------------------------------------------------------

_LABELS: Final[dict[CheckStatus, str]] = {"pass": "PASS", "fail": "FAIL", "skip": "SKIP"}


def render_text(report: ConformanceReport) -> str:
    """The report for the terminal: one line per check, the detail of every check
    that did not pass, and a final verdict."""
    lines = [_printable(f"adapter {report.adapter} ({report.image or 'image unknown'})")]
    for check in report.checks:
        lines.append(f"{check.id:<4} {_LABELS[check.status]:<4} {check.title}")
        if check.status != "pass":
            lines.extend(f"       - {line}" for line in check.detail.splitlines())
    lines.append("")
    skipped = [check.id for check in report.checks if check.status == "skip"]
    if report.failed_ids:
        lines.append(f"conformance FAILED: {', '.join(report.failed_ids)}")
    else:
        passed = len(report.checks) - len(skipped)
        verdict = f"conformance passed: {passed} of {len(report.checks)} checks passed"
        if skipped:
            verdict += f"; skipped (these are NOT passes): {', '.join(skipped)}"
        lines.append(verdict)
    return "\n".join(lines) + "\n"
