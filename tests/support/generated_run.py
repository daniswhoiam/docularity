"""A run on a generated corpus, for the checks that judge the corpus itself (V1, V10).

The corpus of :mod:`support.factories` is written by hand: its producer is not
registered and its ``.docx`` files are not documents, so a check that re-renders
or regenerates ground truth can never pass on it. Here the corpus comes from the
generator, pretend engines convert it with the fake runtime, and the run is
scored and reported like any other.

Copying a run takes a tenth of the time it takes to generate, execute and score
one. A test module therefore builds one run and gives every test its own copy
of the whole tree (corpus, adapters, run spec and run directory), which the
test then breaks.
"""

from __future__ import annotations

import shutil
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest

from docularity.adapters.runtime import ContainerRequest
from docularity.canonical import sha256_file
from docularity.corpus.generator import build_tree, generate_corpus
from docularity.corpus.manifest import LoadedManifest, ManifestEntry, load_manifest, write_manifest
from docularity.corpus.producers import REGISTERED_PRODUCERS, LibreOfficeProducer
from docularity.corpus.tree import DocTree
from docularity.report.build import report_run
from docularity.runner.layout import RunLayout
from docularity.runner.spec import load_run_spec
from docularity.scoring.reference_markdown import render_reference_markdown
from docularity.scoring.run import score_run
from support.factories import RunEnv, write_adapter, write_run_spec
from support.fake_libreoffice import FakeLibreOffice, by_python_docx
from support.fake_runtime import (
    Behavior,
    FakeBehavior,
    FakeRuntime,
    doc_of,
    engine_of,
    error_result,
    garbage_bytes,
    ok_markdown,
    timeout,
)
from support.pipeline import ScoredRun, edit_json, rewrite_run_spec

SEED = 1130
SIZE = 4
#: Only ``prose``, which keeps these runs small. The table metrics then apply to no document.
CATEGORIES: tuple[str, ...] = ("prose",)
#: python-docx only, which needs no container. The runs with both producers are in the
#: Docker-marked tests (``tests/mutation/test_v10_libreoffice.py``).
PRODUCERS: tuple[str, ...] = ("python-docx",)

#: ``steady`` converts every document faithfully; ``shaky`` fails in a different way on each.
ENGINES: tuple[str, ...] = ("steady", "shaky")

#: Makes the behavior of the pretend containers from the reference outputs.
type BehaviorFactory = Callable[[Mapping[str, str]], Behavior]


def reference_outputs(corpus: LoadedManifest) -> dict[str, str]:
    """The reference Markdown rendering of every document's ground truth, by document id."""
    return {
        entry.id: render_reference_markdown(
            DocTree.model_validate_json(corpus.gt_path(entry).read_bytes())
        )
        for entry in corpus.manifest.documents
    }


def faithful_and_failing(outputs: Mapping[str, str]) -> Behavior:
    """steady writes the reference rendering of every document. shaky writes half of it for
    the first document, then reports an error, times out and writes garbage, in turn."""
    order = sorted(outputs)

    def behavior(request: ContainerRequest) -> FakeBehavior:
        doc_id = doc_of(request)
        reference = outputs[doc_id]
        if engine_of(request) == "steady":
            return ok_markdown(reference)
        outcomes = (
            ok_markdown(reference[: len(reference) // 2]),
            error_result("ConversionError", "could not read the document"),
            timeout(),
            garbage_bytes(),
        )
        return outcomes[order.index(doc_id) % len(outcomes)]

    return behavior


def with_baselines(outputs: Mapping[str, str]) -> Behavior:
    """steady writes the reference rendering; the baselines of SPEC 3.7 write nothing
    (``empty``) and the text without heading markers (``raw-text``)."""

    def behavior(request: ContainerRequest) -> FakeBehavior:
        reference = outputs[doc_of(request)]
        plain = "\n".join(line.lstrip("#").lstrip() for line in reference.splitlines())
        return ok_markdown({"empty": "", "raw-text": plain}.get(engine_of(request), reference))

    return behavior


def generated_env(
    root: Path,
    *,
    engines: Sequence[str] = ENGINES,
    repetitions: int = 1,
    size: int = SIZE,
    metrics: Sequence[str] = ("text_f1",),
    producers: Sequence[str] = PRODUCERS,
    categories: Sequence[str] | None = None,
) -> RunEnv:
    """A generated corpus, an adapter per engine and a run spec, under ``root``.

    The corpus holds ``size`` trees of ``categories`` (by default :data:`CATEGORIES`).
    """
    corpus = generate_corpus(
        root / "corpus",
        seed=SEED,
        size=size,
        categories=CATEGORIES if categories is None else categories,
        producers=producers,
    )
    return env_on_corpus(root, corpus, engines=engines, repetitions=repetitions, metrics=metrics)


def env_on_corpus(
    root: Path,
    corpus: LoadedManifest,
    *,
    engines: Sequence[str] = ENGINES,
    repetitions: int = 1,
    metrics: Sequence[str] = ("text_f1",),
) -> RunEnv:
    """An adapter per engine and a run spec on ``corpus``, under ``root``."""
    adapters_dir = root / "adapters"
    for engine in engines:
        write_adapter(adapters_dir, engine)
    spec_path = write_run_spec(
        root / "run.yaml", corpus, engines, repetitions=repetitions, metrics=metrics
    )
    return RunEnv(
        root=root,
        corpus=corpus,
        adapters_dir=adapters_dir,
        spec_path=spec_path,
        runs_root=root / "runs",
        engines=tuple(engines),
    )


def finish(env: RunEnv, run_dir: Path, behavior: Behavior, repo: Path | None = None) -> ScoredRun:
    """Score and report the executed run in ``run_dir``."""
    score_run(run_dir, repo=repo)
    report_run(run_dir)
    return ScoredRun(env=env, layout=RunLayout(run_dir), behavior=behavior, repo=repo)


def run_on(env: RunEnv, behavior: BehaviorFactory, repo: Path | None = None) -> ScoredRun:
    """Execute, score and report a run on ``env``'s corpus; ``repo`` is the harness checkout."""
    acting = behavior(reference_outputs(env.corpus))
    outcome = env.execute(FakeRuntime(acting), repo=repo)
    assert outcome.complete
    return finish(env, outcome.run_dir, acting, repo)


def make_generated_run(
    root: Path,
    *,
    engines: Sequence[str] = ENGINES,
    repetitions: int = 1,
    size: int = SIZE,
    metrics: Sequence[str] = ("text_f1",),
    behavior: BehaviorFactory = faithful_and_failing,
    producers: Sequence[str] = PRODUCERS,
    categories: Sequence[str] | None = None,
) -> ScoredRun:
    """Generate a corpus under ``root``, execute, score and report a run on it."""
    env = generated_env(
        root,
        engines=engines,
        repetitions=repetitions,
        size=size,
        metrics=metrics,
        producers=producers,
        categories=categories,
    )
    return run_on(env, behavior)


#: Both registered producers: every tree rendered twice (ADR 0025).
BOTH_PRODUCERS: tuple[str, ...] = ("python-docx", "libreoffice")


def make_paired_run(
    root: Path,
    *,
    engines: Sequence[str] = ENGINES,
    size: int = SIZE,
    metrics: Sequence[str] = ("text_f1",),
    behavior: BehaviorFactory = faithful_and_failing,
    categories: Sequence[str] | None = None,
) -> ScoredRun:
    """A run on a generated corpus whose every tree is rendered by both producers.

    The LibreOffice container is pretended (:mod:`support.fake_libreoffice`): its
    conversion answers each tree's ODT with a document of that tree, so the run
    needs no Docker. Its manifest pairs the two renderings of each tree as a real
    corpus does (``<tree>-python-docx`` and ``<tree>-libreoffice``, one ground truth).
    """
    chosen = CATEGORIES if categories is None else tuple(categories)
    trees = [build_tree(SEED, category, index)[0] for category in chosen for index in range(size)]
    with pytest.MonkeyPatch.context() as patch:
        patch.setitem(
            REGISTERED_PRODUCERS,
            "libreoffice",
            LibreOfficeProducer(FakeLibreOffice(by_python_docx(trees))),
        )
        return make_generated_run(
            root,
            engines=engines,
            size=size,
            metrics=metrics,
            behavior=behavior,
            producers=BOTH_PRODUCERS,
            categories=chosen,
        )


def copy_run(run: ScoredRun, target: Path) -> ScoredRun:
    """A copy of ``run`` at ``target``: corpus, adapters, run spec and run directory.

    The tree is copied as a whole, so every relative path in it (the run
    directory's way to its corpus manifest, the run spec's) still leads where it
    led in the original. ``target`` may exist, as a test's own ``tmp_path`` does.
    """
    source = run.env.root.resolve()
    shutil.copytree(source, target, symlinks=True, dirs_exist_ok=True)
    copied = target.resolve()

    def moved(path: Path) -> Path:
        return copied / path.resolve().relative_to(source)

    env = RunEnv(
        root=copied,
        corpus=load_manifest(moved(run.env.corpus.path)),
        adapters_dir=moved(run.env.adapters_dir),
        spec_path=moved(run.env.spec_path),
        runs_root=moved(run.env.runs_root),
        engines=run.env.engines,
    )
    return ScoredRun(
        env=env, layout=RunLayout(moved(run.run_dir)), behavior=run.behavior, repo=run.repo
    )


# ---------------------------------------------------------------------------
# Breaking the corpus
# ---------------------------------------------------------------------------


def entry_of(run: ScoredRun, doc_id: str) -> ManifestEntry:
    """The manifest entry of ``doc_id``, as the corpus manifest says now."""
    return load_manifest(run.env.corpus.path).manifest.by_id()[doc_id]


def edit_entry(run: ScoredRun, doc_id: str, **changes: Any) -> None:
    """Rewrite the corpus manifest with fields of one entry changed (validated).

    ``provenance`` may be given as a partial mapping; its other fields stay.
    """
    loaded = load_manifest(run.env.corpus.path)
    documents: list[ManifestEntry] = []
    for entry in loaded.manifest.documents:
        if entry.id == doc_id:
            raw = entry.model_dump(mode="json")
            if "provenance" in changes:
                changes = {**changes, "provenance": {**raw["provenance"], **changes["provenance"]}}
            entry = ManifestEntry.model_validate({**raw, **changes})
        documents.append(entry)
    write_manifest(
        run.env.corpus.path, loaded.manifest.model_copy(update={"documents": tuple(documents)})
    )


def pin_ground_truth(run: ScoredRun, doc_id: str) -> None:
    """Make the manifest pin the ground-truth file of ``doc_id`` as it is on disk now."""
    path = run.env.corpus.gt_path(entry_of(run, doc_id))
    edit_entry(run, doc_id, gt_sha256=sha256_file(path))


def pin_document(run: ScoredRun, doc_id: str) -> None:
    """Make the manifest pin the document file of ``doc_id`` as it is on disk now."""
    path = run.env.corpus.doc_path(entry_of(run, doc_id))
    edit_entry(run, doc_id, sha256=sha256_file(path))


def repin_manifest(run: ScoredRun) -> None:
    """Pin the run to the corpus manifest as it is now, as a forger would.

    The run spec in the run directory gets the manifest's new hash, and the
    receipt gets both the manifest's and the run spec's.
    """
    pinned = load_run_spec(run.layout.spec).spec.corpus.sha256
    digest = sha256_file(run.env.corpus.path)
    rewrite_run_spec(run, lambda spec: spec.replace(pinned, digest))
    edit_json(run.layout.receipt, lambda receipt: receipt.update(corpus_manifest_sha256=digest))
