"""The Docker implementation of :class:`ContainerRuntime`, driving the docker CLI.

Every attempt is one container with the fixed isolation shape described in
:mod:`docularity.adapters.runtime`. The flags are written out below and nothing
can change them: there is no parameter for networking, a writable root
filesystem or extra mounts.

The CLI is driven through an ``execute`` seam so that argv construction and the
parsing of docker's JSON can be tested without a daemon. What docker reports
after a container ran (``docker inspect``) is authoritative for the outcome; the
rule that separates an attempt's outcome from an infrastructure failure is:
if inspect succeeds, whatever happened is an outcome; if inspect fails, the
runtime failed and :class:`ContainerRuntimeError` is raised.
"""

from __future__ import annotations

import dataclasses
import json
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import IO, Final, cast

from docularity.adapters.reproducible import (
    COMPATIBILITY_VERSION,
    SOURCE_DATE_EPOCH,
    BuildSettings,
    check_tag,
)
from docularity.adapters.runtime import (
    IN_MOUNT,
    NETWORK_NONE,
    OUT_MOUNT,
    TMPFS_MOUNT,
    ContainerFacts,
    ContainerOutcome,
    ContainerRequest,
    ContainerRuntimeError,
    ImageInfo,
    MountFact,
    RuntimeInfo,
)
from docularity.runner.attempts import STDERR_TAIL_BYTES

#: Removing a container: whatever state it is in, and together with the anonymous
#: volumes an image's ``VOLUME`` instruction gave it, so that nothing an attempt
#: wrote outlives its container.
_REMOVE: Final = ("rm", "--force", "--volumes")

#: Timeout for commands that only talk to the daemon (create, inspect, rm, ...).
CONTROL_TIMEOUT_S = 120.0


@dataclass(frozen=True)
class ExecResult:
    returncode: int
    stdout: bytes
    stderr: bytes


class ExecTimeout(Exception):  # noqa: N818 -- the name of the seam's contract
    """A command did not finish within its timeout. The child process has been killed.

    ``stderr`` holds what the command wrote to standard error before it was killed.
    """

    def __init__(self, message: str, stderr: bytes = b"") -> None:
        super().__init__(message)
        self.stderr = stderr


#: Runs ``argv`` to completion and captures its output; raises :class:`ExecTimeout`.
type Execute = Callable[[Sequence[str], float | None], ExecResult]

#: Runs ``argv`` with its output going to the user's terminal; returns the exit status.
type Stream = Callable[[Sequence[str]], int]


def subprocess_execute(argv: Sequence[str], timeout: float | None) -> ExecResult:
    """The default :data:`Execute`: ``subprocess.run`` with captured output."""
    try:
        completed = subprocess.run(
            list(argv),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        # subprocess.run has already killed and reaped the child at this point.
        partial = exc.stderr if isinstance(exc.stderr, bytes) else b""
        raise ExecTimeout(f"{argv[0]} did not finish within {timeout} s", partial) from exc
    except OSError as exc:
        raise ContainerRuntimeError(f"cannot execute {argv[0]!r}: {exc}") from exc
    return ExecResult(completed.returncode, completed.stdout, completed.stderr)


class _Tail:
    """Keeps the last ``limit`` bytes of a stream and discards the rest as it arrives."""

    def __init__(self, limit: int) -> None:
        self._limit = limit
        self._data = b""

    def drain(self, stream: IO[bytes]) -> None:
        while chunk := stream.read(65536):
            self._data = (self._data + chunk)[-self._limit :]

    def value(self) -> bytes:
        return self._data


def subprocess_attach(argv: Sequence[str], timeout: float | None) -> ExecResult:
    """The default way to run a container to its end: bounded memory.

    A container may print without limit. Its standard output is discarded and
    only the tail of its standard error is kept, so no adapter can exhaust the
    harness's memory. ``stdout`` of the result is always empty.
    """
    try:
        process = subprocess.Popen(
            list(argv),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
    except OSError as exc:
        raise ContainerRuntimeError(f"cannot execute {argv[0]!r}: {exc}") from exc
    tail = _Tail(STDERR_TAIL_BYTES)
    assert process.stderr is not None
    reader = threading.Thread(target=tail.drain, args=(process.stderr,), daemon=True)
    reader.start()
    try:
        returncode = process.wait(timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        process.kill()
        process.wait()
        reader.join()
        raise ExecTimeout(f"{argv[0]} did not finish within {timeout} s", tail.value()) from exc
    except BaseException:
        process.kill()
        process.wait()
        raise
    reader.join()
    return ExecResult(returncode, b"", tail.value())


def subprocess_stream(argv: Sequence[str]) -> int:
    """The default :data:`Stream`: the command's output goes to our standard error.

    Standard output stays free for whatever the caller prints as its result.
    """
    try:
        completed = subprocess.run(
            list(argv),
            stdin=subprocess.DEVNULL,
            stdout=sys.stderr,
            stderr=sys.stderr,
            check=False,
        )
    except OSError as exc:
        raise ContainerRuntimeError(f"cannot execute {argv[0]!r}: {exc}") from exc
    return completed.returncode


def utc_timestamp(moment: datetime | None = None) -> str:
    """UTC ISO 8601 with millisecond precision and a trailing ``Z``."""
    value = (moment or datetime.now(UTC)).astimezone(UTC)
    return value.strftime("%Y-%m-%dT%H:%M:%S.") + f"{value.microsecond // 1000:03d}Z"


def stderr_tail(stderr: bytes) -> str:
    """The last :data:`STDERR_TAIL_BYTES` bytes of ``stderr`` as text (SPEC 3.3)."""
    return stderr[-STDERR_TAIL_BYTES:].decode("utf-8", errors="replace")


class DockerRuntime:
    """A :class:`ContainerRuntime` backed by the docker CLI."""

    def __init__(
        self,
        binary: str = "docker",
        *,
        execute: Execute | None = None,
        stream: Stream | None = None,
        attach: Execute | None = None,
    ) -> None:
        self._binary = binary
        self._execute: Execute = execute or subprocess_execute
        self._stream: Stream = stream or subprocess_stream
        # Running a container goes through its own seam so that its output is
        # never held in memory. A test that scripts ``execute`` scripts this too.
        self._attach: Execute = attach or execute or subprocess_attach

    # ------------------------------------------------------------------
    # ContainerRuntime
    # ------------------------------------------------------------------

    def info(self) -> RuntimeInfo:
        version = self._control(["version", "--format", "{{json .}}"])
        if version.returncode != 0:
            raise ContainerRuntimeError(_unreachable(version))
        version_doc = _json_object(version.stdout, "docker version")
        if version_doc.get("Server") is None:
            raise ContainerRuntimeError(_unreachable(version))
        client = _obj(version_doc, "Client", "docker version")
        server = _obj(version_doc, "Server", "docker version")

        details = self._control(["info", "--format", "{{json .}}"])
        if details.returncode != 0:
            raise ContainerRuntimeError(_unreachable(details))
        info_doc = _json_object(details.stdout, "docker info")
        server_errors = info_doc.get("ServerErrors")
        if server_errors:
            joined = "; ".join(str(error) for error in _as_list(server_errors, "ServerErrors"))
            raise ContainerRuntimeError(f"the Docker daemon is not reachable: {joined}")
        return RuntimeInfo(
            runtime="docker",
            client_version=_str(client, "Version", "docker version Client"),
            server_version=_str(server, "Version", "docker version Server"),
            os=_str(info_doc, "OperatingSystem", "docker info"),
            arch=_str(info_doc, "Architecture", "docker info"),
            cpus=_int(info_doc, "NCPU", "docker info"),
            mem_bytes=_int(info_doc, "MemTotal", "docker info"),
        )

    def resolve_image(self, reference: str) -> ImageInfo | None:
        found = self.inspect_image(reference)
        if found is not None:
            return found
        self._call(["pull", reference], None)
        found = self.inspect_image(reference)
        if found is None:
            # Tell "the image does not exist" apart from "the daemon is down":
            # the latter is an infrastructure failure, not a missing image.
            self.info()
        return found

    def run(self, request: ContainerRequest) -> ContainerOutcome:
        input_dir = _mount_source(request.input_dir)
        output_dir = _mount_source(request.output_dir)
        self._best_effort([*_REMOVE, request.name])

        created = self._control(create_argv(request, input_dir=input_dir, output_dir=output_dir))
        if created.returncode != 0:
            raise ContainerRuntimeError(
                f"docker create failed for {request.name}: {_text(created.stderr)}"
            )
        container_id = created.stdout.decode("utf-8", errors="replace").strip()
        if not container_id:
            raise ContainerRuntimeError(f"docker create printed no container id for {request.name}")

        try:
            started_at = utc_timestamp()
            begin = time.monotonic()
            timed_out = False
            try:
                started = self._attach(
                    [self._binary, "start", "--attach", container_id], request.timeout_s
                )
                stderr = started.stderr
            except ExecTimeout as exc:
                timed_out = True
                stderr = exc.stderr
            wall_ms = (time.monotonic() - begin) * 1000.0
            finished_at = utc_timestamp()
            if timed_out:
                self._best_effort(["kill", container_id])
            facts, exit_code, state = self._inspect_container(container_id)
            if not timed_out:
                refuse_lost_container(request.name, state, exit_code)
        except BaseException:
            self._best_effort([*_REMOVE, container_id])
            raise

        removed = self._best_effort([*_REMOVE, container_id])
        return ContainerOutcome(
            timed_out=timed_out,
            exit_code=None if timed_out else exit_code,
            stderr_tail=stderr_tail(stderr),
            wall_ms=wall_ms,
            started_at=started_at,
            finished_at=finished_at,
            facts=dataclasses.replace(facts, removed=removed),
        )

    # ------------------------------------------------------------------
    # Images
    # ------------------------------------------------------------------

    def inspect_image(self, reference: str) -> ImageInfo | None:
        """Look ``reference`` up in the local image store only. None if it is not there."""
        inspected = self._control(["image", "inspect", reference])
        if inspected.returncode != 0:
            return None
        document = _single_object(inspected.stdout, "docker image inspect")
        return ImageInfo(
            reference=reference,
            image_id=_str(document, "Id", "image"),
            repo_digests=tuple(sorted(_str_list(document, "RepoDigests", "image"))),
            labels=_image_labels(document),
        )

    def build_image(
        self, context_dir: Path, tag: str, settings: BuildSettings | None = None
    ) -> None:
        """Build ``context_dir`` as ``tag``; docker's progress goes to standard error.

        With ``settings`` the build is reproducible (:func:`build_argv`); without,
        it is a plain ``docker build``.
        """
        try:
            argv = build_argv(context_dir, tag, settings)
        except ValueError as exc:
            raise ContainerRuntimeError(str(exc)) from exc
        status = self._stream([self._binary, *argv])
        if status != 0:
            raise ContainerRuntimeError(
                f"docker build of {context_dir} as {tag} failed with exit status {status}"
            )

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    def _call(self, args: Sequence[str], timeout: float | None) -> ExecResult:
        return self._execute([self._binary, *args], timeout)

    def _control(self, args: Sequence[str]) -> ExecResult:
        """A command that only talks to the daemon; not answering in time is a runtime failure."""
        try:
            return self._call(args, CONTROL_TIMEOUT_S)
        except ExecTimeout as exc:
            raise ContainerRuntimeError(
                f"docker {args[0]} did not answer within {CONTROL_TIMEOUT_S:g} s"
            ) from exc

    def _best_effort(self, args: Sequence[str]) -> bool:
        """Run a cleanup command; report success instead of raising."""
        try:
            return self._call(args, CONTROL_TIMEOUT_S).returncode == 0
        except (ExecTimeout, ContainerRuntimeError):
            return False

    def _inspect_container(self, container_id: str) -> tuple[ContainerFacts, int, ContainerState]:
        inspected = self._control(["inspect", container_id])
        if inspected.returncode != 0:
            raise ContainerRuntimeError(
                f"docker inspect {container_id} failed: {_text(inspected.stderr)}"
            )
        facts, exit_code = parse_container_inspect(inspected.stdout)
        return facts, exit_code, parse_container_state(inspected.stdout)


def create_argv(request: ContainerRequest, *, input_dir: str, output_dir: str) -> list[str]:
    """The ``docker create`` arguments (after the binary) for one attempt.

    The isolation flags are literals here; :class:`ContainerRequest` has no field
    that could change them.
    """
    # --pull never: the image was resolved before the run started, and a
    # container must only ever be created from exactly that image. If it has
    # vanished since, create fails instead of fetching something mid-run.
    argv = ["create", "--pull", "never", "--name", request.name]
    for key in sorted(request.labels):
        argv += ["--label", f"{key}={request.labels[key]}"]
    argv += [
        "--network",
        NETWORK_NONE,
        "--read-only",
        "--tmpfs",
        TMPFS_MOUNT,
        "-v",
        f"{input_dir}:{IN_MOUNT}:ro",
        "-v",
        f"{output_dir}:{OUT_MOUNT}",
        request.image_ref,
        *request.args,
    ]
    return argv


def build_argv(context_dir: Path, tag: str, settings: BuildSettings | None) -> list[str]:
    """The ``docker build`` arguments (after the binary).

    Without ``settings``: a plain build tagged ``tag``. With them, a build whose
    image digest depends only on its inputs (ADR 0026):

    * ``--provenance=false --sbom=false``: no attestations. Docker adds a
      provenance attestation by default, and it records when the build started
      and finished.
    * ``--build-arg SOURCE_DATE_EPOCH=<n>``: BuildKit uses it for the creation
      time in the image config and its history. A Dockerfile that declares
      ``ARG SOURCE_DATE_EPOCH`` also passes it to its ``RUN`` steps.
    * ``--label`` for each label, in key order.
    * ``--output type=image``: ``rewrite-timestamp=true`` clamps the timestamps
      of the files in the new layers to ``SOURCE_DATE_EPOCH``;
      ``compatibility-version`` pins how the image is assembled; ``unpack=false``
      because the docker driver's exporter refuses to rewrite timestamps and
      unpack in one step (the image is unpacked when a container is created).
    * ``--no-cache`` if asked for, to show that a digest does not come from the cache.
    """
    check_tag(tag)
    if settings is None:
        return ["build", "-t", tag, str(context_dir)]
    argv = [
        "build",
        "--provenance=false",
        "--sbom=false",
        "--build-arg",
        f"{SOURCE_DATE_EPOCH}={settings.source_date_epoch}",
    ]
    for key in sorted(settings.labels):
        argv += ["--label", f"{key}={settings.labels[key]}"]
    exporter = (
        f"type=image,name={tag},rewrite-timestamp=true,unpack=false,"
        f"compatibility-version={COMPATIBILITY_VERSION}"
    )
    argv += ["--output", exporter]
    if settings.no_cache:
        argv.append("--no-cache")
    argv.append(str(context_dir))
    return argv


def parse_container_inspect(stdout: bytes) -> tuple[ContainerFacts, int]:
    """Parse ``docker inspect <id>`` into facts plus the container's exit code.

    ``removed`` is reported as False here; only a later successful removal sets it.
    """
    document = _single_object(stdout, "docker inspect")
    config = _obj(document, "Config", "container")
    host = _obj(document, "HostConfig", "container")
    settings = _obj(document, "NetworkSettings", "container")
    state = _obj(document, "State", "container")
    mounts = [_mount(item) for item in _list(document, "Mounts", "container")]
    oom_killed = state.get("OOMKilled")
    if oom_killed is not None and not isinstance(oom_killed, bool):
        raise ContainerRuntimeError("docker inspect: field 'State.OOMKilled' is not a boolean")
    facts = ContainerFacts(
        container_id=_str(document, "Id", "container"),
        container_name=_str(document, "Name", "container").removeprefix("/"),
        image_id=_str(document, "Image", "container"),
        args=tuple(_str_list(config, "Cmd", "Config")),
        network_mode=_str(host, "NetworkMode", "HostConfig"),
        networks=tuple(sorted(_keys(settings, "Networks", "NetworkSettings"))),
        readonly_rootfs=_bool(host, "ReadonlyRootfs", "HostConfig"),
        mounts=tuple(sorted(mounts, key=lambda mount: (mount.destination, mount.source))),
        tmpfs=tuple(sorted(_keys(host, "Tmpfs", "HostConfig"))),
        oom_killed=oom_killed,
        removed=False,
    )
    return facts, _int(state, "ExitCode", "State")


@dataclass(frozen=True)
class ContainerState:
    status: str
    """Docker's ``State.Status`` (created, running, exited, ...); empty if absent."""
    error: str
    """Docker's ``State.Error``: why the container could not be started, if it said."""


def parse_container_state(stdout: bytes) -> ContainerState:
    state = _obj(_single_object(stdout, "docker inspect"), "State", "container")
    status = state.get("Status")
    error = state.get("Error")
    return ContainerState(
        status=status if isinstance(status, str) else "",
        error=error if isinstance(error, str) else "",
    )


#: States in which a container has not ended although the attach call returned.
_STILL_ALIVE = frozenset({"running", "paused", "restarting"})


def refuse_lost_container(name: str, state: ContainerState, exit_code: int) -> None:
    """Tell a daemon hiccup apart from something an adapter did.

    An attempt is an outcome when its container ran and ended, or when it could
    not be started and Docker says why: an entrypoint that is missing or cannot
    be executed is an adapter defect. It is an infrastructure failure when Docker
    lost track of the container: the attach call returned while it is still
    alive, or it never started and nothing was recorded about that. Charging an
    engine for either would not be neutral, so these raise and the attempt is
    run again on resume.
    """
    if state.status in _STILL_ALIVE:
        raise ContainerRuntimeError(
            f"docker start --attach returned while container {name} was still {state.status}"
        )
    if state.status == "created" and exit_code == 0 and not state.error:
        raise ContainerRuntimeError(
            f"container {name} never started and Docker recorded no error for it"
        )


# --------------------------------------------------------------------------
# Defensive JSON access. Docker's output is untrusted input: every field is
# checked for presence and type, and a violation names the field.
# --------------------------------------------------------------------------

type _Json = dict[str, object]


def _parse(raw: bytes, what: str) -> object:
    try:
        value: object = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ContainerRuntimeError(f"{what}: output is not JSON: {exc}") from exc
    return value


def _json_object(raw: bytes, what: str) -> _Json:
    return _as_obj(_parse(raw, what), what)


def _single_object(raw: bytes, what: str) -> _Json:
    """The one object in the JSON array that ``docker inspect`` prints."""
    items = _as_list(_parse(raw, what), what)
    if len(items) != 1:
        raise ContainerRuntimeError(f"docker: {what} printed {len(items)} objects, expected 1")
    return _as_obj(items[0], f"{what}[0]")


def _as_obj(value: object, where: str) -> _Json:
    if not isinstance(value, dict):
        raise ContainerRuntimeError(f"docker: field '{where}' is not an object")
    result: _Json = {}
    for key, item in cast("dict[object, object]", value).items():
        if not isinstance(key, str):
            raise ContainerRuntimeError(f"docker: field '{where}' has a non-string key")
        result[key] = item
    return result


def _as_list(value: object, where: str) -> list[object]:
    if not isinstance(value, list):
        raise ContainerRuntimeError(f"docker: field '{where}' is not an array")
    return list(cast("list[object]", value))


def _field(document: _Json, name: str, where: str) -> object:
    if name not in document:
        raise ContainerRuntimeError(f"docker: field '{where}.{name}' is missing")
    return document[name]


def _wrong_type(name: str, where: str, expected: str) -> ContainerRuntimeError:
    return ContainerRuntimeError(f"docker: field '{where}.{name}' is not {expected}")


def _obj(document: _Json, name: str, where: str) -> _Json:
    return _as_obj(_field(document, name, where), f"{where}.{name}")


def _str(document: _Json, name: str, where: str) -> str:
    value = _field(document, name, where)
    if not isinstance(value, str):
        raise _wrong_type(name, where, "a string")
    return value


def _bool(document: _Json, name: str, where: str) -> bool:
    value = _field(document, name, where)
    if not isinstance(value, bool):
        raise _wrong_type(name, where, "a boolean")
    return value


def _int(document: _Json, name: str, where: str) -> int:
    value = _field(document, name, where)
    if isinstance(value, bool) or not isinstance(value, int):
        raise _wrong_type(name, where, "an integer")
    return value


def _list(document: _Json, name: str, where: str) -> list[object]:
    """A JSON array; docker writes ``null`` for an empty one in several places."""
    value = _field(document, name, where)
    if value is None:
        return []
    return _as_list(value, f"{where}.{name}")


def _str_list(document: _Json, name: str, where: str) -> list[str]:
    strings: list[str] = []
    for item in _list(document, name, where):
        if not isinstance(item, str):
            raise _wrong_type(name, where, "an array of strings")
        strings.append(item)
    return strings


def _keys(document: _Json, name: str, where: str) -> list[str]:
    """The keys of a JSON object; ``null`` counts as an empty object."""
    value = _field(document, name, where)
    if value is None:
        return []
    return list(_as_obj(value, f"{where}.{name}"))


def _image_labels(document: _Json) -> dict[str, str]:
    """``Config.Labels`` of ``docker image inspect``; absent or null means none."""
    config = document.get("Config")
    if config is None:
        return {}
    labels = _as_obj(config, "image.Config").get("Labels")
    if labels is None:
        return {}
    found: dict[str, str] = {}
    for key, value in _as_obj(labels, "image.Config.Labels").items():
        if not isinstance(value, str):
            raise _wrong_type(key, "image.Config.Labels", "a string")
        found[key] = value
    return found


def _mount(item: object) -> MountFact:
    mount = _as_obj(item, "Mounts[]")
    return MountFact(
        source=_str(mount, "Source", "Mounts[]"),
        destination=_str(mount, "Destination", "Mounts[]"),
        read_write=_bool(mount, "RW", "Mounts[]"),
        type=_str(mount, "Type", "Mounts[]"),
    )


def _mount_source(path: Path) -> str:
    """An absolute host path that ``-v`` can carry unambiguously."""
    resolved = str(path.resolve())
    if ":" in resolved:
        raise ContainerRuntimeError(
            f"cannot mount {resolved}: docker's -v syntax cannot express a path containing ':'"
        )
    return resolved


def _text(raw: bytes) -> str:
    return raw.decode("utf-8", errors="replace").strip()


def _unreachable(result: ExecResult) -> str:
    detail = _text(result.stderr) or _text(result.stdout) or f"exit status {result.returncode}"
    return f"the Docker daemon is not reachable (is Docker running?): {detail}"
