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


@pytest.mark.parametrize("value", [".inf", "-.inf", ".nan"])
def test_a_timeout_must_be_a_finite_number(tmp_path: Path, value: str) -> None:
    with pytest.raises(RunSpecError, match="finite number"):
        parse_run_spec(_spec(timeout_s=value), tmp_path / "run.yaml")


@pytest.mark.parametrize("value", ["1e3", "60e0", "1e400", "1e309", "inf", "nan"])
def test_a_word_that_only_spells_a_number_is_not_a_number(tmp_path: Path, value: str) -> None:
    """YAML 1.1 reads these as strings (its floats need a dot, its infinity is ``.inf``).

    They used to be converted to numbers, ``1e3`` and ``60e0`` silently into valid
    timeouts, the others into infinities that were then refused. Read strictly
    (ADR 0022, decision C5, question Q35), a string is not a number.
    """
    with pytest.raises(RunSpecError, match="timeout_s: Input should be a valid number"):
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


# ---------------------------------------------------------------------------
# Strict reading (SPEC 3.4; ADR 0022, decision C5, which settles question Q35):
# a value of the wrong type is an error, never coerced. Every case below was
# accepted, and silently converted, before the run spec was read strictly.
# ---------------------------------------------------------------------------


def test_a_quoted_number_for_an_integer_is_refused(tmp_path: Path) -> None:
    """Q35's own example: the string "1" where the run spec wants the integer 1."""
    with pytest.raises(RunSpecError, match="repetitions: Input should be a valid integer"):
        parse_run_spec(_spec(repetitions='"1"'), tmp_path / "run.yaml")


@pytest.mark.parametrize(
    ("fields", "match"),
    [
        pytest.param({"repetitions": "'1'"}, "repetitions", id="single-quoted-integer"),
        pytest.param({"repetitions": "true"}, "repetitions", id="boolean-for-an-integer"),
        pytest.param({"repetitions": "1.0"}, "repetitions", id="whole-float-for-an-integer"),
        pytest.param({"timeout_s": '"60"'}, "timeout_s", id="quoted-number-for-a-number"),
        pytest.param({"timeout_s": "true"}, "timeout_s", id="boolean-for-a-number"),
        pytest.param({"timeout_s": "yes"}, "timeout_s", id="yaml-1.1-boolean-for-a-number"),
        pytest.param({"metrics": "!!set {text_f1}"}, "metrics", id="unordered-set-of-metrics"),
        pytest.param(
            {"corpus": f'{{manifest: !!binary Y29ycHVz, sha256: "{_MANIFEST_SHA256}"}}'},
            "corpus.manifest",
            id="bytes-for-a-path",
        ),
        pytest.param(
            {"engines": "[{adapter: alpha, config: !!binary ZGVmYXVsdA==}]"},
            "engines.0.config",
            id="bytes-for-a-config-name",
        ),
    ],
)
def test_a_value_of_the_wrong_type_is_refused_never_coerced(
    tmp_path: Path, fields: dict[str, str], match: str
) -> None:
    with pytest.raises(RunSpecError, match=match):
        parse_run_spec(_spec(**fields), tmp_path / "run.yaml")


def test_a_whole_number_for_the_timeout_is_a_number_and_stays_accepted(tmp_path: Path) -> None:
    """An integer is a number (JSON Schema's ``number`` includes it): no conversion of type."""
    spec = parse_run_spec(_spec(timeout_s="60"), tmp_path / "run.yaml").spec
    assert spec.timeout_s == 60.0


def test_the_strict_reading_keeps_the_order_of_engines_and_metrics(tmp_path: Path) -> None:
    raw = _spec(
        engines="[{adapter: beta}, {adapter: alpha, config: fast}]",
        metrics="[heading_f1, text_f1]",
    )
    spec = parse_run_spec(raw, tmp_path / "run.yaml").spec
    assert [(e.adapter, e.config) for e in spec.engines] == [
        ("beta", "default"),
        ("alpha", "fast"),
    ]
    assert spec.metrics == ("heading_f1", "text_f1")


@pytest.mark.parametrize(
    "raw",
    [
        pytest.param(_spec() + b"repetitions: 3\nrepetitions: 1\n", id="top-level"),
        pytest.param(
            _spec(corpus=f'{{manifest: a.json, manifest: b.json, sha256: "{_MANIFEST_SHA256}"}}'),
            id="in-the-corpus",
        ),
        pytest.param(_spec(engines="[{adapter: alpha, adapter: beta}]"), id="in-an-engine"),
        pytest.param(_spec() + b"<<: {repetitions: 3}\nrepetitions: 1\n", id="through-a-merge-key"),
    ],
)
def test_a_repeated_key_is_refused_instead_of_the_last_one_winning(
    tmp_path: Path, raw: bytes
) -> None:
    """YAML requires the keys of a mapping to be unique; the loader would keep the last.

    Either value could be the one the author meant, and the file would read as
    saying both (decision record 0029).
    """
    with pytest.raises(RunSpecError, match="repeated key") as refusal:
        parse_run_spec(raw, tmp_path / "run.yaml")
    assert "beta" not in str(refusal.value)
    assert "b.json" not in str(refusal.value)
