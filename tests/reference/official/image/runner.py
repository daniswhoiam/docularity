"""Run the official TEDS and GriTS code on table pairs (S1.5 WP1).

This file is docularity's own. It runs inside the reference image built from the
``Dockerfile`` beside it, with Python 3.10, and never on the host: the official code and its
packages (among them ``distance``, GPL, and PyMuPDF, AGPL) exist only in that image.
``regenerate.py`` one directory up builds the image and runs it::

    python /opt/reference/runner.py --pairs /in/pairs.json --samples /in/samples --out /out

For every pair it calls PubTabNet's ``TEDS.evaluate(pred, true)``, once as constructed by
default and once with ``structure_only=True``, and table-transformer's
``grits_from_html(true, pred)``. When ``--samples`` holds PubTabNet's sample files it also
scores the 20 sample pairs, as the repository's ``batch_evaluate`` does, and the pair written
into ``demo.ipynb``; their tables are not written out, only their ids and scores.

A call that raises is recorded with the exception's type, its message and the lines of the
official files it passed through; what the official code prints and warns is recorded beside
its result. Nothing is estimated or computed here: every
value is what an official function returned.
"""

from __future__ import annotations

import argparse
import ast
import contextlib
import functools
import hashlib
import importlib
import io
import json
import math
import numbers
import platform
import sys
import traceback
import types
import warnings
from collections.abc import Callable, Mapping
from importlib import metadata
from pathlib import Path
from typing import Any, Protocol, cast

OFFICIAL = Path("/opt/official")
SOURCES = ("metric.py", "grits.py")
PACKAGES = ("apted", "Distance", "lxml", "numpy", "PyMuPDF", "tqdm")
GRITS_KEYS = (
    "grits_top",
    "grits_precision_top",
    "grits_recall_top",
    "grits_top_upper_bound",
    "grits_con",
    "grits_precision_con",
    "grits_recall_con",
    "grits_con_upper_bound",
)
OUTPUT = "runner_output.json"

Record = dict[str, object]


class Teds(Protocol):
    def evaluate(self, pred: str, true: str) -> object: ...


GritsFromHtml = Callable[[str, str], Mapping[str, object]]


def _placeholder_parallel() -> types.ModuleType:
    """A stand-in for PubTabNet's ``src/parallel.py``, which ``metric.py`` imports.

    Only ``TEDS.batch_evaluate`` with ``n_jobs > 1`` calls it; this runner calls ``evaluate``
    and never that path. The image holds no other file of the repository, so the import is
    satisfied by a module whose one function refuses to run.
    """

    def parallel_process(*args: object, **kwargs: object) -> object:
        raise RuntimeError("parallel_process is not part of the reference image")

    module = types.ModuleType("parallel")
    module.__dict__["parallel_process"] = parallel_process
    return module


def load_official() -> tuple[Callable[..., Teds], GritsFromHtml]:
    sys.path.insert(0, str(OFFICIAL))
    sys.modules.setdefault("parallel", _placeholder_parallel())
    metric = importlib.import_module("metric")
    grits = importlib.import_module("grits")
    return cast(Callable[..., Teds], metric.TEDS), cast(GritsFromHtml, grits.grits_from_html)


def _number(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise TypeError(f"the official code returned {type(value).__name__}, not a number")
    return float(value)


def _finite(value: float) -> float | str:
    return value if math.isfinite(value) else repr(value)


def official_frames(exc: BaseException) -> list[str]:
    """The frames of the traceback inside the official files, outermost first."""
    return [
        f"{Path(frame.filename).name}:{frame.lineno} in {frame.name}"
        for frame in traceback.extract_tb(exc.__traceback__)
        if Path(frame.filename).parent == OFFICIAL
    ]


def attempt(call: Callable[[], object], convert: Callable[[object], object]) -> Record:
    """Call an official function; its value, or the exception it raised, as found.

    The value is converted outside the ``try``: a value of an unexpected kind stops the run
    instead of being recorded as a failure of the official code.
    """
    printed = io.StringIO()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            with contextlib.redirect_stdout(printed):
                returned = call()
        except Exception as exc:  # the official code's failure is a fact to record
            outcome: Record = {
                "raised": type(exc).__name__,
                "message": str(exc),
                "where": official_frames(exc),
            }
        else:
            outcome = {"value": convert(returned)}
    if printed.getvalue():
        outcome["printed"] = printed.getvalue()
    if caught:
        outcome["warned"] = [f"{item.category.__name__}: {item.message}" for item in caught]
    return outcome


def teds_value(returned: object) -> object:
    return _finite(_number(returned))


def grits_value(returned: object) -> object:
    if not isinstance(returned, Mapping):
        raise TypeError(f"grits_from_html returned {type(returned).__name__}, not a mapping")
    metrics = cast(Mapping[str, object], returned)
    if tuple(metrics) != GRITS_KEYS:
        raise TypeError(f"grits_from_html returned the keys {list(metrics)}")
    return {key: _finite(_number(metrics[key])) for key in GRITS_KEYS}


def _text(record: Mapping[str, object], key: str) -> str:
    value = record[key]
    if not isinstance(value, str):
        raise TypeError(f"{key} is not a string")
    return value


def score_pairs(
    pairs: list[Mapping[str, object]], teds_class: Callable[..., Teds], grits: GritsFromHtml
) -> list[Record]:
    teds = teds_class()
    teds_s = teds_class(structure_only=True)
    results: list[Record] = []
    for pair in pairs:
        teds_form = cast(Mapping[str, object], pair["teds"])
        grits_form = cast(Mapping[str, object], pair["grits"])
        teds_pred, teds_true = _text(teds_form, "pred"), _text(teds_form, "true")
        grits_true, grits_pred = _text(grits_form, "true"), _text(grits_form, "pred")
        results.append(
            {
                "id": pair["id"],
                "teds": attempt(functools.partial(teds.evaluate, teds_pred, teds_true), teds_value),
                "teds_s": attempt(
                    functools.partial(teds_s.evaluate, teds_pred, teds_true), teds_value
                ),
                "grits": attempt(functools.partial(grits, grits_true, grits_pred), grits_value),
            }
        )
    return results


def demo_pair(notebook: Path) -> tuple[str, str]:
    """The ``pred`` and ``true`` strings assigned in the notebook's first code cell.

    Read as literals from the cell's source; nothing of the notebook is executed.
    """
    cells = cast(list[Mapping[str, Any]], json.loads(notebook.read_text("utf-8"))["cells"])
    for cell in cells:
        if cell["cell_type"] != "code":
            continue
        found: dict[str, str] = {}
        for node in ast.parse("".join(cell["source"])).body:
            if isinstance(node, ast.Assign) and len(node.targets) == 1:
                target = node.targets[0]
                value = node.value
                if isinstance(target, ast.Name) and isinstance(value, ast.Constant):
                    constant = cast(object, value.value)
                    if isinstance(constant, str):
                        found[target.id] = constant
        if "pred" in found and "true" in found:
            return found["pred"], found["true"]
    raise ValueError(f"{notebook}: no code cell assigns pred and true")


def score_samples(samples: Path, teds_class: Callable[..., Teds]) -> Record:
    true_json = cast(
        Mapping[str, Mapping[str, str]], json.loads((samples / "sample_gt.json").read_text("utf-8"))
    )
    pred_json = cast(
        Mapping[str, str], json.loads((samples / "sample_pred.json").read_text("utf-8"))
    )
    teds = teds_class()
    teds_s = teds_class(structure_only=True)
    scored: list[Record] = []
    # batch_evaluate scores the keys of the ground truth, in their order, with the
    # prediction's HTML or the empty string.
    for key in true_json:
        pred, true = pred_json.get(key, ""), true_json[key]["html"]
        scored.append(
            {
                "id": key,
                "teds": attempt(functools.partial(teds.evaluate, pred, true), teds_value),
                "teds_s": attempt(functools.partial(teds_s.evaluate, pred, true), teds_value),
            }
        )
    pred, true = demo_pair(samples / "demo.ipynb")
    demo: Record = {
        "teds": attempt(functools.partial(teds_class().evaluate, pred, true), teds_value),
        "teds_s": attempt(
            functools.partial(teds_class(structure_only=True).evaluate, pred, true), teds_value
        ),
    }
    return {"samples": scored, "demo": demo}


def environment() -> Record:
    lxml_etree: Any = importlib.import_module("lxml.etree")
    fitz: Any = importlib.import_module("fitz")
    distance: Any = importlib.import_module("distance")
    return {
        "python": platform.python_version(),
        "implementation": platform.python_implementation(),
        "machine": platform.machine(),
        "packages": {name: metadata.version(name) for name in PACKAGES},
        "libxml2": ".".join(str(part) for part in lxml_etree.LIBXML_VERSION),
        "mupdf": str(fitz.VersionFitz),
        "distance_levenshtein": str(distance.levenshtein.__module__),
        "sources": {
            name: hashlib.sha256(OFFICIAL.joinpath(name).read_bytes()).hexdigest()
            for name in SOURCES
        },
    }


def main(arguments: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Run the official TEDS and GriTS code")
    parser.add_argument("--pairs", type=Path, required=True)
    parser.add_argument("--samples", type=Path, default=None)
    parser.add_argument("--out", type=Path, required=True)
    options = parser.parse_args(arguments)

    pairs_file: Path = options.pairs
    samples: Path | None = options.samples
    out: Path = options.out

    teds_class, grits = load_official()
    document = json.loads(pairs_file.read_text("utf-8"))
    pairs = cast(list[Mapping[str, object]], document["pairs"])
    output: Record = {
        "environment": environment(),
        "pairs": score_pairs(pairs, teds_class, grits),
    }
    if samples is not None:
        output["pubtabnet"] = score_samples(samples, teds_class)
    target = out / OUTPUT
    target.write_text(json.dumps(output, indent=2, ensure_ascii=True) + "\n", encoding="ascii")
    print(f"wrote {target}: {len(pairs)} pairs")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
