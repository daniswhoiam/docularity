"""The S15-Q22 check: where an output table without a partner goes uncounted.

The engine `adder` writes every document's reference rendering and one table more:

* `no-table`: a foreign table in a document without a table. Not counted: S15-Q22, deferred
  and stated in the report and in `docs/metrics.md`.
* `textless-table`: a foreign table in a document whose one ground-truth table holds no text.
  Not counted, by the same mechanism (a table metric applies only to a document with a table
  that holds text), although the ground truth has a table. The stated limit says "a document
  whose ground truth has no table" (S15-Q22, the report's note under the engines,
  `docs/metrics.md`): a wording point only.
* `one-table`: a foreign table next to a reference table. Counted: the control.
* `notes-table`: a table of footnote markers only, in a document with footnotes and a
  reference table. Not counted; stated in `docs/metrics.md` (S15-Q16, ADR 0022 B7), as is an
  output table without rows or text, which is no table of the output's view.

No other case was found in which an added table goes uncounted. `verify` passes the run (V10
aside, which fails on every factory corpus).

Run from the repository root: `.venv/bin/python docs/reviews/s15-audit/c1_s15_q22_scope.py`
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(REPO / "src"), str(REPO / "tests")]

import docularity  # noqa: E402

assert Path(docularity.__file__).resolve().is_relative_to(REPO), docularity.__file__

from docularity.report.build import report_run  # noqa: E402
from docularity.runner.layout import RunLayout  # noqa: E402
from docularity.scoring.reference_markdown import render_reference_markdown  # noqa: E402
from docularity.scoring.run import score_run  # noqa: E402
from support.checkouts import make_checkout  # noqa: E402
from support.factories import make_run_env  # noqa: E402
from support.fake_runtime import FakeRuntime, doc_of, engine_of, ok_markdown  # noqa: E402
from support.pipeline import ALL_METRICS, ScoredRun  # noqa: E402
from support.tables import document, paragraph, pipe_table, table  # noqa: E402

FOREIGN = pipe_table(["zzqx", "qqzx"], ["xqzz", "zxqq"])
MARKERS_ONLY = "| <sup>1</sup> | <sup>1</sup> |\n|---|---|\n"
NOTE = {"type": "footnote", "id": "n1", "blocks": [paragraph("Eine Anmerkung.")]}
DOCS = {
    "no-table": ("prose", (paragraph("Ein Absatz ohne jede Tabelle."),)),
    "textless-table": ("tables", (paragraph("Leere Tabelle folgt."), table(["", ""], ["", ""]))),
    "one-table": ("tables", (paragraph("Bestand"), table(["Ort", "Menge"], ["Ulm", "12"]))),
    "notes-table": (
        "tables",
        (
            {
                "type": "paragraph",
                "inlines": [
                    {"type": "text", "text": "Bestand"},
                    {"type": "footnote_ref", "id": "n1"},
                ],
            },
            table(["Ort", "Menge"], ["Ulm", "12"]),
        ),
    ),
}


def tree(doc_id: str):
    return document(*DOCS[doc_id][1], footnotes=[NOTE] if doc_id == "notes-table" else None)


def dump(doc_id: str) -> str:
    parts = []
    for block in DOCS[doc_id][1]:
        rows = block["rows"] if block["type"] == "table" else [{"cells": [block]}]
        parts += [
            "".join(i.get("text", "") for i in c["inlines"]) for r in rows for c in r["cells"]
        ]
    if doc_id == "notes-table":
        parts.append("Eine Anmerkung.")
    return "\n\n".join(part for part in parts if part) + "\n"


def behavior(request):
    doc_id, engine = doc_of(request), engine_of(request)
    if engine == "empty":
        return ok_markdown("")
    if engine == "raw-text":
        return ok_markdown(dump(doc_id))
    rendering = render_reference_markdown(tree(doc_id))
    if engine == "adder":
        rendering += "\n" + (MARKERS_ONLY if doc_id == "notes-table" else FOREIGN)
    return ok_markdown(rendering)


if __name__ == "__main__":
    scratch = Path(tempfile.mkdtemp(prefix="s15-audit-c1-", dir=os.environ.get("TMPDIR")))
    try:
        repo = make_checkout(scratch / "checkout")
        env = make_run_env(
            scratch / "work",
            docs=[(doc_id, category) for doc_id, (category, _) in DOCS.items()],
            engines=("steady", "adder", "empty", "raw-text"),
            metrics=ALL_METRICS,
            trees=tree,
        )
        outcome = env.execute(FakeRuntime(behavior), repo=repo)
        score_run(outcome.run_dir, repo=repo)
        report_run(outcome.run_dir)
        run = ScoredRun(env=env, layout=RunLayout(outcome.run_dir), behavior=behavior, repo=repo)
        print("adder's records, teds:")
        for line in run.layout.scores.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            if r["engine"] == "adder":
                teds = r["metrics"]["teds"]
                print(
                    f"  {r['doc_id']:15} value {teds['value']!s:5} counts {teds['counts'] or '{}'}"
                )
        report = json.loads(run.layout.report_json.read_text(encoding="utf-8"))
        (adder,) = [e for e in report["engines"] if e["adapter"] == "adder"]
        print(
            "report: adder's output tables without a partner:",
            adder["overall"]["metrics"]["teds"]["unpaired_output_tables"],
            "of the 4 it added",
        )
        failed = [r.id for r in run.verify().results if r.status != "pass"]
        print("verify: failed", failed, "(V10 fails on every factory corpus)")
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
