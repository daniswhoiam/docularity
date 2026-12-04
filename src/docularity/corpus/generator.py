"""``docularity corpus generate``: seed -> trees -> documents -> manifest.

A corpus is fully determined by (seed, size, categories, producers, and the
versions recorded in provenance). Each tree depends only on
``(seed, category, index)``: its random stream is derived from exactly those
labels, so growing a corpus adds trees without changing existing ones. Every
producer renders every tree (decision D5), so a corpus of ``size`` trees holds
``size`` documents per producer.

Ids. A tree is ``<category>-<index:03d>`` and the document a producer renders
from it is ``<tree>-<producer>``, for example ``prose-007-python-docx`` and
``prose-007-libreoffice``. Each document has a ground-truth file of its own
(the manifest keeps paths unique), and the files of one tree are identical.
:func:`tree_id` recovers the tree from a manifest entry, which is how
documents are grouped by tree without any change to the manifest schema.

Layout of a generated corpus directory::

    corpus.json          the manifest
    docs/<id>.<format>   rendered documents
    gt/<id>.json         ground-truth trees, one per document

Nothing written contains a timestamp, an absolute path or any other
host-dependent value.
"""

from __future__ import annotations

import shutil
from collections.abc import Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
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
from docularity.corpus.producers import (
    REGISTERED_PRODUCERS,
    Producer,
    UnsupportedNodeError,
    get_producer,
)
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


class CorpusRefusedError(ValueError):
    """A producer could not render some trees faithfully, so no corpus was written.

    ``refused`` lists every document refused and why. Documents are never
    dropped: a corpus either holds every tree rendered by every producer, or
    it is not written.
    """

    def __init__(self, refused: Sequence[tuple[str, str]]) -> None:
        self.refused = tuple(refused)
        lines = "".join(f"\n  {doc_id}: {reason}" for doc_id, reason in self.refused)
        super().__init__(f"{len(self.refused)} document(s) refused, no corpus written:{lines}")


@dataclass(frozen=True, slots=True)
class PlannedDocument:
    """One tree of the corpus, which every producer renders."""

    category: str
    index: int

    @property
    def tree_id(self) -> str:
        return f"{self.category}-{self.index:03d}"

    def doc_id(self, producer: str) -> str:
        """The id of the document ``producer`` renders from this tree."""
        return document_id(self.category, self.index, producer)


def document_id(category: str, index: int, producer: str) -> str:
    return f"{category}-{index:03d}-{producer}"


def generated_index(entry: ManifestEntry) -> int | None:
    """The index the generator gave this entry's tree, if its id is one the generator
    assigns: ``<category>-<index:03d>-<producer>``, the producer its provenance names."""
    prefix = f"{entry.category}-"
    suffix = f"-{entry.provenance.producer}"
    if not entry.id.startswith(prefix) or not entry.id.endswith(suffix):
        return None
    digits = entry.id[len(prefix) : len(entry.id) - len(suffix)]
    if not digits.isascii() or not digits.isdigit():
        return None
    index = int(digits)
    generated = document_id(entry.category, index, entry.provenance.producer)
    return index if entry.id == generated else None


def tree_id(entry: ManifestEntry) -> str | None:
    """The tree a manifest entry's document was rendered from (``<category>-<index:03d>``),
    or None if its id is not one the generator assigns."""
    index = generated_index(entry)
    return None if index is None else f"{entry.category}-{index:03d}"


def select_producers(producers: Sequence[str] | None) -> tuple[str, ...]:
    """The requested producers in registry order (all of them for None)."""
    if producers is None:
        return tuple(REGISTERED_PRODUCERS)
    if isinstance(producers, str):
        raise TypeError("producers must be a sequence of names, not a single string")
    unknown = sorted(set(producers) - set(REGISTERED_PRODUCERS))
    if unknown:
        raise ValueError(f"unknown producers: {unknown}; registered: {list(REGISTERED_PRODUCERS)}")
    if len(set(producers)) != len(producers):
        raise ValueError(f"producers listed more than once: {list(producers)}")
    if not producers:
        raise ValueError("at least one producer is required")
    return tuple(name for name in REGISTERED_PRODUCERS if name in producers)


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


def corpus_plan(size: int, categories: Sequence[str] | None) -> tuple[PlannedDocument, ...]:
    """The trees of a corpus of ``size`` trees over ``categories`` (all for None), in the
    order its manifest lists them: by category in ``CATEGORY_ORDER``, then by index."""
    selected = select_categories(categories)
    order = {name: position for position, name in enumerate(CATEGORY_ORDER)}
    return tuple(
        sorted(plan_corpus(size, selected), key=lambda doc: (order[doc.category], doc.index))
    )


def manifest_order(
    plan: Sequence[PlannedDocument], producers: Sequence[str]
) -> Iterator[tuple[PlannedDocument, str]]:
    """The documents of a corpus in the order of its manifest: tree by tree, and within a
    tree the producers in the order given (registry order, from :func:`select_producers`)."""
    for planned in plan:
        for producer in producers:
            yield planned, producer


def corpus_document_ids(
    size: int, categories: Sequence[str] | None, producers: Sequence[str] | None
) -> tuple[str, ...]:
    """The ids of the documents the generator writes for ``size`` trees over ``categories``
    rendered by ``producers`` (all for None), in the order of its manifest.

    What ``docularity corpus generate`` writes for a seed with these choices; the seed
    decides the trees, not which they are or their order.
    """
    plan = corpus_plan(size, categories)
    return tuple(
        planned.doc_id(producer)
        for planned, producer in manifest_order(plan, select_producers(producers))
    )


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
    document: bytes,
) -> ManifestEntry:
    doc_id = planned.doc_id(renderer.name)
    doc_path = f"{DOCS_DIR}/{doc_id}.{renderer.format}"
    gt_path = f"{GT_DIR}/{doc_id}.json"
    write_bytes_atomic(out_dir / doc_path, document)
    write_text_atomic(out_dir / gt_path, pretty_json(tree))
    return ManifestEntry(
        id=doc_id,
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


def render_all(
    producer: Producer, trees: Sequence[DocTree]
) -> Iterator[bytes | UnsupportedNodeError]:
    """Each tree's document, in order, or why the producer refused the tree.

    Up to ``producer.parallelism`` trees are rendered at once; each rendering
    stands on its own, so the documents do not depend on it. Any other error
    (the producer cannot run at all) propagates.
    """

    def attempt(tree: DocTree) -> bytes | UnsupportedNodeError:
        try:
            return producer.render(tree)
        except UnsupportedNodeError as exc:
            return exc

    if producer.parallelism <= 1:
        yield from map(attempt, trees)
        return
    with ThreadPoolExecutor(max_workers=producer.parallelism) as pool:
        yield from pool.map(attempt, trees)


def generate_corpus(
    out_dir: Path,
    *,
    seed: int,
    size: int,
    categories: Sequence[str] | None = None,
    producers: Sequence[str] | None = None,
    force: bool = False,
) -> LoadedManifest:
    """Generate a corpus into ``out_dir`` and return its loaded manifest.

    ``size`` trees are built, and every one of ``producers`` (all registered
    producers by default) renders each of them; the manifest lists the
    documents tree by tree, the producers in registry order.

    Bad arguments (unknown or unimplemented categories, an unknown producer,
    an invalid size), invalid trees and a producer that cannot run fail before
    anything is written. A tree a producer cannot render faithfully does not
    stop the others: every refused document is collected, the partial output is
    removed, and :class:`CorpusRefusedError` names them all with the reason. A
    directory never holds documents without their manifest.
    """
    selected = select_categories(categories)
    chosen = select_producers(producers)
    plan = corpus_plan(size, selected)
    for category in selected:
        get_builder(category)
    renderers = [get_producer(name) for name in chosen]
    provenances = {
        renderer.name: Provenance(
            producer=renderer.name,
            producer_version=renderer.version(),
            generator_version=GENERATOR_VERSION,
            seed=seed,
            policy_version=POLICY_VERSION,
        )
        for renderer in renderers
    }
    built = [(planned, *build_tree(seed, planned.category, planned.index)) for planned in plan]
    trees = [tree for _, tree, _ in built]

    _prepare_output(out_dir, force=force)
    manifest_path = out_dir / MANIFEST_FILENAME
    try:
        entries: dict[tuple[str, str], ManifestEntry] = {}
        refused: list[tuple[str, str]] = []
        for renderer in renderers:
            documents = render_all(renderer, trees)
            for (planned, tree, tags), document in zip(built, documents, strict=True):
                if isinstance(document, UnsupportedNodeError):
                    refused.append((planned.doc_id(renderer.name), str(document)))
                    continue
                entries[planned.tree_id, renderer.name] = _write_document(
                    out_dir, planned, tree, tags, renderer, provenances[renderer.name], document
                )
        if refused:
            raise CorpusRefusedError(sorted(refused))
        ordered = tuple(
            entries[planned.tree_id, name] for planned, name in manifest_order(plan, chosen)
        )
        write_manifest(manifest_path, Manifest(schema_version="1", documents=ordered))
    except BaseException:
        _remove_generated(out_dir)
        raise
    return load_manifest(manifest_path)
