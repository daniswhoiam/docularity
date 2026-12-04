"""The oracle row: the scorers checked against the ground truth's own rendering.

Decision D3 of the S1 remainder spec: for every document of the corpus, the
reference rendering of its ground-truth tree
(:func:`docularity.scoring.reference_markdown.render_reference_markdown`) is
wrapped in a real ``result.json``, read back with the runner's own reader
(:func:`docularity.runner.execute.classify_result`, then
:func:`docularity.adapters.contract.parse_result`, exactly as an attempt's
output is read), projected and scored by the scorers of the run. The row it
gives, ``oracle``, must score at least 0.99 on every metric that applies
(expected 1.0); V6 checks it. A ceiling next to the floors the baselines give
(BetterBench asks for both; ADR 0022, addition D1).

The oracle is not an engine and runs in no container: the adapter contract
hands an adapter only the document, and ground truth never reaches a
container (V10, V12). It never enters ``attempts.jsonl`` or ``scores.jsonl``.
``docularity score`` writes its records to ``oracle.jsonl`` in the run
directory, one per document in manifest order, in the score-record schema
(question Q119, decided (a)): engine ``oracle``, config ``default``,
repetition 0. :func:`write_oracle` and :func:`read_oracle` are the only code
that writes and reads that file.

A rendering beyond a published output limit is ``unscorable`` and scores 0, as
an attempt's would; it is kept, so that the bound fails instead of the row
going missing. Anything else the scorers raise is left to the caller, which
treats it as a defect of docularity.
"""

from __future__ import annotations

import tempfile
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Final

import docularity
from docularity.adapters.contract import (
    DEFAULT_CONFIG,
    OK_STATUS,
    UNSCORABLE_STATUS,
    AdapterResult,
    ResultEngine,
    ResultOutput,
    ScoreStatus,
    parse_result,
)
from docularity.canonical import canonical_json, pretty_json, sha256_bytes, sha256_text
from docularity.corpus.tree import DocTree
from docularity.jsonl import read_records, write_records
from docularity.runner.attempts import AttemptKey
from docularity.runner.execute import classify_result
from docularity.runner.layout import RESULT_FILENAME, RunLayout
from docularity.scoring.aggregate import DocRef, EngineKey
from docularity.scoring.candidate import project_markdown
from docularity.scoring.html_dom import ProjectionError
from docularity.scoring.records import MetricScore, ScoreRecord
from docularity.scoring.reference import build_reference
from docularity.scoring.reference_markdown import render_reference_markdown
from docularity.scoring.registry import score_failure, score_output

#: The name of the row (decision D3). Not an adapter: no adapter directory or run spec names it.
ORACLE: Final = "oracle"
#: Who the oracle's ``result.json`` says wrote it.
ORACLE_ENGINE_NAME: Final = "docularity oracle"
#: The row's place in the score-record schema (question Q119).
ORACLE_ROW: Final = EngineKey(ORACLE, DEFAULT_CONFIG)


class OracleError(Exception):
    """The oracle cannot be computed, written or read as it stands."""


def oracle_keys(docs: Sequence[DocRef]) -> list[AttemptKey]:
    """The key of each oracle record, in manifest order: one per document, repetition 0."""
    return [AttemptKey(ORACLE_ROW.engine, ORACLE_ROW.config, doc.doc_id, 0) for doc in docs]


def oracle_result(tree: DocTree) -> bytes:
    """The ``result.json`` an adapter would write if it returned the tree's reference rendering."""
    result = AdapterResult(
        schema_version="1",
        status="ok",
        output=ResultOutput(format="markdown", content=render_reference_markdown(tree)),
        engine=ResultEngine(name=ORACLE_ENGINE_NAME, version=docularity.__version__),
    )
    return pretty_json(result).encode("utf-8")


def read_oracle_output(path: Path) -> str:
    """The Markdown of an oracle ``result.json``, read the way the runner reads an attempt's."""
    status, digest, note = classify_result(path)
    if status != OK_STATUS or digest is None:
        raise OracleError(
            f"the runner reads the oracle's result.json as {status!r}"
            + (f" ({note})" if note else "")
        )
    result = parse_result(path.read_bytes())
    if result.output is None or sha256_text(result.output.content) != digest:
        raise OracleError("the oracle's result.json changed while it was read")
    return result.output.content


def compute_oracle(
    run_id: str, docs: Sequence[DocRef], trees: Mapping[str, DocTree], metrics: Sequence[str]
) -> list[ScoreRecord]:
    """The oracle's score record of every document, in the order of ``docs``.

    ``trees`` gives each document's ground truth. Documents whose trees give the same
    ``result.json`` (the renderings of one tree, decision D4) are scored once.
    """
    scored: dict[str, tuple[ScoreStatus, dict[str, MetricScore]]] = {}
    records: list[ScoreRecord] = []
    with tempfile.TemporaryDirectory(prefix="docularity-oracle-") as scratch:
        path = Path(scratch) / RESULT_FILENAME
        for key, doc in zip(oracle_keys(docs), docs, strict=True):
            tree = trees[doc.doc_id]
            data = oracle_result(tree)
            digest = sha256_bytes(data)
            if digest not in scored:
                path.write_bytes(data)
                content = read_oracle_output(path)
                reference = build_reference(tree)
                try:
                    candidate = project_markdown(content)
                    scored[digest] = (OK_STATUS, score_output(metrics, reference, candidate))
                except ProjectionError:
                    scored[digest] = (UNSCORABLE_STATUS, score_failure(metrics, reference))
            status, scores = scored[digest]
            records.append(
                ScoreRecord(
                    run_id=run_id,
                    engine=key.engine,
                    config=key.config,
                    doc_id=key.doc_id,
                    repetition=key.repetition,
                    status=status,
                    metrics=scores,
                )
            )
    return records


def oracle_text(records: Sequence[ScoreRecord]) -> str:
    """The exact content of ``oracle.jsonl`` for ``records``."""
    return "".join(canonical_json(record) + "\n" for record in records)


def write_oracle(layout: RunLayout, records: Sequence[ScoreRecord]) -> None:
    """Write ``oracle.jsonl`` (question Q119: the oracle's records live in a file of their own)."""
    write_records(layout.oracle, records)


def read_oracle(layout: RunLayout) -> list[ScoreRecord]:
    """Read ``oracle.jsonl`` (question Q119). A missing file is an :class:`OracleError`.

    Raises :class:`docularity.jsonl.JsonlError` like any log that cannot be read.
    """
    if not layout.oracle.exists() and not layout.oracle.is_symlink():
        raise OracleError("the run has no oracle scores (oracle.jsonl): run `docularity score`")
    return read_records(layout.oracle, ScoreRecord)
