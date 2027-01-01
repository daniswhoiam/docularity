# Working agreement for docularity

This is how the maintainer works on docularity with coding agents: who decides what, when work
stops for review, and which agent does which job. It is not required of contributors. What
every change must follow is in `CONTRIBUTING.md`. Records written before 2026-12-15 call this
file `CLAUDE.md`, the name it had at the root of the repository.

Read `SPEC.md` and `docs/representation-policy.md` fully before writing any code. They are the source of truth. If this file and the spec ever conflict, the spec wins. Raise the conflict as a question.

## Ground rules

- **Build our own; read others to learn, not to copy.** You may read published papers, official docs and the source code of other benchmark harnesses and metric implementations, to learn metric definitions, protocols and behaviour. Do not copy, port or adapt their code, and do not take over their architecture. Cite everything you read, with repository and commit, in `docs/decisions/`.
- **Neutrality is a hard constraint.** No engine names or engine-specific branches in `src/docularity/`. Engine knowledge lives only in `adapters/<name>/`. The V12 lint enforces this, so never weaken it.
- **Never weaken an integrity check to make it pass.** If a `verify` check fails, the run or the code is wrong, not the check. Changing a check requires asking first.
- **Never drop documents, attempts or failures.** An engine's `default` config is its documented default usage and is always run. Other configs may run beside it when their source is named and they are committed; they never replace it.
- **Tests first for scorers and verify checks.** Every verify check gets a mutation test that proves it fires.
- **Determinism:** seed everything (generator, bootstrap, sampling). The same inputs must produce byte-identical outputs.

## Autonomy

**Decide on your own (record notable choices in `docs/decisions/NNNN-title.md`, ADR-lite: context, decision, alternatives):**
- Internal module structure, naming, libraries within the license constraints, and test organization.
- Adapter implementation details: Dockerfile, entrypoint, how a model gets baked into the image.
- Generator content and templates within the spec's categories.
- Performance and refactoring work that doesn't change behavior.

**Ask first (stop, write the question with options and a recommendation, wait for an answer):**
- Any change to `docs/representation-policy.md`, including edge cases it doesn't cover. Ask instead of guessing.
- Any change to the GT tree schema, the result schema, the adapter contract, metric definitions or aggregation.
- Adding, removing or relaxing a `verify` check, or changing baseline bounds.
- A new core dependency with a non-permissive license, or any network access at runtime beyond pulling images.
- Deviating from the milestone plan.

## Checkpoints

Stop at the end of each milestone (M0, M1, M2 in SPEC §6) and post a checkpoint summary containing:
1. What was built (short) and what was deferred.
2. Output of `pytest` and `docularity verify` on the milestone's run.
3. The milestone report (`report.md`).
4. Deviations from the spec and every ADR written.
5. Open questions, each with options and your recommendation.

Don't start the next milestone until the checkpoint has been reviewed.

## Subagents and parallel work

All subagents run on Opus (their definitions are local to the maintainer's checkout, under `.claude/agents/`). Use them where work is independent or where independence is the point:

- **Parallel adapters:** one `adapter-builder` per engine, each in its own git worktree. Each one must pass `docularity adapter test <name>` before merge. The orchestrator owns the adapter contract; builders never change it.
- **Independent scorer review:** after implementing a metric, hand it to `scorer-reviewer`, which writes adversarial and equivalence fixtures without having written the scorer. A scorer is done only when the reviewer's fixtures pass, or when the disagreement is escalated as a question.
- **Integrity red team:** at the end of M1 and M2, run `integrity-auditor`. Every run it manages to construct that violates the principles but passes `verify` becomes a new mutation test plus a fix.
- Larger fan-outs (for example generator categories built in parallel) are fine when the pieces are truly independent. Integrate and re-run the full test suite and verify afterwards.
- Subagents follow these same ground rules. Their "ask first" items come back to the orchestrator, which escalates them.

## Definition of done (slice 1)

- `docularity run` + `score` + `report` on `run.yaml` is a single reproducible command sequence. A second run produces identical attempts for deterministic adapters, and a byte-identical report from the same attempts.
- A new engine can be added by writing only `adapters/<name>/`, with no core changes, and it passes the conformance suite.
- `docularity verify` passes on the real run. Every V1–V12 mutation test fails as expected: caching or shared state, a dropped failure, a lenient scorer, an unpinned image, network enabled, GT derived from engine output, and an engine-specific branch in core.
- Baselines are within bounds. All scorer fixtures pass, including the reviewer-written ones.
- README explains purpose, quickstart, how to add an adapter, and the policy, without marketing claims about any engine.

## Hygiene

- Small commits with conventional commit messages. Branch per milestone. No force-pushes to main.
- `ruff`, `pyright --strict` and `pytest` stay green on every commit.
- Large generated artifacts (corpora, run outputs) go in `.gitignore`. The generator and seeds are what's committed.
