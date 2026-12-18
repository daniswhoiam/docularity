# Security policy

## Reporting a vulnerability

Please report it privately through GitHub: [Report a vulnerability](https://github.com/daniswhoiam/docularity/security/advisories/new) (the repository's Security tab). If you cannot use that, write to docularity.gradation002@passmail.net. Do not open a public issue for it.

docularity has one maintainer. You can expect an acknowledgement within 14 days, and you will be told what happens with the report.

## Supported versions

docularity is a pre-release and has no tagged release yet. Fixes are made on `main` only.

## What is in scope

docularity runs third-party engines and reads what they return, so it treats an engine's image and its output as untrusted. A report is in scope if it shows, for example, that:

- an adapter container can reach the network, write outside `/tmp` and `/out`, or affect another attempt or the host;
- an engine's output can make the harness run code, write outside the run directory, or exhaust memory or time below the published output limits (`docs/adapter-contract.md`);
- a run can be altered so that `docularity verify` passes although the run breaks a principle the checks are meant to hold. These are welcome as ordinary issues too; `README.md` states what `verify` cannot show.

A vulnerability in an engine itself belongs with that engine's project.
