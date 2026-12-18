"""Strict reading of run files: every failure is a typed error that never quotes the file."""

from __future__ import annotations

import os
import time
import tracemalloc
from pathlib import Path

import pytest
from pydantic import BaseModel, ConfigDict, ValidationError

from docularity.canonical import sha256_bytes
from docularity.jsonl import (
    MAX_RECORD_BYTES,
    FileReadError,
    JsonlError,
    append_record,
    describe_error,
    lines_not_as_written,
    read_records,
    read_regular_file,
    sha256_regular_file,
    validation_problem,
)

SENTINEL = "SENTINEL-77aa88bb99cc"

needs_permissions = pytest.mark.skipif(
    os.geteuid() == 0, reason="permission bits do not stop root from reading"
)


class Item(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    count: int


def test_records_are_read_in_order(tmp_path: Path) -> None:
    path = tmp_path / "items.jsonl"
    path.write_bytes(b'{"name":"a","count":1}\n{"name":"b","count":2}\n')
    assert read_records(path, Item) == [Item(name="a", count=1), Item(name="b", count=2)]


def test_a_missing_file_is_empty(tmp_path: Path) -> None:
    assert read_records(tmp_path / "absent.jsonl", Item) == []


def test_an_empty_file_is_empty(tmp_path: Path) -> None:
    path = tmp_path / "items.jsonl"
    path.write_bytes(b"")
    assert read_records(path, Item) == []


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        (b'{"name":"a","count":1}', "last line is incomplete"),
        (b'{"name":"a","count":1}\n\n', ":2: blank line"),
        (b'{"name":"a","count":1}\n{"name":"b"}\n', ":2: invalid record: count: Field required"),
    ],
    ids=["torn-tail", "blank-line", "invalid-record"],
)
def test_corrupt_files_are_refused(tmp_path: Path, content: bytes, expected: str) -> None:
    path = tmp_path / "items.jsonl"
    path.write_bytes(content)
    with pytest.raises(JsonlError, match=expected):
        read_records(path, Item)


@pytest.mark.parametrize(
    "line",
    [
        f'{{"name":"a","count":1,"token":"{SENTINEL}"}}'.encode(),
        f'{{"name":"a","count":"{SENTINEL}"}}'.encode(),
        b'{"name":"\xff' + SENTINEL.encode() + b'","count":1}',
        f"-----BEGIN FAKE KEY----- {SENTINEL}".encode(),
    ],
    ids=["extra-field", "wrong-type", "not-utf8", "not-json"],
)
def test_an_invalid_record_is_described_without_its_content(tmp_path: Path, line: bytes) -> None:
    path = tmp_path / "items.jsonl"
    path.write_bytes(line + b"\n")
    with pytest.raises(JsonlError, match=r":1: invalid record: ") as caught:
        read_records(path, Item)
    assert SENTINEL not in str(caught.value)


def test_a_directory_is_not_a_record_file(tmp_path: Path) -> None:
    (tmp_path / "items.jsonl").mkdir()
    with pytest.raises(JsonlError, match="is not a regular file"):
        read_records(tmp_path / "items.jsonl", Item)


def test_a_fifo_is_refused_without_blocking(tmp_path: Path) -> None:
    path = tmp_path / "items.jsonl"
    os.mkfifo(path)
    with pytest.raises(JsonlError, match="is not a regular file"):
        read_records(path, Item)


@needs_permissions
def test_an_unreadable_file_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "items.jsonl"
    path.write_bytes(b'{"name":"a","count":1}\n')
    path.chmod(0)
    try:
        with pytest.raises(JsonlError, match="Permission denied"):
            read_records(path, Item)
    finally:
        path.chmod(0o644)


def test_a_nul_byte_in_the_path_is_refused(tmp_path: Path) -> None:
    with pytest.raises(JsonlError, match="cannot be read"):
        read_records(tmp_path / f"items{chr(0)}.jsonl", Item)


def test_a_link_to_a_regular_file_is_followed(tmp_path: Path) -> None:
    real = tmp_path / "real.jsonl"
    real.write_bytes(b'{"name":"a","count":1}\n')
    link = tmp_path / "link.jsonl"
    link.symlink_to(real)
    assert read_records(link, Item) == [Item(name="a", count=1)]


def test_regular_files_are_read_and_hashed(tmp_path: Path) -> None:
    path = tmp_path / "data.bin"
    path.write_bytes(b"\x00payload\xff" * 1000)
    assert read_regular_file(path) == b"\x00payload\xff" * 1000
    assert sha256_regular_file(path) == sha256_bytes(b"\x00payload\xff" * 1000)
    assert read_regular_file(tmp_path / "absent") is None
    assert sha256_regular_file(tmp_path / "absent") is None
    with pytest.raises(FileReadError, match="is not a regular file"):
        sha256_regular_file(tmp_path)


def test_validation_problems_name_the_location_and_reason_only() -> None:
    with pytest.raises(ValidationError) as caught:
        Item.model_validate({"name": SENTINEL, "count": SENTINEL, "extra": SENTINEL})
    problem = validation_problem(caught.value)
    assert problem == (
        "count: Input should be a valid integer, unable to parse string as an integer (+1 more)"
    )
    assert SENTINEL not in problem
    assert SENTINEL not in describe_error(caught.value)


def test_undecodable_bytes_are_described_by_position() -> None:
    with pytest.raises(UnicodeDecodeError) as caught:
        (b"ok" + SENTINEL.encode() + b"\xff").decode("utf-8")
    assert describe_error(caught.value) == f"not valid UTF-8 (byte {2 + len(SENTINEL)})"


# ---------------------------------------------------------------------------
# Size: a file of any size in place of a run file is refused, not read
# ---------------------------------------------------------------------------

#: Eight tebibytes: under the 16 TiB at which ext4 refuses a file. As a sparse file it takes no
#: space and would take hours to read.
HUGE = 1 << 43


def sparse_file(path: Path, size: int = HUGE) -> Path:
    with path.open("wb") as handle:
        handle.truncate(size)
    return path


def test_a_file_at_the_limit_is_read_and_one_byte_more_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "data.bin"
    path.write_bytes(b"x" * 10)
    assert read_regular_file(path, limit=10) == b"x" * 10
    assert sha256_regular_file(path, limit=10) == sha256_bytes(b"x" * 10)
    with pytest.raises(FileReadError, match="is larger than 9 bytes"):
        read_regular_file(path, limit=9)
    with pytest.raises(FileReadError, match="is larger than 9 bytes"):
        sha256_regular_file(path, limit=9)


def test_a_huge_file_is_refused_before_it_is_read_or_hashed(tmp_path: Path) -> None:
    path = sparse_file(tmp_path / "huge.json")
    started = time.process_time()
    with pytest.raises(FileReadError, match="is larger than"):
        read_regular_file(path)
    with pytest.raises(FileReadError, match="is larger than"):
        sha256_regular_file(path)
    assert time.process_time() - started < 1.0


def test_reading_a_small_file_does_not_reserve_the_limit(tmp_path: Path) -> None:
    path = tmp_path / "small.json"
    path.write_bytes(b"{}")
    tracemalloc.start()
    try:
        assert read_regular_file(path) == b"{}"
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert peak < 4 * 1024 * 1024, f"reading two bytes peaked at {peak} bytes"


def test_a_huge_file_in_place_of_a_log_is_refused_after_one_record_of_reading(
    tmp_path: Path,
) -> None:
    path = sparse_file(tmp_path / "items.jsonl")
    started = time.process_time()
    tracemalloc.start()
    try:
        with pytest.raises(JsonlError, match=f":1: record is larger than {MAX_RECORD_BYTES} bytes"):
            read_records(path, Item)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert time.process_time() - started < 2.0
    assert peak < 16 * 1024 * 1024, f"refusing the file peaked at {peak} bytes"


def test_a_record_at_the_limit_is_read_and_one_byte_more_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "items.jsonl"
    frame = len(b'{"name":"","count":1}\n')
    fits = "n" * (MAX_RECORD_BYTES - frame)
    path.write_bytes(b'{"name":"a","count":1}\n' + f'{{"name":"{fits}","count":1}}\n'.encode())
    assert [item.name for item in read_records(path, Item)] == ["a", fits]
    path.write_bytes(b'{"name":"a","count":1}\n' + f'{{"name":"{fits}n","count":1}}\n'.encode())
    with pytest.raises(JsonlError, match=":2: record is larger than"):
        read_records(path, Item)


def test_a_torn_tail_after_good_records_is_still_reported(tmp_path: Path) -> None:
    path = tmp_path / "items.jsonl"
    path.write_bytes(b'{"name":"a","count":1}\n{"name":"b","cou')
    with pytest.raises(JsonlError, match="last line is incomplete"):
        read_records(path, Item)


# ---------------------------------------------------------------------------
# The one way a record is written
# ---------------------------------------------------------------------------


def test_records_as_written_have_no_other_form(tmp_path: Path) -> None:
    path = tmp_path / "items.jsonl"
    for item in (Item(name="a", count=1), Item(name="ä", count=2)):
        append_record(path, item)
    assert lines_not_as_written(path, Item) == []
    assert lines_not_as_written(tmp_path / "missing.jsonl", Item) == []


@pytest.mark.parametrize(
    "line",
    [
        b'{"count":1,"name":"a","name":"a"}',
        b'{"count":"1","name":"a"}',
        b'{"name":"a","count":1}',
        b'{"count": 1, "name": "a"}',
        b'{"count":1,"name":"\\u0061"}',
        b'{"count":1,"name":"a"}\r',
    ],
    ids=[
        "repeated key",
        "number as text",
        "another key order",
        "spaces",
        "escape",
        "carriage return",
    ],
)
def test_a_record_in_any_other_form_is_named_by_its_line(tmp_path: Path, line: bytes) -> None:
    path = tmp_path / "items.jsonl"
    path.write_bytes(b'{"count":1,"name":"a"}\n' + line + b"\n")
    assert [item.count for item in read_records(path, Item)] == [1, 1]
    assert lines_not_as_written(path, Item) == [2]


def test_lines_that_do_not_parse_are_left_to_the_reader(tmp_path: Path) -> None:
    path = tmp_path / "items.jsonl"
    path.write_bytes(b'{"count":1,"name":"a"}\nnot json\n')
    assert lines_not_as_written(path, Item) == []
    with pytest.raises(JsonlError, match=":2: invalid record"):
        read_records(path, Item)
