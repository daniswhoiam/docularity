"""Rendering a report as Markdown (``report.md``).

A pure function of the report model: no clock, no environment, fixed number
formats. Engines appear in run-spec order and nothing is ranked or bolded as a
winner.
"""

from __future__ import annotations

from collections.abc import Sequence

from docularity.adapters.contract import SCORE_STATUSES
from docularity.baselines import BASELINE_ADAPTERS, ORACLE_MINIMUM
from docularity.corpus.producers import PRODUCER_NOTES
from docularity.report.model import BaselineCheck, EngineReport, Report
from docularity.scoring.aggregate import GroupAggregate, PairwiseMetric
from docularity.scoring.bootstrap import Interval
from docularity.scoring.oracle import ORACLE

NOT_APPLICABLE = "n/a"

#: The secondary metric of SPEC 3.5: "report alongside, do not rank by it".
SECONDARY_METRIC = "teds_policy"

#: How the oracle row is named next to the baselines (decision D3).
ORACLE_LABEL = f"{ORACLE} (reference rendering)"


def format_score(value: float | None) -> str:
    return NOT_APPLICABLE if value is None else f"{value:.4f}"


def _rounded(value: float, digits: int) -> float:
    """``value`` rounded, with a negative zero written as zero."""
    return round(value, digits) + 0.0


def format_interval(interval: Interval, *, signed: bool = False) -> str:
    """An interval to three decimals: its endpoints move in the fourth with the seed (ADR 0012)."""
    sign = "+" if signed else ""
    low, high = _rounded(interval.low, 3), _rounded(interval.high, 3)
    return f"[{low:{sign}.3f}, {high:{sign}.3f}]"


def format_difference(metric: PairwiseMetric) -> str:
    if metric.difference is None:
        return NOT_APPLICABLE
    mean = _rounded(metric.difference.mean, 4)
    return f"{mean:+.4f} {format_interval(metric.difference.interval, signed=True)}"


def format_rate(failed: int, attempts: int) -> str:
    if attempts == 0:
        return NOT_APPLICABLE
    return f"{100 * failed / attempts:.1f}% ({failed}/{attempts})"


def format_bytes(count: int) -> str:
    return f"{count / 1024**3:.1f} GiB" if count else "unknown"


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> list[str]:
    lines = ["| " + " | ".join(_cell(cell) for cell in header) + " |"]
    lines.append("|" + "|".join("---" for _ in header) + "|")
    lines.extend("| " + " | ".join(_cell(cell) for cell in row) + " |" for row in rows)
    return lines


def _engine_label(engine: EngineReport) -> str:
    return f"{engine.adapter} ({engine.config})"


def _metric_cells(group: GroupAggregate, metrics: Sequence[str]) -> list[str]:
    cells: list[str] = []
    for metric in metrics:
        aggregate = group.metrics[metric]
        text = format_score(aggregate.mean)
        if aggregate.interval is not None:
            text += f" {format_interval(aggregate.interval)}"
        if aggregate.mean is not None and aggregate.n_docs != group.n_docs:
            text += f" (n={aggregate.n_docs})"
        cells.append(text)
    return cells


def _confidence(report: Report) -> str:
    return f"{100 * report.bootstrap.confidence:g} %"


def _rate_cells(group: GroupAggregate) -> list[str]:
    """The failure rate and, next to it, the unscorable rate (decision D8)."""
    return [
        format_rate(group.n_failed, group.n_attempts),
        format_rate(group.n_unscorable, group.n_attempts),
    ]


def _engines_section(report: Report) -> list[str]:
    header = [
        "Engine",
        "Version",
        "Adapter (config)",
        "Failure rate",
        "Unscorable rate",
        *report.metrics,
    ]
    rows = [
        [
            engine.engine,
            engine.engine_version,
            _engine_label(engine),
            *_rate_cells(engine.overall),
            *_metric_cells(engine.overall, report.metrics),
        ]
        for engine in report.engines
    ]
    notes = [
        f"Mean over all {report.corpus.n_documents} documents. A failed attempt scores 0 on "
        "every metric and stays in the mean, and so does an unscorable one: an output that "
        "exceeds a published output limit of the adapter contract "
        f"(`docs/adapter-contract.md`). Square brackets hold the "
        f"{_confidence(report)} confidence interval of the mean (bootstrap over trees: the "
        "documents every producer rendered from one ground-truth tree are drawn together). "
        "`(n=...)` appears where a metric applies to fewer documents than the group has.",
    ]
    if SECONDARY_METRIC in report.metrics:
        notes += [
            "",
            f"`{SECONDARY_METRIC}` is a secondary metric: it is shown next to the others, and "
            "nothing should be ranked by it.",
        ]
    return ["## Engines", "", *notes, "", *table(header, rows)]


def _category_section(report: Report) -> list[str]:
    lines = ["## By category"]
    header = ["Engine", "Failure rate", "Unscorable rate", *report.metrics]
    for category, n_documents in report.corpus.categories.items():
        rows = [
            [
                _engine_label(engine),
                *_rate_cells(engine.by_category[category]),
                *_metric_cells(engine.by_category[category], report.metrics),
            ]
            for engine in report.engines
        ]
        lines += ["", f"### {category} ({n_documents} documents)", "", *table(header, rows)]
    return lines


def _producer_section(report: Report) -> list[str]:
    """The breakdown by producer, next to the one by category (S1 remainder spec, WP5)."""
    lines = [
        "## By producer",
        "",
        "Every ground-truth tree is rendered by each producer, so a producer's group holds one "
        "rendering of each tree, and two groups differ only in the software that wrote the "
        "DOCX file.",
    ]
    header = ["Engine", "Failure rate", "Unscorable rate", *report.metrics]
    for producer, n_documents in report.corpus.producers.items():
        rows = [
            [
                _engine_label(engine),
                *_rate_cells(engine.by_producer[producer]),
                *_metric_cells(engine.by_producer[producer], report.metrics),
            ]
            for engine in report.engines
        ]
        lines += ["", f"### {producer} ({n_documents} documents)", ""]
        note = PRODUCER_NOTES.get(producer)
        if note is not None:
            lines += [note, ""]
        lines += table(header, rows)
    return lines


def _pairwise_section(report: Report) -> list[str]:
    lines = ["## Pairwise differences", ""]
    if not report.pairwise:
        return [*lines, "The run has a single engine, so there is nothing to compare."]
    header = ["First - second", *report.metrics]
    rows = [
        [
            f"{pair.engine} ({pair.config}) - {pair.other_engine} ({pair.other_config})",
            *(format_difference(pair.metrics[metric]) for metric in report.metrics),
        ]
        for pair in report.pairwise
    ]
    return [
        *lines,
        "Mean of the first engine minus mean of the second, over the documents a metric "
        f"applies to, with a paired {_confidence(report)} confidence interval: in every "
        "resample both engines are judged on the same trees. An interval that contains 0 "
        "does not show a difference. Pairs are listed in the order of the run spec.",
        "",
        *table(header, rows),
    ]


def _bound(check: BaselineCheck) -> str:
    return f"{check.kind} {check.limit:g}"


def _within(check: BaselineCheck) -> str:
    if check.within is None:
        return "not applicable (the metric applies to no document)"
    return "yes" if check.within else "NO"


def _baselines_section(report: Report) -> list[str]:
    lines = [
        "## Baselines",
        "",
        "Two adapters are not engines under test but checks on the scorers: "
        f"`{BASELINE_ADAPTERS[0]}` outputs nothing and `{BASELINE_ADAPTERS[1]}` dumps the "
        "text without any structure. Their scores must stay within fixed bounds. If one "
        "leaves its bounds, the scorers are suspect. The oracle (see below) is the ceiling "
        "beside these floors, and its bounds are listed with theirs.",
        "",
    ]
    present = {baseline.adapter for baseline in report.baselines}
    missing = [name for name in BASELINE_ADAPTERS if name not in present]
    rows = [
        [
            f"{baseline.adapter} ({baseline.config})",
            check.metric,
            _bound(check),
            format_score(check.observed),
            _within(check),
        ]
        for baseline in report.baselines
        for check in baseline.checks
    ]
    # Decision D3: the oracle row stands next to the baselines, a ceiling beside the floors.
    rows += [
        [ORACLE_LABEL, check.metric, _bound(check), format_score(check.observed), _within(check)]
        for check in report.oracle.checks
    ]
    lines += table(["Baseline or oracle", "Metric", "Bound", "Observed", "Within bounds"], rows)
    if report.baselines:
        failed = {
            engine.adapter: engine.overall
            for engine in report.engines
            if engine.adapter in present and engine.overall.n_failed
        }
        for adapter, overall in failed.items():
            lines += [
                "",
                f"`{adapter}` failed on {overall.n_failed} of its {overall.n_attempts} "
                "attempts. A failed attempt scores 0 without any scorer running, so the row"
                f"{'s' if len(report.metrics) != 1 else ''} above say nothing about the "
                "scorers.",
            ]
        unscorable = {
            engine.adapter: engine.overall
            for engine in report.engines
            if engine.adapter in present and engine.overall.n_unscorable
        }
        for adapter, overall in unscorable.items():
            lines += [
                "",
                f"`{adapter}` wrote {overall.n_unscorable} of its {overall.n_attempts} outputs "
                "beyond a published output limit. An unscorable attempt scores 0 without being "
                "compared, so the row"
                f"{'s' if len(report.metrics) != 1 else ''} above say nothing about the "
                "scorers.",
            ]
    if missing:
        lines.append("")
        names = " and ".join(f"`{name}`" for name in missing)
        lines.append(
            f"Not part of this run: {names}. The scorers were not checked against "
            f"{'it' if len(missing) == 1 else 'them'}."
        )
    return lines


def _oracle_section(report: Report) -> list[str]:
    """The oracle row by group: overall, by category and by producer (decision D3)."""
    oracle = report.oracle
    groups = [
        ("all documents", oracle.overall),
        *((f"category {name}", group) for name, group in oracle.by_category.items()),
        *((f"producer {name}", group) for name, group in oracle.by_producer.items()),
    ]
    rows = [
        [label, str(group.n_docs), *_metric_cells(group, report.metrics)] for label, group in groups
    ]
    return [
        "## Oracle",
        "",
        "The oracle is the reference rendering of every document's ground-truth tree, written "
        "into a `result.json`, read by the runner's own parser and scored like an engine's "
        "output. It is not an engine and never ran in a container. It must score at least "
        f"{ORACLE_MINIMUM:g} on every metric that applies (expected: 1.0); if it does not, the "
        "scorers are suspect. Its bounds are in the table of the baselines.",
        "",
        *table(["Oracle", "Documents", *report.metrics], rows),
    ]


def _outcomes_section(report: Report) -> list[str]:
    header = ["Engine", "Attempts", *SCORE_STATUSES]
    rows = [
        [
            _engine_label(engine),
            str(engine.overall.n_attempts),
            *(str(engine.overall.status_counts[status]) for status in SCORE_STATUSES),
        ]
        for engine in report.engines
    ]
    return [
        "## Attempt outcomes",
        "",
        "Every attempt is counted. `timeout` and `malformed` are assigned by the harness when "
        "it runs the attempt, and every status the run recorded except `ok` is a failure. "
        "`unscorable` is assigned when the run is scored, to an `ok` output that exceeds a "
        "published output limit; it is not counted as a failure and has a rate of its own. "
        "Failed and unscorable attempts both score 0.",
        "",
        *table(header, rows),
    ]


def _receipt_section(report: Report) -> list[str]:
    receipt = report.receipt
    host = receipt.host

    def harness_line(label: str, version: str, sha: str | None, dirty: bool | None) -> str:
        commit = sha or "unknown commit"
        state = {True: ", uncommitted changes", False: "", None: ", state unknown"}[dirty]
        return f"- {label}: docularity {version}, {commit}{state}"

    lines = [
        "## Receipt",
        "",
        f"- Run: `{receipt.run_id}`, started {receipt.started_at}, finished {receipt.finished_at}",
        f"- Run spec SHA-256: `{receipt.run_spec_sha256}`",
        f"- Corpus manifest SHA-256: `{receipt.corpus_manifest_sha256}`",
        f"- Spec version {receipt.spec_version}, policy version {report.policy_version}",
        f"- Repetitions: {report.repetitions}, timeout: {report.timeout_s:g} s per document",
        harness_line(
            "Harness (run)",
            receipt.harness.version,
            receipt.harness.git_sha,
            receipt.harness.dirty,
        ),
    ]
    if receipt.scoring is not None:
        scoring = receipt.scoring
        lines.append(
            harness_line(
                "Harness (scoring)",
                scoring.harness.version,
                scoring.harness.git_sha,
                scoring.harness.dirty,
            )
        )
        scorers = ", ".join(
            f"{name} {version}" for name, version in scoring.scorer_versions.items()
        )
        components = ", ".join(
            f"{name} {version}" for name, version in sorted(scoring.component_versions.items())
        )
        lines.append(f"- Scorers: {scorers}")
        lines.append(f"- Scoring components: {components}")
    bootstrap = report.bootstrap
    lines.append(
        f"- Confidence intervals: percentile bootstrap, {bootstrap.resamples} resamples of "
        f"trees, seed {bootstrap.seed}, {_confidence(report)} "
        f"(bootstrap version {bootstrap.version})"
    )
    lines += [
        f"- Host: {host.os}, {host.cpu} ({host.cpu_count} logical CPUs), "
        f"{format_bytes(host.ram_bytes)} RAM, Python {host.python}, Unicode {host.unicode_data}",
        f"- Container runtime: {host.container_runtime} {host.container_server_version} "
        f"(client {host.container_client_version}), {host.container_os}, "
        f"{host.container_arch}, {host.container_cpus} CPUs, "
        f"{format_bytes(host.container_mem_bytes)}",
        "",
        *table(
            ["Adapter (config)", "Engine", "Version", "License", "Deterministic", "Image digest"],
            [
                [
                    f"{engine.adapter} ({engine.config})",
                    engine.engine,
                    engine.engine_version,
                    engine.license,
                    "no" if engine.nondeterministic else "yes",
                    f"`{engine.image_digest}`" if engine.image_digest else "not pinned",
                ]
                for engine in receipt.engines
            ],
        ),
    ]
    return lines


def render_markdown(report: Report) -> str:
    corpus = report.corpus
    n_engines = len(report.engines)
    intro = (
        f"Run `{report.run_id}`: {n_engines} engine{'s' if n_engines != 1 else ''}, "
        f"{corpus.n_documents} documents in {len(corpus.categories)} "
        f"categor{'ies' if len(corpus.categories) != 1 else 'y'}, "
        f"{report.repetitions} repetition{'s' if report.repetitions != 1 else ''}."
    )
    sections = [
        ["# docularity report", "", intro, "",
         "This report shows every engine of the run, every metric the run computed and "
         "every failure. It has no composite score and no ranking; engines are listed in "
         "the order of the run spec."],
        _engines_section(report),
        _category_section(report),
        _producer_section(report),
        _pairwise_section(report),
        _baselines_section(report),
        _oracle_section(report),
        _outcomes_section(report),
        _receipt_section(report),
        ["## Known limitations", "", *(f"- {item}" for item in report.known_limitations)],
    ]  # fmt: skip
    return "\n\n".join("\n".join(section) for section in sections) + "\n"
