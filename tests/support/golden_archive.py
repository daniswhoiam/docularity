"""One deterministic archive of a run's engine outputs (WP9, decision D7; ADR 0033).

The archive is an uncompressed POSIX ustar archive (POSIX.1-2017, ``pax``, "ustar
Interchange Format") in one fixed form, which :func:`pack` writes and :func:`unpack`
requires:

- One member per stored output, named as the run directory holds it:
  ``outputs/<engine>/<config>/<doc_id>/rep-<n>/result.json``
  (:class:`docularity.runner.layout.RunLayout`). Members are sorted by name, byte by byte.
- Only regular files: no directory, link or device member, and no extended header.
- Every header is the same but for name and size: mode 0644, uid and gid 0, empty user and
  group names, mtime 0, empty device numbers. A name longer than 100 bytes is split into the
  header's prefix and name fields at the first ``/`` that lets both fit.
- After the last member, two blocks of zeros, then zeros up to a multiple of 10,240 bytes
  (the default blocking factor of 20).

So the bytes depend on the names and contents of the stored files alone: not on the order a
file system lists them in, nor on their times, modes or owners, nor on the machine or on the
tar implementation at hand, since the headers are written here field by field. The archive is
not compressed: compressed bytes depend on the compressor's implementation and settings.

Reading is strict. :func:`read_archive` reads only a regular file within
:data:`ARCHIVE_LIMIT` (a link, even to the right archive, is refused) and compares the SHA-256
of its bytes with the pinned one before it parses anything. :func:`unpack` refuses any member
that is not a regular file at a path of the layout (an absolute name, ``..``, a link, a
directory, a device), any name twice, and any archive that is not exactly what :func:`pack`
writes for its members: every header, every padding and the trailer are compared with the
fixed form in place, without building a second archive, so reading holds about twice the
archive in memory (the bytes read and the members returned). Nothing is written before every
member has passed. The standard library's reader parses the archive, so the format written
here is checked by an implementation other than its writer.
"""

from __future__ import annotations

import io
import itertools
import os
import re
import stat
import tarfile
from collections.abc import Iterable
from pathlib import Path
from typing import Final

from pydantic import TypeAdapter, ValidationError

from docularity.adapters.contract import AdapterName, ConfigName
from docularity.canonical import sha256_bytes
from docularity.corpus.manifest import DocId
from docularity.jsonl import MAX_DOCUMENT_BYTES, FileReadError, read_regular_file
from docularity.runner.attempts import AttemptKey
from docularity.runner.layout import RESULT_FILENAME, RunLayout

BLOCK_BYTES: Final = 512
#: Twenty blocks: the default blocking factor of tar implementations.
RECORD_BYTES: Final = 20 * BLOCK_BYTES

MODE: Final = 0o644
MTIME: Final = 0

#: The largest stored output an archive member may hold: the bound every document of a run
#: is read within (:data:`docularity.jsonl.MAX_DOCUMENT_BYTES`).
MEMBER_LIMIT: int = MAX_DOCUMENT_BYTES
#: The largest archive read: the bound every file of a run is read within
#: (:data:`docularity.jsonl.MAX_DOCUMENT_BYTES`, 256 MiB). A golden run is small by design:
#: the S1 archive has 28 MB, so this leaves room for a run nine times as large, and reading
#: one at the limit holds about 512 MiB.
ARCHIVE_LIMIT: Final = MAX_DOCUMENT_BYTES

OUTPUTS: Final = "outputs"

#: The shape of a member name; each part is then held to its model's constraint.
_MEMBER = re.compile(
    rf"{OUTPUTS}/(?P<engine>[^/]+)/(?P<config>[^/]+)/(?P<doc_id>[^/]+)"
    rf"/rep-(?P<repetition>0|[1-9][0-9]{{0,8}})/{re.escape(RESULT_FILENAME)}"
)
_ENGINE: Final = TypeAdapter[str](AdapterName)
_CONFIG: Final = TypeAdapter[str](ConfigName)
_DOC_ID: Final = TypeAdapter[str](DocId)

_LAYOUT: Final = f"{OUTPUTS}/<engine>/<config>/<doc_id>/rep-<n>/{RESULT_FILENAME}"


class ArchiveError(Exception):
    """An archive cannot be written or read as the fixed form requires."""


# ---------------------------------------------------------------------------
# Member names
# ---------------------------------------------------------------------------


def member_name(key: AttemptKey) -> str:
    """The member that holds the stored output of ``key``."""
    return (
        f"{OUTPUTS}/{key.engine}/{key.config}/{key.doc_id}/rep-{key.repetition}/{RESULT_FILENAME}"
    )


def _shown(name: str) -> str:
    """A member name as a message shows it: quoted, escaped and cut short."""
    return repr(name if len(name) <= 120 else name[:120] + "...")


def parse_member_name(name: str) -> AttemptKey:
    """The attempt whose stored output ``name`` is; :class:`ArchiveError` says why it is none."""
    if name.startswith("/"):
        raise ArchiveError(f"member {_shown(name)} is an absolute path")
    if ".." in name.split("/"):
        raise ArchiveError(f"member {_shown(name)} leads out of its directory (..)")
    match = _MEMBER.fullmatch(name)
    try:
        if match is None:
            raise ValueError
        key = AttemptKey(
            _ENGINE.validate_python(match["engine"]),
            _CONFIG.validate_python(match["config"]),
            _DOC_ID.validate_python(match["doc_id"]),
            int(match["repetition"]),
        )
    except (ValueError, ValidationError):
        raise ArchiveError(
            f"member {_shown(name)} is not a stored output: the layout is {_LAYOUT}"
        ) from None
    return key


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------


def _octal(value: int, width: int) -> bytes:
    """``value`` as ``width - 1`` zero-filled octal digits and a NUL."""
    digits = f"{value:0{width - 1}o}"
    if len(digits) > width - 1:
        raise ArchiveError(f"{value} does not fit a ustar field of {width} bytes")
    return digits.encode("ascii") + b"\0"


def _text(value: bytes, width: int) -> bytes:
    """``value`` padded with NUL to ``width`` bytes."""
    if len(value) > width:
        raise ArchiveError(f"{len(value)} bytes do not fit a ustar field of {width} bytes")
    return value.ljust(width, b"\0")


def _split(name: str) -> tuple[bytes, bytes]:
    """The name and prefix fields of ``name``.

    All of it is the name when it fits in 100 bytes. Otherwise it is split at the first
    ``/`` that leaves at most 155 bytes before it (the prefix) and at most 100 after it (the
    name), the split the standard library's writer also chooses.
    """
    encoded = name.encode("ascii")
    if len(encoded) <= 100:
        return encoded, b""
    for cut, byte in enumerate(encoded):
        if byte == ord("/") and 0 < cut <= 155 and len(encoded) - cut - 1 <= 100:
            return encoded[cut + 1 :], encoded[:cut]
    raise ArchiveError(f"member {_shown(name)} is too long for a ustar header")


def header(name: str, size: int) -> bytes:
    """The ustar header block of a regular file ``name`` of ``size`` bytes, in the fixed form."""
    name_field, prefix = _split(name)
    block = b"".join(
        (
            _text(name_field, 100),  # name
            _octal(MODE, 8),  # mode
            _octal(0, 8),  # uid
            _octal(0, 8),  # gid
            _octal(size, 12),  # size
            _octal(MTIME, 12),  # mtime
            b" " * 8,  # chksum, counted as spaces while it is summed
            b"0",  # typeflag: a regular file
            _text(b"", 100),  # linkname
            b"ustar\0",  # magic
            b"00",  # version
            _text(b"", 32),  # uname
            _text(b"", 32),  # gname
            _text(b"", 8),  # devmajor: empty, as the member is no device
            _text(b"", 8),  # devminor
            _text(prefix, 155),  # prefix
            _text(b"", 12),  # the rest of the block
        )
    )
    checksum = f"{sum(block):06o}".encode("ascii") + b"\0 "
    return block[:148] + checksum + block[156:]


def pack(members: Iterable[tuple[str, bytes]]) -> bytes:
    """The archive of ``members`` (name, content) in the fixed form."""
    ordered = sorted(members, key=lambda member: member[0])
    for (name, _), (following, _) in itertools.pairwise(ordered):
        if name == following:
            raise ArchiveError(f"member {_shown(name)} is given more than once")
    out = bytearray()
    for name, data in ordered:
        parse_member_name(name)
        out += header(name, len(data))
        out += data
        out += b"\0" * (-len(data) % BLOCK_BYTES)
    out += b"\0" * (2 * BLOCK_BYTES)
    out += b"\0" * (-len(out) % RECORD_BYTES)
    return bytes(out)


def collect_outputs(outputs_dir: Path) -> list[tuple[str, bytes]]:
    """Every stored output under a run's ``outputs/`` directory, as (member name, content).

    Only regular files at a path of the layout are taken. A symbolic link (to a file or a
    directory), a special file or any other file is refused. Directories without an output
    in them (the output directory of an attempt that left nothing) hold nothing to archive.
    """
    if outputs_dir.is_symlink() or not outputs_dir.is_dir():
        raise ArchiveError(f"{outputs_dir} is not a directory")
    members: list[tuple[str, bytes]] = []
    for current, directories, files in os.walk(outputs_dir):
        here = Path(current)
        for name in directories:
            if (here / name).is_symlink():
                raise ArchiveError(f"{here / name} is a symbolic link")
        for name in files:
            path = here / name
            member = f"{OUTPUTS}/{path.relative_to(outputs_dir).as_posix()}"
            mode = path.lstat().st_mode
            if stat.S_ISLNK(mode):
                raise ArchiveError(f"{path} is a symbolic link")
            if not stat.S_ISREG(mode):
                raise ArchiveError(f"{path} is not a regular file")
            parse_member_name(member)
            try:
                data = read_regular_file(path, limit=MEMBER_LIMIT)
            except FileReadError as exc:
                raise ArchiveError(str(exc)) from exc
            if data is None:
                raise ArchiveError(f"{path} disappeared while the outputs were read")
            members.append((member, data))
    return members


def pack_outputs(outputs_dir: Path) -> bytes:
    """The archive of a run's ``outputs/`` directory."""
    return pack(collect_outputs(outputs_dir))


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------


def _kind(info: tarfile.TarInfo) -> str | None:
    """Why ``info`` is not a regular file, or None if it is one."""
    if info.type == tarfile.REGTYPE:
        return None
    if info.issym():
        return "is a symbolic link"
    if info.islnk():
        return "is a hard link"
    if info.isdir():
        return "is a directory"
    if info.isfifo() or info.ischr() or info.isblk():
        return "is a special file"
    return f"has type {info.type!r}, not a regular file"


def _fixed_form_problem(data: bytes, members: list[tuple[str, int]]) -> str | None:
    """How ``data`` departs from what :func:`pack` writes for ``members`` (name, size), if it does.

    Every header, the zeros that pad each member's content, the order of the names and the
    trailer are compared in place; the contents themselves are what the members hold.
    """
    names = [name for name, _ in members]
    if names != sorted(names):
        return "the members are not sorted by name"
    offset = 0
    for name, size in members:
        if data[offset : offset + BLOCK_BYTES] != header(name, size):
            return f"the header of member {_shown(name)} is not the fixed one"
        offset += BLOCK_BYTES + size
        padding = -size % BLOCK_BYTES
        if data[offset : offset + padding] != bytes(padding):
            return f"the content of member {_shown(name)} is not padded with zeros"
        offset += padding
    end = offset + 2 * BLOCK_BYTES
    end += -end % RECORD_BYTES
    if len(data) != end or data[offset:] != bytes(end - offset):
        return "the archive does not end with the fixed trailer of zeros"
    return None


def unpack(data: bytes) -> list[tuple[AttemptKey, bytes]]:
    """The members of an archive in the fixed form, as (attempt, content), in archive order.

    Refuses, naming the member and why: anything but a regular file, a name that is no
    stored output, a name twice, a member beyond :data:`MEMBER_LIMIT`; and any archive that
    is not exactly what :func:`pack` writes for these members (other metadata, another
    order, an extended header, compression, trailing bytes).
    """
    members: list[tuple[str, int]] = []
    seen: set[str] = set()
    try:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as archive:
            for info in archive:
                reason = _kind(info)
                if reason is not None:
                    raise ArchiveError(f"member {_shown(info.name)} {reason}")
                parse_member_name(info.name)
                if info.name in seen:
                    raise ArchiveError(
                        f"member {_shown(info.name)} is in the archive more than once"
                    )
                seen.add(info.name)
                if info.size > MEMBER_LIMIT:
                    raise ArchiveError(
                        f"member {_shown(info.name)} is larger than {MEMBER_LIMIT} bytes"
                    )
                members.append((info.name, info.size))
    except (tarfile.TarError, EOFError) as exc:
        raise ArchiveError(f"not a readable uncompressed tar archive ({exc})") from exc
    problem = _fixed_form_problem(data, members)
    if problem is not None:
        raise ArchiveError(
            f"the archive is not in the fixed form this harness writes ({problem}): it was not "
            "written by pack()"
        )
    unpacked: list[tuple[AttemptKey, bytes]] = []
    offset = 0
    for name, size in members:
        start = offset + BLOCK_BYTES
        unpacked.append((parse_member_name(name), data[start : start + size]))
        offset = start + size + (-size % BLOCK_BYTES)
    return unpacked


def read_archive(path: Path, expected_sha256: str) -> list[tuple[AttemptKey, bytes]]:
    """The members of the archive at ``path``, whose SHA-256 must be ``expected_sha256``.

    The hash is compared before anything is parsed, on the very bytes then parsed. Only a
    regular file is read: a symbolic link in its place is refused, whatever it leads to.
    """
    try:
        if stat.S_ISLNK(path.lstat().st_mode):
            raise ArchiveError(f"{path} is not a regular file but a symbolic link")
    except FileNotFoundError:
        raise ArchiveError(f"archive not found: {path}") from None
    except OSError as exc:
        raise ArchiveError(f"{path} cannot be examined: {exc}") from exc
    try:
        data = read_regular_file(path, limit=ARCHIVE_LIMIT)
    except FileReadError as exc:
        raise ArchiveError(str(exc)) from exc
    if data is None:
        raise ArchiveError(f"archive not found: {path}")
    digest = sha256_bytes(data)
    if digest != expected_sha256:
        raise ArchiveError(
            f"{path} hashes to {digest}, but the golden run pins {expected_sha256}: it is not "
            "the archive the golden run was frozen with"
        )
    return unpack(data)


def extract_outputs(path: Path, expected_sha256: str, run_dir: Path) -> list[AttemptKey]:
    """Write the members of the archive at ``path`` into ``run_dir/outputs``, which must not exist.

    Every member is read and checked before the first file is written. Each file goes to
    the path the run layout gives its attempt, never to a path taken from the archive.
    """
    layout = RunLayout(run_dir)
    if layout.outputs.exists() or layout.outputs.is_symlink():
        raise ArchiveError(f"{layout.outputs} already exists")
    members = read_archive(path, expected_sha256)
    for key, data in members:
        target = layout.result_file(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as handle:
            handle.write(data)
    return [key for key, _ in members]
