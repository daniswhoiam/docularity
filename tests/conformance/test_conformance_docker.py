"""The conformance suite against real, tiny adapter images.

Each directory under ``adapters/`` here is a throwaway adapter: a Dockerfile and
an ``adapter.yaml``, sharing one POSIX sh entrypoint (``adapters/_fixture``)
whose behavior each image selects with ``FIXTURE_FLAW``. One conforms; each of
the others breaks exactly one rule. The session builds every image once, then
pins a temporary copy of its ``adapter.yaml`` to the digest of that build, the
same way ``docularity adapter build`` pins a real adapter. These tests are
skipped, with a visible reason, when no Docker daemon is reachable.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from docularity.adapters.build import build_tag
from docularity.adapters.conformance import ConformanceReport, render_text, run_conformance
from docularity.adapters.contract import load_adapter
from docularity.adapters.docker import DockerRuntime
from docularity.adapters.registry import pin_image
from support.factories import revision_labelled

pytestmark = pytest.mark.docker

FIXTURES_DIR = Path(__file__).parent / "adapters"
ENTRYPOINT = FIXTURES_DIR / "_fixture" / "entrypoint.sh"


@pytest.fixture(scope="session")
def runtime() -> DockerRuntime:
    return DockerRuntime()


@pytest.fixture(scope="session")
def fixture_adapters(runtime: DockerRuntime, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A temporary adapters directory holding every fixture, built and pinned."""
    root = tmp_path_factory.mktemp("conformance-adapters")
    for source in sorted(FIXTURES_DIR.iterdir()):
        if source.name.startswith("_"):
            continue
        target = root / source.name
        shutil.copytree(source, target)
        shutil.copyfile(ENTRYPOINT, target / ENTRYPOINT.name)
        spec = load_adapter(target)
        tag = build_tag(spec)
        # Labelled with the revision of its files, as C2 requires (question Q104).
        runtime.build_image(target, tag, revision_labelled(target))
        image = runtime.inspect_image(tag)
        assert image is not None
        pinned = [
            reference
            for reference in image.repo_digests
            if reference.split("@", 1)[0] == spec.image_repository
        ]
        if not pinned:
            pytest.skip("this image store assigns no content digest to locally built images")
        pin_image(target, pinned[0])
    return root


def _conformance(
    runtime: DockerRuntime, fixture_adapters: Path, tmp_path: Path, name: str
) -> ConformanceReport:
    return run_conformance(fixture_adapters / name, runtime, work_dir=tmp_path / "work")


def _detail(report: ConformanceReport, check_id: str) -> str:
    return next(check.detail for check in report.checks if check.id == check_id)


def _containers_labelled(name: str) -> list[str]:
    docker = shutil.which("docker")
    assert docker is not None
    listed = subprocess.run(
        [docker, "ps", "--all", "--filter", f"label=docularity.conformance={name}", "-q"],
        capture_output=True,
        check=True,
        timeout=60,
    )
    return listed.stdout.decode().split()


@pytest.mark.parametrize(
    ("name", "failed", "check_id", "phrase"),
    [
        pytest.param(
            "fixture-stray-file", {"C4"}, "C4", "/out also holds debug.log", id="stray-file"
        ),
        pytest.param(
            "fixture-lenient-config",
            {"C5"},
            "C5",
            "expected status error, got status ok",
            id="lenient-config",
        ),
        pytest.param(
            "fixture-crash-unsupported",
            {"C6"},
            "C6",
            "status malformed (the container exited without writing result.json); exit code 3",
            id="crash-unsupported",
        ),
        pytest.param(
            "fixture-wrong-version",
            {"C3", "C8"},
            "C3",
            "engine version '1.0.1', adapter.yaml declares '1.0.0'",
            id="wrong-version",
        ),
        pytest.param(
            "fixture-flaky",
            {"C10"},
            "C10",
            "prose-plain: 3 different outputs in 3 runs",
            id="flaky",
        ),
        pytest.param(
            "fixture-writes-root",
            {"C3", "C4", "C8", "C10"},
            "C3",
            "Read-only file system",
            id="writes-root",
        ),
    ],
)
def test_a_broken_adapter_image_fails_exactly_its_checks(
    runtime: DockerRuntime,
    fixture_adapters: Path,
    tmp_path: Path,
    name: str,
    failed: set[str],
    check_id: str,
    phrase: str,
) -> None:
    report = _conformance(runtime, fixture_adapters, tmp_path, name)
    assert set(report.failed_ids) == failed, render_text(report)
    assert all(check.status == "pass" for check in report.checks if check.id not in failed)
    assert phrase in _detail(report, check_id)
    assert _containers_labelled(name) == []


def test_a_conforming_adapter_image_passes_every_check(
    runtime: DockerRuntime, fixture_adapters: Path, tmp_path: Path
) -> None:
    report = _conformance(runtime, fixture_adapters, tmp_path, "fixture-good")
    assert report.passed, render_text(report)
    assert {check.status for check in report.checks} == {"pass"}
    assert _containers_labelled("fixture-good") == []
    assert len(list((tmp_path / "work" / "outputs").iterdir())) == 9


def test_a_conforming_adapter_image_gives_the_same_report_twice(
    runtime: DockerRuntime, fixture_adapters: Path, tmp_path: Path
) -> None:
    first = run_conformance(fixture_adapters / "fixture-good", runtime, work_dir=tmp_path / "first")
    second = run_conformance(
        fixture_adapters / "fixture-good", runtime, work_dir=tmp_path / "second"
    )
    assert render_text(first) == render_text(second)
