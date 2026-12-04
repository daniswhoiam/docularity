"""The adapter contract (SPEC 3.3): ``adapter.yaml`` and the result JSON.

An adapter is one OCI image per engine. The harness invokes it as::

    <image@digest> --config <name> /in/<file> /out/result.json

with networking disabled, a read-only root filesystem, a tmpfs at ``/tmp``, the
input directory mounted read-only at ``/in`` and a fresh, empty output directory
mounted at ``/out``. The adapter writes exactly one file, ``/out/result.json``,
matching :class:`AdapterResult`.

Outcome rules applied by the harness (the harness's measurement is authoritative):

* the attempt exceeded the timeout            -> ``timeout``
* ``result.json`` is missing or invalid       -> ``malformed``
* otherwise                                   -> the ``status`` in ``result.json``

The container's exit code is recorded but does not change the status. Scoring
adds one more (SPEC 3.3; ADR 0022, decision B4): a valid ``ok`` output that
exceeds a published output limit (:mod:`docularity.adapters.limits`) is
``unscorable``, assigned by ``docularity score`` in the score record while the
attempt record keeps ``ok``. Every status except ``ok`` scores 0 on every metric
that applies and stays in every denominator.

docularity never retries an attempt (SPEC 3.3; ADR 0022, addition D2). An
infrastructure failure records nothing and stops the run; it is fixed and the
attempt is run by an explicit re-run of the same run spec (ADR 0004, rule 7).
The limits, the statuses and the absence of retries are documented for adapter
authors in ``docs/adapter-contract.md``.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Annotated, Any, Final, Literal, cast

from pydantic import BaseModel, ConfigDict, Field, StrictStr, ValidationError, model_validator

from docularity.jsonl import FileReadError, read_regular_file, validation_problem
from docularity.yamlio import MAX_YAML_BYTES, YamlError, parse_yaml

ADAPTER_FILENAME = "adapter.yaml"

#: Statuses an adapter may report in ``result.json``.
ResultStatus = Literal["ok", "error", "unsupported"]

#: Statuses an attempt can end with. ``timeout`` and ``malformed`` are assigned
#: by the harness and can never be reported by an adapter.
AttemptStatus = Literal["ok", "error", "unsupported", "timeout", "malformed"]

ATTEMPT_STATUSES: tuple[AttemptStatus, ...] = ("ok", "error", "unsupported", "timeout", "malformed")

#: The one status that counts as a success. Everything else is a failure, stays
#: in every denominator and scores 0 (SPEC principle 2).
OK_STATUS: AttemptStatus = "ok"
#: What the harness assigns when a container left no result it could read (SPEC 3.3).
MALFORMED_STATUS: AttemptStatus = "malformed"

#: Statuses a score record can carry: the attempt's own, or ``unscorable``, which
#: ``docularity score`` assigns to an ``ok`` output beyond a published output limit
#: (SPEC 3.3; ADR 0022, decision B4). It scores 0, stays in every denominator and
#: is reported with a rate of its own, next to the failure rate (decision D8 of
#: the S1 remainder spec).
ScoreStatus = Literal["ok", "error", "unsupported", "timeout", "malformed", "unscorable"]

SCORE_STATUSES: tuple[ScoreStatus, ...] = (
    "ok",
    "error",
    "unsupported",
    "timeout",
    "malformed",
    "unscorable",
)

#: The status ``docularity score`` assigns to an ``ok`` output it may not score.
UNSCORABLE_STATUS: ScoreStatus = "unscorable"

#: ``\Z``, not ``$``: a reference followed by a line break is not a reference.
_DIGEST_REF = re.compile(r"^(?P<repository>[^@\s]+)@(?P<digest>sha256:[0-9a-f]{64})\Z")

#: The config every adapter must declare: the engine's documented default usage (SPEC 3.3).
DEFAULT_CONFIG: Final = "default"

AdapterName = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9-]*$", max_length=64)]
ConfigName = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9_-]*$", max_length=64)]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# --------------------------------------------------------------------------
# adapter.yaml
# --------------------------------------------------------------------------


class AdapterConfig(_Model):
    """A named engine configuration. ``options`` documents it; the image applies it."""

    description: Annotated[str, Field(min_length=1)]
    options: dict[str, Any] = {}


class AdapterSpec(_Model):
    name: AdapterName
    engine: Annotated[str, Field(min_length=1)]
    engine_version: Annotated[str, Field(min_length=1)]
    image: Annotated[str, Field(min_length=1)]
    configs: dict[ConfigName, AdapterConfig]
    supports: Annotated[tuple[str, ...], Field(min_length=1)]
    nondeterministic: bool
    license: Annotated[str, Field(min_length=1)]
    maintainers: Annotated[tuple[str, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def _default_config_exists(self) -> AdapterSpec:
        if DEFAULT_CONFIG not in self.configs:
            raise ValueError("an adapter must declare a 'default' config")
        return self

    @property
    def image_repository(self) -> str:
        """The image reference without its digest and without a tag."""
        name = self.image.split("@", 1)[0]
        if ":" in name.rsplit("/", 1)[-1]:  # a tag, not a registry port
            name = name.rsplit(":", 1)[0]
        return name

    @property
    def image_digest(self) -> str | None:
        """The pinned ``sha256:...`` digest, or ``None`` if the image is not pinned."""
        return image_digest(self.image)


def image_digest(reference: str) -> str | None:
    """Return the ``sha256:...`` digest of a ``repo@sha256:...`` reference, else ``None``."""
    match = _DIGEST_REF.match(reference)
    return match.group("digest") if match else None


class AdapterError(Exception):
    """An adapter directory is missing, unreadable or violates the contract."""


def load_adapter(adapter_dir: Path) -> AdapterSpec:
    """Read ``<adapter_dir>/adapter.yaml``. The directory name must equal ``name``."""
    spec_path = adapter_dir / ADAPTER_FILENAME
    # Read with a bound and without blocking: an adapters directory may hold
    # anything in place of a description.
    try:
        data = read_regular_file(spec_path, limit=MAX_YAML_BYTES)
    except FileReadError as exc:
        raise AdapterError(
            f"cannot read {spec_path}: {str(exc).removeprefix(f'{spec_path} ')}"
        ) from exc
    if data is None:
        raise AdapterError(f"no {ADAPTER_FILENAME} in {adapter_dir}")
    # A refusal names the place and the reason and never renders the offending value.
    try:
        spec = AdapterSpec.model_validate(parse_yaml(data))
    except YamlError as exc:
        raise AdapterError(f"{spec_path} is not a valid adapter description: {exc}") from exc
    except ValidationError as exc:
        problem = validation_problem(exc)
        raise AdapterError(f"{spec_path} is not a valid adapter description: {problem}") from exc
    if spec.name != adapter_dir.name:
        raise AdapterError(
            f"{spec_path}: name {spec.name!r} must equal its directory name {adapter_dir.name!r}"
        )
    return spec


# --------------------------------------------------------------------------
# result.json
# --------------------------------------------------------------------------


class ResultOutput(_Model):
    format: Literal["markdown"]
    content: StrictStr


class ResultEngine(_Model):
    name: Annotated[str, Field(min_length=1, strict=True)]
    version: Annotated[str, Field(min_length=1, strict=True)]


class ResultError(_Model):
    type: Annotated[str, Field(min_length=1, strict=True)]
    message: StrictStr


class AdapterTimings(_Model):
    """Self-reported timings. Informational only; the harness measures on its own."""

    wall_ms: Annotated[float, Field(ge=0)]


def _result_schema_extra(schema: dict[str, Any]) -> None:
    """Express the status-dependent requirements in the published JSON Schema."""
    schema["allOf"] = [
        {
            "if": {"properties": {"status": {"const": "ok"}}, "required": ["status"]},
            "then": {"required": ["output"], "properties": {"output": {"type": "object"}}},
        },
        {
            "if": {"properties": {"status": {"const": "error"}}, "required": ["status"]},
            "then": {"required": ["error"], "properties": {"error": {"type": "object"}}},
        },
    ]


class AdapterResult(BaseModel):
    """``/out/result.json`` as written by an adapter."""

    model_config = ConfigDict(extra="forbid", frozen=True, json_schema_extra=_result_schema_extra)

    schema_version: Literal["1"]
    status: ResultStatus
    output: ResultOutput | None = None
    engine: ResultEngine
    error: ResultError | None = None
    adapter_timings: AdapterTimings | None = None

    @model_validator(mode="after")
    def _status_matches_payload(self) -> AdapterResult:
        if self.status == "ok" and self.output is None:
            raise ValueError("status 'ok' requires 'output'")
        if self.status == "error" and self.error is None:
            raise ValueError("status 'error' requires 'error'")
        return self


def parse_result(data: bytes) -> AdapterResult:
    """Parse and validate ``result.json`` bytes. Raises ``ValueError`` if invalid."""
    try:
        return AdapterResult.model_validate_json(data)
    except ValidationError as exc:
        raise ValueError(_first_error(exc)) from exc


def _first_error(exc: ValidationError) -> str:
    errors = cast("list[dict[str, Any]]", exc.errors(include_url=False, include_input=False))
    first = errors[0]
    location = ".".join(str(part) for part in first.get("loc", ())) or "<root>"
    suffix = f" (+{len(errors) - 1} more)" if len(errors) > 1 else ""
    return f"{location}: {first.get('msg', 'invalid')}{suffix}"
