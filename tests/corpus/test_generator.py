"""Tests for corpus generation: layout, manifest, distribution and determinism.

They render with python-docx only, which needs no container. The LibreOffice
producer's part is tested in ``test_libreoffice.py``; a stand-in second producer
shows here how every producer renders every tree.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest

from docularity.adapters.runtime import ContainerRuntime
from docularity.canonical import pretty_json, sha256_file
from docularity.corpus.categories import CATEGORY_ORDER
from docularity.corpus.generator import (
    CorpusDirectoryNotEmptyError,
    CorpusRefusedError,
    PlannedDocument,
    build_tree,
    corpus_document_ids,
    generate_corpus,
    generated_index,
    plan_corpus,
    select_categories,
    select_producers,
    tree_id,
)
from docularity.corpus.manifest import MANIFEST_FILENAME, Manifest, ManifestEntry, load_manifest
from docularity.corpus.producers import REGISTERED_PRODUCERS, Producer, UnsupportedNodeError
from docularity.corpus.tree import DocTree
from docularity.corpus.validate import validate_corpus
from docularity.versions import GENERATOR_VERSION, POLICY_VERSION

SEED = 20260101
PY: tuple[str, ...] = ("python-docx",)


def _generate(out_dir: Path, size: int = 5, *, force: bool = False) -> Manifest:
    loaded = generate_corpus(
        out_dir, seed=SEED, size=size, categories=["prose"], producers=PY, force=force
    )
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


def test_tree_and_document_ids() -> None:
    assert [doc.tree_id for doc in plan_corpus(5, ["prose"])] == [
        "prose-000",
        "prose-001",
        "prose-002",
        "prose-003",
        "prose-004",
    ]
    planned = PlannedDocument("tables-merged", 12)
    assert planned.tree_id == "tables-merged-012"
    assert planned.doc_id("python-docx") == "tables-merged-012-python-docx"
    assert planned.doc_id("libreoffice") == "tables-merged-012-libreoffice"


def _entry(doc_id: str, category: str, producer: str) -> ManifestEntry:
    return ManifestEntry.model_validate(
        {
            "id": doc_id,
            "path": f"docs/{doc_id}.docx",
            "sha256": "0" * 64,
            "format": "docx",
            "license": "MIT",
            "category": category,
            "tags": [],
            "gt_path": f"gt/{doc_id}.json",
            "gt_sha256": "0" * 64,
            "provenance": {
                "producer": producer,
                "producer_version": "1",
                "generator_version": GENERATOR_VERSION,
                "seed": SEED,
                "policy_version": POLICY_VERSION,
            },
        }
    )


@pytest.mark.parametrize(
    ("doc_id", "category", "producer", "tree"),
    [
        ("prose-007-python-docx", "prose", "python-docx", "prose-007"),
        ("prose-007-libreoffice", "prose", "libreoffice", "prose-007"),
        ("tables-merged-012-libreoffice", "tables-merged", "libreoffice", "tables-merged-012"),
        ("prose-1000-python-docx", "prose", "python-docx", "prose-1000"),
    ],
)
def test_the_tree_of_a_document_is_found_from_its_entry(
    doc_id: str, category: str, producer: str, tree: str
) -> None:
    """Both documents of a tree lead back to it: how a bootstrap over trees groups them."""
    entry = _entry(doc_id, category, producer)
    assert tree_id(entry) == tree
    assert generated_index(entry) == int(tree.rsplit("-", 1)[1])


@pytest.mark.parametrize(
    ("doc_id", "category", "producer"),
    [
        ("prose-007", "prose", "python-docx"),
        ("prose-007-libreoffice", "prose", "python-docx"),
        ("prose-07-python-docx", "prose", "python-docx"),
        ("prose-0007-python-docx", "prose", "python-docx"),
        ("essay-007-python-docx", "prose", "python-docx"),
        ("prose-x07-python-docx", "prose", "python-docx"),
    ],
)
def test_ids_the_generator_does_not_assign_belong_to_no_tree(
    doc_id: str, category: str, producer: str
) -> None:
    assert tree_id(_entry(doc_id, category, producer)) is None


def test_select_producers() -> None:
    assert select_producers(None) == tuple(REGISTERED_PRODUCERS)
    assert select_producers(None) == ("python-docx", "libreoffice")
    assert select_producers(["libreoffice", "python-docx"]) == ("python-docx", "libreoffice")
    with pytest.raises(ValueError, match="unknown producers"):
        select_producers(["typewriter"])
    with pytest.raises(ValueError, match="more than once"):
        select_producers(["python-docx", "python-docx"])
    with pytest.raises(ValueError, match="at least one"):
        select_producers([])
    with pytest.raises(TypeError, match="single string"):
        select_producers("python-docx")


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
    loaded = generate_corpus(out, seed=SEED, size=5, categories=["prose"], producers=PY)
    ids = [f"prose-{i:03d}-python-docx" for i in range(5)]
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
    first = generate_corpus(
        tmp_path / "a", seed=1, size=2, categories=["prose"], producers=PY
    ).manifest
    second = generate_corpus(
        tmp_path / "b", seed=2, size=2, categories=["prose"], producers=PY
    ).manifest
    assert {e.gt_sha256 for e in first.documents}.isdisjoint(e.gt_sha256 for e in second.documents)


# --------------------------------------------------------------------------
# Refusals and the output directory
# --------------------------------------------------------------------------


def test_an_unknown_category_fails_before_anything_is_written(tmp_path: Path) -> None:
    out = tmp_path / "corpus"
    with pytest.raises(ValueError, match="unknown corpus categories"):
        generate_corpus(out, seed=SEED, size=16, categories=["prose", "poetry"], producers=PY)
    assert not out.exists()


def test_a_corpus_of_every_category(tmp_path: Path) -> None:
    """Without a selection the corpus is spread over all eight categories, in their order."""
    out = tmp_path / "corpus"
    corpus = generate_corpus(out, seed=SEED, size=16, producers=PY)
    documents = corpus.manifest.documents
    assert Counter(entry.category for entry in documents) == dict.fromkeys(CATEGORY_ORDER, 2)
    assert validate_corpus(corpus.path) == []
    again = generate_corpus(tmp_path / "again", seed=SEED, size=16, producers=PY)
    assert again.sha256 == corpus.sha256


@pytest.mark.parametrize(
    ("size", "categories"),
    [(16, None), (5, ["tables-simple", "prose"]), (3, ["footnotes", "mixed-long", "prose"])],
)
def test_the_ids_of_a_corpus_are_known_before_it_is_written(
    tmp_path: Path, size: int, categories: list[str] | None
) -> None:
    """What ``corpus validate`` and V10 compare a manifest with (question Q122)."""
    corpus = generate_corpus(
        tmp_path / "corpus", seed=SEED, size=size, categories=categories, producers=PY
    )
    ids = [entry.id for entry in corpus.manifest.documents]
    assert ids == list(corpus_document_ids(size, categories, PY))


def test_the_ids_of_a_corpus_of_both_producers_come_tree_by_tree() -> None:
    assert corpus_document_ids(2, ["prose", "footnotes"], None) == (
        "prose-000-python-docx",
        "prose-000-libreoffice",
        "footnotes-000-python-docx",
        "footnotes-000-libreoffice",
    )


def test_unknown_producer_fails_before_anything_is_written(tmp_path: Path) -> None:
    out = tmp_path / "corpus"
    with pytest.raises(ValueError, match="unknown producer"):
        generate_corpus(out, seed=SEED, size=1, categories=["prose"], producers=["typewriter"])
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
    ids = ["prose-000-python-docx", "prose-001-python-docx"]
    assert [entry.id for entry in manifest.documents] == ids
    assert (out / "notes.txt").read_text(encoding="utf-8") == "mine"
    assert sorted(p.name for p in (out / "docs").iterdir()) == [f"{i}.docx" for i in ids]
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


class _StandIn:
    """A second producer for tests: python-docx's document of the tree, with one entry
    renamed so that its bytes differ. ``refuse`` names trees it refuses, ``crash``
    makes it fail like a broken producer after that many documents."""

    def __init__(
        self,
        inner: Producer,
        name: str = "stand-in",
        *,
        refuse: frozenset[int] = frozenset(),
        crash: int | None = None,
        parallelism: int = 1,
    ) -> None:
        self.inner = inner
        self._name = name
        self.refuse = refuse
        self.crash = crash
        self.calls = 0
        self._parallelism = parallelism

    @property
    def name(self) -> str:
        return self._name

    @property
    def format(self) -> str:
        return "docx"

    @property
    def parallelism(self) -> int:
        return self._parallelism

    def version(self) -> str:
        return "0"

    def using(self, runtime: ContainerRuntime) -> _StandIn:
        return self

    def render(self, tree: DocTree) -> bytes:
        self.calls += 1
        if self.crash is not None and self.calls > self.crash:
            raise RuntimeError("renderer crashed")
        index = len(tree.blocks)
        if index in self.refuse:
            raise UnsupportedNodeError(f"cannot render a tree of {index} blocks")
        return self.inner.render(tree) + self._name.encode()


def test_a_failure_midway_leaves_no_partial_corpus(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    failing = _StandIn(REGISTERED_PRODUCERS["python-docx"], "failing", crash=1)
    monkeypatch.setitem(REGISTERED_PRODUCERS, "failing", failing)
    out = tmp_path / "corpus"
    with pytest.raises(RuntimeError, match="crashed"):
        generate_corpus(out, seed=SEED, size=3, categories=["prose"], producers=["failing"])
    assert failing.calls == 2
    assert list(out.iterdir()) == []


def test_every_producer_renders_every_tree_and_both_share_its_ground_truth(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Documents come tree by tree, producers in registry order; both documents of a tree
    share the ground truth, byte for byte, and lead back to the same tree."""
    second = _StandIn(REGISTERED_PRODUCERS["python-docx"], parallelism=3)
    monkeypatch.setitem(REGISTERED_PRODUCERS, "stand-in", second)
    out = tmp_path / "corpus"
    corpus = generate_corpus(
        out, seed=SEED, size=4, categories=["prose"], producers=["stand-in", "python-docx"]
    )
    documents = corpus.manifest.documents
    assert [entry.id for entry in documents] == [
        f"prose-{index:03d}-{producer}"
        for index in range(4)
        for producer in ("python-docx", "stand-in")
    ]
    for first, other in zip(documents[::2], documents[1::2], strict=True):
        assert tree_id(first) == tree_id(other) == first.id.removesuffix("-python-docx")
        assert first.gt_sha256 == other.gt_sha256
        assert (out / first.gt_path).read_bytes() == (out / other.gt_path).read_bytes()
        assert first.sha256 != other.sha256
        assert first.tags == tuple(
            sorted({*other.tags} - {"producer:stand-in"} | {"producer:python-docx"})
        )
        assert first.provenance.producer == "python-docx"
        assert other.provenance.producer == "stand-in"
    assert second.calls == 4


def test_refused_trees_are_all_listed_and_nothing_is_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Documents are never dropped silently: every refusal is named, then nothing is kept."""
    sizes = [len(build_tree(SEED, "prose", index)[0].blocks) for index in range(5)]
    refuse = frozenset(sizes[index] for index in (1, 3))
    refusing = _StandIn(REGISTERED_PRODUCERS["python-docx"], refuse=refuse, parallelism=2)
    monkeypatch.setitem(REGISTERED_PRODUCERS, "stand-in", refusing)
    out = tmp_path / "corpus"
    with pytest.raises(CorpusRefusedError) as raised:
        generate_corpus(
            out, seed=SEED, size=5, categories=["prose"], producers=["python-docx", "stand-in"]
        )
    refused = [f"prose-{index:03d}-stand-in" for index in range(5) if sizes[index] in refuse]
    assert [doc_id for doc_id, _ in raised.value.refused] == refused
    assert all("cannot render a tree of" in reason for _, reason in raised.value.refused)
    assert f"{len(refused)} document(s) refused" in str(raised.value)
    assert all(doc_id in str(raised.value) for doc_id in refused)
    assert refusing.calls == 5
    assert list(out.iterdir()) == []
