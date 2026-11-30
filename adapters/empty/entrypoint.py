"""docularity adapter entrypoint for the empty baseline (SPEC 3.7).

Invoked by the harness as::

    entrypoint.py --config <name> /in/<file> /out/result.json

The empty baseline is a reference point, not an engine. For every supported
input that exists it reports success with an empty output, without opening the
document. Every metric must score it at (nearly) zero; if one does not, that
scorer rewards something other than content and is suspect.

It always writes exactly one file, the result JSON (schema_version "1"), and
exits 0 once that file is written, whatever the status.

``ENGINE_NAME``, ``ENGINE_VERSION``, ``CONFIGS`` and ``SUPPORTED_EXTENSIONS``
mirror ``adapter.yaml`` and are kept in step with it by hand: the image ships
no YAML parser. ``tests/test_entrypoint.py`` fails when they drift apart.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ENGINE_NAME = "docularity empty baseline"
ENGINE_VERSION = "1.0.0"
SCHEMA_VERSION = "1"
CONFIGS = ("default",)
SUPPORTED_EXTENSIONS = ("docx",)
MESSAGE_LIMIT = 2000


def result(status: str, **fields: Any) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "status": status,
        "engine": {"name": ENGINE_NAME, "version": ENGINE_VERSION},
        **fields,
    }


def error(error_type: str, message: str) -> dict[str, Any]:
    return {"type": error_type, "message": message[:MESSAGE_LIMIT]}


def convert_default(input_path: Path) -> tuple[str, float]:
    """The empty string, once the input is known to be a file, and the milliseconds that took.

    Only the file's metadata is looked at: its content is never read.
    """
    started = time.perf_counter()
    if not input_path.is_file():
        raise FileNotFoundError(f"no input file at {input_path}")
    return "", (time.perf_counter() - started) * 1000.0


def run(config: str, input_path: Path) -> dict[str, Any]:
    if config not in CONFIGS:
        known = ", ".join(CONFIGS)
        return result(
            "error", error=error("unknown_config", f"unknown config {config!r}; known: {known}")
        )
    extension = input_path.suffix.lower().removeprefix(".")
    if extension not in SUPPORTED_EXTENSIONS:
        supported = ", ".join(SUPPORTED_EXTENSIONS)
        message = f"input format {extension or '<none>'!r} is not supported; supported: {supported}"
        return result("unsupported", error=error("unsupported_format", message))
    try:
        text, wall_ms = convert_default(input_path)
    except Exception as exc:
        return result("error", error=error(type(exc).__name__, str(exc)))
    return result(
        "ok",
        output={"format": "markdown", "content": text},
        adapter_timings={"wall_ms": wall_ms},
    )


def write_atomically(path: Path, payload: dict[str, Any]) -> None:
    """Write next to the target, then rename: a kill mid-write never leaves a partial result.

    The file is made world-readable because the container user is not the host
    user who reads it back.
    """
    data = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=".result-", suffix=".tmp")
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fchmod(handle.fileno(), 0o644)
            os.fsync(handle.fileno())
        tmp.replace(path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="docularity empty baseline adapter")
    parser.add_argument("--config", required=True)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args(argv)
    payload = run(args.config, args.input)
    try:
        write_atomically(args.output, payload)
    except OSError as exc:
        print(f"could not write {args.output}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
