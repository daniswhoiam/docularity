"""Question 1: the Every Eval Ever export of a metric scored per table.

Its aggregate record gives the mean over reference tables, with `num_samples` the number of
tables and `mean_over: reference tables`. Its per-sample file holds one row per attempt and
metric, so one row per document, whose score is the document's mean over its tables. A reader
who averages the rows, or counts them against `num_samples`, gets another number. The export
has no `verify` gate (ADR 0035, finding 12; question Q125, deferred to S2 with the mapping).

The engine `partial` writes the first table of each document only: one-table scores 1, and
three-tables scores 1, 0 and 0. Over the four reference tables the mean is 0.5; over the two
documents it is (1 + 1/3) / 2.

Run from the repository root:

    .venv/bin/python docs/reviews/s15-audit/q1_export_samples_per_document.py
"""

from __future__ import annotations

import json
import math
import os
import shutil
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(REPO / "src"), str(REPO / "tests")]

import docularity  # noqa: E402

assert Path(docularity.__file__).resolve().is_relative_to(REPO), docularity.__file__

from docularity.export.eee import build_export  # noqa: E402
from docularity.report.build import load_scores, report_run  # noqa: E402
from docularity.runner.context import load_run  # noqa: E402
from docularity.scoring.reference_markdown import render_reference_markdown  # noqa: E402
from docularity.scoring.run import score_run  # noqa: E402
from support.factories import make_run_env  # noqa: E402
from support.fake_runtime import FakeRuntime, doc_of, engine_of, ok_markdown  # noqa: E402
from support.pipeline import ALL_METRICS  # noqa: E402
from support.tables import document, paragraph, table  # noqa: E402

DOCS = {
    "no-table": ("prose", (paragraph("Ein Absatz ohne jede Tabelle."),)),
    "one-table": ("tables", (paragraph("Bestand"), table(["Ort", "Menge"], ["Ulm", "12"]))),
    "three-tables": (
        "tables",
        (
            paragraph("Preise"),
            table(["Ware", "Preis"], ["Brot", "3"]),
            paragraph("Lager"),
            table(["Halle", "Raum"], ["Nord", "400"]),
            paragraph("Personal"),
            table(["Name", "Rolle"], ["Ada", "Leitung"]),
        ),
    ),
}


def tree(doc_id: str):
    return document(*DOCS[doc_id][1])


def behavior(request):
    doc_id, engine = doc_of(request), engine_of(request)
    blocks = DOCS[doc_id][1]
    if engine == "partial":
        tables = [i for i, b in enumerate(blocks) if b["type"] == "table"]
        blocks = tuple(b for i, b in enumerate(blocks) if i not in tables[1:])
    return ok_markdown(render_reference_markdown(document(*blocks)))


if __name__ == "__main__":
    scratch = Path(tempfile.mkdtemp(prefix="s15-audit-q1-", dir=os.environ.get("TMPDIR")))
    try:
        env = make_run_env(
            scratch,
            docs=[(doc_id, category) for doc_id, (category, _) in DOCS.items()],
            engines=("steady", "partial"),
            metrics=ALL_METRICS,
            trees=tree,
        )
        outcome = env.execute(FakeRuntime(behavior))
        score_run(outcome.run_dir)
        report_run(outcome.run_dir)
        context = load_run(outcome.run_dir)
        export = build_export(context, load_scores(context))
        for item in export.files:
            if "partial" not in item.path:
                continue
            if item.path.endswith(".jsonl"):
                rows = [json.loads(line) for line in item.content.decode().splitlines()]
                teds = [
                    r["evaluation"]["score"] for r in rows if r["evaluation_result_id"] == "teds"
                ]
                print(
                    f"per-sample file: {len(teds)} teds rows, mean {math.fsum(teds) / len(teds)!r}"
                )
            else:
                aggregate = json.loads(item.content)
                (teds,) = [
                    r
                    for r in aggregate["evaluation_results"]
                    if r["evaluation_result_id"] == "teds"
                ]
                print(
                    f"aggregate file: teds score {teds['score_details']['score']!r}, num_samples "
                    f"{teds['score_details']['uncertainty']['num_samples']}, mean_over "
                    f"{teds['metric_config']['additional_details']['mean_over']!r}"
                )
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
