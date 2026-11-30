"""Append-only JSON Lines files (attempts, evidence) and whole-file rewrites (scores).

Records are one compact JSON object per line. Appends are flushed and fsynced so
that a crash can lose at most the record being written, and that loss is
detectable: a file whose last line lacks its newline has a *torn tail*.
"""

from __future__ import annotations

import os
from collections.abc import Iterable
from pathlib import Path

from pydantic import BaseModel, ValidationError

from docularity.canonical import canonical_json, write_text_atomic


class JsonlError(ValueError):
    """A JSON Lines file is corrupt (bad line or torn tail)."""


def append_record(path: Path, record: BaseModel) -> None:
    """Append one record durably."""
    line = canonical_json(record) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("ab") as handle:
        handle.write(line.encode("utf-8"))
        handle.flush()
        os.fsync(handle.fileno())


def write_records(path: Path, records: Iterable[BaseModel]) -> None:
    """Replace ``path`` with ``records``, atomically, one per line, in the given order."""
    write_text_atomic(path, "".join(canonical_json(record) + "\n" for record in records))


def has_torn_tail(path: Path) -> bool:
    """True if the file is non-empty and does not end with a newline."""
    if not path.exists() or path.stat().st_size == 0:
        return False
    with path.open("rb") as handle:
        handle.seek(-1, os.SEEK_END)
        return handle.read(1) != b"\n"


def drop_torn_tail(path: Path) -> bool:
    """Remove an incomplete final line left by an interrupted append.

    Returns True if something was removed. The record that was being written is
    treated as never written, so the attempt it described gets executed again.
    """
    if not has_torn_tail(path):
        return False
    data = path.read_bytes()
    keep = data.rfind(b"\n") + 1  # 0 when no complete line exists
    with path.open("r+b") as handle:
        handle.truncate(keep)
        handle.flush()
        os.fsync(handle.fileno())
    return True


def read_records[T: BaseModel](path: Path, model: type[T]) -> list[T]:
    """Read every record strictly. A missing file is an empty list.

    Raises :class:`JsonlError` on a torn tail, a blank line or an invalid record:
    nothing is ever skipped silently.
    """
    if not path.exists():
        return []
    if has_torn_tail(path):
        raise JsonlError(f"{path}: last line is incomplete (interrupted write)")
    records: list[T] = []
    with path.open("rb") as handle:
        for number, raw in enumerate(handle, start=1):
            if not raw.strip():
                raise JsonlError(f"{path}:{number}: blank line")
            try:
                records.append(model.model_validate_json(raw))
            except ValidationError as exc:
                raise JsonlError(f"{path}:{number}: invalid record: {exc}") from exc
    return records
