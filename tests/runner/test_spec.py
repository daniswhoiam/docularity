"""The run spec (``run.yaml``) is validated strictly, before anything runs."""

from __future__ import annotations

from pathlib import Path

import pytest

from docularity.canonical import sha256_bytes
from docularity.runner.spec import (
    DEFAULT_TIMEOUT_S,
    MAX_REPETITIONS,
    MAX_TIMEOUT_S,
    RunSpecError,
    load_run_spec,
    parse_run_spec,
)

_MANIFEST_SHA256 = "0" * 64


def _spec(**fields: str) -> bytes:
    """A valid run spec in YAML; each keyword replaces or adds one top-level field."""
    values = {
        "spec_version": '"0.1"',
        "corpus": f'{{manifest: corpus/corpus.json, sha256: "{_MANIFEST_SHA256}"}}',
        "engines": "[{adapter: alpha}]",
        "metrics": "[text_f1]",
    }
    values.update(fields)
    return "".join(f"{key}: {value}\n" for key, value in values.items()).encode()


def test_a_minimal_spec_gets_the_documented_defaults(tmp_path: Path) -> None:
    raw = _spec()
    loaded = parse_run_spec(raw, tmp_path / "run.yaml")
    assert loaded.spec.timeout_s == DEFAULT_TIMEOUT_S == 60.0
    assert loaded.spec.repetitions == 1
    assert [(e.adapter, e.config) for e in loaded.spec.engines] == [("alpha", "default")]
    assert loaded.raw == raw
    assert loaded.sha256 == sha256_bytes(raw)
    assert loaded.manifest_path() == (tmp_path / "corpus" / "corpus.json").resolve()


def test_the_bounds_are_a_day_and_a_hundred_repetitions() -> None:
    assert (MAX_TIMEOUT_S, MAX_REPETITIONS) == (86400, 100)


@pytest.mark.parametrize(
    ("value", "expected"),
    [("0.001", 0.001), ("7.5", 7.5), ("60", 60.0), ("86400", 86400.0), ("86400.0", 86400.0)],
)
def test_accepted_timeouts(tmp_path: Path, value: str, expected: float) -> None:
    spec = parse_run_spec(_spec(timeout_s=value), tmp_path / "run.yaml").spec
    assert spec.timeout_s == expected


@pytest.mark.parametrize(
    "value",
    [
        pytest.param(".inf", id="yaml-infinity"),
        pytest.param(".Inf", id="yaml-infinity-capitalised"),
        pytest.param("-.inf", id="yaml-negative-infinity"),
        pytest.param(".nan", id="yaml-nan"),
        pytest.param("1e400", id="overflows-to-infinity"),
        pytest.param("1e309", id="just-overflows"),
        pytest.param("inf", id="bare-word-inf"),
        pytest.param("nan", id="bare-word-nan"),
        pytest.param("0", id="zero"),
        pytest.param("-1", id="negative"),
        pytest.param("-0.5", id="negative-fraction"),
        pytest.param("86401", id="more-than-a-day"),
        pytest.param("86400.5", id="just-over-a-day"),
        pytest.param("1.0e+308", id="finite-but-huge"),
    ],
)
def test_a_timeout_that_could_never_fire_or_is_not_positive_is_refused(
    tmp_path: Path, value: str
) -> None:
    """An infinite timeout never expires, so SPEC 3.3's timeout rule could never fire."""
    with pytest.raises(RunSpecError, match="timeout_s"):
        parse_run_spec(_spec(timeout_s=value), tmp_path / "run.yaml")


@pytest.mark.parametrize("value", [".inf", "-.inf", ".nan", "1e400", "inf", "nan"])
def test_a_timeout_must_be_a_finite_number(tmp_path: Path, value: str) -> None:
    with pytest.raises(RunSpecError, match="finite number"):
        parse_run_spec(_spec(timeout_s=value), tmp_path / "run.yaml")


@pytest.mark.parametrize("value", [1, 2, MAX_REPETITIONS])
def test_accepted_repetitions(tmp_path: Path, value: int) -> None:
    spec = parse_run_spec(_spec(repetitions=str(value)), tmp_path / "run.yaml").spec
    assert spec.repetitions == value


@pytest.mark.parametrize("value", [0, -1, MAX_REPETITIONS + 1, 10**9])
def test_repetitions_outside_the_bounds_are_refused(tmp_path: Path, value: int) -> None:
    """Every step expands engines x documents x repetitions; the bound turns a typo into
    a refusal instead of a process that exhausts memory."""
    with pytest.raises(RunSpecError, match="repetitions"):
        parse_run_spec(_spec(repetitions=str(value)), tmp_path / "run.yaml")


@pytest.mark.parametrize(
    ("fields", "match"),
    [
        pytest.param(
            {"engines": "[{adapter: alpha}, {adapter: alpha, config: default}]"},
            "same adapter and config twice",
            id="duplicate-engine",
        ),
        pytest.param({"metrics": "[text_f1, text_f1]"}, "same metric twice", id="duplicate-metric"),
        pytest.param({"engines": "[]"}, "engines", id="no-engine"),
        pytest.param({"metrics": "[]"}, "metrics", id="no-metric"),
        pytest.param({"spec_version": '"0.2"'}, "spec_version", id="unknown-version"),
        pytest.param({"seed": "1"}, "seed", id="unknown-field"),
        pytest.param({"engines": "[{adapter: Alpha}]"}, "adapter", id="invalid-adapter-name"),
    ],
)
def test_invalid_specs_are_refused(tmp_path: Path, fields: dict[str, str], match: str) -> None:
    with pytest.raises(RunSpecError, match=match):
        parse_run_spec(_spec(**fields), tmp_path / "run.yaml")


@pytest.mark.parametrize(
    "raw",
    [
        pytest.param(b"spec_version: '0.1'\n# caf\xe9\n", id="not-utf-8"),
        pytest.param(b"engines: [\n", id="not-yaml"),
        pytest.param(b"- a list\n", id="not-a-mapping"),
        pytest.param(b"", id="empty"),
        pytest.param(b"engines: " + b"[" * 5000 + b"\n", id="nested-too-deeply"),
    ],
)
def test_unreadable_specs_are_refused(tmp_path: Path, raw: bytes) -> None:
    with pytest.raises(RunSpecError, match="not a valid run spec"):
        parse_run_spec(raw, tmp_path / "run.yaml")


def test_a_missing_spec_file_is_refused(tmp_path: Path) -> None:
    with pytest.raises(RunSpecError, match="run spec not found"):
        load_run_spec(tmp_path / "absent.yaml")
