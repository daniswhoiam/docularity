"""``docularity corpus validate``: prove a corpus is what its manifest says.

Every problem is collected; validation never stops at the first one, so a
single run shows everything that is wrong. Each problem carries a stable
kebab-case code that tests, tooling and ``verify`` can match on:

========================  ========  ==============================================
code                      severity  meaning
========================  ========  ==============================================
manifest-invalid          error     the manifest is missing, unreadable or invalid
doc-missing               error     a document file does not exist
doc-unreadable            error     a document is no regular file, unreadable or huge
doc-hash-mismatch         error     a document's SHA-256 differs from the manifest
gt-missing                error     a ground-truth file does not exist
gt-unreadable             error     ground truth is no regular file, unreadable or huge
gt-hash-mismatch          error     a ground-truth SHA-256 differs from the manifest
gt-schema-invalid         error     ground truth fails the published JSON Schema
gt-invalid                error     ground truth fails the tree model's rules
producer-not-registered   error     provenance names a producer off the allowlist
policy-version-mismatch   error     provenance names another policy version
format-mismatch           error     format, producer format and extension disagree
rerender-mismatch         error     rendering the ground truth does not give the doc
rerender-skipped          warning   installed producer version differs; not re-rendered
rerender-unavailable      error     the producer cannot run here; not re-rendered
producer-image-mismatch   error     the producer's container image is not the pinned one
regenerate-mismatch       error     the generator does not write this ground truth
regenerate-skipped        warning   installed generator version differs; not regenerated
corpus-seeds              error     the entries name more than one seed
corpus-trees              error     trees missing or extra for the corpus the entries make
corpus-producers          error     a tree lacks a document of a producer the manifest lists
corpus-order              error     the entries are not in the generator's order
========================  ========  ==============================================

The six before the last four are the provenance of a document (SPEC principle
3). Re-rendering shows that the document comes from its ground truth; a
producer that runs in a container (LibreOffice) re-renders through its pinned
image, on the runtime given, and only from exactly that image. Regenerating
shows that the ground truth comes from the registered generator and nowhere
else: the generator is run again for the document's seed, category and index,
and must write the same tree, byte for byte, and the same tags.

The last four are the provenance of the corpus as a whole (question Q122,
decided (a)), judged with regenerating: the manifest must be exactly what the
generator writes for one seed, one size and its producers
(:func:`generated_corpus_problems`). Without them, a manifest put together tree
by tree from several seeds passed, every entry genuine, and the same entries in
another order gave other bootstrap intervals (WP10 audit, findings 1 and 8).
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import cache
from pathlib import Path, PurePosixPath
from typing import Any, Literal

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError as SchemaError
from pydantic import ValidationError

from docularity.adapters.runtime import ContainerRuntime
from docularity.canonical import pretty_json, sha256_bytes
from docularity.corpus.categories import CATEGORY_ORDER
from docularity.corpus.generator import (
    build_tree,
    corpus_document_ids,
    corpus_plan,
    generated_index,
    manifest_tags,
    select_categories,
    select_producers,
)
from docularity.corpus.manifest import Manifest, ManifestEntry
from docularity.corpus.producers import (
    REGISTERED_PRODUCERS,
    Producer,
    ProducerImageMismatchError,
    ProducerUnavailableError,
    UnsupportedNodeError,
    get_producer,
)
from docularity.corpus.tree import DocTree
from docularity.jsonl import FileReadError, read_regular_file
from docularity.schemas import schema_for
from docularity.versions import GENERATOR_VERSION, POLICY_VERSION

type Severity = Literal["error", "warning"]

#: How many individual schema errors one problem message lists.
_MAX_SCHEMA_ERRORS = 5

#: A ground-truth file beyond this size is not rendered again. Rendering costs
#: far more than reading, the largest tree the generator writes is a fraction
#: of a megabyte, and a document can be pinned to a tree of any size by whoever
#: rewrites the manifest.
MAX_RENDERED_GT_BYTES = 16 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class CorpusProblem:
    doc_id: str | None
    code: str
    severity: Severity
    message: str


@cache
def _validator(schema_name: str) -> Draft202012Validator:
    return Draft202012Validator(schema_for(schema_name))


def _schema_errors(schema_name: str, document: Any) -> list[str]:
    """JSON Schema errors as ``/json/pointer: message``, in a stable order."""
    # The jsonschema stubs type a deprecated overload of iter_errors with an
    # unannotated parameter, which strict mode reports as partially unknown.
    found: list[SchemaError] = list(
        _validator(schema_name).iter_errors(document)  # pyright: ignore[reportUnknownMemberType]
    )
    return sorted(f"/{'/'.join(map(str, error.absolute_path))}: {error.message}" for error in found)


def _summary(errors: list[str]) -> str:
    details = "; ".join(errors[:_MAX_SCHEMA_ERRORS])
    if len(errors) > _MAX_SCHEMA_ERRORS:
        details += f" (and {len(errors) - _MAX_SCHEMA_ERRORS} more)"
    return details


def _error(doc_id: str | None, code: str, message: str) -> CorpusProblem:
    return CorpusProblem(doc_id=doc_id, code=code, severity="error", message=message)


def _check_file(
    root: Path, entry: ManifestEntry, *, kind: Literal["doc", "gt"]
) -> tuple[list[CorpusProblem], bytes | None]:
    """Existence and hash of one file. Returns the bytes when the file exists."""
    relative, expected = (
        (entry.path, entry.sha256) if kind == "doc" else (entry.gt_path, entry.gt_sha256)
    )
    path = root / PurePosixPath(relative)
    try:
        data = read_regular_file(path)
    except FileReadError as exc:
        reason = str(exc).removeprefix(f"{path} ")
        return [_error(entry.id, f"{kind}-unreadable", f"{relative} {reason}")], None
    if data is None:
        return [_error(entry.id, f"{kind}-missing", f"{relative} does not exist")], None
    actual = sha256_bytes(data)
    if actual != expected:
        message = f"{relative} has SHA-256 {actual}, the manifest says {expected}"
        return [_error(entry.id, f"{kind}-hash-mismatch", message)], data
    return [], data


def _check_ground_truth(
    entry: ManifestEntry, data: bytes
) -> tuple[list[CorpusProblem], DocTree | None]:
    """Schema and model validation. Returns the tree when the model accepts it."""
    try:
        document: Any = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        message = f"{entry.gt_path} is not valid UTF-8 JSON: {exc}"
        return [_error(entry.id, "gt-schema-invalid", message)], None
    except RecursionError:
        message = f"{entry.gt_path} is nested too deeply to be parsed"
        return [_error(entry.id, "gt-schema-invalid", message)], None
    except ValueError:
        # Not a syntax error: a number the parser refuses to convert, such as
        # an integer of thousands of digits.
        message = f"{entry.gt_path} holds a number that cannot be read"
        return [_error(entry.id, "gt-schema-invalid", message)], None

    problems: list[CorpusProblem] = []
    try:
        errors = _schema_errors("doctree.v1.json", document)
    except RecursionError:
        # The schema validator recurses once per nesting level and gives up
        # long before the tree model does. A tree that cannot be checked is
        # reported, never passed and never allowed to abort the whole run.
        message = f"{entry.gt_path} is nested too deeply to be checked against the JSON Schema"
        return [_error(entry.id, "gt-schema-invalid", message)], None
    if errors:
        message = f"{entry.gt_path} fails the JSON Schema: {_summary(errors)}"
        problems.append(_error(entry.id, "gt-schema-invalid", message))
    try:
        tree = DocTree.model_validate(document)
    except ValidationError as exc:
        first = exc.errors()[0]["msg"]
        message = (
            f"{entry.gt_path} is not a valid document tree ({exc.error_count()} error(s)): {first}"
        )
        problems.append(_error(entry.id, "gt-invalid", message))
        return problems, None
    return problems, tree


def _check_format(entry: ManifestEntry, producer: Producer) -> list[CorpusProblem]:
    extension = PurePosixPath(entry.path).suffix.removeprefix(".")
    disagreements: list[str] = []
    if entry.format != producer.format:
        disagreements.append(f"producer {producer.name!r} writes {producer.format!r}")
    if extension != entry.format:
        disagreements.append(f"the file extension is {extension!r}")
    if not disagreements:
        return []
    message = f"format is {entry.format!r}, but " + " and ".join(disagreements)
    return [_error(entry.id, "format-mismatch", message)]


def _unavailable(entry: ManifestEntry, producer: Producer, exc: Exception) -> CorpusProblem:
    if isinstance(exc, ProducerImageMismatchError):
        message = f"{producer.name} did not re-render the document: {exc}"
        return _error(entry.id, "producer-image-mismatch", message)
    message = f"{producer.name} cannot run here, so the document was not re-rendered: {exc}"
    return _error(entry.id, "rerender-unavailable", message)


def _check_version(entry: ManifestEntry, producer: Producer) -> CorpusProblem | None:
    """Whether the installed producer is the one that made the document; None if it is."""
    try:
        installed = producer.version()
    except ProducerUnavailableError as exc:
        return _unavailable(entry, producer, exc)
    if entry.provenance.producer_version != installed:
        message = (
            f"made with {producer.name} {entry.provenance.producer_version}, "
            f"installed is {installed}; the document was not re-rendered"
        )
        return CorpusProblem(entry.id, "rerender-skipped", "warning", message)
    return None


def _render(producer: Producer, tree: DocTree) -> bytes | Exception:
    try:
        return producer.render(tree)
    except Exception as exc:
        return exc


def _rendered(producer: Producer, trees: Sequence[DocTree]) -> list[bytes | Exception]:
    """Each tree rendered again, or what stopped it; up to ``parallelism`` at once."""
    if producer.parallelism <= 1 or len(trees) <= 1:
        return [_render(producer, tree) for tree in trees]
    with ThreadPoolExecutor(max_workers=producer.parallelism) as pool:
        return list(pool.map(_render, [producer] * len(trees), trees))


def _compare_rendering(
    entry: ManifestEntry, producer: Producer, rendering: bytes | Exception
) -> list[CorpusProblem]:
    if isinstance(rendering, ProducerUnavailableError):
        return [_unavailable(entry, producer, rendering)]
    if isinstance(rendering, UnsupportedNodeError):
        message = (
            f"{producer.name} cannot render the ground truth, so it cannot be its source: "
            f"{rendering}"
        )
        return [_error(entry.id, "rerender-mismatch", message)]
    if isinstance(rendering, Exception):
        # Whatever a producer does with a tree it never wrote: validation
        # reports the document and goes on. The message is left out, because it
        # may quote the tree.
        message = (
            f"{producer.name} fails on the ground truth ({type(rendering).__name__}), so it "
            "cannot be its source"
        )
        return [_error(entry.id, "rerender-mismatch", message)]
    rendered = sha256_bytes(rendering)
    if rendered != entry.sha256:
        message = (
            f"rendering {entry.gt_path} gives SHA-256 {rendered}, the manifest says "
            f"{entry.sha256}: the document does not come from its ground truth"
        )
        return [_error(entry.id, "rerender-mismatch", message)]
    return []


def _check_regenerate(entry: ManifestEntry, data: bytes) -> list[CorpusProblem]:
    """The ground truth must be exactly what the generator writes for this document."""
    provenance = entry.provenance
    if provenance.generator_version != GENERATOR_VERSION:
        message = (
            f"made by generator {provenance.generator_version}, installed is "
            f"{GENERATOR_VERSION}; the ground truth was not regenerated"
        )
        return [CorpusProblem(entry.id, "regenerate-skipped", "warning", message)]
    index = generated_index(entry)
    if index is None:
        message = (
            f"{entry.id!r} is not an id the generator assigns to a document of category "
            f"{entry.category!r}, so the generator cannot have written its ground truth"
        )
        return [_error(entry.id, "regenerate-mismatch", message)]
    try:
        tree, tags = build_tree(provenance.seed, entry.category, index)
    except (ValueError, NotImplementedError) as exc:
        message = f"the generator cannot build this document: {exc}"
        return [_error(entry.id, "regenerate-mismatch", message)]
    except Exception as exc:
        # A seed or an index nobody generated with may take a builder anywhere.
        message = f"the generator cannot build this document ({type(exc).__name__})"
        return [_error(entry.id, "regenerate-mismatch", message)]
    problems: list[CorpusProblem] = []
    regenerated = sha256_bytes(pretty_json(tree).encode("utf-8"))
    if regenerated != sha256_bytes(data):
        message = (
            f"for seed {provenance.seed} the generator writes a ground truth with SHA-256 "
            f"{regenerated}, {entry.gt_path} is another: it did not come from the generator, "
            "or it was changed afterwards"
        )
        problems.append(_error(entry.id, "regenerate-mismatch", message))
    if entry.tags != manifest_tags(tags, provenance.producer):
        message = "the tags in the manifest are not the ones the generator derives from the tree"
        problems.append(_error(entry.id, "regenerate-mismatch", message))
    return problems


@dataclass(frozen=True, slots=True)
class _Pending:
    """A document to render again, once every entry has been looked at."""

    entry: ManifestEntry
    producer: Producer
    tree: DocTree


def _check_entry(
    root: Path,
    entry: ManifestEntry,
    pending: list[_Pending],
    producers: Mapping[str, Producer],
    *,
    rerender: bool,
    regenerate: bool,
) -> list[CorpusProblem]:
    doc_problems, _ = _check_file(root, entry, kind="doc")
    gt_problems, gt_data = _check_file(root, entry, kind="gt")
    problems = doc_problems + gt_problems
    tree = None
    if gt_data is not None:
        tree_problems, tree = _check_ground_truth(entry, gt_data)
        problems += tree_problems
        if regenerate:
            problems += _check_regenerate(entry, gt_data)

    provenance = entry.provenance
    producer = producers.get(provenance.producer)
    if producer is None:
        known = ", ".join(sorted(REGISTERED_PRODUCERS))
        message = f"producer {provenance.producer!r} is not registered (registered: {known})"
        problems.append(_error(entry.id, "producer-not-registered", message))
    if provenance.policy_version != POLICY_VERSION:
        message = (
            f"generated under policy {provenance.policy_version}, "
            f"this harness implements {POLICY_VERSION}"
        )
        problems.append(_error(entry.id, "policy-version-mismatch", message))
    if producer is not None:
        problems += _check_format(entry, producer)
        if rerender and tree is not None and gt_data is not None:
            if len(gt_data) > MAX_RENDERED_GT_BYTES:
                message = (
                    f"{entry.gt_path} is larger than {MAX_RENDERED_GT_BYTES} bytes and was not "
                    "rendered: no document of this corpus comes from a tree that large"
                )
                problems.append(_error(entry.id, "rerender-mismatch", message))
            else:
                skipped = _check_version(entry, producer)
                if skipped is None:
                    pending.append(_Pending(entry, producer, tree))
                else:
                    problems.append(skipped)
    return problems


def _load_manifest(path: Path) -> Manifest | CorpusProblem:
    """The manifest, if it parses and passes both its JSON Schema and its model.

    The schema check matters on its own: the model would coerce, for
    example, a seed written as a string, which the published contract forbids.
    """
    try:
        data = read_regular_file(path)
        if data is None:
            return _error(None, "manifest-invalid", f"{path.name} does not exist")
        document: Any = json.loads(data.decode("utf-8"))
        errors = _schema_errors("manifest.v1.json", document)
    except FileReadError as exc:
        reason = str(exc).removeprefix(f"{path} ")
        return _error(None, "manifest-invalid", f"{path.name} {reason}")
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        return _error(None, "manifest-invalid", f"{path.name} cannot be read as JSON: {exc}")
    except ValueError:
        message = f"{path.name} holds a number that cannot be read"
        return _error(None, "manifest-invalid", message)
    except RecursionError:
        return _error(None, "manifest-invalid", f"{path.name} is nested too deeply to be checked")
    if errors:
        message = f"{path.name} fails the JSON Schema: {_summary(errors)}"
        return _error(None, "manifest-invalid", message)
    try:
        return Manifest.model_validate(document)
    except ValidationError as exc:
        return _error(None, "manifest-invalid", f"{path.name} is not a valid manifest: {exc}")


#: How many items a problem about the corpus as a whole lists before it says how many more.
_LISTED = 5

#: How many entries of one seed the seed problem names.
_LISTED_PER_SEED = 3

#: A seed is shown in full up to this many bits (40 decimal digits); a longer one by its size.
_SHOWN_SEED_BITS = 132


def _listed(items: Sequence[str], limit: int = _LISTED) -> str:
    """``items`` joined, the first ``limit`` of them, with how many more there are."""
    shown = ", ".join(items[:limit])
    return shown if len(items) <= limit else f"{shown}, and {len(items) - limit} more"


def _seed(seed: int) -> str:
    """A seed as a problem names it: in full, unless it is longer than any seed anyone uses."""
    if seed.bit_length() > _SHOWN_SEED_BITS:
        return f"of {seed.bit_length()} bits"
    return str(seed)


def _tree_name(category: str, index: int) -> str:
    return f"{category}-{index:03d}"


def _plan_text(size: int, categories: Sequence[str]) -> str:
    """What the generator writes for ``size`` trees over ``categories``, category by category."""
    counts = dict.fromkeys(categories, 0)
    for planned in corpus_plan(size, categories):
        counts[planned.category] += 1
    return ", ".join(
        f"{_tree_name(category, 0)} to {_tree_name(category, count - 1)}"
        if count > 1
        else _tree_name(category, 0)
        for category, count in counts.items()
        if count
    )


def generated_corpus_problems(manifest: Manifest) -> list[CorpusProblem]:
    """Whether ``manifest`` is exactly what the generator writes for one seed, one size
    and its producers (question Q122, decided (a)); the problems if it is not.

    The choices are the manifest's own, as ``docularity corpus generate`` takes them:
    the seed its entries name; the size, which is how many trees they hold; the
    categories and the producers they name. For those the generator writes the trees
    :func:`~docularity.corpus.generator.corpus_plan` gives, every tree rendered by every
    producer, in the order of :func:`~docularity.corpus.generator.corpus_document_ids`.
    Four problems, each about the corpus and none about one document:

    - ``corpus-seeds``: the entries name more than one seed;
    - ``corpus-trees``: a tree of the plan is missing, a tree outside it is there, or
      an entry is no document the generator writes at all (its id is not one the
      generator assigns, or its category or producer is not registered);
    - ``corpus-producers``: a tree lacks the document of a producer the manifest lists;
    - ``corpus-order``: the documents are those of the plan but in another order; the
      first entry out of place is named.

    A manifest made by another generator version is not judged: the plan and the order
    are this generator's, and ``regenerate-skipped`` already says that the ground truth
    was not regenerated. Messages name ids, which the manifest model limits to 64 of a
    few characters, registered categories and producers, and seeds, a long one by its
    size; lists stop after a few items and say how many more there are.
    """
    documents = manifest.documents
    if any(entry.provenance.generator_version != GENERATOR_VERSION for entry in documents):
        return []
    problems: list[CorpusProblem] = []

    by_seed: dict[int, list[str]] = {}
    for entry in documents:
        by_seed.setdefault(entry.provenance.seed, []).append(entry.id)
    if len(by_seed) > 1:
        seeds = [
            f"seed {_seed(seed)} ({len(ids)} "
            f"{'entry' if len(ids) == 1 else 'entries'}: {_listed(ids, _LISTED_PER_SEED)})"
            for seed, ids in by_seed.items()
        ]
        message = (
            f"the entries name {len(by_seed)} seeds, and the generator writes a corpus from "
            f"one: {_listed(seeds)}"
        )
        problems.append(_error(None, "corpus-seeds", message))

    trees: dict[tuple[str, int], set[str]] = {}
    foreign: list[str] = []
    for entry in documents:
        index = generated_index(entry)
        producer = entry.provenance.producer
        if (
            index is None
            or producer not in REGISTERED_PRODUCERS
            or entry.category not in CATEGORY_ORDER
        ):
            foreign.append(entry.id)
            continue
        trees.setdefault((entry.category, index), set()).add(producer)
    if not trees:
        message = f"no entry is a document the generator writes: {_listed(foreign)}"
        return [*problems, _error(None, "corpus-trees", message)]

    producers = select_producers(sorted({name for names in trees.values() for name in names}))
    categories = select_categories(sorted({category for category, _ in trees}))
    plan = corpus_plan(len(trees), categories)
    planned = {(item.category, item.index) for item in plan}
    order = {name: position for position, name in enumerate(CATEGORY_ORDER)}
    held = sorted(trees, key=lambda tree: (order[tree[0]], tree[1]))
    missing = [item.tree_id for item in plan if (item.category, item.index) not in trees]
    extra = [_tree_name(*tree) for tree in held if tree not in planned]
    if missing or extra or foreign:
        parts = [f"missing: {_listed(missing)}"] if missing else []
        parts += [f"extra: {_listed(extra)}"] if extra else []
        if foreign:
            parts.append(f"entries that are no document the generator writes: {_listed(foreign)}")
        message = (
            f"for {len(trees)} tree(s) of {', '.join(categories)} the generator writes "
            f"{_plan_text(len(trees), categories)}; {'; '.join(parts)}"
        )
        problems.append(_error(None, "corpus-trees", message))

    lacking: list[str] = []
    for tree in held:
        absent = [name for name in producers if name not in trees[tree]]
        if absent:
            lacking.append(f"{_tree_name(*tree)} (no {', '.join(absent)})")
    if lacking:
        message = (
            f"{len(lacking)} tree(s) without a document of every producer the manifest lists "
            f"({', '.join(producers)}): {_listed(lacking)}"
        )
        problems.append(_error(None, "corpus-producers", message))

    if not (missing or extra or foreign or lacking):
        # The entries are exactly the documents of the plan; only their order can differ.
        expected = corpus_document_ids(len(trees), categories, producers)
        for position, (found, wanted) in enumerate(
            zip((entry.id for entry in documents), expected, strict=True), start=1
        ):
            if found != wanted:
                message = (
                    "the entries are not in the generator's order (tree by tree, by category "
                    f"and index, each tree's producers in registry order): entry {position} is "
                    f"{found}, where the generator writes {wanted}"
                )
                problems.append(_error(None, "corpus-order", message))
                break
    return problems


def validate_corpus(
    manifest_path: Path,
    *,
    rerender: bool = True,
    regenerate: bool = True,
    runtime: ContainerRuntime | None = None,
    producers_dir: Path | None = None,
) -> list[CorpusProblem]:
    """All problems found in the corpus described by ``manifest_path``.

    An empty list means the corpus is valid. With ``rerender`` (the default)
    every ground-truth tree is rendered again and must reproduce its document
    byte for byte, which proves the document comes from its tree. With
    ``regenerate`` (the default) the generator is run again for every document
    and must reproduce the ground truth byte for byte, which proves the tree
    comes from the generator. A producer that runs in a container runs it on
    ``runtime`` (by default its own, the Docker CLI), from the image pinned in
    ``producers_dir``, the producers directory of a checkout: by default that
    of the checkout the working directory is in, as ``docularity corpus``
    commands use it. ``verify`` names the harness's own (V10, WP10 audit F03).
    Without ``rerender`` no producer runs and no pin is read.

    With ``regenerate``, the manifest as a whole must also be what the generator
    writes for one seed, one size and its producers (:func:`generated_corpus_problems`).

    Problems are listed document by document, in manifest order, and then those of
    the corpus as a whole.
    """
    manifest = _load_manifest(manifest_path)
    if isinstance(manifest, CorpusProblem):
        return [manifest]
    root = manifest_path.parent
    # One instance per producer, so that a container producer resolves its image once.
    producers = {
        name: get_producer(name, runtime, producers=producers_dir) for name in REGISTERED_PRODUCERS
    }
    found: dict[str, list[CorpusProblem]] = {}
    pending: list[_Pending] = []
    for entry in manifest.documents:
        found[entry.id] = _check_entry(
            root, entry, pending, producers, rerender=rerender, regenerate=regenerate
        )
    by_producer: dict[str, list[_Pending]] = {}
    for item in pending:
        by_producer.setdefault(item.producer.name, []).append(item)
    for items in by_producer.values():
        renderings = _rendered(items[0].producer, [item.tree for item in items])
        for item, rendering in zip(items, renderings, strict=True):
            found[item.entry.id] += _compare_rendering(item.entry, item.producer, rendering)
    corpus = generated_corpus_problems(manifest) if regenerate else []
    return [problem for entry in manifest.documents for problem in found[entry.id]] + corpus
