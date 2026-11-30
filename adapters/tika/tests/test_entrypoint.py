"""Rules of this adapter's entrypoint, checked without the engine and without Docker.

The engine is a separate Java program, so it is replaced in two ways. Most
tests swap the entrypoint's one call into the application (``run_tika``) for a
scripted stand-in, which pins down what the entrypoint guarantees whatever the
application prints: the config and format gates, the unmodified pass-through,
the error mapping, the single atomic result file and the exit codes. A few tests
put a fake ``java`` executable in its place instead, so that the real process
handling runs: the exact command line, the working directory, the empty
standard input, the relayed standard error, bytes that are not UTF-8 and a
process killed by a signal. The tests also tie together the values kept in step
by hand (the entrypoint's constants, ``adapter.yaml`` and the Dockerfile),
because nothing else does. The built image is exercised by ``docularity adapter
test``.
"""

from __future__ import annotations

import contextlib
import errno
import importlib.util
import json
import os
import re
import stat
import subprocess
import sys
from collections.abc import Generator
from pathlib import Path
from types import ModuleType
from typing import Any

import jsonschema
import pytest

from docularity.adapters.contract import AdapterResult, AdapterSpec, load_adapter, parse_result
from docularity.paths import repo_root

ADAPTER_DIR = Path(__file__).resolve().parents[1]
ENTRYPOINT = ADAPTER_DIR / "entrypoint.py"
DOCKERFILE = ADAPTER_DIR / "Dockerfile"
RESULT_SCHEMA: dict[str, Any] = json.loads(
    (repo_root(ADAPTER_DIR) / "schemas" / "result.v1.json").read_text(encoding="utf-8")
)

VERSION_OUTPUT = b"Apache Tika 9.8.7\n"

#: What the application printed for 4 KB of random bytes named ``input.docx``, shortened:
#: the logging library's complaint about the host name comes first, the Java runtime's
#: report last.
FAILURE_STDERR = (
    b"2026-11-30T18:28:22.330045133Z main ERROR Could not determine local host name\n"
    b"java.net.UnknownHostException: 40a1b0f91967: Temporary failure in name resolution\n"
    b"\tat java.base/java.net.InetAddress.getLocalHost(Unknown Source)\n"
    b"Caused by: java.net.UnknownHostException: 40a1b0f91967: Temporary failure in name "
    b"resolution\n"
    b"\t... 19 more\n"
    b"\n"
    b"INFO  [main] 18:28:22,382 org.apache.tika.cli.TikaCLI As a convenience, TikaCLI has "
    b"turned on several non-default features\n"
    b"WARN  [main] 18:28:23,171 org.apache.poi.openxml4j.opc.ZipPackage Error in zip file "
    b"/in/input.docx - falling back to stream processing (i.e. ignoring zip central directory)\n"
    b'Exception in thread "main" org.apache.tika.exception.TikaException: '
    b"Error opening OOXML file\n"
    b"\tat org.apache.tika.parser.microsoft.ooxml.OOXMLExtractorFactory.parse("
    b"OOXMLExtractorFactory.java:94)\n"
    b"\tat org.apache.tika.cli.TikaCLI.main(TikaCLI.java:304)\n"
    b"Caused by: org.apache.poi.openxml4j.exceptions.NotOfficeXmlFileException: "
    b"No valid entries or contents found, this is not a valid OOXML (Office Open XML) file\n"
    b"\tat org.apache.poi.openxml4j.opc.ZipPackage.<init>(ZipPackage.java:285)\n"
    b"\t... 7 more\n"
    b"Caused by: java.util.zip.ZipException: Cannot find zip signature within the file\n"
    b"\t... 14 more\n"
)
FAILURE_MESSAGE = (
    "org.apache.tika.exception.TikaException: Error opening OOXML file\n"
    "Caused by: org.apache.poi.openxml4j.exceptions.NotOfficeXmlFileException: "
    "No valid entries or contents found, this is not a valid OOXML (Office Open XML) file\n"
    "Caused by: java.util.zip.ZipException: Cannot find zip signature within the file"
)


class ConversionBrokeError(Exception):
    """A type no library defines, so a reported type name can only have come from it."""


class FakeApplication:
    """Stands in for ``run_tika``: answers ``--version`` and scripts the conversion."""

    def __init__(self, completed: object, version: object = None) -> None:
        self.completed = completed
        self.version = version
        self.calls: list[tuple[str, ...]] = []

    def __call__(self, *arguments: str) -> object:
        self.calls.append(arguments)
        answer = self.completed
        if arguments == ("--version",):
            answer = self.version
        if isinstance(answer, BaseException):
            raise answer
        assert answer is not None, f"unexpected call {arguments}"
        return answer


@pytest.fixture
def spec() -> AdapterSpec:
    return load_adapter(ADAPTER_DIR)


@pytest.fixture
def entrypoint(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """A fresh copy of the entrypoint, loaded by path because it is a script, not a package."""
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    module_spec = importlib.util.spec_from_file_location("adapter_entrypoint", ENTRYPOINT)
    assert module_spec is not None
    assert module_spec.loader is not None
    module = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(module)
    return module


def completed(
    entrypoint: ModuleType, returncode: int = 0, stdout: bytes = b"", stderr: bytes = b""
) -> object:
    result: object = entrypoint.Completed(returncode=returncode, stdout=stdout, stderr=stderr)
    return result


def install(
    monkeypatch: pytest.MonkeyPatch,
    entrypoint: ModuleType,
    conversion: object,
    version: object = None,
) -> FakeApplication:
    """Replace the application; by default ``--version`` answers as the real one does."""
    if version is None:
        version = completed(entrypoint, stdout=VERSION_OUTPUT)
    fake = FakeApplication(conversion, version)
    monkeypatch.setattr(entrypoint, "run_tika", fake)
    return fake


def invoke(
    entrypoint: ModuleType, tmp_path: Path, config: str, input_name: str
) -> tuple[int, Path, Path]:
    """Run ``main`` as the harness would; returns exit code, input path and output directory."""
    input_path = tmp_path / "in" / input_name
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    code: int = entrypoint.main(["--config", config, str(input_path), str(out_dir / "result.json")])
    return code, input_path, out_dir


def read_result(out_dir: Path) -> AdapterResult:
    """The only file in ``out_dir``, validated against the published schema and the model."""
    assert sorted(entry.name for entry in out_dir.iterdir()) == ["result.json"]
    data = (out_dir / "result.json").read_bytes()
    jsonschema.validate(json.loads(data), RESULT_SCHEMA)
    return parse_result(data)


# --------------------------------------------------------------------------
# Outcomes
# --------------------------------------------------------------------------

#: Shaped like the application's Markdown: escapes, a pipe table with an empty cell, a
#: character reference for a leading space, and the empty links it lists after the body.
MARKDOWN = (
    "# Überschrift\n\n„Zitat“\xa0nbsp 😀 \\<b\\> \\& \\| a \\|\n\n"
    "|a||\n|---|---|\n|\\*b\\*|**c**|\n\n&#32;Fußnote\n\n"
    "[](https://example.org/x?a=1&b=2)\n"
)
#: Characters JSON must escape or that a careless writer would change: NUL and other
#: control characters, DEL, a byte order mark, line and paragraph separators, CR LF and
#: a lone CR, a lone surrogate's neighbours and characters outside the BMP.
AWKWARD = "\ufeff\x00\x01\x08\x0b\x0c\x1b[31m\x7f\x85\u2028\u2029\r\n\r\ud7ff\ue000😀\ufffd\\\"'\n"


@pytest.mark.parametrize("content", ["", "\n", MARKDOWN, AWKWARD])
def test_ok_carries_the_engine_output_unmodified(
    entrypoint: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    spec: AdapterSpec,
    content: str,
) -> None:
    fake = install(monkeypatch, entrypoint, completed(entrypoint, stdout=content.encode("utf-8")))

    code, input_path, out_dir = invoke(entrypoint, tmp_path, "default", "input.docx")

    result = read_result(out_dir)
    assert code == 0
    assert fake.calls == [("--version",), (str(input_path),)]
    assert result.status == "ok"
    assert result.output is not None
    assert result.output.format == "markdown"
    assert result.output.content == content
    assert result.error is None
    assert result.engine.name == spec.engine
    assert result.engine.version == "9.8.7"
    assert result.adapter_timings is not None
    assert result.adapter_timings.wall_ms >= 0


@pytest.mark.parametrize("config", ["fancy", "Default", "default ", ""])
def test_an_unknown_config_is_an_error_and_never_reaches_the_engine(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, config: str
) -> None:
    fake = install(monkeypatch, entrypoint, None)

    code, _, out_dir = invoke(entrypoint, tmp_path, config, "input.docx")

    result = read_result(out_dir)
    assert code == 0
    assert fake.calls == [("--version",)]
    assert result.status == "error"
    assert result.error is not None
    assert result.error.type == "unknown_config"
    assert result.output is None
    assert result.engine.version == "9.8.7"


@pytest.mark.parametrize(
    "input_name",
    ["notes.txt", "input.xyz", "input.doc", "input.docx.txt", "input.xdocx", "no-extension"],
)
def test_an_unsupported_extension_is_unsupported_and_never_reaches_the_engine(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, input_name: str
) -> None:
    fake = install(monkeypatch, entrypoint, None)

    code, _, out_dir = invoke(entrypoint, tmp_path, "default", input_name)

    result = read_result(out_dir)
    assert code == 0
    assert fake.calls == [("--version",)]
    assert result.status == "unsupported"
    assert result.error is not None
    assert result.error.type == "unsupported_format"
    assert result.error.message
    assert result.output is None


@pytest.mark.parametrize("input_name", ["input.docx", "INPUT.DOCX", "input.DocX", "a.tar.docx"])
def test_the_extension_is_matched_case_insensitively(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, input_name: str
) -> None:
    fake = install(monkeypatch, entrypoint, completed(entrypoint, stdout=b"<p>text</p>"))

    code, input_path, out_dir = invoke(entrypoint, tmp_path, "default", input_name)

    assert code == 0
    assert fake.calls == [("--version",), (str(input_path),)]
    assert read_result(out_dir).status == "ok"


#: How Python carries an undecodable byte of a path: a lone surrogate, which UTF-8 cannot hold.
LONE_SURROGATE = chr(0xDCFF)


def test_an_unsupported_path_that_is_not_utf8_still_gives_a_valid_result(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    install(monkeypatch, entrypoint, None)

    code, _, out_dir = invoke(entrypoint, tmp_path, "default", f"input.{LONE_SURROGATE}")

    result = read_result(out_dir)
    assert code == 0
    assert result.status == "unsupported"


def test_an_error_message_that_is_not_utf8_still_gives_a_valid_result(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    name = f"input{LONE_SURROGATE}.docx"
    install(monkeypatch, entrypoint, ConversionBrokeError(f"cannot read /in/{name}"))

    code, _, out_dir = invoke(entrypoint, tmp_path, "default", name)

    result = read_result(out_dir)
    assert code == 0
    assert result.status == "error"
    assert result.error is not None
    assert result.error.message == "cannot read /in/input?.docx"


# --------------------------------------------------------------------------
# Failures of the application
# --------------------------------------------------------------------------


def test_a_failure_is_named_after_the_exception_the_java_runtime_reports(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    install(monkeypatch, entrypoint, completed(entrypoint, 1, b"\n", FAILURE_STDERR))

    code, _, out_dir = invoke(entrypoint, tmp_path, "default", "input.docx")

    result = read_result(out_dir)
    assert code == 0
    assert result.status == "error"
    assert result.error is not None
    assert result.error.type == "TikaException"
    assert result.error.message == FAILURE_MESSAGE
    assert result.output is None
    assert result.engine.version == "9.8.7"


@pytest.mark.parametrize(
    ("report", "kind", "message"),
    [
        ('Exception in thread "main" java.lang.OutOfMemoryError', "OutOfMemoryError", None),
        (
            'Exception in thread "main" a.b.Outer$Inner: one\ntwo',
            "Outer$Inner",
            "a.b.Outer$Inner: one\ntwo",
        ),
        ('Exception in thread "worker-1" x.EmptyFileException: ', "EmptyFileException", None),
        (
            'Exception in thread "main" x.Closing: failed\n'
            "\tat x.Y.close(Y.java:2)\n"
            "\tSuppressed: java.io.IOException: closed twice\n"
            "\t\tat x.Y.closeQuietly(Y.java:3)",
            "Closing",
            "x.Closing: failed\nSuppressed: java.io.IOException: closed twice",
        ),
    ],
)
def test_the_java_report_is_read_whatever_its_shape(
    entrypoint: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    report: str,
    kind: str,
    message: str | None,
) -> None:
    stderr = b"INFO noise\n" + report.encode("utf-8") + b"\n\tat x.Y.z(Y.java:1)\n"
    install(monkeypatch, entrypoint, completed(entrypoint, 1, b"", stderr))

    invoke(entrypoint, tmp_path, "default", "input.docx")

    result = read_result(tmp_path / "out")
    assert result.error is not None
    assert result.error.type == kind
    assert result.error.message == (message or report.split('" ', 1)[1].rstrip())


def test_the_last_java_report_names_the_failure(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    stderr = (
        b'Exception in thread "pool-1-thread-1" java.lang.IllegalStateException: worker\n'
        b"\tat x.Worker.run(Worker.java:1)\n"
        b"Caused by: java.lang.ArithmeticException: from the worker\n"
        b'Exception in thread "main" org.apache.tika.exception.TikaException: main failed\n'
        b"\tat x.Main.main(Main.java:2)\n"
        b"Caused by: java.io.IOException: underneath\n"
        b"\t... 3 more\n"
    )
    install(monkeypatch, entrypoint, completed(entrypoint, 1, b"", stderr))

    invoke(entrypoint, tmp_path, "default", "input.docx")

    result = read_result(tmp_path / "out")
    assert result.error is not None
    assert result.error.type == "TikaException"
    assert result.error.message == (
        "org.apache.tika.exception.TikaException: main failed\n"
        "Caused by: java.io.IOException: underneath"
    )


@pytest.mark.parametrize(
    ("returncode", "kind"), [(1, "exit_status_1"), (3, "exit_status_3"), (-9, "signal_9")]
)
def test_a_failure_without_a_java_report_is_named_after_how_the_process_ended(
    entrypoint: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    returncode: int,
    kind: str,
) -> None:
    stderr = b"INFO only a log line\n\xff\xfe not UTF-8\n"
    install(monkeypatch, entrypoint, completed(entrypoint, returncode, b"partial", stderr))

    code, _, out_dir = invoke(entrypoint, tmp_path, "default", "input.docx")

    result = read_result(out_dir)
    assert code == 0
    assert result.status == "error"
    assert result.error is not None
    assert result.error.type == kind
    assert str(abs(returncode)) in result.error.message
    assert result.output is None


@pytest.mark.parametrize(("length", "kept"), [(1999, 1999), (2000, 2000), (2001, 2000)])
def test_a_failure_message_is_cut_at_2000_characters(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, length: int, kept: int
) -> None:
    prefix = "x.BigException: "
    text = "".join("Aä😀"[index % 3] for index in range(length - len(prefix)))
    stderr = f'Exception in thread "main" {prefix}{text}\n'.encode()
    install(monkeypatch, entrypoint, completed(entrypoint, 1, b"", stderr))

    invoke(entrypoint, tmp_path, "default", "input.docx")

    result = read_result(tmp_path / "out")
    assert result.error is not None
    assert result.error.type == "BigException"
    assert result.error.message == (prefix + text)[:kept]


def test_output_that_is_not_utf8_is_an_error_not_a_repaired_text(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    install(monkeypatch, entrypoint, completed(entrypoint, stdout=b"<p>caf\xe9 \xed\xa0\x80</p>"))

    code, _, out_dir = invoke(entrypoint, tmp_path, "default", "input.docx")

    result = read_result(out_dir)
    assert code == 0
    assert result.status == "error"
    assert result.error is not None
    assert result.error.type == "UnicodeDecodeError"
    assert result.output is None


def test_any_other_exception_is_an_error_named_after_its_class(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    install(monkeypatch, entrypoint, ConversionBrokeError("could not start"))

    code, _, out_dir = invoke(entrypoint, tmp_path, "default", "input.docx")

    result = read_result(out_dir)
    assert code == 0
    assert result.status == "error"
    assert result.error is not None
    assert result.error.type == "ConversionBrokeError"
    assert result.error.message == "could not start"


# --------------------------------------------------------------------------
# The engine version comes from the application at run time
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("returncode", "stdout", "version"),
    [
        (0, b"Apache Tika 4.2.0\n", "4.2.0"),
        (0, b"Apache Tika 4.2.0", "4.2.0"),
        (0, b"Something else 1.0\n", "Something else 1.0"),
        (0, b"\n", "unknown"),
        (1, b"Apache Tika 4.2.0\n", "unknown"),
    ],
)
def test_the_version_is_what_the_application_prints(
    entrypoint: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    returncode: int,
    stdout: bytes,
    version: str,
) -> None:
    answer = completed(entrypoint, returncode, stdout)
    install(monkeypatch, entrypoint, completed(entrypoint, stdout=b"<p/>"), version=answer)

    invoke(entrypoint, tmp_path, "default", "input.docx")

    assert read_result(tmp_path / "out").engine.version == version


@pytest.mark.parametrize("missing", ["JAVA", "TIKA_HOME"])
def test_an_application_that_cannot_start_gives_unknown_version_and_an_error(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, missing: str
) -> None:
    monkeypatch.setattr(entrypoint, "JAVA", sys.executable)
    monkeypatch.setattr(entrypoint, "TIKA_HOME", str(tmp_path))
    monkeypatch.setattr(entrypoint, missing, str(tmp_path / "absent"))

    code, _, out_dir = invoke(entrypoint, tmp_path, "default", "input.docx")

    result = read_result(out_dir)
    assert code == 0
    assert result.engine.version == "unknown"
    assert result.status == "error"
    assert result.error is not None
    assert result.error.type == "FileNotFoundError"


# --------------------------------------------------------------------------
# The real process handling, with a fake java executable
# --------------------------------------------------------------------------

FAKE_JAVA = """#!{python} -I
import json, os, signal, sys
plan = json.load(open(os.environ["FAKE_JAVA_PLAN"]))
stdin, null = os.fstat(0), os.stat(os.devnull)
empty = (stdin.st_dev, stdin.st_ino) == (null.st_dev, null.st_ino)
call = {{"argv": sys.argv[1:], "cwd": os.getcwd(), "stdin_is_devnull": empty}}
with open(plan["log"], "a") as log:
    log.write(json.dumps(call) + "\\n")
step = plan["version" if sys.argv[-1] == "--version" else "convert"]
sys.stderr.buffer.write(bytes.fromhex(step["stderr"]))
sys.stderr.buffer.flush()
sys.stdout.buffer.write(bytes.fromhex(step["stdout"]))
sys.stdout.buffer.flush()
if step["signal"]:
    os.kill(os.getpid(), signal.SIGKILL)
sys.exit(step["code"])
"""


class FakeJava:
    """A ``java`` executable that prints what it is told to and logs how it was called.

    It stands beside a directory that takes the place of the unpacked distribution,
    so the working directory the application is given can be checked.
    """

    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.log = directory / "calls.jsonl"
        self.plan = directory / "plan.json"
        self.executable = directory / "java"
        self.executable.write_text(FAKE_JAVA.format(python=sys.executable), encoding="utf-8")
        self.executable.chmod(0o755)
        self.home = directory / "tika-app"
        self.home.mkdir()

    def install(
        self,
        monkeypatch: pytest.MonkeyPatch,
        entrypoint: ModuleType,
        *,
        stdout: bytes = b"",
        stderr: bytes = b"",
        code: int = 0,
        signal: bool = False,
    ) -> None:
        version = {"stdout": VERSION_OUTPUT.hex(), "stderr": "", "code": 0, "signal": False}
        convert = {"stdout": stdout.hex(), "stderr": stderr.hex(), "code": code, "signal": signal}
        plan = {"log": str(self.log), "version": version, "convert": convert}
        self.plan.write_text(json.dumps(plan), encoding="utf-8")
        monkeypatch.setenv("FAKE_JAVA_PLAN", str(self.plan))
        monkeypatch.setattr(entrypoint, "JAVA", str(self.executable))
        monkeypatch.setattr(entrypoint, "TIKA_HOME", str(self.home))

    def calls(self) -> list[dict[str, Any]]:
        lines = self.log.read_text(encoding="utf-8").splitlines()
        return [json.loads(line) for line in lines]


@pytest.fixture
def fake_java(tmp_path: Path) -> FakeJava:
    directory = tmp_path / "java"
    directory.mkdir()
    return FakeJava(directory)


@contextlib.contextmanager
def stdin_from_a_pipe() -> Generator[None]:
    """Give this process a standard input that is not empty, as a terminal or a pipe would be."""
    read_end, write_end = os.pipe()
    saved = os.dup(0)
    os.dup2(read_end, 0)
    try:
        yield
    finally:
        os.dup2(saved, 0)
        for fd in (saved, read_end, write_end):
            os.close(fd)


def test_the_default_config_runs_the_documented_command_line(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fake_java: FakeJava
) -> None:
    content = MARKDOWN.encode("utf-8") + b"\r\n\x00\x1b"
    fake_java.install(monkeypatch, entrypoint, stdout=content)

    with stdin_from_a_pipe():
        code, input_path, out_dir = invoke(entrypoint, tmp_path, "default", "input.docx")

    result = read_result(out_dir)
    prefix = [*entrypoint.JVM_OPTIONS, "-jar", entrypoint.TIKA_APP_JAR]
    home = str(fake_java.home.resolve())
    assert code == 0
    assert fake_java.calls() == [
        {"argv": [*prefix, "--version"], "cwd": home, "stdin_is_devnull": True},
        {"argv": [*prefix, str(input_path)], "cwd": home, "stdin_is_devnull": True},
    ]
    assert result.status == "ok"
    assert result.engine.version == "9.8.7"
    assert result.output is not None
    assert result.output.content.encode("utf-8") == content


def test_a_relative_input_path_reaches_the_application_as_an_absolute_one(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fake_java: FakeJava
) -> None:
    """The application runs in its own directory, where a relative name would point elsewhere."""
    fake_java.install(monkeypatch, entrypoint, stdout=b"text\n")
    (tmp_path / "out").mkdir()
    monkeypatch.chdir(tmp_path)

    code = entrypoint.main(["--config", "default", "in/-x.docx", "out/result.json"])

    assert code == 0
    assert fake_java.calls()[-1]["argv"][-1] == str(Path.cwd() / "in" / "-x.docx")
    assert read_result(tmp_path / "out").status == "ok"


def test_standard_error_is_relayed_unchanged_and_names_the_failure(
    entrypoint: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    fake_java: FakeJava,
    capfdbinary: pytest.CaptureFixture[bytes],
) -> None:
    stderr = b"\xff\xfe not UTF-8\n" + FAILURE_STDERR
    fake_java.install(monkeypatch, entrypoint, stdout=b"\n", stderr=stderr, code=1)

    code, _, out_dir = invoke(entrypoint, tmp_path, "default", "input.docx")

    result = read_result(out_dir)
    assert code == 0
    assert capfdbinary.readouterr().err == stderr
    assert result.status == "error"
    assert result.error is not None
    assert result.error.type == "TikaException"
    assert result.error.message == FAILURE_MESSAGE


def test_output_bytes_that_are_not_utf8_are_an_error(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fake_java: FakeJava
) -> None:
    fake_java.install(monkeypatch, entrypoint, stdout=b"<p>\xc3\x28</p>")

    invoke(entrypoint, tmp_path, "default", "input.docx")

    result = read_result(tmp_path / "out")
    assert result.status == "error"
    assert result.error is not None
    assert result.error.type == "UnicodeDecodeError"


def test_an_application_killed_by_a_signal_is_an_error(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fake_java: FakeJava
) -> None:
    fake_java.install(monkeypatch, entrypoint, stdout=b"# Half a docu", signal=True)

    code, _, out_dir = invoke(entrypoint, tmp_path, "default", "input.docx")

    result = read_result(out_dir)
    assert code == 0
    assert result.status == "error"
    assert result.error is not None
    assert result.error.type == "signal_9"
    assert result.output is None


def test_a_large_output_and_a_large_log_do_not_block_each_other(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fake_java: FakeJava
) -> None:
    stdout = b"<p>" + b"x" * 3_000_000 + b"</p>"
    stderr = b"WARN a log line\n" * 200_000
    fake_java.install(monkeypatch, entrypoint, stdout=stdout, stderr=stderr)

    invoke(entrypoint, tmp_path, "default", "input.docx")

    result = read_result(tmp_path / "out")
    assert result.output is not None
    assert result.output.content.encode("utf-8") == stdout


# --------------------------------------------------------------------------
# Writing the result
# --------------------------------------------------------------------------


def test_the_result_is_readable_by_the_host_user(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    install(monkeypatch, entrypoint, completed(entrypoint, stdout=b"<p/>"))

    invoke(entrypoint, tmp_path, "default", "input.docx")

    assert stat.S_IMODE((tmp_path / "out" / "result.json").stat().st_mode) == 0o644


def test_the_result_appears_only_once_it_is_complete(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """It is written to a hidden file beside the target and renamed into place.

    A rename is atomic only within one file system, and in the container ``/out``
    is a different one from ``/tmp``, so the temporary file must be in ``/out``.
    """
    out_dir = tmp_path / "out"
    present_at_fsync: list[list[str]] = []
    renames: list[tuple[Path, Path, list[str]]] = []
    real_fsync, real_replace = os.fsync, os.replace

    def watching_fsync(fd: int) -> None:
        present_at_fsync.append(sorted(entry.name for entry in out_dir.iterdir()))
        real_fsync(fd)

    def watching_replace(source: str | os.PathLike[str], target: str | os.PathLike[str]) -> None:
        present = sorted(entry.name for entry in out_dir.iterdir())
        renames.append((Path(source), Path(target), present))
        real_replace(source, target)

    install(monkeypatch, entrypoint, completed(entrypoint, stdout=b"<p/>"))
    monkeypatch.setattr(os, "fsync", watching_fsync)
    monkeypatch.setattr(os, "replace", watching_replace)

    code, _, _ = invoke(entrypoint, tmp_path, "default", "input.docx")

    assert code == 0
    assert len(present_at_fsync) == 1
    [temporary] = present_at_fsync[0]
    assert temporary.startswith(".")
    assert renames == [(out_dir / temporary, out_dir / "result.json", [temporary])]
    assert read_result(out_dir).status == "ok"


def test_a_failed_write_leaves_nothing_behind_and_exits_nonzero(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def broken_fsync(_fd: int) -> None:
        raise OSError(errno.EIO, "simulated I/O error")

    install(monkeypatch, entrypoint, completed(entrypoint, stdout=b"<p/>"))
    monkeypatch.setattr(os, "fsync", broken_fsync)

    code, _, out_dir = invoke(entrypoint, tmp_path, "default", "input.docx")

    assert code == 1
    assert list(out_dir.iterdir()) == []


def test_a_missing_output_directory_exits_nonzero(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    install(monkeypatch, entrypoint, completed(entrypoint, stdout=b"<p/>"))

    code = entrypoint.main(
        ["--config", "default", str(tmp_path / "input.docx"), str(tmp_path / "absent" / "x.json")]
    )

    assert code == 1
    assert not (tmp_path / "absent").exists()


def run_script(*args: str) -> subprocess.CompletedProcess[bytes]:
    """The entrypoint as a process, as the image runs it (no Java runtime is needed here)."""
    return subprocess.run(
        [sys.executable, "-I", str(ENTRYPOINT), *args], capture_output=True, check=False, timeout=60
    )


def test_as_a_process_it_exits_zero_once_a_result_is_written(tmp_path: Path) -> None:
    out_dir = tmp_path / "out"
    out_dir.mkdir()

    completed = run_script("--config", "default", str(tmp_path / "x.txt"), str(out_dir / "r.json"))

    assert completed.returncode == 0, completed.stderr
    assert sorted(entry.name for entry in out_dir.iterdir()) == ["r.json"]
    assert parse_result((out_dir / "r.json").read_bytes()).status == "unsupported"


def test_as_a_process_without_an_output_path_it_writes_nothing_and_fails(tmp_path: Path) -> None:
    out_dir = tmp_path / "out"
    out_dir.mkdir()

    completed = run_script("--config", "default", str(tmp_path / "input.docx"))

    assert completed.returncode == 2
    assert list(out_dir.iterdir()) == []


# --------------------------------------------------------------------------
# Values kept in step by hand
# --------------------------------------------------------------------------


def dockerfile_instructions() -> list[str]:
    """The Dockerfile's instructions with continuation lines joined and comments dropped."""
    joined = re.sub(r"\\\n", " ", DOCKERFILE.read_text(encoding="utf-8"))
    lines = (line.strip() for line in joined.splitlines())
    return [line for line in lines if line and not line.startswith("#")]


def environment(instructions: list[str]) -> dict[str, str]:
    env = " ".join(line.removeprefix("ENV ") for line in instructions if line.startswith("ENV "))
    return dict(item.split("=", 1) for item in env.split())


def stages(instructions: list[str]) -> list[list[str]]:
    """The instructions of each build stage, each list starting with its ``FROM``."""
    found: list[list[str]] = []
    for line in instructions:
        if line.startswith("FROM "):
            found.append([])
        found[-1].append(line)
    return found


#: Every variable the image's own ``ENV`` instructions may set: where the Java runtime is,
#: and the settings that fit Python and Java into a read-only root filesystem.
PACKAGING_ENVIRONMENT = frozenset(
    {"JAVA_HOME", "PYTHONDONTWRITEBYTECODE", "PYTHONUNBUFFERED", "HOME", "TMPDIR", "XDG_CACHE_HOME"}
)

#: Every Java system property the entrypoint may set: no display, and temporary files and
#: the user's home on the /tmp tmpfs.
PACKAGING_JVM_PROPERTIES = frozenset({"java.awt.headless", "java.io.tmpdir", "user.home"})


def test_the_entrypoint_mirrors_adapter_yaml(entrypoint: ModuleType, spec: AdapterSpec) -> None:
    options = spec.configs["default"].options

    assert spec.engine == entrypoint.ENGINE_NAME
    assert f"{spec.engine} " == entrypoint.VERSION_PREFIX
    assert sorted(entrypoint.CONFIGS) == sorted(spec.configs)
    assert sorted(entrypoint.SUPPORTED_EXTENSIONS) == sorted(spec.supports)
    assert options["jvm_options"] == list(entrypoint.JVM_OPTIONS)
    assert options["working_directory"] == entrypoint.TIKA_HOME
    assert options["command"] == ["java", "-jar", entrypoint.TIKA_APP_JAR, "<input file>"]


def test_adapter_yaml_pins_the_image_and_declares_what_was_measured(spec: AdapterSpec) -> None:
    """The harness runs the image only by its digest, and the conformance suite and
    ``verify`` check determinism only for an adapter that declares it (ADR 0016)."""
    assert spec.image_repository == f"docularity/adapter-{spec.name}"
    assert spec.image_digest is not None
    assert spec.nondeterministic is False


def test_the_image_installs_exactly_the_declared_release_verified_by_its_checksum(
    entrypoint: ModuleType, spec: AdapterSpec
) -> None:
    """The release's zip is checked before it is unpacked, into the directory the
    entrypoint runs the application from, and nothing else of the download stage is used."""
    instructions = dockerfile_instructions()
    download = next(line for line in instructions if "urlretrieve" in line)
    urls = re.findall(r"https://[^'\"\s]+", download)
    saved = re.findall(r"'(/[^']+)'\)", download)
    checked = re.findall(r'echo "([0-9a-f]+)  (\S+)"\s*\|\s*sha512sum --check --strict -', download)
    unpacked = re.findall(r"&& python -m zipfile --extract (\S+) (\S+)", download)
    copies = [line.split()[1:] for line in instructions if line.startswith("COPY --from=tika ")]
    version = spec.engine_version

    assert urls == [f"https://archive.apache.org/dist/tika/{version}/tika-app-{version}.zip"]
    assert spec.configs["default"].options["application"] == urls[0]
    assert len(checked) == 1
    digest, checked_path = checked[0]
    assert len(digest) == 128
    assert saved == [checked_path]
    assert unpacked == [(checked_path, entrypoint.TIKA_HOME)]
    assert download.index("sha512sum") < download.index("zipfile")
    assert copies == [["--from=tika", entrypoint.TIKA_HOME, entrypoint.TIKA_HOME]]
    names = (Path(entrypoint.TIKA_HOME).name, entrypoint.TIKA_APP_JAR)
    assert names == (f"tika-app-{version}", f"tika-app-{version}.jar")


def test_a_failed_download_or_checksum_fails_the_build() -> None:
    """Download, check and unpacking are one ``&&`` chain, so the build stops at the first
    step that fails; ``||``, ``;`` or ``&`` would let it go on past a wrong checksum.

    It is the Dockerfile's only ``RUN``, so no later step can change what it verified.
    """
    runs = [line for line in dockerfile_instructions() if line.startswith("RUN ")]
    assert len(runs) == 1
    shell = re.sub(r'"[^"]*"', '""', runs[0].removeprefix("RUN "))
    steps = shell.split(" && ")
    assert [step.split()[0] for step in steps] == ["python", "echo", "python"]
    assert not any(re.search(r"[;&]|\|\|", step) for step in steps)


def test_the_java_runtime_is_the_declared_one_from_a_pinned_image(
    entrypoint: ModuleType, spec: AdapterSpec
) -> None:
    instructions = dockerfile_instructions()
    stages = [line.split() for line in instructions if line.startswith("FROM ")]
    runtime = next(stage for stage in stages if stage[-1] == "jre")
    java_home = environment(instructions)["JAVA_HOME"]

    assert all(re.fullmatch(r"\S+@sha256:[0-9a-f]{64}", stage[1]) for stage in stages)
    assert runtime[1].split("@", 1)[0] == spec.configs["default"].options["java_runtime"]
    assert f"COPY --from=jre {java_home} {java_home}" in instructions
    assert Path(entrypoint.JAVA).is_relative_to(java_home)


def test_the_image_is_built_for_an_offline_read_only_root_filesystem(
    entrypoint: ModuleType,
) -> None:
    instructions = dockerfile_instructions()
    settings = environment(instructions)
    user = next(line for line in instructions if line.startswith("USER "))
    entry = next(line for line in instructions if line.startswith("ENTRYPOINT "))
    workdir = next(line for line in instructions if line.startswith("WORKDIR "))
    jvm = dict(option.removeprefix("-D").split("=", 1) for option in entrypoint.JVM_OPTIONS)

    assert workdir == "WORKDIR /tmp"
    assert settings["PYTHONDONTWRITEBYTECODE"] == "1"
    for name in ("HOME", "TMPDIR", "XDG_CACHE_HOME"):
        assert Path(settings[name]).is_relative_to("/tmp"), name
    assert jvm["java.awt.headless"] == "true"
    for name in ("java.io.tmpdir", "user.home"):
        assert Path(jvm[name]).is_relative_to("/tmp"), name
    assert not any(line.startswith("VOLUME") for line in instructions)
    assert user.removeprefix("USER ").split(":")[0] not in ("0", "root")
    command = json.loads(entry.removeprefix("ENTRYPOINT "))
    assert command[-1] == "/opt/adapter/entrypoint.py"
    assert f"COPY entrypoint.py {command[-1]}" in instructions


def test_the_image_sets_no_variable_that_would_reach_the_engine_unseen() -> None:
    """The application inherits the image's environment, which can tune it invisibly.

    ``JAVA_TOOL_OPTIONS`` and ``JDK_JAVA_OPTIONS`` add options to every Java start,
    ``TIKA_CONFIG`` makes the application load another configuration, and proxy
    variables give it a way out. None of them may appear beside the packaging settings.
    """
    assert set(environment(dockerfile_instructions())) == PACKAGING_ENVIRONMENT


def test_the_java_runtime_gets_only_the_packaging_settings(entrypoint: ModuleType) -> None:
    """Options before ``-jar`` go to the Java runtime, which can tune the engine unseen:
    a heap or garbage-collector option, or a system property the engine reads. Only the
    system properties that fit the runtime into the container are allowed, each once."""
    options = entrypoint.JVM_OPTIONS
    names = [option.removeprefix("-D").split("=", 1)[0] for option in options]

    assert all(option.startswith("-D") and "=" in option for option in options)
    assert sorted(names) == sorted(PACKAGING_JVM_PROPERTIES)


def test_the_runtime_stage_only_assembles_what_the_build_verified(entrypoint: ModuleType) -> None:
    """The distribution is checked and unpacked in the download stage, so the runtime
    stage must not replace or change it.

    It runs and fetches nothing, it copies in only the Java runtime, the verified
    distribution and the entrypoint, and it starts from the same pinned Python base as
    the download stage, so the build depends on exactly two base images.
    """
    instructions = dockerfile_instructions()
    *builders, runtime = stages(instructions)
    python_bases = {stage[0].split()[1] for stage in builders if stage[0].split()[-1] != "jre"}
    java_home = environment(instructions)["JAVA_HOME"]
    home = entrypoint.TIKA_HOME

    assert python_bases == {runtime[0].split()[1]}
    assert not any(line.startswith(("RUN ", "ADD ")) for line in runtime)
    assert [line for line in runtime if line.startswith("COPY ")] == [
        f"COPY --from=jre {java_home} {java_home}",
        f"COPY --from=tika {home} {home}",
        "COPY entrypoint.py /opt/adapter/entrypoint.py",
    ]
