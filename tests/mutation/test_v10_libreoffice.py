"""Mutation tests for the LibreOffice half of V1 and V10 (spec §4: V10 re-renders the
LibreOffice documents through the pinned producer container, whose image digest must
equal the one recorded).

The corpus holds both producers' documents of every tree. The producer container
is pretended (:mod:`support.fake_libreoffice`): its conversion answers each ODT
with a document of the same tree that python-docx did not write byte for byte.
The same breakages against the real LibreOffice image are at the end, marked
``docker``. Each test breaks a copy of one healthy run in exactly one way.
"""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from docularity.adapters.docker import DockerRuntime
from docularity.adapters.runtime import ContainerRuntime
from docularity.corpus.generator import build_tree
from docularity.corpus.producers import REGISTERED_PRODUCERS, LibreOfficeProducer
from docularity.corpus.producers.odt import write_odt
from docularity.runner.layout import input_filename
from docularity.verify.model import VerifyReport
from support.fake_libreoffice import FakeLibreOffice, Routing, by_python_docx
from support.fake_runtime import FakeRuntime
from support.generated_run import (
    CATEGORIES,
    SEED,
    copy_run,
    edit_entry,
    entry_of,
    make_generated_run,
    pin_document,
    repin_manifest,
)
from support.pipeline import ScoredRun, assert_passes

SIZE = 3
BOTH = ("python-docx", "libreoffice")
DOC = "prose-001-libreoffice"
SAME_TREE = "prose-001-python-docx"
OTHER_TREE = "prose-002-libreoffice"


def stand_in() -> FakeLibreOffice:
    trees = [
        build_tree(SEED, category, index)[0] for category in CATEGORIES for index in range(SIZE)
    ]
    return FakeLibreOffice(by_python_docx(trees))


@pytest.fixture(scope="module")
def pristine(tmp_path_factory: pytest.TempPathFactory) -> Iterator[ScoredRun]:
    root = tmp_path_factory.mktemp("v10-libreoffice")
    with pytest.MonkeyPatch.context() as patch:
        patch.setitem(REGISTERED_PRODUCERS, "libreoffice", LibreOfficeProducer(stand_in()))
        healthy = make_generated_run(root / "pristine", size=SIZE, producers=BOTH)
    yield healthy
    shutil.rmtree(root, ignore_errors=True)


@pytest.fixture
def run(pristine: ScoredRun, tmp_path: Path) -> Iterator[ScoredRun]:
    copy = copy_run(pristine, tmp_path / "run")
    yield copy
    shutil.rmtree(tmp_path / "run", ignore_errors=True)


def verify(
    run: ScoredRun, producer: ContainerRuntime | None = None, **overrides: Any
) -> VerifyReport:
    """``verify`` with the engines on their fake and the producer on ``producer``."""
    runtime = Routing(FakeRuntime(run.behavior), producer or stand_in())
    return run.verify(runtime=runtime, **overrides)


def findings(report: VerifyReport, check: str) -> str:
    assert check in report.failed_ids, f"{check} did not fire; failed: {report.failed_ids}"
    return " ".join(next(result for result in report.results if result.id == check).findings)


def swap_in(run: ScoredRun, doc_id: str, source: str) -> None:
    """Put document ``source`` in place of ``doc_id``, with every pin updated."""
    target = run.env.corpus.doc_path(entry_of(run, doc_id))
    shutil.copyfile(run.env.corpus.doc_path(entry_of(run, source)), target)
    pin_document(run, doc_id)
    repin_manifest(run)
    staged = run.layout.input_dir(doc_id) / input_filename("docx")
    staged.chmod(0o644)
    shutil.copyfile(target, staged)


# ---------------------------------------------------------------------------
# A healthy run with both producers
# ---------------------------------------------------------------------------


def test_a_run_on_both_producers_documents_passes_v1_and_v10(run: ScoredRun) -> None:
    documents = run.env.corpus.manifest.documents
    assert [entry.id for entry in documents][:2] == [
        "prose-000-python-docx",
        "prose-000-libreoffice",
    ]
    assert len(documents) == 2 * SIZE
    report = verify(run)
    assert_passes(report, "V1", "V10")
    checked = next(result for result in report.results if result.id == "V10").checked
    assert checked.startswith(f"{2 * SIZE} ground truth(s) re-rendered")


def test_re_rendering_goes_through_the_producer_container(run: ScoredRun) -> None:
    producer = stand_in()
    assert_passes(verify(run, producer), "V10")
    assert len(producer.requests) == SIZE
    assert all(
        request.name.startswith("docularity.producer.libreoffice.") for request in producer.requests
    )


# ---------------------------------------------------------------------------
# The document comes from its tree, through the pinned image
# ---------------------------------------------------------------------------


def test_the_other_producers_document_of_the_same_tree_is_caught(run: ScoredRun) -> None:
    """Same content, a valid DOCX, every hash re-pinned: only re-rendering tells."""
    swap_in(run, DOC, SAME_TREE)
    report = verify(run)
    assert_passes(report, "V1")
    assert f"(rerender-mismatch): {DOC}" in findings(report, "V10")


def test_another_trees_libreoffice_document_is_caught(run: ScoredRun) -> None:
    swap_in(run, DOC, OTHER_TREE)
    report = verify(run)
    assert_passes(report, "V1")
    assert f"(rerender-mismatch): {DOC}" in findings(report, "V10")


def test_a_recorded_image_digest_other_than_the_pinned_one_is_caught(run: ScoredRun) -> None:
    """The document says it came from another image than the one the harness pins."""
    recorded = entry_of(run, DOC).provenance.producer_version
    other = recorded.rsplit("@", 1)[0] + "@sha256:" + "e" * 64
    edit_entry(run, DOC, provenance={"producer_version": other})
    repin_manifest(run)
    text = findings(verify(run), "V10")
    assert "(rerender-skipped)" in text
    assert DOC in text


def test_an_image_that_is_not_the_pinned_one_is_caught(run: ScoredRun) -> None:
    """The pinned reference resolves to an image of another digest."""
    impostor = FakeLibreOffice(stand_in().conversion, image_id="sha256:" + "f" * 64)
    text = findings(verify(run, impostor), "V10")
    assert "(producer-image-mismatch)" in text
    assert all(f"prose-00{index}-libreoffice" in text for index in range(SIZE))
    assert "-python-docx" not in text


def test_a_container_that_ran_from_another_image_is_caught(run: ScoredRun) -> None:
    switched = FakeLibreOffice(stand_in().conversion, run_image_id="sha256:" + "d" * 64)
    assert "(producer-image-mismatch)" in findings(verify(run, switched), "V10")


def test_a_conversion_that_no_longer_holds_the_tree_is_caught(run: ScoredRun) -> None:
    """The fidelity check runs on every re-rendering too."""
    trees = [build_tree(SEED, "prose", index)[0] for index in range(SIZE)]
    convert = by_python_docx(trees)
    wrong = FakeLibreOffice(lambda odt, args: convert(write_odt(trees[0]), args))
    text = findings(verify(run, wrong), "V10")
    assert "(rerender-mismatch)" in text
    assert "prose-001-libreoffice" in text


# ---------------------------------------------------------------------------
# What cannot be re-rendered is not shown
# ---------------------------------------------------------------------------


def test_without_a_container_runtime_libreoffice_documents_are_not_shown(run: ScoredRun) -> None:
    text = findings(run.verify(runtime=None), "V10")
    assert "(rerender-unavailable)" in text
    assert all(f"prose-00{index}-libreoffice" in text for index in range(SIZE))


def test_a_runtime_that_fails_shows_nothing(run: ScoredRun) -> None:
    broken = FakeLibreOffice(stand_in().conversion, fail="the daemon is gone")
    assert "(rerender-unavailable)" in findings(verify(run, broken), "V10")


def test_a_missing_producer_image_shows_nothing(run: ScoredRun) -> None:
    missing = FakeLibreOffice(stand_in().conversion, unavailable=True)
    assert "(rerender-unavailable)" in findings(verify(run, missing), "V10")


# ---------------------------------------------------------------------------
# The allowlist, and V1 on the LibreOffice half
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("name", ["LibreOffice", "libreoffice-unpinned", "soffice"])
def test_a_producer_not_on_the_allowlist_is_caught(run: ScoredRun, name: str) -> None:
    edit_entry(run, DOC, provenance={"producer": name})
    repin_manifest(run)
    report = verify(run)
    assert "(producer-not-registered)" in findings(report, "V10")
    assert_passes(report, "V1")


def test_a_libreoffice_document_changed_after_the_run_fails_v1(run: ScoredRun) -> None:
    path = run.env.corpus.doc_path(entry_of(run, DOC))
    path.write_bytes(path.read_bytes() + b"\x00")
    assert f"(doc-hash-mismatch): {DOC}" in findings(verify(run), "V1")


def test_a_libreoffice_document_not_given_to_the_engines_fails_v1(run: ScoredRun) -> None:
    staged = run.layout.input_dir(DOC) / input_filename("docx")
    staged.chmod(0o644)
    shutil.copyfile(run.env.corpus.doc_path(entry_of(run, SAME_TREE)), staged)
    assert DOC in findings(verify(run), "V1")


# ---------------------------------------------------------------------------
# The same with the real LibreOffice image
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def real(tmp_path_factory: pytest.TempPathFactory) -> Iterator[ScoredRun]:
    root = tmp_path_factory.mktemp("v10-libreoffice-docker")
    healthy = make_generated_run(root / "pristine", size=2, producers=BOTH)
    yield healthy
    shutil.rmtree(root, ignore_errors=True)


@pytest.fixture
def real_run(real: ScoredRun, tmp_path: Path) -> Iterator[ScoredRun]:
    copy = copy_run(real, tmp_path / "run")
    yield copy
    shutil.rmtree(tmp_path / "run", ignore_errors=True)


@pytest.mark.docker
def test_a_run_on_real_libreoffice_documents_passes_v1_and_v10(real_run: ScoredRun) -> None:
    report = verify(real_run, DockerRuntime())
    assert_passes(report, "V1", "V10")


@pytest.mark.docker
def test_the_python_docx_document_in_place_of_a_real_libreoffice_one_is_caught(
    real_run: ScoredRun,
) -> None:
    swap_in(real_run, DOC, SAME_TREE)
    report = verify(real_run, DockerRuntime())
    assert_passes(report, "V1")
    assert f"(rerender-mismatch): {DOC}" in findings(report, "V10")


@pytest.mark.docker
def test_a_real_document_recorded_with_another_image_digest_is_caught(real_run: ScoredRun) -> None:
    recorded = entry_of(real_run, DOC).provenance.producer_version
    edit_entry(real_run, DOC, provenance={"producer_version": recorded[:-6] + "000000"})
    repin_manifest(real_run)
    assert "(rerender-skipped)" in findings(verify(real_run, DockerRuntime()), "V10")
