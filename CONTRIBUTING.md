# Contributing to docularity

Contributions are welcome. The ones that help most right now:

- **An adapter for an engine** docularity does not run yet. [`docs/adding-an-engine.md`](docs/adding-an-engine.md) describes it step by step.
- **A correction to an adapter.** If an engine is not run the way its own documentation says, open an "engine is run or represented wrongly" issue. Maintainers of an engine are especially welcome to review its adapter and to own it.
- **A wrong score or a gap in a check**: an output that is scored incorrectly, or a run that breaks a principle and still passes `docularity verify`.
- **Bug fixes and documentation.**

docularity is a pre-release with one maintainer. Issues and pull requests are answered as time allows, which can mean a week or more. For anything larger than a fix, please open an issue first so that nobody builds something that cannot be merged.

## Setup

You need Python 3.12, [uv](https://docs.astral.sh/uv/) and git. Docker is needed only to build and run adapters, to generate the corpus and for the tests marked `docker`.

```sh
uv sync
```

## Checking a change

```sh
uv run ruff check . && uv run ruff format --check .
uv run pyright
uv run pytest -n 8 -m "not docker"
```

CI runs the same checks on every pull request. It runs the tests in six parallel parts on arm64 machines, which takes about five minutes, and once more on x64 after a change is merged. It does not run the tests that build and start containers yet. If your change touches `adapters/`, the runner or the corpus producers, run them too; they run in one process and take a while:

```sh
uv run pytest -m docker
```

## The rules every change follows

These are what make a result trustworthy, and they hold for everyone, the maintainer included. Most are enforced by a test or by `docularity verify`.

1. **The core is engine-neutral.** No engine is named or special-cased under `src/docularity/`. Everything about an engine lives in `adapters/<name>/`. Check V12 enforces this.
2. **A check is never weakened to make something pass.** If a `verify` check or a test fails, the run or the code is wrong. Relaxing a check, a bound or a test is a design change and needs an issue first.
3. **Nothing is dropped, and the documented default is always shown.** Every document, attempt and failure stays in the result. Every engine has a row run the way its documentation shows first. A row with other settings may stand beside that row and never replaces it: it names who proposed the settings, the settings are in the repository so that anyone can run the row again, and the same offer holds for every engine. No report picks an engine's best row.
4. **Results are deterministic.** Anything random is seeded, and the same inputs give the same bytes.
5. **Scorers and checks are written test-first.** A scorer comes with fixtures that state what it must return. A `verify` check comes with a test that breaks a run and expects the check to fire.
6. **The code is our own.** Read papers, documentation and other projects' code to learn how a metric or a protocol is defined, and say in the pull request what you read. Do not copy, port or adapt code from other benchmark harnesses or metric implementations.

## Changes that need an issue first

Some changes decide what a score means or what a run proves. Please describe these in an issue before writing code:

- the representation policy (`docs/representation-policy.md`), including cases it does not cover;
- the schemas in `schemas/`, the adapter contract, a metric's definition or how scores are aggregated;
- adding, removing or relaxing a `verify` check, or changing the bounds of the baselines;
- a new dependency of the core with a non-permissive license, or any network access at run time.

## The rule index

`docs/rules.yaml` lists every rule of the project with the code that implements it and the test that holds it, and `docs/rules.md` is generated from it. A test fails when the index and the code drift apart, for example when a change adds a check, a metric, an output limit or a decision record, or renames a test that a rule points at. The failure names the entry. Edit `docs/rules.yaml`, then regenerate the pages:

```sh
uv run python tests/rules/write_rules_index.py
```

If it is unclear what the index wants, say so in the pull request and the maintainer will sort it out with you.

## Decision records

Design decisions are recorded under `docs/decisions/`, with what was read for them. You do not need to write one for a contribution: explain your reasoning in the pull request, and a record is added at merge where the change needs one.

## Using AI tools

docularity itself is written with the help of AI coding tools, and you may use them too. You answer for what you submit: you understand it, you can explain it in review, and it passes the same checks. The same holds for the maintainer. [`AGENTS.md`](AGENTS.md) has the instructions for coding agents.

## Commits and pull requests

- One topic per pull request, in small commits.
- Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/): `feat:`, `fix:`, `docs:`, `test:`, `refactor:`, `ci:`.
- Generated corpora and run outputs (`corpus/`, `runs/`) are not committed.

## Conduct

This project follows the [Contributor Covenant](CODE_OF_CONDUCT.md). Engines are compared here, and people who build them take part: discuss the work and the evidence, not the person or the company.

## Security

Please report a vulnerability privately; see [`SECURITY.md`](SECURITY.md).

## License

docularity is MIT-licensed. By contributing you agree that your contribution is licensed under the same terms.
