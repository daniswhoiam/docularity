"""Contract rules of the raw-text baseline's entrypoint, checked without Docker.

These tests pin down what the entrypoint guarantees whatever the dump does: the
config and format gates, the error mapping, the single atomic result file and
the exit codes. They also tie together the values that are kept in step by hand
(the entrypoint's constants, ``adapter.yaml`` and the Dockerfile), because
nothing else does. What the dump emits is pinned in ``test_dump.py``; the built
image is exercised by ``docularity adapter test``.
"""

from __future__ import annotations

import ast
import errno
import importlib.util
import json
import os
import re
import stat
import subprocess
import sys
import zipfile
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any

import docx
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

type Convert = Callable[[Path], tuple[str, float]]


class DumpStub:
    """Stands in for the dump and records every path it was asked to read."""

    def __init__(self, behaviour: Convert) -> None:
        self.behaviour = behaviour
        self.calls: list[Path] = []

    def __call__(self, input_path: Path) -> tuple[str, float]:
        self.calls.append(input_path)
        return self.behaviour(input_path)


class DumpBrokeError(Exception):
    """A type no library defines, so a reported type name can only have come from it."""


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


def stub_dump(
    monkeypatch: pytest.MonkeyPatch, entrypoint: ModuleType, behaviour: Convert
) -> DumpStub:
    stub = DumpStub(behaviour)
    monkeypatch.setattr(entrypoint, "convert_default", stub)
    return stub


def returns(text: str, wall_ms: float = 12.5) -> Convert:
    return lambda _path: (text, wall_ms)


def raises(exc: Exception) -> Convert:
    def convert(_path: Path) -> tuple[str, float]:
        raise exc

    return convert


def unreachable(_path: Path) -> tuple[str, float]:
    raise AssertionError("the dump must not be called")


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


def write_docx(path: Path, *paragraphs: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    document = docx.Document()
    for text in paragraphs:
        document.add_paragraph(text)
    document.save(str(path))
    return path


# --------------------------------------------------------------------------
# Outcomes
# --------------------------------------------------------------------------


def test_a_docx_comes_back_ok_with_its_dump(
    entrypoint: ModuleType, tmp_path: Path, spec: AdapterSpec
) -> None:
    write_docx(tmp_path / "in" / "input.docx", "Erster Absatz.", "Grüße 😀")

    code, _, out_dir = invoke(entrypoint, tmp_path, "default", "input.docx")

    result = read_result(out_dir)
    assert code == 0
    assert result.status == "ok"
    assert result.output is not None
    assert result.output.format == "markdown"
    assert result.output.content == "Erster Absatz.\n\nGrüße 😀"
    assert result.error is None
    assert result.engine.name == spec.engine
    assert result.engine.version == spec.engine_version
    assert result.adapter_timings is not None


def test_a_docx_without_text_comes_back_ok_and_empty(
    entrypoint: ModuleType, tmp_path: Path
) -> None:
    write_docx(tmp_path / "in" / "input.docx", "", "  ")

    code, _, out_dir = invoke(entrypoint, tmp_path, "default", "input.docx")

    result = read_result(out_dir)
    assert code == 0
    assert result.status == "ok"
    assert result.output is not None
    assert result.output.content == ""


AWKWARD_TEXT = "# Titel\r\n\n  führend\t \n<b>&amp;</b> | a | b |\N{NO-BREAK SPACE}😀\n"


@pytest.mark.parametrize("text", ["", AWKWARD_TEXT])
def test_ok_carries_the_dump_unmodified(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, text: str
) -> None:
    stub = stub_dump(monkeypatch, entrypoint, returns(text, wall_ms=12.5))

    code, input_path, out_dir = invoke(entrypoint, tmp_path, "default", "input.docx")

    result = read_result(out_dir)
    assert code == 0
    assert stub.calls == [input_path]
    assert result.output is not None
    assert result.output.content == text
    assert result.adapter_timings is not None
    assert result.adapter_timings.wall_ms == 12.5


@pytest.mark.parametrize("config", ["fancy", "Default", "default ", ""])
def test_an_unknown_config_is_an_error_and_never_reaches_the_dump(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, config: str
) -> None:
    stub = stub_dump(monkeypatch, entrypoint, unreachable)

    code, _, out_dir = invoke(entrypoint, tmp_path, config, "input.docx")

    result = read_result(out_dir)
    assert code == 0
    assert stub.calls == []
    assert result.status == "error"
    assert result.error is not None
    assert result.error.type == "unknown_config"
    assert result.output is None


@pytest.mark.parametrize(
    "input_name", ["notes.txt", "input.doc", "input.xyz", "input.docx.txt", "no-extension"]
)
def test_an_unsupported_extension_is_unsupported_and_never_reaches_the_dump(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, input_name: str
) -> None:
    stub = stub_dump(monkeypatch, entrypoint, unreachable)

    code, _, out_dir = invoke(entrypoint, tmp_path, "default", input_name)

    result = read_result(out_dir)
    assert code == 0
    assert stub.calls == []
    assert result.status == "unsupported"
    assert result.error is not None
    assert result.error.type == "unsupported_format"
    assert result.error.message
    assert result.output is None


@pytest.mark.parametrize("input_name", ["input.docx", "INPUT.DOCX", "input.DocX", "a.tar.docx"])
def test_the_extension_is_matched_case_insensitively(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, input_name: str
) -> None:
    stub = stub_dump(monkeypatch, entrypoint, returns("text"))

    code, input_path, out_dir = invoke(entrypoint, tmp_path, "default", input_name)

    assert code == 0
    assert stub.calls == [input_path]
    assert read_result(out_dir).status == "ok"


@pytest.mark.parametrize(("length", "kept"), [(0, 0), (1999, 1999), (2000, 2000), (2001, 2000)])
def test_an_exception_is_an_error_named_after_its_class(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, length: int, kept: int
) -> None:
    message = "".join("Aä😀"[index % 3] for index in range(length))
    stub_dump(monkeypatch, entrypoint, raises(DumpBrokeError(message)))

    code, _, out_dir = invoke(entrypoint, tmp_path, "default", "input.docx")

    result = read_result(out_dir)
    assert code == 0
    assert result.status == "error"
    assert result.error is not None
    assert result.error.type == "DumpBrokeError"
    assert result.error.message == message[:kept]
    assert result.output is None


def corrupt_package(path: Path) -> None:
    path.write_bytes(b"PK\x03\x04 this is not a complete ZIP archive")


def package_without_main_part(path: Path) -> None:
    with zipfile.ZipFile(path, "w") as package:
        package.writestr("[Content_Types].xml", "<Types/>")
        package.writestr("docProps/core.xml", "<coreProperties/>")


def empty_file(path: Path) -> None:
    path.write_bytes(b"")


@pytest.mark.parametrize(
    ("make", "error_type"),
    [
        (corrupt_package, "BadZipFile"),
        (empty_file, "BadZipFile"),
        (package_without_main_part, "DocxPackageError"),
    ],
)
def test_a_file_that_is_not_a_readable_docx_package_is_an_error(
    entrypoint: ModuleType, tmp_path: Path, make: Callable[[Path], None], error_type: str
) -> None:
    (tmp_path / "in").mkdir()
    make(tmp_path / "in" / "input.docx")

    code, _, out_dir = invoke(entrypoint, tmp_path, "default", "input.docx")

    result = read_result(out_dir)
    assert code == 0
    assert result.status == "error"
    assert result.error is not None
    assert result.error.type == error_type
    assert result.output is None


def test_a_missing_input_is_an_error(entrypoint: ModuleType, tmp_path: Path) -> None:
    code, _, out_dir = invoke(entrypoint, tmp_path, "default", "input.docx")

    result = read_result(out_dir)
    assert code == 0
    assert result.status == "error"
    assert result.error is not None
    assert result.error.type == "FileNotFoundError"


# --------------------------------------------------------------------------
# Writing the result
# --------------------------------------------------------------------------


def test_the_result_is_readable_by_the_host_user(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    stub_dump(monkeypatch, entrypoint, returns("text"))

    invoke(entrypoint, tmp_path, "default", "input.docx")

    assert stat.S_IMODE((tmp_path / "out" / "result.json").stat().st_mode) == 0o644


def test_a_failed_write_leaves_nothing_behind_and_exits_nonzero(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def broken_fsync(_fd: int) -> None:
        raise OSError(errno.EIO, "simulated I/O error")

    stub_dump(monkeypatch, entrypoint, returns("text"))
    monkeypatch.setattr(os, "fsync", broken_fsync)

    code, _, out_dir = invoke(entrypoint, tmp_path, "default", "input.docx")

    assert code == 1
    assert list(out_dir.iterdir()) == []


def test_a_missing_output_directory_exits_nonzero(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    stub_dump(monkeypatch, entrypoint, returns("text"))

    code = entrypoint.main(
        ["--config", "default", str(tmp_path / "input.docx"), str(tmp_path / "absent" / "x.json")]
    )

    assert code == 1
    assert not (tmp_path / "absent").exists()


def run_script(*args: str) -> subprocess.CompletedProcess[bytes]:
    """The entrypoint as a process, as the image runs it."""
    return subprocess.run(
        [sys.executable, "-I", str(ENTRYPOINT), *args], capture_output=True, check=False, timeout=60
    )


@pytest.mark.parametrize(("content", "status"), [(b"", "error"), (None, "ok")])
def test_as_a_process_it_exits_zero_once_a_result_is_written(
    tmp_path: Path, content: bytes | None, status: str
) -> None:
    input_path = tmp_path / "in" / "input.docx"
    if content is None:
        write_docx(input_path, "Absatz.")
    else:
        input_path.parent.mkdir()
        input_path.write_bytes(content)
    out_dir = tmp_path / "out"
    out_dir.mkdir()

    completed = run_script("--config", "default", str(input_path), str(out_dir / "r.json"))

    assert completed.returncode == 0, completed.stderr
    assert sorted(entry.name for entry in out_dir.iterdir()) == ["r.json"]
    assert parse_result((out_dir / "r.json").read_bytes()).status == status


def test_as_a_process_without_an_output_path_it_writes_nothing_and_fails(tmp_path: Path) -> None:
    out_dir = tmp_path / "out"
    out_dir.mkdir()

    completed = run_script("--config", "default", str(tmp_path / "input.docx"))

    assert completed.returncode == 2
    assert list(out_dir.iterdir()) == []


# --------------------------------------------------------------------------
# Values kept in step by hand
# --------------------------------------------------------------------------

ENTRYPOINT_IN_IMAGE = "/opt/adapter/entrypoint.py"


def dockerfile_instructions() -> list[str]:
    """The Dockerfile's instructions with continuation lines joined and comments dropped."""
    joined = re.sub(r"\\\n", " ", DOCKERFILE.read_text(encoding="utf-8"))
    lines = (line.strip() for line in joined.splitlines())
    return [line for line in lines if line and not line.startswith("#")]


def test_the_entrypoint_mirrors_adapter_yaml(entrypoint: ModuleType, spec: AdapterSpec) -> None:
    assert spec.name == ADAPTER_DIR.name == "raw-text"
    assert spec.engine == entrypoint.ENGINE_NAME
    assert spec.engine_version == entrypoint.ENGINE_VERSION
    assert sorted(entrypoint.CONFIGS) == sorted(spec.configs) == ["default"]
    assert sorted(entrypoint.SUPPORTED_EXTENSIONS) == sorted(spec.supports) == ["docx"]


def test_adapter_yaml_declares_the_baseline_contract(spec: AdapterSpec) -> None:
    assert spec.image_repository == f"docularity/adapter-{spec.name}"
    assert spec.image_digest is not None
    assert spec.nondeterministic is False
    assert spec.license == "MIT"
    assert spec.maintainers == ("docularity maintainers",)


def test_the_entrypoint_needs_nothing_but_the_standard_library() -> None:
    """The image installs no package, so every import must come with the interpreter."""
    tree = ast.parse(ENTRYPOINT.read_text(encoding="utf-8"))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0
            assert node.module is not None
            modules.add(node.module.split(".")[0])

    assert "zipfile" in modules
    assert sorted(modules - sys.stdlib_module_names) == []


def test_the_image_installs_nothing_and_runs_the_entrypoint_unprivileged() -> None:
    instructions = dockerfile_instructions()
    keywords = [line.split(maxsplit=1)[0] for line in instructions]
    copies = [line for line in instructions if line.startswith("COPY ")]
    entry = next(line for line in instructions if line.startswith("ENTRYPOINT "))

    assert sorted(set(keywords)) == ["COPY", "ENTRYPOINT", "ENV", "FROM", "USER", "WORKDIR"]
    assert copies == [f"COPY entrypoint.py {ENTRYPOINT_IN_IMAGE}"]
    assert json.loads(entry.removeprefix("ENTRYPOINT ")) == [
        "/usr/local/bin/python",
        ENTRYPOINT_IN_IMAGE,
    ]
    assert "USER 65534:65534" in instructions


def test_the_image_is_built_for_a_read_only_root_filesystem() -> None:
    instructions = dockerfile_instructions()
    base = next(line for line in instructions if line.startswith("FROM "))
    env = " ".join(line.removeprefix("ENV ") for line in instructions if line.startswith("ENV "))
    settings = dict(item.split("=", 1) for item in env.split())

    assert re.fullmatch(r"FROM \S+@sha256:[0-9a-f]{64}", base)
    assert settings["PYTHONDONTWRITEBYTECODE"] == "1"
    for name in ("HOME", "TMPDIR", "XDG_CACHE_HOME"):
        assert Path(settings[name]).is_relative_to("/tmp"), name
