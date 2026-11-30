"""Running the checks on a run directory."""

from __future__ import annotations

from pathlib import Path

from docularity.canonical import pretty_json, write_text_atomic
from docularity.verify.checks import Check, all_checks
from docularity.verify.context import UnavailableError, VerifyContext
from docularity.verify.model import CheckResult, VerifyReport


def run_check(check: Check, context: VerifyContext) -> CheckResult:
    if check.run is None:
        return CheckResult(
            id=check.id, title=check.title, status="not-implemented", checked="", findings=()
        )
    outcome = check.run(context)
    return CheckResult(
        id=check.id,
        title=check.title,
        status="fail" if outcome.findings else "pass",
        checked=outcome.checked,
        findings=tuple(context.within_run(finding) for finding in outcome.findings),
    )


def verify_run(
    run_dir: Path,
    *,
    repo: Path | None = None,
    corpus_manifest: Path | None = None,
    write: bool = True,
) -> VerifyReport:
    """Run every integrity check on ``run_dir`` and return the results.

    With ``write`` (the default) the results are also stored as ``verify.json``
    in the run directory, if that directory exists.
    """
    context = VerifyContext(run_dir=run_dir, repo=repo, corpus_manifest=corpus_manifest)
    results = tuple(run_check(check, context) for check in all_checks())
    try:
        run_id: str | None = context.state().run_id
    except UnavailableError:
        run_id = None
    report = VerifyReport(run_id=run_id, results=results)
    if write:
        write_verify_report(run_dir, report)
    return report


def write_verify_report(run_dir: Path, report: VerifyReport) -> None:
    """Store ``report`` as ``verify.json`` in ``run_dir``, if that is a directory.

    Raises ``OSError`` if the file cannot be written.
    """
    layout = VerifyContext(run_dir=run_dir).layout
    if _is_directory(layout.root):
        write_text_atomic(layout.verify_json, pretty_json(report))


def _is_directory(path: Path) -> bool:
    """Whether ``path`` is a directory; one that cannot even be examined is not written to."""
    try:
        return path.is_dir()
    except OSError:
        return False


def render_text(report: VerifyReport) -> str:
    """The verify results as plain text for the terminal."""
    labels = {"pass": "PASS", "fail": "FAIL", "not-implemented": "NOT IMPLEMENTED"}
    lines: list[str] = []
    for result in report.results:
        lines.append(f"{result.id:<4} {labels[result.status]:<16} {result.title}")
        if result.checked:
            lines.append(f"       checked: {result.checked}")
        lines.extend(f"       - {finding}" for finding in result.findings)
    implemented = len(report.results) - len(report.not_implemented)
    lines.append("")
    if report.failed:
        lines.append(f"verify FAILED: {', '.join(report.failed_ids)}")
    else:
        lines.append(
            f"verify passed: {implemented} of {len(report.results)} checks ran, none failed"
        )
    if report.not_implemented:
        missing = ", ".join(result.id for result in report.not_implemented)
        lines.append(f"not implemented yet (these are NOT passes): {missing}")
    return "\n".join(lines) + "\n"
