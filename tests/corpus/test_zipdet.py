"""Tests for deterministic ZIP repacking."""

from __future__ import annotations

import io
import zipfile

import docx
import pytest

from docularity.canonical import sha256_bytes
from docularity.corpus.zipdet import (
    FIXED_CREATE_SYSTEM,
    FIXED_DATE_TIME,
    FIXED_EXTERNAL_ATTR,
    repack,
)


def _zip(
    entries: list[tuple[str, bytes]], *, date_time: tuple[int, int, int, int, int, int]
) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries:
            info = zipfile.ZipInfo(name, date_time=date_time)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o755 << 16
            info.extra = b"\x55\x54\x05\x00\x01\x00\x00\x00\x00"
            archive.writestr(info, data)
        archive.comment = b"made somewhere"
    return buffer.getvalue()


ENTRIES = [("[Content_Types].xml", b"<Types/>"), ("word/document.xml", b"<w:document/>" * 50)]
PINNED_SHA256 = "821b70b1cc560846bd39c884cdb6f49d904327ed0c3b54ea49ded3ff7aeb230f"


def test_repack_is_idempotent_and_byte_identical() -> None:
    original = _zip(ENTRIES, date_time=(2024, 5, 6, 7, 8, 10))
    once = repack(original)
    assert repack(original) == once
    assert repack(once) == once


def test_repack_removes_every_host_and_time_dependent_field() -> None:
    a = repack(_zip(ENTRIES, date_time=(2024, 5, 6, 7, 8, 10)))
    b = repack(_zip(ENTRIES, date_time=(2031, 12, 30, 23, 59, 58)))
    assert a == b
    with zipfile.ZipFile(io.BytesIO(a)) as archive:
        assert archive.comment == b""
        for info in archive.infolist():
            assert info.date_time == FIXED_DATE_TIME
            assert info.compress_type == zipfile.ZIP_STORED
            assert info.create_system == FIXED_CREATE_SYSTEM
            assert info.external_attr == FIXED_EXTERNAL_ATTR
            assert info.extra == b""
            assert info.comment == b""
            assert (info.create_version, info.extract_version) == (20, 20)


def test_repack_output_is_pinned() -> None:
    """Guards against ``zipfile`` changing its output between Python versions.

    If this fails after a Python upgrade, every corpus hash changes with it:
    adjust ``repack`` until the pinned bytes come back, do not re-pin lightly.
    """
    repacked = repack(_zip(ENTRIES, date_time=(2024, 5, 6, 7, 8, 10)))
    assert sha256_bytes(repacked) == PINNED_SHA256


def test_repack_keeps_entry_order_and_content() -> None:
    reordered = [ENTRIES[1], ENTRIES[0]]
    with zipfile.ZipFile(io.BytesIO(repack(_zip(reordered, date_time=(2020, 1, 1, 0, 0, 0))))) as z:
        assert [info.filename for info in z.infolist()] == [name for name, _ in reordered]
        assert all(z.read(name) == data for name, data in reordered)
        assert z.testzip() is None


def test_repack_rejects_duplicate_names() -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("a.xml", b"1")
        with pytest.warns(UserWarning, match="Duplicate name"):
            archive.writestr("a.xml", b"2")
    with pytest.raises(ValueError, match="duplicate"):
        repack(buffer.getvalue())


def test_a_repacked_docx_still_opens_with_python_docx() -> None:
    document = docx.Document()
    document.add_paragraph("Grüße aus Lübeck")
    saved = io.BytesIO()
    document.save(saved)
    repacked = repack(saved.getvalue())
    assert docx.Document(io.BytesIO(repacked)).paragraphs[0].text == "Grüße aus Lübeck"
    with zipfile.ZipFile(io.BytesIO(repacked)) as archive:
        assert archive.namelist()[0] == "[Content_Types].xml"
        assert {info.date_time for info in archive.infolist()} == {FIXED_DATE_TIME}
