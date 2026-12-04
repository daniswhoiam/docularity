"""Adapter discovery and digest pinning of adapter.yaml."""

from __future__ import annotations

from pathlib import Path

import pytest

from docularity.adapters.contract import AdapterError
from docularity.adapters.registry import get_adapter, list_adapters, pin_image
from support.factories import adapter_yaml, fake_digest, pinned_reference, write_adapter

NEW_REFERENCE = f"docularity-test/alpha@{fake_digest('rebuilt')}"


def test_list_adapters_is_sorted_and_skips_non_adapters(tmp_path: Path) -> None:
    write_adapter(tmp_path, "beta")
    write_adapter(tmp_path, "alpha")
    (tmp_path / "_shared").mkdir()
    (tmp_path / "_shared" / "adapter.yaml").write_text("not: an adapter\n", encoding="utf-8")
    (tmp_path / ".cache").mkdir()
    (tmp_path / "README.md").write_text("adapters live here\n", encoding="utf-8")
    (tmp_path / "work-in-progress").mkdir()

    adapters = list_adapters(tmp_path)

    assert list(adapters) == ["alpha", "beta"]
    assert adapters["alpha"].image == pinned_reference("alpha")


def test_list_adapters_does_not_skip_invalid_ones(tmp_path: Path) -> None:
    write_adapter(tmp_path, "alpha")
    (tmp_path / "broken").mkdir()
    (tmp_path / "broken" / "adapter.yaml").write_text("name: broken\n", encoding="utf-8")
    with pytest.raises(AdapterError, match="broken"):
        list_adapters(tmp_path)


def test_list_adapters_requires_the_directory(tmp_path: Path) -> None:
    with pytest.raises(AdapterError, match="not found"):
        list_adapters(tmp_path / "missing")


def test_get_adapter_reads_only_the_named_one(tmp_path: Path) -> None:
    write_adapter(tmp_path, "alpha")
    (tmp_path / "broken").mkdir()
    (tmp_path / "broken" / "adapter.yaml").write_text("{", encoding="utf-8")
    assert get_adapter(tmp_path, "alpha").name == "alpha"


@pytest.mark.parametrize("name", ["gamma", "../alpha", "_shared", ".hidden", "Alpha", ""])
def test_get_adapter_refuses_unknown_or_invalid_names(tmp_path: Path, name: str) -> None:
    write_adapter(tmp_path, "alpha")
    (tmp_path / "_shared").mkdir()
    with pytest.raises(AdapterError):
        get_adapter(tmp_path, name)


def test_pin_image_rewrites_only_the_image_value(tmp_path: Path) -> None:
    write_adapter(tmp_path, "alpha", image="docularity-test/alpha:1.0")
    path = tmp_path / "alpha" / "adapter.yaml"
    original = path.read_bytes()

    spec = pin_image(tmp_path / "alpha", NEW_REFERENCE)

    assert spec.image == NEW_REFERENCE
    assert path.read_bytes() == original.replace(
        b"image: docularity-test/alpha:1.0\n", f"image: {NEW_REFERENCE}\n".encode()
    )


def test_pin_image_preserves_comments_quotes_spacing_and_line_endings(tmp_path: Path) -> None:
    adapter_dir = tmp_path / "alpha"
    adapter_dir.mkdir()
    text = adapter_yaml("alpha", image="PLACEHOLDER").replace(
        "image: PLACEHOLDER",
        "# the image below is rewritten by `docularity adapter build`\n"
        "image:   'docularity-test/alpha:1.0'   # pinned by build",
    )
    original = text.replace("\n", "\r\n").encode()
    (adapter_dir / "adapter.yaml").write_bytes(original)

    pin_image(adapter_dir, NEW_REFERENCE)

    expected = original.replace(b"'docularity-test/alpha:1.0'", f"'{NEW_REFERENCE}'".encode())
    assert (adapter_dir / "adapter.yaml").read_bytes() == expected


def test_pin_image_with_the_same_reference_changes_nothing(tmp_path: Path) -> None:
    write_adapter(tmp_path, "alpha")
    path = tmp_path / "alpha" / "adapter.yaml"
    original = path.read_bytes()
    stamp = path.stat().st_mtime_ns
    pin_image(tmp_path / "alpha", pinned_reference("alpha"))
    assert path.read_bytes() == original
    assert path.stat().st_mtime_ns == stamp


@pytest.mark.parametrize(
    "reference",
    [
        "docularity-test/alpha:1.0",
        "docularity-test/alpha@sha256:abc",
        "docularity-test/alpha@sha512:" + "a" * 128,
        "",
    ],
)
def test_pin_image_accepts_only_digest_references(tmp_path: Path, reference: str) -> None:
    write_adapter(tmp_path, "alpha")
    with pytest.raises(AdapterError, match="not a digest reference"):
        pin_image(tmp_path / "alpha", reference)


def test_pin_image_needs_exactly_one_image_line(tmp_path: Path) -> None:
    adapter_dir = tmp_path / "alpha"
    adapter_dir.mkdir()
    text = adapter_yaml("alpha", image="docularity-test/alpha:1.0")
    (adapter_dir / "adapter.yaml").write_text(
        text.replace("image: docularity-test/alpha:1.0", "image: >-\n  docularity-test/alpha:1.0"),
        encoding="utf-8",
    )
    with pytest.raises(AdapterError, match="found 0"):
        pin_image(adapter_dir, NEW_REFERENCE)


def test_pin_image_restores_the_file_when_the_result_is_invalid(tmp_path: Path) -> None:
    adapter_dir = tmp_path / "alpha"
    adapter_dir.mkdir()
    broken = adapter_yaml("alpha", image="docularity-test/alpha:1.0").replace("license: MIT\n", "")
    (adapter_dir / "adapter.yaml").write_text(broken, encoding="utf-8")
    with pytest.raises(AdapterError, match="license"):
        pin_image(adapter_dir, NEW_REFERENCE)
    assert (adapter_dir / "adapter.yaml").read_text(encoding="utf-8") == broken
    assert sorted(path.name for path in adapter_dir.iterdir()) == ["adapter.yaml"]


def test_pin_image_ignores_indented_image_keys(tmp_path: Path) -> None:
    adapter_dir = tmp_path / "alpha"
    adapter_dir.mkdir()
    text = adapter_yaml("alpha", image="docularity-test/alpha:1.0").replace(
        "configs:\n  default:\n",
        "configs:\n  default:\n    options:\n      image: keep-this-value\n",
    )
    (adapter_dir / "adapter.yaml").write_text(text, encoding="utf-8")
    pin_image(adapter_dir, NEW_REFERENCE)
    rewritten = (adapter_dir / "adapter.yaml").read_text(encoding="utf-8")
    assert "      image: keep-this-value\n" in rewritten
    assert f"\nimage: {NEW_REFERENCE}\n" in rewritten
