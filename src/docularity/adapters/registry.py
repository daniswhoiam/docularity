"""Finding adapters on disk and pinning their images.

An adapter is a direct sub-directory of the adapters directory that contains an
``adapter.yaml``. Directories whose names start with ``_`` or ``.`` are not
adapters (shared build files, editor state).
"""

from __future__ import annotations

import re
from pathlib import Path

from docularity.adapters.contract import (
    ADAPTER_FILENAME,
    AdapterError,
    AdapterSpec,
    image_digest,
    load_adapter,
)
from docularity.canonical import write_bytes_atomic

_ADAPTER_NAME = re.compile(r"^[a-z0-9][a-z0-9-]*$")

#: The top-level ``image:`` line. The value is a single-line plain or quoted
#: scalar; what follows it on the line (spacing, a comment) is kept as it is.
_IMAGE_LINE = re.compile(
    rb"""^image:[ \t]*
         (?P<value>"[^"\r\n]*"|'[^'\r\n]*'|[A-Za-z0-9][^\s#]*)
         [ \t]*(?:\#[^\r\n]*)?
         (?=\r?\n|\Z)""",
    re.MULTILINE | re.VERBOSE,
)


def _is_adapter_dir(path: Path) -> bool:
    """Whether ``path`` holds an adapter.

    Raises :class:`AdapterError` if that cannot be found out (a directory the
    harness may not search), instead of an ``OSError`` nobody expects.
    """
    try:
        return (
            path.is_dir()
            and not path.name.startswith(("_", "."))
            and (path / ADAPTER_FILENAME).is_file()
        )
    except OSError as exc:
        raise AdapterError(f"cannot read {path / ADAPTER_FILENAME}: {exc}") from exc


def list_adapters(adapters_dir: Path) -> dict[str, AdapterSpec]:
    """Every adapter under ``adapters_dir``, sorted by name.

    An invalid ``adapter.yaml`` raises :class:`AdapterError`; nothing is skipped
    silently.
    """
    if not adapters_dir.is_dir():
        raise AdapterError(f"adapters directory not found: {adapters_dir}")
    adapters: dict[str, AdapterSpec] = {}
    for path in sorted(adapters_dir.iterdir(), key=lambda entry: entry.name):
        if _is_adapter_dir(path):
            adapters[path.name] = load_adapter(path)
    return adapters


def get_adapter(adapters_dir: Path, name: str) -> AdapterSpec:
    """Load the adapter called ``name``; only that one adapter is read."""
    if not _ADAPTER_NAME.match(name):
        raise AdapterError(f"{name!r} is not a valid adapter name")
    path = adapters_dir / name
    if not _is_adapter_dir(path):
        raise AdapterError(f"unknown adapter {name!r}: no {ADAPTER_FILENAME} in {path}")
    return load_adapter(path)


def pin_image(adapter_dir: Path, reference: str) -> AdapterSpec:
    """Point ``adapter.yaml``'s ``image`` at ``reference`` (a ``repo@sha256:...`` name).

    Only the value on the ``image:`` line changes. Every other byte of the file
    (comments, key order, spacing, line endings) is preserved, so a pin is a
    one-line diff. The rewritten file is validated with :func:`load_adapter`; if
    it does not validate, the original bytes are put back and AdapterError is
    raised.
    """
    if image_digest(reference) is None:
        raise AdapterError(f"{reference!r} is not a digest reference (repo@sha256:<64 hex>)")
    path = adapter_dir / ADAPTER_FILENAME
    if not path.is_file():
        raise AdapterError(f"no {ADAPTER_FILENAME} in {adapter_dir}")
    original = path.read_bytes()
    matches = list(_IMAGE_LINE.finditer(original))
    if len(matches) != 1:
        raise AdapterError(
            f"{path}: expected exactly one top-level 'image:' line with a single-line value, "
            f"found {len(matches)}"
        )
    match = matches[0]
    value = match.group("value")
    quote = value[:1] if value[:1] in (b'"', b"'") else b""
    replacement = quote + reference.encode("utf-8") + quote
    updated = original[: match.start("value")] + replacement + original[match.end("value") :]
    if updated == original:
        return load_adapter(adapter_dir)

    write_bytes_atomic(path, updated)
    try:
        spec = load_adapter(adapter_dir)
        if spec.image != reference:
            raise AdapterError(f"{path}: after rewriting, image is {spec.image!r}")
    except AdapterError:
        write_bytes_atomic(path, original)
        raise
    return spec
