"""What the focused S1.5 audit tried that `verify` caught, and the healthy runs it passed.

One line per case: what was done, and what `verify` (V4, V6 and V9, or all checks for the
healthy runs) said. V10 fails on every factory corpus (its producer is not registered) and is
left out of every verdict here. Every run has documents of zero, one and three tables, the
eleven metrics, `steady` (the reference rendering), `shaky` (times out on three-tables, leaves
the table out of one-table) and both baselines.

Run from the repository root: `.venv/bin/python docs/reviews/s15-audit/tried.py` (about three
minutes; worker processes are not needed).
"""

from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(REPO / "src"), str(REPO / "tests")]

import docularity  # noqa: E402

assert Path(docularity.__file__).resolve().is_relative_to(REPO), docularity.__file__

from docularity.canonical import pretty_json  # noqa: E402
from docularity.report import build as report_build  # noqa: E402
from docularity.report.build import load_scores, report_run  # noqa: E402
from docularity.report.markdown import render_markdown  # noqa: E402
from docularity.report.model import Report  # noqa: E402
from docularity.runner.context import load_run  # noqa: E402
from docularity.runner.layout import RunLayout  # noqa: E402
from docularity.scoring import aggregate as aggregate_module  # noqa: E402
from docularity.scoring.reference_markdown import render_reference_markdown  # noqa: E402
from docularity.scoring.run import score_run  # noqa: E402
from support.checkouts import make_checkout  # noqa: E402
from support.factories import make_run_env, write_adapter  # noqa: E402
from support.fake_runtime import FakeRuntime, doc_of, engine_of, ok_markdown, timeout  # noqa: E402
from support.pipeline import ALL_METRICS, TOO_DEEP_TABLES, ScoredRun, edit_json, edit_jsonl  # noqa: E402
from support.tables import document, paragraph, pipe_table, table  # noqa: E402

TABLE_METRICS = ("teds", "teds_s", "grits_con", "grits_top")
DOCS: dict[str, tuple[str, tuple[dict[str, Any], ...]]] = {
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
ENGINES = ("steady", "shaky", "empty", "raw-text")
SCRATCH = Path(tempfile.mkdtemp(prefix="s15-audit-tried-", dir=os.environ.get("TMPDIR"))).resolve()


def dump(blocks) -> str:
    parts = []
    for block in blocks:
        rows = block["rows"] if block["type"] == "table" else [{"cells": [block]}]
        parts += [
            "".join(i.get("text", "") for i in c["inlines"]) for r in rows for c in r["cells"]
        ]
    return "\n\n".join(part for part in parts if part) + "\n"


def standard(docs, overrides: dict[str, Callable[[str, Any], Any]] | None = None):
    overrides = overrides or {}

    def behavior(request):
        doc_id, engine = doc_of(request), engine_of(request)
        blocks = docs[doc_id][1]
        if engine in overrides:
            return overrides[engine](doc_id, request)
        if engine == "empty":
            return ok_markdown("")
        if engine == "raw-text":
            return ok_markdown(dump(blocks))
        if engine == "shaky" and doc_id == "three-tables":
            return timeout()
        if engine == "shaky" and doc_id == "one-table":
            blocks = tuple(b for b in blocks if b["type"] != "table")
        return ok_markdown(render_reference_markdown(document(*blocks)))

    return behavior


def make(
    name,
    behavior=None,
    *,
    docs=DOCS,
    engines=ENGINES,
    metrics=ALL_METRICS,
    repetitions=1,
    nondeterministic=(),
):
    root = SCRATCH / name
    repo = make_checkout(root / "checkout")
    env = make_run_env(
        root / "work",
        docs=[(doc_id, category) for doc_id, (category, _) in docs.items()],
        engines=engines,
        metrics=metrics,
        repetitions=repetitions,
        trees=lambda doc_id: document(*docs[doc_id][1]),
    )
    for adapter in nondeterministic:
        write_adapter(env.adapters_dir, adapter, nondeterministic=True)
    behavior = behavior or standard(docs)
    outcome = env.execute(FakeRuntime(behavior), repo=repo)
    score_run(outcome.run_dir, repo=repo)
    report_run(outcome.run_dir)
    return ScoredRun(env=env, layout=RunLayout(outcome.run_dir), behavior=behavior, repo=repo)


def verdict(run, ids=("V4", "V6", "V9"), **overrides) -> str:
    results = {r.id: r for r in run.verify(**overrides).results}
    if ids == "all":
        failed = [i for i, r in results.items() if r.status != "pass" and i != "V10"]
        return (
            "passes"
            if not failed
            else f"FAILS {failed}: "
            + " | ".join(f[:160] for i in failed for f in results[i].findings)
        )
    parts = []
    for i in ids:
        r = results[i]
        parts.append(f"{i} {r.status}" + (f" ({r.findings[0][:110]})" if r.findings else ""))
    return "; ".join(parts)


def record(records, engine, doc_id):
    (found,) = [r for r in records if r["engine"] == engine and r["doc_id"] == doc_id]
    return found


def scores(run, edit):
    edit_jsonl(run.layout.scores, edit)


def rereport(run) -> str:
    try:
        report_run(run.run_dir)
        return ""
    except Exception as exc:  # the report step refuses the edited records
        return f"[report step refused: {str(exc)[-70:]}] "


def canonical_report_edit(run, edit) -> None:
    edit_json(run.layout.report_json, edit)
    report = Report.model_validate_json(run.layout.report_json.read_bytes())
    run.layout.report_json.write_text(pretty_json(report), encoding="utf-8")


def forged_report(run, honest) -> None:
    """report.json and report.md built with the aggregation's shape check skipped and the
    pairwise table taken from the honest records: a forger's own build."""
    shapes, pairwise = aggregate_module._shapes, report_build.pairwise_differences

    def any_shape(metrics, records):
        return {
            (r.doc_id, m): None
            if not r.metrics[m].applicable
            else (0 if r.metrics[m].per_table is None else len(r.metrics[m].per_table))
            for r in records
            for m in metrics
        }

    aggregate_module._shapes = any_shape
    report_build.pairwise_differences = lambda d, e, r, m, s: pairwise(d, e, r, m, honest)
    try:
        context = load_run(run.run_dir)
        report = report_build.build_report(context, load_scores(context))
    finally:
        aggregate_module._shapes, report_build.pairwise_differences = shapes, pairwise
    run.layout.report_json.write_text(pretty_json(report), encoding="utf-8")
    run.layout.report_md.write_text(render_markdown(report), encoding="utf-8")


def shrink(score, n):
    score["per_table"] = score["per_table"][:n]
    score["value"] = math.fsum(score["per_table"]) / n
    if score["counts"]:
        score["counts"]["reference_tables"] = n


# --- attacks ---------------------------------------------------------------------------------


def failed_given_best_distance():
    run = make("a1")
    scores(
        run,
        lambda rs: [record(rs, "shaky", "three-tables")["metrics"]["ned"].update(value=0.0), rs][1],
    )
    return rereport(run) + verdict(run)


def failed_with_fewer_tables():
    run = make("a2")

    def edit(rs):
        for m in TABLE_METRICS:
            record(rs, "shaky", "three-tables")["metrics"][m]["per_table"] = [0.0, 0.0]
        return rs

    scores(run, edit)
    return rereport(run) + verdict(run)


def per_table_not_averaging_to_value():
    run = make("a3")
    scores(
        run,
        lambda rs: [
            record(rs, "steady", "three-tables")["metrics"]["teds"].update(
                per_table=[1.0, 1.0, 0.4]
            ),
            rs,
        ][1],
    )
    return rereport(run) + verdict(run)


def per_table_dropped_value_kept():
    run = make("a4")
    scores(
        run,
        lambda rs: [
            record(rs, "shaky", "one-table")["metrics"]["teds"].update(per_table=None, value=1.0),
            rs,
        ][1],
    )
    return rereport(run) + verdict(run)


def counts_edited_on_a_success():
    run = make("a5")

    def edit(rs):
        record(rs, "steady", "three-tables")["metrics"]["grits_con"]["counts"].update(
            reference_tables=1, unpaired_output_tables=7
        )
        return rs

    scores(run, edit)
    return rereport(run) + verdict(run)


def counts_given_to_a_failure():
    run = make("a6")
    scores(
        run,
        lambda rs: [
            record(rs, "shaky", "three-tables")["metrics"]["teds"].update(
                counts={"reference_tables": 3, "unpaired_output_tables": 0}
            ),
            rs,
        ][1],
    )
    return rereport(run) + verdict(run)


def one_engine_fewer_tables_report_forged():
    run = make("a7")
    honest = load_scores(load_run(run.run_dir))
    scores(
        run,
        lambda rs: [shrink(record(rs, "raw-text", "three-tables")["metrics"]["teds"], 2), rs][1],
    )
    forged_report(run, honest)
    return verdict(run)


def one_engine_extra_table_report_forged():
    run = make("a8")
    honest = load_scores(load_run(run.run_dir))

    def edit(rs):
        score = record(rs, "shaky", "one-table")["metrics"]["teds"]
        score["per_table"] = [*score["per_table"], 1.0]
        score["value"] = math.fsum(score["per_table"]) / 2
        score["counts"]["reference_tables"] = 2
        return rs

    scores(run, edit)
    forged_report(run, honest)
    return verdict(run)


def every_engine_drops_the_hardest_table():
    run = make("a9")

    def edit(rs):
        for r in rs:
            if r["doc_id"] == "three-tables":
                for m in TABLE_METRICS:
                    shrink(r["metrics"][m], 2)
        return rs

    scores(run, edit)
    return rereport(run) + verdict(run) + "  [V4 without outputs: see f1]"


def oracle_drops_a_table():
    run = make("a10")
    edit_jsonl(
        run.layout.oracle,
        lambda rs: [shrink(record(rs, "oracle", "three-tables")["metrics"]["teds"], 2), rs][1],
    )
    return rereport(run) + verdict(run)


def empty_given_best_distance():
    run = make("a11")

    def edit(rs):
        for r in rs:
            if r["engine"] == "empty" and r["metrics"]["ned"]["value"] is not None:
                r["metrics"]["ned"]["value"] = 0.0
        return rs

    scores(run, edit)
    return rereport(run) + verdict(run)


def oracle_given_worst_distance():
    run = make("a12")

    def edit(rs):
        for r in rs:
            if r["metrics"]["ned"]["value"] is not None:
                r["metrics"]["ned"]["value"] = 1.0
        return rs

    edit_jsonl(run.layout.oracle, edit)
    return rereport(run) + verdict(run)


def raw_text_writes_one_of_three_tables():
    def raw(doc_id, request):
        extra = (
            "\n" + pipe_table(["Name", "Rolle"], ["Ada", "Leitung"])
            if doc_id == "three-tables"
            else ""
        )
        return ok_markdown(dump(DOCS[doc_id][1]) + extra)

    run = make("a13", standard(DOCS, {"raw-text": raw}))
    return verdict(run)


def report_mean_over_documents():
    run = make("a14")

    def edit(report):
        (shaky,) = [e for e in report["engines"] if e["adapter"] == "shaky"]
        metric = shaky["overall"]["metrics"]["teds"]
        metric.update(n_samples=metric["n_docs"], mean=0.5)

    canonical_report_edit(run, edit)
    return verdict(run)


def report_unpaired_edited():
    run = make("a15")

    def edit(report):
        (steady,) = [e for e in report["engines"] if e["adapter"] == "steady"]
        steady["overall"]["metrics"]["grits_top"]["unpaired_output_tables"] = 3

    canonical_report_edit(run, edit)
    return verdict(run)


def report_metric_details(field, metric, value):
    def case():
        run = make(f"a16-{field}")
        canonical_report_edit(
            run, lambda report: report["metric_details"][metric].update({field: value})
        )
        return verdict(run)

    return case


def report_built_over_documents():
    run = make("a17")
    original = aggregate_module.document_scores

    def per_document(*args):
        return {
            e: {
                d: {m: None if v is None else (math.fsum(v) / len(v),) for m, v in vs.items()}
                for d, vs in per.items()
            }
            for e, per in original(*args).items()
        }

    aggregate_module.document_scores = per_document
    try:
        report_run(run.run_dir)
    finally:
        aggregate_module.document_scores = original
    return verdict(run)


def spec_without(metrics):
    def case():
        run = make(f"a18-{len(metrics)}", metrics=metrics)
        return verdict(run, ("V6",))

    return case


def negative_zero_in_a_failed_record():
    run = make("a19")
    before = run.layout.report_json.read_bytes()
    lines = []
    for line in run.layout.scores.read_text(encoding="utf-8").splitlines():
        if json.loads(line)["engine"] == "shaky":
            line = line.replace(":0.0", ":-0.0").replace("[0.0", "[-0.0").replace(",0.0", ",-0.0")
        lines.append(line)
    run.layout.scores.write_text("\n".join(lines) + "\n", encoding="utf-8")
    report_run(run.run_dir)
    same = run.layout.report_json.read_bytes() == before
    return f"report unchanged: {same} (fsum drops the sign of zero); " + verdict(run)


# --- healthy runs ----------------------------------------------------------------------------


def healthy_metrics_reversed():
    return verdict(make("h1", metrics=tuple(reversed(ALL_METRICS))), "all")


NO_TABLES = {f"prose-{i}": ("prose", (paragraph(f"Absatz {i} ohne Tabelle."),)) for i in range(3)}
MANY = {
    "many": (
        "tables",
        tuple(
            b
            for i in range(12)
            for b in (paragraph(f"Teil {i}"), table([f"K{i}a", f"K{i}b"], [f"W{i}x", f"{i}00"]))
        ),
    ),
    "plain": ("prose", (paragraph("Nur Text hier."),)),
}
TABLE_ONLY = {
    "t-0": ("tables", (table(["Ort", "Menge"], ["Ulm", "12"]),)),
    "t-1": (
        "tables",
        (table(["Ware", "Preis"], ["Brot", "3"]), table(["Name", "Rolle"], ["Ada", "Chef"])),
    ),
}


def healthy_no_tables():
    return verdict(make("h2", docs=NO_TABLES, engines=("steady", "empty", "raw-text")), "all")


def healthy_twelve_tables():
    return verdict(make("h3", docs=MANY, engines=("steady", "empty", "raw-text")), "all")


def healthy_table_only():
    return verdict(make("h4", docs=TABLE_ONLY, engines=("steady", "empty", "raw-text")), "all")


def healthy_every_attempt_failed():
    behavior = standard(DOCS, {"zqdead": lambda doc_id, request: timeout()})
    return verdict(make("h5", behavior, engines=("steady", "zqdead", "empty", "raw-text")), "all")


def healthy_moved():
    run = make("h6")
    target = SCRATCH / "h6-moved"
    shutil.move(str(SCRATCH / "h6"), str(target))
    moved = ScoredRun(
        env=run.env,
        layout=RunLayout(target / run.run_dir.relative_to(SCRATCH / "h6")),
        behavior=run.behavior,
        repo=target / "checkout",
    )
    return verdict(moved, "all", adapters_dir=target / "work" / "adapters")


def healthy_repetitions_differ():
    def steady(doc_id, request):
        text = render_reference_markdown(document(*DOCS[doc_id][1]))
        if doc_id == "three-tables" and request.labels["docularity.repetition"] == "1":
            text = text.replace("Leitung", "Leit")
        return ok_markdown(text)

    run = make(
        "h7", standard(DOCS, {"steady": steady}), repetitions=3, nondeterministic=("steady",)
    )
    return verdict(run, "all")


def healthy_unscorable_table_attempt():
    def nested(doc_id, request):
        if doc_id == "three-tables":
            return ok_markdown(TOO_DEEP_TABLES)
        return ok_markdown(render_reference_markdown(document(*DOCS[doc_id][1])))

    run = make(
        "h8",
        standard(DOCS, {"zqnested": nested}),
        engines=("steady", "zqnested", "empty", "raw-text"),
    )
    return verdict(run, "all")


def healthy_other_hash_seeds():
    run = make("h9")
    before = {p: (run.run_dir / p).read_bytes() for p in ("scores.jsonl", "oracle.jsonl")}
    same = []
    for seed in ("1", "2", "12345"):
        code = (
            "import sys; from pathlib import Path; from docularity.scoring.run import score_run; "
            f"score_run(Path({str(run.run_dir)!r}), repo=Path({str(run.repo)!r}))"
        )
        env = {**os.environ, "PYTHONHASHSEED": seed, "PYTHONPATH": str(REPO / "src")}
        subprocess.run([sys.executable, "-W", "ignore", "-c", code], check=True, env=env)
        same.append(all((run.run_dir / p).read_bytes() == b for p, b in before.items()))
    return f"scores.jsonl and oracle.jsonl byte-identical under 3 seeds: {all(same)}; " + verdict(
        run, "all"
    )


CASES: list[tuple[str, Callable[[], str]]] = [
    ("failed attempt given ned 0", failed_given_best_distance),
    ("failed attempt with 2 of its 3 tables (worst values)", failed_with_fewer_tables),
    ("per_table not averaging to value", per_table_not_averaging_to_value),
    ("per_table dropped, a flattering value kept", per_table_dropped_value_kept),
    ("counts edited on a success (reference_tables, unpaired)", counts_edited_on_a_success),
    ("counts given to a failed attempt", counts_given_to_a_failure),
    ("one engine holds fewer tables, report forged", one_engine_fewer_tables_report_forged),
    ("one engine holds an extra table at 1.0, report forged", one_engine_extra_table_report_forged),
    (
        "every engine drops the hardest table, report regenerated",
        every_engine_drops_the_hardest_table,
    ),
    ("oracle.jsonl drops a table", oracle_drops_a_table),
    ("empty given ned 0", empty_given_best_distance),
    ("oracle given ned 1", oracle_given_worst_distance),
    ("raw-text writes one of three tables of a document", raw_text_writes_one_of_three_tables),
    (
        "report: a mean over tables replaced by one over documents, n_samples = n_docs",
        report_mean_over_documents,
    ),
    ("report: unpaired_output_tables edited", report_unpaired_edited),
    (
        "report: ned reads higher is better",
        report_metric_details("direction", "ned", "higher is better"),
    ),
    ("report: teds reads per document", report_metric_details("per", "teds", "document")),
    (
        "report: ned moved to the docularity family",
        report_metric_details("family", "ned", "docularity"),
    ),
    ("report built by an aggregation over documents", report_built_over_documents),
    ("run spec without ned", spec_without(tuple(m for m in ALL_METRICS if m != "ned"))),
    ("run spec with the field-standard metrics only", spec_without(("ned", *TABLE_METRICS))),
    ("-0.0 for 0.0 in a failed attempt's records", negative_zero_in_a_failed_record),
    ("healthy: metrics in reverse order", healthy_metrics_reversed),
    ("healthy: a corpus without tables", healthy_no_tables),
    ("healthy: twelve tables in one document", healthy_twelve_tables),
    ("healthy: documents of tables only (ned applies nowhere)", healthy_table_only),
    ("healthy: an engine whose every attempt failed", healthy_every_attempt_failed),
    ("healthy: the run moved to another path", healthy_moved),
    (
        "healthy: 3 repetitions, a table value differs (nondeterministic)",
        healthy_repetitions_differ,
    ),
    ("healthy: an unscorable attempt on three-tables", healthy_unscorable_table_attempt),
    ("healthy: re-scored under other hash seeds", healthy_other_hash_seeds),
]

if __name__ == "__main__":
    try:
        for label, case in CASES:
            print(f"- {label}: {case()}", flush=True)
    finally:
        shutil.rmtree(SCRATCH, ignore_errors=True)
