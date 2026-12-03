"""YAML written by people is read with bounds: size, depth, and no aliases."""

from __future__ import annotations

import time

import pytest

from docularity.yamlio import MAX_YAML_BYTES, YamlError, parse_yaml


def alias_bomb(levels: int, width: int = 9) -> bytes:
    """A document of about 54 bytes per level whose expansion has ``width ** levels`` leaves."""
    lines = ["l0: &l0 [" + ", ".join(["lol"] * width) + "]"]
    for level in range(1, levels):
        lines.append(f"l{level}: &l{level} [" + ", ".join([f"*l{level - 1}"] * width) + "]")
    lines.append(f"metrics: [*l{levels - 1}]")
    return ("\n".join(lines) + "\n").encode()


def test_plain_documents_are_read() -> None:
    assert parse_yaml(b"a: 1\nb: [x, y]\nc: {d: null}\n") == {
        "a": 1,
        "b": ["x", "y"],
        "c": {"d": None},
    }
    assert parse_yaml(b"") is None


def test_an_anchor_that_nothing_refers_to_is_harmless() -> None:
    assert parse_yaml(b"a: &name [1, 2]\n") == {"a": [1, 2]}


def test_an_alias_is_refused_with_its_position() -> None:
    with pytest.raises(YamlError) as refusal:
        parse_yaml(b"a: &name [1, 2]\nb: *name\n")
    assert str(refusal.value) == "aliases are not allowed (line 2, column 4)"


def test_an_alias_bomb_is_refused_at_once() -> None:
    """Twenty levels would expand to 9 ** 20 leaves. Nothing is expanded."""
    started = time.perf_counter()
    with pytest.raises(YamlError, match="aliases are not allowed"):
        parse_yaml(alias_bomb(20))
    assert time.perf_counter() - started < 2.0


def test_a_document_larger_than_any_honest_one_is_refused_unread() -> None:
    with pytest.raises(YamlError, match="larger than"):
        parse_yaml(b"a: " + b"x" * MAX_YAML_BYTES)
    assert parse_yaml(b"a: " + b"x" * (MAX_YAML_BYTES - 3)) == {"a": "x" * (MAX_YAML_BYTES - 3)}


def test_bytes_that_are_not_utf8_are_refused_without_being_quoted() -> None:
    with pytest.raises(YamlError) as refusal:
        parse_yaml(b"secret: \xff\xfe")
    assert str(refusal.value) == "not valid UTF-8 (byte 8)"


def test_invalid_yaml_is_located_and_not_quoted() -> None:
    with pytest.raises(YamlError) as refusal:
        parse_yaml(b"key: [unclosed, secret-value\nnext: 1\n")
    message = str(refusal.value)
    assert message.startswith("not valid YAML (line ")
    assert "secret" not in message


def test_nesting_beyond_what_the_parser_follows_is_refused() -> None:
    with pytest.raises(YamlError, match="nested too deeply"):
        parse_yaml(b"[" * 100_000 + b"]" * 100_000)


@pytest.mark.parametrize(
    "document",
    [b"!!python/object/apply:os.system ['true']\n", b"a: !!python/name:os.system\n"],
)
def test_nothing_but_plain_data_is_built(document: bytes) -> None:
    with pytest.raises(YamlError, match="not valid YAML"):
        parse_yaml(document)


@pytest.mark.parametrize(
    "document",
    [b"when: 2001-13-45\n", b"count: " + b"9" * 5000 + b"\n"],
    ids=["a date that does not exist", "an integer too long to convert"],
)
def test_a_value_the_loader_cannot_build_is_refused_like_any_other_bad_document(
    document: bytes,
) -> None:
    with pytest.raises(YamlError, match="a value that cannot be built"):
        parse_yaml(document)


def test_a_repeated_key_keeps_the_last_value_unless_unique_keys_are_asked_for() -> None:
    """The stock behaviour stays for the other files; the run spec asks for unique keys."""
    assert parse_yaml(b"a: 1\na: 2\n") == {"a": 2}
    with pytest.raises(YamlError) as refusal:
        parse_yaml(b"a: 1\nb: {c: 2, c: secret}\n", unique_keys=True)
    assert str(refusal.value) == "a mapping has a repeated key (line 2, column 11)"


def test_unique_keys_still_read_a_plain_document() -> None:
    document = b"a: 1\nb: [x, {c: 2, d: 3}]\nc: {d: null}\n"
    assert parse_yaml(document, unique_keys=True) == parse_yaml(document)


def test_an_unhashable_key_is_refused_by_the_loader_as_before() -> None:
    with pytest.raises(YamlError, match="not valid YAML"):
        parse_yaml(b"? [a, b]\n: 1\n", unique_keys=True)
