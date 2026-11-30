"""``docularity corpus validate``: prove a corpus is what its manifest says.

Every problem is collected; validation never stops at the first one, so a
single run shows everything that is wrong. Each problem carries a stable
kebab-case code that tests, tooling and ``verify`` can match on:

========================  ========  ==============================================
code                      severity  meaning
========================  ========  ==============================================
manifest-invalid          error     the manifest is missing, unreadable or invalid
doc-missing               error     a document file does not exist
doc-hash-mismatch         error     a document's SHA-256 differs from the manifest
gt-missing                error     a ground-truth file does not exist
gt-hash-mismatch          error     a ground-truth SHA-256 differs from the manifest
gt-schema-invalid         error     ground truth fails the published JSON Schema
gt-invalid                error     ground truth fails the tree model's rules
producer-not-registered   error     provenance names a producer off the allowlist
policy-version-mismatch   error     provenance names another policy version
format-mismatch           error     format, producer format and extension disagree
rerender-mismatch         error     rendering the ground truth does not give the doc
rerender-skipped          warning   installed producer version differs; not re-rendered
========================  ========  ==============================================
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import cache
from pathlib import Path, PurePosixPath
from typing import Any, Literal

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError as SchemaError
from pydantic import ValidationError

from docularity.canonical import sha256_bytes
from docularity.corpus.manifest import Manifest, ManifestEntry
from docularity.corpus.producers import REGISTERED_PRODUCERS, Producer, UnsupportedNodeError
from docularity.corpus.tree import DocTree
from docularity.schemas import schema_for
from docularity.versions import POLICY_VERSION

type Severity = Literal["error", "warning"]

#: How many individual schema errors one problem message lists.
_MAX_SCHEMA_ERRORS = 5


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
    if not path.is_file():
        return [_error(entry.id, f"{kind}-missing", f"{relative} does not exist")], None
    data = path.read_bytes()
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


def _check_rerender(entry: ManifestEntry, producer: Producer, tree: DocTree) -> list[CorpusProblem]:
    installed = producer.version()
    if entry.provenance.producer_version != installed:
        message = (
            f"made with {producer.name} {entry.provenance.producer_version}, "
            f"installed is {installed}; the document was not re-rendered"
        )
        return [CorpusProblem(entry.id, "rerender-skipped", "warning", message)]
    try:
        rendered = sha256_bytes(producer.render(tree))
    except UnsupportedNodeError as exc:
        message = (
            f"{producer.name} cannot render the ground truth, so it cannot be its source: {exc}"
        )
        return [_error(entry.id, "rerender-mismatch", message)]
    if rendered != entry.sha256:
        message = (
            f"rendering {entry.gt_path} gives SHA-256 {rendered}, the manifest says "
            f"{entry.sha256}: the document does not come from its ground truth"
        )
        return [_error(entry.id, "rerender-mismatch", message)]
    return []


def _check_entry(root: Path, entry: ManifestEntry, *, rerender: bool) -> list[CorpusProblem]:
    doc_problems, _ = _check_file(root, entry, kind="doc")
    gt_problems, gt_data = _check_file(root, entry, kind="gt")
    problems = doc_problems + gt_problems
    tree = None
    if gt_data is not None:
        tree_problems, tree = _check_ground_truth(entry, gt_data)
        problems += tree_problems

    provenance = entry.provenance
    producer = REGISTERED_PRODUCERS.get(provenance.producer)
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
        if rerender and tree is not None:
            problems += _check_rerender(entry, producer, tree)
    return problems


def _load_manifest(path: Path) -> Manifest | CorpusProblem:
    """The manifest, if it parses and passes both its JSON Schema and its model.

    The schema check matters on its own: the model would coerce, for
    example, a seed written as a string, which the published contract forbids.
    """
    try:
        document: Any = json.loads(path.read_bytes().decode("utf-8"))
        errors = _schema_errors("manifest.v1.json", document)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return _error(None, "manifest-invalid", f"{path.name} cannot be read as JSON: {exc}")
    except RecursionError:
        return _error(None, "manifest-invalid", f"{path.name} is nested too deeply to be checked")
    if errors:
        message = f"{path.name} fails the JSON Schema: {_summary(errors)}"
        return _error(None, "manifest-invalid", message)
    try:
        return Manifest.model_validate(document)
    except ValidationError as exc:
        return _error(None, "manifest-invalid", f"{path.name} is not a valid manifest: {exc}")


def validate_corpus(manifest_path: Path, *, rerender: bool = True) -> list[CorpusProblem]:
    """All problems found in the corpus described by ``manifest_path``.

    An empty list means the corpus is valid. With ``rerender`` (the default)
    every ground-truth tree is rendered again and must reproduce its document
    byte for byte, which proves the document comes from its tree.
    """
    manifest = _load_manifest(manifest_path)
    if isinstance(manifest, CorpusProblem):
        return [manifest]
    root = manifest_path.parent
    problems: list[CorpusProblem] = []
    for entry in manifest.documents:
        problems += _check_entry(root, entry, rerender=rerender)
    return problems
