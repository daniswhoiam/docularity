"""Append-only JSON Lines files (attempts, evidence) and whole-file rewrites (scores).

Records are one compact JSON object per line. Appends are flushed and fsynced so
that a crash can lose at most the record being written, and that loss is
detectable: a file whose last line lacks its newline has a *torn tail*.

The strict reading here is shared by every loader of run files. Those loaders
also run on directories produced elsewhere, which may hold anything readable in
place of a run file, so their messages say where and why a file is wrong and
never quote what it contains.
"""

from __future__ import annotations

import hashlib
import os
import stat
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import BinaryIO

from pydantic import BaseModel, ValidationError

from docularity.canonical import canonical_json, write_text_atomic

_CHUNK_BYTES = 1 << 20


class JsonlError(ValueError):
    """A JSON Lines file is corrupt (bad line or torn tail) or cannot be read."""


class FileReadError(ValueError):
    """A file exists but is not a regular file or cannot be read."""


def validation_problem(exc: ValidationError) -> str:
    """Where and why a document failed validation, without any input value.

    pydantic's own message quotes the offending input, which here may be the
    content of whatever file was put in place of a run file.
    """
    errors = exc.errors(include_url=False, include_context=False, include_input=False)
    first = errors[0]
    location = ".".join(str(part) for part in first["loc"]) or "<root>"
    more = f" (+{len(errors) - 1} more)" if len(errors) > 1 else ""
    return f"{location}: {first['msg']}{more}"


def describe_error(exc: Exception) -> str:
    """Why a file could not be loaded, without quoting its content."""
    if isinstance(exc, ValidationError):
        return validation_problem(exc)
    if isinstance(exc, UnicodeDecodeError):
        return f"not valid UTF-8 (byte {exc.start})"
    return str(exc)


def read_regular_file(path: Path) -> bytes | None:
    """The bytes of ``path``, or None if nothing exists there.

    Raises :class:`FileReadError` if ``path`` is not a regular file (a directory,
    a FIFO, a device) or cannot be read (permissions, a NUL byte in the path).
    Opening never blocks, so a FIFO put in place of a file cannot hang a reader.
    """
    return _with_regular_file(path, lambda handle: handle.read())


def sha256_regular_file(path: Path) -> str | None:
    """The SHA-256 of ``path``, read in chunks; None if nothing exists there.

    Raises :class:`FileReadError` like :func:`read_regular_file`. This lets a
    caller compare a file with its pin before reading it whole.
    """

    def digest(handle: BinaryIO) -> str:
        hasher = hashlib.sha256()
        while chunk := handle.read(_CHUNK_BYTES):
            hasher.update(chunk)
        return hasher.hexdigest()

    return _with_regular_file(path, digest)


def _with_regular_file[T](path: Path, use: Callable[[BinaryIO], T]) -> T | None:
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        raise FileReadError(f"{path} cannot be read: {describe_error(exc)}") from exc
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise FileReadError(f"{path} is not a regular file")
        with os.fdopen(fd, "rb", closefd=False) as handle:
            return use(handle)
    except OSError as exc:
        raise FileReadError(f"{path} cannot be read: {describe_error(exc)}") from exc
    finally:
        os.close(fd)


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
    treated as never written. For the attempt log, the runner rebuilds it from
    the attempt's evidence if that was written (adoption); only an attempt
    without evidence is executed again.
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

    Raises :class:`JsonlError` on a torn tail, a blank line, an invalid record,
    or a path that is not a regular file or cannot be read: nothing is ever
    skipped silently.
    """
    try:
        data = read_regular_file(path)
    except FileReadError as exc:
        raise JsonlError(str(exc)) from exc
    if data is None:
        return []
    if data and not data.endswith(b"\n"):
        raise JsonlError(f"{path}: last line is incomplete (interrupted write)")
    records: list[T] = []
    for number, raw in enumerate(data.split(b"\n")[:-1], start=1):
        if not raw.strip():
            raise JsonlError(f"{path}:{number}: blank line")
        try:
            records.append(model.model_validate_json(raw))
        except ValidationError as exc:
            raise JsonlError(f"{path}:{number}: invalid record: {validation_problem(exc)}") from exc
    return records
