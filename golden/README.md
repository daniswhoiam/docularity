# Golden runs

The runs in this directory are regression fixtures of the harness. The golden
tests score their archived engine outputs again and must reproduce the
committed scores and report byte for byte (`docs/decisions/0033-golden-run.md`).

- `s1.5/`: the run of `run.yaml`, four engines and two baselines on the
  generated corpus of 400 documents.
- `outcomes/`: a small run in which every outcome of an attempt occurs.

## How to read the reports here

`s1.5/report.md` names engines and holds their scores. It is a test fixture,
not a finding about any engine:

- The corpus is generated from templates. It says how an engine handles those
  documents, not documents found in the wild.
- Every engine ran its `default` config: its documented default usage at the
  pinned release, with no tuning.
- No engine's maintainers have reviewed their adapter yet (claim C13 in
  `ROADMAP.md`).
- The project is a pre-release. The report's own limitations section applies
  as well.

The records name the harness commit by the hash it had when the run was made;
`docs/commit-hashes.md` gives its present hash.
