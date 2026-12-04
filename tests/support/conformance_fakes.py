"""A pretend adapter image for testing the conformance suite without Docker.

:class:`FakeAdapter` is a behavior for :class:`support.fake_runtime.FakeRuntime`:
it reads the request the suite sends (``--config <name> /in/<file>
/out/result.json``) and answers the way a conforming adapter would. ``flaw``
names the one rule it breaks instead, so each check of the suite can be shown
to fail on exactly the violation it exists for. Facts the container runtime
reports (network, mounts, removal) are not the adapter's doing; tests change
those with ``FakeRuntime(facts_override=...)``.

The engine is an invention; no real product is named here.
"""

from __future__ import annotations

import dataclasses
import itertools
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Literal

from docularity.adapters.runtime import IN_MOUNT, ContainerRequest
from docularity.canonical import sha256_bytes
from support.fake_runtime import FakeBehavior, result_document

type Flaw = Literal[
    "none",
    "stray-file",
    "lenient-config",
    "config-unsupported",
    "config-exit-code",
    "crash-unsupported",
    "unsupported-as-error",
    "wrong-engine",
    "wrong-version",
    "ok-exit-code",
    "convert-error",
    "convert-garbage",
    "convert-crash",
    "hang",
    "late",
    "crash-on-repeat",
    "flaky",
    "unstoppable",
]

#: How long the pretend conversion takes. A harness timeout below it expires.
CONVERSION_S = 0.05


@dataclass
class FakeAdapter:
    """A pretend adapter image whose engine is ``engine`` ``engine_version``."""

    engine: str
    engine_version: str = "1.0"
    configs: tuple[str, ...] = ("default",)
    supports: tuple[str, ...] = ("docx",)
    flaw: Flaw = "none"
    _runs: itertools.count[int] = field(default_factory=itertools.count, init=False)
    _converted: set[Path] = field(default_factory=set[Path], init=False)

    def __call__(self, request: ContainerRequest) -> FakeBehavior:
        number = next(self._runs)
        flag, config, input_arg, _ = request.args
        assert flag == "--config"
        if request.timeout_s < CONVERSION_S and self.flaw != "unstoppable":
            return FakeBehavior(timed_out=True)
        if config not in self.configs and self.flaw != "lenient-config":
            return self._answer(
                "unsupported" if self.flaw == "config-unsupported" else "error",
                error=("unknown_config", f"unknown config {config!r}"),
                exit_code=1 if self.flaw == "config-exit-code" else 0,
            )
        input_path = PurePosixPath(input_arg)
        assert input_path.parent == PurePosixPath(IN_MOUNT)
        if input_path.suffix.removeprefix(".") not in self.supports:
            if self.flaw == "crash-unsupported":
                return FakeBehavior(exit_code=3, stderr=b"Traceback: cannot read this format\n")
            if self.flaw == "unsupported-as-error":
                return self._answer("error", error=("bad_input", "cannot read this format"))
            return self._answer("unsupported", error=("unsupported_format", "not declared"))
        if self.flaw == "hang":
            return FakeBehavior(timed_out=True, stderr=b"still converting\n")
        if self.flaw == "convert-error":
            return self._answer("error", error=("ParseError", "cannot parse the document"))
        if self.flaw == "convert-garbage":
            return FakeBehavior(result=b"<html>not json</html>", stderr=b"wrote html\n")
        if self.flaw == "convert-crash":
            return FakeBehavior(exit_code=1, stderr=b"OSError: [Errno 30] Read-only file system\n")
        repeat = request.input_dir in self._converted
        self._converted.add(request.input_dir)
        if self.flaw == "crash-on-repeat" and repeat:
            return FakeBehavior(exit_code=1, stderr=b"cache from the last run is corrupt\n")
        data = (request.input_dir / input_path.name).read_bytes()
        content = f"# Converted\n\nInput SHA-256 {sha256_bytes(data)}.\n"
        if self.flaw == "flaky":
            content += f"\nRun {number}.\n"
        if self.flaw == "stray-file":
            (request.output_dir / "debug.log").write_text("converted\n", encoding="utf-8")
        answer = self._answer(
            "ok", content=content, exit_code=1 if self.flaw == "ok-exit-code" else 0
        )
        if self.flaw == "late":
            return dataclasses.replace(answer, timed_out=True)
        return answer

    def _answer(
        self,
        status: str,
        *,
        content: str | None = None,
        error: tuple[str, str] | None = None,
        exit_code: int = 0,
    ) -> FakeBehavior:
        name = "another-engine" if self.flaw == "wrong-engine" else self.engine
        version = (
            self.engine_version + ".1" if self.flaw == "wrong-version" else self.engine_version
        )
        document = result_document(
            status, content=content, error=error, engine_name=name, engine_version=version
        )
        return FakeBehavior(result=document, exit_code=exit_code)
