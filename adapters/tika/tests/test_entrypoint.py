"""Rules of this adapter's entrypoint, checked without the engine and without Docker.

The engine is a separate Java program, so it is replaced in two ways. Most
tests swap the entrypoint's one call into the application (``run_tika``) for a
scripted stand-in, which pins down what the entrypoint guarantees whatever the
application prints: the config and format gates, the unmodified pass-through,
the error mapping, the single atomic result file and the exit codes. A few tests
put a fake ``java`` executable in its place instead, so that the real process
handling runs: the exact command line, the empty standard input, the relayed
standard error, bytes that are not UTF-8 and a process killed by a signal.
The tests also tie together the values kept in step by hand (the entrypoint's
constants, ``adapter.yaml`` and the Dockerfile), because nothing else does. The
built image is exercised by ``docularity adapter test``.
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

#: What the application printed for a corrupt DOCX, shortened: the logging library's
#: complaint about the host name comes first, the Java runtime's report last.
FAILURE_STDERR = (
    b"2026-11-30T17:21:19.769563921Z main ERROR Could not determine local host name\n"
    b"java.net.UnknownHostException: c0ffee: Temporary failure in name resolution\n"
    b"\tat java.base/java.net.InetAddress.getLocalHost(Unknown Source)\n"
    b"Caused by: java.net.UnknownHostException: c0ffee: Temporary failure in name resolution\n"
    b"\t... 19 more\n"
    b"INFO  [main] 17:21:47,808 org.apache.tika.cli.TikaCLI As a convenience, TikaCLI has\n"
    b'Exception in thread "main" org.apache.tika.exception.TikaException: '
    b"Error creating OOXML extractor\n"
    b"\tat org.apache.tika.parser.microsoft.ooxml.OOXMLExtractorFactory.parse(Unknown Source)\n"
    b"\tat org.apache.tika.cli.TikaCLI.main(TikaCLI.java:220)\n"
    b"Caused by: org.apache.poi.openxml4j.exceptions.NotOfficeXmlFileException: "
    b"No valid entries or contents found\n"
    b"\tat org.apache.poi.openxml4j.opc.ZipPackage.<init>(ZipPackage.java:150)\n"
    b"\t... 12 more\n"
    b"\tSuppressed: java.io.IOException: closed twice\n"
    b"\t\tat org.apache.poi.util.IOUtils.closeQuietly(IOUtils.java:10)\n"
)
FAILURE_MESSAGE = (
    "org.apache.tika.exception.TikaException: Error creating OOXML extractor\n"
    "Caused by: org.apache.poi.openxml4j.exceptions.NotOfficeXmlFileException: "
    "No valid entries or contents found\n"
    "Suppressed: java.io.IOException: closed twice"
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

XHTML = (
    '<?xml version="1.0" encoding="UTF-8"?><html xmlns="http://www.w3.org/1999/xhtml">\n'
    '<head>\n<meta name="resourceName" content="input.docx"/>\n<title/>\n</head>\n'
    "<body><h1>Überschrift</h1>\n<p>„Zitat“\u00a0nbsp &#128512; &lt;b&gt; &amp; | a |</p>\n"
    "<table><tr>\t<td>a</td>\t<td/></tr>\n</table>\n"
    '<div class="embedded" id="/docProps/thumbnail.jpeg"/>\n</body></html>'
)
#: Characters JSON must escape or that a careless writer would change: NUL and other
#: control characters, DEL, a byte order mark, line and paragraph separators, CR LF and
#: a lone CR, a lone surrogate's neighbours and characters outside the BMP.
AWKWARD = "\ufeff\x00\x01\x08\x0b\x0c\x1b[31m\x7f\x85\u2028\u2029\r\n\r\ud7ff\ue000😀\ufffd\\\"'\n"


@pytest.mark.parametrize("content", ["", XHTML, AWKWARD])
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
    "input_name", ["notes.txt", "input.xyz", "input.doc", "input.docx.txt", "no-extension"]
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
    install(monkeypatch, entrypoint, completed(entrypoint, 1, b"<html><body>", FAILURE_STDERR))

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
        (0, b"Apache Tika 3.4.0\n", "3.4.0"),
        (0, b"Apache Tika 3.4.0", "3.4.0"),
        (0, b"Something else 1.0\n", "Something else 1.0"),
        (0, b"\n", "unknown"),
        (1, b"Apache Tika 3.4.0\n", "unknown"),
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


def test_an_application_that_cannot_start_gives_unknown_version_and_an_error(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(entrypoint, "JAVA", str(tmp_path / "no-such-java"))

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
with open(plan["log"], "a") as log:
    log.write(json.dumps({{"argv": sys.argv[1:], "stdin_is_devnull": empty}}) + "\\n")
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
    """A ``java`` executable that prints what it is told to and logs how it was called."""

    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.log = directory / "calls.jsonl"
        self.plan = directory / "plan.json"
        self.executable = directory / "java"
        self.executable.write_text(FAKE_JAVA.format(python=sys.executable), encoding="utf-8")
        self.executable.chmod(0o755)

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
    content = XHTML.encode("utf-8") + b"\r\n\x00\x1b"
    fake_java.install(monkeypatch, entrypoint, stdout=content)

    with stdin_from_a_pipe():
        code, input_path, out_dir = invoke(entrypoint, tmp_path, "default", "input.docx")

    result = read_result(out_dir)
    prefix = [*entrypoint.JVM_OPTIONS, "-jar", entrypoint.TIKA_APP_JAR]
    assert code == 0
    assert fake_java.calls() == [
        {"argv": [*prefix, "--version"], "stdin_is_devnull": True},
        {"argv": [*prefix, str(input_path)], "stdin_is_devnull": True},
    ]
    assert result.status == "ok"
    assert result.engine.version == "9.8.7"
    assert result.output is not None
    assert result.output.content.encode("utf-8") == content


def test_standard_error_is_relayed_unchanged_and_names_the_failure(
    entrypoint: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    fake_java: FakeJava,
    capfdbinary: pytest.CaptureFixture[bytes],
) -> None:
    stderr = b"\xff\xfe not UTF-8\n" + FAILURE_STDERR
    fake_java.install(monkeypatch, entrypoint, stdout=b"<html>", stderr=stderr, code=1)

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
    fake_java.install(monkeypatch, entrypoint, stdout=b"<html><body><p>half", signal=True)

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
    out_dir = tmp_path / "out"
    present_at_fsync: list[list[str]] = []
    real_fsync = os.fsync

    def watching_fsync(fd: int) -> None:
        present_at_fsync.append(sorted(entry.name for entry in out_dir.iterdir()))
        real_fsync(fd)

    install(monkeypatch, entrypoint, completed(entrypoint, stdout=b"<p/>"))
    monkeypatch.setattr(os, "fsync", watching_fsync)

    code, _, _ = invoke(entrypoint, tmp_path, "default", "input.docx")

    assert code == 0
    assert len(present_at_fsync) == 1
    assert "result.json" not in present_at_fsync[0]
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


def test_the_entrypoint_mirrors_adapter_yaml(entrypoint: ModuleType, spec: AdapterSpec) -> None:
    options = spec.configs["default"].options
    jar = Path(entrypoint.TIKA_APP_JAR).name

    assert spec.engine == entrypoint.ENGINE_NAME
    assert f"{spec.engine} " == entrypoint.VERSION_PREFIX
    assert sorted(entrypoint.CONFIGS) == sorted(spec.configs)
    assert sorted(entrypoint.SUPPORTED_EXTENSIONS) == sorted(spec.supports)
    assert options["jvm_options"] == list(entrypoint.JVM_OPTIONS)
    assert options["command"] == ["java", "-jar", jar, "<input file>"]


def test_the_image_installs_exactly_the_declared_release_verified_by_its_checksum(
    entrypoint: ModuleType, spec: AdapterSpec
) -> None:
    instructions = dockerfile_instructions()
    download = next(line for line in instructions if "urlretrieve" in line)
    urls = re.findall(r"https://[^'\"\s]+", download)
    saved = re.findall(r"'(/[^']+)'\)", download)
    checked = re.findall(r'echo "([0-9a-f]+)  (\S+)"\s*\|\s*sha512sum --check --strict -', download)
    copies = [line.split()[1:] for line in instructions if line.startswith("COPY --from=tika ")]
    version = spec.engine_version

    assert urls == [f"https://archive.apache.org/dist/tika/{version}/tika-app-{version}.jar"]
    assert spec.configs["default"].options["application"] == urls[0]
    assert len(checked) == 1
    digest, checked_path = checked[0]
    assert len(digest) == 128
    assert saved == [checked_path]
    assert copies == [["--from=tika", checked_path, entrypoint.TIKA_APP_JAR]]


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
    jvm = dict(option.removeprefix("-D").split("=", 1) for option in entrypoint.JVM_OPTIONS)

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


def test_the_runtime_stage_only_assembles_what_the_build_verified() -> None:
    """The jar is checked in the download stage, so the runtime stage must not replace it.

    It runs and fetches nothing, and it starts from the same pinned Python base as the
    download stage, so the build depends on exactly two base images.
    """
    *builders, runtime = stages(dockerfile_instructions())
    python_bases = {stage[0].split()[1] for stage in builders if stage[0].split()[-1] != "jre"}

    assert python_bases == {runtime[0].split()[1]}
    assert not any(line.startswith(("RUN ", "ADD ")) for line in runtime)
