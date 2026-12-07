"""Rendering a report as Markdown (``report.md``).

A pure function of the report model: no clock, no environment, fixed number
formats. Engines appear in run-spec order and nothing is ranked or bolded as a
winner.

Every value that comes from a run's files or from an adapter description (host
facts, versions, engine names and licences, the run id, producer and category
names) is written through :func:`escape_text`, or :func:`code_span` where the
report shows it as code, so that it adds no structure to the document: the
receipt is whatever its writer made it, and V9 only checks that the report
regenerates from it (WP10 audit, finding F08). Text the code itself supplies is
written as it is.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence

from docularity.adapters.contract import SCORE_STATUSES
from docularity.baselines import BASELINE_ADAPTERS, ORACLE_MARGIN, RAW_TEXT
from docularity.corpus.producers import PRODUCER_NOTES
from docularity.report.model import BaselineCheck, EngineReport, MetricDetail, Report
from docularity.scoring.aggregate import GroupAggregate, PairwiseMetric
from docularity.scoring.bootstrap import Interval
from docularity.scoring.oracle import ORACLE

NOT_APPLICABLE = "n/a"

#: The secondary metric of SPEC 3.5: "report alongside, do not rank by it".
SECONDARY_METRIC = "teds_policy"

#: How the oracle row is named next to the baselines (decision D3).
ORACLE_LABEL = f"{ORACLE} (reference rendering)"

#: The two families of metrics, in the order the report shows them, each with the title of
#: its tables (question S15-Q7). They are never mixed in one table.
FAMILY_TITLES: tuple[tuple[str, str], ...] = (
    ("docularity", "docularity metrics"),
    ("field-standard", "Field-standard metrics"),
)

#: The arrow a column head shows for a metric's direction (question S15-Q7).
DIRECTION_ARROWS = {"higher is better": "↑", "lower is better": "↓"}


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


#: Unicode categories that break a line or control the terminal: C0 and C1 controls (tab,
#: line feed, carriage return, vertical tab, form feed, the file separators, NEL), the line
#: separator and the paragraph separator. CommonMark ends a line at LF and CR (section 2.1),
#: other readers and Python's ``str.splitlines`` at the rest.
_LINE_BREAKING = frozenset({"Cc", "Zl", "Zp"})

#: The bidirectional controls of Unicode (UAX #9, property Bidi_Control): each reorders how
#: the text after it is displayed, so a value could make the numbers beside it read otherwise.
_BIDI_CONTROLS = frozenset(
    "\u061c\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"
)

#: What :func:`escape_text` writes with a backslash in front, wherever it stands. CommonMark
#: 0.31.2 section 2.4: any ASCII punctuation character may be backslash-escaped and is then
#: literal text; GFM 0.29 keeps that rule. Each of these starts a construct inside a line:
#:
#: - ``\\`` itself, so that a value cannot escape what follows it or undo an escape;
#: - the backtick, which opens a code span (CommonMark 6.1) that swallows everything up to a
#:   matching run of backticks;
#: - ``*`` emphasis (6.2), ``~`` strikethrough (GFM 6.5);
#: - ``[`` and ``]`` links and images (6.3, 6.4) and GitHub's footnotes, ``!`` images;
#: - ``<`` autolinks (6.5) and raw HTML (6.6): tags, comments, processing instructions,
#:   declarations and CDATA sections all begin with it;
#: - ``&`` entity and numeric character references (2.5), which show another character;
#: - ``$`` math, which GitHub renders between dollar signs.
#:
#: The pipe is escaped where a value stands in a table cell (:func:`_cell`, GFM 4.10); in a
#: line of text it starts nothing, since a table needs a delimiter row on the next line.
#: Characters that start a block (``#``, ``>``, ``-``, ``+``, ``=``, digits, indentation)
#: do so only at the start of a line, and a value never stands there: no value contains a
#: line break once :func:`_one_line` has run, and the report writes text before every value
#: or puts it in a table cell, where no block starts.
_ALWAYS_ESCAPED = "\\`*~[]!<&$"

#: What :func:`escape_text` escapes: the characters above, and a run of ``_`` unless it
#: stands between two letters or digits of the value. Such a run is left- and right-flanking
#: and is preceded and followed by neither whitespace nor punctuation, so by rules 2 and 4
#: (and 6 and 8) of CommonMark 6.2 it can neither open nor close emphasis, and honest values
#: such as ``x86_64`` keep their bytes.
_ESCAPED = re.compile("[" + re.escape(_ALWAYS_ESCAPED) + "]|_+")


def _one_line(value: str) -> str:
    """``value`` with every line break and control character turned into a space."""
    return "".join(
        " " if unicodedata.category(char) in _LINE_BREAKING or char in _BIDI_CONTROLS else char
        for char in value
    )


def escape_text(value: str) -> str:
    """``value`` as Markdown that shows exactly its characters, on one line.

    The one way a value from a run's files or an adapter description is written as text:
    line breaks and control characters become a space, and every character that could
    start Markdown or HTML structure there is backslash-escaped (see :data:`_ESCAPED`).
    What a reader sees is the value; nothing in it is a heading, table row, list, quote,
    HTML, image, code span, emphasis or math, nor a link with a text of its own, and nothing
    in it reaches the text the report writes after it.

    One thing is left to the reader's renderer: some link a URL or an e-mail address that
    stands in text without any brackets, GitHub among them (GFM 0.29 section 6.9, extended
    autolinks: ``www.``, ``http://``, ``https://``, ``mailto:``, ``xmpp:`` and addresses).
    Such a link shows exactly its own target and ends at the next space or ``<``, before
    the report's own punctuation, so it adds no structure and swallows nothing. A backslash
    escape does not stop GitHub's (its Markdown API links ``https\\://``, ``www\\.`` and
    ``a\\@b.c`` alike), and only HTML or invisible characters would, so none is attempted.
    """
    text = _one_line(value)

    def escaped(match: re.Match[str]) -> str:
        found = match.group()
        if found.startswith("_"):
            before = text[match.start() - 1] if match.start() > 0 else ""
            after = text[match.end()] if match.end() < len(text) else ""
            if before.isalnum() and after.isalnum():
                return found
        return "".join(f"\\{char}" for char in found)

    return _ESCAPED.sub(escaped, text)


def code_span(value: str) -> str:
    """``value`` as one code span on one line (CommonMark 0.31.2, section 6.1).

    Backslash escapes do not work inside a code span, so it is fenced with a run of
    backticks longer than any run in the value: only that run ends it. A value that begins
    or ends with a backtick, or begins and ends with a space, is padded with one space on
    each side, which the reader removes again. Line breaks and control characters become a
    space, as in :func:`escape_text`. Inside a code span nothing else is structure; in a
    table cell :func:`_cell` escapes its pipes, which GFM 4.10 allows inside code spans.
    """
    text = _one_line(value) or " "
    longest = max((len(run) for run in re.findall("`+", text)), default=0)
    fence = "`" * (longest + 1)
    padded = text.startswith("`") or text.endswith("`")
    padded |= text.startswith(" ") and text.endswith(" ") and text.strip(" ") != ""
    if padded:
        text = f" {text} "
    return f"{fence}{text}{fence}"


def _cell(text: str) -> str:
    """A cell of a table: its pipes escaped, which GFM 4.10 allows in any inline span."""
    return text.replace("|", "\\|").replace("\n", " ")


def table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> list[str]:
    lines = ["| " + " | ".join(_cell(cell) for cell in header) + " |"]
    lines.append("|" + "|".join("---" for _ in header) + "|")
    lines.extend("| " + " | ".join(_cell(cell) for cell in row) + " |" for row in rows)
    return lines


def _label(adapter: str, config: str) -> str:
    return f"{escape_text(adapter)} ({escape_text(config)})"


def _engine_label(engine: EngineReport) -> str:
    return _label(engine.adapter, engine.config)


def _families(report: Report) -> list[tuple[str, tuple[str, ...]]]:
    """The families the run has metrics of: each one's title and its metrics in run-spec
    order (question S15-Q7)."""
    families: list[tuple[str, tuple[str, ...]]] = []
    for family, title in FAMILY_TITLES:
        metrics = tuple(m for m in report.metrics if report.metric_details[m].family == family)
        if metrics:
            families.append((title, metrics))
    return families


def _metric_heads(report: Report, metrics: Sequence[str]) -> list[str]:
    """The column heads of ``metrics``: each name with the arrow of its direction."""
    return [
        f"{escape_text(metric)} {DIRECTION_ARROWS[report.metric_details[metric].direction]}"
        for metric in metrics
    ]


def _per_table(details: MetricDetail) -> bool:
    return details.per == "table"


def _metric_cells(report: Report, group: GroupAggregate, metrics: Sequence[str]) -> list[str]:
    cells: list[str] = []
    for metric in metrics:
        aggregate = group.metrics[metric]
        text = format_score(aggregate.mean)
        if aggregate.interval is not None:
            text += f" {format_interval(aggregate.interval)}"
        if aggregate.mean is not None:
            if _per_table(report.metric_details[metric]):
                text += f" (n={aggregate.n_docs}, {aggregate.n_samples} tables)"
            elif aggregate.n_docs != group.n_docs:
                text += f" (n={aggregate.n_docs})"
        cells.append(text)
    return cells


def _has_tables(report: Report, metrics: Sequence[str]) -> bool:
    return any(_per_table(report.metric_details[metric]) for metric in metrics)


def _unpaired_cell(group: GroupAggregate, report: Report, metrics: Sequence[str]) -> str:
    """How many output tables without a partner the group's attempts hold (S15-Q6). The
    metrics scored per table share one pairing, so they hold one count; were they ever to
    differ, each is shown."""
    counts: list[int] = []
    for metric in metrics:
        count = group.metrics[metric].unpaired_output_tables
        if _per_table(report.metric_details[metric]) and count is not None and count not in counts:
            counts.append(count)
    return " / ".join(str(count) for count in counts) if counts else NOT_APPLICABLE


#: The head of the column that counts them.
UNPAIRED_HEAD = "Output tables without a partner"


def _family_tables(
    report: Report,
    lead: Sequence[str],
    rows: Sequence[tuple[Sequence[str], Sequence[str], GroupAggregate]],
) -> list[str]:
    """One table per family with the same rows in the same order (S15-Q7).

    Each row gives its identifying cells, the cells only the first table shows (rates), and
    the group. ``lead`` heads the identifying cells and then those extra cells. A family with
    metrics scored per table gets a last column that counts output tables without a partner.
    """
    lines: list[str] = []
    n_identifying = len(rows[0][0]) if rows else len(lead)
    for index, (title, metrics) in enumerate(_families(report)):
        first = index == 0
        header = [*(lead if first else lead[:n_identifying]), *_metric_heads(report, metrics)]
        counted = _has_tables(report, metrics)
        if counted:
            header.append(UNPAIRED_HEAD)
        body = [
            [
                *identifying,
                *(extra if first else ()),
                *_metric_cells(report, group, metrics),
                *([_unpaired_cell(group, report, metrics)] if counted else []),
            ]
            for identifying, extra, group in rows
        ]
        if lines:
            lines.append("")
        lines += [f"**{title}**", "", *table(header, body)]
    return lines


def _documents(count: int) -> str:
    return f"{count} document{'s' if count != 1 else ''}"


def _confidence(report: Report) -> str:
    return f"{100 * report.bootstrap.confidence:g} %"


def _rate_cells(group: GroupAggregate) -> list[str]:
    """The failure rate and, next to it, the unscorable rate (decision D8)."""
    return [
        format_rate(group.n_failed, group.n_attempts),
        format_rate(group.n_unscorable, group.n_attempts),
    ]


def _worst_value_note(report: Report) -> str:
    """What a failed attempt scores, in the directions the run's metrics have (S15-Q4)."""
    directions = {detail.direction for detail in report.metric_details.values()}
    if directions == {"higher is better"}:
        return "0 on every metric"
    if directions == {"lower is better"}:
        return "1 on every metric"
    return "the worst value of every metric (0 where higher is better, 1 where lower is better)"


def _engines_section(report: Report) -> list[str]:
    lead = ["Adapter (config)", "Engine", "Version", "Failure rate", "Unscorable rate"]
    rows = [
        (
            [_engine_label(engine)],
            [
                escape_text(engine.engine),
                escape_text(engine.engine_version),
                *_rate_cells(engine.overall),
            ],
            engine.overall,
        )
        for engine in report.engines
    ]
    notes = [
        f"Mean over all {report.corpus.n_documents} documents. A failed attempt scores "
        f"{_worst_value_note(report)} and stays in the mean, and so does an unscorable one: an "
        "output that exceeds a published output limit of the adapter contract "
        f"(`docs/adapter-contract.md`). Square brackets hold the "
        f"{_confidence(report)} confidence interval of the mean (bootstrap over trees: the "
        "documents every producer rendered from one ground-truth tree are drawn together). "
        "`(n=...)` gives the number of documents a metric applies to where that is fewer than "
        "the group has.",
        "",
        "The metrics are shown in two families that are never mixed: the docularity metrics "
        "read an output under the representation policy, the field-standard metrics as the "
        "field's own code computes them (`docs/metrics.md` lists every difference). An arrow "
        "beside a metric's name says which way it is better: ↑ higher, ↓ lower.",
    ]
    if any(_per_table(detail) for detail in report.metric_details.values()):
        notes += [
            "",
            "A metric shown with `tables` is scored per reference table, and its cell always "
            "gives the documents and the tables: the mean is taken over every table of the "
            "ground truths the metric applies to, a reference table the output does not have "
            "scores 0, and an output table without a partner is counted in the last column and "
            "not charged. An output table in a document whose ground truth has no table that "
            "holds text is not counted there: the metric does not apply to that document.",
        ]
    if SECONDARY_METRIC in report.metrics:
        notes += [
            "",
            f"`{SECONDARY_METRIC}` is a secondary metric: it is shown next to the others, and "
            "nothing should be ranked by it.",
        ]
    return ["## Engines", "", *notes, "", *_family_tables(report, lead, rows)]


def _category_section(report: Report) -> list[str]:
    lines = ["## By category"]
    lead = ["Engine", "Failure rate", "Unscorable rate"]
    for category, n_documents in report.corpus.categories.items():
        rows = [
            (
                [_engine_label(engine)],
                _rate_cells(engine.by_category[category]),
                engine.by_category[category],
            )
            for engine in report.engines
        ]
        heading = f"### {escape_text(category)} ({_documents(n_documents)})"
        lines += ["", heading, "", *_family_tables(report, lead, rows)]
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
    lead = ["Engine", "Failure rate", "Unscorable rate"]
    for producer, n_documents in report.corpus.producers.items():
        rows = [
            (
                [_engine_label(engine)],
                _rate_cells(engine.by_producer[producer]),
                engine.by_producer[producer],
            )
            for engine in report.engines
        ]
        lines += ["", f"### {escape_text(producer)} ({_documents(n_documents)})", ""]
        note = PRODUCER_NOTES.get(producer)
        if note is not None:
            lines += [note, ""]
        lines += _family_tables(report, lead, rows)
    return lines


def _pairwise_section(report: Report) -> list[str]:
    lines = ["## Pairwise differences", ""]
    if not report.pairwise:
        return [*lines, "The run has a single engine, so there is nothing to compare."]
    lines += [
        "Mean of the first engine minus mean of the second, over the documents a metric "
        "applies to (over their reference tables for a metric scored per table), with a paired "
        f"{_confidence(report)} confidence interval: in every "
        "resample both engines are judged on the same trees. An interval that contains 0 "
        "does not show a difference. A positive difference favours the first engine where "
        "higher is better (↑) and the second where lower is better (↓). Pairs are listed in "
        "the order of the run spec.",
    ]
    for title, metrics in _families(report):
        rows = [
            [
                f"{_label(pair.engine, pair.config)} - "
                f"{_label(pair.other_engine, pair.other_config)}",
                *(format_difference(pair.metrics[metric]) for metric in metrics),
            ]
            for pair in report.pairwise
        ]
        header = ["First - second", *_metric_heads(report, metrics)]
        lines += ["", f"**{title}**", "", *table(header, rows)]
    return lines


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
    # Decision D3: the oracle row stands next to the baselines, a ceiling beside the floors.
    judged = [
        *(
            (_label(baseline.adapter, baseline.config), baseline.checks)
            for baseline in report.baselines
        ),
        (ORACLE_LABEL, report.oracle.checks),
    ]
    header = ["Baseline or oracle", "Metric", "Bound", "Observed", "Within bounds"]
    for index, (title, metrics) in enumerate(_families(report)):
        rows = [
            [
                label,
                _metric_heads(report, [check.metric])[0],
                _bound(check),
                format_score(check.observed),
                _within(check),
            ]
            for label, checks in judged
            for check in checks
            if check.metric in metrics
        ]
        lines += [*([""] if index else []), f"**{title}**", "", *table(header, rows)]
    unbounded = [
        metric
        for metric in report.metrics
        if report.metric_details[metric].direction == "lower is better"
        and not any(
            check.metric == metric
            for baseline in report.baselines
            if baseline.adapter == RAW_TEXT
            for check in baseline.checks
        )
    ]
    if unbounded and RAW_TEXT in present:
        names = " and ".join(f"`{escape_text(metric)}`" for metric in unbounded)
        lines += [
            "",
            f"`{RAW_TEXT}` has no bound on {names}: its dump holds the text of the tables as "
            "plain text, which the reference text leaves out, so its distance depends on how "
            "much of a document is table. Its value is shown with the engines.",
        ]
    if report.baselines:
        failed = {
            engine.adapter: engine.overall
            for engine in report.engines
            if engine.adapter in present and engine.overall.n_failed
        }
        for adapter, overall in failed.items():
            lines += [
                "",
                f"{code_span(adapter)} failed on {overall.n_failed} of its {overall.n_attempts} "
                "attempts. A failed attempt scores the worst value of every metric without any "
                "scorer running, so the row"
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
                f"{code_span(adapter)} wrote {overall.n_unscorable} of its {overall.n_attempts} "
                "outputs "
                "beyond a published output limit. An unscorable attempt scores the worst value "
                "of every metric without being compared, so the row"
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
        *((f"category {escape_text(name)}", group) for name, group in oracle.by_category.items()),
        *((f"producer {escape_text(name)}", group) for name, group in oracle.by_producer.items()),
    ]
    rows = [([label, str(group.n_docs)], (), group) for label, group in groups]
    return [
        "## Oracle",
        "",
        "The oracle is the reference rendering of every document's ground-truth tree, written "
        "into a `result.json`, read by the runner's own parser and scored like an engine's "
        "output. It is not an engine and never ran in a container. It must score within "
        f"{ORACLE_MARGIN:g} of the best value of every metric that applies: at least "
        f"{1 - ORACLE_MARGIN:g} where higher is better, at most {ORACLE_MARGIN:g} where lower is "
        "better (expected: the best value itself). If it does not, the scorers are suspect. "
        "Its bounds are in the table of the baselines.",
        "",
        *_family_tables(report, ["Oracle", "Documents"], rows),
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
        "Failed and unscorable attempts both score the worst value of every metric.",
        "",
        *table(header, rows),
    ]


def _receipt_section(report: Report) -> list[str]:
    receipt = report.receipt
    host = receipt.host
    text = escape_text

    def harness_line(label: str, version: str, sha: str | None, dirty: bool | None) -> str:
        commit = text(sha) if sha else "unknown commit"
        state = {True: ", uncommitted changes", False: "", None: ", state unknown"}[dirty]
        return f"- {label}: docularity {text(version)}, {commit}{state}"

    def versions(pairs: Sequence[tuple[str, str]]) -> str:
        return ", ".join(f"{text(name)} {text(version)}" for name, version in pairs)

    lines = [
        "## Receipt",
        "",
        f"- Run: {code_span(receipt.run_id)}, started {text(receipt.started_at)}, "
        f"finished {text(receipt.finished_at)}",
        f"- Run spec SHA-256: {code_span(receipt.run_spec_sha256)}",
        f"- Corpus manifest SHA-256: {code_span(receipt.corpus_manifest_sha256)}",
        f"- Spec version {text(receipt.spec_version)}, "
        f"policy version {text(report.policy_version)}",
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
        lines.append(f"- Scorers: {versions(list(scoring.scorer_versions.items()))}")
        lines.append(
            f"- Scoring components: {versions(sorted(scoring.component_versions.items()))}"
        )
    bootstrap = report.bootstrap
    lines.append(
        f"- Confidence intervals: percentile bootstrap, {bootstrap.resamples} resamples of "
        f"trees, seed {bootstrap.seed}, {_confidence(report)} "
        f"(bootstrap version {text(bootstrap.version)})"
    )
    lines += [
        f"- Host: {text(host.os)}, {text(host.cpu)} ({host.cpu_count} logical CPUs), "
        f"{format_bytes(host.ram_bytes)} RAM, Python {text(host.python)}, "
        f"Unicode {text(host.unicode_data)}",
        f"- Container runtime: {text(host.container_runtime)} "
        f"{text(host.container_server_version)} "
        f"(client {text(host.container_client_version)}), {text(host.container_os)}, "
        f"{text(host.container_arch)}, {host.container_cpus} CPUs, "
        f"{format_bytes(host.container_mem_bytes)}",
        "",
        *table(
            ["Adapter (config)", "Engine", "Version", "License", "Deterministic", "Image digest"],
            [
                [
                    _label(engine.adapter, engine.config),
                    text(engine.engine),
                    text(engine.engine_version),
                    text(engine.license),
                    "no" if engine.nondeterministic else "yes",
                    code_span(engine.image_digest) if engine.image_digest else "not pinned",
                ]
                for engine in receipt.engines
            ],
        ),
    ]
    return lines


def render_markdown(report: Report) -> str:
    """``report`` as Markdown.

    The known limitations are written as they stand in the report: they are Markdown the
    report step writes (:mod:`docularity.report.limitations`), which escapes the names from
    the run that it puts into them, and V9 rebuilds them from the run.
    """
    corpus = report.corpus
    n_engines = len(report.engines)
    intro = (
        f"Run {code_span(report.run_id)}: {n_engines} engine{'s' if n_engines != 1 else ''}, "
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
