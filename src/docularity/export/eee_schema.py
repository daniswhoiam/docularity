"""The Every Eval Ever schema docularity exports to, pinned in this one place (spec D10).

The two schema files are vendored, byte for byte, from the project's tagged
release into ``schemas/external/every_eval_ever/<version>/`` together with its
licence and a ``PROVENANCE.json`` that names the source commit and URL of each
file (ADR 0027). Nothing is ever fetched: the exporter and its tests work from
the vendored files, and refuse files whose SHA-256 differs from the pins below.

Moving to another version of the schema means vendoring its files next to these,
changing :data:`EEE_SCHEMA_VERSION` and the pins together, and re-reading the
mapping in ``docs/every-eval-ever.md`` against the new schema.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from jsonschema import Draft7Validator
from jsonschema.exceptions import SchemaError

from docularity.canonical import sha256_bytes
from docularity.jsonl import FileReadError, read_regular_file

#: The Every Eval Ever schema version every exported record declares and is validated against.
EEE_SCHEMA_VERSION: Final = "0.3.0"

#: The aggregate record: one JSON file per evaluated system and evaluation run.
AGGREGATE_SCHEMA: Final = "eval.schema.json"
#: The per-sample record: one JSON object per line of the aggregate's ``_samples.jsonl``.
INSTANCE_SCHEMA: Final = "instance_level_eval.schema.json"

#: SHA-256 of each vendored schema file of :data:`EEE_SCHEMA_VERSION`.
EEE_SCHEMA_SHA256: Final[Mapping[str, str]] = {
    AGGREGATE_SCHEMA: "c9c6195aec8a9dfa0b2aba4924ac1aa8a184c9d8ca97cee778cb531088e39b48",
    INSTANCE_SCHEMA: "b16b7fa7f0aa32763444179d94ffb2336ddb12c3fd2903835fe491666c1ff3e6",
}

#: The JSON Schema dialect both files declare.
_DRAFT_07: Final = "http://json-schema.org/draft-07/schema#"

#: A schema file is a few dozen kilobytes.
_MAX_SCHEMA_BYTES: Final = 1024 * 1024

#: At most this many problems are listed for one record.
MAX_PROBLEMS_PER_RECORD: Final = 20


class SchemaPinError(Exception):
    """The vendored schema is missing, or is not the file that was pinned."""


def eee_schema_dir(checkout: Path) -> Path:
    """Where a checkout keeps the vendored files of :data:`EEE_SCHEMA_VERSION`."""
    return checkout / "schemas" / "external" / "every_eval_ever" / EEE_SCHEMA_VERSION


@dataclass(frozen=True)
class EeeSchemas:
    """Validators for the two record kinds, built from the pinned files."""

    aggregate: Draft7Validator
    instance: Draft7Validator


def _load(directory: Path, name: str) -> dict[str, Any]:
    path = directory / name
    try:
        data = read_regular_file(path, limit=_MAX_SCHEMA_BYTES)
    except FileReadError as exc:
        raise SchemaPinError(str(exc)) from exc
    if data is None:
        raise SchemaPinError(f"the vendored Every Eval Ever schema is missing: {path}")
    digest = sha256_bytes(data)
    if digest != EEE_SCHEMA_SHA256[name]:
        raise SchemaPinError(
            f"{path} has SHA-256 {digest}, not the pinned {EEE_SCHEMA_SHA256[name]} "
            f"of Every Eval Ever {EEE_SCHEMA_VERSION}"
        )
    schema: dict[str, Any] = json.loads(data)
    if schema.get("version") != EEE_SCHEMA_VERSION or schema.get("$schema") != _DRAFT_07:
        raise SchemaPinError(f"{path} does not declare version {EEE_SCHEMA_VERSION} in draft-07")
    try:
        Draft7Validator.check_schema(schema)
    except SchemaError as exc:
        raise SchemaPinError(f"{path} is not a valid JSON Schema: {exc.message}") from exc
    return schema


def load_schemas(directory: Path) -> EeeSchemas:
    """The validators of the vendored files in ``directory``, which must match their pins."""
    return EeeSchemas(
        aggregate=Draft7Validator(_load(directory, AGGREGATE_SCHEMA)),
        instance=Draft7Validator(_load(directory, INSTANCE_SCHEMA)),
    )


def schema_problems(validator: Draft7Validator, record: Any) -> list[str]:
    """Where and why ``record`` fails the schema, in a stable order; empty if it is valid.

    A problem names the place in the record and the schema keyword it fails,
    never the offending value: a record can hold a whole engine output.
    """
    errors = validator.iter_errors(record)  # pyright: ignore[reportUnknownMemberType]
    problems = sorted(
        ("/".join(str(part) for part in error.absolute_path) or "<root>")
        + f": fails '{error.validator}' at schema "
        + "/".join(str(part) for part in error.absolute_schema_path)
        for error in errors
    )
    return problems[:MAX_PROBLEMS_PER_RECORD]
