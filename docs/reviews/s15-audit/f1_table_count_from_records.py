"""Finding 1: V4 takes each document's number of reference tables from the score records.

V4's link 3 counts a document with "as many values as its score records give it tables, the
largest number any of them gives" (`_table_counts`), not with the number its ground truth has.
Two consequences, shown on one small run with documents of zero, one and three tables:

(a) Full `verify`: a failed attempt's record may hold any number of worst values (the record
    validators accept it, since every value is the worst one). Link 2 then reports the record,
    but link 3 still recomputes every group, interval and pairwise difference over the claimed
    number of tables: V4's time grows with a number the run directory states. Principle: a
    check must not be made to hang by a forged size (the same class as the repetition count
    that V4 refuses "before recomputing").
(b) V4 without the stored outputs (`check_without_outputs`, the golden test's step 3, ADR 0033)
    with V6 and V9: every engine's record of the three-table document holds two tables, their
    values consistent, the report regenerated. A document weighs two tables instead of three in
    every engine's mean (SPEC 3.5: "every table of every document the metric applies to counts
    once"), and the oracle row, which V6 pins to the ground truth, still holds three. All
    three checks pass; only full V4's link 2 catches it.

Run from the repository root:

    .venv/bin/python docs/reviews/s15-audit/f1_table_count_from_records.py
"""

from __future__ import annotations

import math
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(REPO / "src"), str(REPO / "tests")]

import docularity  # noqa: E402

assert Path(docularity.__file__).resolve().is_relative_to(REPO), docularity.__file__

from docularity.report.build import report_run  # noqa: E402
from docularity.runner.layout import RunLayout  # noqa: E402
from docularity.scoring.reference_markdown import render_reference_markdown  # noqa: E402
from docularity.scoring.run import score_run  # noqa: E402
from docularity.verify.checks import v04_denominators  # noqa: E402
from docularity.verify.context import VerifyContext  # noqa: E402
from support.checkouts import make_checkout  # noqa: E402
from support.factories import make_run_env  # noqa: E402
from support.fake_runtime import FakeRuntime, doc_of, engine_of, ok_markdown, timeout  # noqa: E402
from support.pipeline import ALL_METRICS, ScoredRun, edit_jsonl  # noqa: E402
from support.tables import document, paragraph, table  # noqa: E402

TABLE_METRICS = ("teds", "teds_s", "grits_con", "grits_top")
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


def dump(doc_id: str) -> str:
    """raw-text: every text of the document, table cells as paragraphs."""
    parts = []
    for block in DOCS[doc_id][1]:
        rows = block["rows"] if block["type"] == "table" else [{"cells": [block]}]
        parts += ["".join(i["text"] for i in c["inlines"]) for r in rows for c in r["cells"]]
    return "\n\n".join(part for part in parts if part) + "\n"


def behavior(request):
    doc_id, engine = doc_of(request), engine_of(request)
    if engine == "shaky" and doc_id == "three-tables":
        return timeout()
    if engine == "empty":
        return ok_markdown("")
    if engine == "raw-text":
        return ok_markdown(dump(doc_id))
    return ok_markdown(render_reference_markdown(tree(doc_id)))


def make_run(root: Path) -> ScoredRun:
    repo = make_checkout(root / "checkout")
    env = make_run_env(
        root / "work",
        docs=[(doc_id, category) for doc_id, (category, _) in DOCS.items()],
        engines=("steady", "shaky", "empty", "raw-text"),
        metrics=ALL_METRICS,
        trees=tree,
    )
    outcome = env.execute(FakeRuntime(behavior), repo=repo)
    score_run(outcome.run_dir, repo=repo)
    report_run(outcome.run_dir)
    return ScoredRun(env=env, layout=RunLayout(outcome.run_dir), behavior=behavior, repo=repo)


def record(records, engine, doc_id):
    (found,) = [r for r in records if r["engine"] == engine and r["doc_id"] == doc_id]
    return found


def verdicts(run: ScoredRun, ids=("V4", "V6", "V9")) -> str:
    results = {r.id: r for r in run.verify().results}
    return ", ".join(f"{i} {results[i].status}" for i in ids)


def part_a(scratch: Path) -> None:
    print("(a) a failed attempt's record claims N reference tables of three-tables")
    baseline = None
    for n in (0, 5_000):
        run = make_run(scratch / f"a-{n}")

        def claim(records, n=n):
            for metric in TABLE_METRICS:
                record(records, "shaky", "three-tables")["metrics"][metric]["per_table"] = [0.0] * n
            return records

        if n:
            edit_jsonl(run.layout.scores, claim)
        start = time.perf_counter()
        outcome = v04_denominators.check(VerifyContext(run_dir=run.run_dir))
        took = time.perf_counter() - start
        baseline = took if baseline is None else baseline
        print(f"    N={n:>6}: V4 took {took:6.1f} s; {len(outcome.findings)} finding(s)")
        for finding in outcome.findings[:1]:
            print(f"      first: {finding[:150]}")
    per_thousand = (took - baseline) / (4 * 5)
    largest = (1024 * 1024 - 2_000) // (4 * len("0.0,"))  # one record of at most 1 MiB
    print(
        f"    about {per_thousand:.1f} s per 1,000 claimed tables per metric; one record within "
        f"the 1 MiB record limit claims {largest:,} tables on each of the four metrics, about "
        f"{per_thousand * 4 * largest / 1000 / 60:.0f} min of V4 for one forged record, and every "
        "document of the corpus can carry one"
    )


def part_b(scratch: Path) -> None:
    print("(b) every engine's record of three-tables holds two of its three tables")
    run = make_run(scratch / "b")

    def shrink(records):
        for r in records:
            if r["doc_id"] != "three-tables":
                continue
            for metric in TABLE_METRICS:
                score = r["metrics"][metric]
                score["per_table"] = score["per_table"][:2]
                score["value"] = math.fsum(score["per_table"]) / 2
                if score["counts"]:
                    score["counts"]["reference_tables"] = 2
        return records

    edit_jsonl(run.layout.scores, shrink)
    report_run(run.run_dir)
    partial = v04_denominators.check_without_outputs(VerifyContext(run_dir=run.run_dir))
    print(f"    V4 without stored outputs: {'pass' if not partial.findings else partial.findings}")
    print(f"    {verdicts(run)} (full V4, with link 2)")


if __name__ == "__main__":
    scratch = Path(tempfile.mkdtemp(prefix="s15-audit-f1-", dir=os.environ.get("TMPDIR")))
    try:
        part_a(scratch)
        part_b(scratch)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
