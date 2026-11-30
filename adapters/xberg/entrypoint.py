"""docularity adapter entrypoint for Xberg.

Invoked by the harness as::

    entrypoint.py --config <name> /in/<file> /out/result.json

It always writes exactly one file, the result JSON (schema_version "1"), and
exits 0 once that file is written, whatever the status. The Markdown is passed
through exactly as the engine returns it: an adapter that cleans up output would
be measuring itself, not the engine.

``CONFIGS`` and ``SUPPORTED_EXTENSIONS`` mirror ``adapter.yaml`` and must be kept
in step with it by hand: ``adapter.yaml`` is not copied into the image.
``tests/test_entrypoint.py`` fails when they drift apart. The conformance suite
(SPEC 3.3) exercises unsupported-format handling against the built image.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import tempfile
import time
from importlib import metadata
from pathlib import Path
from typing import Any, cast

ENGINE_NAME = "Xberg"
DISTRIBUTION = "xberg"
SCHEMA_VERSION = "1"
CONFIGS = ("default",)
SUPPORTED_EXTENSIONS = ("docx",)
MESSAGE_LIMIT = 2000

#: The content format the documentation selects to get Markdown; the engine's own default
#: content format is plain text.
OUTPUT_FORMAT = "markdown"


class NoResultError(Exception):
    """The engine returned without raising but with no extracted document.

    The documented call reads ``results[0]``. The result envelope also carries a
    list of per-input errors, so an empty ``results`` is reported with those
    errors rather than as a bare ``IndexError``.
    """


def engine_version() -> str:
    """The installed version, read at run time so the result reports what actually ran."""
    try:
        return metadata.version(DISTRIBUTION)
    except metadata.PackageNotFoundError:
        return "unknown"


def result(status: str, **fields: Any) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "status": status,
        "engine": {"name": ENGINE_NAME, "version": engine_version()},
        **fields,
    }


def error(error_type: str, message: str) -> dict[str, Any]:
    return {"type": error_type, "message": message[:MESSAGE_LIMIT]}


def convert_default(input_path: Path) -> tuple[str, float]:
    """The documented basic usage, with Markdown selected as the content format.

    That is ``extract(ExtractInput(kind="uri", uri=path), config=config)`` with
    ``config = ExtractionConfig(output_format="markdown")``, then the first result's
    ``content``. ``extract`` is a coroutine, so it runs in a fresh event loop.
    Returns the engine's Markdown and the milliseconds spent in ``extract``.
    """
    # The engine exists only inside the image; outside it the type checker sees no module.
    import xberg  # pyright: ignore[reportMissingImports]

    engine = cast("Any", xberg)
    source = engine.ExtractInput(kind="uri", uri=str(input_path))
    config = engine.ExtractionConfig(output_format=OUTPUT_FORMAT)
    started = time.perf_counter()
    output = asyncio.run(engine.extract(source, config=config))
    wall_ms = (time.perf_counter() - started) * 1000.0
    if not output.results:
        reported = "; ".join(f"{item.error_type}: {item.message}" for item in output.errors)
        raise NoResultError(reported or "the engine returned no result and no error")
    markdown: str = output.results[0].content
    return markdown, wall_ms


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
        markdown, wall_ms = convert_default(input_path)
    except Exception as exc:
        return result("error", error=error(type(exc).__name__, str(exc)))
    return result(
        "ok",
        output={"format": "markdown", "content": markdown},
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
    parser = argparse.ArgumentParser(description="docularity adapter for Xberg")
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
