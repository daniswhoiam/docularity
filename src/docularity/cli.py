"""The ``docularity`` command line (SPEC 3.10).

::

    docularity corpus generate|validate|build-producer
    docularity adapter build|test <name>
    docularity run <run.yaml>
    docularity score <run_dir>
    docularity verify <run_dir>
    docularity report <run_dir>
    docularity export eee <run_dir>

Every command exits 0 on success, 1 when the thing it checks or builds is not in
order (a failed verify, an invalid corpus), and 2 when it could not run at all.
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path
from typing import Annotated, NoReturn

import typer

from docularity import __version__
from docularity.adapters import conformance
from docularity.adapters.build import build_adapter, project_source_url
from docularity.adapters.contract import AdapterError
from docularity.adapters.docker import DockerRuntime
from docularity.adapters.runtime import ContainerRuntimeError
from docularity.corpus.categories import CATEGORY_ORDER
from docularity.corpus.generator import (
    CorpusDirectoryNotEmptyError,
    CorpusRefusedError,
    generate_corpus,
)
from docularity.corpus.manifest import MANIFEST_FILENAME
from docularity.corpus.producers import (
    REGISTERED_PRODUCERS,
    ProducerUnavailableError,
)
from docularity.corpus.producers import libreoffice as libreoffice_producer
from docularity.corpus.validate import validate_corpus
from docularity.export.eee import ExportError, InvalidExportError, export_run
from docularity.export.eee_schema import EEE_SCHEMA_VERSION, eee_schema_dir
from docularity.paths import RepoRootError, harness_checkout, repo_root
from docularity.report.build import ReportError, report_run
from docularity.runner.attempts import AttemptRecord
from docularity.runner.execute import RunError, execute_run
from docularity.scoring.pool import default_jobs
from docularity.scoring.registry import SCORERS
from docularity.scoring.run import ScoreError, score_run
from docularity.verify.run import render_text, verify_run, write_verify_report

EXIT_NOT_OK = 1
EXIT_CANNOT_RUN = 2

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="Benchmark document-processing engines with built-in integrity checks.",
)
corpus_app = typer.Typer(no_args_is_help=True, help="Generate and validate corpora.")
adapter_app = typer.Typer(no_args_is_help=True, help="Build and test engine adapters.")
export_app = typer.Typer(no_args_is_help=True, help="Export a scored run in the field's formats.")
app.add_typer(corpus_app, name="corpus")
app.add_typer(adapter_app, name="adapter")
app.add_typer(export_app, name="export")


def _fail(message: str, code: int = EXIT_CANNOT_RUN) -> NoReturn:
    typer.echo(f"error: {message}", err=True)
    raise typer.Exit(code)


def _repo() -> Path:
    """The checkout that adapters are looked up in: found from the working directory."""
    try:
        return repo_root()
    except RepoRootError as exc:
        _fail(str(exc))


def _harness() -> Path | None:
    """The checkout whose commit a receipt pins: the one the running code was imported from.

    Never the working directory. Unknown (None) when the package does not run
    from a git checkout; the receipt then says so instead of naming some other
    checkout's commit.
    """
    return harness_checkout()


def _adapters_dir(explicit: Path | None) -> Path:
    return explicit if explicit is not None else _repo() / "adapters"


def _version(show: bool) -> None:
    if show:
        typer.echo(f"docularity {__version__}")
        raise typer.Exit


@app.callback()
def main(
    version: Annotated[
        bool,
        typer.Option("--version", callback=_version, is_eager=True, help="Show the version."),
    ] = False,
) -> None:
    """Benchmark document-processing engines with built-in integrity checks."""


# ---------------------------------------------------------------------------
# corpus
# ---------------------------------------------------------------------------


@corpus_app.command("generate")
def corpus_generate(
    seed: Annotated[int, typer.Option(help="Seed. The same seed gives the same corpus.")],
    size: Annotated[
        int,
        typer.Option(
            help="Number of ground-truth trees, spread over the categories. Every producer "
            "renders each of them."
        ),
    ],
    out: Annotated[Path, typer.Option(help="Directory to write the corpus into.")] = Path("corpus"),
    categories: Annotated[
        str | None,
        typer.Option(
            help=f"Comma-separated categories. Default: all of {', '.join(CATEGORY_ORDER)}."
        ),
    ] = None,
    producers: Annotated[
        str | None,
        typer.Option(
            help=f"Comma-separated producers. Default: all of {', '.join(REGISTERED_PRODUCERS)}."
        ),
    ] = None,
    force: Annotated[
        bool, typer.Option(help="Replace a corpus that is already in the directory.")
    ] = False,
) -> None:
    """Generate a corpus: trees, the documents rendered from them, and the manifest."""
    selected = [name.strip() for name in categories.split(",")] if categories else None
    chosen = [name.strip() for name in producers.split(",")] if producers else None
    try:
        manifest = generate_corpus(
            out, seed=seed, size=size, categories=selected, producers=chosen, force=force
        )
    except CorpusRefusedError as exc:
        _fail(str(exc), EXIT_NOT_OK)
    except (CorpusDirectoryNotEmptyError, ValueError, ProducerUnavailableError) as exc:
        _fail(str(exc))
    typer.echo(f"wrote {len(manifest.manifest.documents)} documents to {out}")
    typer.echo(f"manifest: {manifest.path}")
    typer.echo(f"manifest sha256: {manifest.sha256}")


@corpus_app.command("validate")
def corpus_validate(
    manifest: Annotated[
        Path, typer.Argument(help="Path to corpus.json or to the corpus directory.")
    ] = Path("corpus"),
    rerender: Annotated[
        bool,
        typer.Option(help="Render every tree again and compare with the stored document."),
    ] = True,
) -> None:
    """Check a corpus against its manifest: hashes, schema, provenance, re-rendering."""
    path = manifest / MANIFEST_FILENAME if manifest.is_dir() else manifest
    if not path.is_file():
        _fail(f"corpus manifest not found: {path}")
    problems = validate_corpus(path, rerender=rerender, runtime=DockerRuntime())
    for problem in problems:
        where = problem.doc_id or "corpus"
        typer.echo(f"{problem.severity}: {where}: {problem.code}: {problem.message}")
    errors = sum(1 for problem in problems if problem.severity == "error")
    warnings = len(problems) - errors
    if errors:
        typer.echo(f"corpus is NOT valid: {errors} error(s), {warnings} warning(s)")
        raise typer.Exit(EXIT_NOT_OK)
    typer.echo(f"corpus is valid ({warnings} warning(s))")


@corpus_app.command("build-producer")
def corpus_build_producer() -> None:
    """Build the LibreOffice producer image reproducibly and pin producers/libreoffice to it.

    The build is the one adapters get (ADR 0026): only the build inputs (the
    directory without producer.yaml), a fixed SOURCE_DATE_EPOCH, no attestations
    and no build cache, so building the unchanged directory again gives the same
    digest.
    """
    runtime = DockerRuntime()
    try:
        source_url = project_source_url(_repo())
        built = libreoffice_producer.build_image(runtime, runtime, source_url=source_url)
    except (AdapterError, ProducerUnavailableError, ContainerRuntimeError) as exc:
        _fail(str(exc))
    description = built.description
    typer.echo(f"built {description.image}")
    typer.echo(f"from the build inputs {', '.join(built.inputs)} (git tree {built.revision})")
    for key, value in built.labels.items():
        typer.echo(f"label {key}={value}")
    typer.echo(f"LibreOffice {description.libreoffice_version}, pinned in producer.yaml")


# ---------------------------------------------------------------------------
# adapter
# ---------------------------------------------------------------------------


@adapter_app.command("build")
def adapter_build(
    name: Annotated[str, typer.Argument(help="Adapter directory name under adapters/.")],
    adapters_dir: Annotated[
        Path | None, typer.Option(help="Directory holding the adapters. Default: <repo>/adapters.")
    ] = None,
) -> None:
    """Build an adapter image reproducibly and pin adapter.yaml to the digest of that build.

    The image is built from the adapter's build inputs alone (its directory
    without adapter.yaml, README.md and tests/), with a fixed SOURCE_DATE_EPOCH,
    without attestations and without the build cache, so building an unchanged
    adapter again gives the same digest.
    """
    adapter_dir = _adapters_dir(adapters_dir) / name
    try:
        checkout = repo_root(adapter_dir)
    except RepoRootError as exc:
        _fail(str(exc))
    try:
        result = build_adapter(
            adapter_dir,
            DockerRuntime(),
            source_url=project_source_url(checkout),
        )
    except (AdapterError, ContainerRuntimeError) as exc:
        _fail(str(exc))
    typer.echo(f"built {result.reference}")
    typer.echo(f"from the build inputs {', '.join(result.inputs)} (git tree {result.revision})")
    for key, value in result.labels.items():
        typer.echo(f"label {key}={value}")
    typer.echo(
        f"{adapter_dir / 'adapter.yaml'} "
        + ("now pins this digest" if result.changed else "already pinned this digest")
    )


@adapter_app.command("test")
def adapter_test(
    name: Annotated[str, typer.Argument(help="Adapter directory name under adapters/.")],
    adapters_dir: Annotated[
        Path | None, typer.Option(help="Directory holding the adapters. Default: <repo>/adapters.")
    ] = None,
    timeout: Annotated[
        float, typer.Option(help="Harness timeout of each conversion, in seconds.")
    ] = 60.0,
) -> None:
    """Run the conformance suite against an adapter: contract, isolation, determinism."""
    adapter_dir = _adapters_dir(adapters_dir) / name
    if not timeout > 0:
        _fail(f"--timeout must be positive, got {timeout}")
    # Containers may leave files the harness user cannot remove; that must not
    # turn a finished suite into a crash.
    with tempfile.TemporaryDirectory(
        prefix="docularity-conformance-", ignore_cleanup_errors=True
    ) as scratch:
        try:
            result = conformance.run_conformance(
                adapter_dir, DockerRuntime(), work_dir=Path(scratch) / "work", timeout_s=timeout
            )
        except ContainerRuntimeError as exc:
            _fail(str(exc))
    sys.stdout.write(conformance.render_text(result))
    if not result.passed:
        raise typer.Exit(EXIT_NOT_OK)


# ---------------------------------------------------------------------------
# run, score, report, verify
# ---------------------------------------------------------------------------


@app.command("run")
def run(
    spec: Annotated[Path, typer.Argument(help="The run spec (run.yaml).")],
    run_dir: Annotated[
        Path | None,
        typer.Option(help="Run directory to create or resume. Default: runs/<run id>."),
    ] = None,
    adapters_dir: Annotated[
        Path | None, typer.Option(help="Directory holding the adapters. Default: <repo>/adapters.")
    ] = None,
    jobs: Annotated[int, typer.Option(help="Attempts to run at the same time.")] = 1,
) -> None:
    """Execute every engine on every document, each attempt in a fresh container."""

    def progress(record: AttemptRecord, done: int, total: int) -> None:
        typer.echo(
            f"[{done}/{total}] {record.engine} ({record.config}) {record.doc_id} "
            f"#{record.repetition}: {record.status} in {record.wall_ms:.0f} ms"
        )

    try:
        outcome = execute_run(
            spec,
            adapters_dir=_adapters_dir(adapters_dir),
            runtime=DockerRuntime(),
            run_dir=run_dir,
            jobs=jobs,
            repo=_harness(),
            progress=progress,
        )
    except (RunError, ContainerRuntimeError) as exc:
        _fail(str(exc))
    typer.echo(
        f"run {outcome.run_id}: {outcome.executed} attempt(s) executed, "
        f"{outcome.skipped} already recorded, {outcome.total} in total"
    )
    if outcome.adopted:
        typer.echo(
            f"{outcome.adopted} of the recorded attempt(s) had finished before an interruption "
            "and were completed from their evidence, not run again"
        )
    typer.echo(f"run directory: {outcome.run_dir}")
    if not outcome.complete:
        _fail("the run is not complete; run the same command again to resume", EXIT_NOT_OK)


#: The option of score, report and verify that says where the corpus is.
CorpusManifest = Annotated[
    Path | None,
    typer.Option(
        help="The corpus manifest (corpus.json). Default: the one the run recorded. "
        "It must have the hash the run spec pins."
    ),
]


#: The option of score and verify that says how many processes may score.
Jobs = Annotated[
    int | None,
    typer.Option(
        min=1,
        help="Processes that score at the same time. Default: one per processor. "
        "The scores do not depend on it.",
    ),
]


@app.command("score")
def score(
    run_dir: Annotated[Path, typer.Argument(help="A completed run directory.")],
    corpus_manifest: CorpusManifest = None,
    jobs: Jobs = None,
) -> None:
    """Score every attempt of a run against the ground truth."""
    try:
        outcome = score_run(
            run_dir,
            corpus_manifest=corpus_manifest,
            repo=_harness(),
            jobs=default_jobs() if jobs is None else jobs,
        )
    except ScoreError as exc:
        _fail(str(exc))
    except OSError as exc:
        _fail(f"could not write the scores: {exc}")
    typer.echo(
        f"scored {outcome.n_records} attempt(s), {outcome.n_failed} of them failed and score "
        "the worst value of every metric"
    )
    if outcome.unscorable:
        typer.echo(
            f"{outcome.n_unscorable} attempt(s) are unscorable and score the worst value of "
            "every metric: their output exceeds a published output limit "
            "(docs/adapter-contract.md)"
        )
        for item in outcome.unscorable:
            key = item.key
            typer.echo(
                f"  {key.engine}/{key.config}/{key.doc_id}/rep-{key.repetition}: {item.limit}"
            )
    # Decision D3: the oracle row, every document's reference rendering scored.
    # Each metric's best value is the registry's (question S15-Q4): 1.0, or 0.0 for a distance.
    short = [
        f"{record.doc_id} ({name} {score.value!r}, best {SCORERS[name].best!r})"
        for record in outcome.oracle
        for name, score in record.metrics.items()
        if score.value is not None and score.value != SCORERS[name].best
    ]
    if short:
        typer.echo(
            f"oracle: {len(short)} score(s) short of the metric's best value: {', '.join(short)}"
        )
    else:
        typer.echo(
            f"oracle: the reference rendering of all {len(outcome.oracle)} document(s) scores "
            "the best value of every metric that applies"
        )


@app.command("report")
def report(
    run_dir: Annotated[Path, typer.Argument(help="A scored run directory.")],
    corpus_manifest: CorpusManifest = None,
) -> None:
    """Write report.json and report.md for a scored run."""
    try:
        outcome = report_run(run_dir, corpus_manifest=corpus_manifest)
    except ReportError as exc:
        _fail(str(exc))
    except OSError as exc:
        _fail(f"could not write the report: {exc}")
    typer.echo(f"wrote {outcome.run_dir / 'report.md'}")
    typer.echo(f"wrote {outcome.run_dir / 'report.json'}")


@app.command("verify")
def verify(
    run_dir: Annotated[Path, typer.Argument(help="A run directory.")],
    corpus_manifest: CorpusManifest = None,
    adapters_dir: Annotated[
        Path | None,
        typer.Option(help="Directory holding the adapters. Default: those of the harness."),
    ] = None,
    sample_seed: Annotated[
        int | None,
        typer.Option(
            min=0,
            help="A seed of your own for the sample of attempts that are converted again "
            "(V11). Without one the sample follows from the run alone, so whoever made the "
            "run can know it.",
        ),
    ] = None,
    jobs: Jobs = None,
) -> None:
    """Run the integrity checks V1 to V12 on a run."""
    if not run_dir.is_dir():
        _fail(f"not a directory: {run_dir}")
    result = verify_run(
        run_dir,
        repo=_harness(),
        corpus_manifest=corpus_manifest,
        adapters_dir=adapters_dir,
        runtime=DockerRuntime(),
        sample_seed=sample_seed,
        jobs=default_jobs() if jobs is None else jobs,
        write=False,
        contain_crashes=True,
    )
    # The results are shown whether or not they can be stored.
    sys.stdout.write(render_text(result))
    try:
        write_verify_report(run_dir, result)
    except OSError as exc:
        _fail(f"could not write verify.json: {exc}")
    if not result.passed:
        raise typer.Exit(EXIT_NOT_OK)


# ---------------------------------------------------------------------------
# export
# ---------------------------------------------------------------------------


@export_app.command("eee")
def export_eee(
    run_dir: Annotated[Path, typer.Argument(help="A scored run directory.")],
    out: Annotated[
        Path | None,
        typer.Option(help="Directory to write the records into. Default: <run_dir>/eee."),
    ] = None,
    corpus_manifest: CorpusManifest = None,
) -> None:
    """Write the run as Every Eval Ever records, validated against the pinned schema first."""
    try:
        outcome = export_run(
            run_dir,
            schema_dir=eee_schema_dir(_repo()),
            out=out,
            corpus_manifest=corpus_manifest,
        )
    except InvalidExportError as exc:
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(EXIT_NOT_OK) from exc
    except ExportError as exc:
        _fail(str(exc))
    except OSError as exc:
        _fail(f"could not write the export: {exc}")
    export = outcome.export
    typer.echo(
        f"wrote {export.n_evaluations} evaluation(s) with {export.n_samples} per-sample "
        f"record(s) for {export.n_attempts} attempt(s), valid against Every Eval Ever "
        f"{EEE_SCHEMA_VERSION}"
    )
    typer.echo(f"output: {outcome.out_dir}")
