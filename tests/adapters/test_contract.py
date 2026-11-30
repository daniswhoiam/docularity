"""Reading ``adapter.yaml``: every unreadable file is an AdapterError, never a traceback."""

from __future__ import annotations

import os
import re
import time
from pathlib import Path

import pytest

from docularity.adapters.contract import ADAPTER_FILENAME, AdapterError, load_adapter
from docularity.adapters.registry import get_adapter
from support.factories import adapter_yaml, pinned_reference, write_adapter


def _adapter_file(root: Path, name: str = "alpha") -> Path:
    write_adapter(root, name)
    return root / name / ADAPTER_FILENAME


def test_a_valid_adapter_description_loads(tmp_path: Path) -> None:
    spec = load_adapter(_adapter_file(tmp_path).parent)
    assert (spec.name, spec.image) == ("alpha", pinned_reference("alpha"))


def test_an_adapter_description_that_is_not_utf8_is_an_adapter_error(tmp_path: Path) -> None:
    path = _adapter_file(tmp_path)
    text = adapter_yaml("alpha", image=pinned_reference("alpha"))
    path.write_bytes(
        text.replace("Adapter description", "Adapter descr\xe9ption").encode("latin-1")
    )
    with pytest.raises(AdapterError, match="not a valid adapter description"):
        load_adapter(path.parent)
    with pytest.raises(AdapterError, match="not a valid adapter description"):
        get_adapter(tmp_path, "alpha")


@pytest.mark.skipif(
    hasattr(os, "geteuid") and os.geteuid() == 0, reason="root can read a file without permissions"
)
def test_an_unreadable_adapter_description_is_an_adapter_error(tmp_path: Path) -> None:
    path = _adapter_file(tmp_path)
    path.chmod(0)
    try:
        with pytest.raises(AdapterError, match=f"cannot read {re.escape(str(path))}"):
            load_adapter(path.parent)
    finally:
        path.chmod(0o644)


@pytest.mark.skipif(
    hasattr(os, "geteuid") and os.geteuid() == 0, reason="root can search any directory"
)
def test_an_adapter_directory_that_cannot_be_searched_is_an_adapter_error(tmp_path: Path) -> None:
    """Checking whether adapter.yaml exists already needs the directory's search permission."""
    path = _adapter_file(tmp_path)
    path.parent.chmod(0)
    try:
        with pytest.raises(AdapterError, match=f"cannot read {re.escape(str(path))}"):
            load_adapter(path.parent)
    finally:
        path.parent.chmod(0o755)


def test_a_missing_adapter_description_is_an_adapter_error(tmp_path: Path) -> None:
    (tmp_path / "alpha").mkdir()
    with pytest.raises(AdapterError, match=f"no {ADAPTER_FILENAME} in"):
        load_adapter(tmp_path / "alpha")


@pytest.mark.parametrize(
    "text",
    [
        pytest.param("name: [\n", id="not-yaml"),
        pytest.param("- a list\n", id="not-a-mapping"),
        pytest.param("", id="empty"),
        pytest.param("name: " + "[" * 5000 + "\n", id="nested-too-deeply"),
    ],
)
def test_an_invalid_adapter_description_is_an_adapter_error(tmp_path: Path, text: str) -> None:
    path = _adapter_file(tmp_path)
    path.write_text(text, encoding="utf-8")
    with pytest.raises(AdapterError, match="not a valid adapter description"):
        load_adapter(path.parent)


def test_the_name_must_equal_the_directory_name(tmp_path: Path) -> None:
    path = _adapter_file(tmp_path)
    renamed = tmp_path / "beta"
    path.parent.rename(renamed)
    with pytest.raises(AdapterError, match="must equal its directory name 'beta'"):
        load_adapter(renamed)


def test_an_adapter_description_that_expands_without_end_is_refused_at_once(
    tmp_path: Path,
) -> None:
    """Aliases let a few hundred bytes describe 9 ** 12 values. None is ever rendered."""
    adapter_dir = tmp_path / "bomb"
    adapter_dir.mkdir()
    lines = ["name: bomb", "l0: &l0 [" + ", ".join(["secret-value"] * 9) + "]"]
    for level in range(1, 12):
        lines.append(f"l{level}: &l{level} [" + ", ".join([f"*l{level - 1}"] * 9) + "]")
    lines.append("configs: [*l11]")
    (adapter_dir / ADAPTER_FILENAME).write_text("\n".join(lines) + "\n", encoding="utf-8")
    started = time.perf_counter()
    with pytest.raises(AdapterError) as refusal:
        load_adapter(adapter_dir)
    assert time.perf_counter() - started < 2.0
    assert "aliases are not allowed (line 3, column" in str(refusal.value)


def test_an_invalid_adapter_description_is_located_not_quoted(tmp_path: Path) -> None:
    adapter_dir = tmp_path / "alpha"
    adapter_dir.mkdir()
    text = adapter_yaml("alpha", image=pinned_reference("alpha")).replace(
        "license: MIT", "license: [" + ", ".join(["secret-value"] * 500) + "]"
    )
    (adapter_dir / ADAPTER_FILENAME).write_text(text, encoding="utf-8")
    with pytest.raises(AdapterError) as refusal:
        load_adapter(adapter_dir)
    message = str(refusal.value)
    assert "license" in message
    assert "secret-value" not in message
    assert len(message) < 500
