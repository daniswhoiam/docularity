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

#: A file that holds one document (a JSON file of a run, a run spec, a corpus
#: manifest, a ground-truth tree, a corpus document) is never read or hashed
#: beyond this size. The largest honest one is a few megabytes.
MAX_DOCUMENT_BYTES = 256 * 1024 * 1024

#: One record of a log. The longest honest one is an evidence record with 4 KB
#: of standard error, which JSON may spend six characters per byte on.
MAX_RECORD_BYTES = 1024 * 1024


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


def read_regular_file(path: Path, *, limit: int = MAX_DOCUMENT_BYTES) -> bytes | None:
    """The bytes of ``path``, or None if nothing exists there.

    Raises :class:`FileReadError` if ``path`` is not a regular file (a directory,
    a FIFO, a device), cannot be read (permissions, a NUL byte in the path) or
    is larger than ``limit`` bytes. Opening never blocks, so a FIFO put in place
    of a file cannot hang a reader, and a file of any size put there cannot make
    one read without end.
    """

    def read(handle: BinaryIO) -> bytes:
        # In chunks: asking for the whole limit at once would reserve that much memory.
        chunks: list[bytes] = []
        remaining = limit
        while chunk := handle.read(min(_CHUNK_BYTES, remaining + 1)):
            if len(chunk) > remaining:
                raise FileReadError(_too_large(path, limit))
            remaining -= len(chunk)
            chunks.append(chunk)
        return b"".join(chunks)

    return _with_regular_file(path, read, limit)


def sha256_regular_file(path: Path, *, limit: int = MAX_DOCUMENT_BYTES) -> str | None:
    """The SHA-256 of ``path``, read in chunks; None if nothing exists there.

    Raises :class:`FileReadError` like :func:`read_regular_file`. This lets a
    caller compare a file with its pin before reading it whole.
    """

    def digest(handle: BinaryIO) -> str:
        hasher = hashlib.sha256()
        remaining = limit
        while chunk := handle.read(min(_CHUNK_BYTES, remaining + 1)):
            if len(chunk) > remaining:
                raise FileReadError(_too_large(path, limit))
            remaining -= len(chunk)
            hasher.update(chunk)
        return hasher.hexdigest()

    return _with_regular_file(path, digest, limit)


def _too_large(path: Path, limit: int) -> str:
    return f"{path} is larger than {limit} bytes"


def _with_regular_file[T](
    path: Path, use: Callable[[BinaryIO], T], limit: int | None = None
) -> T | None:
    """``use`` on the open file. With ``limit``, a file the system says is larger is refused.

    The size the system reports is checked before anything is read. ``use``
    still has to stop at the limit itself: a file can grow while it is read.
    """
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        raise FileReadError(f"{path} cannot be read: {describe_error(exc)}") from exc
    try:
        status = os.fstat(fd)
        if not stat.S_ISREG(status.st_mode):
            raise FileReadError(f"{path} is not a regular file")
        if limit is not None and status.st_size > limit:
            raise FileReadError(_too_large(path, limit))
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


def lines_not_as_written(path: Path, model: type[BaseModel]) -> list[int]:
    """Numbers (from 1) of the lines that are not what :func:`append_record` writes.

    A record is written as the one canonical JSON text of its value. A line
    that parses to a record and is any other text (a number as text, a key
    twice, another order, spaces, an escape) reads the same to this harness
    and may read differently to another program. Lines that do not parse are
    not listed: :func:`read_records` refuses the file because of them.

    A missing file has no such lines. Raises :class:`JsonlError` like
    :func:`read_records` if the file cannot be read.
    """

    def scan(handle: BinaryIO) -> list[int]:
        numbers: list[int] = []
        number = 0
        while raw := handle.readline(MAX_RECORD_BYTES + 1):
            number += 1
            if len(raw) > MAX_RECORD_BYTES:
                break
            try:
                record = model.model_validate_json(raw)
            except ValidationError:
                continue
            if raw != (canonical_json(record) + "\n").encode("utf-8"):
                numbers.append(number)
        return numbers

    try:
        numbers = _with_regular_file(path, scan)
    except FileReadError as exc:
        raise JsonlError(str(exc)) from exc
    return [] if numbers is None else numbers


def read_records[T: BaseModel](path: Path, model: type[T]) -> list[T]:
    """Read every record strictly. A missing file is an empty list.

    Raises :class:`JsonlError` on a torn tail, a blank line, an invalid record,
    a record larger than :data:`MAX_RECORD_BYTES`, or a path that is not a
    regular file or cannot be read: nothing is ever skipped silently.

    The file is read record by record, so what is held in memory is the records
    and never the file: something huge put in place of a log is refused after
    one record's worth of reading.
    """

    def parse(handle: BinaryIO) -> list[T]:
        records: list[T] = []
        number = 0
        while raw := handle.readline(MAX_RECORD_BYTES + 1):
            number += 1
            if len(raw) > MAX_RECORD_BYTES:
                raise JsonlError(f"{path}:{number}: record is larger than {MAX_RECORD_BYTES} bytes")
            if not raw.endswith(b"\n"):
                raise JsonlError(f"{path}: last line is incomplete (interrupted write)")
            if not raw.strip():
                raise JsonlError(f"{path}:{number}: blank line")
            try:
                records.append(model.model_validate_json(raw))
            except ValidationError as exc:
                problem = validation_problem(exc)
                raise JsonlError(f"{path}:{number}: invalid record: {problem}") from exc
        return records

    try:
        records = _with_regular_file(path, parse)
    except FileReadError as exc:
        raise JsonlError(str(exc)) from exc
    return [] if records is None else records
