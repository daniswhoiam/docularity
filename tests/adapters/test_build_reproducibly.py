"""The one reproducible build path every image of the harness takes (ADR 0026).

``build_reproducibly`` is what ``adapter build`` and the corpus producer's build
share: staged build inputs, ``SOURCE_DATE_EPOCH=0``, no cache, pinned images, the
OCI labels, and the check that the built image carries them. What differs per
kind of image is passed in: which top-level files are not inputs, the licence
and the source URL.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

import pytest

from docularity.adapters.reproducible import (
    BASE_DIGEST_LABEL,
    BUILD_EPOCH,
    LICENSES_LABEL,
    REVISION_LABEL,
    SOURCE_LABEL,
    BuildInputError,
    BuildSettings,
    BuiltImage,
    ImageBuildError,
    build_reproducibly,
    git_tree_id,
)
from docularity.adapters.runtime import ContainerRuntimeError, ImageInfo

BASE = "sha256:" + "5" * 64
DOCKERFILE = f"FROM base@{BASE}\nCOPY run.sh /\n"
IMAGE_ID = "sha256:" + "9" * 64
TAG = "docularity-test/image:1"


class FakeBuilder:
    """Records each build with the files of its context; the image echoes its labels."""

    def __init__(
        self,
        *,
        labels: Mapping[str, str] | None = None,
        listed: bool = True,
        failure: str | None = None,
    ) -> None:
        self.labels = labels
        self.listed = listed
        self.failure = failure
        self.builds: list[tuple[dict[str, str], str, BuildSettings | None]] = []

    def build_image(
        self, context_dir: Path, tag: str, settings: BuildSettings | None = None
    ) -> None:
        if self.failure is not None:
            raise ContainerRuntimeError(self.failure)
        files = {
            str(path.relative_to(context_dir)): path.read_text(encoding="utf-8")
            for path in sorted(context_dir.rglob("*"))
            if path.is_file()
        }
        self.builds.append((files, tag, settings))

    def inspect_image(self, reference: str) -> ImageInfo | None:
        if not self.listed or not self.builds:
            return None
        settings = self.builds[-1][2]
        labels = (
            self.labels if self.labels is not None else dict(settings.labels if settings else {})
        )
        return ImageInfo(reference, IMAGE_ID, (f"docularity-test/image@{IMAGE_ID}",), labels)


def _directory(tmp_path: Path, **files: str) -> Path:
    directory = tmp_path / "image"
    directory.mkdir()
    contents = {"Dockerfile": DOCKERFILE, "run.sh": "#!/bin/sh\n", "record.yaml": "image: x\n"}
    for name, text in (contents | files).items():
        (directory / name).write_text(text, encoding="utf-8")
    return directory


def _build(
    directory: Path,
    builder: FakeBuilder,
    *,
    licenses: str = "MPL-2.0",
    source_url: str | None = None,
) -> BuiltImage:
    return build_reproducibly(
        directory,
        builder,
        tag=TAG,
        excluded=("record.yaml",),
        licenses=licenses,
        source_url=source_url,
    )


def test_the_build_sees_only_its_inputs_at_a_fixed_time_without_the_cache(
    tmp_path: Path,
) -> None:
    builder = FakeBuilder()
    built = _build(_directory(tmp_path), builder)

    [(files, tag, settings)] = builder.builds
    assert files == {"Dockerfile": DOCKERFILE, "run.sh": "#!/bin/sh\n"}
    assert tag == TAG
    assert settings is not None
    assert (settings.source_date_epoch, settings.no_cache) == (BUILD_EPOCH, True)
    revision = git_tree_id(
        {"Dockerfile": (False, DOCKERFILE.encode()), "run.sh": (False, b"#!/bin/sh\n")}
    )
    assert dict(settings.labels) == {
        BASE_DIGEST_LABEL: BASE,
        LICENSES_LABEL: "MPL-2.0",
        REVISION_LABEL: revision,
    }
    assert (built.revision, built.inputs, dict(built.labels)) == (
        revision,
        ("Dockerfile", "run.sh"),
        dict(settings.labels),
    )
    assert built.image.image_id == IMAGE_ID


def test_what_is_excluded_does_not_change_the_build(tmp_path: Path) -> None:
    directory = _directory(tmp_path)
    first, second = FakeBuilder(), FakeBuilder()
    _build(directory, first)
    (directory / "record.yaml").write_text("image: pinned\n", encoding="utf-8")
    _build(directory, second)
    assert first.builds == second.builds


def test_the_source_url_becomes_a_label(tmp_path: Path) -> None:
    builder = FakeBuilder()
    _build(_directory(tmp_path), builder, source_url="https://example.org/docularity")
    settings = builder.builds[0][2]
    assert settings is not None
    assert settings.labels[SOURCE_LABEL] == "https://example.org/docularity"


@pytest.mark.parametrize(
    ("files", "error", "phrase"),
    [
        ({"Dockerfile": "FROM base:latest\n"}, BuildInputError, "not pinned by digest"),
        ({"Dockerfile": ""}, BuildInputError, "no FROM"),
    ],
)
def test_floating_or_missing_inputs_are_not_built(
    tmp_path: Path, files: dict[str, str], error: type[Exception], phrase: str
) -> None:
    builder = FakeBuilder()
    with pytest.raises(error, match=phrase):
        _build(_directory(tmp_path, **files), builder)
    assert builder.builds == []


def test_a_directory_without_a_dockerfile_is_not_built(tmp_path: Path) -> None:
    directory = _directory(tmp_path)
    (directory / "Dockerfile").unlink()
    with pytest.raises(BuildInputError, match="there is no Dockerfile"):
        _build(directory, FakeBuilder())


def test_a_dockerfile_that_is_not_utf8_is_refused(tmp_path: Path) -> None:
    directory = _directory(tmp_path)
    (directory / "Dockerfile").write_bytes(b"FROM \xff\n")
    with pytest.raises(BuildInputError, match="UTF-8"):
        _build(directory, FakeBuilder())


def test_a_licence_that_is_not_spdx_is_refused(tmp_path: Path) -> None:
    builder = FakeBuilder()
    with pytest.raises(ValueError, match="SPDX"):
        _build(_directory(tmp_path), builder, licenses="Mozilla Public License")
    assert builder.builds == []


@pytest.mark.parametrize(
    ("builder", "phrase"),
    [
        (FakeBuilder(failure="exit status 2"), "failed: exit status 2"),
        (FakeBuilder(listed=False), "does not list it"),
        (FakeBuilder(labels={}), f"label {LICENSES_LABEL} is None"),
        (
            FakeBuilder(labels={"org.opencontainers.image.version": "13"}),
            "not set by the harness",
        ),
    ],
)
def test_a_build_that_does_not_give_the_image_asked_for_is_an_error(
    tmp_path: Path, builder: FakeBuilder, phrase: str
) -> None:
    with pytest.raises(ImageBuildError, match=phrase):
        _build(_directory(tmp_path), builder)
