"""Published JSON Schemas (``schemas/*.json``).

The pydantic models are the single source of truth. The files under ``schemas/``
are generated from them with ``python -m docularity.schemas`` and committed, so
adapter authors and annotators working in any language have a contract to
validate against. A test fails if the committed files drift from the models.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from docularity.adapters.contract import AdapterResult
from docularity.canonical import pretty_json
from docularity.corpus.manifest import Manifest
from docularity.corpus.tree import DocTree
from docularity.paths import repo_root
from docularity.runner.receipt import Receipt

_DIALECT = "https://json-schema.org/draft/2020-12/schema"

#: file name -> (model, title)
_PUBLISHED: dict[str, tuple[type[BaseModel], str]] = {
    "doctree.v1.json": (DocTree, "docularity canonical document tree, version 1"),
    "result.v1.json": (AdapterResult, "docularity adapter result, version 1"),
    "manifest.v1.json": (Manifest, "docularity corpus manifest, version 1"),
    "receipt.v1.json": (Receipt, "docularity run receipt, version 1"),
}


def schema_for(filename: str) -> dict[str, Any]:
    """The JSON Schema published under ``schemas/<filename>``."""
    model, title = _PUBLISHED[filename]
    schema = model.model_json_schema()
    schema["$schema"] = _DIALECT
    schema["$id"] = f"urn:docularity:schema:{filename.removesuffix('.json')}"
    schema["title"] = title
    return schema


def published_schemas() -> dict[str, str]:
    """File name -> exact file content for every published schema."""
    return {name: pretty_json(schema_for(name)) for name in _PUBLISHED}


def write_schemas(directory: Path) -> list[Path]:
    directory.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for name, content in published_schemas().items():
        target = directory / name
        target.write_text(content, encoding="utf-8")
        written.append(target)
    return written


def main() -> int:
    for path in write_schemas(repo_root() / "schemas"):
        print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
