# 0020 — `verify`: V1, V2 and V5 to V12

- **Status:** accepted for M2; the items marked **for the maintainer** go beyond what SPEC §3.8
  says in one line per check and are applied provisionally by the maintainer's decision of
  2026-11-30 to keep going
- **Date:** 2026-11-30
- **Code:** `src/docularity/verify/checks/` (one module per check), `src/docularity/verify/`
  (`context.py`, `run.py`, `neutrality.py`), `src/docularity/corpus/validate.py`,
  `src/docularity/runner/` (`receipt.py`, `execute.py`)
- **Tests:** `tests/mutation/test_v*.py` (one file per check), `tests/verify/`,
  `tests/verify/test_all_checks.py` (a run that passes all twelve)
- **Builds on:** ADR 0008 (what a check is, V3 and V4), ADR 0004 (evidence), ADR 0009
  (baselines), ADR 0019 (the M1 audit)

## Context

SPEC §3.8 gives each check one sentence and asks for a mutation test per check. ADR 0008 fixed
what every check has in common: it passes exactly when it has no finding, it never passes
because something it needs is missing, it never raises or hangs on a damaged run directory, and
no finding quotes the content of a file. Ten checks were still to be written.

They were built as six packages, each by one agent with tests first and then attacked by a
second agent that had not written it, in both directions: can the check be fooled, and can it
fail a healthy run. Every package came back sound after repairs; what each reviewer found is in
the list below under "found in review". The exact rules of a check are in the docstring of its
module, which is the reference. This record holds what was decided beyond the specification's
sentence, and what each check cannot show.

## What a check may look at

`VerifyContext` gives the checks the run directory and, beyond it, where the harness is: the
checkout it runs from, its adapters, its scorer fixtures, its own source, and a container
runtime. Each has a default taken from the checkout. A check that needs one and does not get it
fails with that as its finding. On the command line a check that breaks is reported as a
failure of that check, worded so that it cannot be taken for a finding (`internal error`), and
the other checks still run.

## The checks

**V1, corpus.** The manifest in use is the one the run spec pins. Every error of
`corpus validate` that is not about provenance is a finding: files missing, unreadable or with
another hash, ground truth that fails the schema or the tree model, another policy version.
Beyond the specification's sentence, V1 also checks the copies the engines were actually given:
for every document, the staged input in the run directory is a regular file with the manifest's
hash, alone in a real directory of its own. Links are refused.

**V10, provenance.** The registered producers are an allowlist. Each document is rendered again
from its ground truth and each ground truth is generated again from its seed, category and
index, byte for byte (ADR 0003, and the regeneration added with ADR 0019). No hash of a ground
truth, as pinned and as on disk, equals a hash of an engine's output: the hashes of the attempt
log, of every stored result file and of the content of every stored result.
*For the maintainer:* a corpus made by another producer or generator version cannot be
rendered or generated again. `corpus validate` calls that a warning; V10 fails, because it could
not show the provenance. *Found in review:* V10 followed a link put in place of a result, which
the runner never follows; validation could raise on a number too long to convert. A result the
runner itself could not read (the attempt is `malformed`) is no output and need not be readable;
a result larger than the runner reads is still hashed and compared.
*Note, 2026-12-04 (question Q122, decided (a)):* V10 judged every manifest entry by itself, so a
manifest put together tree by tree from several seeds passed, every entry genuine, and the same
entries in another order gave other bootstrap intervals (WP10 audit, findings 1 and 8). V10 now
also requires the manifest as a whole to be exactly what the generator writes for one seed, one
size and its producers: one seed; the trees the generator plans for as many trees as the
manifest holds, over the categories its entries name; every tree rendered by every producer it
names; entries in the generator's order (problem codes `corpus-seeds`, `corpus-trees`,
`corpus-producers`, `corpus-order` of `corpus validate`). Seed, size, categories and producers
stay the generator's choices; whether the corpus is the published one is still told by the
manifest hash the run spec pins, compared with the published run spec.

**V2, images.** Every engine of the run spec has exactly one receipt entry. Each entry declares
its image by digest and records that digest. Every container of an engine was created from the
declared reference and ran from the image ID the receipt records. The receipt entry is what
`adapter.yaml` declares now: image, engine, version, licence, determinism, and a declared
config.
*For the maintainer:* the last rule means a run is verified with the checkout it was made with.
After an adapter is rebuilt and pinned anew, older runs fail V2.
*Receipt change, for the maintainer:* SPEC §3.4 asks for "image digests as actually pulled".
The receipt recorded the declared digest and the runtime's image ID, and nothing that tied the
two together. It now also records `image_repo_digests`, the names the runtime knew the image by
when the run started, and V2 applies the rule the runner applies before the first attempt: the
declared reference is one of those names, or the image ID is the digest. `receipt.v1.json`
gained the field; no run had been published under the old form.

**V7, network.** Every container ran in network mode `none` and was attached to no other
network. A runtime that lists no network at all for such a container is accepted.

**V8, isolation.** No container stands behind two attempts and every container was removed.
Every output directory was created fresh and is the layout's directory for its attempt. A
container could write to its tmpfs at `/tmp` and to `/out` and nowhere else: the root
filesystem is read-only, and the mounts are exactly the two binds. Any other mount fails, which
includes the anonymous volume an image's `VOLUME` instruction creates (the runner now also
removes containers together with such volumes). Mount sources are compared with each other and
by their endings, never with where the run directory lies now: a run directory may be moved.
*Found in review:* sources that were relative, held `..`, lay inside another attempt's
directory, or came from two run directories all passed the first version.
*What it cannot show:* that the two directories of a container lay in *this* run directory when
the run was made. No record says where that was.

**V5, scorer fixtures.** The receipt has a scoring part. The scorers, the scoring components,
the policy version and the scoring environment it records are the ones installed, and no scorer
version is recorded for a metric the run does not compute. Every declared fixture passes, and
every metric of the run has fixtures of every required kind and author.
*For the maintainer:* the environment is compared exactly, the patch version of the interpreter
included. A run scored on one machine fails V5 on a machine with another patch release; scoring
it again there fixes that. Option: compare the interpreter at major.minor. Every fixture counts,
also for metrics the run does not compute, because the projections are shared.
*Found in review:* V5 raised on a fixture file with an impossible date, passed over a
directory it could not list, and hung on a YAML alias bomb in the fixtures directory.

**V6, baselines.** *For the maintainer*, all provisional (ADR 0019, points 5 and 6): both
baselines are in the run with config `default`; the run computes every metric a baseline is
bounded on, which for `empty` is every registered metric; no attempt of a baseline failed; and
every attempt of `empty` has the hash of the empty string. The bounds are judged on the overall
mean per metric, with an aggregation written in this check: a document's score is the mean of
its repetitions, the mean is over the documents the metric applies to. A metric that applies to
no document has nothing to judge. A report that calls a violated bound kept is a finding here
too.
*Added 2026-12-04 (question Q114, decided (b); audit finding 9):* an `unscorable` attempt of a
baseline is treated as a failed one, with a finding of the same form: like a failure it scores
0 without its output being compared, and its zeros could pull a mean back under an "at most" bound
(a `raw-text` heading bound left on two of ten documents held once one of them was made
unscorable). V6 reads the status from the score records; that `scores.jsonl` states it rightly
is V4's (it scores the stored outputs again). An unscorable attempt of any other engine is
unchanged: scored 0, kept, counted in its own rate. No bound and no other rule changed.

**V9, receipt and report.** `receipt.json` is written in its canonical form. It pins this run:
run id, run spec hash, manifest hash, policy and spec version. The harness is pinned to a
commit, when the run was executed and when it was scored, and the receipt agrees with
`run.json` about it. The scoring part is complete, every engine entry is complete, the host
facts are there and none is "unknown", the timestamps parse and are in order, and the run id
begins with the second the run started. Then the report is built again from receipt, attempts
and scores, and `report.json` and `report.md` must be those bytes.
*For the maintainer:* a harness whose commit is unknown or which had uncommitted changes fails
V9 (question Q15). Such a run can be made and scored, and cannot be verified.
*Found in review:* two ways a finding quoted content of the run, four ways to fool the check,
and two resource bombs. The CPU probe now falls back to the machine architecture, so that a
host without a processor name does not fail.

**V11, determinism.** Which engines are deterministic is read from the adapter descriptions,
not from the receipt, and the receipt must agree. Within the run, all repetitions of a document
by such an engine ended the same way. A sample of documents per engine is converted again:
one of every category and at least five, drawn with the project's own generator from the run id
and the engine. The image that is run is the one the adapter description declares, and it must
still resolve to the image ID the receipt records. Status and output hash must both equal the
attempt record.
*For the maintainer:* the sample follows from the run alone, so whoever made the run can know
it. `docularity verify --sample-seed N` adds a seed of the verifier's own, and the check says
which seed it used. Options: a larger sample; a mode that converts every attempt again.
*Found in review:* V11 ran whatever image the receipt named, so a receipt pinned anew to an
image that writes a forged output confirmed the forgery, and a real runtime would have pulled
it.
*What it cannot show:* anything about attempts outside the sample, and anything on a machine
that does not have the pinned images.
*Added 2026-12-04 (question Q104, decided (d2); audit finding 6):* for every engine of the run,
deterministic or not, the image V11 resolves must carry the revision label of its adapter's
build inputs in the adapters directory of the harness, the comparison `docularity run` makes
before it starts (ADR 0029, section 6), called and not repeated. Adapter files edited after the
run, a run made on a stale pin by a runner whose refusal was taken out, and an image without
the label are findings; so is an image that cannot be resolved, also for an engine that is not
re-run. No schema changed; the S1 runs pass unchanged. *What it cannot show:* the label is
metadata that whoever builds an image can set, so this stops a mistake and a cheap change, not
an image built by hand. Rebuilding the image from its files and comparing digests is left to
launch (ROADMAP).

**V12, neutrality.** The source of the core that is running is searched for the names of the
engines: adapter name and engine name of every adapter description and of every engine in the
receipt. Names are found in any spelling that keeps their letters in order (`OneWord`,
`one_word`, `ONEWord`, `One Word`), and not inside a longer word. Independently of any name,
a comparison, match or lookup that puts a string literal against an expression that says which
engine or adapter something is counts as an engine-specific branch. A file that cannot be read
as text, and compiled code outside a cache directory, fail the check.
*For the maintainer:* the adapter names `empty` and `raw-text` are exempt, because the
specification defines them; what a baseline's description calls its engine is linted. An adapter
whose name is an ordinary word the core uses will produce findings, by design.
*Found in review:* rule 2 hung on a module of 42 lines, raised false alarms across scopes, and
could be avoided in a dozen ways (literals computed from literals, comparisons through helper
functions, lookups through other mapping types). It was rewritten.
*What it cannot see* is listed in the module's docstring: a name assembled at run time, an
identity held in a variable of another name, a branch on how an output looks.

## What no check can show

The first limit of ADR 0008 stands: a person who rewrites the run directory consistently, and
the checkout with it, is not caught. The outside anchors are the corpus manifest given on the
command line, the adapters and fixtures of the checkout, the container runtime, and a seed of
the verifier's own. A run is evidence for whoever made it and for anyone who can repeat it.
