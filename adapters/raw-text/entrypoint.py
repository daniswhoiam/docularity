"""docularity adapter entrypoint for the raw-text baseline (SPEC 3.7).

Invoked by the harness as::

    entrypoint.py --config <name> /in/<file> /out/result.json

The raw-text baseline is a reference point, not an engine. It reads a DOCX
package with the standard library alone and writes the text of every visible
paragraph, separated by one blank line, with no structure at all: no headings,
no lists, no tables and no escaping. Its scores tell whether the scorers
behave. Text must score high, headings and tables must score nothing, so the
dump must stay this naive: it is defined in
``docs/decisions/0009-baseline-adapters.md``, and making it smarter would
invalidate the baseline.

It always writes exactly one file, the result JSON (schema_version "1"), and
exits 0 once that file is written, whatever the status.

``ENGINE_NAME``, ``ENGINE_VERSION``, ``CONFIGS`` and ``SUPPORTED_EXTENSIONS``
mirror ``adapter.yaml`` and are kept in step with it by hand: the image ships
no YAML parser. ``tests/test_entrypoint.py`` fails when they drift apart.
"""

from __future__ import annotations

import argparse
import json
import os
import posixpath
import sys
import tempfile
import time
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

ENGINE_NAME = "docularity raw-text baseline"
ENGINE_VERSION = "1.0.0"
SCHEMA_VERSION = "1"
CONFIGS = ("default",)
SUPPORTED_EXTENSIONS = ("docx",)
MESSAGE_LIMIT = 2000

PARAGRAPH_SEPARATOR = "\n\n"

PACKAGE_SOURCE = ""
FALLBACK_MAIN_PART = "word/document.xml"

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
_RELATIONSHIP = "{http://schemas.openxmlformats.org/package/2006/relationships}Relationship"
_RELATIONSHIP_TYPES = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"

OFFICE_DOCUMENT = _RELATIONSHIP_TYPES + "officeDocument"
FOOTNOTES = _RELATIONSHIP_TYPES + "footnotes"
ENDNOTES = _RELATIONSHIP_TYPES + "endnotes"
HEADER = _RELATIONSHIP_TYPES + "header"
FOOTER = _RELATIONSHIP_TYPES + "footer"

_DOCUMENT = f"{_W}document"
_PARAGRAPH = f"{_W}p"
_RUN = f"{_W}r"
_TEXT = f"{_W}t"
_TYPE = f"{_W}type"
_ALTERNATE_CONTENT = f"{_MC}AlternateContent"
_CHOICE = f"{_MC}Choice"
_FALLBACK = f"{_MC}Fallback"

#: Revisions the final document no longer shows, with everything inside them.
_REMOVED = frozenset({f"{_W}del", f"{_W}moveFrom"})

#: Run content that is not a ``w:t`` but stands for text. Every other child of a
#: run contributes nothing: deleted text, field instructions, reference marks,
#: symbols, drawings.
_RUN_CHARACTERS = {
    f"{_W}tab": "\t",
    f"{_W}br": "\n",
    f"{_W}cr": "\n",
    f"{_W}noBreakHyphen": "\N{NON-BREAKING HYPHEN}",
    f"{_W}softHyphen": "",
}

#: Notes that hold the line between body and notes rather than a note's text.
_SEPARATOR_NOTES = frozenset({"separator", "continuationSeparator", "continuationNotice"})


class DocxPackageError(Exception):
    """The file is a ZIP archive but not a WordprocessingML package this dump can read."""


def result(status: str, **fields: Any) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "status": status,
        "engine": {"name": ENGINE_NAME, "version": ENGINE_VERSION},
        **fields,
    }


def error(error_type: str, message: str) -> dict[str, Any]:
    return {"type": error_type, "message": message[:MESSAGE_LIMIT]}


# --------------------------------------------------------------------------
# The dump
# --------------------------------------------------------------------------


def _children(element: ElementTree.Element) -> list[ElementTree.Element]:
    """The children of ``element`` as the final document shows them.

    Removed revisions are left out, and each ``mc:AlternateContent`` stands for
    the children of its first ``mc:Choice`` or, without one, of its
    ``mc:Fallback``, so content written in both forms (a text box, typically) is
    read once.
    """
    shown: list[ElementTree.Element] = []
    for child in element:
        if child.tag in _REMOVED:
            continue
        if child.tag == _ALTERNATE_CONTENT:
            branch = child.find(_CHOICE)
            if branch is None:
                branch = child.find(_FALLBACK)
            if branch is not None:
                shown.extend(_children(branch))
            continue
        shown.append(child)
    return shown


def _descendants(
    element: ElementTree.Element, *, prune: str | None = None
) -> Iterator[ElementTree.Element]:
    """Shown descendants in document order; ``prune`` elements are neither yielded nor entered.

    An explicit stack, so deeply nested tables cannot exhaust the recursion limit.
    """
    stack = _children(element)[::-1]
    while stack:
        node = stack.pop()
        if node.tag == prune:
            continue
        yield node
        stack.extend(_children(node)[::-1])


def paragraph_text(paragraph: ElementTree.Element) -> str:
    """The paragraph's own runs, concatenated. A paragraph nested in it (in a text box)
    is a paragraph of its own and comes after it."""
    pieces: list[str] = []
    for node in _descendants(paragraph, prune=_PARAGRAPH):
        if node.tag != _RUN:
            continue
        for item in _children(node):
            if item.tag == _TEXT:
                pieces.append(item.text or "")
            else:
                pieces.append(_RUN_CHARACTERS.get(item.tag, ""))
    return "".join(pieces)


def paragraphs(element: ElementTree.Element) -> list[str]:
    """The text of every paragraph under ``element`` that is not blank, in document order."""
    texts = (paragraph_text(node) for node in _descendants(element) if node.tag == _PARAGRAPH)
    return [text for text in texts if text.strip()]


def note_paragraphs(notes: ElementTree.Element) -> list[str]:
    """The paragraphs of a footnotes or endnotes part, without the separator notes."""
    found: list[str] = []
    for note in _children(notes):
        if note.get(_TYPE) not in _SEPARATOR_NOTES:
            found.extend(paragraphs(note))
    return found


def _relationships(
    package: zipfile.ZipFile, names: frozenset[str], source: str
) -> list[tuple[str, str]]:
    """(type, part name) of each internal relationship of ``source`` ("" for the package)."""
    directory, filename = posixpath.split(source)
    relationships_part = posixpath.join(directory, "_rels", f"{filename}.rels")
    if relationships_part not in names:
        return []
    root = ElementTree.fromstring(package.read(relationships_part))
    found: list[tuple[str, str]] = []
    for relationship in root.iter(_RELATIONSHIP):
        if relationship.get("TargetMode") == "External":
            continue
        target = posixpath.join("/", directory, relationship.get("Target", ""))
        found.append((relationship.get("Type", ""), posixpath.normpath(target).lstrip("/")))
    return found


def _main_part(package: zipfile.ZipFile, names: frozenset[str]) -> str:
    for kind, name in _relationships(package, names, PACKAGE_SOURCE):
        if kind == OFFICE_DOCUMENT and name in names:
            return name
    if FALLBACK_MAIN_PART in names:
        return FALLBACK_MAIN_PART
    raise DocxPackageError(
        "no main document part: no officeDocument relationship to a part in the package, "
        f"and no {FALLBACK_MAIN_PART}"
    )


def dump_package(package: zipfile.ZipFile) -> str:
    """The raw-text dump of an open DOCX package (definition: ADR 0009).

    The main document part, then the footnotes and the endnotes, then every
    header and every footer part, each kind in part-name order. A header or
    footer whose text an earlier one already had is not repeated.
    """
    names = frozenset(package.namelist())

    def read(name: str) -> ElementTree.Element:
        return ElementTree.fromstring(package.read(name))

    main = _main_part(package, names)
    document = read(main)
    if document.tag != _DOCUMENT:
        raise DocxPackageError(
            f"the main part {main} is not a WordprocessingML document "
            f"(its root element is {document.tag})"
        )
    related: dict[str, set[str]] = {FOOTNOTES: set(), ENDNOTES: set(), HEADER: set(), FOOTER: set()}
    for kind, name in _relationships(package, names, main):
        if kind in related and name in names:
            related[kind].add(name)

    texts = paragraphs(document)
    for kind in (FOOTNOTES, ENDNOTES):
        for name in sorted(related[kind]):
            texts.extend(note_paragraphs(read(name)))
    emitted: set[tuple[str, ...]] = set()
    for kind in (HEADER, FOOTER):
        for name in sorted(related[kind]):
            region = tuple(paragraphs(read(name)))
            if region and region not in emitted:
                emitted.add(region)
                texts.extend(region)
    return PARAGRAPH_SEPARATOR.join(texts)


def dump(input_path: Path) -> str:
    with zipfile.ZipFile(input_path) as package:
        return dump_package(package)


# --------------------------------------------------------------------------
# The adapter
# --------------------------------------------------------------------------


def convert_default(input_path: Path) -> tuple[str, float]:
    """The dump of ``input_path`` and the milliseconds it took."""
    started = time.perf_counter()
    text = dump(input_path)
    return text, (time.perf_counter() - started) * 1000.0


def run(config: str, input_path: Path) -> dict[str, Any]:
    if config not in CONFIGS:
        known = ", ".join(CONFIGS)
        return result(
            "error", error=error("unknown_config", f"unknown config {config!r}; known: {known}")
        )
    extension = input_path.suffix.lower().removeprefix(".")
    if extension not in SUPPORTED_EXTENSIONS:
        supported = ", ".join(SUPPORTED_EXTENSIONS)
        message = f"input format {extension or '<none>'!r} is not supported; supported: {supported}"
        return result("unsupported", error=error("unsupported_format", message))
    try:
        text, wall_ms = convert_default(input_path)
    except Exception as exc:
        return result("error", error=error(type(exc).__name__, str(exc)))
    return result(
        "ok",
        output={"format": "markdown", "content": text},
        adapter_timings={"wall_ms": wall_ms},
    )


def write_atomically(path: Path, payload: dict[str, Any]) -> None:
    """Write next to the target, then rename: a kill mid-write never leaves a partial result.

    The file is made world-readable because the container user is not the host
    user who reads it back.
    """
    data = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=".result-", suffix=".tmp")
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fchmod(handle.fileno(), 0o644)
            os.fsync(handle.fileno())
        tmp.replace(path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="docularity raw-text baseline adapter")
    parser.add_argument("--config", required=True)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args(argv)
    payload = run(args.config, args.input)
    try:
        write_atomically(args.output, payload)
    except OSError as exc:
        print(f"could not write {args.output}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
