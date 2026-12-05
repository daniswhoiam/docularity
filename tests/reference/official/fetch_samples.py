"""Fetch PubTabNet's sample files into the git-ignored cache and check them (S1.5 WP1).

Run from the repository root::

    .venv/bin/python tests/reference/official/fetch_samples.py

Downloads ``sample_gt.json``, ``sample_pred.json`` and ``demo.ipynb`` from PubTabNet's
``src/`` at the pinned commit into ``tests/reference/official/cache/``, which git ignores, and
refuses any file whose SHA-256 is not the one below. A file already in the cache with the right
hash is kept. The tables in these files come from PubMed Central articles under mixed terms, so
they are not committed; ``pubtabnet_samples.json`` holds their ids and scores only.

Nothing here is part of the test suite, and nothing here runs the official code.
"""

from __future__ import annotations

import hashlib
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
CACHE = HERE / "cache"

REPOSITORY = "https://github.com/ibm-aur-nlp/PubTabNet"
COMMIT = "8ffde9024bd331f5a61c3c549fdf30dd3c3e43a5"
RAW = f"https://raw.githubusercontent.com/ibm-aur-nlp/PubTabNet/{COMMIT}/src/"

# SHA-256 of each file at the commit above, read 2026-12-05. Each download was also checked
# against the git blob id GitHub lists for the file at that commit.
FILES = {
    "sample_gt.json": "22d72df4640037f21f75440644a5deee621f129c3aab7adcc43713db731476ce",
    "sample_pred.json": "64b1658bc1396141554ba081a0f6de5de27eae8cfde603420dec2f58d91f3dce",
    "demo.ipynb": "ac76eebbc732bb300571bd68c3fe146aa1d86a22927dbba902671c4c94e69568",
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def problems(cache: Path = CACHE) -> list[str]:
    """Each file of the cache that is missing or not the pinned file, as one line."""
    found: list[str] = []
    for name, expected in FILES.items():
        path = cache / name
        if not path.is_file():
            found.append(f"{path}: missing")
        elif sha256(path) != expected:
            found.append(f"{path}: SHA-256 {sha256(path)}, expected {expected}")
    return found


def fetch(cache: Path = CACHE) -> None:
    cache.mkdir(exist_ok=True)
    for name, expected in FILES.items():
        path = cache / name
        if path.is_file() and sha256(path) == expected:
            continue
        with urllib.request.urlopen(RAW + name, timeout=60) as response:
            data: bytes = response.read()
        actual = hashlib.sha256(data).hexdigest()
        if actual != expected:
            raise SystemExit(f"{RAW + name}: SHA-256 {actual}, expected {expected}; not saved")
        partial = path.with_suffix(path.suffix + ".partial")
        partial.write_bytes(data)
        partial.replace(path)
        print(f"fetched {path}")


def main() -> int:
    fetch()
    remaining = problems()
    for line in remaining:
        print(line, file=sys.stderr)
    if not remaining:
        print(f"{len(FILES)} files in {CACHE}, each with its pinned SHA-256")
    return 1 if remaining else 0


if __name__ == "__main__":
    sys.exit(main())
