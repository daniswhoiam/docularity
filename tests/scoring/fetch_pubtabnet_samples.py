"""Download PubTabNet's sample tables and demo notebook into the git-ignored cache (ADR 0039).

Run from the repository root::

    .venv/bin/python tests/scoring/fetch_pubtabnet_samples.py

Each file is taken from github.com/ibm-aur-nlp/PubTabNet at the pinned commit
(:data:`support.pubtabnet_samples.COMMIT`) and kept only if its SHA-256 is the pinned
one. The files are not committed (their tables come from PubMed Central articles
under mixed terms); ``tests/scoring/test_teds_official_values.py`` reads them from the
cache and is skipped while they are missing. Nothing here is part of the test suite.
"""

from __future__ import annotations

import hashlib
import http.client
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "src")]

from support.pubtabnet_samples import (  # noqa: E402
    CACHE,
    COMMIT,
    FILES,
    SOURCE_DIRECTORY,
    missing_files,
)

_BASE = f"https://raw.githubusercontent.com/ibm-aur-nlp/PubTabNet/{COMMIT}/{SOURCE_DIRECTORY}"
#: The largest file is about 32 KB; anything much larger is not the pinned file.
_MAX_BYTES = 1_000_000


def fetch(name: str, digest: str) -> str | None:
    """Download one file into the cache; return why it was not kept, or None."""
    with urllib.request.urlopen(f"{_BASE}/{name}", timeout=60) as response:
        declared = int(response.headers.get("Content-Length", "0"))
        if declared > _MAX_BYTES:
            return f"{name}: {declared} bytes declared, more than {_MAX_BYTES}"
        try:
            data = response.read()
        except http.client.IncompleteRead as exc:
            return f"{name}: the connection closed after {len(exc.partial)} bytes; run again"
    got = hashlib.sha256(data).hexdigest()
    if got != digest:
        return f"{name}: SHA-256 {got}, expected {digest}"
    partial = CACHE / f".{name}.partial"
    partial.write_bytes(data)
    partial.replace(CACHE / name)
    return None


def main() -> int:
    CACHE.mkdir(parents=True, exist_ok=True)
    problems = [
        problem for name in missing_files() if (problem := fetch(name, FILES[name])) is not None
    ]
    for problem in problems:
        print(f"not kept: {problem}", file=sys.stderr)
    if not problems:
        print(f"{len(FILES)} files in {CACHE}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
