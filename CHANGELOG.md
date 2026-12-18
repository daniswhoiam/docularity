# Changelog

Notable changes to docularity are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions will follow
[Semantic Versioning](https://semver.org/). Before 1.0, a minor version may change
interfaces.

A result does not depend on this file to say what produced it: every run has a
receipt that pins the harness commit, the images, the corpus and the versions of the
scorers, the policy and the output limits.

## [Unreleased]

docularity is a pre-release. No version is tagged yet; `ROADMAP.md` (section 4) states
what the first release waits for.

### Added

- The harness: `docularity corpus generate` and `validate`, `adapter build` and `test`,
  `run`, `score`, `report`, `verify` and `export eee`.
- A generated corpus of DOCX documents with exact ground truth, in eight categories,
  rendered by two producers.
- Adapters for four engines and two baselines, each a container image pinned by digest,
  and a conformance suite of ten checks for adapters.
- Eleven metrics in two families: six of docularity's own, read under the representation
  policy, and five field-standard ones.
- Twelve integrity checks in `docularity verify`, each with tests that break a run and
  expect the check to fire.
- Two frozen runs under `golden/` that the test suite scores again and must reproduce
  byte for byte.
- Contribution guide, code of conduct, security policy, issue forms and CI.
