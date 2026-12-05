"""WP5 end to end: run, score, report and verify on a corpus whose every tree is rendered by
both producers, with the two baselines next to a faithful engine.

The report shows the oracle row (decision D3; its records in ``oracle.jsonl``, question
Q119), the breakdown by producer and intervals that resample trees (decision D4). Reporting
again gives the same bytes (V9). The LibreOffice container is pretended
(:mod:`support.fake_libreoffice`), so the test needs no Docker.
"""

from __future__ import annotations

import json
import shutil
from collections.abc import Iterator

import pytest

from docularity.corpus.generator import build_tree, tree_id
from docularity.corpus.producers import REGISTERED_PRODUCERS, LibreOfficeProducer
from docularity.report.model import Report
from docularity.scoring.bootstrap import mean_interval
from docularity.scoring.oracle import ORACLE, read_oracle
from docularity.scoring.records import read_scores
from docularity.scoring.registry import SCORERS
from docularity.verify.model import VerifyReport
from support.fake_libreoffice import FakeLibreOffice, Routing, by_python_docx
from support.fake_runtime import FakeRuntime
from support.generated_run import CATEGORIES, SEED, make_paired_run, with_baselines
from support.pipeline import ALL_METRICS, WITH_BASELINES, ScoredRun, assert_passes

SIZE = 4


@pytest.fixture(scope="module")
def run(tmp_path_factory: pytest.TempPathFactory) -> Iterator[ScoredRun]:
    root = tmp_path_factory.mktemp("wp5-end-to-end")
    yield make_paired_run(
        root / "work",
        engines=WITH_BASELINES,
        size=SIZE,
        metrics=ALL_METRICS,
        behavior=with_baselines,
    )
    shutil.rmtree(root, ignore_errors=True)


def report_of(run: ScoredRun) -> Report:
    return Report.model_validate_json(run.layout.report_json.read_bytes())


def verified(run: ScoredRun) -> VerifyReport:
    """``verify`` with the engines on their fake and the producer on the pretended LibreOffice."""
    trees = [
        build_tree(SEED, category, index)[0] for category in CATEGORIES for index in range(SIZE)
    ]
    producer = FakeLibreOffice(by_python_docx(trees))
    with pytest.MonkeyPatch.context() as patch:
        patch.setitem(REGISTERED_PRODUCERS, "libreoffice", LibreOfficeProducer(producer))
        return run.verify(runtime=Routing(FakeRuntime(run.behavior), producer))


def test_the_corpus_pairs_every_tree_with_both_producers(run: ScoredRun) -> None:
    documents = run.env.corpus.manifest.documents
    assert len(documents) == 2 * SIZE
    trees = [tree_id(entry) for entry in documents]
    assert all(trees.count(tree) == 2 for tree in trees)
    assert {entry.provenance.producer for entry in documents} == {"python-docx", "libreoffice"}


def test_verify_passes_the_checks_wp5_touches(run: ScoredRun) -> None:
    """V9's only findings are that the test harness ran from no git checkout: the report
    regenerates from receipt, attempts, scores and the oracle without a difference."""
    report = verified(run)
    assert_passes(report, "V1", "V3", "V4", "V5", "V6", "V10")
    (v9,) = (result for result in report.results if result.id == "V9")
    assert v9.findings
    assert all("records no commit for the harness" in finding for finding in v9.findings)


def test_the_report_shows_the_oracle_row_at_one(run: ScoredRun) -> None:
    """At each metric's best value, as the scorer registry gives it: 1 for a similarity, 0 for
    ``ned``, a distance (question S15-Q4)."""
    report = report_of(run)
    for check in report.oracle.checks:
        best = SCORERS[check.metric].best
        assert check.n_docs == 0 or (check.observed == best and check.within is True), check
    for record in read_oracle(run.layout):
        for name, score in record.metrics.items():
            best = SCORERS[name].best
            assert score.value in (None, best), (record.doc_id, name)
            assert all(value == best for value in score.per_table or ()), (record.doc_id, name)
    markdown = run.layout.report_md.read_text(encoding="utf-8")
    assert "| oracle (reference rendering) | text_f1 ↑ | at least 0.99 | 1.0000 | yes |" in markdown
    assert "| oracle (reference rendering) | ned ↓ | at most 0.01 | 0.0000 | yes |" in markdown
    assert "## Oracle" in markdown
    assert "| producer libreoffice | 4 |" in markdown


def test_the_oracle_is_not_an_attempt(run: ScoredRun) -> None:
    assert ORACLE not in run.layout.attempts.read_text(encoding="utf-8")
    assert all(record.engine != ORACLE for record in read_scores(run.layout.scores))
    assert len(read_oracle(run.layout)) == 2 * SIZE


def test_the_report_breaks_down_by_producer(run: ScoredRun) -> None:
    report = report_of(run)
    assert report.schema_version == "5"
    for engine in report.engines:
        assert sorted(engine.by_producer) == ["libreoffice", "python-docx"]
    markdown = run.layout.report_md.read_text(encoding="utf-8")
    assert "### libreoffice (4 documents)" in markdown
    assert 'outline numbering of format "none"' in markdown
    assert "cannot be reproduced byte for byte on amd64" in markdown


def test_the_intervals_resample_trees(run: ScoredRun) -> None:
    """Decision D4: raw-text's text_f1 interval is the bootstrap over its four trees."""
    report = report_of(run)
    raw_text = next(engine for engine in report.engines if engine.adapter == "raw-text")
    entries = run.env.corpus.manifest.documents
    scores = {
        record.doc_id: record.metrics["text_f1"].value
        for record in read_scores(run.layout.scores)
        if record.engine == "raw-text"
    }
    values = [scores[entry.id] for entry in entries]
    assert all(value is not None for value in values)
    trees = [tree_id(entry) or entry.id for entry in entries]
    shown = raw_text.overall.metrics["text_f1"]
    assert shown.interval == mean_interval([v for v in values if v is not None], trees)
    assert report.bootstrap.version == "2"
    assert "resamples of trees" in run.layout.report_md.read_text(encoding="utf-8")


def test_a_second_report_is_byte_identical(run: ScoredRun) -> None:
    before = (run.layout.report_json.read_bytes(), run.layout.report_md.read_bytes())
    run.rereport()
    assert (run.layout.report_json.read_bytes(), run.layout.report_md.read_bytes()) == before
    assert json.loads(before[0])["oracle"]["checks"]
