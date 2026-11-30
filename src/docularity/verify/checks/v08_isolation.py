"""V8, isolation (SPEC 3.8).

    "Isolation: a fresh container and a fresh output directory for every
    attempt, and no shared writable volumes between attempts."

Like V7, this check judges what the container runtime reported about each
container after it ran (``evidence.jsonl``, ADR 0004 point 1), next to what the
harness recorded about the directories it prepared for the attempt:

1. **Evidence.** Every attempt of the attempt log has exactly one evidence
   record: for an attempt without one, nothing shows how its container ran.
   Every run has an attempt, so the two logs are not both empty.
2. **Fresh container.** No container stands behind two evidence records, and
   the runtime confirmed every container as removed after its attempt: a
   container that is still there could be met again.
3. **Fresh output directory.** The harness created every output directory
   itself, empty, right before its attempt. Each is the run layout's directory
   for that attempt (``outputs/<engine>/<config>/<doc>/rep-<n>``), so it belongs
   to no other attempt, and each input directory is the layout's directory of
   the attempt's document.
4. **What a container could write.** A read-only root filesystem, exactly one
   tmpfs, at ``/tmp``, and exactly two mounts: a bind at ``/in``, read-only, and
   a bind at ``/out``, read-write. Any other mount (a named or anonymous
   volume, a second bind, a writable ``/in``) is state that can outlive the
   container.
5. **Mount sources.** Every source is an absolute path without ``..``. The
   directory mounted at ``/out`` is the output directory the evidence names for
   that attempt, and no other attempt mounted it, wherever. The directory
   mounted at ``/in`` is the attempt's input directory, and only attempts of the
   same document mounted it. Both lie in one run directory, and no directory
   mounted in the run lies inside another one: a directory one container could
   write to would otherwise reach into what another one sees.

Mount sources are absolute paths of the machine the run was made on, and a run
directory may be moved after the run or between an interruption and its
resume. Sources are therefore compared with each other, and with the
directories the evidence names only by how they end (as path components),
never with where the run directory is now. Findings do not quote sources; they
name attempts, and mount types and destinations cut short and escaped.

Not checked: what the directories hold now, whether a mounted path was a link
to some other directory when the container ran (the runtime reports the path it
was given, which the runner had resolved before creating the container), and
that the run directory a container's mounts lie in is one this run was made
in: no record says where that was, so a container that mounted both of its
directories from another run directory passes.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from pathlib import PurePosixPath

from docularity.adapters.runtime import IN_MOUNT, OUT_MOUNT, TMPFS_MOUNT
from docularity.runner.attempts import AttemptKey, AttemptRecord, ContainerEvidence, MountEvidence
from docularity.runner.layout import RunLayout
from docularity.verify.checks import Outcome
from docularity.verify.context import UnavailableError, VerifyContext, describe
from docularity.verify.model import summarize

#: What this check shows for an attempt, given exactly one evidence record.
_SHOWS = "a fresh, isolated container ran"

#: The mount type of a host directory.
_BIND = "bind"

#: Characters of a reported value a finding shows.
_SHOWN_CHARS = 40

#: Unexpected mounts or tmpfs of one container a finding lists before it says "and N more".
_SHOWN_MOUNTS = 3


def check(context: VerifyContext) -> Outcome:
    outcome = Outcome()
    reasons: list[str] = []

    def load[T](accessor: Callable[[], T]) -> T | None:
        try:
            return accessor()
        except UnavailableError as exc:
            reasons.append(str(exc))
            return None

    attempts = load(context.attempts)
    evidence = load(context.evidence)
    outcome.findings.extend(
        f"cannot check isolation: {reason}" for reason in dict.fromkeys(reasons)
    )
    if attempts is not None and evidence is not None:
        outcome.findings.extend(_coverage_findings(attempts, evidence))
    if evidence is None:
        return outcome

    directories = {PurePosixPath(item.output_dir) for item in evidence}
    outcome.checked = (
        f"{len(evidence)} container(s), {len(directories)} distinct output directories"
    )
    outcome.findings.extend(_container_findings(evidence))
    outcome.findings.extend(_directory_findings(context.layout, evidence))
    outcome.findings.extend(_filesystem_findings(evidence))
    outcome.findings.extend(_source_findings(evidence))
    return outcome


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


def _container_findings(evidence: Sequence[ContainerEvidence]) -> list[str]:
    """Rule 2: one container per evidence record, removed after its attempt."""
    seen = Counter(item.container_id for item in evidence)
    findings: list[str] = []
    shared = [describe(item.key) for item in evidence if seen[item.container_id] > 1]
    if shared:
        findings.append(
            summarize("evidence record(s) naming a container another record names too", shared)
        )
    kept = [describe(item.key) for item in evidence if not item.removed]
    if kept:
        findings.append(
            summarize(
                "container(s) the runtime did not confirm as removed after their attempt, so "
                "that a later attempt could meet them again",
                kept,
            )
        )
    return findings


def _directory_findings(layout: RunLayout, evidence: Sequence[ContainerEvidence]) -> list[str]:
    """Rule 3: a fresh output directory of the attempt's own, and its document's input."""
    stale = [describe(item.key) for item in evidence if not item.output_dir_fresh]
    misplaced = [
        describe(item.key)
        for item in evidence
        if item.output_dir != layout.relative(layout.output_dir(item.key))
    ]
    owners: dict[PurePosixPath, set[AttemptKey]] = {}
    for item in evidence:
        owners.setdefault(PurePosixPath(item.output_dir), set()).add(item.key)
    shared = [
        describe(item.key) for item in evidence if len(owners[PurePosixPath(item.output_dir)]) > 1
    ]
    foreign = [
        describe(item.key)
        for item in evidence
        if item.input_dir != layout.relative(layout.input_dir(item.doc_id))
    ]
    findings: list[str] = []
    if stale:
        findings.append(
            summarize(
                "attempt(s) whose output directory the harness did not create fresh for them",
                stale,
            )
        )
    if misplaced:
        findings.append(
            summarize(
                "attempt(s) whose output directory is not the run layout's directory for that "
                "attempt",
                misplaced,
            )
        )
    if shared:
        findings.append(
            summarize("attempt(s) sharing an output directory with another attempt", shared)
        )
    if foreign:
        findings.append(
            summarize(
                "attempt(s) whose input directory is not the run layout's input directory of "
                "their document",
                foreign,
            )
        )
    return findings


def _filesystem_findings(evidence: Sequence[ContainerEvidence]) -> list[str]:
    """Rule 4: a read-only root, a tmpfs at /tmp, and exactly the two binds of the contract."""
    writable = [describe(item.key) for item in evidence if not item.readonly_rootfs]
    tmpfs = [
        f"{describe(item.key)} ({_listed(item.tmpfs) or 'none'})"
        for item in evidence
        if item.tmpfs != (TMPFS_MOUNT,)
    ]
    mounts: list[str] = []
    for item in evidence:
        problems = _mount_problems(item.mounts)
        if problems:
            mounts.append(f"{describe(item.key)} ({'; '.join(problems)})")
    findings: list[str] = []
    if writable:
        findings.append(summarize("container(s) with a writable root filesystem", writable))
    if tmpfs:
        findings.append(
            summarize(
                f"container(s) whose tmpfs mounts are not exactly one at {TMPFS_MOUNT}", tmpfs
            )
        )
    if mounts:
        findings.append(
            summarize(
                f"container(s) whose mounts are not exactly a read-only bind at {IN_MOUNT} and a "
                f"read-write bind at {OUT_MOUNT}",
                mounts,
            )
        )
    return findings


def _mount_problems(mounts: Sequence[MountEvidence]) -> list[str]:
    """How a container's mounts differ from the contract's two binds, in short phrases."""
    problems: list[str] = []
    for destination, read_write in ((IN_MOUNT, False), (OUT_MOUNT, True)):
        found = [mount for mount in mounts if mount.destination == destination]
        if not found:
            problems.append(f"no mount at {destination}")
        elif len(found) > 1:
            problems.append(f"{len(found)} mounts at {destination}")
        for mount in found:
            if mount.type != _BIND:
                problems.append(f"{destination} is a {_shown(mount.type)} mount")
            if mount.read_write != read_write:
                access = "read-write" if mount.read_write else "read-only"
                problems.append(f"{destination} mounted {access}")
    others = [mount for mount in mounts if mount.destination not in (IN_MOUNT, OUT_MOUNT)]
    problems.extend(
        f"a {_shown(mount.type)} mount at {_shown(mount.destination)}"
        for mount in others[:_SHOWN_MOUNTS]
    )
    if len(others) > _SHOWN_MOUNTS:
        problems.append(f"and {len(others) - _SHOWN_MOUNTS} more mount(s)")
    return problems


def _source_findings(evidence: Sequence[ContainerEvidence]) -> list[str]:
    """Rule 5: each container mounted directories of its own run directory, and no other's.

    Who mounted a directory is collected once, and directories inside others are
    found in one pass over them sorted, so the judgement stays close to linear in
    the mounts even when every record names the same source.
    """
    attempts_at: dict[str, set[AttemptKey]] = {}
    documents_at: dict[str, set[str]] = {}
    for item in evidence:
        for mount in item.mounts:
            directory = _directory(mount.source)
            if directory is not None:
                attempts_at.setdefault(directory, set()).add(item.key)
                documents_at.setdefault(directory, set()).add(item.doc_id)
    overlapping = _overlapping(attempts_at)

    out_shared: list[str] = []
    out_elsewhere: list[str] = []
    in_shared: list[str] = []
    in_elsewhere: list[str] = []
    split: list[str] = []
    nested: list[str] = []
    for item in evidence:
        name = describe(item.key)
        roots: set[tuple[str, ...]] = set()
        for mount in item.mounts:
            directory = _directory(mount.source)
            if directory in overlapping:
                nested.append(name)
            if mount.destination == OUT_MOUNT:
                if directory is not None and len(attempts_at[directory]) > 1:
                    out_shared.append(name)
                root = _root(directory, item.output_dir)
                if root is None:
                    out_elsewhere.append(name)
                else:
                    roots.add(root)
            elif mount.destination == IN_MOUNT:
                if directory is not None and len(documents_at[directory]) > 1:
                    in_shared.append(name)
                root = _root(directory, item.input_dir)
                if root is None:
                    in_elsewhere.append(name)
                else:
                    roots.add(root)
        if len(roots) > 1:
            split.append(name)

    labelled = (
        (
            f"attempt(s) whose directory mounted at {OUT_MOUNT} another attempt mounted too",
            out_shared,
        ),
        (
            f"attempt(s) whose directory mounted at {OUT_MOUNT} is not the output directory their "
            "evidence names",
            out_elsewhere,
        ),
        (
            f"attempt(s) whose directory mounted at {IN_MOUNT} an attempt of another document "
            "mounted too",
            in_shared,
        ),
        (
            f"attempt(s) whose directory mounted at {IN_MOUNT} is not the input directory their "
            "evidence names",
            in_elsewhere,
        ),
        (
            f"attempt(s) whose directories mounted at {IN_MOUNT} and {OUT_MOUNT} lie in different "
            "run directories",
            split,
        ),
        (
            "attempt(s) with a mounted directory that lies inside, or contains, another directory "
            "mounted in the run",
            nested,
        ),
    )
    return [summarize(label, list(dict.fromkeys(names))) for label, names in labelled if names]


def _directory(source: str) -> str | None:
    """``source`` as a normalized absolute path; None if it is not absolute or climbs with ``..``.

    The runtime reports the absolute path a bind was made from, and the runner
    resolved it first. A relative path, or one that climbs with ``..``, names no
    directory that could be compared with the directories of other mounts.
    """
    path = PurePosixPath(source)
    if path.root != "/" or ".." in path.parts or chr(0) in source:
        return None
    return str(path)


def _root(directory: str | None, tail: str) -> tuple[str, ...] | None:
    """The run directory ``directory`` lies in, as path components, if it ends with ``tail``.

    ``tail`` is a directory relative to the run directory, as the evidence names
    it. None if ``directory`` is None or does not end with the components of
    ``tail``, which must have at least one.
    """
    if directory is None:
        return None
    ending = PurePosixPath(tail).parts
    parts = PurePosixPath(directory).parts
    if not ending or parts[-len(ending) :] != ending:
        return None
    return parts[: -len(ending)]


def _overlapping(directories: Iterable[str]) -> set[str]:
    """Those of the (distinct, normalized) ``directories`` that lie inside or contain another.

    Sorted by path components (``/`` is ordered before every other character),
    a directory is directly followed by every directory inside it, so one pass
    with a stack of the enclosing directories finds each one.
    """
    found: set[str] = set()
    enclosing: list[str] = []
    for directory in sorted(directories, key=lambda path: path.replace("/", chr(0))):
        while enclosing and not directory.startswith(enclosing[-1].rstrip("/") + "/"):
            enclosing.pop()
        if enclosing:
            found.update((directory, enclosing[-1]))
        enclosing.append(directory)
    return found


def _shown(value: str) -> str:
    """A reported value as a finding shows it: escaped, and cut short."""
    if len(value) <= _SHOWN_CHARS:
        return repr(value)
    return f"{value[:_SHOWN_CHARS]!r}..."


def _listed(values: Sequence[str]) -> str:
    listed = ", ".join(_shown(value) for value in values[:_SHOWN_MOUNTS])
    more = len(values) - _SHOWN_MOUNTS
    return listed + (f", and {more} more" if more > 0 else "")
