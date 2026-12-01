"""A rebuild of an unchanged adapter gives the same image digest, against a real daemon.

The adapters here are throwaways on a pinned alpine base: a copied entrypoint and
a ``RUN`` step that writes files at build time, which is what makes a naive
build differ from one second to the next. One is built with ``build_adapter``,
again, and again after changes to files that are not build inputs; all three
must give one digest. Another writes random bytes at build time, to show that
the harness never takes a step from the build cache. Skipped, with a visible
reason, without a Docker daemon.
"""

from __future__ import annotations

import shutil
import subprocess
import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest

from docularity.adapters.build import build_adapter
from docularity.adapters.docker import DockerRuntime
from docularity.adapters.reproducible import (
    BASE_DIGEST_LABEL,
    BUILD_EPOCH,
    LICENSES_LABEL,
    REVISION_LABEL,
    BuildSettings,
)
from support.factories import adapter_yaml

pytestmark = pytest.mark.docker

BASE_DIGEST = "sha256:d9e853e87e55526f6b2917df91a2115c36dd7c696a35be12163d44e6e2a4b6bc"
REPOSITORY = "docularity-test/reproducible"
PLAIN_TAG = f"{REPOSITORY}:plain"

DETERMINISTIC_STEP = "mkdir -p /opt/adapter/made && echo built > /opt/adapter/made/at-build-time"
RANDOM_STEP = "head -c 16 /dev/urandom | od -An -tx1 > /opt/adapter/random"


def _dockerfile(step: str) -> str:
    return (
        "# A throwaway image for the reproducibility tests; it is not an adapter.\n"
        f"FROM alpine:3.20@{BASE_DIGEST}\n"
        "COPY entrypoint.sh /opt/adapter/entrypoint.sh\n"
        f"RUN {step}\n"
        'ENTRYPOINT ["/opt/adapter/entrypoint.sh"]\n'
    )


def _docker(*args: str) -> str:
    docker = shutil.which("docker")
    assert docker is not None
    completed = subprocess.run(
        [docker, *args], capture_output=True, check=True, text=True, timeout=120
    )
    return completed.stdout.strip()


def _run(image: str, *command: str) -> str:
    return _docker(
        "run", "--rm", "--network", "none", "--entrypoint", command[0], image, *command[1:]
    )


@pytest.fixture
def make_adapter(tmp_path: Path) -> Iterator[Callable[[str], Path]]:
    def make(step: str) -> Path:
        directory = tmp_path / "reproducible"
        (directory / "tests").mkdir(parents=True)
        (directory / "adapter.yaml").write_text(
            adapter_yaml("reproducible", image=f"{REPOSITORY}:dev"), encoding="utf-8"
        )
        (directory / "Dockerfile").write_text(_dockerfile(step), encoding="utf-8")
        # Content no earlier run has built, so that the build cache holds nothing for it.
        token = uuid.uuid4().hex
        (directory / "entrypoint.sh").write_text(f"#!/bin/sh\necho {token}\n", encoding="utf-8")
        (directory / "entrypoint.sh").chmod(0o755)
        (directory / "README.md").write_text("# reproducible\n", encoding="utf-8")
        return directory

    yield make
    for tag in (f"{REPOSITORY}:1.0", PLAIN_TAG):
        subprocess.run(
            [shutil.which("docker") or "docker", "image", "rm", "--force", tag],
            capture_output=True,
            check=False,
            timeout=120,
        )


def test_an_unchanged_adapter_rebuilds_to_the_same_digest(
    make_adapter: Callable[[str], Path],
) -> None:
    adapter = make_adapter(DETERMINISTIC_STEP)
    runtime = DockerRuntime()
    first = build_adapter(adapter, runtime)
    second = build_adapter(adapter, runtime)
    assert second.reference == first.reference
    assert second.changed is False

    # Pinning, documenting and testing the adapter are not build inputs.
    (adapter / "README.md").write_text("# reproducible, documented\n", encoding="utf-8")
    (adapter / "tests" / "test_it.py").write_text("x = 1\n", encoding="utf-8")
    third = build_adapter(adapter, runtime)
    assert third.reference == first.reference

    image = runtime.inspect_image(first.reference)
    assert image is not None
    assert image.labels[REVISION_LABEL] == first.revision
    assert image.labels[LICENSES_LABEL] == "MIT"
    assert image.labels[BASE_DIGEST_LABEL] == BASE_DIGEST
    created = _docker("image", "inspect", "--format", "{{.Created}}", first.reference)
    assert datetime.fromisoformat(created) == datetime.fromtimestamp(BUILD_EPOCH, UTC)
    listing = _run(
        first.reference, "stat", "-c", "%Y %n",
        "/opt/adapter/entrypoint.sh", "/opt/adapter/made/at-build-time",
    )  # fmt: skip
    assert [int(line.split()[0]) for line in listing.splitlines()] == [BUILD_EPOCH, BUILD_EPOCH]


def test_the_build_cache_is_never_used(make_adapter: Callable[[str], Path]) -> None:
    adapter = make_adapter(RANDOM_STEP)
    runtime = DockerRuntime()
    # Fills the build cache for every step, under the same SOURCE_DATE_EPOCH.
    runtime.build_image(adapter, PLAIN_TAG, BuildSettings(source_date_epoch=BUILD_EPOCH))
    built = build_adapter(adapter, runtime)
    cached = _run(PLAIN_TAG, "cat", "/opt/adapter/random")
    assert _run(built.reference, "cat", "/opt/adapter/random") != cached


def test_a_changed_input_gives_another_digest(make_adapter: Callable[[str], Path]) -> None:
    adapter = make_adapter(DETERMINISTIC_STEP)
    runtime = DockerRuntime()
    first = build_adapter(adapter, runtime)
    (adapter / "entrypoint.sh").write_text("#!/bin/sh\necho changed\n", encoding="utf-8")
    second = build_adapter(adapter, runtime)
    assert second.reference != first.reference
    assert second.revision != first.revision
