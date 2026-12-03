"""The container runtime interface the runner executes attempts through.

The runner never shells out directly. It talks to a :class:`ContainerRuntime`,
so the same runner code drives real containers in production and an in-process
fake in tests. The interface deliberately offers no way to relax isolation:
there is no parameter that enables networking, makes the root filesystem
writable or adds a mount.

Every attempt runs in a container with this fixed shape (SPEC 3.3)::

    --network none --read-only --tmpfs /tmp
    -v <input_dir>:/in:ro -v <output_dir>:/out
    <image@digest> <args...>
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

IN_MOUNT = "/in"
OUT_MOUNT = "/out"
TMPFS_MOUNT = "/tmp"
NETWORK_NONE = "none"

#: Where an adapter writes its result, as seen from inside the container.
RESULT_PATH = f"{OUT_MOUNT}/result.json"


def adapter_args(config: str, input_name: str) -> tuple[str, ...]:
    """The adapter command line of SPEC 3.3: ``--config <name> /in/<file> /out/result.json``.

    The runner and the conformance suite both build it here, so an adapter is
    tested with exactly the invocation it is later run with.
    """
    return ("--config", config, f"{IN_MOUNT}/{input_name}", RESULT_PATH)


class ContainerRuntimeError(RuntimeError):
    """The runtime itself failed (daemon unreachable, image missing, create failed).

    This is an infrastructure failure, not an engine failure. The runner stops
    without recording an attempt, and the run can be resumed later.
    """


@dataclass(frozen=True)
class RuntimeInfo:
    runtime: str
    client_version: str
    server_version: str
    os: str
    arch: str
    cpus: int
    mem_bytes: int


@dataclass(frozen=True)
class ImageInfo:
    reference: str
    """The reference that was resolved."""
    image_id: str
    """The runtime's ID for the image (``sha256:...``)."""
    repo_digests: tuple[str, ...]
    """Every ``repo@sha256:...`` name the runtime knows the image by."""
    labels: Mapping[str, str] = field(default_factory=dict[str, str])
    """The labels of the image config (empty if it has none)."""


@dataclass(frozen=True)
class ContainerRequest:
    image_ref: str
    args: tuple[str, ...]
    input_dir: Path
    output_dir: Path
    timeout_s: float
    name: str
    labels: Mapping[str, str] = field(default_factory=dict[str, str])


@dataclass(frozen=True)
class MountFact:
    source: str
    destination: str
    read_write: bool
    type: str


@dataclass(frozen=True)
class ContainerFacts:
    """What the runtime reports about a container, read back after it ran."""

    container_id: str
    container_name: str
    image_id: str
    args: tuple[str, ...]
    network_mode: str
    networks: tuple[str, ...]
    readonly_rootfs: bool
    mounts: tuple[MountFact, ...]
    tmpfs: tuple[str, ...]
    oom_killed: bool | None
    removed: bool


@dataclass(frozen=True)
class ContainerOutcome:
    timed_out: bool
    exit_code: int | None
    """Null when the harness killed the container on timeout."""
    stderr_tail: str
    wall_ms: float
    started_at: str
    finished_at: str
    facts: ContainerFacts


class ContainerRuntime(Protocol):
    def info(self) -> RuntimeInfo:
        """Describe the runtime. Raises ContainerRuntimeError if it is unreachable."""
        ...

    def resolve_image(self, reference: str) -> ImageInfo | None:
        """Find ``reference`` locally, pulling it if needed. None if it cannot be found."""
        ...

    def run(self, request: ContainerRequest) -> ContainerOutcome:
        """Run one fresh container to completion or timeout, then remove it.

        Raises ContainerRuntimeError for infrastructure failures. An engine that
        crashes, hangs or writes garbage is *not* an error here: it is an outcome.
        """
        ...
