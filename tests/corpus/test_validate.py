"""Tests for ``validate_corpus``: every check fires on exactly its own breakage.

Each test copies a freshly generated corpus, breaks it in one way and asserts
that exactly the expected problem codes are reported. Where a breakage would
also trip the hash checks (an edited ground-truth file), the manifest hash is
updated too, so that the check under test is shown to fire on its own.
"""

from __future__ import annotations

import dataclasses
import json
import shutil
import time
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from docularity.adapters.runtime import ContainerRuntime
from docularity.canonical import pretty_json, sha256_file
from docularity.corpus import validate
from docularity.corpus.generator import generate_corpus
from docularity.corpus.manifest import MANIFEST_FILENAME, Manifest, ManifestEntry, write_manifest
from docularity.corpus.producers import (
    REGISTERED_PRODUCERS,
    Producer,
    UnsupportedNodeError,
    get_producer,
)
from docularity.corpus.tree import DocTree
from docularity.corpus.validate import CorpusProblem, validate_corpus

SEED = 31
FIRST = "prose-000-python-docx"
SECOND = "prose-001-python-docx"


@pytest.fixture(scope="module")
def pristine(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("pristine") / "corpus"
    generate_corpus(out, seed=SEED, size=2, categories=["prose"], producers=["python-docx"])
    return out


@pytest.fixture
def corpus(pristine: Path, tmp_path: Path) -> Path:
    target = tmp_path / "corpus"
    shutil.copytree(pristine, target)
    return target


def _manifest(corpus: Path) -> Manifest:
    return Manifest.model_validate_json((corpus / MANIFEST_FILENAME).read_bytes())


def _first(corpus: Path) -> ManifestEntry:
    return _manifest(corpus).documents[0]


def _replace_first(corpus: Path, **changes: Any) -> None:
    """Rewrite the manifest with the first entry changed (validated)."""
    manifest = _manifest(corpus)
    first = manifest.documents[0]
    updated = ManifestEntry.model_validate({**first.model_dump(mode="json"), **changes})
    write_manifest(
        corpus / MANIFEST_FILENAME,
        manifest.model_copy(update={"documents": (updated, *manifest.documents[1:])}),
    )


def _replace_first_provenance(corpus: Path, **changes: Any) -> None:
    provenance = {**_first(corpus).provenance.model_dump(mode="json"), **changes}
    _replace_first(corpus, provenance=provenance)


def _rewrite_ground_truth(corpus: Path, document: Any, *, update_hash: bool = True) -> None:
    entry = _first(corpus)
    path = corpus / entry.gt_path
    path.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
    if update_hash:
        _replace_first(corpus, gt_sha256=sha256_file(path))


def _ground_truth(corpus: Path) -> Any:
    return json.loads((corpus / _first(corpus).gt_path).read_text(encoding="utf-8"))


def _codes(problems: list[CorpusProblem]) -> set[str]:
    return {problem.code for problem in problems}


def _validate(
    corpus: Path, *, rerender: bool = True, regenerate: bool = False
) -> list[CorpusProblem]:
    """The problems of ``corpus``.

    Regeneration is off unless a test asks for it: nearly every breakage of a
    ground-truth file is also something the generator does not write, and each
    test here shows one check firing on its own.
    """
    return validate_corpus(corpus / MANIFEST_FILENAME, rerender=rerender, regenerate=regenerate)


# --------------------------------------------------------------------------
# A clean corpus
# --------------------------------------------------------------------------


def test_a_generated_corpus_has_no_problems(corpus: Path) -> None:
    assert validate_corpus(corpus / MANIFEST_FILENAME) == []
    assert _validate(corpus, regenerate=True) == []
    assert _validate(corpus) == []
    assert _validate(corpus, rerender=False) == []


# --------------------------------------------------------------------------
# One test per check
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "content", [b"", b"{not json", b'{"schema_version": "1", "documents": []}']
)
def test_manifest_invalid(corpus: Path, content: bytes) -> None:
    (corpus / MANIFEST_FILENAME).write_bytes(content)
    problems = _validate(corpus)
    assert _codes(problems) == {"manifest-invalid"}
    assert problems[0].doc_id is None
    assert problems[0].severity == "error"


def test_manifest_with_a_seed_written_as_a_string_is_invalid(corpus: Path) -> None:
    """Neither the published schema nor the model turns a string into a number."""
    raw = json.loads((corpus / MANIFEST_FILENAME).read_text(encoding="utf-8"))
    raw["documents"][0]["provenance"]["seed"] = str(SEED)
    (corpus / MANIFEST_FILENAME).write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(ValidationError):
        Manifest.model_validate(raw)
    problems = _validate(corpus)
    assert _codes(problems) == {"manifest-invalid"}
    assert "JSON Schema" in problems[0].message


def test_manifest_model_invalid(corpus: Path) -> None:
    """Duplicate ids pass the schema but not the manifest model."""
    raw = json.loads((corpus / MANIFEST_FILENAME).read_text(encoding="utf-8"))
    raw["documents"][1]["id"] = raw["documents"][0]["id"]
    (corpus / MANIFEST_FILENAME).write_text(json.dumps(raw), encoding="utf-8")
    problems = _validate(corpus)
    assert _codes(problems) == {"manifest-invalid"}
    assert "duplicate" in problems[0].message


def test_manifest_missing(corpus: Path) -> None:
    (corpus / MANIFEST_FILENAME).unlink()
    assert _codes(_validate(corpus)) == {"manifest-invalid"}


def test_doc_missing(corpus: Path) -> None:
    (corpus / _first(corpus).path).unlink()
    problems = _validate(corpus)
    assert _codes(problems) == {"doc-missing"}
    assert problems[0].doc_id == FIRST


def test_doc_hash_mismatch(corpus: Path) -> None:
    path = corpus / _first(corpus).path
    path.write_bytes(path.read_bytes() + b"\x00")
    assert _codes(_validate(corpus)) == {"doc-hash-mismatch"}


def test_gt_missing(corpus: Path) -> None:
    (corpus / _first(corpus).gt_path).unlink()
    assert _codes(_validate(corpus)) == {"gt-missing"}


def test_gt_hash_mismatch(corpus: Path) -> None:
    """Same tree, different bytes: only the hash check can notice."""
    _rewrite_ground_truth(corpus, _ground_truth(corpus), update_hash=False)
    assert _codes(_validate(corpus)) == {"gt-hash-mismatch"}


def test_gt_with_a_boolean_written_as_a_string_is_invalid(corpus: Path) -> None:
    """Neither the published schema nor the model turns the string "false" into a bool."""
    tree = _ground_truth(corpus)
    tree["render"]["title_style"] = "false" if not tree["render"]["title_style"] else "true"
    _rewrite_ground_truth(corpus, tree)
    assert _codes(_validate(corpus)) == {"gt-schema-invalid", "gt-invalid"}


def test_gt_schema_invalid_and_model_invalid(corpus: Path) -> None:
    tree = _ground_truth(corpus)
    tree["blocks"][0]["unexpected"] = True
    _rewrite_ground_truth(corpus, tree)
    assert _codes(_validate(corpus)) == {"gt-schema-invalid", "gt-invalid"}


def test_gt_not_json(corpus: Path) -> None:
    path = corpus / _first(corpus).gt_path
    path.write_bytes(b"\xff\xfe not json")
    _replace_first(corpus, gt_sha256=sha256_file(path))
    assert _codes(_validate(corpus)) == {"gt-schema-invalid"}


def test_gt_invalid_semantics_only(corpus: Path) -> None:
    """A dangling footnote reference passes the schema but not the tree model."""
    tree = _ground_truth(corpus)
    paragraph = next(block for block in tree["blocks"] if block["type"] == "paragraph")
    paragraph["inlines"].append({"type": "footnote_ref", "id": "nowhere"})
    _rewrite_ground_truth(corpus, tree)
    assert _codes(_validate(corpus)) == {"gt-invalid"}


def test_producer_not_registered(corpus: Path) -> None:
    _replace_first_provenance(corpus, producer="hand-typed")
    problems = _validate(corpus)
    assert _codes(problems) == {"producer-not-registered"}
    assert "hand-typed" in problems[0].message


def test_policy_version_mismatch(corpus: Path) -> None:
    _replace_first_provenance(corpus, policy_version="0.0")
    assert _codes(_validate(corpus)) == {"policy-version-mismatch"}


def test_format_mismatch_in_the_manifest(corpus: Path) -> None:
    _replace_first(corpus, format="odt")
    problems = _validate(corpus)
    assert _codes(problems) == {"format-mismatch"}
    assert "python-docx" in problems[0].message


def test_format_mismatch_in_the_extension(corpus: Path) -> None:
    entry = _first(corpus)
    renamed = entry.path.removesuffix(".docx") + ".doc"
    (corpus / entry.path).rename(corpus / renamed)
    _replace_first(corpus, path=renamed)
    problems = _validate(corpus)
    assert _codes(problems) == {"format-mismatch"}
    assert "extension" in problems[0].message


def test_rerender_mismatch(corpus: Path) -> None:
    """The ground truth no longer describes the document: rendering proves it."""
    tree = _ground_truth(corpus)
    paragraph = next(block for block in tree["blocks"] if block["type"] == "paragraph")
    paragraph["inlines"].append({"type": "text", "text": " Ein Satz, der im Dokument fehlt."})
    _rewrite_ground_truth(corpus, tree)
    problems = _validate(corpus)
    assert _codes(problems) == {"rerender-mismatch"}
    assert problems[0].severity == "error"
    assert _validate(corpus, rerender=False) == []


class _RefusingProducer:
    """The registered producer, except that it cannot render anything."""

    def __init__(self, registered: Producer) -> None:
        self._registered = registered

    @property
    def name(self) -> str:
        return self._registered.name

    @property
    def format(self) -> str:
        return self._registered.format

    @property
    def parallelism(self) -> int:
        return 1

    def version(self) -> str:
        return self._registered.version()

    def using(self, runtime: ContainerRuntime) -> _RefusingProducer:
        return self

    def render(self, tree: DocTree) -> bytes:
        raise UnsupportedNodeError("this producer does not write paragraphs")


def test_rerender_mismatch_when_the_producer_cannot_render_the_tree(
    corpus: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A producer that cannot write a tree cannot be where the document came from."""
    registered = get_producer(_first(corpus).provenance.producer)
    monkeypatch.setitem(REGISTERED_PRODUCERS, registered.name, _RefusingProducer(registered))
    problems = _validate(corpus)
    assert _codes(problems) == {"rerender-mismatch"}
    assert {problem.doc_id for problem in problems} == {FIRST, SECOND}
    assert "cannot render" in problems[0].message
    assert "does not write paragraphs" in problems[0].message


def test_ground_truth_that_xml_cannot_carry_is_invalid(corpus: Path) -> None:
    """XML cannot carry U+FFFE, so a tree containing it is not valid ground truth.

    Validation must report the document, not crash on it.
    """
    tree = _ground_truth(corpus)
    paragraph = next(block for block in tree["blocks"] if block["type"] == "paragraph")
    href = "https://example.org/" + chr(0xFFFE)
    link = {"type": "link", "href": href, "inlines": [{"type": "text", "text": "x"}]}
    paragraph["inlines"].append(link)
    _rewrite_ground_truth(corpus, tree)
    problems = _validate(corpus)
    assert _codes(problems) == {"gt-invalid"}
    assert "href" in problems[0].message


def _nested_emphasis(depth: int) -> dict[str, Any]:
    inline: dict[str, Any] = {"type": "text", "text": "tief"}
    for _ in range(depth):
        inline = {"type": "emphasis", "inlines": [inline]}
    return inline


def test_ground_truth_too_deep_to_check_is_reported_and_validation_goes_on(corpus: Path) -> None:
    """Deep nesting exhausts the schema validator's recursion; that must not abort the run."""
    tree = _ground_truth(corpus)
    paragraph = next(block for block in tree["blocks"] if block["type"] == "paragraph")
    paragraph["inlines"].append(_nested_emphasis(200))
    _rewrite_ground_truth(corpus, tree)
    second = _manifest(corpus).documents[1]
    (corpus / second.path).unlink()
    problems = _validate(corpus)
    assert [(p.doc_id, p.code) for p in problems] == [
        (FIRST, "gt-schema-invalid"),
        (SECOND, "doc-missing"),
    ]
    assert "nested too deeply" in problems[0].message


def test_manifest_too_deep_to_parse(corpus: Path) -> None:
    depth = 200_000
    (corpus / MANIFEST_FILENAME).write_text("[" * depth + "]" * depth, encoding="utf-8")
    assert _codes(_validate(corpus)) == {"manifest-invalid"}


def test_rerender_skipped_for_another_producer_version(corpus: Path) -> None:
    _replace_first_provenance(corpus, producer_version="0.0.1")
    problems = _validate(corpus)
    assert _codes(problems) == {"rerender-skipped"}
    assert problems[0].severity == "warning"
    assert _validate(corpus, rerender=False) == []


# --------------------------------------------------------------------------
# Files that are there but cannot be what the manifest pins
# --------------------------------------------------------------------------

#: Eight tebibytes: under the 16 TiB at which ext4 refuses a file. As a sparse file it takes no
#: space and would take hours to read.
HUGE = 1 << 43


def _make_huge(path: Path) -> None:
    path.unlink()
    with path.open("wb") as handle:
        handle.truncate(HUGE)


@pytest.mark.parametrize(("kind", "field"), [("doc", "path"), ("gt", "gt_path")])
def test_a_huge_file_in_place_of_a_corpus_file_is_refused_unread(
    corpus: Path, kind: str, field: str
) -> None:
    _make_huge(corpus / getattr(_first(corpus), field))
    started = time.process_time()
    problems = _validate(corpus, regenerate=True)
    assert time.process_time() - started < 10.0
    assert _codes(problems) == {f"{kind}-unreadable"}
    assert "is larger than" in problems[0].message


@pytest.mark.parametrize(("kind", "field"), [("doc", "path"), ("gt", "gt_path")])
def test_a_directory_in_place_of_a_corpus_file_is_unreadable_not_missing(
    corpus: Path, kind: str, field: str
) -> None:
    path = corpus / getattr(_first(corpus), field)
    path.unlink()
    path.mkdir()
    problems = _validate(corpus)
    assert _codes(problems) == {f"{kind}-unreadable"}
    assert "is not a regular file" in problems[0].message
    assert str(corpus) not in problems[0].message


def test_a_huge_file_in_place_of_the_manifest_is_refused_unread(corpus: Path) -> None:
    _make_huge(corpus / MANIFEST_FILENAME)
    started = time.process_time()
    problems = _validate(corpus)
    assert time.process_time() - started < 10.0
    assert _codes(problems) == {"manifest-invalid"}
    assert "is larger than" in problems[0].message


# --------------------------------------------------------------------------
# Content that makes parsers, producers and builders fail
# --------------------------------------------------------------------------


def test_a_number_too_long_to_read_in_ground_truth_is_reported(corpus: Path) -> None:
    """The JSON parser refuses to convert it, with an error that is not a syntax error."""
    entry = _first(corpus)
    text = (corpus / entry.gt_path).read_text(encoding="utf-8")
    assert text.count('"level": 1') >= 1
    (corpus / entry.gt_path).write_text(
        text.replace('"level": 1', '"level": ' + "1" * 5000, 1), encoding="utf-8"
    )
    _replace_first(corpus, gt_sha256=sha256_file(corpus / entry.gt_path))
    problems = _validate(corpus)
    assert _codes(problems) == {"gt-schema-invalid"}
    assert "a number that cannot be read" in problems[0].message
    # Regenerating does not trip over it either: it compares bytes.
    assert _codes(_validate(corpus, regenerate=True)) == {
        "gt-schema-invalid",
        "regenerate-mismatch",
    }


def test_a_number_too_long_to_read_in_the_manifest_is_reported(corpus: Path) -> None:
    path = corpus / MANIFEST_FILENAME
    text = path.read_text(encoding="utf-8")
    assert text.count(f'"seed": {SEED}') >= 1
    path.write_text(text.replace(f'"seed": {SEED}', '"seed": ' + "7" * 5000, 1), encoding="utf-8")
    problems = _validate(corpus)
    assert _codes(problems) == {"manifest-invalid"}
    assert "a number that cannot be read" in problems[0].message


class _CrashingProducer(_RefusingProducer):
    def render(self, tree: DocTree) -> bytes:
        raise RuntimeError("SENTINEL: " + str(tree)[:40])


def test_a_producer_that_fails_on_a_tree_is_reported_without_what_it_said(
    corpus: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    registered = get_producer(_first(corpus).provenance.producer)
    monkeypatch.setitem(REGISTERED_PRODUCERS, registered.name, _CrashingProducer(registered))
    problems = _validate(corpus)
    assert _codes(problems) == {"rerender-mismatch"}
    assert "fails on the ground truth (RuntimeError)" in problems[0].message
    assert "SENTINEL" not in problems[0].message


def test_a_builder_that_fails_is_a_regenerate_mismatch(
    corpus: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def failing(seed: int, category: str, index: int) -> None:
        raise RuntimeError("SENTINEL")

    monkeypatch.setattr(validate, "build_tree", failing)
    problems = _validate(corpus, regenerate=True)
    assert _codes(problems) == {"regenerate-mismatch"}
    assert "cannot build this document (RuntimeError)" in problems[0].message
    assert "SENTINEL" not in problems[0].message


def test_ground_truth_far_larger_than_any_generated_tree_is_not_rendered(
    corpus: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Rendering costs far more than reading; whoever rewrites a manifest picks the size."""
    registered = get_producer(_first(corpus).provenance.producer)
    monkeypatch.setitem(REGISTERED_PRODUCERS, registered.name, _CrashingProducer(registered))
    monkeypatch.setattr(validate, "MAX_RENDERED_GT_BYTES", 100)
    problems = _validate(corpus)
    assert _codes(problems) == {"rerender-mismatch"}
    assert all("was not rendered" in problem.message for problem in problems)


# --------------------------------------------------------------------------
# The ground truth comes from the generator
# --------------------------------------------------------------------------


def _forge_consistently(corpus: Path) -> None:
    """Change the first tree, render the document from it again and pin both anew.

    Hashes, schema and re-rendering all agree afterwards. Only the generator
    knows that it never wrote this tree.
    """
    tree = _ground_truth(corpus)
    paragraph = next(block for block in tree["blocks"] if block["type"] == "paragraph")
    paragraph["inlines"].append({"type": "text", "text": " A sentence nobody generated."})
    entry = _first(corpus)
    validated = DocTree.model_validate(tree)
    (corpus / entry.gt_path).write_text(pretty_json(validated), encoding="utf-8")
    (corpus / entry.path).write_bytes(get_producer(entry.provenance.producer).render(validated))
    _replace_first(
        corpus,
        sha256=sha256_file(corpus / entry.path),
        gt_sha256=sha256_file(corpus / entry.gt_path),
    )


def test_a_consistent_forgery_is_caught_only_by_regenerating(corpus: Path) -> None:
    _forge_consistently(corpus)
    assert _validate(corpus) == []
    problems = _validate(corpus, regenerate=True)
    assert [(problem.doc_id, problem.code, problem.severity) for problem in problems] == [
        (FIRST, "regenerate-mismatch", "error")
    ]
    assert "did not come from the generator" in problems[0].message


def test_another_seed_than_the_one_recorded_is_a_regenerate_mismatch(corpus: Path) -> None:
    """And the entries then name two seeds, which no corpus of the generator does (Q122)."""
    _replace_first_provenance(corpus, seed=SEED + 1)
    assert _validate(corpus) == []
    assert _codes(_validate(corpus, regenerate=True)) == {"regenerate-mismatch", "corpus-seeds"}


def test_tags_the_generator_does_not_derive_are_a_regenerate_mismatch(corpus: Path) -> None:
    _replace_first(corpus, tags=[*_first(corpus).tags, "feature:tables"])
    assert _validate(corpus) == []
    problems = _validate(corpus, regenerate=True)
    assert _codes(problems) == {"regenerate-mismatch"}
    assert "tags" in problems[0].message


@pytest.mark.parametrize(
    "new_id",
    [
        "prose-777-python-docx",
        "prose-0-python-docx",
        "prose-0000-python-docx",
        "prose-python-docx",
        "essay-000-python-docx",
        "prose-000",
        "prose-000-libreoffice",
    ],
)
def test_an_id_the_generator_does_not_assign_is_a_regenerate_mismatch(
    corpus: Path, new_id: str
) -> None:
    """Index 777 gives another tree; the other ids are not of the generator's form at all,
    and an id must name the producer its provenance names. Either way the trees are then
    not those the generator plans for the corpus (Q122)."""
    _replace_first(corpus, id=new_id)
    assert _validate(corpus) == []
    assert _codes(_validate(corpus, regenerate=True)) == {"regenerate-mismatch", "corpus-trees"}


@pytest.mark.parametrize("category", ["poetry", "mixed-long-b"])
def test_a_category_the_generator_does_not_know_is_a_regenerate_mismatch(
    corpus: Path, category: str
) -> None:
    _replace_first(corpus, id=f"{category}-000-python-docx", category=category)
    assert _validate(corpus) == []
    problems = _validate(corpus, regenerate=True)
    assert _codes(problems) == {"regenerate-mismatch", "corpus-trees"}
    assert "cannot build" in problems[0].message
    assert f"no document the generator writes: {category}-000-python-docx" in problems[-1].message


def test_regenerate_skipped_for_another_generator_version(corpus: Path) -> None:
    _replace_first_provenance(corpus, generator_version="0.0.1")
    problems = _validate(corpus, regenerate=True)
    assert [(problem.code, problem.severity) for problem in problems] == [
        ("regenerate-skipped", "warning")
    ]
    assert _validate(corpus) == []


def test_ground_truth_that_cannot_be_read_is_not_regenerated(corpus: Path) -> None:
    (corpus / _first(corpus).gt_path).unlink()
    assert _codes(_validate(corpus, regenerate=True)) == {"gt-missing"}


# --------------------------------------------------------------------------
# The corpus as a whole (question Q122, decided (a))
# --------------------------------------------------------------------------


def _rewrite_documents(corpus: Path, documents: list[ManifestEntry]) -> None:
    manifest = _manifest(corpus)
    write_manifest(
        corpus / MANIFEST_FILENAME, manifest.model_copy(update={"documents": tuple(documents)})
    )


def _corpus_problems(corpus: Path) -> list[tuple[str | None, str]]:
    return [
        (problem.doc_id, problem.code)
        for problem in _validate(corpus, regenerate=True)
        if problem.code.startswith("corpus-")
    ]


def test_entries_in_another_order_are_not_the_generators_corpus(corpus: Path) -> None:
    first, second = _manifest(corpus).documents
    _rewrite_documents(corpus, [second, first])
    problems = _validate(corpus, regenerate=True)
    assert [(problem.doc_id, problem.code) for problem in problems] == [(None, "corpus-order")]
    assert f"entry 1 is {SECOND}, where the generator writes {FIRST}" in problems[0].message
    assert _validate(corpus) == []


def test_a_tree_of_another_seed_is_not_the_generators_corpus(corpus: Path, tmp_path: Path) -> None:
    """The second tree is taken whole from another seed's corpus: every entry is genuine."""
    other = tmp_path / "other"
    generate_corpus(other, seed=SEED + 1, size=2, categories=["prose"], producers=["python-docx"])
    taken = Manifest.model_validate_json((other / MANIFEST_FILENAME).read_bytes()).documents[1]
    for relative in (taken.path, taken.gt_path):
        shutil.copyfile(other / relative, corpus / relative)
    _rewrite_documents(corpus, [_first(corpus), taken])
    problems = _validate(corpus, regenerate=True)
    assert [(problem.doc_id, problem.code) for problem in problems] == [(None, "corpus-seeds")]
    assert problems[0].message == (
        f"the entries name 2 seeds, and the generator writes a corpus from one: seed {SEED} "
        f"(1 entry: {FIRST}), seed {SEED + 1} (1 entry: {SECOND})"
    )


def test_a_tree_left_out_is_not_the_generators_corpus(corpus: Path) -> None:
    """One tree is left: for one prose tree the generator writes prose-000."""
    _rewrite_documents(corpus, [_manifest(corpus).documents[1]])
    problems = _validate(corpus, regenerate=True)
    assert [(problem.doc_id, problem.code) for problem in problems] == [(None, "corpus-trees")]
    assert problems[0].message == (
        "for 1 tree(s) of prose the generator writes prose-000; missing: prose-000; "
        "extra: prose-001"
    )


def test_a_seed_too_long_to_show_is_named_by_its_size() -> None:
    entry = ManifestEntry.model_validate(
        {
            "id": FIRST,
            "path": "docs/a.docx",
            "sha256": "0" * 64,
            "format": "docx",
            "license": "MIT",
            "category": "prose",
            "tags": [],
            "gt_path": "gt/a.json",
            "gt_sha256": "0" * 64,
            "provenance": {
                "producer": "python-docx",
                "producer_version": "1",
                "generator_version": validate.GENERATOR_VERSION,
                "seed": 10**400,
                "policy_version": "1",
            },
        }
    )
    second = entry.model_copy(update={"id": SECOND, "path": "docs/b.docx", "gt_path": "gt/b.json"})
    problems = validate.generated_corpus_problems(
        Manifest(
            schema_version="1",
            documents=(
                entry,
                second.model_copy(
                    update={"provenance": entry.provenance.model_copy(update={"seed": 1})}
                ),
            ),
        )
    )
    assert [problem.code for problem in problems] == ["corpus-seeds"]
    assert "seed of 1329 bits (1 entry" in problems[0].message
    assert len(problems[0].message) < 300


def test_a_corpus_of_another_generator_version_is_not_judged_as_a_whole(corpus: Path) -> None:
    first, second = _manifest(corpus).documents
    _rewrite_documents(corpus, [second, first])
    _replace_first_provenance(corpus, generator_version="0.0.1")
    assert _corpus_problems(corpus) == []


# --------------------------------------------------------------------------
# Collection behaviour
# --------------------------------------------------------------------------


def test_all_problems_are_collected(corpus: Path) -> None:
    manifest = _manifest(corpus)
    first, second = manifest.documents
    (corpus / first.path).unlink()
    (corpus / second.gt_path).unlink()
    _replace_first_provenance(corpus, policy_version="9.9")
    problems = _validate(corpus)
    assert [(p.doc_id, p.code) for p in problems] == [
        (FIRST, "doc-missing"),
        (FIRST, "policy-version-mismatch"),
        (SECOND, "gt-missing"),
    ]


def test_problem_is_immutable() -> None:
    problem = CorpusProblem(FIRST, "doc-missing", "error", "gone")
    with pytest.raises(dataclasses.FrozenInstanceError):
        problem.code = "other"  # pyright: ignore[reportAttributeAccessIssue]


def test_messages_name_relative_paths_only(corpus: Path) -> None:
    (corpus / _first(corpus).path).unlink()
    (corpus / _first(corpus).gt_path).write_text(pretty_json({"x": 1}), encoding="utf-8")
    for problem in _validate(corpus):
        assert str(corpus) not in problem.message
