<!-- Thank you. CONTRIBUTING.md has the rules and the commands; this is the short version. -->

## What this changes and why

<!-- One topic per pull request. Link the issue if there is one. -->

## Checks

- [ ] `uv run ruff check . && uv run ruff format --check .`, `uv run pyright` and `uv run pytest -n 8 -m "not docker"` pass.
- [ ] If this touches `adapters/`, the runner or the corpus producers: `uv run pytest -m docker` passes locally (CI does not run it yet).
- [ ] No engine is named or special-cased under `src/docularity/`.
- [ ] No integrity check, test or bound was relaxed to make this pass.
- [ ] For an adapter: the `default` config is the engine's documented default usage, with its source cited, and `docularity adapter test <name>` ends with "conformance passed".

## Sources read

<!-- Papers, documentation or other projects' code you read for this change. Reading is fine; copying code is not. -->
