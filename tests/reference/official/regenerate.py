"""Regenerate the official reference values of the table metrics (S1.5 WP1).

Run from the repository root, with Docker running and about 1 GB of free disk::

    .venv/bin/python tests/reference/official/fetch_samples.py
    .venv/bin/python tests/reference/official/write_pairs.py
    .venv/bin/python tests/reference/official/regenerate.py

Builds the reference image from ``image/`` without the cache (the flags of ADR 0026), runs it
once with ``--network none``, a read-only root filesystem and a tmpfs at ``/tmp``, with
``pairs.json`` and the cached PubTabNet files mounted read-only, and writes
``official_values.json`` and ``pubtabnet_samples.json`` from what the container wrote. Every
value in them was returned by an official function inside the container; this script only
arranges them, adds the provenance, and puts each sample score beside the one the notebook
shows. Afterwards remove the image and prune the build cache::

    docker image rm docularity-reference-official:wp1
    docker builder prune -f

Nothing here is part of the test suite.
"""

from __future__ import annotations

import argparse
import ast
import datetime
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any, cast

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "tests")]

from reference.official.fetch_samples import CACHE, COMMIT, FILES, REPOSITORY  # noqa: E402
from reference.official.fetch_samples import problems as cache_problems  # noqa: E402

HERE = Path(__file__).resolve().parent
IMAGE_DIR = HERE / "image"
DOCKERFILE = IMAGE_DIR / "Dockerfile"
PAIRS = HERE / "pairs.json"
VALUES = HERE / "official_values.json"
SAMPLES = HERE / "pubtabnet_samples.json"
TAG = "docularity-reference-official:wp1"

BUILD = [
    "build",
    "--provenance=false",
    "--sbom=false",
    "--no-cache",
    "--build-arg",
    "SOURCE_DATE_EPOCH=0",
    "--output",
    f"type=image,name={TAG},rewrite-timestamp=true,unpack=false,compatibility-version=30",
]
RUN = ["run", "--rm", "--pull", "never", "--network", "none", "--read-only", "--tmpfs", "/tmp"]

SOURCES = (
    {
        "metric": "TEDS and TEDS-S",
        "repository": REPOSITORY,
        "commit": COMMIT,
        "path": "src/metric.py",
        "licence": "Apache-2.0",
        "called": (
            "TEDS().evaluate(pred, true) for teds; "
            "TEDS(structure_only=True).evaluate(pred, true) for teds_s"
        ),
    },
    {
        "metric": "GriTS-Con and GriTS-Top",
        "repository": "https://github.com/microsoft/table-transformer",
        "commit": "16d124f616109746b7785f03085100f1f6247575",
        "path": "src/grits.py",
        "licence": "MIT",
        "called": "grits_from_html(true, pred)",
    },
)

Record = dict[str, Any]


def docker(arguments: list[str], *, capture: bool = True) -> str:
    completed = subprocess.run(
        ["docker", *arguments], check=False, capture_output=capture, text=True
    )
    if completed.returncode != 0:
        detail = completed.stderr if capture else ""
        raise SystemExit(f"docker {arguments[0]} failed ({completed.returncode}): {detail}")
    return completed.stdout if capture else ""


def dockerfile_pins() -> tuple[str, dict[str, str]]:
    """The base image reference and each fetched file's SHA-256, as the Dockerfile pins them."""
    text = DOCKERFILE.read_text("utf-8")
    base = re.search(r"^FROM (\S+@sha256:[0-9a-f]{64})$", text, re.MULTILINE)
    if base is None:
        raise SystemExit(f"{DOCKERFILE}: no FROM pinned by digest")
    checksums = re.findall(
        r"--checksum=sha256:([0-9a-f]{64}) \\\n\s+(\S+) \\\n\s+/opt/official/(\S+)", text
    )
    return base.group(1), {name: digest for digest, _url, name in checksums}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_container(work: Path) -> Record:
    inputs, outputs = work / "in", work / "out"
    (inputs / "samples").mkdir(parents=True)
    outputs.mkdir()
    shutil.copyfile(PAIRS, inputs / "pairs.json")
    for name in FILES:
        shutil.copyfile(CACHE / name, inputs / "samples" / name)
    for path in [*inputs.rglob("*")]:
        path.chmod(0o755 if path.is_dir() else 0o444)
    inputs.chmod(0o755)
    outputs.chmod(0o777)
    docker(
        [
            *RUN,
            "-v",
            f"{inputs}:/in:ro",
            "-v",
            f"{outputs}:/out",
            TAG,
            "--pairs",
            "/in/pairs.json",
            "--samples",
            "/in/samples",
            "--out",
            "/out",
        ],
        capture=False,
    )
    return cast(Record, json.loads((outputs / "runner_output.json").read_text("utf-8")))


def notebook_scores(notebook: Path) -> tuple[dict[str, float], float]:
    """The scores the notebook's saved output shows: the batch's 20 and the single pair's."""
    cells = cast(list[Record], json.loads(notebook.read_text("utf-8"))["cells"])
    batch: dict[str, float] | None = None
    single: float | None = None
    for cell in cells:
        for output in cast(list[Record], cell.get("outputs", [])):
            text = "".join(cast(list[str], output.get("text", [])))
            if text.startswith("{"):
                batch = cast(dict[str, float], ast.literal_eval(text))
            found = re.fullmatch(r"TEDS score: (\S+)\n", text)
            if found is not None:
                single = float(found.group(1))
    if batch is None or single is None:
        raise SystemExit(f"{notebook}: the saved scores were not found")
    return batch, single


def beside(published: float, scored: Mapping[str, Any]) -> Record:
    """The notebook's score, the container's two scores, and whether they agree."""
    container = {metric: scored[metric] for metric in ("teds", "teds_s")}
    entry: Record = {"notebook": published, "container": container}
    teds = cast(Mapping[str, Any], container["teds"])
    if "value" in teds:
        value = cast(float, teds["value"])
        entry["equal"] = value == published
        entry["difference"] = value - published
    else:
        entry["equal"] = False
    return entry


def main(arguments: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Regenerate the official reference values")
    parser.add_argument(
        "--date",
        default=datetime.datetime.now(datetime.UTC).date().isoformat(),
        help="the date recorded as the run's date (default: today, UTC)",
    )
    options = parser.parse_args(arguments)
    date: str = options.date

    missing = cache_problems()
    if missing:
        print("\n".join(missing), file=sys.stderr)
        print("run tests/reference/official/fetch_samples.py first", file=sys.stderr)
        return 1
    base, pinned = dockerfile_pins()
    if set(pinned) != {"metric.py", "grits.py"}:
        raise SystemExit(f"{DOCKERFILE}: expected checksums for metric.py and grits.py")

    docker([*BUILD, str(IMAGE_DIR)], capture=False)
    image_id = docker(["image", "inspect", "--format", "{{.Id}}", TAG]).strip()
    platform = docker(["image", "inspect", "--format", "{{.Os}}/{{.Architecture}}", TAG]).strip()
    server = docker(["version", "--format", "{{.Server.Version}}"]).strip()
    with tempfile.TemporaryDirectory(prefix="docularity-reference-") as work:
        output = run_container(Path(work))

    environment = cast(Record, output["environment"])
    if environment["sources"] != pinned:
        raise SystemExit(f"the image's sources {environment['sources']} are not {pinned}")
    image: Record = {
        "dockerfile": "tests/reference/official/image/Dockerfile",
        "base": base,
        "tag": TAG,
        "id": image_id,
        "platform": platform,
        "docker": server,
        "build": "docker " + " ".join(BUILD) + " tests/reference/official/image",
        "run": "docker " + " ".join(RUN) + " -v <in>:/in:ro -v <out>:/out " + TAG,
    }
    sources = [
        {**source, "sha256": pinned[str(source["path"]).removeprefix("src/")]} for source in SOURCES
    ]
    provenance: Record = {
        "date": date,
        "sources": sources,
        "image": image,
        "environment": environment,
        "runner": "tests/reference/official/image/runner.py",
    }

    values: Record = {
        "about": (
            "Values the official TEDS and GriTS code returned for the pairs of pairs.json "
            "(S1.5 WP1). Each result is {value}, or {raised, message} where the call raised; "
            "printed and warned hold what the call printed or warned. See README.md."
        ),
        "pairs": {"file": "pairs.json", "sha256": sha256(PAIRS)},
        "provenance": provenance,
        "values": output["pairs"],
    }
    write(VALUES, values)

    batch, single = notebook_scores(CACHE / "demo.ipynb")
    scored = cast(Record, output["pubtabnet"])
    by_id = {str(entry["id"]): entry for entry in cast(list[Record], scored["samples"])}
    if set(by_id) != set(batch):
        raise SystemExit("the notebook's sample ids are not the sample files' ids")
    samples = [{"id": key, **beside(batch[key], by_id[key])} for key in sorted(batch)]
    demo = beside(single, cast(Record, scored["demo"]))
    compared = [*samples, demo]
    differences = [
        abs(cast(float, entry["difference"])) for entry in compared if "difference" in entry
    ]
    document: Record = {
        "about": (
            "PubTabNet's 20 sample pairs and the pair of its demo notebook: the scores the "
            "notebook's saved output shows, and what the official code returns for them in the "
            "reference image (S1.5 WP1). The tables are not committed; fetch_samples.py "
            "downloads them. See README.md."
        ),
        "repository": REPOSITORY,
        "commit": COMMIT,
        "files": [{"path": f"src/{name}", "sha256": digest} for name, digest in FILES.items()],
        "notebook": (
            "src/demo.ipynb: 'samples' are the saved output of the cell that runs "
            "TEDS(n_jobs=4).batch_evaluate on the two sample files; 'demo' is the saved "
            "output of TEDS().evaluate(pred, true) on the pair written into its first code cell"
        ),
        "provenance": {"date": date, "image": image, "environment": environment},
        "agreement": {
            "compared": len(compared),
            "equal": sum(1 for entry in compared if entry["equal"]),
            "largest_difference": max(differences) if differences else None,
        },
        "samples": samples,
        "demo": demo,
    }
    write(SAMPLES, document)
    agreement = cast(Record, document["agreement"])
    print(f"wrote {VALUES} and {SAMPLES}")
    print(f"notebook agreement: {agreement['equal']} of {agreement['compared']} equal")
    return 0


def write(path: Path, document: Record) -> None:
    path.write_text(json.dumps(document, indent=2, ensure_ascii=True) + "\n", encoding="ascii")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
