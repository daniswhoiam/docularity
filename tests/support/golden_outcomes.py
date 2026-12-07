"""A small run that shows every outcome an attempt can have, made without Docker (WP9; ADR 0033).

The S1 golden run has 2,400 attempts, every one ``ok``, one repetition and no ``unscorable``
output, so re-scoring it never reaches the scoring of a failure, the unscorable path, the
failure and unscorable rates or the averaging over repetitions (audit finding G3). This run
reaches all of them, and is frozen as ``golden/outcomes`` next to ``golden/s1.5``.

- **Corpus:** generated, seed :data:`SEED`, one tree of each of :data:`CATEGORIES` (so every
  metric applies somewhere), rendered by python-docx, which needs no container.
- **Engines** (:data:`ENGINES`), each attempt of which is pretended by
  :class:`support.fake_runtime.FakeRuntime`, by the document's category:

  ==============  ==========================================================================
  ``steady``      the reference rendering of the ground truth, everywhere
  ``erring``      reports an error on ``prose`` and ``tables-simple``, faithful otherwise
  ``stalling``    times out on ``footnotes``
  ``garbling``    writes bytes that are no result on ``header-footer`` and no result at all
                  on ``prose`` (both ``malformed``)
  ``declining``   reports ``tables-simple`` unsupported
  ``sprawling``   writes, on ``footnotes``, an output past a published output limit (tables
                  nested nine deep): ``ok`` for the runner, ``unscorable`` for ``score``
  ``empty``       the empty baseline of SPEC 3.7: nothing
  ``raw-text``    the raw-text baseline: the dump of ``adapters/raw-text/entrypoint.py``,
                  run in this process on the document the container would have been given
  ==============  ==========================================================================

  Each behaves the same in both repetitions, as engines declared deterministic must (V11).
- **Two repetitions**, all six metrics.

Nothing depends on chance or on the time of day: the runner's clock is fixed at
:data:`START`, the run token (which the runner otherwise draws at random) is :data:`TOKEN`,
the pretend runtime ticks a millisecond per call from a fixed epoch, and container ids are a
function of the container name. The harness is pinned to the checkout given (its commit and
the cleanliness of its work tree go into the receipt). What still depends on where and how the
run is built is recorded with it, as for any run: the run directory's absolute path (in the
mount sources of ``evidence.jsonl``), the host facts, and the interpreter and parser versions
of the scoring environment. Building twice from one checkout into one directory gives the same
bytes.

The run is scored, reported and verified with every check (V10 re-renders its python-docx
documents; V11 re-runs the sample on the same pretend runtime). A run that does not pass all
twelve is not returned.
"""

from __future__ import annotations

import importlib.util
from collections.abc import Callable, Mapping
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

from docularity.adapters.runtime import ContainerFacts, ContainerRequest
from docularity.canonical import sha256_text
from docularity.corpus.generator import generate_corpus
from docularity.report.build import report_run
from docularity.runner.layout import RunLayout, input_filename
from docularity.scoring.run import score_run
from support.factories import RunEnv, fixed_clock, write_adapter, write_run_spec
from support.fake_runtime import (
    Behavior,
    FakeBehavior,
    FakeRuntime,
    doc_of,
    engine_of,
    error_result,
    garbage_bytes,
    no_result,
    ok_markdown,
    timeout,
    unsupported_result,
)
from support.generated_run import reference_outputs
from support.pipeline import ALL_METRICS, TOO_DEEP_TABLES, ScoredRun

#: The repository, for the raw-text baseline's entrypoint.
REPOSITORY: Final = Path(__file__).resolve().parents[2]
RAW_TEXT_ENTRYPOINT: Final = REPOSITORY / "adapters" / "raw-text" / "entrypoint.py"

SEED: Final = 2026
CATEGORIES: Final = ("prose", "tables-simple", "header-footer", "footnotes")
PRODUCERS: Final = ("python-docx",)
ENGINES: Final = (
    "steady",
    "erring",
    "stalling",
    "garbling",
    "declining",
    "sprawling",
    "empty",
    "raw-text",
)
REPETITIONS: Final = 2
START: Final = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)
#: The run token, eight hexadecimal characters as ``run.json`` holds it.
TOKEN: Final = "0dc0e5ad"

#: What each engine does on a document of a category; faithful wherever nothing is named.
_OUTCOMES: Final[dict[str, dict[str, Callable[[], FakeBehavior]]]] = {
    "erring": {
        "prose": lambda: error_result("ConversionError", "could not read the document"),
        "tables-simple": lambda: error_result("ConversionError", "could not read the document"),
    },
    "stalling": {"footnotes": timeout},
    "garbling": {"header-footer": garbage_bytes, "prose": no_result},
    "declining": {"tables-simple": unsupported_result},
    "sprawling": {"footnotes": lambda: ok_markdown(TOO_DEEP_TABLES)},
}


def raw_text_dump() -> Callable[[Path], str]:
    """The ``dump`` function of the raw-text baseline's entrypoint, loaded from its file."""
    spec = importlib.util.spec_from_file_location("golden_raw_text_entrypoint", RAW_TEXT_ENTRYPOINT)
    if spec is None or spec.loader is None:  # pragma: no cover - the file is in the repository
        raise RuntimeError(f"cannot load {RAW_TEXT_ENTRYPOINT}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    dump: Callable[[Path], str] = module.dump
    return dump


def outcome_behavior(
    outputs: Mapping[str, str], categories: Mapping[str, str], dump: Callable[[Path], str]
) -> Behavior:
    """The behaviour of every engine of :data:`ENGINES`, by document (see the module doc)."""

    def behavior(request: ContainerRequest) -> FakeBehavior:
        engine = engine_of(request)
        doc_id = doc_of(request)
        if engine == "empty":
            return ok_markdown("")
        if engine == "raw-text":
            return ok_markdown(dump(request.input_dir / input_filename("docx")))
        special = _OUTCOMES.get(engine, {}).get(categories[doc_id])
        return special() if special is not None else ok_markdown(outputs[doc_id])

    return behavior


def fixed_container_id(request: ContainerRequest, facts: ContainerFacts) -> ContainerFacts:
    """A container id that depends on the container's name alone, not on what ran before."""
    return replace(facts, container_id=sha256_text(f"golden-outcomes:{request.name}"))


def write_adapters(directory: Path) -> Path:
    """The adapter descriptions of :data:`ENGINES` (fake images), written into ``directory``."""
    for name in ENGINES:
        write_adapter(directory, name)
    return directory


def build_outcomes_run(root: Path, *, repo: Path) -> ScoredRun:
    """Generate the corpus, execute, score, report and verify the run, all under ``root``.

    ``repo`` is the checkout the receipt pins the harness to. Raises ``RuntimeError`` naming
    every finding if ``verify`` does not pass all twelve checks.
    """
    corpus = generate_corpus(
        root / "corpus", seed=SEED, size=len(CATEGORIES), categories=CATEGORIES, producers=PRODUCERS
    )
    adapters = write_adapters(root / "adapters")
    spec = write_run_spec(
        root / "run.yaml", corpus, ENGINES, repetitions=REPETITIONS, metrics=ALL_METRICS
    )
    env = RunEnv(
        root=root,
        corpus=corpus,
        adapters_dir=adapters,
        spec_path=spec,
        runs_root=root / "runs",
        engines=ENGINES,
    )
    categories = {entry.id: entry.category for entry in corpus.manifest.documents}
    acting = outcome_behavior(reference_outputs(corpus), categories, raw_text_dump())
    outcome = env.execute(
        FakeRuntime(acting, facts_override=fixed_container_id),
        now=fixed_clock(START),
        token=lambda: TOKEN,
        repo=repo,
    )
    if not outcome.complete:  # pragma: no cover - the pretend runtime always completes
        raise RuntimeError("the run did not complete")
    score_run(outcome.run_dir, repo=repo)
    report_run(outcome.run_dir)
    run = ScoredRun(env=env, layout=RunLayout(outcome.run_dir), behavior=acting, repo=repo)
    report = run.verify(runtime=FakeRuntime(acting, facts_override=fixed_container_id), write=True)
    if not report.passed:
        findings = [
            f"{r.id}: {'; '.join(r.findings)}" for r in report.results if r.status != "pass"
        ]
        raise RuntimeError("verify does not pass the outcomes run:\n" + "\n".join(findings))
    return run
