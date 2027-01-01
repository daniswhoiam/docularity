# Instructions for coding agents

Read [`CONTRIBUTING.md`](CONTRIBUTING.md) first. It has the rules every change follows and the commands that check a change. This file adds only what an agent needs on top.

## Commands

```sh
uv sync
uv run ruff check . && uv run ruff format --check .
uv run pyright
uv run pytest -n 8 -m "not docker"    # the fast path; CI runs the same
uv run pytest -m docker               # builds and starts containers; one process, slow
```

## Always

- Keep `src/docularity/` free of engine names and engine-specific branches. Engine knowledge lives only in `adapters/<name>/`.
- Seed anything random. The same inputs must give the same bytes.
- Write the test first for a scorer or a `verify` check. A check needs a test that breaks a run and expects the check to fire.
- Say which papers, documentation or other projects' code you read for a change.

## Never

- Never weaken, skip or delete a failing check or test to make a change pass. Report the failure instead.
- Never drop a document, an attempt or a failure from a result. Never change an engine's `default` config away from its documented default usage, never leave its default row out, and never run other settings unless their source is named and they are committed.
- Never copy, port or adapt code from other benchmark harnesses or metric implementations.
- Never commit generated corpora or run outputs (`corpus/`, `runs/`).
- Never put prompts, conversation history or the steps you took into code comments, commit messages or pull request text. Write what the code does and why.

## Stop and ask

Stop and ask the person you work for before you change the representation policy, a schema in `schemas/`, the adapter contract, a metric's definition or aggregation, or what a `verify` check accepts. `CONTRIBUTING.md` lists these under "Changes that need an issue first".
