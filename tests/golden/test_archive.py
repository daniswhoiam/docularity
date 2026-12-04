"""The archive of a run's engine outputs (WP9, decision D7; ADR 0033).

Packing is deterministic: the bytes depend on the names and contents of the stored files
alone, never on their order on disk, their times, modes or owners. Reading refuses an archive
whose SHA-256 is not the pinned one, and any member that is not a regular file at a path of
the run layout, before anything is written.
"""

from __future__ import annotations

import gzip
import hashlib
import io
import os
import shutil
import subprocess
import tarfile
import tracemalloc
from collections.abc import Callable
from pathlib import Path

import pytest

import support.golden_archive as golden_archive
from docularity.jsonl import MAX_DOCUMENT_BYTES
from docularity.runner.attempts import AttemptKey
from support.golden_archive import (
    ARCHIVE_LIMIT,
    MEMBER_LIMIT,
    RECORD_BYTES,
    ArchiveError,
    collect_outputs,
    extract_outputs,
    header,
    member_name,
    pack,
    pack_outputs,
    parse_member_name,
    read_archive,
    unpack,
)

KEY = AttemptKey("engine-a", "default", "prose-000-python-docx", 0)
NAME = "outputs/engine-a/default/prose-000-python-docx/rep-0/result.json"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_tree(root: Path, files: dict[str, bytes]) -> Path:
    """A run directory under ``root`` whose ``outputs/`` holds ``files`` (archive names)."""
    for name, data in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return root / "outputs"


FILES: dict[str, bytes] = {
    NAME: b'{"schema_version": "1"}\n',
    "outputs/engine-a/default/prose-001-libreoffice/rep-0/result.json": b"x" * 700,
    "outputs/engine-b/default/prose-000-python-docx/rep-0/result.json": b"",
    "outputs/engine-b/default/prose-000-python-docx/rep-1/result.json": "äß\n".encode(),
}


# ---------------------------------------------------------------------------
# The fixed form
# ---------------------------------------------------------------------------


def expected_header(name: bytes, size: int) -> bytes:
    """A ustar header block written out field by field from the POSIX table
    (POSIX.1-2017, pax, "ustar Interchange Format"), independently of the packer."""
    fields = [
        name.ljust(100, b"\0"),  # name
        b"0000644\0",  # mode
        b"0000000\0",  # uid
        b"0000000\0",  # gid
        f"{size:011o}".encode() + b"\0",  # size
        b"00000000000\0",  # mtime
        b" " * 8,  # chksum, counted as spaces
        b"0",  # typeflag: regular file
        b"\0" * 100,  # linkname
        b"ustar\0",  # magic
        b"00",  # version
        b"\0" * 32,  # uname
        b"\0" * 32,  # gname
        b"\0" * 8,  # devmajor, empty: no device
        b"\0" * 8,  # devminor
        b"\0" * 155,  # prefix
        b"\0" * 12,  # to the end of the block
    ]
    block = b"".join(fields)
    assert len(block) == 512
    checksum = f"{sum(block):06o}".encode() + b"\0 "
    return block[:148] + checksum + block[156:]


def test_one_member_is_written_exactly_as_the_ustar_format_says() -> None:
    data = b"{}\n"
    archive = pack([(NAME, data)])
    member = expected_header(NAME.encode(), len(data)) + data + b"\0" * 509
    end = b"\0" * 1024
    assert archive == (member + end).ljust(RECORD_BYTES, b"\0")


def test_a_known_archive_keeps_its_hash() -> None:
    """Pinned so that any change to the bytes the packer writes shows here first."""
    archive = pack(list(FILES.items()))
    assert len(archive) % RECORD_BYTES == 0
    assert sha256(archive) == KNOWN_SHA256


KNOWN_SHA256 = "61430968d1c5fdf869d009b7df72dbe44b6aa243f856e05e0b310e535c1e841d"


def test_members_are_sorted_by_name_whatever_order_they_come_in() -> None:
    forward = pack(list(FILES.items()))
    backward = pack(list(reversed(FILES.items())))
    assert forward == backward
    with tarfile.open(fileobj=io.BytesIO(forward), mode="r:") as archive:
        assert archive.getnames() == sorted(FILES)


def test_the_standard_reader_sees_regular_files_with_fixed_metadata() -> None:
    with tarfile.open(fileobj=io.BytesIO(pack(list(FILES.items()))), mode="r:") as archive:
        members = archive.getmembers()
        assert [member.name for member in members] == sorted(FILES)
        for member in members:
            assert member.type == tarfile.REGTYPE
            assert (member.mode, member.uid, member.gid, member.mtime) == (0o644, 0, 0, 0)
            assert (member.uname, member.gname, member.pax_headers) == ("", "", {})
            handle = archive.extractfile(member)
            assert handle is not None
            assert handle.read() == FILES[member.name]


def test_a_long_name_is_split_into_prefix_and_name() -> None:
    doc_id = "d" * 64
    name = f"outputs/{'e' * 64}/{'c' * 64}/{doc_id}/rep-12/result.json"
    archive = pack([(name, b"abc")])
    assert archive[345 : 345 + 155].rstrip(b"\0") == f"outputs/{'e' * 64}/{'c' * 64}".encode()
    assert archive[:100].rstrip(b"\0") == f"{doc_id}/rep-12/result.json".encode()
    assert unpack(archive) == [(parse_member_name(name), b"abc")]


def test_the_standard_library_writer_gives_the_same_bytes_with_the_same_metadata() -> None:
    """A second writer, given the fixed metadata, writes exactly what the packer writes."""
    long_name = f"outputs/{'e' * 64}/{'c' * 64}/{'d' * 64}/rep-12/result.json"
    files = {**FILES, long_name: b"abc"}
    written = foreign_archive(both(*(regular(name, files[name]) for name in sorted(files))))
    assert written == pack(list(files.items()))


def test_a_name_too_long_for_the_header_is_refused() -> None:
    """No name of the layout is this long (at most 228 bytes, which always split); the
    header still refuses one rather than cut it."""
    with pytest.raises(ArchiveError, match="too long"):
        header(f"{'p' * 150}/{'n' * 101}", 0)
    with pytest.raises(ArchiveError, match="too long"):
        header(f"{'p' * 156}/{'n' * 10}", 0)


def test_an_empty_set_of_outputs_is_an_empty_archive() -> None:
    assert pack([]) == b"\0" * RECORD_BYTES


def test_a_name_twice_is_refused() -> None:
    with pytest.raises(ArchiveError, match="more than once"):
        pack([(NAME, b"a"), (NAME, b"b")])


def test_a_name_outside_the_layout_is_refused_when_packing() -> None:
    with pytest.raises(ArchiveError, match="not a stored output"):
        pack([("outputs/engine-a/default/doc/rep-0/other.json", b"a")])


# ---------------------------------------------------------------------------
# Member names
# ---------------------------------------------------------------------------


def test_a_member_name_is_the_run_layout_of_an_attempt() -> None:
    assert member_name(KEY) == NAME
    assert parse_member_name(NAME) == KEY


@pytest.mark.parametrize(
    ("name", "reason"),
    [
        ("/outputs/engine-a/default/doc/rep-0/result.json", "absolute"),
        ("outputs/../outputs/engine-a/default/doc/rep-0/result.json", r"\.\."),
        ("outputs/engine-a/default/../../../etc/rep-0/result.json", r"\.\."),
        ("../result.json", r"\.\."),
        ("outputs/engine-a/default/doc/rep-0/other.json", "not a stored output"),
        ("inputs/doc/input.docx", "not a stored output"),
        ("outputs/engine-a/default/doc/rep-0/result.json/", "not a stored output"),
        ("./outputs/engine-a/default/doc/rep-0/result.json", "not a stored output"),
        ("outputs/engine-a//default/doc/rep-0/result.json", "not a stored output"),
        ("outputs/Engine/default/doc/rep-0/result.json", "not a stored output"),
        ("outputs/engine-a/default/doc/rep-01/result.json", "not a stored output"),
        ("outputs/engine-a/default/doc/rep-x/result.json", "not a stored output"),
        ("outputs/engine-a/default/doé/rep-0/result.json", "not a stored output"),
        ("outputs/engine-a/default/doc\\x/rep-0/result.json", "not a stored output"),
        (f"outputs/{'e' * 65}/default/doc/rep-0/result.json", "not a stored output"),
        ("outputs/-engine/default/doc/rep-0/result.json", "not a stored output"),
    ],
)
def test_a_name_that_is_no_stored_output_is_refused(name: str, reason: str) -> None:
    with pytest.raises(ArchiveError, match=reason):
        parse_member_name(name)


# ---------------------------------------------------------------------------
# Packing a run's outputs directory
# ---------------------------------------------------------------------------


def test_packing_depends_on_names_and_contents_only(tmp_path: Path) -> None:
    first = write_tree(tmp_path / "first", FILES)
    # The same files, created in the other order, with other times and modes.
    second = write_tree(tmp_path / "second", dict(reversed(FILES.items())))
    for index, path in enumerate(sorted(p for p in second.rglob("*") if p.is_file())):
        path.chmod(0o600 if index % 2 else 0o755)
        os.utime(path, (1_000_000_000 + index, 1_700_000_000 + index))
    (second / "engine-b").chmod(0o700)
    assert pack_outputs(first) == pack_outputs(second) == pack(list(FILES.items()))


def test_packing_twice_gives_the_same_bytes(tmp_path: Path) -> None:
    outputs = write_tree(tmp_path, FILES)
    assert pack_outputs(outputs) == pack_outputs(outputs)


def test_collecting_reads_every_stored_output(tmp_path: Path) -> None:
    outputs = write_tree(tmp_path, FILES)
    (outputs / "engine-a" / "default" / "empty-dir" / "rep-0").mkdir(parents=True)
    assert sorted(collect_outputs(outputs)) == sorted(FILES.items())


def test_a_symbolic_link_among_the_outputs_is_refused(tmp_path: Path) -> None:
    outputs = write_tree(tmp_path, FILES)
    link = outputs / "engine-a" / "default" / "prose-002-python-docx" / "rep-0" / "result.json"
    link.parent.mkdir(parents=True)
    link.symlink_to(tmp_path / NAME)
    with pytest.raises(ArchiveError, match="symbolic link"):
        pack_outputs(outputs)


def test_a_linked_directory_among_the_outputs_is_refused(tmp_path: Path) -> None:
    outputs = write_tree(tmp_path, FILES)
    (outputs / "engine-c").symlink_to(outputs / "engine-a", target_is_directory=True)
    with pytest.raises(ArchiveError, match="symbolic link"):
        pack_outputs(outputs)


def test_a_stray_file_among_the_outputs_is_refused(tmp_path: Path) -> None:
    outputs = write_tree(tmp_path, FILES)
    (outputs / "engine-a" / "default" / "notes.txt").write_bytes(b"x")
    with pytest.raises(ArchiveError, match="not a stored output"):
        pack_outputs(outputs)


def test_a_special_file_among_the_outputs_is_refused(tmp_path: Path) -> None:
    outputs = write_tree(tmp_path, FILES)
    fifo = outputs / "engine-a" / "default" / "prose-003-python-docx" / "rep-0" / "result.json"
    fifo.parent.mkdir(parents=True)
    os.mkfifo(fifo)
    with pytest.raises(ArchiveError, match="not a regular file"):
        pack_outputs(outputs)


def test_a_missing_outputs_directory_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ArchiveError, match="not a directory"):
        pack_outputs(tmp_path / "outputs")


# ---------------------------------------------------------------------------
# Reading an archive back
# ---------------------------------------------------------------------------


def stored(tmp_path: Path, data: bytes) -> Path:
    path = tmp_path / "outputs.tar"
    path.write_bytes(data)
    return path


def test_reading_returns_every_member_in_order(tmp_path: Path) -> None:
    data = pack(list(FILES.items()))
    members = read_archive(stored(tmp_path, data), sha256(data))
    assert members == [(parse_member_name(name), FILES[name]) for name in sorted(FILES)]


def test_an_archive_with_another_hash_is_refused_before_it_is_read(tmp_path: Path) -> None:
    data = bytearray(pack(list(FILES.items())))
    pinned = sha256(bytes(data))
    data[600] ^= 0x01  # one bit of the first member's content
    path = stored(tmp_path, bytes(data))
    with pytest.raises(ArchiveError, match=f"hashes to {sha256(bytes(data))}.*pins {pinned}"):
        read_archive(path, pinned)


def test_a_symbolic_link_in_place_of_the_archive_is_refused(tmp_path: Path) -> None:
    """Only a regular file is an archive, even a link to the right one (audit finding G7)."""
    data = pack(list(FILES.items()))
    link = tmp_path / "link.tar"
    link.symlink_to(stored(tmp_path, data))
    with pytest.raises(ArchiveError, match="not a regular file"):
        read_archive(link, sha256(data))


def test_a_directory_in_place_of_the_archive_is_refused(tmp_path: Path) -> None:
    (tmp_path / "outputs.tar").mkdir()
    with pytest.raises(ArchiveError, match="not a regular file"):
        read_archive(tmp_path / "outputs.tar", sha256(b""))


def test_the_archive_limit_is_the_bound_of_every_run_file() -> None:
    """A golden run is small by design (the S1 archive has 28 MB); audit finding G6."""
    assert ARCHIVE_LIMIT == MAX_DOCUMENT_BYTES == 256 * 1024 * 1024


def test_an_archive_beyond_the_limit_is_refused_before_it_is_read(tmp_path: Path) -> None:
    path = tmp_path / "outputs.tar"
    with path.open("wb") as handle:  # sparse: no disk is spent on the zeros
        handle.seek(ARCHIVE_LIMIT)
        handle.write(b"\0")
    with pytest.raises(ArchiveError, match="larger than"):
        read_archive(path, "0" * 64)


def test_reading_holds_about_twice_the_archive_in_memory(tmp_path: Path) -> None:
    """The bytes read and the members returned; no second archive is built to compare."""
    files = {
        f"outputs/engine-a/default/doc-{index:03d}/rep-0/result.json": bytes([index]) * 200_000
        for index in range(20)
    }
    data = pack(list(files.items()))
    path = stored(tmp_path, data)
    digest = sha256(data)
    tracemalloc.start()
    try:
        members = read_archive(path, digest)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert len(members) == len(files)
    assert peak < 2.5 * len(data), f"peak {peak} for an archive of {len(data)} bytes"


def test_a_missing_archive_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ArchiveError, match="not found"):
        read_archive(tmp_path / "outputs.tar", sha256(b""))


def foreign_archive(
    add: Callable[[tarfile.TarFile], None], *, fmt: int = tarfile.USTAR_FORMAT
) -> bytes:
    """An archive written by the standard library's writer, not by :func:`pack`."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w", format=fmt) as archive:
        add(archive)
    return buffer.getvalue()


def regular(name: str, data: bytes, **fields: object) -> Callable[[tarfile.TarFile], None]:
    def add(archive: tarfile.TarFile) -> None:
        info = tarfile.TarInfo(name)
        info.size = len(data)
        info.mode = 0o644
        for field, value in fields.items():
            setattr(info, field, value)
        archive.addfile(info, io.BytesIO(data))

    return add


def special(name: str, kind: bytes, linkname: str = "") -> Callable[[tarfile.TarFile], None]:
    def add(archive: tarfile.TarFile) -> None:
        info = tarfile.TarInfo(name)
        info.type = kind
        info.linkname = linkname
        archive.addfile(info)

    return add


def both(
    *adds: Callable[[tarfile.TarFile], None],
) -> Callable[[tarfile.TarFile], None]:
    def add(archive: tarfile.TarFile) -> None:
        for one in adds:
            one(archive)

    return add


@pytest.mark.parametrize(
    ("data", "reason"),
    [
        (foreign_archive(regular("/etc/result.json", b"x")), "absolute"),
        (
            foreign_archive(regular("outputs/../../evil/rep-0/result.json", b"x")),
            r"\.\.",
        ),
        (foreign_archive(regular("outputs/engine-a/notes.txt", b"x")), "not a stored output"),
        (foreign_archive(special(NAME, tarfile.SYMTYPE, "/etc/passwd")), "symbolic link"),
        (
            foreign_archive(
                both(
                    regular("outputs/engine-a/default/doc/rep-0/result.json", b"x"),
                    special(
                        NAME, tarfile.LNKTYPE, "outputs/engine-a/default/doc/rep-0/result.json"
                    ),
                )
            ),
            "hard link",
        ),
        (foreign_archive(special("outputs/engine-a/default", tarfile.DIRTYPE)), "directory"),
        (foreign_archive(special(NAME, tarfile.FIFOTYPE)), "special file"),
        (foreign_archive(special(NAME, tarfile.CHRTYPE)), "special file"),
        (foreign_archive(special(NAME, tarfile.BLKTYPE)), "special file"),
        (foreign_archive(regular(NAME, b"x", type=tarfile.CONTTYPE)), "not a regular file"),
        (
            foreign_archive(both(regular(NAME, b"a"), regular(NAME, b"b"))),
            "more than once",
        ),
    ],
)
def test_an_unsafe_member_is_refused(data: bytes, reason: str, tmp_path: Path) -> None:
    with pytest.raises(ArchiveError, match=reason):
        read_archive(stored(tmp_path, data), sha256(data))


@pytest.mark.parametrize(
    "fields",
    [
        {"mtime": 1_700_000_000},
        {"mode": 0o755},
        {"uid": 501},
        {"gid": 20},
        {"uname": "someone"},
        {"gname": "staff"},
    ],
)
def test_metadata_other_than_the_fixed_form_is_refused(
    fields: dict[str, object], tmp_path: Path
) -> None:
    data = foreign_archive(regular(NAME, b"{}\n", **fields))
    with pytest.raises(ArchiveError, match="fixed form"):
        read_archive(stored(tmp_path, data), sha256(data))


def test_an_extended_header_is_refused(tmp_path: Path) -> None:
    data = foreign_archive(
        regular(NAME, b"{}\n", pax_headers={"comment": "x"}), fmt=tarfile.PAX_FORMAT
    )
    with pytest.raises(ArchiveError, match="fixed form"):
        read_archive(stored(tmp_path, data), sha256(data))


def test_members_out_of_order_are_refused(tmp_path: Path) -> None:
    names = sorted(FILES, reverse=True)
    data = foreign_archive(both(*(regular(name, FILES[name]) for name in names)))
    with pytest.raises(ArchiveError, match="fixed form"):
        read_archive(stored(tmp_path, data), sha256(data))


def test_a_compressed_archive_is_refused(tmp_path: Path) -> None:
    data = gzip.compress(pack(list(FILES.items())), mtime=0)
    with pytest.raises(ArchiveError, match="uncompressed tar"):
        read_archive(stored(tmp_path, data), sha256(data))


@pytest.mark.parametrize(
    "data",
    [b"", b"not an archive at all" * 40, pack(list(FILES.items()))[:700]],
    ids=["empty", "garbage", "truncated"],
)
def test_bytes_that_are_no_archive_are_refused(data: bytes, tmp_path: Path) -> None:
    with pytest.raises(ArchiveError):
        read_archive(stored(tmp_path, data), sha256(data))


def test_a_member_beyond_the_size_limit_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(golden_archive, "MEMBER_LIMIT", 10)
    assert MEMBER_LIMIT > 10
    with pytest.raises(ArchiveError, match="larger than"):
        unpack(pack([(NAME, b"x" * 11)]))


# ---------------------------------------------------------------------------
# Extracting into a run directory
# ---------------------------------------------------------------------------


def test_extracting_recreates_the_outputs_directory(tmp_path: Path) -> None:
    source = write_tree(tmp_path / "source", FILES)
    data = pack_outputs(source)
    archive = stored(tmp_path, data)
    keys = extract_outputs(archive, sha256(data), tmp_path / "run")
    assert keys == [parse_member_name(name) for name in sorted(FILES)]
    for name, content in FILES.items():
        assert (tmp_path / "run" / name).read_bytes() == content
    assert pack_outputs(tmp_path / "run" / "outputs") == data


def test_extracting_over_existing_outputs_is_refused(tmp_path: Path) -> None:
    data = pack(list(FILES.items()))
    archive = stored(tmp_path, data)
    (tmp_path / "run" / "outputs").mkdir(parents=True)
    with pytest.raises(ArchiveError, match="already"):
        extract_outputs(archive, sha256(data), tmp_path / "run")


def test_extracting_a_tampered_archive_writes_nothing(tmp_path: Path) -> None:
    data = pack(list(FILES.items()))
    archive = stored(tmp_path, data[:-1] + b"\x01")
    with pytest.raises(ArchiveError, match="hashes to"):
        extract_outputs(archive, sha256(data), tmp_path / "run")
    assert not (tmp_path / "run").exists()


def test_an_unsafe_archive_writes_nothing(tmp_path: Path) -> None:
    data = foreign_archive(both(regular(NAME, b"{}\n"), regular("/tmp/evil", b"x")))
    archive = stored(tmp_path, data)
    with pytest.raises(ArchiveError, match="absolute"):
        extract_outputs(archive, sha256(data), tmp_path / "run")
    assert not (tmp_path / "run").exists()


@pytest.mark.skipif(shutil.which("tar") is None, reason="no tar program on this machine")
def test_the_system_tar_lists_the_archive(tmp_path: Path) -> None:
    archive = stored(tmp_path, pack(list(FILES.items())))
    listed = subprocess.run(
        ["tar", "-tf", str(archive)], capture_output=True, check=True, text=True
    ).stdout.splitlines()
    assert listed == sorted(FILES)
