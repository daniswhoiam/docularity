"""The vendored Every Eval Ever schema: the pinned files, and refusals of any others (D10)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft7Validator

from docularity.canonical import sha256_bytes
from docularity.export.eee_schema import (
    AGGREGATE_SCHEMA,
    EEE_SCHEMA_SHA256,
    EEE_SCHEMA_VERSION,
    INSTANCE_SCHEMA,
    SchemaPinError,
    eee_schema_dir,
    load_schemas,
    schema_problems,
)

type Json = dict[str, Any]

SCHEMA_DIR = eee_schema_dir(Path(__file__).resolve().parents[2])


def test_the_vendored_files_are_the_pinned_ones() -> None:
    provenance: Json = json.loads((SCHEMA_DIR / "PROVENANCE.json").read_bytes())
    assert provenance["version"] == EEE_SCHEMA_VERSION
    assert provenance["tag"] == f"v{EEE_SCHEMA_VERSION}"
    assert provenance["license"] == "MIT"
    for name in (AGGREGATE_SCHEMA, INSTANCE_SCHEMA):
        data = (SCHEMA_DIR / name).read_bytes()
        assert sha256_bytes(data) == EEE_SCHEMA_SHA256[name] == provenance["files"][name]["sha256"]
        assert provenance["commit"] in provenance["files"][name]["url"]
        schema = json.loads(data)
        assert schema["version"] == EEE_SCHEMA_VERSION
        Draft7Validator.check_schema(schema)
    licence = (SCHEMA_DIR / "LICENSE").read_bytes()
    assert sha256_bytes(licence) == provenance["files"]["LICENSE"]["sha256"]
    assert licence.startswith(b"MIT License")


def test_a_changed_schema_file_is_refused(tmp_path: Path) -> None:
    copy = tmp_path / "schemas"
    shutil.copytree(SCHEMA_DIR, copy)
    load_schemas(copy)
    path = copy / INSTANCE_SCHEMA
    path.write_bytes(path.read_bytes().replace(b'"single_turn",', b'"single_turn", "other",'))
    with pytest.raises(SchemaPinError, match="pinned"):
        load_schemas(copy)


def test_a_missing_schema_file_is_refused(tmp_path: Path) -> None:
    with pytest.raises(SchemaPinError, match="missing"):
        load_schemas(tmp_path)


def test_a_problem_names_the_place_and_the_rule_but_not_the_value() -> None:
    schemas = load_schemas(SCHEMA_DIR)
    secret = "a whole engine output " * 50
    problems = schema_problems(schemas.instance, {"sample_id": 7, "input": {"raw": secret}})
    assert problems
    assert any(problem.startswith("<root>: fails 'required'") for problem in problems)
    assert any(problem.startswith("sample_id: fails 'type'") for problem in problems)
    assert all(secret not in problem for problem in problems)
