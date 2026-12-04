"""Where things live inside a run directory.

::

    <run_dir>/
      run.yaml         exact copy of the run spec that was executed
      run.json         run identity and where the corpus and adapters were found
      attempts.jsonl   one record per attempt (append-only)
      evidence.jsonl   one container evidence record per attempt (append-only)
      receipt.json     everything the result is pinned to
      inputs/<doc_id>/input.<format>
      outputs/<engine>/<config>/<doc_id>/rep-<n>/result.json
      scores.jsonl     one score record per attempt (written by `score`)
      oracle.jsonl     one score record per document for the oracle row (written by
                       `score`; decision D3, question Q119)
      report.json      report data (written by `report`)
      report.md        the same report for people
      verify.json      outcome of the last `verify`
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from docularity.runner.attempts import AttemptKey
from docularity.runner.receipt import HarnessVersion

RESULT_FILENAME = "result.json"


class RunState(BaseModel):
    """``run.json``: the identity of a run and the locations it depends on.

    Paths are stored relative to the run directory so that a checkout can be
    moved as a whole.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    run_id: Annotated[str, Field(min_length=1)]
    token: Annotated[str, Field(pattern=r"^[0-9a-f]{8}$")]
    """Drawn at random when the run starts (:func:`docularity.runner.execute.new_run_token`)
    and part of the name of every container of the run. Two executions of one run
    spec started within the same second share a run id; the token tells their
    containers, and so their records, apart."""
    corpus_manifest: str
    adapters_dir: str
    created_at: str
    harness: HarnessVersion
    """The harness that started the run. A run is executed by exactly one version
    of the harness, so resuming with another one is refused."""


@dataclass(frozen=True)
class RunLayout:
    root: Path

    @property
    def spec(self) -> Path:
        return self.root / "run.yaml"

    @property
    def state(self) -> Path:
        return self.root / "run.json"

    @property
    def lock(self) -> Path:
        return self.root / ".lock"

    @property
    def attempts(self) -> Path:
        return self.root / "attempts.jsonl"

    @property
    def evidence(self) -> Path:
        return self.root / "evidence.jsonl"

    @property
    def receipt(self) -> Path:
        return self.root / "receipt.json"

    @property
    def scores(self) -> Path:
        return self.root / "scores.jsonl"

    @property
    def oracle(self) -> Path:
        """The oracle row's score records (decision D3, question Q119)."""
        return self.root / "oracle.jsonl"

    @property
    def report_json(self) -> Path:
        return self.root / "report.json"

    @property
    def report_md(self) -> Path:
        return self.root / "report.md"

    @property
    def verify_json(self) -> Path:
        return self.root / "verify.json"

    @property
    def inputs(self) -> Path:
        return self.root / "inputs"

    @property
    def outputs(self) -> Path:
        return self.root / "outputs"

    def input_dir(self, doc_id: str) -> Path:
        return self.inputs / doc_id

    def output_dir(self, key: AttemptKey) -> Path:
        return self.outputs / key.engine / key.config / key.doc_id / f"rep-{key.repetition}"

    def result_file(self, key: AttemptKey) -> Path:
        return self.output_dir(key) / RESULT_FILENAME

    def relative(self, path: Path) -> str:
        """``path`` as a POSIX string relative to the run directory."""
        return Path(os.path.relpath(path, self.root)).as_posix()

    def resolve(self, relative: str) -> Path:
        return (self.root / relative).resolve()


def input_filename(doc_format: str) -> str:
    """The neutral name a document gets inside ``/in``.

    Engines see ``input.<format>`` rather than the corpus id, so a document's
    category never leaks through its file name.
    """
    return f"input.{doc_format}"
