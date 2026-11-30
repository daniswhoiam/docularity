"""Building an adapter pins it to the content digest the image store assigned, or refuses."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

import pytest

from docularity.adapters.build import build_adapter, build_tag, choose_digest_reference
from docularity.adapters.contract import AdapterError, load_adapter
from docularity.adapters.docker import DockerRuntime, ExecResult
from docularity.adapters.runtime import ImageInfo
from support.factories import fake_digest, pinned_reference, write_adapter

REPOSITORY = "docularity-test/alpha"
BUILT = f"{REPOSITORY}@{fake_digest('built')}"
IMAGE_ID = fake_digest("built")


class FakeDocker:
    """``execute`` and ``stream`` seams of a DockerRuntime whose image store is scripted."""

    def __init__(self, repo_digests: Sequence[str], image_id: str = IMAGE_ID) -> None:
        self.repo_digests = list(repo_digests)
        self.image_id = image_id
        self.built: list[list[str]] = []
        self.executed: list[list[str]] = []

    def stream(self, argv: Sequence[str]) -> int:
        self.built.append(list(argv))
        return 0

    def execute(self, argv: Sequence[str], timeout: float | None) -> ExecResult:
        self.executed.append(list(argv))
        if list(argv[1:3]) != ["image", "inspect"] or not self.built:
            return ExecResult(1, b"", b"No such image")
        document = [{"Id": self.image_id, "RepoDigests": self.repo_digests}]
        return ExecResult(0, json.dumps(document).encode(), b"")

    def runtime(self) -> DockerRuntime:
        return DockerRuntime(execute=self.execute, stream=self.stream)


def test_build_pins_the_digest_of_the_built_image(tmp_path: Path) -> None:
    write_adapter(tmp_path, "alpha", image=f"{REPOSITORY}:dev")
    docker = FakeDocker([BUILT, f"other/repo@{fake_digest('x')}"])

    result = build_adapter(tmp_path / "alpha", docker.runtime())

    assert docker.built == [["docker", "build", "-t", f"{REPOSITORY}:1.0", str(tmp_path / "alpha")]]
    assert docker.executed == [["docker", "image", "inspect", f"{REPOSITORY}:1.0"]]
    assert result.reference == BUILT
    assert result.changed is True
    assert result.spec.image == BUILT
    assert result.image.image_id == IMAGE_ID
    assert load_adapter(tmp_path / "alpha").image == BUILT


def test_rebuilding_the_same_image_changes_nothing(tmp_path: Path) -> None:
    write_adapter(tmp_path, "alpha", image=BUILT)
    path = tmp_path / "alpha" / "adapter.yaml"
    before = path.read_bytes()
    result = build_adapter(tmp_path / "alpha", FakeDocker([BUILT]).runtime())
    assert result.changed is False
    assert path.read_bytes() == before


def test_a_new_build_replaces_an_old_pin(tmp_path: Path) -> None:
    write_adapter(tmp_path, "alpha", image=pinned_reference("alpha", seed="old"))
    result = build_adapter(tmp_path / "alpha", FakeDocker([BUILT]).runtime())
    assert (result.changed, result.spec.image) == (True, BUILT)


def test_build_refuses_an_image_without_a_content_digest(tmp_path: Path) -> None:
    write_adapter(tmp_path, "alpha", image=f"{REPOSITORY}:dev")
    path = tmp_path / "alpha" / "adapter.yaml"
    before = path.read_bytes()
    with pytest.raises(AdapterError, match="containerd image store") as raised:
        build_adapter(tmp_path / "alpha", FakeDocker([]).runtime())
    assert "push the image to a registry" in str(raised.value)
    assert path.read_bytes() == before


def test_build_ignores_digests_of_other_repositories(tmp_path: Path) -> None:
    write_adapter(tmp_path, "alpha", image=f"{REPOSITORY}:dev")
    docker = FakeDocker([f"docularity-test/alpha-fork@{fake_digest('built')}"])
    with pytest.raises(AdapterError, match="no content digest"):
        build_adapter(tmp_path / "alpha", docker.runtime())


def test_build_reports_a_failed_build(tmp_path: Path) -> None:
    write_adapter(tmp_path, "alpha")
    runtime = DockerRuntime(execute=FakeDocker([BUILT]).execute, stream=lambda _argv: 2)
    with pytest.raises(AdapterError, match="exit status 2"):
        build_adapter(tmp_path / "alpha", runtime)


def test_several_digests_prefer_the_one_that_is_the_image_id(tmp_path: Path) -> None:
    spec = write_adapter(tmp_path, "alpha")
    registry_copy = f"{REPOSITORY}@{fake_digest('registry')}"
    image = ImageInfo("t", IMAGE_ID, (registry_copy, BUILT))
    assert choose_digest_reference(spec, image) == BUILT
    ambiguous = ImageInfo("t", fake_digest("neither"), (registry_copy, BUILT))
    with pytest.raises(AdapterError, match="several digests"):
        choose_digest_reference(spec, ambiguous)


def test_build_tag_must_be_a_valid_docker_tag(tmp_path: Path) -> None:
    spec = write_adapter(tmp_path, "alpha")
    assert build_tag(spec) == f"{REPOSITORY}:1.0"
    odd = spec.model_copy(update={"engine_version": "1.0+local build"})
    with pytest.raises(AdapterError, match="cannot be used as an image tag"):
        build_tag(odd)
