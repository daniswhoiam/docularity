"""``docularity adapter build``: build an adapter image and pin it by digest.

The digest that ends up in ``adapter.yaml`` is the content digest the image
store assigned to the image that was just built. It is never invented and never
replaced by a tag: an image that has no content digest cannot be pinned, and
the build says so instead of writing something that only looks pinned.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from docularity.adapters.contract import AdapterError, AdapterSpec, image_digest, load_adapter
from docularity.adapters.registry import pin_image
from docularity.adapters.runtime import ContainerRuntimeError, ImageInfo

_TAG = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$")


class ImageBuilder(Protocol):
    """What building needs from a runtime (``DockerRuntime`` provides it)."""

    def build_image(self, context_dir: Path, tag: str) -> None: ...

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


def build_tag(spec: AdapterSpec) -> str:
    """The tag an adapter image is built under: ``<repository>:<engine_version>``."""
    if not _TAG.match(spec.engine_version):
        raise AdapterError(
            f"engine_version {spec.engine_version!r} of adapter {spec.name!r} cannot be used as "
            "an image tag (allowed: letters, digits, '_', '.', '-'; at most 128 characters)"
        )
    return f"{spec.image_repository}:{spec.engine_version}"


def build_adapter(adapter_dir: Path, runtime: ImageBuilder) -> BuildResult:
    """Build ``adapter_dir``'s image, find its content digest and pin ``adapter.yaml`` to it."""
    spec = load_adapter(adapter_dir)
    tag = build_tag(spec)
    try:
        runtime.build_image(adapter_dir, tag)
        image = runtime.inspect_image(tag)
    except ContainerRuntimeError as exc:
        raise AdapterError(f"building adapter {spec.name!r} failed: {exc}") from exc
    if image is None:
        raise AdapterError(f"the build of {tag} succeeded but the image store does not list it")

    reference = choose_digest_reference(spec, image)
    if reference == spec.image:
        return BuildResult(spec=spec, image=image, reference=reference, changed=False)
    pinned = pin_image(adapter_dir, reference)
    return BuildResult(spec=pinned, image=image, reference=reference, changed=True)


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
