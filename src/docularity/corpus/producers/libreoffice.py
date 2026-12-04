"""The LibreOffice producer: tree -> ODT (our writer) -> DOCX (LibreOffice, in a container).

Decision D5 of the S1 remainder spec and ADR 0025. Every tree is rendered by
two producers whose documents share nothing but their content: python-docx,
and this one. Rendering a tree here takes four steps:

1. :func:`~docularity.corpus.producers.odt.write_odt` writes the tree as an
   OpenDocument Text file, from the OASIS specification, with no code in common
   with the python-docx producer.
2. LibreOffice converts that file to DOCX in the pinned producer image
   (``producers/libreoffice/``), run through the harness's container runtime
   like every container it runs: a fresh container per conversion, no network,
   a read-only root file system, the input read-only, a fresh output directory.
   The container must run from exactly the image the pin records.
3. The ZIP container LibreOffice writes is repacked canonically (``zipdet``).
   LibreOffice takes the document's dates from the ODT's fixed metadata and
   writes no revision ids for a document nobody edited, so the repacked
   package is a function of the tree (ADR 0025 records the evidence; a Docker
   test converts trees of every category twice).
4. The fidelity check reads the DOCX back with an independent reader and
   refuses it unless it shows exactly the tree (:mod:`docularity.corpus.fidelity`).

``producer_version`` names all three things the bytes depend on: the
LibreOffice version, the revision of our writer, and the image digest, as
``<LibreOffice version>+odt-r<revision>@sha256:<digest>``.

The pin lives in ``producers/libreoffice/producer.yaml`` in the checkout. It is
written by :func:`build_image` (``docularity corpus build-producer``) with the
digest of the image just built, as ``adapter build`` pins an adapter. The build
is the adapters' reproducible one (ADR 0026), so building the unchanged
directory again gives the same digest and the pin stays.
"""

from __future__ import annotations

import re
import stat
import tempfile
import threading
import uuid
import zipfile
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Final, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from docularity.adapters.contract import image_digest
from docularity.adapters.docker import DockerRuntime
from docularity.adapters.reproducible import (
    BuildInputError,
    ImageBuilder,
    ImageBuildError,
    build_reproducibly,
)
from docularity.adapters.runtime import (
    NETWORK_NONE,
    ContainerRequest,
    ContainerRuntime,
    ContainerRuntimeError,
    ImageInfo,
)
from docularity.canonical import write_bytes_atomic
from docularity.corpus.fidelity import FidelityError, check_fidelity
from docularity.corpus.producers.base import (
    ProducerImageMismatchError,
    ProducerUnavailableError,
    UnfaithfulDocumentError,
    UnsupportedNodeError,
)
from docularity.corpus.producers.odt import WRITER_REVISION, write_odt
from docularity.corpus.tree import DocTree
from docularity.corpus.zipdet import repack
from docularity.jsonl import FileReadError, read_regular_file, validation_problem
from docularity.paths import RepoRootError, producers_of, repo_root
from docularity.yamlio import MAX_YAML_BYTES, YamlError, parse_yaml

NAME: Final = "libreoffice"
DESCRIPTION_FILENAME: Final = "producer.yaml"

#: What a report says about this producer's documents, wherever it breaks scores down by
#: producer (question Q70, decided (a): kept as LibreOffice writes it, and named here).
REPORT_NOTE: Final = (
    'LibreOffice writes every heading with outline numbering of format "none" (ADR 0025, '
    "question Q70). No label is visible, but an engine that reads any numbered paragraph as a "
    "list item can take these headings for list items. The corpus keeps it: it is how "
    "LibreOffice writes DOCX, and the difference a second producer is there to expose."
)

#: What a report says about the corpus when it holds this producer's documents (question
#: Q69, decided (a)): their bytes depend on the machine's architecture.
ARCHITECTURE_NOTE: Final = (
    "The documents LibreOffice wrote depend on the architecture of the machine that generated "
    "the corpus: the producer image is built for one architecture, and LibreOffice writes the "
    "platform into every document (ADR 0025, question Q69). The slice-1 corpus manifest hash "
    "is the one of the arm64 documents, so a slice-1 run cannot be reproduced byte for byte "
    "on amd64."
)

#: What the container is given and what LibreOffice writes from it.
INPUT_NAME: Final = "input.odt"
OUTPUT_NAME: Final = "input.docx"
#: What ``convert --version`` writes.
VERSION_NAME: Final = "version.txt"

#: A conversion takes about a second; anything near this is a hang.
CONVERSION_TIMEOUT_S: Final = 120.0
#: Conversions run at once while a corpus is generated or validated. Each has a
#: container of its own, so the bytes never depend on this.
PARALLELISM: Final = 4
#: A converted document larger than this is not read.
MAX_DOCUMENT_BYTES: Final = 64 * 1024 * 1024

_CONTAINER_PREFIX: Final = "docularity.producer.libreoffice."
_IMAGE_LINE: Final = re.compile(rb"^image:[ \t]*(?P<value>[^\s#]+)[ \t]*$", re.MULTILINE)


class ProducerDescription(BaseModel):
    """``producers/libreoffice/producer.yaml``: what the producer image is."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: Literal["libreoffice"]
    libreoffice_version: Annotated[str, Field(pattern=r"^[0-9]+(\.[0-9]+){3}$", strict=True)]
    """The version ``soffice --version`` reports in the image."""
    debian_package_version: Annotated[str, Field(min_length=1, strict=True)]
    """The exact Debian package the Dockerfile installs."""
    license: Annotated[str, Field(min_length=1, strict=True)]
    """LibreOffice's licence as an SPDX expression; the image's ``licenses`` label."""
    image: Annotated[str, Field(min_length=1, strict=True)]
    """``repository@sha256:<digest>`` of the built image."""

    @property
    def repository(self) -> str:
        return self.image.split("@", 1)[0]

    @property
    def digest(self) -> str | None:
        return image_digest(self.image)


def default_directory() -> Path:
    """Where the checkout keeps this producer's image: ``producers/libreoffice``."""
    try:
        return producers_of(repo_root()) / NAME
    except RepoRootError as exc:
        raise ProducerUnavailableError(f"the {NAME} producer image is unknown: {exc}") from exc


def load_description(directory: Path) -> ProducerDescription:
    path = directory / DESCRIPTION_FILENAME
    try:
        data = read_regular_file(path, limit=MAX_YAML_BYTES)
    except FileReadError as exc:
        raise ProducerUnavailableError(f"cannot read {path}: {exc}") from exc
    if data is None:
        raise ProducerUnavailableError(f"{path} does not exist")
    try:
        return ProducerDescription.model_validate(parse_yaml(data))
    except YamlError as exc:
        raise ProducerUnavailableError(f"{path} is not a valid description: {exc}") from exc
    except ValidationError as exc:
        problem = validation_problem(exc)
        raise ProducerUnavailableError(f"{path} is not a valid description: {problem}") from exc


@dataclass(frozen=True)
class _Pinned:
    description: ProducerDescription
    digest: str


class LibreOfficeProducer:
    """Renders trees through our ODT writer and LibreOffice in the pinned image.

    ``runtime`` runs the containers (by default the Docker CLI); ``directory``
    holds the image's description (by default the checkout's), unless a
    ``description`` is given. Neither is looked at before a document is
    rendered or the version is asked for.
    """

    def __init__(
        self,
        runtime: ContainerRuntime | None = None,
        directory: Path | None = None,
        *,
        description: ProducerDescription | None = None,
    ) -> None:
        self._runtime = runtime
        self._directory = directory
        self._description = description
        self._lock = threading.Lock()
        self._resolved: ImageInfo | None = None

    @property
    def name(self) -> str:
        return NAME

    @property
    def format(self) -> str:
        return "docx"

    @property
    def parallelism(self) -> int:
        return PARALLELISM

    def using(self, runtime: ContainerRuntime) -> LibreOfficeProducer:
        return LibreOfficeProducer(runtime, self._directory, description=self._description)

    def pinned_in(self, producers: Path) -> LibreOfficeProducer:
        """This producer, its image described in ``producers/libreoffice``, not the default."""
        return LibreOfficeProducer(self._runtime, producers / NAME, description=self._description)

    def pinned(self) -> _Pinned:
        description = self._description or load_description(self._directory or default_directory())
        digest = description.digest
        if digest is None:
            raise ProducerUnavailableError(
                f"the {NAME} producer image {description.image!r} is not pinned by digest; "
                "build it with `docularity corpus build-producer`"
            )
        return _Pinned(description, digest)

    def version(self) -> str:
        """``<LibreOffice version>+odt-r<writer revision>@sha256:<image digest>``."""
        pinned = self.pinned()
        return f"{pinned.description.libreoffice_version}+odt-r{WRITER_REVISION}@{pinned.digest}"

    def render(self, tree: DocTree) -> bytes:
        document = self.convert(write_odt(tree))
        try:
            check_fidelity(tree, document)
        except FidelityError as exc:
            raise UnfaithfulDocumentError(
                f"the document LibreOffice wrote does not hold the tree: {exc}"
            ) from exc
        return document

    # -- the container ---------------------------------------------------------

    def runtime(self) -> ContainerRuntime:
        if self._runtime is None:
            self._runtime = DockerRuntime()
        return self._runtime

    def image(self, pinned: _Pinned) -> ImageInfo:
        """The pinned image, resolved once; it must be the image the pin names."""
        with self._lock:
            if self._resolved is None:
                try:
                    found = self.runtime().resolve_image(pinned.description.image)
                except ContainerRuntimeError as exc:
                    raise ProducerUnavailableError(
                        f"the container runtime failed to find the {NAME} producer image: {exc}"
                    ) from exc
                if found is None:
                    raise ProducerUnavailableError(
                        f"the {NAME} producer image {pinned.description.image} is not available "
                        "here; build it with `docularity corpus build-producer`"
                    )
                if found.image_id != pinned.digest:
                    raise ProducerImageMismatchError(
                        f"{pinned.description.image} resolves to the image {found.image_id}, "
                        f"not to {pinned.digest}"
                    )
                self._resolved = found
            return self._resolved

    def convert(self, odt: bytes) -> bytes:
        """The DOCX LibreOffice writes for ``odt``, repacked canonically."""
        output = self.run_container(odt, ())
        data = output.get(OUTPUT_NAME)
        if data is None or set(output) != {OUTPUT_NAME}:
            raise UnsupportedNodeError(
                f"LibreOffice left {sorted(output)} instead of exactly {OUTPUT_NAME}"
            )
        try:
            return repack(data)
        except (zipfile.BadZipFile, ValueError, OSError) as exc:
            raise UnsupportedNodeError(f"LibreOffice wrote no valid package: {exc}") from exc

    def libreoffice_version(self) -> str:
        """What ``soffice --version`` prints in the pinned image."""
        output = self.run_container(b"", ("--version",))
        data = output.get(VERSION_NAME)
        if data is None:
            raise ProducerUnavailableError(f"the producer image wrote no {VERSION_NAME}")
        return data.decode("utf-8", errors="replace").strip()

    def run_container(self, odt: bytes, args: tuple[str, ...]) -> dict[str, bytes]:
        """Run one fresh container on ``odt``; return the files it left in ``/out``.

        Infrastructure failures raise :class:`ProducerUnavailableError`, a
        container that ran from another image :class:`ProducerImageMismatchError`,
        and a conversion that did not end well :class:`UnsupportedNodeError`.
        """
        pinned = self.pinned()
        image = self.image(pinned)
        with tempfile.TemporaryDirectory(prefix="docularity-producer-") as scratch:
            input_dir, output_dir = Path(scratch) / "in", Path(scratch) / "out"
            input_dir.mkdir()
            output_dir.mkdir()
            (input_dir / INPUT_NAME).write_bytes(odt)
            # The image runs as an unprivileged user (Linux hosts check the bits).
            input_dir.chmod(0o755)
            (input_dir / INPUT_NAME).chmod(0o644)
            output_dir.chmod(0o777)
            request = ContainerRequest(
                image_ref=pinned.description.image,
                args=args,
                input_dir=input_dir,
                output_dir=output_dir,
                timeout_s=CONVERSION_TIMEOUT_S,
                name=f"{_CONTAINER_PREFIX}{uuid.uuid4().hex}",
                labels={"docularity.producer": NAME},
            )
            try:
                outcome = self.runtime().run(request)
            except ContainerRuntimeError as exc:
                raise ProducerUnavailableError(
                    f"the container runtime failed to run the {NAME} producer: {exc}"
                ) from exc
            facts = outcome.facts
            if facts.image_id != image.image_id:
                raise ProducerImageMismatchError(
                    f"the {NAME} producer ran from the image {facts.image_id}, not from "
                    f"{image.image_id}"
                )
            if facts.network_mode != NETWORK_NONE or facts.networks not in {(), ("none",)}:
                raise ProducerUnavailableError(f"the {NAME} producer ran with a network")
            if not facts.readonly_rootfs:
                raise ProducerUnavailableError(
                    f"the {NAME} producer ran with a writable root file system"
                )
            if outcome.timed_out:
                raise UnsupportedNodeError(
                    f"LibreOffice did not finish within {CONVERSION_TIMEOUT_S:g} s"
                )
            if outcome.exit_code != 0:
                raise UnsupportedNodeError(
                    f"LibreOffice exited with status {outcome.exit_code}: "
                    f"{outcome.stderr_tail.strip()[-300:]}"
                )
            return _read_output(output_dir)


def _read_output(directory: Path) -> dict[str, bytes]:
    found: dict[str, bytes] = {}
    for path in sorted(directory.iterdir()):
        if not stat.S_ISREG(path.lstat().st_mode):
            raise UnsupportedNodeError(f"LibreOffice left {path.name}, which is no regular file")
        try:
            data = read_regular_file(path, limit=MAX_DOCUMENT_BYTES)
        except FileReadError as exc:
            raise UnsupportedNodeError(f"cannot read what LibreOffice wrote: {exc}") from exc
        if data is not None:
            found[path.name] = data
    return found


# ---------------------------------------------------------------------------
# Building and pinning the image
# ---------------------------------------------------------------------------


def image_tag(description: ProducerDescription) -> str:
    """The tag the image is built under: ``<repository>:<LibreOffice version>``."""
    return f"{description.repository}:{description.libreoffice_version}"


#: Top-level paths of the producer directory that are not build inputs:
#: ``producer.yaml`` records the result of the build (its digest), so it cannot
#: also be an input of it, as ``adapter.yaml`` for an adapter; a README or tests,
#: should the directory get them, never go into the image either.
NOT_BUILD_INPUTS: Final = (DESCRIPTION_FILENAME, "README.md", "tests")


@dataclass(frozen=True)
class ProducerBuild:
    description: ProducerDescription
    """The description after the build, pinned to the image just built."""
    revision: str
    """The git tree object name of the build inputs."""
    inputs: tuple[str, ...]
    """The build inputs, as paths relative to the producer directory."""
    labels: Mapping[str, str]
    """The OCI labels the image was built with, and carries."""


def build_image(
    builder: ImageBuilder,
    runtime: ContainerRuntime,
    directory: Path | None = None,
    *,
    source_url: str | None = None,
) -> ProducerBuild:
    """Build the producer image reproducibly, check its LibreOffice, and pin ``producer.yaml``.

    The build takes the harness's one reproducible build path, the one every
    adapter takes (ADR 0026, :func:`build_reproducibly`): the build inputs
    without :data:`NOT_BUILD_INPUTS`, ``SOURCE_DATE_EPOCH=0``, no attestations,
    no build cache, every image pinned, and the labels ``licenses`` (from
    ``producer.yaml``), ``revision``, ``base.digest`` and, once the project has
    one, ``source`` (``source_url``). Building the unchanged directory again
    gives the same digest. The pin is the content digest the image store gave
    the image just built, never a tag. Before it is written, a container of the
    new image must report the LibreOffice version the description records.
    """
    directory = directory or default_directory()
    description = load_description(directory)
    tag = image_tag(description)
    try:
        built = build_reproducibly(
            directory,
            builder,
            tag=tag,
            excluded=NOT_BUILD_INPUTS,
            licenses=description.license,
            source_url=source_url,
        )
    except BuildInputError as exc:
        raise ProducerUnavailableError(
            f"the {NAME} producer image cannot be built reproducibly: {exc}"
        ) from exc
    except ImageBuildError as exc:
        raise ProducerUnavailableError(f"the {NAME} producer image is not pinned: {exc}") from exc
    except ValueError as exc:
        raise ProducerUnavailableError(f"the {NAME} producer image: {exc}") from exc
    image = built.image
    own = [
        reference
        for reference in image.repo_digests
        if reference.split("@", 1)[0] == description.repository
        and reference.split("@", 1)[-1] == image.image_id
    ]
    if len(own) != 1:
        raise ProducerUnavailableError(
            f"the image built as {tag} (id {image.image_id}) has no content digest of its own in "
            f"{description.repository}, so it cannot be pinned; the containerd image store "
            "assigns one to every local build"
        )
    candidate = description.model_copy(update={"image": own[0]})
    reported = LibreOfficeProducer(runtime, description=candidate).libreoffice_version()
    if not reported.startswith(f"LibreOffice {description.libreoffice_version} "):
        raise ProducerUnavailableError(
            f"the image reports {reported!r}, the description records LibreOffice "
            f"{description.libreoffice_version}"
        )
    _write_pin(directory, own[0])
    return ProducerBuild(
        description=load_description(directory),
        revision=built.revision,
        inputs=built.inputs,
        labels=built.labels,
    )


def _write_pin(directory: Path, reference: str) -> None:
    """Rewrite the value of the ``image:`` line, and nothing else."""
    path = directory / DESCRIPTION_FILENAME
    original = path.read_bytes()
    matches = list(_IMAGE_LINE.finditer(original))
    if len(matches) != 1:
        raise ProducerUnavailableError(f"{path} has {len(matches)} 'image:' lines, not one")
    match = matches[0]
    updated = original[: match.start("value")] + reference.encode() + original[match.end("value") :]
    write_bytes_atomic(path, updated)
    try:
        if load_description(directory).image != reference:
            raise ProducerUnavailableError(f"{path} does not pin {reference} after rewriting")
    except ProducerUnavailableError:
        write_bytes_atomic(path, original)
        raise
