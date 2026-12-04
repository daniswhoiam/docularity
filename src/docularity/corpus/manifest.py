"""Corpus manifest (``corpus.json``): one pinned entry per document (SPEC 3.2).

Paths inside a manifest are POSIX-style and relative to the directory that
holds the manifest file. The manifest's own SHA-256 is what a run spec pins.
"""

from __future__ import annotations

from pathlib import Path, PurePosixPath
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    field_validator,
    model_validator,
)

from docularity.canonical import pretty_json, sha256_file, write_text_atomic

Sha256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
DocId = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9-]*$", max_length=64)]

MANIFEST_FILENAME = "corpus.json"


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Provenance(_Model):
    """Where a document and its ground truth came from (SPEC principle 3)."""

    producer: Annotated[str, Field(min_length=1)]
    producer_version: Annotated[str, Field(min_length=1)]
    generator_version: Annotated[str, Field(min_length=1)]
    seed: StrictInt
    policy_version: Annotated[str, Field(min_length=1)]


class ManifestEntry(_Model):
    id: DocId
    path: Annotated[str, Field(min_length=1)]
    sha256: Sha256
    format: Annotated[str, Field(pattern=r"^[a-z0-9]+$")]
    license: Annotated[str, Field(min_length=1)]
    category: Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9-]*$")]
    tags: tuple[str, ...]
    gt_path: Annotated[str, Field(min_length=1)]
    gt_sha256: Sha256
    provenance: Provenance

    @field_validator("path", "gt_path")
    @classmethod
    def _relative_posix_path(cls, value: str) -> str:
        path = PurePosixPath(value)
        if path.is_absolute() or ".." in path.parts or "\\" in value:
            raise ValueError(
                "manifest paths must be relative POSIX paths inside the corpus directory"
            )
        return value


class Manifest(_Model):
    schema_version: Literal["1"]
    documents: Annotated[tuple[ManifestEntry, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def _ids_and_paths_are_unique(self) -> Manifest:
        for label, values in (
            ("id", [entry.id for entry in self.documents]),
            ("path", [entry.path for entry in self.documents]),
            ("gt_path", [entry.gt_path for entry in self.documents]),
        ):
            if len(set(values)) != len(values):
                raise ValueError(f"manifest has duplicate document {label} values")
        return self

    def by_id(self) -> dict[str, ManifestEntry]:
        return {entry.id: entry for entry in self.documents}


class LoadedManifest(BaseModel):
    """A manifest together with where it was read from and its pinned hash."""

    model_config = ConfigDict(frozen=True)

    manifest: Manifest
    path: Path
    sha256: str

    @property
    def root(self) -> Path:
        return self.path.parent

    def doc_path(self, entry: ManifestEntry) -> Path:
        return self.root / PurePosixPath(entry.path)

    def gt_path(self, entry: ManifestEntry) -> Path:
        return self.root / PurePosixPath(entry.gt_path)


def load_manifest(path: Path) -> LoadedManifest:
    """Read and validate a manifest file. Raises ``ValueError`` if it is invalid."""
    manifest = Manifest.model_validate_json(path.read_bytes())
    return LoadedManifest(manifest=manifest, path=path.resolve(), sha256=sha256_file(path))


def write_manifest(path: Path, manifest: Manifest) -> str:
    """Write ``manifest`` deterministically and return the file's SHA-256."""
    write_text_atomic(path, pretty_json(manifest))
    return sha256_file(path)
