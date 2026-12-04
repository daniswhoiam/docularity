"""A pretend LibreOffice producer container, and a runtime that routes to it.

The LibreOffice producer runs a container for every conversion. Tests that are
about what happens around a conversion (the generator, validation, V1 and V10)
do not need LibreOffice itself: :class:`FakeLibreOffice` is a container runtime
whose "conversion" hands back a DOCX the test chose for the ODT it was given,
usually python-docx's document of the same tree, which holds the tree's
content. What the real LibreOffice does is tested with Docker
(``tests/corpus/test_libreoffice_docker.py`` and the Docker-marked V10 tests).

:class:`Routing` sends the producer's requests to one runtime and everything else
(the engines of a run) to another, so one ``verify`` can use both.
"""

from __future__ import annotations

import io
import itertools
import threading
import zipfile
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from docularity.adapters.runtime import (
    NETWORK_NONE,
    ContainerFacts,
    ContainerOutcome,
    ContainerRequest,
    ContainerRuntime,
    ContainerRuntimeError,
    ImageInfo,
    RuntimeInfo,
)
from docularity.corpus.producers import LibreOfficeProducer
from docularity.corpus.producers.libreoffice import (
    INPUT_NAME,
    OUTPUT_NAME,
    VERSION_NAME,
)
from docularity.corpus.producers.odt import write_odt
from docularity.corpus.producers.python_docx import PythonDocxProducer
from docularity.corpus.tree import DocTree
from support.fake_runtime import FAKE_RUNTIME_INFO

#: How a pretend conversion turns the ODT it was given into the files it leaves in /out.
type Conversion = Callable[[bytes, tuple[str, ...]], Mapping[str, bytes]]

_NUMBERS = itertools.count(1)


#: The producers of this checkout, whose images it pins (``producers/``).
_PRODUCERS = Path(__file__).resolve().parents[2] / "producers"


def pinned_digest() -> str:
    """The digest this checkout's ``producers/libreoffice/producer.yaml`` pins.

    Read from this checkout whatever the working directory is, as ``verify`` reads it.
    """
    return LibreOfficeProducer().pinned_in(_PRODUCERS).pinned().digest


def by_python_docx(trees: Iterable[DocTree], version: str = "LibreOffice 25.2.3.2 x") -> Conversion:
    """A conversion that answers the ODT of each of ``trees`` with python-docx's document
    of that tree, its author renamed so that the bytes differ from python-docx's, and
    ``--version`` with ``version``. Any other ODT leaves nothing."""
    producer = PythonDocxProducer()
    documents = {write_odt(tree): tree for tree in trees}

    def convert(odt: bytes, args: tuple[str, ...]) -> Mapping[str, bytes]:
        if args == ("--version",):
            return {VERSION_NAME: version.encode()}
        tree = documents.get(odt)
        return {} if tree is None else {OUTPUT_NAME: _renamed(producer.render(tree))}

    return convert


def _renamed(document: bytes) -> bytes:
    """``document`` with the author in its core properties changed: other bytes, same content."""
    source = zipfile.ZipFile(io.BytesIO(document))
    buffer = io.BytesIO()
    with source, zipfile.ZipFile(buffer, "w") as target:
        for info in source.infolist():
            data = source.read(info)
            if info.filename == "docProps/core.xml":
                data = data.replace(b">docularity<", b">stand-in<")
            target.writestr(info.filename, data)
    return buffer.getvalue()


@dataclass
class FakeLibreOffice:
    """A container runtime that pretends to be the producer image.

    The image it resolves has the ID ``image_id`` (by default the pinned digest);
    containers report ``run_image_id`` (by default the same) and the network and
    root file system given. ``exit_code``, ``timed_out`` and ``fail`` make a
    conversion end badly; ``unavailable`` makes the image unknown.
    """

    conversion: Conversion
    image_id: str = field(default_factory=pinned_digest)
    run_image_id: str | None = None
    network_mode: str = NETWORK_NONE
    readonly_rootfs: bool = True
    exit_code: int = 0
    timed_out: bool = False
    fail: str | None = None
    unavailable: bool = False
    requests: list[ContainerRequest] = field(default_factory=list[ContainerRequest])
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def info(self) -> RuntimeInfo:
        return FAKE_RUNTIME_INFO

    def resolve_image(self, reference: str) -> ImageInfo | None:
        if self.fail is not None:
            raise ContainerRuntimeError(self.fail)
        if self.unavailable:
            return None
        return ImageInfo(reference=reference, image_id=self.image_id, repo_digests=(reference,))

    def run(self, request: ContainerRequest) -> ContainerOutcome:
        with self._lock:
            self.requests.append(request)
        if self.fail is not None:
            raise ContainerRuntimeError(self.fail)
        odt = (request.input_dir / INPUT_NAME).read_bytes()
        if not self.timed_out and self.exit_code == 0:
            for name, data in self.conversion(odt, request.args).items():
                (request.output_dir / name).write_bytes(data)
        number = next(_NUMBERS)
        facts = ContainerFacts(
            container_id=f"producer-{number}",
            container_name=request.name,
            image_id=self.run_image_id or self.image_id,
            args=request.args,
            network_mode=self.network_mode,
            networks=(),
            readonly_rootfs=self.readonly_rootfs,
            mounts=(),
            tmpfs=("/tmp",),
            oom_killed=False,
            removed=True,
        )
        return ContainerOutcome(
            timed_out=self.timed_out,
            exit_code=None if self.timed_out else self.exit_code,
            stderr_tail="soffice said something\n",
            wall_ms=5.0,
            started_at="2026-01-01T00:00:00.000Z",
            finished_at="2026-01-01T00:00:00.005Z",
            facts=facts,
        )


@dataclass
class Routing:
    """Producer containers go to ``producer``, every other container to ``engines``."""

    engines: ContainerRuntime
    producer: ContainerRuntime

    def _for_image(self, reference: str) -> ContainerRuntime:
        return self.producer if reference.startswith("docularity/producer-") else self.engines

    def info(self) -> RuntimeInfo:
        return self.engines.info()

    def resolve_image(self, reference: str) -> ImageInfo | None:
        return self._for_image(reference).resolve_image(reference)

    def run(self, request: ContainerRequest) -> ContainerOutcome:
        return self._for_image(request.image_ref).run(request)
