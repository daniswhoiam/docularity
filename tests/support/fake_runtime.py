"""An in-process :class:`ContainerRuntime` for tests: no Docker, fully scripted.

A test describes what the pretend container does for each request with a
*behavior*: write a result (or garbage, or nothing), exit with some code, emit
stderr, time out, or make the runtime itself fail. By default the facts the
fake reports describe a correctly isolated container; ``facts_override`` lets a
test report something else, which is how broken runs are built for the
mutation tests of ``verify``.
"""

from __future__ import annotations

import itertools
import json
import threading
from collections.abc import Callable, Iterator, Mapping
from dataclasses import KW_ONLY, dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from docularity.adapters.reproducible import REVISION_LABEL, git_tree_id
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
from docularity.canonical import sha256_text
from docularity.runner.attempts import STDERR_TAIL_BYTES, AttemptKey
from docularity.runner.execute import format_timestamp
from docularity.runner.layout import RESULT_FILENAME

#: Container numbers are unique across every FakeRuntime in the process, so a
#: resumed run (a new FakeRuntime on the same run directory) never reuses an id.
_CONTAINER_NUMBERS = itertools.count(1)

#: Clock start of every FakeRuntime that is not given one.
FAKE_EPOCH = datetime(2026, 1, 1, tzinfo=UTC)

FAKE_RUNTIME_INFO = RuntimeInfo(
    runtime="fake",
    client_version="0.0.0-fake",
    server_version="0.0.0-fake",
    os="FakeOS",
    arch="fake64",
    cpus=4,
    mem_bytes=8 * 1024**3,
)


@dataclass(frozen=True)
class FakeBehavior:
    """What one pretend container does."""

    result: bytes | Mapping[str, Any] | None = None
    """Written to ``<output_dir>/result.json`` (a mapping is JSON-encoded); None writes nothing."""
    exit_code: int = 0
    stderr: bytes = b""
    timed_out: bool = False
    """The harness timeout expires; ``exit_code`` is then reported as None."""
    raises: Callable[[], BaseException] | None = None
    """The runtime call raises this instead of producing an outcome."""
    wall_ms: float = 12.5


type Behavior = Callable[[ContainerRequest], FakeBehavior]


def result_bytes(behavior: FakeBehavior) -> bytes | None:
    """Exactly the bytes the pretend container writes to ``result.json``, if any."""
    if behavior.result is None or isinstance(behavior.result, bytes):
        return behavior.result
    return json.dumps(behavior.result, ensure_ascii=False).encode("utf-8")


def result_document(
    status: str,
    *,
    content: str | None = None,
    error: tuple[str, str] | None = None,
    engine_name: str = "fake-engine",
    engine_version: str = "1.0",
) -> dict[str, Any]:
    document: dict[str, Any] = {
        "schema_version": "1",
        "status": status,
        "engine": {"name": engine_name, "version": engine_version},
    }
    if content is not None:
        document["output"] = {"format": "markdown", "content": content}
    if error is not None:
        document["error"] = {"type": error[0], "message": error[1]}
    return document


def ok_markdown(
    content: str, engine_name: str = "fake-engine", engine_version: str = "1.0"
) -> FakeBehavior:
    return FakeBehavior(
        result=result_document(
            "ok", content=content, engine_name=engine_name, engine_version=engine_version
        )
    )


def error_result(type: str, message: str) -> FakeBehavior:
    return FakeBehavior(result=result_document("error", error=(type, message)), exit_code=1)


def unsupported_result() -> FakeBehavior:
    return FakeBehavior(result=result_document("unsupported"))


def garbage_bytes() -> FakeBehavior:
    return FakeBehavior(result=b"\x00\xffthis is not json{")


def no_result(exit_code: int = 0) -> FakeBehavior:
    return FakeBehavior(result=None, exit_code=exit_code)


def timeout() -> FakeBehavior:
    return FakeBehavior(timed_out=True, stderr=b"still working...\n")


def runtime_failure(message: str = "the container runtime is gone") -> FakeBehavior:
    return FakeBehavior(raises=lambda: ContainerRuntimeError(message))


def raising(factory: Callable[[], BaseException]) -> FakeBehavior:
    """The runtime call raises ``factory()``, for example a KeyboardInterrupt."""
    return FakeBehavior(raises=factory)


def always(behavior: FakeBehavior) -> Behavior:
    return lambda _request: behavior


def doc_of(request: ContainerRequest) -> str:
    return request.labels["docularity.doc_id"]


def engine_of(request: ContainerRequest) -> str:
    return request.labels["docularity.engine"]


def key_of(request: ContainerRequest) -> AttemptKey:
    """The attempt a request runs, read back from the labels the runner set."""
    labels = request.labels
    return AttemptKey(
        labels["docularity.engine"],
        labels["docularity.config"],
        labels["docularity.doc_id"],
        int(labels["docularity.repetition"]),
    )


def markdown_for(doc_id: str) -> str:
    """A faithful Markdown rendering of the document :func:`factories.doc_tree` builds."""
    return f"# Title of {doc_id}\n\nFirst paragraph of {doc_id}.\n\nSecond paragraph of {doc_id}.\n"


def ok_by_doc(request: ContainerRequest) -> FakeBehavior:
    """Every document converts correctly; the content depends only on the document."""
    return ok_markdown(markdown_for(doc_of(request)))


#: The build inputs every fake adapter directory holds (``support.factories``
#: writes them), and the ``revision`` label an image built from them carries
#: (ADR 0026, section 4). Every fake image claims to be built from them, so a
#: fake adapter whose files are untouched runs; one whose files were edited
#: after its "build" is refused (question Q104).
FAKE_BUILD_INPUTS: Mapping[str, bytes] = {
    "Dockerfile": b"# The one build input of every fake adapter in the tests.\nFROM scratch\n"
}
FAKE_REVISION = git_tree_id({path: (False, data) for path, data in FAKE_BUILD_INPUTS.items()})


def fake_image(reference: str, *, revision: str | None = FAKE_REVISION) -> ImageInfo:
    """An image known by ``reference`` with a stable fake ID derived from it.

    It carries the ``revision`` label of :data:`FAKE_BUILD_INPUTS`, or the one
    given, or none (``revision=None``).
    """
    return ImageInfo(
        reference=reference,
        image_id="sha256:" + sha256_text(f"fake-image:{reference}"),
        repo_digests=(reference,),
        labels={} if revision is None else {REVISION_LABEL: revision},
    )


def ticking_clock(start: datetime = FAKE_EPOCH) -> Callable[[], datetime]:
    """A thread-safe clock that advances by one millisecond per call.

    Every FakeRuntime gets its own unless it is given one. Handing the same clock
    to the runtime of an interrupted run and to the runtime that resumes it makes
    the timestamps of the two together equal those of one uninterrupted run.
    """
    lock = threading.Lock()
    ticks: Iterator[int] = iter(range(1 << 62))

    def clock() -> datetime:
        with lock:
            return start + timedelta(milliseconds=next(ticks))

    return clock


@dataclass
class FakeRuntime:
    """A thread-safe scripted ContainerRuntime.

    ``images=None`` resolves every reference with :func:`fake_image`; a mapping
    resolves only the references it lists and returns None for the rest.
    """

    behavior: Behavior
    _: KW_ONLY
    images: Mapping[str, ImageInfo] | None = None
    facts_override: Callable[[ContainerRequest, ContainerFacts], ContainerFacts] | None = None
    now: Callable[[], datetime] | None = None
    runtime_info: RuntimeInfo = FAKE_RUNTIME_INFO
    info_error: str | None = None
    """When set, ``info()`` raises ContainerRuntimeError with this message."""
    requests: list[ContainerRequest] = field(default_factory=list[ContainerRequest])
    resolved: list[str] = field(default_factory=list[str])
    _lock: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False)
    _clock: Callable[[], datetime] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._clock = self.now if self.now is not None else ticking_clock()

    def info(self) -> RuntimeInfo:
        if self.info_error is not None:
            raise ContainerRuntimeError(self.info_error)
        return self.runtime_info

    def resolve_image(self, reference: str) -> ImageInfo | None:
        with self._lock:
            self.resolved.append(reference)
        return self._lookup(reference)

    def _lookup(self, reference: str) -> ImageInfo | None:
        if self.images is None:
            return fake_image(reference)
        return self.images.get(reference)

    def run(self, request: ContainerRequest) -> ContainerOutcome:
        with self._lock:
            self.requests.append(request)
            number = next(_CONTAINER_NUMBERS)
        behavior = self.behavior(request)
        if behavior.raises is not None:
            raise behavior.raises()
        started_at = format_timestamp(self._clock())
        payload = result_bytes(behavior)
        if payload is not None:
            (request.output_dir / RESULT_FILENAME).write_bytes(payload)
        finished_at = format_timestamp(self._clock())
        facts = self.default_facts(request, number)
        if self.facts_override is not None:
            facts = self.facts_override(request, facts)
        return ContainerOutcome(
            timed_out=behavior.timed_out,
            exit_code=None if behavior.timed_out else behavior.exit_code,
            stderr_tail=behavior.stderr[-STDERR_TAIL_BYTES:].decode("utf-8", errors="replace"),
            wall_ms=behavior.wall_ms,
            started_at=started_at,
            finished_at=finished_at,
            facts=facts,
        )

    def default_facts(self, request: ContainerRequest, number: int) -> ContainerFacts:
        """Facts of a correctly isolated container that ran ``request``."""
        image = self._lookup(request.image_ref) or fake_image(request.image_ref)
        return ContainerFacts(
            container_id=sha256_text(f"fake-container:{request.name}:{number}"),
            container_name=request.name,
            image_id=image.image_id,
            args=request.args,
            network_mode=NETWORK_NONE,
            networks=(NETWORK_NONE,),
            readonly_rootfs=True,
            mounts=(
                MountFact(str(request.input_dir), IN_MOUNT, read_write=False, type="bind"),
                MountFact(str(request.output_dir), OUT_MOUNT, read_write=True, type="bind"),
            ),
            tmpfs=(TMPFS_MOUNT,),
            oom_killed=False,
            removed=True,
        )
