"""Rules of this adapter's entrypoint, checked without the engine and without Docker.

The engine call is replaced in-process, so these tests pin down what the
entrypoint itself guarantees whatever the engine does: the config and format
gates, the error mapping, the unmodified pass-through, the single atomic result
file and the exit codes. A stand-in for the engine's converter module checks
that the ``default`` config makes exactly the documented calls. The tests also
tie together the values that are kept in step by hand (the entrypoint's
constants, ``adapter.yaml`` and the Dockerfile's install lock), because nothing
else does. The built image is exercised by ``docularity adapter test``.
"""

from __future__ import annotations

import errno
import importlib.util
import json
import os
import re
import stat
import subprocess
import sys
from collections.abc import Callable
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
LOCK = ADAPTER_DIR / "requirements.lock"
RESULT_SCHEMA: dict[str, Any] = json.loads(
    (repo_root(ADAPTER_DIR) / "schemas" / "result.v1.json").read_text(encoding="utf-8")
)

#: The index the installation guide gives for CPU-only PyTorch on Linux.
CPU_ONLY_INDEX = "https://download.pytorch.org/whl/cpu"

type Convert = Callable[[Path], tuple[str, float]]
type Call = tuple[tuple[object, ...], dict[str, object]]


class EngineStub:
    """Stands in for the engine call and records every path it was asked to convert."""

    def __init__(self, behaviour: Convert) -> None:
        self.behaviour = behaviour
        self.calls: list[Path] = []

    def __call__(self, input_path: Path) -> tuple[str, float]:
        self.calls.append(input_path)
        return self.behaviour(input_path)


class ConversionBrokeError(Exception):
    """A type no library defines, so a reported type name can only have come from it."""


class FakeDocument:
    def __init__(self, engine: FakeConverterModule) -> None:
        self._engine = engine

    def export_to_markdown(self, *args: object, **kwargs: object) -> str:
        self._engine.exported.append((args, kwargs))
        return self._engine.markdown


class FakeConversion:
    def __init__(self, engine: FakeConverterModule) -> None:
        self.document = FakeDocument(engine)


class FakeConverterModule:
    """Stands in for the engine's ``document_converter`` module and records every call."""

    def __init__(self, markdown: str = "", failure: Exception | None = None) -> None:
        self.markdown = markdown
        self.failure = failure
        self.constructed: list[Call] = []
        self.converted: list[Call] = []
        self.exported: list[Call] = []

    def install(self, monkeypatch: pytest.MonkeyPatch) -> None:
        engine = self

        class DocumentConverter:
            def __init__(self, *args: object, **kwargs: object) -> None:
                engine.constructed.append((args, kwargs))

            def convert(self, *args: object, **kwargs: object) -> FakeConversion:
                engine.converted.append((args, kwargs))
                if engine.failure is not None:
                    raise engine.failure
                return FakeConversion(engine)

        package = ModuleType("docling")
        module = ModuleType("docling.document_converter")
        monkeypatch.setattr(module, "DocumentConverter", DocumentConverter, raising=False)
        monkeypatch.setattr(package, "document_converter", module, raising=False)
        monkeypatch.setitem(sys.modules, "docling", package)
        monkeypatch.setitem(sys.modules, "docling.document_converter", module)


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


def stub_engine(
    monkeypatch: pytest.MonkeyPatch, entrypoint: ModuleType, behaviour: Convert
) -> EngineStub:
    stub = EngineStub(behaviour)
    monkeypatch.setattr(entrypoint, "convert_default", stub)
    return stub


def returns(markdown: str, wall_ms: float = 12.5) -> Convert:
    return lambda _path: (markdown, wall_ms)


def raises(exc: Exception) -> Convert:
    def convert(_path: Path) -> tuple[str, float]:
        raise exc

    return convert


def unreachable(_path: Path) -> tuple[str, float]:
    raise AssertionError("the engine must not be called")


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

AWKWARD_MARKDOWN = (
    "# Title\r\n\n  leading\t \ntrailing   \n\n\n\n„Zitat“\u00a0nbsp\u202fnnbsp 😀 \\_kept\\_ "
    "&lt;b&gt; &amp; | a | b &#124; c |\nline  \nbreak\n"
)


@pytest.mark.parametrize("markdown", ["", AWKWARD_MARKDOWN])
def test_ok_carries_the_engine_markdown_unmodified(
    entrypoint: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    spec: AdapterSpec,
    markdown: str,
) -> None:
    stub = stub_engine(monkeypatch, entrypoint, returns(markdown, wall_ms=12.5))

    code, input_path, out_dir = invoke(entrypoint, tmp_path, "default", "input.docx")

    result = read_result(out_dir)
    assert code == 0
    assert stub.calls == [input_path]
    assert result.status == "ok"
    assert result.output is not None
    assert result.output.format == "markdown"
    assert result.output.content == markdown
    assert result.error is None
    assert result.engine.name == spec.engine
    assert result.adapter_timings is not None
    assert result.adapter_timings.wall_ms == 12.5


@pytest.mark.parametrize("config", ["fancy", "Default", "default ", ""])
def test_an_unknown_config_is_an_error_and_never_reaches_the_engine(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, config: str
) -> None:
    stub = stub_engine(monkeypatch, entrypoint, unreachable)

    code, _, out_dir = invoke(entrypoint, tmp_path, config, "input.docx")

    result = read_result(out_dir)
    assert code == 0
    assert stub.calls == []
    assert result.status == "error"
    assert result.error is not None
    assert result.error.type == "unknown_config"
    assert result.output is None


@pytest.mark.parametrize(
    "input_name", ["notes.txt", "input.xyz", "input.doc", "input.docx.txt", "no-extension"]
)
def test_an_unsupported_extension_is_unsupported_and_never_reaches_the_engine(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, input_name: str
) -> None:
    stub = stub_engine(monkeypatch, entrypoint, unreachable)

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
    stub = stub_engine(monkeypatch, entrypoint, returns("text"))

    code, input_path, out_dir = invoke(entrypoint, tmp_path, "default", input_name)

    assert code == 0
    assert stub.calls == [input_path]
    assert read_result(out_dir).status == "ok"


@pytest.mark.parametrize(("length", "kept"), [(0, 0), (1999, 1999), (2000, 2000), (2001, 2000)])
def test_an_engine_exception_is_an_error_named_after_its_class(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, length: int, kept: int
) -> None:
    message = "".join("Aä😀"[index % 3] for index in range(length))
    stub_engine(monkeypatch, entrypoint, raises(ConversionBrokeError(message)))

    code, _, out_dir = invoke(entrypoint, tmp_path, "default", "input.docx")

    result = read_result(out_dir)
    assert code == 0
    assert result.status == "error"
    assert result.error is not None
    assert result.error.type == "ConversionBrokeError"
    assert result.error.message == message[:kept]
    assert result.output is None


def test_the_engine_version_is_read_from_the_installed_package_at_run_time(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    asked: list[str] = []

    def version(distribution: str) -> str:
        asked.append(distribution)
        return "9.8.7"

    monkeypatch.setattr(entrypoint.metadata, "version", version)
    stub_engine(monkeypatch, entrypoint, returns("text"))

    invoke(entrypoint, tmp_path, "default", "input.docx")

    assert read_result(tmp_path / "out").engine.version == "9.8.7"
    assert set(asked) == {entrypoint.DISTRIBUTION}


# --------------------------------------------------------------------------
# The default config is the documented basic usage
# --------------------------------------------------------------------------


@pytest.mark.parametrize("markdown", ["", AWKWARD_MARKDOWN])
def test_the_default_config_makes_exactly_the_documented_calls(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, markdown: str
) -> None:
    engine = FakeConverterModule(markdown=markdown)
    engine.install(monkeypatch)

    code, input_path, out_dir = invoke(entrypoint, tmp_path, "default", "input.docx")

    result = read_result(out_dir)
    assert code == 0
    assert engine.constructed == [((), {})]
    assert engine.converted == [((str(input_path),), {})]
    assert engine.exported == [((), {})]
    assert result.status == "ok"
    assert result.output is not None
    assert result.output.content == markdown
    assert result.adapter_timings is not None
    assert result.adapter_timings.wall_ms >= 0


def test_a_failed_conversion_reports_the_engine_exception(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    engine = FakeConverterModule(failure=ConversionBrokeError("could not load document"))
    engine.install(monkeypatch)

    code, _, out_dir = invoke(entrypoint, tmp_path, "default", "input.docx")

    result = read_result(out_dir)
    assert code == 0
    assert engine.exported == []
    assert result.status == "error"
    assert result.error is not None
    assert result.error.type == "ConversionBrokeError"
    assert result.error.message == "could not load document"
    assert result.output is None


# --------------------------------------------------------------------------
# Writing the result
# --------------------------------------------------------------------------


def test_the_result_is_readable_by_the_host_user(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    stub_engine(monkeypatch, entrypoint, returns("text"))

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

    stub_engine(monkeypatch, entrypoint, returns("text"))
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

    stub_engine(monkeypatch, entrypoint, returns("text"))
    monkeypatch.setattr(os, "fsync", broken_fsync)

    code, _, out_dir = invoke(entrypoint, tmp_path, "default", "input.docx")

    assert code == 1
    assert list(out_dir.iterdir()) == []


def test_a_missing_output_directory_exits_nonzero(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    stub_engine(monkeypatch, entrypoint, returns("text"))

    code = entrypoint.main(
        ["--config", "default", str(tmp_path / "input.docx"), str(tmp_path / "absent" / "x.json")]
    )

    assert code == 1
    assert not (tmp_path / "absent").exists()


def run_script(*args: str) -> subprocess.CompletedProcess[bytes]:
    """The entrypoint as a process, as the image runs it (the engine is never imported here)."""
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


#: ``name==version`` or ``name[extra]==version``: one exact version, nothing floating
#: (no wildcard, range or second specifier).
EXACT_PIN = re.compile(r"[A-Za-z0-9._-]+(\[[\w,-]+\])?==[0-9][0-9A-Za-z.+!_-]*")
SHA256_OPTION = re.compile(r"--hash=sha256:[0-9a-f]{64}")


def joined_lines(path: Path) -> list[str]:
    """Lines with continuations joined and comments and blank lines dropped."""
    joined = re.sub(r"\\\n", " ", path.read_text(encoding="utf-8"))
    lines = (line.strip() for line in joined.splitlines())
    return [line for line in lines if line and not line.startswith("#")]


def dockerfile_instructions() -> list[str]:
    """The Dockerfile's instructions with continuation lines joined and comments dropped."""
    return joined_lines(DOCKERFILE)


def install_instruction() -> str:
    return next(line for line in dockerfile_instructions() if line.startswith("RUN pip install"))


def lock_entries() -> dict[str, list[str]]:
    """Each requirement of the lock with its hash options."""
    entries: dict[str, list[str]] = {}
    for line in joined_lines(LOCK):
        requirement, *options = line.split()
        assert requirement not in entries, f"{requirement} is listed twice"
        entries[requirement] = options
    return entries


def pip_install() -> tuple[list[str], list[str]]:
    """Options of the image's ``pip install`` and the requirements of the lock it installs.

    Options are written as single tokens (``--option=value``), so a stray value
    would show up as an operand; the only operand is the lock.
    """
    tokens = install_instruction().split("&&", 1)[0].split()[3:]
    options = [token for token in tokens if token.startswith("-")]
    operands = [token for token in tokens if not token.startswith("-")]
    assert operands == [tokens[tokens.index("-r") + 1]], operands
    return options, list(lock_entries())


def canonical(requirement: str) -> str:
    name = re.split(r"[\[=]", requirement, maxsplit=1)[0]
    return re.sub(r"[-_.]+", "-", name).lower()


def test_the_entrypoint_mirrors_adapter_yaml(entrypoint: ModuleType, spec: AdapterSpec) -> None:
    assert spec.engine == entrypoint.ENGINE_NAME
    assert spec.name == entrypoint.DISTRIBUTION
    assert sorted(entrypoint.CONFIGS) == sorted(spec.configs)
    assert sorted(entrypoint.SUPPORTED_EXTENSIONS) == sorted(spec.supports)


def test_the_image_installs_exactly_the_declared_engine_version(
    entrypoint: ModuleType, spec: AdapterSpec
) -> None:
    options, requirements = pip_install()
    engine_requirement = f"{entrypoint.DISTRIBUTION}=={spec.engine_version}"
    names = [canonical(requirement) for requirement in requirements]
    versions = {canonical(item): item.split("==", 1)[1] for item in requirements}

    assert engine_requirement in requirements
    assert spec.configs["default"].options["install"] == engine_requirement
    assert [item for item in requirements if not EXACT_PIN.fullmatch(item)] == []
    assert len(names) == len(set(names))
    assert {"--require-hashes", "--no-deps", "--only-binary=:all:", "--compile"} <= set(options)
    assert install_instruction().split("&&")[1].split()[:2] == ["pip", "check"]
    # The engine's code ships in this distribution, which the metapackage pins to its own version.
    assert versions["docling-slim"] == spec.engine_version


def test_every_locked_file_is_pinned_by_its_hash() -> None:
    for requirement, options in lock_entries().items():
        assert all(SHA256_OPTION.fullmatch(option) for option in options), options
        # One universal wheel, or one wheel each for linux/arm64 and linux/amd64.
        assert len(set(options)) == len(options) in (1, 2), requirement


def test_the_image_installs_the_lock_and_nothing_else() -> None:
    instructions = dockerfile_instructions()
    run = install_instruction()
    tokens = run.split()
    lock_target = tokens[tokens.index("-r") + 1]
    copy = next(line for line in instructions if line.startswith("COPY requirements.lock "))

    assert copy.split() == ["COPY", "requirements.lock", lock_target]
    assert sum(line.startswith("RUN ") for line in instructions) == 1
    # Hash-checked bytecode (ADR 0026): the build's SOURCE_DATE_EPOCH reaches pip.
    assert instructions.index("ARG SOURCE_DATE_EPOCH") < instructions.index(run)


def test_pytorch_comes_from_the_documented_cpu_only_index(spec: AdapterSpec) -> None:
    options, requirements = pip_install()
    versions = dict(requirement.split("==", 1) for requirement in requirements)

    assert f"--extra-index-url={CPU_ONLY_INDEX}" in options
    assert spec.configs["default"].options["extra_index_url"] == CPU_ONLY_INDEX
    assert versions["torch"].endswith("+cpu")
    assert versions["torchvision"].endswith("+cpu")


def test_the_image_is_built_for_an_offline_read_only_root_filesystem() -> None:
    instructions = dockerfile_instructions()
    base = next(line for line in instructions if line.startswith("FROM "))
    env = " ".join(line.removeprefix("ENV ") for line in instructions if line.startswith("ENV "))
    settings = dict(item.split("=", 1) for item in env.split())
    user = next(line for line in instructions if line.startswith("USER "))
    entry = next(line for line in instructions if line.startswith("ENTRYPOINT "))

    assert re.fullmatch(r"FROM \S+@sha256:[0-9a-f]{64}", base)
    assert settings["PYTHONDONTWRITEBYTECODE"] == "1"
    for name in ("HOME", "TMPDIR", "XDG_CACHE_HOME", "HF_HOME"):
        assert Path(settings[name]).is_relative_to("/tmp"), name
    assert settings["HF_HUB_OFFLINE"] == "1"
    assert settings["HF_HUB_DISABLE_TELEMETRY"] == "1"
    assert not any(line.startswith("VOLUME") for line in instructions)
    assert user.removeprefix("USER ").split(":")[0] not in ("0", "root")
    assert isinstance(json.loads(entry.removeprefix("ENTRYPOINT ")), list)
