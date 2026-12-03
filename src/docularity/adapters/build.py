"""``docularity adapter build``: build an adapter image reproducibly and pin it by digest.

The digest that ends up in ``adapter.yaml`` is the content digest the image
store assigned to the image that was just built. It is never invented and never
replaced by a tag: an image that has no content digest cannot be pinned, and
the build says so instead of writing something that only looks pinned.

The build is reproducible (ADR 0026, :mod:`docularity.adapters.reproducible`):
the adapter's build inputs (its directory without :data:`NOT_BUILD_INPUTS`) are
staged into a fresh directory and built with ``SOURCE_DATE_EPOCH`` at the
constant :data:`~docularity.adapters.reproducible.BUILD_EPOCH`, without
attestations and without the build cache, and with the OCI labels ``licenses``
(from ``adapter.yaml``), ``revision`` (the git tree object name of the build
inputs), ``base.digest`` (the digest the final stage's ``FROM`` pins) and, once
the project has a public URL, ``source``. Everything that goes into the image
follows from the build inputs, so building an unchanged adapter again gives the
same digest and the pin stays, whatever else changed in the repository and
whether or not the inputs are committed yet.
"""

from __future__ import annotations

import re
import tempfile
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Protocol, cast

from docularity.adapters.contract import (
    ADAPTER_FILENAME,
    AdapterError,
    AdapterSpec,
    image_digest,
    load_adapter,
)
from docularity.adapters.registry import pin_image
from docularity.adapters.reproducible import (
    BUILD_EPOCH,
    BuildInputError,
    BuildSettings,
    check_source_url,
    dockerfile_base,
    image_labels,
    label_problems,
    stage_build_inputs,
)
from docularity.adapters.runtime import ContainerRuntimeError, ImageInfo

_TAG = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$")

#: The Dockerfile an adapter is built from, at the top of its directory (SPEC 3.3).
DOCKERFILE: Final = "Dockerfile"

#: Top-level paths of an adapter directory that are not build inputs:
#: ``adapter.yaml`` records the result of the build (its digest), so it cannot
#: also be an input of it; ``README.md`` and ``tests/`` are documentation and
#: host-side tests. Changing them does not change the image.
NOT_BUILD_INPUTS: Final = (ADAPTER_FILENAME, "README.md", "tests")


class ImageBuilder(Protocol):
    """What building needs from a runtime (``DockerRuntime`` provides it)."""

    def build_image(
        self, context_dir: Path, tag: str, settings: BuildSettings | None = None
    ) -> None: ...

    def inspect_image(self, reference: str) -> ImageInfo | None: ...


@dataclass(frozen=True)
class BuildResult:
    spec: AdapterSpec
    """The adapter as described after the build (re-read if the pin changed)."""
    image: ImageInfo
    reference: str
    """The ``repo@sha256:...`` reference the adapter is pinned to."""
    changed: bool
    """True if ``adapter.yaml`` was rewritten."""
    revision: str
    """The git tree object name of the build inputs."""
    inputs: tuple[str, ...]
    """The build inputs, as paths relative to the adapter directory."""
    labels: Mapping[str, str]
    """The OCI labels the image was built with."""


def build_tag(spec: AdapterSpec) -> str:
    """The tag an adapter image is built under: ``<repository>:<engine_version>``."""
    if not _TAG.match(spec.engine_version):
        raise AdapterError(
            f"engine_version {spec.engine_version!r} of adapter {spec.name!r} cannot be used as "
            "an image tag (allowed: letters, digits, '_', '.', '-'; at most 128 characters)"
        )
    return f"{spec.image_repository}:{spec.engine_version}"


def build_adapter(
    adapter_dir: Path, runtime: ImageBuilder, *, source_url: str | None = None
) -> BuildResult:
    """Build ``adapter_dir``'s image reproducibly and pin ``adapter.yaml`` to its digest.

    ``source_url`` is the project's public source URL, or None while there is
    none. Raises :class:`AdapterError` if the inputs cannot be built
    reproducibly, the build fails, or the image is not what was asked for; then
    ``adapter.yaml`` is left as it was.

    Every step is built again, never taken from the build cache: a cached layer
    keeps the file times of the build that made it (``COPY`` keeps a file's time,
    the cache key ignores it, and ``rewrite-timestamp`` only lowers times later
    than ``SOURCE_DATE_EPOCH``), so with the cache the digest would depend on what
    was built before (ADR 0026).
    """
    spec = load_adapter(adapter_dir)
    tag = build_tag(spec)
    with tempfile.TemporaryDirectory(prefix="docularity-build-") as scratch:
        try:
            context = stage_build_inputs(
                adapter_dir, Path(scratch) / "context", excluded=NOT_BUILD_INPUTS
            )
            if DOCKERFILE not in {item.path for item in context.files}:
                raise BuildInputError(f"there is no {DOCKERFILE} in {adapter_dir}")
            dockerfile = (context.directory / DOCKERFILE).read_text(encoding="utf-8")
            labels = image_labels(
                licenses=spec.license,
                revision=context.revision,
                base_digest=dockerfile_base(dockerfile),
                source=source_url,
            )
        except (BuildInputError, UnicodeDecodeError) as exc:
            raise AdapterError(
                f"adapter {spec.name!r} cannot be built reproducibly: {exc}"
            ) from exc
        except ValueError as exc:
            raise AdapterError(f"adapter {spec.name!r}: {exc}") from exc
        settings = BuildSettings(source_date_epoch=BUILD_EPOCH, labels=labels, no_cache=True)
        try:
            runtime.build_image(context.directory, tag, settings)
            image = runtime.inspect_image(tag)
        except ContainerRuntimeError as exc:
            raise AdapterError(f"building adapter {spec.name!r} failed: {exc}") from exc
    if image is None:
        raise AdapterError(f"the build of {tag} succeeded but the image store does not list it")
    problems = label_problems(labels, image.labels)
    if problems:
        raise AdapterError(
            f"the image built for adapter {spec.name!r} is not described as it was built, so it "
            f"is not pinned: {'; '.join(problems)}"
        )

    reference = choose_digest_reference(spec, image)
    pinned = spec if reference == spec.image else pin_image(adapter_dir, reference)
    return BuildResult(
        spec=pinned,
        image=image,
        reference=reference,
        changed=reference != spec.image,
        revision=context.revision,
        inputs=tuple(item.path for item in context.files),
        labels=labels,
    )


def project_source_url(checkout: Path) -> str | None:
    """The project's public source URL: ``[project.urls]`` "Source" in ``pyproject.toml``.

    None while the project declares none (there is no public repository yet). The
    label is matched after removing punctuation and white space and folding case,
    as PEP 753 normalizes project URL labels.
    """
    path = checkout / "pyproject.toml"
    try:
        document = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        raise AdapterError(f"cannot read {path}: {exc}") from exc
    project = _table(document.get("project"))
    urls = _table(project.get("urls")) if project is not None else None
    if urls is None:
        return None
    for label, value in urls.items():
        if re.sub(r"[\W_]", "", label).lower() == "source":
            if not isinstance(value, str):
                raise AdapterError(f"{path}: [project.urls] {label} is not a string")
            try:
                check_source_url(value)
            except ValueError as exc:
                raise AdapterError(f"{path}: [project.urls] {label}: {exc}") from exc
            return value
    return None


def _table(value: object) -> dict[str, object] | None:
    """A TOML table (whose keys are always strings), or None for anything else."""
    return cast("dict[str, object]", value) if isinstance(value, dict) else None


def choose_digest_reference(spec: AdapterSpec, image: ImageInfo) -> str:
    """The ``repo@sha256:...`` name of ``image`` in the adapter's own repository.

    With several candidates, the one whose digest is the image ID wins (that is
    the image itself rather than, say, a registry manifest of it); remaining
    ambiguity is an error rather than a guess.
    """
    candidates = sorted(
        entry
        for entry in image.repo_digests
        if entry.split("@", 1)[0] == spec.image_repository and image_digest(entry) is not None
    )
    if not candidates:
        raise AdapterError(
            f"the image built for adapter {spec.name!r} ({image.reference}, id {image.image_id}) "
            f"has no content digest in repository {spec.image_repository!r}, so it cannot be "
            "pinned. Docker's classic image store assigns no digest to images built locally. "
            "Either enable the containerd image store (Docker Desktop: Settings > General > "
            "'Use containerd for pulling and storing images'; Docker Engine: set "
            '"features": {"containerd-snapshotter": true} in daemon.json), or push the image '
            "to a registry and pull it back by digest. A tag is never used as a pin."
        )
    if len(candidates) == 1:
        return candidates[0]
    own = [entry for entry in candidates if image_digest(entry) == image.image_id]
    if len(own) == 1:
        return own[0]
    raise AdapterError(
        f"the image built for adapter {spec.name!r} has several digests in repository "
        f"{spec.image_repository!r} and none is its image id: {', '.join(candidates)}"
    )
