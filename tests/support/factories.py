"""Small, valid on-disk fixtures: a corpus, adapters and run specs.

These write the files the runner reads without going through the generator, so
runner tests do not depend on it. Adapter and engine names are neutral
inventions (``alpha``, ``beta``); no real product is named here.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from docularity.adapters.build import build_inputs_revision
from docularity.adapters.contract import ADAPTER_FILENAME, AdapterSpec, load_adapter
from docularity.adapters.reproducible import BUILD_EPOCH, REVISION_LABEL, BuildSettings
from docularity.adapters.runtime import ContainerRuntime
from docularity.canonical import pretty_json, sha256_bytes, sha256_text
from docularity.corpus.manifest import (
    MANIFEST_FILENAME,
    LoadedManifest,
    Manifest,
    ManifestEntry,
    Provenance,
    load_manifest,
    write_manifest,
)
from docularity.corpus.tree import DocTree
from docularity.runner.attempts import AttemptKey, AttemptRecord
from docularity.runner.execute import Progress, RunOutcome, execute_run, new_run_token
from docularity.versions import GENERATOR_VERSION, POLICY_VERSION
from support.fake_runtime import FAKE_BUILD_INPUTS

#: Repository prefix of every fake adapter image.
FAKE_REPOSITORY_PREFIX = "docularity-test"


def fake_digest(seed: str) -> str:
    return "sha256:" + sha256_text(f"fake-digest:{seed}")


def pinned_reference(name: str, seed: str | None = None) -> str:
    """A ``repo@sha256:...`` reference for adapter ``name`` with a fake digest."""
    return f"{FAKE_REPOSITORY_PREFIX}/{name}@{fake_digest(seed if seed is not None else name)}"


def doc_tree(doc_id: str) -> DocTree:
    """One heading and two paragraphs, with text that differs per document."""
    return DocTree.model_validate(
        {
            "schema_version": "1",
            "blocks": [
                {
                    "type": "heading",
                    "level": 1,
                    "inlines": [{"type": "text", "text": f"Title of {doc_id}"}],
                },
                {
                    "type": "paragraph",
                    "inlines": [{"type": "text", "text": f"First paragraph of {doc_id}."}],
                },
                {
                    "type": "paragraph",
                    "inlines": [{"type": "text", "text": f"Second paragraph of {doc_id}."}],
                },
            ],
        }
    )


def write_corpus(
    root: Path,
    docs: int | Sequence[tuple[str, str]] = 3,
    *,
    trees: Callable[[str], DocTree] | None = None,
) -> LoadedManifest:
    """Write a small valid corpus under ``root`` and return its loaded manifest.

    ``docs`` is a count (ids ``doc-000``..., category ``prose``) or explicit
    ``(doc_id, category)`` pairs. The ``.docx`` files are arbitrary small bytes:
    the runner only copies and hashes them. ``trees`` gives each document's
    ground truth (by default :func:`doc_tree`).
    """
    pairs = [(f"doc-{i:03d}", "prose") for i in range(docs)] if isinstance(docs, int) else docs
    entries: list[ManifestEntry] = []
    for index, (doc_id, category) in enumerate(pairs):
        doc_rel = f"documents/{doc_id}.docx"
        gt_rel = f"ground-truth/{doc_id}.json"
        data = f"not really a docx: {doc_id}\n".encode()
        gt_text = pretty_json((trees or doc_tree)(doc_id))
        (root / "documents").mkdir(parents=True, exist_ok=True)
        (root / "ground-truth").mkdir(parents=True, exist_ok=True)
        (root / doc_rel).write_bytes(data)
        (root / gt_rel).write_text(gt_text, encoding="utf-8")
        entries.append(
            ManifestEntry(
                id=doc_id,
                path=doc_rel,
                sha256=sha256_bytes(data),
                format="docx",
                license="MIT",
                category=category,
                tags=(),
                gt_path=gt_rel,
                gt_sha256=sha256_text(gt_text),
                provenance=Provenance(
                    producer="test-factory",
                    producer_version="1",
                    generator_version=GENERATOR_VERSION,
                    seed=index,
                    policy_version=POLICY_VERSION,
                ),
            )
        )
    manifest_path = root / MANIFEST_FILENAME
    write_manifest(manifest_path, Manifest(schema_version="1", documents=tuple(entries)))
    return load_manifest(manifest_path)


def adapter_yaml(
    name: str,
    *,
    image: str,
    nondeterministic: bool = False,
    supports: Sequence[str] = ("docx",),
    configs: Sequence[str] = ("default",),
) -> str:
    """The text of a valid ``adapter.yaml``, with a comment so byte preservation shows."""
    lines = [
        f"# Adapter description for the invented test engine {name}.",
        f"name: {name}",
        f"engine: {name}-engine",
        'engine_version: "1.0"',
        f"image: {image}",
        "configs:",
    ]
    for config in configs:
        lines += [f"  {config}:", f"    description: {json.dumps(f'Config {config}.')}"]
    lines.append("supports:")
    lines += [f"  - {doc_format}" for doc_format in supports]
    lines += [
        f"nondeterministic: {'true' if nondeterministic else 'false'}",
        "license: MIT",
        "maintainers:",
        "  - test-suite",
    ]
    return "\n".join(lines) + "\n"


def write_build_inputs(adapter_dir: Path) -> None:
    """Write :data:`FAKE_BUILD_INPUTS` into ``adapter_dir``: the files of a fake image.

    A fake image carries the ``revision`` label of exactly these files
    (:func:`support.fake_runtime.fake_image`), so the runner's check that a
    pinned image was built from the adapter's current files (question Q104)
    passes until a test edits them.
    """
    for path, data in FAKE_BUILD_INPUTS.items():
        (adapter_dir / path).write_bytes(data)


def revision_labelled(directory: Path) -> BuildSettings:
    """Build settings for a test image: labelled with the revision of ``directory``'s inputs.

    The Docker tests build tiny images from unpinned base images, which the
    reproducible build path refuses. A plain build would carry no ``revision``
    label, and the runner and conformance check C2 would refuse such an image
    (question Q104). So the test images are built with these settings: the
    reproducible build flags plus exactly the label the harness computes for
    the directory's build inputs, as a real build would set it.
    """
    return BuildSettings(
        source_date_epoch=BUILD_EPOCH,
        labels={REVISION_LABEL: build_inputs_revision(directory)},
    )


def write_adapter(
    adapters_dir: Path,
    name: str,
    *,
    image: str | None = None,
    nondeterministic: bool = False,
    supports: Sequence[str] = ("docx",),
    configs: Sequence[str] = ("default",),
) -> AdapterSpec:
    """Write ``<adapters_dir>/<name>/adapter.yaml``, pinned to a fake digest by default.

    The directory also gets the build inputs every fake image claims to be
    built from (:func:`write_build_inputs`).
    """
    adapter_dir = adapters_dir / name
    adapter_dir.mkdir(parents=True, exist_ok=True)
    write_build_inputs(adapter_dir)
    (adapter_dir / ADAPTER_FILENAME).write_text(
        adapter_yaml(
            name,
            image=image if image is not None else pinned_reference(name),
            nondeterministic=nondeterministic,
            supports=supports,
            configs=configs,
        ),
        encoding="utf-8",
    )
    return load_adapter(adapter_dir)


def write_run_spec(
    path: Path,
    manifest: LoadedManifest,
    engines: Sequence[str | tuple[str, str]],
    *,
    repetitions: int = 1,
    timeout_s: float = 60,
    metrics: Sequence[str] = ("text_f1",),
    corpus_sha256: str | None = None,
) -> Path:
    """Write a run spec at ``path`` that pins ``manifest``.

    ``engines`` are adapter names (config ``default``) or ``(adapter, config)``.
    ``corpus_sha256`` overrides the pinned manifest hash.
    """
    relative = Path(os.path.relpath(manifest.path, path.parent.resolve())).as_posix()
    lines = [
        'spec_version: "0.3"',
        "corpus:",
        f"  manifest: {json.dumps(relative)}",
        f"  sha256: {json.dumps(corpus_sha256 if corpus_sha256 is not None else manifest.sha256)}",
        "engines:",
    ]
    for engine in engines:
        adapter, config = (engine, "default") if isinstance(engine, str) else engine
        lines += [f"  - adapter: {adapter}", f"    config: {config}"]
    lines += [f"timeout_s: {timeout_s:g}", f"repetitions: {repetitions}", "metrics:"]
    lines += [f"  - {metric}" for metric in metrics]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


# --------------------------------------------------------------------------
# A complete runnable environment: corpus + adapters + run spec
# --------------------------------------------------------------------------

#: The start time every runner test uses unless it needs another one.
FIXED_START = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)

type EngineSpec = str | tuple[str, str]


def fixed_clock(moment: datetime = FIXED_START) -> Callable[[], datetime]:
    return lambda: moment


@dataclass(frozen=True)
class RunEnv:
    root: Path
    corpus: LoadedManifest
    adapters_dir: Path
    spec_path: Path
    runs_root: Path
    engines: tuple[EngineSpec, ...]

    def execute(
        self,
        runtime: ContainerRuntime,
        *,
        run_dir: Path | None = None,
        jobs: int = 1,
        now: Callable[[], datetime] | None = None,
        progress: Progress | None = None,
        repo: Path | None = None,
        token: Callable[[], str] | None = None,
    ) -> RunOutcome:
        """Execute the run. ``repo`` is the checkout the receipt pins the harness to.

        The clock is fixed unless ``now`` is given. The run token is drawn as the
        runner draws it, at random, unless ``token`` gives it: a test that names
        containers passes one, and two executions never share one by accident.
        """
        return execute_run(
            self.spec_path,
            adapters_dir=self.adapters_dir,
            runtime=runtime,
            run_dir=run_dir,
            runs_root=self.runs_root,
            jobs=jobs,
            now=now if now is not None else fixed_clock(),
            token=token if token is not None else new_run_token,
            progress=progress,
            repo=repo,
        )

    def only_run_dir(self) -> Path:
        """The single run directory under ``runs_root``."""
        children = sorted(self.runs_root.iterdir())
        if len(children) != 1:
            raise AssertionError(f"expected one run directory, found {children}")
        return children[0]


def make_run_env(
    root: Path,
    *,
    docs: int | Sequence[tuple[str, str]] = 3,
    engines: Sequence[EngineSpec] = ("alpha",),
    repetitions: int = 1,
    timeout_s: float = 60,
    metrics: Sequence[str] = ("text_f1",),
    trees: Callable[[str], DocTree] | None = None,
) -> RunEnv:
    """Corpus, one adapter per engine (declaring every config used) and a run spec."""
    corpus = write_corpus(root / "corpus", docs, trees=trees)
    adapters_dir = root / "adapters"
    configs: dict[str, list[str]] = {}
    for engine in engines:
        adapter, config = (engine, "default") if isinstance(engine, str) else engine
        configs.setdefault(adapter, ["default"])
        if config not in configs[adapter]:
            configs[adapter].append(config)
    for adapter, declared in configs.items():
        write_adapter(adapters_dir, adapter, configs=declared)
    spec_path = write_run_spec(
        root / "run.yaml",
        corpus,
        engines,
        repetitions=repetitions,
        timeout_s=timeout_s,
        metrics=metrics,
    )
    return RunEnv(
        root=root,
        corpus=corpus,
        adapters_dir=adapters_dir,
        spec_path=spec_path,
        runs_root=root / "runs",
        engines=tuple(engines),
    )


def lines(path: Path) -> list[bytes]:
    """The lines of a JSON Lines file, newline included; [] if it does not exist."""
    if not path.exists():
        return []
    return path.read_bytes().splitlines(keepends=True)


def attempt_keys(records: Sequence[AttemptRecord]) -> list[AttemptKey]:
    return [record.key for record in records]
