"""Mutation tests for V10's rule on the corpus as a whole (question Q122, decided (a)).

V10 requires the corpus manifest to be exactly what the generator writes for one seed,
one size and its producers: one seed for every entry; the trees of every category the
generator plans for that many trees, none missing and none extra; every tree rendered
by every producer the manifest lists; and the entries in the generator's order. The
size, the categories and the producers are the manifest's own: how many trees its
entries hold, and the categories and producers they name.

Without it, a manifest put together tree by tree, every entry genuine, passed every
check (WP10 audit, finding 1), and the same entries in another order gave other
bootstrap intervals (finding 8). Each test below breaks a healthy run in one way and
expects V10 to name what differs; the healthy ones show what the rule accepts.
"""

from __future__ import annotations

import shutil
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import Any

import pytest
import yaml

from docularity.canonical import sha256_file
from docularity.corpus.generator import build_tree, generate_corpus
from docularity.corpus.manifest import (
    LoadedManifest,
    Manifest,
    ManifestEntry,
    load_manifest,
    write_manifest,
)
from docularity.corpus.validate import generated_corpus_problems
from docularity.verify.model import VerifyReport
from support.checkouts import make_checkout
from support.fake_libreoffice import FakeLibreOffice, Routing, by_python_docx
from support.fake_runtime import FakeRuntime
from support.generated_run import (
    CATEGORIES,
    PRODUCERS,
    SEED,
    copy_run,
    env_on_corpus,
    make_generated_run,
    make_paired_run,
    repin_manifest,
    run_on,
    with_baselines,
)
from support.pipeline import ALL_METRICS, WITH_BASELINES, ScoredRun, assert_passes

SIZE = 4

#: The healthy paired run: three trees, each rendered by python-docx and by LibreOffice.
PAIRED_SIZE = 3

#: Where the run spec of this checkout says the slice-1 corpus is, and the hash it pins.
CHECKOUT = Path(__file__).resolve().parents[2]


# ---------------------------------------------------------------------------
# Healthy runs, and how a test breaks a copy of one
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def pristine(tmp_path_factory: pytest.TempPathFactory) -> Iterator[ScoredRun]:
    """Four prose trees of seed 1130, rendered by python-docx."""
    root = tmp_path_factory.mktemp("v10-corpus")
    yield make_generated_run(root / "pristine", size=SIZE)
    shutil.rmtree(root, ignore_errors=True)


@pytest.fixture
def run(pristine: ScoredRun, tmp_path: Path) -> Iterator[ScoredRun]:
    copy = copy_run(pristine, tmp_path / "run")
    yield copy
    shutil.rmtree(tmp_path / "run", ignore_errors=True)


def stand_in(size: int = PAIRED_SIZE, categories: Sequence[str] = CATEGORIES) -> FakeLibreOffice:
    trees = [
        build_tree(SEED, category, index)[0] for category in categories for index in range(size)
    ]
    return FakeLibreOffice(by_python_docx(trees))


@pytest.fixture(scope="module")
def paired_pristine(tmp_path_factory: pytest.TempPathFactory) -> Iterator[ScoredRun]:
    """Three prose trees of seed 1130, each rendered by both producers."""
    root = tmp_path_factory.mktemp("v10-corpus-paired")
    yield make_paired_run(root / "pristine", size=PAIRED_SIZE)
    shutil.rmtree(root, ignore_errors=True)


@pytest.fixture
def paired(paired_pristine: ScoredRun, tmp_path: Path) -> Iterator[ScoredRun]:
    copy = copy_run(paired_pristine, tmp_path / "run")
    yield copy
    shutil.rmtree(tmp_path / "run", ignore_errors=True)


def verify(run: ScoredRun, **overrides: Any) -> VerifyReport:
    """``verify`` with the engines on their fake and LibreOffice on its stand-in."""
    runtime = Routing(FakeRuntime(run.behavior), stand_in())
    return run.verify(**{"runtime": runtime, **overrides})


def v10_findings(report: VerifyReport) -> str:
    assert "V10" in report.failed_ids, f"V10 did not fire; failed: {report.failed_ids}"
    return " ".join(next(result for result in report.results if result.id == "V10").findings)


def entries(run: ScoredRun) -> list[ManifestEntry]:
    return list(load_manifest(run.env.corpus.path).manifest.documents)


def rewrite_entries(
    run: ScoredRun, change: Callable[[list[ManifestEntry]], list[ManifestEntry]]
) -> None:
    """Rewrite the corpus manifest's entries through ``change`` and pin the run to it."""
    loaded = load_manifest(run.env.corpus.path)
    changed = tuple(change(list(loaded.manifest.documents)))
    write_manifest(run.env.corpus.path, loaded.manifest.model_copy(update={"documents": changed}))
    repin_manifest(run)


def generated(root: Path, *, seed: int = SEED, size: int = SIZE) -> LoadedManifest:
    """A corpus as the generator writes it, with the categories and producer of these runs."""
    return generate_corpus(root, seed=seed, size=size, categories=CATEGORIES, producers=PRODUCERS)


def bring_in(run: ScoredRun, source: LoadedManifest, doc_id: str) -> ManifestEntry:
    """Copy the document and ground truth of ``doc_id`` from ``source`` into the run's corpus."""
    entry = source.manifest.by_id()[doc_id]
    for relative in (entry.path, entry.gt_path):
        target = run.env.corpus.root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source.root / relative, target)
    return entry


# ---------------------------------------------------------------------------
# One seed
# ---------------------------------------------------------------------------


def test_a_corpus_picked_tree_by_tree_from_several_seeds_is_caught(tmp_path: Path) -> None:
    """Finding 1 of the WP10 audit: every tree is taken from another seed, each entry is
    genuine (its document renders from its tree, its tree regenerates from its own seed),
    and the run on it is made honestly. Only V10 fails, and it names the seeds."""
    seeds = range(SEED, SEED + SIZE)
    pool = [generated(tmp_path / f"seed-{seed}", seed=seed) for seed in seeds]
    work = tmp_path / "work"
    corpus_dir = work / "corpus"
    corpus_dir.mkdir(parents=True)
    picked: list[ManifestEntry] = []
    for index, source in enumerate(pool):
        entry = source.manifest.documents[index]
        for relative in (entry.path, entry.gt_path):
            target = corpus_dir / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source.root / relative, target)
        picked.append(entry)
    write_manifest(
        corpus_dir / "corpus.json", Manifest(schema_version="1", documents=tuple(picked))
    )
    corpus = load_manifest(corpus_dir / "corpus.json")
    env = env_on_corpus(work, corpus, engines=WITH_BASELINES, metrics=ALL_METRICS)
    picked_run = run_on(env, with_baselines, repo=make_checkout(tmp_path / "checkout"))

    report = picked_run.verify()
    assert report.failed_ids == ("V10",)
    text = v10_findings(report)
    assert f"the entries name {SIZE} seeds" in text
    assert all(
        f"seed {seed} (1 entry: prose-{index:03d}-python-docx)" in text
        for index, seed in enumerate(seeds)
    )


def test_one_entry_from_another_seed_is_caught(run: ScoredRun, tmp_path: Path) -> None:
    other = generated(tmp_path / "other", seed=SEED + 1)
    doc_id = "prose-001-python-docx"
    replacement = bring_in(run, other, doc_id)
    rewrite_entries(run, lambda items: [replacement if e.id == doc_id else e for e in items])
    text = v10_findings(verify(run))
    assert "the entries name 2 seeds" in text
    assert f"seed {SEED} (3 entries" in text
    assert f"seed {SEED + 1} (1 entry: {doc_id})" in text
    # Each entry by itself is genuine: only the rule on the whole corpus finds it.
    assert "rerender-mismatch" not in text
    assert "regenerate-mismatch" not in text


# ---------------------------------------------------------------------------
# The trees the generator plans for that many trees
# ---------------------------------------------------------------------------


def test_a_missing_tree_is_caught(run: ScoredRun) -> None:
    """Three trees are left; for three prose trees the generator writes indexes 0 to 2."""
    rewrite_entries(run, lambda items: [e for e in items if e.id != "prose-001-python-docx"])
    text = v10_findings(verify(run))
    assert "(corpus-trees)" in text
    assert "missing: prose-001" in text
    assert "extra: prose-003" in text


def test_an_extra_tree_is_caught(run: ScoredRun, tmp_path: Path) -> None:
    """Index 5 of the same seed, added to indexes 0 to 3: five trees, and no index 4."""
    added = bring_in(run, generated(tmp_path / "larger", size=6), "prose-005-python-docx")
    rewrite_entries(run, lambda items: [*items, added])
    text = v10_findings(verify(run))
    assert "missing: prose-004" in text
    assert "extra: prose-005" in text


def test_the_round_robin_over_categories_is_required(tmp_path: Path) -> None:
    """Five trees over two categories are prose 0 to 2 and tables-simple 0 and 1; three
    tables-simple trees and two prose ones are not what the generator writes."""
    categories = ("prose", "tables-simple")
    healthy = make_generated_run(tmp_path / "healthy", size=5, categories=categories)
    assert_passes(verify(healthy), "V10")
    larger = generate_corpus(
        tmp_path / "larger", seed=SEED, size=6, categories=categories, producers=PRODUCERS
    )
    added = bring_in(healthy, larger, "tables-simple-002-python-docx")
    rewrite_entries(
        healthy, lambda items: [e for e in items if e.id != "prose-002-python-docx"] + [added]
    )
    text = v10_findings(verify(healthy))
    assert "missing: prose-002" in text
    assert "extra: tables-simple-002" in text


# ---------------------------------------------------------------------------
# Every tree by every producer the manifest lists
# ---------------------------------------------------------------------------


def test_a_tree_without_one_of_the_listed_producers_is_caught(paired: ScoredRun) -> None:
    rewrite_entries(paired, lambda items: [e for e in items if e.id != "prose-001-libreoffice"])
    text = v10_findings(verify(paired))
    assert "(corpus-producers)" in text
    assert "prose-001 (no libreoffice)" in text


# ---------------------------------------------------------------------------
# The generator's order
# ---------------------------------------------------------------------------


def reversed_entries(items: list[ManifestEntry]) -> list[ManifestEntry]:
    return items[::-1]


def two_swapped(items: list[ManifestEntry]) -> list[ManifestEntry]:
    """prose-000-libreoffice and prose-001-libreoffice change places."""
    return [items[0], items[3], items[2], items[1], *items[4:]]


def producers_swapped(items: list[ManifestEntry]) -> list[ManifestEntry]:
    """prose-000's LibreOffice document comes before its python-docx one."""
    return [items[1], items[0], *items[2:]]


@pytest.mark.parametrize(
    ("reorder", "first"),
    [
        (
            reversed_entries,
            "entry 1 is prose-002-libreoffice, where the generator writes prose-000-python-docx",
        ),
        (
            two_swapped,
            "entry 2 is prose-001-libreoffice, where the generator writes prose-000-libreoffice",
        ),
        (
            producers_swapped,
            "entry 1 is prose-000-libreoffice, where the generator writes prose-000-python-docx",
        ),
    ],
    ids=["reversed", "two-swapped", "producers-swapped-within-a-tree"],
)
def test_entries_out_of_the_generators_order_are_caught(
    paired: ScoredRun,
    reorder: Callable[[list[ManifestEntry]], list[ManifestEntry]],
    first: str,
) -> None:
    """Finding 8 of the WP10 audit: the same entries in another order gave other intervals."""
    rewrite_entries(paired, reorder)
    text = v10_findings(verify(paired))
    assert "(corpus-order)" in text
    assert first in text


# ---------------------------------------------------------------------------
# What the rule accepts
# ---------------------------------------------------------------------------


def test_a_run_on_one_producers_documents_passes(run: ScoredRun) -> None:
    assert_passes(verify(run), "V1", "V10")


def test_a_run_on_both_producers_documents_passes(paired: ScoredRun) -> None:
    assert_passes(verify(paired), "V1", "V10")


def test_a_run_with_several_repetitions_passes(tmp_path: Path) -> None:
    repeated = make_generated_run(tmp_path / "repeated", size=SIZE, repetitions=2)
    assert_passes(verify(repeated), "V10")


def test_a_moved_run_passes(run: ScoredRun, tmp_path: Path) -> None:
    moved = copy_run(run, tmp_path / "elsewhere" / "moved")
    assert_passes(verify(moved), "V1", "V10")


def test_the_next_tree_of_the_plan_makes_the_next_larger_corpus(
    run: ScoredRun, tmp_path: Path
) -> None:
    """Index 4 added to indexes 0 to 3 is exactly what the generator writes for five trees:
    the size is how many trees the manifest holds."""
    added = bring_in(run, generated(tmp_path / "larger", size=5), "prose-004-python-docx")
    rewrite_entries(run, lambda items: [*items, added])
    assert generated_corpus_problems(load_manifest(run.env.corpus.path).manifest) == []
    assert_passes(verify(run), "V10")


def _s1_manifest() -> Path | None:
    """The slice-1 corpus manifest, if a checkout this one lies in holds it.

    The run spec of this checkout pins its hash; the corpus is not committed. A worktree
    lies inside the main checkout, which holds it once the corpus has been generated.
    """
    spec = yaml.safe_load((CHECKOUT / "run.yaml").read_text(encoding="utf-8"))
    pinned: str = spec["corpus"]["sha256"]
    for directory in (CHECKOUT, *CHECKOUT.parents):
        candidate = directory / spec["corpus"]["manifest"]
        if candidate.is_file() and sha256_file(candidate) == pinned:
            return candidate
    return None


S1_MANIFEST = _s1_manifest()


@pytest.mark.skipif(S1_MANIFEST is None, reason="the slice-1 corpus has not been generated here")
def test_the_slice_1_corpus_is_what_the_generator_writes() -> None:
    """Seed 2026, 200 trees over the eight categories, both producers: no problem."""
    assert S1_MANIFEST is not None
    manifest = load_manifest(S1_MANIFEST).manifest
    assert len(manifest.documents) == 400
    assert generated_corpus_problems(manifest) == []
