"""Rules of this adapter's entrypoint, checked without the engine and without Docker.

The engine call is replaced in-process, so these tests pin down what the
entrypoint itself guarantees whatever the engine does: the config and format
gates, the error mapping, the unmodified pass-through, the single atomic result
file and the exit codes. A stand-in for the engine's ``xberg`` module checks
that the ``default`` config makes exactly the documented calls. The tests also
tie together the values that are kept in step by hand (the entrypoint's
constants, ``adapter.yaml``, the Dockerfile and the hash-pinned install lock),
because nothing else does. The built image is exercised by
``docularity adapter test``.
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
from dataclasses import dataclass, field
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


@dataclass(frozen=True)
class FakeDocument:
    content: str


@dataclass(frozen=True)
class FakeErrorItem:
    error_type: str
    message: str


@dataclass(frozen=True)
class FakeEnvelope:
    results: list[FakeDocument]
    errors: list[FakeErrorItem]


@dataclass
class FakeClock:
    """Stands in for the entrypoint's ``time`` module: it moves only when the fake engine works."""

    now: float = 1000.0

    def perf_counter(self) -> float:
        return self.now


@dataclass
class FakeEngine:
    """Stands in for the engine's ``xberg`` module and records every call made to it.

    Building the input or the config advances ``clock`` by ``build_seconds`` and
    ``extract`` by ``extract_seconds``, so a test can tell which calls a timing covers.
    """

    documents: list[str] = field(default_factory=lambda: [""])
    errors: list[FakeErrorItem] = field(default_factory=list[FakeErrorItem])
    failure: Exception | None = None
    clock: FakeClock = field(default_factory=FakeClock)
    build_seconds: float = 0.0
    extract_seconds: float = 0.0
    inputs: list[tuple[object, Call]] = field(default_factory=list[tuple[object, Call]])
    configs: list[tuple[object, Call]] = field(default_factory=list[tuple[object, Call]])
    extracted: list[Call] = field(default_factory=list[Call])

    def install(self, monkeypatch: pytest.MonkeyPatch) -> None:
        engine = self

        class ExtractInput:
            def __init__(self, *args: object, **kwargs: object) -> None:
                engine.clock.now += engine.build_seconds
                engine.inputs.append((self, (args, kwargs)))

        class ExtractionConfig:
            def __init__(self, *args: object, **kwargs: object) -> None:
                engine.clock.now += engine.build_seconds
                engine.configs.append((self, (args, kwargs)))

        async def extract(*args: object, **kwargs: object) -> FakeEnvelope:
            engine.clock.now += engine.extract_seconds
            engine.extracted.append((args, kwargs))
            if engine.failure is not None:
                raise engine.failure
            documents = [FakeDocument(content) for content in engine.documents]
            return FakeEnvelope(results=documents, errors=list(engine.errors))

        module = ModuleType("xberg")
        monkeypatch.setattr(module, "ExtractInput", ExtractInput, raising=False)
        monkeypatch.setattr(module, "ExtractionConfig", ExtractionConfig, raising=False)
        monkeypatch.setattr(module, "extract", extract, raising=False)
        monkeypatch.setitem(sys.modules, "xberg", module)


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
    "# Title\r\n\n  leading\t \ntrailing   \n\n\n\n„Zitat“\u00a0nbsp\u202fnnbsp 😀 \\# kept "
    "\\<b\\> AT\\&T [<u>link</u>](https://example.org/?a=1&amp;b=2) | a \\| b |\n"
    "<!-- end list -->\n\n[^1]:\n    Footnote.\n"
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
# The default config is the documented basic usage with Markdown content
# --------------------------------------------------------------------------


@pytest.mark.parametrize("markdown", ["", AWKWARD_MARKDOWN])
def test_the_default_config_makes_exactly_the_documented_calls(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, markdown: str
) -> None:
    engine = FakeEngine(documents=[markdown])
    engine.install(monkeypatch)

    code, input_path, out_dir = invoke(entrypoint, tmp_path, "default", "input.docx")

    result = read_result(out_dir)
    assert code == 0
    assert [call for _, call in engine.inputs] == [((), {"kind": "uri", "uri": str(input_path)})]
    assert [call for _, call in engine.configs] == [((), {"output_format": "markdown"})]
    [(source, _)] = engine.inputs
    [(config, _)] = engine.configs
    [((argument,), kwargs)] = engine.extracted
    assert argument is source
    assert list(kwargs) == ["config"]
    assert kwargs["config"] is config
    assert result.status == "ok"
    assert result.output is not None
    assert result.output.content == markdown
    assert result.adapter_timings is not None
    assert result.adapter_timings.wall_ms >= 0


def test_wall_ms_is_the_time_spent_in_extract_alone_in_milliseconds(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    engine = FakeEngine(documents=["text"], build_seconds=7.0, extract_seconds=0.25)
    engine.install(monkeypatch)
    monkeypatch.setattr(entrypoint, "time", engine.clock)

    invoke(entrypoint, tmp_path, "default", "input.docx")

    result = read_result(tmp_path / "out")
    assert result.adapter_timings is not None
    assert result.adapter_timings.wall_ms == 250.0


def test_the_first_result_is_the_output_as_the_documentation_reads_it(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    FakeEngine(documents=["first document", "second document"]).install(monkeypatch)

    invoke(entrypoint, tmp_path, "default", "input.docx")

    result = read_result(tmp_path / "out")
    assert result.output is not None
    assert result.output.content == "first document"


def test_a_failed_extraction_reports_the_engine_exception(
    entrypoint: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    engine = FakeEngine(failure=ConversionBrokeError("Parsing error: not a ZIP archive"))
    engine.install(monkeypatch)

    code, _, out_dir = invoke(entrypoint, tmp_path, "default", "input.docx")

    result = read_result(out_dir)
    assert code == 0
    assert len(engine.extracted) == 1
    assert result.status == "error"
    assert result.error is not None
    assert result.error.type == "ConversionBrokeError"
    assert result.error.message == "Parsing error: not a ZIP archive"
    assert result.output is None


@pytest.mark.parametrize(
    ("errors", "message"),
    [
        ([], "the engine returned no result and no error"),
        (
            [FakeErrorItem("parsing", "bad archive"), FakeErrorItem("io", "gone")],
            "parsing: bad archive; io: gone",
        ),
    ],
)
def test_an_envelope_without_a_result_is_an_error_carrying_the_engine_errors(
    entrypoint: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    errors: list[FakeErrorItem],
    message: str,
) -> None:
    FakeEngine(documents=[], errors=errors).install(monkeypatch)

    code, _, out_dir = invoke(entrypoint, tmp_path, "default", "input.docx")

    result = read_result(out_dir)
    assert code == 0
    assert result.status == "error"
    assert result.error is not None
    assert result.error.type == "NoResultError"
    assert result.error.message == message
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

#: ``name==version``: one exact version, nothing floating (no wildcard, range or extra).
EXACT_PIN = re.compile(r"[A-Za-z0-9._-]+==[0-9][0-9A-Za-z.+!_-]*")
SHA256_OPTION = re.compile(r"--hash=sha256:[0-9a-f]{64}")


def joined_lines(path: Path) -> list[str]:
    """Lines with continuations joined and comments and blank lines dropped."""
    joined = re.sub(r"\\\n", " ", path.read_text(encoding="utf-8"))
    lines = (line.strip() for line in joined.splitlines())
    return [line for line in lines if line and not line.startswith("#")]


def dockerfile_instructions() -> list[str]:
    return joined_lines(DOCKERFILE)


def lock_entries() -> dict[str, list[str]]:
    """Each requirement of the lock with its hash options."""
    entries: dict[str, list[str]] = {}
    for line in joined_lines(LOCK):
        requirement, *options = line.split()
        assert requirement not in entries, f"{requirement} is listed twice"
        entries[requirement] = options
    return entries


def install_instruction() -> list[str]:
    run = next(line for line in dockerfile_instructions() if line.startswith("RUN pip install"))
    return run.split()


def test_the_entrypoint_mirrors_adapter_yaml(entrypoint: ModuleType, spec: AdapterSpec) -> None:
    assert spec.engine == entrypoint.ENGINE_NAME
    assert spec.name == entrypoint.DISTRIBUTION
    assert sorted(entrypoint.CONFIGS) == sorted(spec.configs)
    assert sorted(entrypoint.SUPPORTED_EXTENSIONS) == sorted(spec.supports)
    assert spec.configs["default"].options["config"] == {"output_format": entrypoint.OUTPUT_FORMAT}


def test_the_lock_pins_exactly_the_declared_engine_version_with_published_hashes(
    entrypoint: ModuleType, spec: AdapterSpec
) -> None:
    entries = lock_entries()
    engine_requirement = f"{entrypoint.DISTRIBUTION}=={spec.engine_version}"

    assert list(entries) == [engine_requirement]
    assert spec.configs["default"].options["install"] == engine_requirement
    for requirement, options in entries.items():
        assert EXACT_PIN.fullmatch(requirement), requirement
        assert options, f"{requirement} has no hash"
        assert all(SHA256_OPTION.fullmatch(option) for option in options), options
        assert len(set(options)) == len(options) == 2, "one wheel each for arm64 and amd64"


def test_the_image_installs_the_lock_and_nothing_else() -> None:
    instructions = dockerfile_instructions()
    tokens = install_instruction()
    before_check = tokens[: tokens.index("&&")]
    options = [token for token in before_check[3:] if token.startswith("-")]
    operands = [token for token in before_check[3:] if not token.startswith("-")]
    lock_target = before_check[before_check.index("-r") + 1]
    copy = next(line for line in instructions if line.startswith("COPY requirements.lock "))

    assert operands == [lock_target]
    assert copy.split() == ["COPY", "requirements.lock", lock_target]
    assert {"--require-hashes", "--no-deps", "--only-binary=:all:", "--compile"} <= set(options)
    assert tokens[tokens.index("&&") + 1 : tokens.index("&&") + 3] == ["pip", "check"]
    assert sum(line.startswith("RUN ") for line in instructions) == 1
    # Hash-checked bytecode (ADR 0026): the build's SOURCE_DATE_EPOCH reaches pip.
    run = next(line for line in instructions if line.startswith("RUN pip install"))
    assert instructions.index("ARG SOURCE_DATE_EPOCH") < instructions.index(run)


def test_the_image_is_built_for_an_offline_read_only_root_filesystem() -> None:
    instructions = dockerfile_instructions()
    base = next(line for line in instructions if line.startswith("FROM "))
    env = " ".join(line.removeprefix("ENV ") for line in instructions if line.startswith("ENV "))
    settings = dict(item.split("=", 1) for item in env.split())
    user = next(line for line in instructions if line.startswith("USER "))
    entry = next(line for line in instructions if line.startswith("ENTRYPOINT "))

    assert re.fullmatch(r"FROM \S+@sha256:[0-9a-f]{64}", base)
    assert settings["PYTHONDONTWRITEBYTECODE"] == "1"
    for name in ("HOME", "TMPDIR", "XDG_CACHE_HOME", "XBERG_CACHE_DIR", "HF_HUB_CACHE"):
        assert Path(settings[name]).is_relative_to("/tmp"), name
    assert settings["HF_HUB_OFFLINE"] == "1"
    assert not any(name.startswith("XBERG_") and name != "XBERG_CACHE_DIR" for name in settings)
    assert not any(line.startswith("VOLUME") for line in instructions)
    assert user.removeprefix("USER ").split(":")[0] not in ("0", "root")
    command = json.loads(entry.removeprefix("ENTRYPOINT "))
    assert command == ["/usr/local/bin/python", "/opt/adapter/entrypoint.py"]
    assert f"COPY {ENTRYPOINT.name} {command[-1]}" in instructions
