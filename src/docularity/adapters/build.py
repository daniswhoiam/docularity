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
from typing import Final, cast

from docularity.adapters.contract import (
    ADAPTER_FILENAME,
    AdapterError,
    AdapterSpec,
    image_digest,
    load_adapter,
)
from docularity.adapters.registry import pin_image
from docularity.adapters.reproducible import (
    REVISION_LABEL,
    BuildInputError,
    ImageBuilder,
    ImageBuildError,
    build_reproducibly,
    check_source_url,
    stage_build_inputs,
)
from docularity.adapters.runtime import ImageInfo

_TAG = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$")

#: Top-level paths of an adapter directory that are not build inputs:
#: ``adapter.yaml`` records the result of the build (its digest), so it cannot
#: also be an input of it; ``README.md`` and ``tests/`` are documentation and
#: host-side tests. Changing them does not change the image.
NOT_BUILD_INPUTS: Final = (ADAPTER_FILENAME, "README.md", "tests")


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
    try:
        built = build_reproducibly(
            adapter_dir,
            runtime,
            tag=tag,
            excluded=NOT_BUILD_INPUTS,
            licenses=spec.license,
            source_url=source_url,
        )
    except BuildInputError as exc:
        raise AdapterError(f"adapter {spec.name!r} cannot be built reproducibly: {exc}") from exc
    except ImageBuildError as exc:
        raise AdapterError(f"adapter {spec.name!r} is not pinned: {exc}") from exc
    except ValueError as exc:
        raise AdapterError(f"adapter {spec.name!r}: {exc}") from exc

    reference = choose_digest_reference(spec, built.image)
    pinned = spec if reference == spec.image else pin_image(adapter_dir, reference)
    return BuildResult(
        spec=pinned,
        image=built.image,
        reference=reference,
        changed=reference != spec.image,
        revision=built.revision,
        inputs=built.inputs,
        labels=built.labels,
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


# --------------------------------------------------------------------------
# Is the pinned image the adapter as it is now? (question Q104)
# --------------------------------------------------------------------------


def build_inputs_revision(adapter_dir: Path) -> str:
    """The ``revision`` label an image built from ``adapter_dir`` as it is now would carry.

    The git tree object name of the adapter's build inputs (ADR 0026, section 4),
    computed exactly as a build computes it, from a staged copy, without
    building anything. Raises :class:`BuildInputError` for inputs that cannot be
    staged (a symbolic link, no input at all).
    """
    with tempfile.TemporaryDirectory(prefix="docularity-revision-") as scratch:
        staged = stage_build_inputs(
            adapter_dir, Path(scratch) / "context", excluded=NOT_BUILD_INPUTS
        )
    return staged.revision


def stale_pin_problem(
    name: str, adapter_dir: Path, image: ImageInfo, *, advise_rebuild: bool = True
) -> str | None:
    """Why the pinned ``image`` was not built from the adapter's files as they are now, or None.

    Question Q104, decided 2026-12-03 (option c): ``docularity run`` refuses to
    start, and ``docularity adapter test`` reports it, when the ``revision``
    label of the pinned image differs from the revision of the adapter's
    current build inputs, or when the image carries no such label. The pin in
    ``adapter.yaml`` then names an image built from other files (an entrypoint
    edited without a rebuild, say), or one that cannot be shown to come from
    them. The same pattern as a corpus manifest that differs from its pin, and
    as ``npm ci`` and Cargo's ``--locked``, which exit with an error instead of
    going on with a lock that no longer matches its source.

    ``docularity verify`` makes the same comparison for the image a run used
    (V11, question Q104 (d2), decided 2026-12-04) with ``advise_rebuild=False``:
    a rebuilt image would not be the one the run used, so the problem does not
    end with the command that rebuilds and pins it.
    """
    rebuild = (
        f"; rebuild and pin it with 'docularity adapter build {name}'" if advise_rebuild else ""
    )
    try:
        current = build_inputs_revision(adapter_dir)
    except BuildInputError as exc:
        return f"adapter {name!r}: the revision of its build inputs cannot be computed: {exc}"
    built_from = image.labels.get(REVISION_LABEL)
    if not built_from:
        return (
            f"adapter {name!r}: the pinned image carries no {REVISION_LABEL} label, so nothing "
            f"shows it was built from the adapter's files (their revision is {current})"
            f"{rebuild}"
        )
    if built_from != current:
        return (
            f"adapter {name!r}: the pinned image was built from build inputs at revision "
            f"{built_from}, but the adapter's files are now at revision {current}{rebuild}"
        )
    return None
