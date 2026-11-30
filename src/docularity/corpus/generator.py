"""``docularity corpus generate``: seed -> trees -> documents -> manifest.

A corpus is fully determined by (seed, size, categories, producer, and the
versions recorded in provenance). Each document depends only on
``(seed, category, index)``: its random stream is derived from exactly those
labels, so growing a corpus adds documents without changing existing ones.

Layout of a generated corpus directory::

    corpus.json          the manifest
    docs/<id>.<format>   rendered documents
    gt/<id>.json         ground-truth trees

Nothing written contains a timestamp, an absolute path or any other
host-dependent value.
"""

from __future__ import annotations

import shutil
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from docularity.canonical import pretty_json, sha256_file, write_bytes_atomic, write_text_atomic
from docularity.corpus.categories import CATEGORY_ORDER, get_builder
from docularity.corpus.manifest import (
    MANIFEST_FILENAME,
    LoadedManifest,
    Manifest,
    ManifestEntry,
    Provenance,
    load_manifest,
    write_manifest,
)
from docularity.corpus.producers import Producer, get_producer
from docularity.corpus.tree import DocTree
from docularity.rng import Rng
from docularity.versions import GENERATOR_VERSION, POLICY_VERSION

DOCS_DIR: Final = "docs"
GT_DIR: Final = "gt"
CORPUS_LICENSE: Final = "MIT"
RNG_DOMAIN: Final = "docularity-corpus"

#: The only entries ``force=True`` removes from an existing corpus directory.
GENERATED_ENTRIES: Final = (DOCS_DIR, GT_DIR, MANIFEST_FILENAME)


class CorpusDirectoryNotEmptyError(FileExistsError):
    """The output directory already has content and ``force`` was not given."""


@dataclass(frozen=True, slots=True)
class PlannedDocument:
    category: str
    index: int

    @property
    def doc_id(self) -> str:
        return f"{self.category}-{self.index:03d}"


def select_categories(categories: Sequence[str] | None) -> tuple[str, ...]:
    """The requested categories in ``CATEGORY_ORDER`` order (all of them for None)."""
    if categories is None:
        return CATEGORY_ORDER
    if isinstance(categories, str):
        raise TypeError("categories must be a sequence of names, not a single string")
    unknown = sorted(set(categories) - set(CATEGORY_ORDER))
    if unknown:
        raise ValueError(f"unknown corpus categories: {unknown}; known: {list(CATEGORY_ORDER)}")
    if len(set(categories)) != len(categories):
        raise ValueError(f"categories listed more than once: {list(categories)}")
    if not categories:
        raise ValueError("at least one category is required")
    return tuple(name for name in CATEGORY_ORDER if name in categories)


def plan_corpus(size: int, categories: Sequence[str]) -> tuple[PlannedDocument, ...]:
    """Distribute ``size`` documents round-robin over ``categories`` (in that order).

    Document ``i`` goes to ``categories[i % n]`` as that category's document
    number ``i // n``, so 200 documents over 8 categories give 25 each.
    """
    if size < 1:
        raise ValueError(f"size must be at least 1, got {size}")
    if not categories:
        raise ValueError("at least one category is required")
    count = len(categories)
    return tuple(PlannedDocument(categories[i % count], i // count) for i in range(size))


def document_rng(seed: int, category: str, index: int) -> Rng:
    """The random stream of one document: a function of its identity only."""
    return Rng.from_labels(RNG_DOMAIN, seed, category, index)


def build_tree(seed: int, category: str, index: int) -> tuple[DocTree, tuple[str, ...]]:
    """The ground-truth tree and tags of one document, validated by a JSON round trip."""
    built = get_builder(category)(document_rng(seed, category, index), index)
    reloaded = DocTree.model_validate(built.tree.model_dump(mode="json"))
    if reloaded != built.tree:
        raise RuntimeError(f"{category}-{index:03d}: tree changes in a JSON round trip")
    return reloaded, built.tags


def manifest_tags(tags: Sequence[str], producer: str) -> tuple[str, ...]:
    """The tags a manifest entry carries: those of the tree plus the producer's."""
    return tuple(sorted({*tags, f"producer:{producer}"}))


def _remove_generated(out_dir: Path) -> None:
    """Remove exactly the entries the generator writes, and nothing else."""
    for name in GENERATED_ENTRIES:
        target = out_dir / name
        if target.is_symlink() or target.is_file():
            target.unlink()
        elif target.is_dir():
            shutil.rmtree(target)


def _prepare_output(out_dir: Path, *, force: bool) -> None:
    if out_dir.exists() and not out_dir.is_dir():
        raise NotADirectoryError(f"{out_dir} exists and is not a directory")
    if out_dir.is_dir() and any(out_dir.iterdir()):
        if not force:
            raise CorpusDirectoryNotEmptyError(
                f"{out_dir} is not empty; pass force=True (--force) to replace a generated corpus"
            )
        _remove_generated(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)


def _write_document(
    out_dir: Path,
    planned: PlannedDocument,
    tree: DocTree,
    tags: tuple[str, ...],
    renderer: Producer,
    provenance: Provenance,
) -> ManifestEntry:
    doc_path = f"{DOCS_DIR}/{planned.doc_id}.{renderer.format}"
    gt_path = f"{GT_DIR}/{planned.doc_id}.json"
    write_bytes_atomic(out_dir / doc_path, renderer.render(tree))
    write_text_atomic(out_dir / gt_path, pretty_json(tree))
    return ManifestEntry(
        id=planned.doc_id,
        path=doc_path,
        sha256=sha256_file(out_dir / doc_path),
        format=renderer.format,
        license=CORPUS_LICENSE,
        category=planned.category,
        tags=manifest_tags(tags, renderer.name),
        gt_path=gt_path,
        gt_sha256=sha256_file(out_dir / gt_path),
        provenance=provenance,
    )


def generate_corpus(
    out_dir: Path,
    *,
    seed: int,
    size: int,
    categories: Sequence[str] | None = None,
    producer: str = "python-docx",
    force: bool = False,
) -> LoadedManifest:
    """Generate a corpus into ``out_dir`` and return its loaded manifest.

    Bad arguments (unknown or unimplemented categories, an unknown producer,
    an invalid size) and invalid trees fail before anything is written. If
    rendering fails midway, the partial output is removed again, so a
    directory never holds documents without their manifest.
    """
    selected = select_categories(categories)
    order = {name: position for position, name in enumerate(CATEGORY_ORDER)}
    plan = sorted(plan_corpus(size, selected), key=lambda doc: (order[doc.category], doc.index))
    for category in selected:
        get_builder(category)
    renderer = get_producer(producer)
    provenance = Provenance(
        producer=renderer.name,
        producer_version=renderer.version(),
        generator_version=GENERATOR_VERSION,
        seed=seed,
        policy_version=POLICY_VERSION,
    )
    built = [(planned, *build_tree(seed, planned.category, planned.index)) for planned in plan]

    _prepare_output(out_dir, force=force)
    manifest_path = out_dir / MANIFEST_FILENAME
    try:
        entries = [
            _write_document(out_dir, planned, tree, tags, renderer, provenance)
            for planned, tree, tags in built
        ]
        write_manifest(manifest_path, Manifest(schema_version="1", documents=tuple(entries)))
    except BaseException:
        _remove_generated(out_dir)
        raise
    return load_manifest(manifest_path)
