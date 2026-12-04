"""Scoring on several processes gives what scoring on one gives (ADR 0036).

The claim under test is narrow and strict: the number of processes changes how long
scoring takes and nothing else. Not a byte of ``scores.jsonl`` or ``oracle.jsonl``, not
which attempt an error names, and never whether an attempt has a score.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from docularity.adapters.runtime import ContainerRequest
from docularity.runner.layout import RunLayout
from docularity.scoring import pool, run
from docularity.scoring.aggregate import DocRef
from docularity.scoring.oracle import ScorerDefectError, compute_oracle
from docularity.scoring.pool import (
    Defect,
    DocumentTask,
    GivenOutput,
    Scored,
    StoredOutput,
    Unreadable,
    WorkerLostError,
    score_document,
    score_documents,
    worker_count,
)
from docularity.scoring.run import ScoreError, score_run
from support.factories import doc_tree, make_run_env
from support.fake_runtime import (
    FakeBehavior,
    FakeRuntime,
    doc_of,
    engine_of,
    error_result,
    markdown_for,
    ok_markdown,
)
from support.generated_run import make_generated_run
from support.pipeline import ALL_METRICS, TOO_DEEP_TABLES, edit_json
from support.pool_faults import die_on_the_marked_document

DOCS = 12
"""Enough documents for three worker processes (four documents each)."""


def _files(layout: RunLayout) -> dict[str, bytes]:
    return {path.name: path.read_bytes() for path in (layout.scores, layout.oracle)}


@pytest.fixture
def pools(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """The worker counts of the process pools scoring starts, in order."""
    started: list[int] = []
    real = pool.ProcessPoolExecutor

    def counting(*args: Any, **kwargs: Any) -> Any:
        started.append(kwargs["max_workers"])
        return real(*args, **kwargs)

    monkeypatch.setattr(pool, "ProcessPoolExecutor", counting)
    return started


def _every_outcome(request: ContainerRequest) -> FakeBehavior:
    """alpha is faithful. beta, by document: half the text, an output past a limit, an
    error, the faithful text."""
    doc_id = doc_of(request)
    if engine_of(request) == "alpha":
        return ok_markdown(markdown_for(doc_id))
    number = int(doc_id.rsplit("-", 1)[1])
    return (
        ok_markdown(markdown_for(doc_id)[:20]),
        ok_markdown(TOO_DEEP_TABLES),
        error_result("ConversionError", "could not read the document"),
        ok_markdown(markdown_for(doc_id)),
    )[number % 4]


def _mixed_run(tmp_path: Path) -> RunLayout:
    env = make_run_env(tmp_path, docs=DOCS, engines=("alpha", "beta"), repetitions=2)
    outcome = env.execute(FakeRuntime(_every_outcome))
    assert outcome.complete
    return RunLayout(outcome.run_dir)


# ---------------------------------------------------------------------------
# How many processes
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("jobs", "documents", "expected"),
    [
        (1, 400, 1),
        (8, 400, 8),
        (8, 0, 1),
        (8, 3, 1),  # too few documents to be worth a second process
        (8, 7, 1),
        (8, 8, 2),
        (8, 12, 3),
        (2, 400, 2),
    ],
)
def test_the_number_of_processes(jobs: int, documents: int, expected: int) -> None:
    assert worker_count(jobs, documents) == expected


@pytest.mark.parametrize("jobs", [0, -1])
def test_fewer_than_one_job_is_refused(tmp_path: Path, jobs: int) -> None:
    with pytest.raises(ValueError, match="jobs must be at least 1"):
        worker_count(jobs, 10)
    with pytest.raises(ScoreError, match="jobs must be at least 1"):
        score_run(tmp_path, jobs=jobs)


def test_a_small_run_starts_no_process(tmp_path: Path, pools: list[int]) -> None:
    env = make_run_env(tmp_path, docs=3)
    outcome = env.execute(FakeRuntime(lambda r: ok_markdown(markdown_for(doc_of(r)))))
    score_run(outcome.run_dir, jobs=8)
    assert pools == []


# ---------------------------------------------------------------------------
# Same bytes
# ---------------------------------------------------------------------------


@pytest.mark.processes
def test_several_processes_write_the_same_bytes_as_one(tmp_path: Path, pools: list[int]) -> None:
    """A generated corpus with every metric, a faithful engine and one that fails in every
    way. The worker processes each have a hash seed of their own, so equal bytes also say
    that no score depends on the order in which a set or a dictionary of strings is gone
    through."""
    scored = make_generated_run(tmp_path, size=DOCS, metrics=ALL_METRICS)
    one = _files(scored.layout)
    assert pools == []

    again = score_run(scored.run_dir, jobs=3)

    assert pools == [3, 3], "the attempts and the oracle were each scored by three processes"
    assert _files(scored.layout) == one
    assert again.n_records == 2 * DOCS


@pytest.mark.processes
def test_every_outcome_is_the_same_on_several_processes(tmp_path: Path, pools: list[int]) -> None:
    layout = _mixed_run(tmp_path)
    by_one = score_run(layout.root, jobs=1)
    one = _files(layout)

    by_three = score_run(layout.root, jobs=3)

    assert pools == [3, 3]
    assert _files(layout) == one
    assert by_three == by_one
    assert len(by_one.unscorable) == 2 * 3, "three of beta's documents, twice each"
    assert by_one.n_failed == 2 * 3


@pytest.mark.processes
def test_the_scores_do_not_depend_on_how_the_documents_are_handed_out(tmp_path: Path) -> None:
    """One document after the other, here, against all of them at once on three processes."""
    trees = [doc_tree(f"doc-{number:03d}") for number in range(DOCS)]
    tasks = [
        DocumentTask(
            tree=tree,
            metrics=("text_f1", "heading_f1"),
            sources=(
                GivenOutput(markdown_for(f"doc-{number:03d}")),
                None,
                GivenOutput(TOO_DEEP_TABLES),
                GivenOutput(markdown_for(f"doc-{number:03d}")[:15]),
            ),
        )
        for number, tree in enumerate(trees)
    ]
    assert score_documents(tasks, jobs=3) == [score_document(task) for task in tasks]


# ---------------------------------------------------------------------------
# Errors: the same one, whoever finishes first
# ---------------------------------------------------------------------------


def _damage(layout: RunLayout, engine: str, doc_id: str) -> None:
    """Change the stored output of one attempt, so that it no longer has its recorded hash."""
    for path in sorted(layout.root.rglob("result.json")):
        if engine in path.parts and doc_id in path.parts:

            def edit(result: dict[str, Any]) -> None:
                result["output"]["content"] += " and more"

            edit_json(path, edit)
            return
    raise AssertionError(f"no stored output of {engine} on {doc_id}")


@pytest.mark.parametrize("jobs", [1, pytest.param(3, marks=pytest.mark.processes)])
def test_the_first_unreadable_output_in_run_order_is_named(tmp_path: Path, jobs: int) -> None:
    """Two damaged outputs. Run order is engine by engine, so alpha's last document comes
    before beta's first, although beta's document is scored in an earlier task."""
    layout = _mixed_run(tmp_path)
    score_run(layout.root)
    before = _files(layout)
    _damage(layout, "beta", "doc-000")
    _damage(layout, "alpha", f"doc-{DOCS - 1:03d}")

    with pytest.raises(ScoreError) as refusal:
        score_run(layout.root, jobs=jobs)

    assert f"doc-{DOCS - 1:03d}" in str(refusal.value)
    assert "'alpha'" in str(refusal.value)
    assert "does not match the hash in its attempt record" in str(refusal.value)
    assert _files(layout) == before, "nothing is written when scoring stops"


def test_a_defect_of_the_scorers_names_the_attempt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    layout = _mixed_run(tmp_path)

    def broken(*_args: object) -> object:
        raise RuntimeError("the scorer is broken")

    monkeypatch.setattr(pool, "score_output", broken)
    with pytest.raises(ScoreError) as refusal:
        score_run(layout.root)
    message = str(refusal.value)
    assert "the scorers failed on the output of ('alpha', 'default', 'doc-000', 0)" in message
    assert "(RuntimeError: the scorer is broken)" in message
    assert "this is a defect in docularity, not in the engine" in message


def test_a_defect_comes_back_from_a_document_as_a_value(monkeypatch: pytest.MonkeyPatch) -> None:
    """A worker process hands a failure back as data, never as a missing answer."""

    def broken(*_args: object) -> object:
        raise ZeroDivisionError("nothing to divide")

    monkeypatch.setattr(pool, "score_output", broken)
    task = DocumentTask(
        tree=doc_tree("doc-000"),
        metrics=("text_f1",),
        sources=(GivenOutput(markdown_for("doc-000")), None),
    )
    defect, failed = score_document(task).outcomes
    assert defect == Defect(kind="ZeroDivisionError", text="nothing to divide")
    assert isinstance(failed, Scored), "the other sources of the document are still scored"
    assert failed.limit is None


def test_a_tree_without_reference_views_stops_scoring(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    layout = _mixed_run(tmp_path)

    def broken(_tree: object) -> object:
        raise RuntimeError("no views")

    monkeypatch.setattr(pool, "build_reference", broken)
    with pytest.raises(ScoreError, match="the reference views of doc-000 cannot be built"):
        score_run(layout.root)


def test_a_missing_stored_output_comes_back_as_unreadable(tmp_path: Path) -> None:
    task = DocumentTask(
        tree=doc_tree("doc-000"),
        metrics=("text_f1",),
        sources=(StoredOutput(path=tmp_path / "result.json", sha256="0" * 64, what="output X"),),
    )
    (outcome,) = score_document(task).outcomes
    assert outcome == Unreadable(message=f"output X is missing: {tmp_path / 'result.json'}")


def test_the_oracle_stops_on_a_defect_of_the_scorers(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(*_args: object) -> object:
        raise RuntimeError("the scorer is broken")

    monkeypatch.setattr(pool, "score_output", broken)
    docs = [DocRef(doc_id="doc-000", category="prose", producer="python-docx")]
    with pytest.raises(ScorerDefectError, match="RuntimeError: the scorer is broken"):
        compute_oracle("run", docs, {"doc-000": doc_tree("doc-000")}, ("text_f1",))


# ---------------------------------------------------------------------------
# A scoring process that dies
# ---------------------------------------------------------------------------


def _given(count: int, *, die_at: int | None = None) -> list[DocumentTask]:
    return [
        DocumentTask(
            tree=doc_tree(f"doc-{number:03d}"),
            metrics=("text_f1",),
            sources=(
                GivenOutput("die" if number == die_at else markdown_for(f"doc-{number:03d}")),
            ),
        )
        for number in range(count)
    ]


@pytest.mark.processes
def test_a_process_that_dies_is_an_error_and_never_a_missing_score() -> None:
    with pytest.raises(WorkerLostError, match="a scoring process stopped"):
        score_documents(_given(DOCS, die_at=5), jobs=3, score=die_on_the_marked_document)


@pytest.mark.processes
def test_the_stand_in_scores_like_the_real_thing_when_nothing_dies() -> None:
    tasks = _given(DOCS)
    assert score_documents(tasks, jobs=3, score=die_on_the_marked_document) == score_documents(
        tasks
    )


def test_a_lost_process_stops_scoring_with_nothing_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    layout = _mixed_run(tmp_path)
    score_run(layout.root)
    before = _files(layout)

    def lost(*_args: object, **_kwargs: object) -> object:
        raise WorkerLostError("a scoring process stopped before it returned its scores")

    monkeypatch.setattr(run, "score_documents", lost)
    with pytest.raises(ScoreError, match="a scoring process stopped"):
        score_run(layout.root, jobs=3)
    assert _files(layout) == before


# ---------------------------------------------------------------------------
# Where no process can be started
# ---------------------------------------------------------------------------


def test_without_worker_processes_the_documents_are_scored_here_with_a_warning(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def forbidden(*_args: object, **_kwargs: object) -> object:
        raise PermissionError(1, "Operation not permitted")

    monkeypatch.setattr(pool, "ProcessPoolExecutor", forbidden)
    tasks = _given(DOCS)
    with pytest.warns(RuntimeWarning, match="scoring in one process"):
        results = score_documents(tasks, jobs=3)
    assert results == [score_document(task) for task in tasks]
