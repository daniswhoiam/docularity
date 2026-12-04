"""V1, corpus integrity (SPEC 3.8).

    "Every manifest file hash matches. Every GT file validates against the
    schema and matches its hash."

V1 checks the corpus the run used, and what the engines were given of it:

1. **Pin.** The corpus manifest in use is the one the run spec pins: its
   SHA-256 is compared before it is parsed (:meth:`VerifyContext.manifest`).
2. **Corpus.** :func:`docularity.corpus.validate.validate_corpus`, without
   re-rendering or regenerating, finds no error other than the provenance
   problems V10 judges: the manifest passes its JSON Schema and model; every
   document and ground-truth file exists, is a regular file within the size
   limit and has the SHA-256 the manifest gives; every ground truth passes
   the published JSON Schema (``doctree.v1.json``) and the rules of the tree
   model; and every document was generated under the policy version this
   harness implements. Without re-rendering no producer runs, so no producer
   pin is read here, from the harness's checkout or anywhere else.
3. **Staged inputs.** The containers did not mount the corpus but a copy of
   each document in the run directory, ``inputs/<doc_id>/input.<format>``. For
   every document of the manifest that copy exists, is a regular file (not a
   link, which a container could not follow), has the manifest's SHA-256, and
   is the only entry of its directory, so an engine saw its document and
   nothing else.

Not checked here: provenance (a registered producer, the format, re-rendering
and regeneration), which is V10's; whether the receipt pins this manifest,
which is V3's; and anything else under ``inputs/``.

A finding names documents by id. It passes on where ``validate_corpus`` found a
file missing, unreadable or with another hash, but never what it says about a
file's content: a JSON Schema error quotes the offending value. If
``validate_corpus`` stops with an error instead of reporting, the corpus is
unchecked and that is the finding.
"""

from __future__ import annotations

import os
import stat
from collections.abc import Sequence
from pathlib import Path

from docularity.corpus.manifest import LoadedManifest, ManifestEntry
from docularity.corpus.validate import CorpusProblem, validate_corpus
from docularity.jsonl import FileReadError, describe_error, sha256_regular_file
from docularity.runner.layout import RunLayout, input_filename
from docularity.verify.checks import Outcome
from docularity.verify.checks.v10_provenance import PROVENANCE_CODES
from docularity.verify.context import UnavailableError, VerifyContext
from docularity.verify.model import summarize
from docularity.versions import POLICY_VERSION

#: What the findings of point 2 say, by problem code, in the order they are listed.
_LABELS: dict[str, str] = {
    "doc-missing": "document(s) missing (doc-missing)",
    "doc-unreadable": "document(s) that are not a regular file or cannot be read (doc-unreadable)",
    "doc-hash-mismatch": "document(s) whose SHA-256 differs from the manifest (doc-hash-mismatch)",
    "gt-missing": "ground-truth file(s) missing (gt-missing)",
    "gt-unreadable": (
        "ground-truth file(s) that are not a regular file or cannot be read (gt-unreadable)"
    ),
    "gt-hash-mismatch": (
        "ground-truth file(s) whose SHA-256 differs from the manifest (gt-hash-mismatch)"
    ),
    "gt-schema-invalid": (
        "ground-truth file(s) that are not JSON or fail the document tree JSON Schema, "
        "doctree.v1.json (gt-schema-invalid)"
    ),
    "gt-invalid": "ground-truth file(s) that break a rule of the document tree model (gt-invalid)",
    "policy-version-mismatch": (
        f"document(s) generated under another policy version than the {POLICY_VERSION} this "
        "harness implements (policy-version-mismatch)"
    ),
}

#: Problems whose message says only where a file is and why it is wrong, never what it holds.
_LOCATED = frozenset(
    {
        "doc-missing",
        "doc-unreadable",
        "doc-hash-mismatch",
        "gt-missing",
        "gt-unreadable",
        "gt-hash-mismatch",
    }
)


def check(context: VerifyContext) -> Outcome:
    outcome = Outcome()
    try:
        corpus = context.manifest()
    except UnavailableError as exc:
        outcome.findings.append(f"cannot check the corpus: {exc}")
        return outcome

    documents = corpus.manifest.documents
    outcome.checked = (
        f"{len(documents)} document(s), {len(documents)} ground-truth file(s) and "
        f"{len(documents)} staged input(s) against corpus manifest {corpus.sha256[:8]}"
    )
    try:
        problems = validate_corpus(corpus.path, rerender=False, regenerate=False)
    except Exception as exc:
        outcome.findings.append(_stopped(exc))
    else:
        outcome.findings.extend(_corpus_findings(corpus, problems))
    outcome.findings.extend(_staged_input_findings(context.layout, documents))
    return outcome


def _stopped(exc: Exception) -> str:
    """The finding for a validation that stopped instead of listing what it found.

    ``validate_corpus`` reports what it recognizes, but some content still makes
    it raise (an integer longer than Python parses in a ground-truth file, for
    one). The corpus is then unchecked, never passed. Only the kind of error is
    named: its message may quote the file.
    """
    return (
        f"cannot check the corpus: validating it stopped with {type(exc).__name__}, so its "
        "documents and ground truth are not shown to match their hashes and the schema"
    )


def _corpus_findings(corpus: LoadedManifest, problems: Sequence[CorpusProblem]) -> list[str]:
    """Point 2: the errors of ``validate_corpus`` that are not V10's, grouped by code.

    A problem of the manifest as a whole stands on its own; the others list
    their documents, with the location and reason for the problems of files.
    """
    findings: list[str] = []
    grouped: dict[str, list[str]] = {}
    for problem in problems:
        if problem.severity != "error" or problem.code in PROVENANCE_CODES:
            continue
        if problem.doc_id is None:
            findings.append(
                f"the corpus manifest fails its JSON Schema or the manifest model ({problem.code})"
            )
            continue
        item = problem.doc_id
        if problem.code in _LOCATED:
            item += f" ({problem.message.replace(f'{corpus.root}{os.sep}', '')})"
        grouped.setdefault(problem.code, []).append(item)
    codes = [code for code in _LABELS if code in grouped] + sorted(set(grouped) - set(_LABELS))
    findings.extend(
        summarize(_LABELS.get(code, f"document(s) with the corpus problem {code}"), grouped[code])
        for code in codes
    )
    return findings


def _staged_input_findings(layout: RunLayout, documents: Sequence[ManifestEntry]) -> list[str]:
    """Point 3: every document's staged copy is the document, alone in its directory."""
    missing: list[str] = []
    not_files: list[str] = []
    changed: list[str] = []
    crowded: list[str] = []
    unreadable: list[str] = []
    for entry in documents:
        directory = layout.input_dir(entry.id)
        copy = directory / input_filename(entry.format)
        try:
            directory_kind = _kind(directory)
            copy_kind = _kind(copy) if directory_kind == stat.S_IFDIR else directory_kind
            if copy_kind is None:
                missing.append(entry.id)
            elif (directory_kind, copy_kind) != (stat.S_IFDIR, stat.S_IFREG):
                not_files.append(entry.id)
            else:
                if sha256_regular_file(copy) != entry.sha256:
                    changed.append(entry.id)
                if _holds_another_entry(directory, copy.name):
                    crowded.append(entry.id)
        except (OSError, FileReadError) as exc:
            unreadable.append(f"{entry.id} ({describe_error(exc)})")
    groups = (
        (missing, "staged input(s) missing, so what the engines were given cannot be confirmed"),
        (not_files, "staged input(s) that are not a regular file in a directory of their own"),
        (
            changed,
            "staged input(s) whose SHA-256 differs from the manifest's, so the engines were not "
            "given the pinned document",
        ),
        (
            crowded,
            "input directory(ies) holding another entry besides the staged document, which the "
            "engine could see",
        ),
        (unreadable, "staged input(s) that cannot be read"),
    )
    return [summarize(label, items) for items, label in groups if items]


def _kind(path: Path) -> int | None:
    """The file type of ``path`` itself (a link is a link), or None if nothing is there."""
    try:
        return stat.S_IFMT(path.lstat().st_mode)
    except FileNotFoundError:
        return None


def _holds_another_entry(directory: Path, name: str) -> bool:
    """Whether ``directory`` holds anything but ``name``. Stops at the first other entry."""
    with os.scandir(directory) as entries:
        return any(entry.name != name for entry in entries)
