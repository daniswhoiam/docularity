"""The LibreOffice producer with the real image: pinned, deterministic and faithful.

These tests need Docker and the image the checkout pins
(``docularity corpus build-producer``). Every rendering here runs the fidelity
check, so a passing rendering is a document that holds its tree.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from docularity.adapters.docker import DockerRuntime
from docularity.adapters.reproducible import LICENSES_LABEL
from docularity.corpus.categories import CATEGORY_ORDER
from docularity.corpus.generator import build_tree, generate_corpus, render_all
from docularity.corpus.producers import LibreOfficeProducer, UnsupportedNodeError
from docularity.corpus.producers.libreoffice import build_image, load_description
from docularity.corpus.tree import DocTree
from docularity.corpus.validate import validate_corpus
from docularity.paths import producers_of, repo_root

pytestmark = pytest.mark.docker

SEED = 2026
#: Trees per category whose conversion is repeated.
PER_CATEGORY = 3


def checkout_pin() -> Path:
    return producers_of(repo_root()) / "libreoffice"


def test_the_pinned_image_holds_the_recorded_libreoffice() -> None:
    description = load_description(checkout_pin())
    reported = LibreOfficeProducer(DockerRuntime()).libreoffice_version()
    assert reported.startswith(f"LibreOffice {description.libreoffice_version} ")


def test_conversions_are_byte_identical_over_many_trees() -> None:
    """Every tree of a sample of each category, converted twice, each time in a fresh
    container: the same bytes, and documents that hold their trees."""
    trees: list[DocTree] = [
        build_tree(SEED, category, index)[0]
        for category in CATEGORY_ORDER
        for index in range(PER_CATEGORY)
    ]
    producer = LibreOfficeProducer(DockerRuntime())
    first = list(render_all(producer, trees))
    second = list(render_all(producer, trees))
    refused = [str(item) for item in first if isinstance(item, UnsupportedNodeError)]
    assert refused == []
    assert first == second
    assert len({bytes(item) for item in first if isinstance(item, bytes)}) == len(trees)


def test_a_corpus_of_both_producers_is_reproduced_and_validated(tmp_path: Path) -> None:
    """``corpus validate`` renders every LibreOffice document again through the container."""
    first = generate_corpus(tmp_path / "a", seed=SEED, size=len(CATEGORY_ORDER))
    second = generate_corpus(tmp_path / "b", seed=SEED, size=len(CATEGORY_ORDER))
    assert first.sha256 == second.sha256
    producers = {entry.provenance.producer for entry in first.manifest.documents}
    assert producers == {"python-docx", "libreoffice"}
    assert len(first.manifest.documents) == 2 * len(CATEGORY_ORDER)
    assert validate_corpus(first.path, runtime=DockerRuntime()) == []


#: Where the build test puts its image, so that it never moves the tag of the pinned one.
TEST_REPOSITORY = "docularity-test/producer-libreoffice"


def test_a_build_through_the_harness_gives_exactly_the_pinned_image(tmp_path: Path) -> None:
    """The image is built reproducibly with the harness's runtime, as adapters are (ADR 0026),
    checked to hold the recorded LibreOffice, and pinned by the content digest the image store
    gave the build. Built from the checkout's unchanged inputs, without the build cache, it is
    the very image the checkout pins: the repository name is not part of an image's digest."""
    directory = tmp_path / "libreoffice"
    shutil.copytree(checkout_pin(), directory)
    pinned = load_description(directory)
    description = directory / "producer.yaml"
    pinned_line = f"image: {pinned.image}"
    text = description.read_text(encoding="utf-8")
    assert pinned_line in text
    description.write_text(
        text.replace(pinned_line, f"image: {TEST_REPOSITORY}@sha256:{'0' * 64}"),
        encoding="utf-8",
    )
    runtime = DockerRuntime()
    try:
        built = build_image(runtime, runtime, directory)
        image = runtime.inspect_image(built.description.image)
        assert image is not None
        assert built.description.image == f"{TEST_REPOSITORY}@{image.image_id}"
        assert load_description(directory) == built.description
        assert image.image_id == pinned.digest
        assert image.labels[LICENSES_LABEL] == pinned.license
    finally:
        tag = f"{TEST_REPOSITORY}:{load_description(directory).libreoffice_version}"
        subprocess.run(["docker", "rmi", tag], capture_output=True, check=False)
