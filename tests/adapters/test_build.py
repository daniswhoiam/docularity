"""Building an adapter: reproducibly, from its build inputs, pinned to the digest the image
store assigned, or refused (ADR 0026)."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path

import pytest

from docularity.adapters.build import (
    build_adapter,
    build_inputs_revision,
    build_tag,
    choose_digest_reference,
    project_source_url,
    stale_pin_problem,
)
from docularity.adapters.contract import AdapterError, load_adapter
from docularity.adapters.docker import DockerRuntime, ExecResult
from docularity.adapters.reproducible import (
    BASE_DIGEST_LABEL,
    LICENSES_LABEL,
    REVISION_LABEL,
    SOURCE_LABEL,
    git_tree_id,
)
from docularity.adapters.runtime import ImageInfo
from support.factories import fake_digest, pinned_reference, write_adapter

REPOSITORY = "docularity-test/alpha"
BUILT = f"{REPOSITORY}@{fake_digest('built')}"
IMAGE_ID = fake_digest("built")
BASE = "sha256:" + "5" * 64
DOCKERFILE = f"FROM base@{BASE}\nCOPY entrypoint.sh /\n"
ENTRYPOINT = "#!/bin/sh\n"
REVISION = git_tree_id(
    {"Dockerfile": (False, DOCKERFILE.encode()), "entrypoint.sh": (True, ENTRYPOINT.encode())}
)
LABELS = {BASE_DIGEST_LABEL: BASE, LICENSES_LABEL: "MIT", REVISION_LABEL: REVISION}


class FakeDocker:
    """``execute`` and ``stream`` seams of a DockerRuntime whose image store is scripted.

    A build is recorded with the files of its context (which is gone afterwards).
    The built image carries the labels the build asked for, unless ``labels`` says
    what it carries instead.
    """

    def __init__(
        self,
        repo_digests: Sequence[str],
        image_id: str = IMAGE_ID,
        labels: Mapping[str, str] | None = None,
    ) -> None:
        self.repo_digests = list(repo_digests)
        self.image_id = image_id
        self.labels = labels
        self.built: list[list[str]] = []
        self.contexts: list[dict[str, str]] = []
        self.executed: list[list[str]] = []

    def stream(self, argv: Sequence[str]) -> int:
        self.built.append(list(argv))
        context = Path(argv[-1])
        self.contexts.append(
            {
                str(path.relative_to(context)): path.read_text(encoding="utf-8")
                for path in sorted(context.rglob("*"))
                if path.is_file()
            }
        )
        return 0

    def execute(self, argv: Sequence[str], timeout: float | None) -> ExecResult:
        self.executed.append(list(argv))
        if list(argv[1:3]) != ["image", "inspect"] or not self.built:
            return ExecResult(1, b"", b"No such image")
        labels = self.labels if self.labels is not None else _labels_of(self.built[-1])
        document = [
            {"Id": self.image_id, "RepoDigests": self.repo_digests, "Config": {"Labels": labels}}
        ]
        return ExecResult(0, json.dumps(document).encode(), b"")

    def runtime(self) -> DockerRuntime:
        return DockerRuntime(execute=self.execute, stream=self.stream)


def _labels_of(argv: Sequence[str]) -> dict[str, str]:
    pairs = [argv[i + 1] for i, word in enumerate(argv) if word == "--label"]
    return dict(pair.split("=", 1) for pair in pairs)


def _adapter(tmp_path: Path, image: str = f"{REPOSITORY}:dev", **files: str) -> Path:
    """An adapter directory with a Dockerfile, an executable entrypoint and non-inputs."""
    write_adapter(tmp_path, "alpha", image=image)
    adapter = tmp_path / "alpha"
    for name, text in ({"Dockerfile": DOCKERFILE, "entrypoint.sh": ENTRYPOINT} | files).items():
        (adapter / name).write_text(text, encoding="utf-8")
    (adapter / "entrypoint.sh").chmod(0o755)
    (adapter / "README.md").write_text("# not an input\n", encoding="utf-8")
    (adapter / "tests").mkdir()
    (adapter / "tests" / "test_alpha.py").write_text("", encoding="utf-8")
    return adapter


def test_build_pins_the_digest_of_a_reproducible_build(tmp_path: Path) -> None:
    adapter = _adapter(tmp_path)
    docker = FakeDocker([BUILT, f"other/repo@{fake_digest('x')}"])

    result = build_adapter(adapter, docker.runtime())

    [argv] = docker.built
    assert argv[:6] == [
        "docker",
        "build",
        "--provenance=false",
        "--sbom=false",
        "--build-arg",
        "SOURCE_DATE_EPOCH=0",
    ]
    assert _labels_of(argv) == LABELS
    # Never from the build cache: a cached layer keeps the file times of an earlier build.
    assert argv[-3:] == [
        "type=image,name=docularity-test/alpha:1.0,rewrite-timestamp=true,unpack=false,"
        "compatibility-version=30",
        "--no-cache",
        argv[-1],
    ]
    # Only the build inputs reach the build, and the staged copy is gone afterwards.
    assert docker.contexts == [{"Dockerfile": DOCKERFILE, "entrypoint.sh": ENTRYPOINT}]
    assert not Path(argv[-1]).exists()
    assert docker.executed == [["docker", "image", "inspect", f"{REPOSITORY}:1.0"]]
    assert (result.reference, result.changed, result.spec.image) == (BUILT, True, BUILT)
    assert (result.revision, result.inputs, dict(result.labels)) == (
        REVISION,
        ("Dockerfile", "entrypoint.sh"),
        LABELS,
    )
    assert result.image.image_id == IMAGE_ID
    assert load_adapter(adapter).image == BUILT


def test_the_revision_of_the_files_is_the_one_a_build_labels_its_image_with(
    tmp_path: Path,
) -> None:
    """Question Q104: the run compares this, computed without building, with the label."""
    adapter = _adapter(tmp_path)
    result = build_adapter(adapter, FakeDocker([BUILT]).runtime())
    assert build_inputs_revision(adapter) == result.revision == REVISION
    built = ImageInfo(BUILT, IMAGE_ID, (BUILT,), labels=LABELS)
    assert stale_pin_problem("alpha", adapter, built) is None
    (adapter / "README.md").write_text("# edited\n", encoding="utf-8")
    assert stale_pin_problem("alpha", adapter, built) is None
    (adapter / "entrypoint.sh").write_text("#!/bin/sh\necho edited\n", encoding="utf-8")
    problem = stale_pin_problem("alpha", adapter, built)
    assert problem is not None
    assert f"built from build inputs at revision {REVISION}" in problem


def test_the_source_url_reaches_the_build(tmp_path: Path) -> None:
    docker = FakeDocker([BUILT])
    build_adapter(_adapter(tmp_path), docker.runtime(), source_url="https://example.org/docularity")
    assert _labels_of(docker.built[0]) == LABELS | {SOURCE_LABEL: "https://example.org/docularity"}


def test_rebuilding_the_same_image_changes_nothing(tmp_path: Path) -> None:
    adapter = _adapter(tmp_path, image=BUILT)
    path = adapter / "adapter.yaml"
    before = path.read_bytes()
    result = build_adapter(adapter, FakeDocker([BUILT]).runtime())
    assert result.changed is False
    assert path.read_bytes() == before


def test_a_new_build_replaces_an_old_pin(tmp_path: Path) -> None:
    adapter = _adapter(tmp_path, image=pinned_reference("alpha", seed="old"))
    result = build_adapter(adapter, FakeDocker([BUILT]).runtime())
    assert (result.changed, result.spec.image) == (True, BUILT)


def _refused(adapter: Path, docker: FakeDocker, match: str) -> None:
    before = (adapter / "adapter.yaml").read_bytes()
    with pytest.raises(AdapterError, match=match):
        build_adapter(adapter, docker.runtime())
    assert (adapter / "adapter.yaml").read_bytes() == before


def test_an_adapter_without_a_dockerfile_is_not_built(tmp_path: Path) -> None:
    adapter = _adapter(tmp_path)
    (adapter / "Dockerfile").unlink()
    docker = FakeDocker([BUILT])
    _refused(adapter, docker, "there is no Dockerfile")
    assert docker.built == []


def test_a_linked_input_is_not_built(tmp_path: Path) -> None:
    adapter = _adapter(tmp_path)
    (adapter / "linked.sh").symlink_to(adapter / "entrypoint.sh")
    docker = FakeDocker([BUILT])
    _refused(adapter, docker, "symbolic link")
    assert docker.built == []


def test_an_unpinned_base_is_not_built(tmp_path: Path) -> None:
    docker = FakeDocker([BUILT])
    _refused(_adapter(tmp_path, Dockerfile="FROM base:latest\n"), docker, "not pinned by digest")
    assert docker.built == []


def test_a_license_that_is_not_an_spdx_expression_is_not_built(tmp_path: Path) -> None:
    adapter = _adapter(tmp_path)
    path = adapter / "adapter.yaml"
    path.write_text(
        path.read_text(encoding="utf-8").replace("license: MIT", "license: MIT License"), "utf-8"
    )
    docker = FakeDocker([BUILT])
    _refused(adapter, docker, "SPDX")
    assert docker.built == []


@pytest.mark.parametrize(
    ("labels", "phrase"),
    [
        ({}, f"label {LICENSES_LABEL} is None"),
        (LABELS | {REVISION_LABEL: "d" * 40}, f"label {REVISION_LABEL} is 'dddd"),
        (LABELS | {"org.opencontainers.image.version": "24.04"}, "not set by the harness"),
    ],
)
def test_an_image_not_described_as_built_is_not_pinned(
    tmp_path: Path, labels: dict[str, str], phrase: str
) -> None:
    _refused(_adapter(tmp_path), FakeDocker([BUILT], labels=labels), phrase)


def test_build_refuses_an_image_without_a_content_digest(tmp_path: Path) -> None:
    adapter = _adapter(tmp_path)
    before = (adapter / "adapter.yaml").read_bytes()
    with pytest.raises(AdapterError, match="containerd image store") as raised:
        build_adapter(adapter, FakeDocker([]).runtime())
    assert "push the image to a registry" in str(raised.value)
    assert (adapter / "adapter.yaml").read_bytes() == before


def test_build_ignores_digests_of_other_repositories(tmp_path: Path) -> None:
    docker = FakeDocker([f"docularity-test/alpha-fork@{fake_digest('built')}"])
    _refused(_adapter(tmp_path), docker, "no content digest")


def test_build_reports_a_failed_build(tmp_path: Path) -> None:
    runtime = DockerRuntime(execute=FakeDocker([BUILT]).execute, stream=lambda _argv: 2)
    with pytest.raises(AdapterError, match="exit status 2"):
        build_adapter(_adapter(tmp_path), runtime)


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


# --------------------------------------------------------------------------
# The project's source URL
# --------------------------------------------------------------------------


def _pyproject(tmp_path: Path, urls: str) -> Path:
    (tmp_path / "pyproject.toml").write_text(f'[project]\nname = "x"\n{urls}', encoding="utf-8")
    return tmp_path


def test_no_declared_source_url_means_none(tmp_path: Path) -> None:
    assert project_source_url(_pyproject(tmp_path, "")) is None
    other = '[project.urls]\nDocumentation = "https://example.org/docs"\n'
    assert project_source_url(_pyproject(tmp_path, other)) is None


@pytest.mark.parametrize("label", ["Source", "source", "SOURCE", "Source "])
def test_the_source_url_is_read_from_project_urls(tmp_path: Path, label: str) -> None:
    urls = f'[project.urls]\n"{label}" = "https://example.org/docularity"\n'
    assert project_source_url(_pyproject(tmp_path, urls)) == "https://example.org/docularity"


def test_a_source_url_that_is_not_a_url_is_refused(tmp_path: Path) -> None:
    urls = '[project.urls]\nSource = "adapters/alpha"\n'
    with pytest.raises(AdapterError, match="absolute http"):
        project_source_url(_pyproject(tmp_path, urls))
