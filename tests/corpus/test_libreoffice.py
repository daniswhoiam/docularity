"""The LibreOffice producer around its container: pin, version, refusals, generation, validation.

The container is pretended here (:mod:`support.fake_libreoffice`): its
"conversion" answers each ODT with python-docx's document of the same tree. What
LibreOffice itself writes is tested with Docker in ``test_libreoffice_docker.py``.
"""

from __future__ import annotations

import re
import shutil
from dataclasses import replace
from pathlib import Path

import pytest

from docularity.adapters.reproducible import (
    BASE_DIGEST_LABEL,
    BUILD_EPOCH,
    LICENSES_LABEL,
    REVISION_LABEL,
    BuildSettings,
    git_tree_id,
)
from docularity.adapters.runtime import ImageInfo
from docularity.canonical import sha256_bytes
from docularity.corpus.generator import CorpusRefusedError, build_tree, generate_corpus, tree_id
from docularity.corpus.manifest import MANIFEST_FILENAME
from docularity.corpus.producers import (
    REGISTERED_PRODUCERS,
    LibreOfficeProducer,
    ProducerImageMismatchError,
    ProducerUnavailableError,
    UnfaithfulDocumentError,
    UnsupportedNodeError,
    get_producer,
)
from docularity.corpus.producers.libreoffice import (
    DESCRIPTION_FILENAME,
    INPUT_NAME,
    OUTPUT_NAME,
    ProducerDescription,
    build_image,
    load_description,
)
from docularity.corpus.producers.odt import WRITER_REVISION, write_odt
from docularity.corpus.producers.python_docx import PythonDocxProducer
from docularity.corpus.tree import DocTree
from docularity.corpus.validate import validate_corpus
from docularity.corpus.zipdet import repack
from docularity.paths import producers_of, repo_root
from support.fake_libreoffice import FakeLibreOffice, by_python_docx, pinned_digest

SEED = 2026
SIZE = 3


@pytest.fixture(scope="module")
def trees() -> list[DocTree]:
    return [build_tree(SEED, "prose", index)[0] for index in range(SIZE)]


@pytest.fixture
def fake(trees: list[DocTree]) -> FakeLibreOffice:
    return FakeLibreOffice(by_python_docx(trees))


@pytest.fixture
def checkout_pin() -> Path:
    return producers_of(repo_root()) / "libreoffice"


# ---------------------------------------------------------------------------
# The pin and the version
# ---------------------------------------------------------------------------


def test_the_checkout_pins_an_image_by_digest(checkout_pin: Path) -> None:
    description = load_description(checkout_pin)
    assert description.name == "libreoffice"
    assert re.fullmatch(r"sha256:[0-9a-f]{64}", description.digest or "")
    assert description.repository == "docularity/producer-libreoffice"


def test_the_pin_records_the_libreoffice_the_dockerfile_installs(checkout_pin: Path) -> None:
    description = load_description(checkout_pin)
    dockerfile = (checkout_pin / "Dockerfile").read_text(encoding="utf-8")
    (installed,) = re.findall(r"^ARG LIBREOFFICE_DEBIAN_VERSION=(\S+)$", dockerfile, re.MULTILINE)
    assert installed == description.debian_package_version
    upstream = installed.split(":", 1)[1].split("-", 1)[0]
    assert description.libreoffice_version.startswith(f"{upstream}.")
    assert re.search(r"^FROM \S+@sha256:[0-9a-f]{64}$", dockerfile, re.MULTILINE)


def test_the_version_names_libreoffice_the_writer_and_the_image(checkout_pin: Path) -> None:
    description = load_description(checkout_pin)
    version = LibreOfficeProducer().version()
    assert version == (
        f"{description.libreoffice_version}+odt-r{WRITER_REVISION}@{description.digest}"
    )
    assert REGISTERED_PRODUCERS["libreoffice"].version() == version


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (None, "does not exist"),
        ("name: [", "not a valid description"),
        ("name: libreoffice\n", "not a valid description"),
        (
            "name: libreoffice\nlibreoffice_version: '25.2.3.2'\n"
            "debian_package_version: 'x'\nlicense: MPL-2.0\n"
            "image: docularity/producer-libreoffice:25.2.3.2\n",
            "not pinned by digest",
        ),
    ],
)
def test_a_missing_or_broken_pin_makes_the_producer_unavailable(
    tmp_path: Path, text: str | None, message: str
) -> None:
    directory = tmp_path / "producer"
    directory.mkdir()
    if text is not None:
        (directory / DESCRIPTION_FILENAME).write_text(text, encoding="utf-8")
    with pytest.raises(ProducerUnavailableError, match=message):
        LibreOfficeProducer(directory=directory).version()


# ---------------------------------------------------------------------------
# Rendering through the container
# ---------------------------------------------------------------------------


def test_a_conversion_is_repacked_and_checked(trees: list[DocTree], fake: FakeLibreOffice) -> None:
    producer = LibreOfficeProducer(fake)
    for tree in trees:
        written = fake.conversion(write_odt(tree), ())[OUTPUT_NAME]
        assert written != repack(written)
        assert producer.render(tree) == repack(written)


def test_every_conversion_gets_a_fresh_isolated_request(
    trees: list[DocTree], fake: FakeLibreOffice
) -> None:
    producer = LibreOfficeProducer(fake)
    for tree in trees:
        producer.render(tree)
    names = [request.name for request in fake.requests]
    assert len(set(names)) == len(trees)
    for request, tree in zip(fake.requests, trees, strict=True):
        assert request.name.startswith("docularity.producer.libreoffice.")
        assert (
            request.image_ref == load_description(producers_of(repo_root()) / "libreoffice").image
        )
        assert request.args == ()
        assert request.input_dir != request.output_dir
        assert request.labels == {"docularity.producer": "libreoffice"}
        assert sha256_bytes(write_odt(tree)) == sha256_bytes(write_odt(tree))
    assert all(not request.input_dir.exists() for request in fake.requests), "scratch is removed"


def test_a_document_that_does_not_hold_its_tree_is_refused(trees: list[DocTree]) -> None:
    """The conversion of one tree answered with another tree's document."""
    swapped = FakeLibreOffice(lambda odt, args: by_python_docx(trees)(write_odt(trees[0]), args))
    with pytest.raises(UnfaithfulDocumentError, match="does not hold the tree"):
        LibreOfficeProducer(swapped).render(trees[1])


@pytest.mark.parametrize(
    ("change", "error", "message"),
    [
        ({"exit_code": 77}, UnsupportedNodeError, "exited with status 77"),
        ({"timed_out": True}, UnsupportedNodeError, "did not finish"),
        ({"fail": "daemon gone"}, ProducerUnavailableError, "daemon gone"),
        ({"unavailable": True}, ProducerUnavailableError, "not available"),
        ({"image_id": "sha256:" + "1" * 64}, ProducerImageMismatchError, "resolves to"),
        ({"run_image_id": "sha256:" + "2" * 64}, ProducerImageMismatchError, "ran from"),
        ({"network_mode": "bridge"}, ProducerUnavailableError, "network"),
        ({"readonly_rootfs": False}, ProducerUnavailableError, "writable root"),
    ],
)
def test_a_conversion_that_did_not_run_as_pinned_is_never_a_document(
    trees: list[DocTree], change: dict[str, object], error: type[Exception], message: str
) -> None:
    fake = FakeLibreOffice(by_python_docx(trees), **change)  # type: ignore[arg-type]
    with pytest.raises(error, match=message):
        LibreOfficeProducer(fake).render(trees[0])


def test_a_conversion_that_leaves_nothing_or_more_is_refused(trees: list[DocTree]) -> None:
    nothing = FakeLibreOffice(lambda odt, args: {})
    with pytest.raises(UnsupportedNodeError, match="instead of exactly"):
        LibreOfficeProducer(nothing).render(trees[0])
    document = PythonDocxProducer().render(trees[0])
    more = FakeLibreOffice(lambda odt, args: {OUTPUT_NAME: document, "lock": b""})
    with pytest.raises(UnsupportedNodeError, match="instead of exactly"):
        LibreOfficeProducer(more).render(trees[0])
    garbage = FakeLibreOffice(lambda odt, args: {OUTPUT_NAME: b"not a zip"})
    with pytest.raises(UnsupportedNodeError, match="no valid package"):
        LibreOfficeProducer(garbage).render(trees[0])


def test_the_input_is_the_odt_of_the_tree(trees: list[DocTree]) -> None:
    seen: list[bytes] = []

    def convert(odt: bytes, args: tuple[str, ...]) -> dict[str, bytes]:
        seen.append(odt)
        return dict(by_python_docx(trees)(odt, args))

    LibreOfficeProducer(FakeLibreOffice(convert)).render(trees[2])
    assert seen == [write_odt(trees[2])]
    assert INPUT_NAME == "input.odt"


def test_using_another_runtime_keeps_the_pin(fake: FakeLibreOffice) -> None:
    bound = get_producer("libreoffice", fake)
    assert isinstance(bound, LibreOfficeProducer)
    assert bound.version() == REGISTERED_PRODUCERS["libreoffice"].version()
    assert bound is not REGISTERED_PRODUCERS["libreoffice"]
    assert get_producer("python-docx", fake) is REGISTERED_PRODUCERS["python-docx"]


# ---------------------------------------------------------------------------
# Building and pinning the image
# ---------------------------------------------------------------------------


class _Builder:
    """Records each build with the files of its context; the image echoes the labels asked for."""

    def __init__(self, image: ImageInfo | None, labels: dict[str, str] | None = None) -> None:
        self.image = image
        self.labels = labels
        self.built: list[tuple[dict[str, bytes], str, BuildSettings | None]] = []

    def build_image(
        self, context_dir: Path, tag: str, settings: BuildSettings | None = None
    ) -> None:
        files = {
            str(path.relative_to(context_dir)): path.read_bytes()
            for path in sorted(context_dir.rglob("*"))
            if path.is_file()
        }
        self.built.append((files, tag, settings))

    def inspect_image(self, reference: str) -> ImageInfo | None:
        if self.image is None or not self.built:
            return self.image
        settings = self.built[-1][2]
        labels = (
            self.labels if self.labels is not None else dict(settings.labels if settings else {})
        )
        return replace(self.image, labels=labels)


def _copy_producer(tmp_path: Path, checkout_pin: Path) -> Path:
    target = tmp_path / "libreoffice"
    shutil.copytree(checkout_pin, target)
    return target


def _image(digest: str) -> ImageInfo:
    return ImageInfo(
        reference="docularity/producer-libreoffice:25.2.3.2",
        image_id=digest,
        repo_digests=(f"docularity/producer-libreoffice@{digest}",),
    )


def _runtime(trees: list[DocTree], digest: str) -> FakeLibreOffice:
    return FakeLibreOffice(
        by_python_docx(trees, "LibreOffice 25.2.3.2 520(Build:2)"), image_id=digest
    )


def test_a_build_is_reproducible_and_pins_the_digest_of_the_image_it_built(
    tmp_path: Path, checkout_pin: Path, trees: list[DocTree]
) -> None:
    directory = _copy_producer(tmp_path, checkout_pin)
    digest = "sha256:" + "a" * 64
    builder = _Builder(_image(digest))
    runtime = _runtime(trees, digest)
    before = (directory / DESCRIPTION_FILENAME).read_text(encoding="utf-8")

    built = build_image(builder, runtime, directory)

    [(files, tag, settings)] = builder.built
    inputs = {
        name: (directory / name).read_bytes()
        for name in ("Dockerfile", "convert.sh", "snapshot.sources")
    }
    assert files == inputs, "producer.yaml records the build; it is not an input of it"
    assert tag == "docularity/producer-libreoffice:25.2.3.2"
    assert settings is not None
    assert (settings.source_date_epoch, settings.no_cache) == (BUILD_EPOCH, True)
    dockerfile = inputs["Dockerfile"].decode()
    (base,) = re.findall(r"^FROM \S+@(sha256:[0-9a-f]{64})$", dockerfile, re.MULTILINE)
    # The Dockerfile sets the entrypoint's mode in the image (COPY --chmod); none is executable.
    revision = git_tree_id({name: (False, data) for name, data in inputs.items()})
    assert dict(settings.labels) == {
        BASE_DIGEST_LABEL: base,
        LICENSES_LABEL: "MPL-2.0",
        REVISION_LABEL: revision,
    }
    assert (built.revision, built.labels) == (revision, settings.labels)
    assert built.description.image == f"docularity/producer-libreoffice@{digest}"
    after = (directory / DESCRIPTION_FILENAME).read_text(encoding="utf-8")
    assert after.splitlines()[:-1] == before.splitlines()[:-1], "only the image line changes"
    assert runtime.requests[0].args == ("--version",)


def test_the_description_is_not_a_build_input(
    tmp_path: Path, checkout_pin: Path, trees: list[DocTree]
) -> None:
    directory = _copy_producer(tmp_path, checkout_pin)
    digest = "sha256:" + "a" * 64
    first, second = _Builder(_image(digest)), _Builder(_image(digest))
    build_image(first, _runtime(trees, digest), directory)
    path = directory / DESCRIPTION_FILENAME
    path.write_text("# a new comment\n" + path.read_text(encoding="utf-8"), encoding="utf-8")
    build_image(second, _runtime(trees, digest), directory)
    assert first.built == second.built


def test_a_licence_that_is_not_spdx_is_not_built(
    tmp_path: Path, checkout_pin: Path, fake: FakeLibreOffice
) -> None:
    directory = _copy_producer(tmp_path, checkout_pin)
    path = directory / DESCRIPTION_FILENAME
    path.write_text(
        path.read_text(encoding="utf-8").replace(
            "license: MPL-2.0", "license: Mozilla Public License"
        ),
        encoding="utf-8",
    )
    before = path.read_bytes()
    builder = _Builder(_image("sha256:" + "a" * 64))
    with pytest.raises(ProducerUnavailableError, match="SPDX"):
        build_image(builder, fake, directory)
    assert builder.built == []
    assert path.read_bytes() == before


def test_an_image_not_labelled_as_built_is_not_pinned(
    tmp_path: Path, checkout_pin: Path, trees: list[DocTree]
) -> None:
    directory = _copy_producer(tmp_path, checkout_pin)
    digest = "sha256:" + "a" * 64
    before = (directory / DESCRIPTION_FILENAME).read_bytes()
    builder = _Builder(_image(digest), labels={"org.opencontainers.image.version": "13"})
    with pytest.raises(ProducerUnavailableError, match="not described as it was built"):
        build_image(builder, _runtime(trees, digest), directory)
    assert (directory / DESCRIPTION_FILENAME).read_bytes() == before


def test_a_build_that_reports_another_libreoffice_is_not_pinned(
    tmp_path: Path, checkout_pin: Path, trees: list[DocTree]
) -> None:
    directory = _copy_producer(tmp_path, checkout_pin)
    digest = "sha256:" + "b" * 64
    image = ImageInfo("t", digest, (f"docularity/producer-libreoffice@{digest}",))
    runtime = FakeLibreOffice(by_python_docx(trees, "LibreOffice 7.0.0.0 x"), image_id=digest)
    before = (directory / DESCRIPTION_FILENAME).read_bytes()
    with pytest.raises(ProducerUnavailableError, match="reports"):
        build_image(_Builder(image), runtime, directory)
    assert (directory / DESCRIPTION_FILENAME).read_bytes() == before


def test_a_build_without_a_digest_of_its_own_is_not_pinned(
    tmp_path: Path, checkout_pin: Path, fake: FakeLibreOffice
) -> None:
    directory = _copy_producer(tmp_path, checkout_pin)
    image = ImageInfo("t", "sha256:" + "c" * 64, ("elsewhere/other@sha256:" + "c" * 64,))
    with pytest.raises(ProducerUnavailableError, match="cannot be pinned"):
        build_image(_Builder(image), fake, directory)
    with pytest.raises(ProducerUnavailableError, match="does not list it"):
        build_image(_Builder(None), fake, directory)


def test_the_checkout_records_the_libreoffice_licence(checkout_pin: Path) -> None:
    assert load_description(checkout_pin).license == "MPL-2.0"


def test_a_description_is_strict() -> None:
    valid = {
        "name": "libreoffice",
        "libreoffice_version": "25.2.3.2",
        "debian_package_version": "x",
        "license": "MPL-2.0",
        "image": "a@sha256:" + "0" * 64,
    }
    ProducerDescription.model_validate(valid)
    with pytest.raises(ValueError, match="libreoffice_version"):
        ProducerDescription.model_validate(valid | {"libreoffice_version": 25})
    without_licence = {key: value for key, value in valid.items() if key != "license"}
    with pytest.raises(ValueError, match="license"):
        ProducerDescription.model_validate(without_licence)


# ---------------------------------------------------------------------------
# A corpus with both producers, generated and validated
# ---------------------------------------------------------------------------


@pytest.fixture
def with_fake(fake: FakeLibreOffice, monkeypatch: pytest.MonkeyPatch) -> FakeLibreOffice:
    monkeypatch.setitem(REGISTERED_PRODUCERS, "libreoffice", LibreOfficeProducer(fake))
    return fake


def test_every_tree_is_rendered_by_both_producers(
    tmp_path: Path, with_fake: FakeLibreOffice
) -> None:
    corpus = generate_corpus(tmp_path / "corpus", seed=SEED, size=SIZE, categories=["prose"])
    documents = corpus.manifest.documents
    assert [entry.id for entry in documents] == [
        f"prose-{index:03d}-{producer}"
        for index in range(SIZE)
        for producer in ("python-docx", "libreoffice")
    ]
    for python_docx, libre in zip(documents[::2], documents[1::2], strict=True):
        assert tree_id(python_docx) == tree_id(libre)
        assert python_docx.gt_sha256 == libre.gt_sha256
        assert "producer:libreoffice" in libre.tags
        assert libre.provenance.producer_version == LibreOfficeProducer().version()
        assert libre.provenance.producer_version.endswith(f"@{pinned_digest()}")
    assert validate_corpus(corpus.path, runtime=with_fake) == []


def test_validation_renders_through_the_runtime_it_is_given(
    tmp_path: Path, with_fake: FakeLibreOffice
) -> None:
    corpus = generate_corpus(tmp_path / "corpus", seed=SEED, size=SIZE, categories=["prose"])
    elsewhere = FakeLibreOffice(with_fake.conversion, image_id="sha256:" + "9" * 64)
    problems = validate_corpus(corpus.path, runtime=elsewhere)
    assert {(problem.doc_id, problem.code) for problem in problems} == {
        (f"prose-{index:03d}-libreoffice", "producer-image-mismatch") for index in range(SIZE)
    }
    gone = FakeLibreOffice(with_fake.conversion, fail="no daemon")
    problems = validate_corpus(corpus.path, runtime=gone)
    assert {problem.code for problem in problems} == {"rerender-unavailable"}
    assert all(problem.severity == "error" for problem in problems)
    assert validate_corpus(corpus.path, runtime=gone, rerender=False) == []


def test_a_libreoffice_document_its_tree_does_not_render_is_caught(
    tmp_path: Path, with_fake: FakeLibreOffice
) -> None:
    """The python-docx document pinned in place of the LibreOffice one of the same tree:
    same content, other bytes. Only re-rendering through the container tells."""
    corpus = generate_corpus(tmp_path / "corpus", seed=SEED, size=SIZE, categories=["prose"])
    root = corpus.root
    (root / "docs" / "prose-001-libreoffice.docx").write_bytes(
        (root / "docs" / "prose-001-python-docx.docx").read_bytes()
    )
    text = (root / MANIFEST_FILENAME).read_text(encoding="utf-8")
    entries = corpus.manifest.by_id()
    swapped = entries["prose-001-python-docx"].sha256
    (root / MANIFEST_FILENAME).write_text(
        text.replace(entries["prose-001-libreoffice"].sha256, swapped), encoding="utf-8"
    )
    assert swapped != entries["prose-001-libreoffice"].sha256
    problems = validate_corpus(corpus.path, runtime=with_fake)
    assert [(problem.doc_id, problem.code) for problem in problems] == [
        ("prose-001-libreoffice", "rerender-mismatch")
    ]


def test_trees_libreoffice_cannot_render_faithfully_are_all_listed(
    tmp_path: Path, trees: list[DocTree], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every refused document is named, with the reason, and no corpus is written."""

    def unfaithful(odt: bytes, args: tuple[str, ...]) -> dict[str, bytes]:
        if odt == write_odt(trees[1]):
            return dict(by_python_docx(trees)(odt, args))
        return dict(by_python_docx(trees)(write_odt(trees[1]), args))

    monkeypatch.setitem(
        REGISTERED_PRODUCERS, "libreoffice", LibreOfficeProducer(FakeLibreOffice(unfaithful))
    )
    out = tmp_path / "corpus"
    with pytest.raises(CorpusRefusedError) as raised:
        generate_corpus(out, seed=SEED, size=SIZE, categories=["prose"])
    assert [doc_id for doc_id, _ in raised.value.refused] == [
        "prose-000-libreoffice",
        "prose-002-libreoffice",
    ]
    assert all("does not hold the tree" in reason for _, reason in raised.value.refused)
    assert list(out.iterdir()) == []


def test_a_producer_that_cannot_run_stops_generation_and_leaves_no_corpus(
    tmp_path: Path, trees: list[DocTree], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(
        REGISTERED_PRODUCERS,
        "libreoffice",
        LibreOfficeProducer(FakeLibreOffice(by_python_docx(trees), unavailable=True)),
    )
    out = tmp_path / "corpus"
    with pytest.raises(ProducerUnavailableError):
        generate_corpus(out, seed=SEED, size=SIZE, categories=["prose"])
    assert not out.exists() or list(out.iterdir()) == []
