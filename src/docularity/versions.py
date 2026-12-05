"""Version identifiers that get pinned into manifests, receipts and reports.

Every result is keyed to these. Changing behaviour that one of them describes
means bumping it in the same commit.
"""

from typing import Final

#: Version of SPEC.md this harness implements. A test asserts this equals the status line
#: of SPEC.md. 0.3: slice 1.5, the field-standard metrics, a direction for every metric and the
#: mean over reference tables. 0.2: implemented with the S1 remainder (WP1 to WP7), before
#: the S1 run.
SPEC_VERSION: Final = "0.3"

#: Version of docs/representation-policy.md the scorers implement. A test
#: asserts this equals the version line in the policy document. 0.2: implemented in
#: full with WP2 (normalization, typed labels, body and furniture apart).
POLICY_VERSION: Final = "0.2"

DOCTREE_SCHEMA_VERSION: Final = "1"
RESULT_SCHEMA_VERSION: Final = "1"
MANIFEST_SCHEMA_VERSION: Final = "1"
RECEIPT_SCHEMA_VERSION: Final = "1"
REPORT_SCHEMA_VERSION: Final = "5"

#: Bumped whenever the generator would build different trees for the same seed
#: and request. How a tree is rendered is versioned by its producer.
GENERATOR_VERSION: Final = "0.3.0"
