"""docularity adapter entrypoint for Apache Tika.

Invoked by the harness as::

    entrypoint.py --config <name> /in/<file> /out/result.json

It always writes exactly one file, the result JSON (schema_version "1"), and
exits 0 once that file is written, whatever the status.

The engine is the Tika application, a Java program distributed as a directory:
a launcher jar with ``lib/`` and ``plugins/`` beside it. It is run the way its
documentation shows for extracting a file's content on the command line, from
inside that directory: ``java -jar tika-app-<version>.jar <file>``, with no
option. It then prints Markdown, its documented default output, on standard
output. Those bytes are passed through exactly, decoded as UTF-8, as
``output.content``: an adapter that converted or cleaned up the output would be
measuring itself, not the engine. Output that is not valid UTF-8 cannot be
passed through exactly, so it is an error.

``CONFIGS`` and ``SUPPORTED_EXTENSIONS`` mirror ``adapter.yaml``, and ``JAVA``,
``TIKA_HOME`` and ``TIKA_APP_JAR`` mirror the Dockerfile. They are kept in step
by hand: ``adapter.yaml`` is not copied into the image. ``tests/test_entrypoint.py``
fails when they drift apart.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import IO, Any, NamedTuple

ENGINE_NAME = "Apache Tika"
SCHEMA_VERSION = "1"
CONFIGS = ("default",)
SUPPORTED_EXTENSIONS = ("docx",)
MESSAGE_LIMIT = 2000

JAVA = "/opt/java/openjdk/bin/java"
#: The unpacked distribution; the application runs with this as its working directory.
TIKA_HOME = "/opt/tika/tika-app-4.2.0"
#: The launcher jar, named relative to ``TIKA_HOME`` as the documentation names it.
TIKA_APP_JAR = "tika-app-4.2.0.jar"

#: Settings that fit the Java runtime into the container contract and change
#: nothing the engine does: no display, and temporary files and the user's home
#: (where Java keeps caches and preferences) on the /tmp tmpfs, because the root
#: filesystem is read-only and the container user's home does not exist.
JVM_OPTIONS = ("-Djava.awt.headless=true", "-Djava.io.tmpdir=/tmp", "-Duser.home=/tmp")

#: ``--version`` prints "Apache Tika <version>".
VERSION_PREFIX = "Apache Tika "

#: The first line of the report the Java runtime prints when an exception ends
#: the program: ``Exception in thread "main" <class>[: <message>]``.
UNCAUGHT = re.compile(r'^Exception in thread "[^"]*" (?P<report>(?P<cls>[\w$.]+)(?::.*)?)$')

#: Stack frames in that report, which name code locations rather than the failure.
STACK_FRAME = re.compile(r"^\s+(?:at |\.\.\. \d+ more$)")


class Completed(NamedTuple):
    """How one run of the application ended, with everything it printed."""

    returncode: int
    stdout: bytes
    stderr: bytes


class EngineFailedError(Exception):
    """The application ended unsuccessfully. ``kind`` names the failure for ``error.type``."""

    def __init__(self, kind: str, message: str) -> None:
        super().__init__(message)
        self.kind = kind


def _relay(stream: IO[bytes], kept: list[bytes]) -> None:
    """Keep and pass on every line; the pipe is drained even if our standard error fails."""
    for line in stream:
        kept.append(line)
        with contextlib.suppress(OSError, ValueError):
            sys.stderr.buffer.write(line)
            sys.stderr.buffer.flush()


def run_tika(*arguments: str) -> Completed:
    """Run the application with ``arguments`` from inside its directory, keeping what it prints.

    Its standard error is also passed on to ours as it arrives, so the harness
    keeps the engine's own log even when it stops a conversion that runs too long.
    Standard input is empty: the application reads it only when given no file.
    """
    command = (JAVA, *JVM_OPTIONS, "-jar", TIKA_APP_JAR, *arguments)
    with subprocess.Popen(
        command,
        cwd=TIKA_HOME,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    ) as process:
        stdout_stream, stderr_stream = process.stdout, process.stderr
        assert stdout_stream is not None
        assert stderr_stream is not None
        kept: list[bytes] = []
        relay = threading.Thread(target=_relay, args=(stderr_stream, kept))
        relay.start()
        stdout = stdout_stream.read()
        relay.join()
        returncode = process.wait()
    return Completed(returncode=returncode, stdout=stdout, stderr=b"".join(kept))


def engine_version() -> str:
    """Asked from the application itself (``--version``), so the result reports what ran.

    Anything the application prints that does not have the documented form is
    reported as printed, so a mismatch with ``adapter.yaml`` shows what ran.
    """
    try:
        completed = run_tika("--version")
    except OSError:
        return "unknown"
    printed = completed.stdout.decode("utf-8", "replace").strip()
    if completed.returncode != 0 or not printed:
        return "unknown"
    return printed.removeprefix(VERSION_PREFIX)


def result(version: str, status: str, **fields: Any) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "status": status,
        "engine": {"name": ENGINE_NAME, "version": version},
        **fields,
    }


def error(error_type: str, message: str) -> dict[str, Any]:
    """An error entry. A message built from a path that is not UTF-8 is made writable."""
    text = message[:MESSAGE_LIMIT].encode("utf-8", "replace").decode("utf-8")
    return {"type": error_type, "message": text}


def failure(completed: Completed) -> EngineFailedError:
    """Name a failed run after the exception the Java runtime reported, else after its end.

    The message is that report without its stack frames: the exception and
    every exception it was caused by.
    """
    lines = completed.stderr.decode("utf-8", "replace").splitlines()
    starts = [index for index, line in enumerate(lines) if UNCAUGHT.match(line)]
    if starts:
        first = UNCAUGHT.match(lines[starts[-1]])
        assert first is not None
        rest = [line.strip() for line in lines[starts[-1] + 1 :] if not STACK_FRAME.match(line)]
        message = "\n".join([first.group("report").strip(), *(line for line in rest if line)])
        return EngineFailedError(first.group("cls").rsplit(".", 1)[-1], message)
    code = completed.returncode
    if code < 0:
        return EngineFailedError(f"signal_{-code}", f"the application was killed by signal {-code}")
    return EngineFailedError(f"exit_status_{code}", f"the application exited with status {code}")


def convert_default(input_path: Path) -> tuple[str, float]:
    """The documented command line with no option: ``java -jar tika-app-<version>.jar <file>``.

    The application runs in its own directory, so the file is named by its
    absolute path; that also keeps a name starting with ``-`` from reading as an
    option. Returns what the application printed on standard output, decoded as
    UTF-8, and the milliseconds the application ran.
    """
    started = time.perf_counter()
    completed = run_tika(str(input_path.absolute()))
    wall_ms = (time.perf_counter() - started) * 1000.0
    if completed.returncode != 0:
        raise failure(completed)
    return completed.stdout.decode("utf-8"), wall_ms


def run(config: str, input_path: Path) -> dict[str, Any]:
    version = engine_version()
    if config not in CONFIGS:
        known = ", ".join(CONFIGS)
        message = f"unknown config {config!r}; known: {known}"
        return result(version, "error", error=error("unknown_config", message))
    extension = input_path.suffix.lower().removeprefix(".")
    if extension not in SUPPORTED_EXTENSIONS:
        supported = ", ".join(SUPPORTED_EXTENSIONS)
        message = f"input format {extension or '<none>'!r} is not supported; supported: {supported}"
        return result(version, "unsupported", error=error("unsupported_format", message))
    try:
        content, wall_ms = convert_default(input_path)
    except EngineFailedError as exc:
        return result(version, "error", error=error(exc.kind, str(exc)))
    except Exception as exc:
        return result(version, "error", error=error(type(exc).__name__, str(exc)))
    return result(
        version,
        "ok",
        output={"format": "markdown", "content": content},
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
    parser = argparse.ArgumentParser(description="docularity adapter for Apache Tika")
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
