"""Tests for corpus generation: layout, manifest, distribution and determinism."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest

from docularity.canonical import pretty_json, sha256_file
from docularity.corpus.categories import CATEGORY_ORDER
from docularity.corpus.generator import (
    CorpusDirectoryNotEmptyError,
    PlannedDocument,
    build_tree,
    generate_corpus,
    plan_corpus,
    select_categories,
)
from docularity.corpus.manifest import MANIFEST_FILENAME, Manifest, load_manifest
from docularity.corpus.producers import REGISTERED_PRODUCERS, Producer
from docularity.corpus.tree import DocTree
from docularity.corpus.validate import validate_corpus
from docularity.versions import GENERATOR_VERSION, POLICY_VERSION

SEED = 20260101


def _generate(out_dir: Path, size: int = 5, *, force: bool = False) -> Manifest:
    loaded = generate_corpus(out_dir, seed=SEED, size=size, categories=["prose"], force=force)
    return loaded.manifest


def _file_hashes(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): sha256_file(path)
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


# --------------------------------------------------------------------------
# Planning
# --------------------------------------------------------------------------


def test_round_robin_gives_equal_shares() -> None:
    plan = plan_corpus(200, CATEGORY_ORDER)
    assert Counter(doc.category for doc in plan) == dict.fromkeys(CATEGORY_ORDER, 25)
    assert plan[:9] == (
        *(PlannedDocument(category, 0) for category in CATEGORY_ORDER),
        PlannedDocument("prose", 1),
    )


def test_uneven_sizes_favour_earlier_categories() -> None:
    plan = plan_corpus(10, CATEGORY_ORDER)
    counts = Counter(doc.category for doc in plan)
    assert counts["prose"] == counts["deep-headings"] == 2
    assert all(counts[name] == 1 for name in CATEGORY_ORDER[2:])


def test_document_ids() -> None:
    assert [doc.doc_id for doc in plan_corpus(5, ["prose"])] == [
        "prose-000",
        "prose-001",
        "prose-002",
        "prose-003",
        "prose-004",
    ]
    assert PlannedDocument("tables-merged", 12).doc_id == "tables-merged-012"


def test_size_must_be_positive() -> None:
    with pytest.raises(ValueError, match="size"):
        plan_corpus(0, ["prose"])


def test_select_categories() -> None:
    assert select_categories(None) == CATEGORY_ORDER
    assert select_categories(["footnotes", "prose"]) == ("prose", "footnotes")
    with pytest.raises(ValueError, match="unknown"):
        select_categories(["prose", "poetry"])
    with pytest.raises(ValueError, match="more than once"):
        select_categories(["prose", "prose"])
    with pytest.raises(ValueError, match="at least one"):
        select_categories([])
    with pytest.raises(TypeError, match="single string"):
        select_categories("prose")


# --------------------------------------------------------------------------
# Output
# --------------------------------------------------------------------------


def test_generates_the_expected_layout(tmp_path: Path) -> None:
    out = tmp_path / "corpus"
    loaded = generate_corpus(out, seed=SEED, size=5, categories=["prose"])
    ids = [f"prose-{i:03d}" for i in range(5)]
    assert loaded.path == (out / MANIFEST_FILENAME).resolve()
    assert loaded.sha256 == sha256_file(out / MANIFEST_FILENAME)
    assert [entry.id for entry in loaded.manifest.documents] == ids
    assert sorted(p.name for p in (out / "docs").iterdir()) == [f"{i}.docx" for i in ids]
    assert sorted(p.name for p in (out / "gt").iterdir()) == [f"{i}.json" for i in ids]
    assert sorted(p.name for p in out.iterdir()) == ["corpus.json", "docs", "gt"]


def test_manifest_entries(tmp_path: Path) -> None:
    manifest = _generate(tmp_path / "corpus")
    assert load_manifest(tmp_path / "corpus" / MANIFEST_FILENAME).manifest == manifest
    for entry in manifest.documents:
        assert entry.path == f"docs/{entry.id}.docx"
        assert entry.gt_path == f"gt/{entry.id}.json"
        assert entry.format == "docx"
        assert entry.license == "MIT"
        assert entry.category == "prose"
        assert list(entry.tags) == sorted(entry.tags)
        assert "producer:python-docx" in entry.tags
        assert any(tag.startswith("lang:") for tag in entry.tags)
        assert any(tag.startswith("length:") for tag in entry.tags)
        assert entry.sha256 == sha256_file(tmp_path / "corpus" / entry.path)
        assert entry.gt_sha256 == sha256_file(tmp_path / "corpus" / entry.gt_path)
        provenance = entry.provenance
        assert provenance.producer == "python-docx"
        assert provenance.producer_version == REGISTERED_PRODUCERS["python-docx"].version()
        assert provenance.generator_version == GENERATOR_VERSION
        assert provenance.seed == SEED
        assert provenance.policy_version == POLICY_VERSION


def test_ground_truth_files_are_canonical_trees(tmp_path: Path) -> None:
    out = tmp_path / "corpus"
    manifest = _generate(out)
    for index, entry in enumerate(manifest.documents):
        text = (out / entry.gt_path).read_text(encoding="utf-8")
        tree = DocTree.model_validate_json(text)
        assert text == pretty_json(tree)
        assert tree == build_tree(SEED, "prose", index)[0]


def test_documents_differ_from_each_other(tmp_path: Path) -> None:
    manifest = _generate(tmp_path / "corpus")
    assert len({entry.sha256 for entry in manifest.documents}) == 5
    assert len({entry.gt_sha256 for entry in manifest.documents}) == 5


def test_no_host_dependent_values_in_the_output(tmp_path: Path) -> None:
    out = tmp_path / "corpus"
    _generate(out)
    for path in [out / MANIFEST_FILENAME, *(out / "gt").iterdir()]:
        text = path.read_text(encoding="utf-8")
        assert str(tmp_path) not in text
        assert str(Path.home()) not in text
    raw = json.loads((out / MANIFEST_FILENAME).read_text(encoding="utf-8"))
    assert set(raw) == {"schema_version", "documents"}


# --------------------------------------------------------------------------
# Determinism
# --------------------------------------------------------------------------


def test_generating_twice_gives_identical_corpora(tmp_path: Path) -> None:
    _generate(tmp_path / "a")
    _generate(tmp_path / "b")
    assert (tmp_path / "a" / MANIFEST_FILENAME).read_bytes() == (
        tmp_path / "b" / MANIFEST_FILENAME
    ).read_bytes()
    assert _file_hashes(tmp_path / "a") == _file_hashes(tmp_path / "b")


def test_growing_the_corpus_never_changes_existing_documents(tmp_path: Path) -> None:
    small = {entry.id: entry for entry in _generate(tmp_path / "small", size=3).documents}
    large = {entry.id: entry for entry in _generate(tmp_path / "large", size=5).documents}
    assert set(small) < set(large)
    for doc_id, entry in small.items():
        assert large[doc_id] == entry


def test_another_seed_gives_another_corpus(tmp_path: Path) -> None:
    first = generate_corpus(tmp_path / "a", seed=1, size=2, categories=["prose"]).manifest
    second = generate_corpus(tmp_path / "b", seed=2, size=2, categories=["prose"]).manifest
    assert {e.gt_sha256 for e in first.documents}.isdisjoint(e.gt_sha256 for e in second.documents)


# --------------------------------------------------------------------------
# Refusals and the output directory
# --------------------------------------------------------------------------


def test_an_unknown_category_fails_before_anything_is_written(tmp_path: Path) -> None:
    out = tmp_path / "corpus"
    with pytest.raises(ValueError, match="unknown corpus categories"):
        generate_corpus(out, seed=SEED, size=16, categories=["prose", "poetry"])
    assert not out.exists()


def test_a_corpus_of_every_category(tmp_path: Path) -> None:
    """Without a selection the corpus is spread over all eight categories, in their order."""
    out = tmp_path / "corpus"
    corpus = generate_corpus(out, seed=SEED, size=16)
    documents = corpus.manifest.documents
    assert Counter(entry.category for entry in documents) == dict.fromkeys(CATEGORY_ORDER, 2)
    assert validate_corpus(corpus.path) == []
    again = generate_corpus(tmp_path / "again", seed=SEED, size=16)
    assert again.sha256 == corpus.sha256


def test_unknown_producer_fails_before_anything_is_written(tmp_path: Path) -> None:
    out = tmp_path / "corpus"
    with pytest.raises(ValueError, match="unknown producer"):
        generate_corpus(out, seed=SEED, size=1, categories=["prose"], producer="typewriter")
    assert not out.exists()


def test_refuses_a_non_empty_directory(tmp_path: Path) -> None:
    out = tmp_path / "corpus"
    out.mkdir()
    (out / "notes.txt").write_text("mine", encoding="utf-8")
    with pytest.raises(CorpusDirectoryNotEmptyError):
        _generate(out)
    assert sorted(p.name for p in out.iterdir()) == ["notes.txt"]


def test_force_replaces_only_generated_entries(tmp_path: Path) -> None:
    out = tmp_path / "corpus"
    _generate(out, size=5)
    (out / "notes.txt").write_text("mine", encoding="utf-8")
    (out / "docs" / "stale.docx").write_bytes(b"old")
    with pytest.raises(CorpusDirectoryNotEmptyError):
        _generate(out, size=2)
    manifest = _generate(out, size=2, force=True)
    assert [entry.id for entry in manifest.documents] == ["prose-000", "prose-001"]
    assert (out / "notes.txt").read_text(encoding="utf-8") == "mine"
    assert sorted(p.name for p in (out / "docs").iterdir()) == ["prose-000.docx", "prose-001.docx"]
    assert sorted(p.name for p in out.iterdir()) == ["corpus.json", "docs", "gt", "notes.txt"]


def test_force_into_an_empty_or_missing_directory_works(tmp_path: Path) -> None:
    _generate(tmp_path / "missing", size=1, force=True)
    (tmp_path / "empty").mkdir()
    _generate(tmp_path / "empty", size=1)
    assert (tmp_path / "empty" / MANIFEST_FILENAME).is_file()


def test_out_dir_must_be_a_directory(tmp_path: Path) -> None:
    target = tmp_path / "file"
    target.write_text("x", encoding="utf-8")
    with pytest.raises(NotADirectoryError):
        _generate(target, size=1)


class _FailingProducer:
    """Renders the first document, then fails: simulates a crash midway."""

    def __init__(self, inner: Producer) -> None:
        self.inner = inner
        self.calls = 0

    @property
    def name(self) -> str:
        return "failing"

    @property
    def format(self) -> str:
        return "docx"

    def version(self) -> str:
        return "0"

    def render(self, tree: DocTree) -> bytes:
        self.calls += 1
        if self.calls > 1:
            raise RuntimeError("renderer crashed")
        return self.inner.render(tree)


def test_a_failure_midway_leaves_no_partial_corpus(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    failing = _FailingProducer(REGISTERED_PRODUCERS["python-docx"])
    monkeypatch.setitem(REGISTERED_PRODUCERS, "failing", failing)
    out = tmp_path / "corpus"
    with pytest.raises(RuntimeError, match="crashed"):
        generate_corpus(out, seed=SEED, size=3, categories=["prose"], producer="failing")
    assert failing.calls == 2
    assert list(out.iterdir()) == []
