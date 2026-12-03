"""The versions stamped into every result match the documents they name."""

from __future__ import annotations

import re
from typing import get_args

import pytest

from docularity.paths import repo_root
from docularity.runner.spec import RunSpec
from docularity.versions import POLICY_VERSION, SPEC_VERSION

POLICY_LINE = re.compile(r"^- \*\*Policy version:\*\* (\S+)$", re.MULTILINE)
SPEC_LINE = re.compile(r"^- Status: v(\d+(?:\.\d+)*)\b", re.MULTILINE)


def declared(pattern: re.Pattern[str], text: str) -> str:
    """The one version ``pattern`` finds in ``text``; a missing or repeated line is an error."""
    found = pattern.findall(text)
    if len(found) != 1:
        raise ValueError(f"expected exactly one version line, found {len(found)}")
    return found[0]


# Q66 (docs/slices/s1-remainder-questions.md): the two documents were bumped to 0.2
# before the code implements it, and the constants stay at 0.1 until it does, so that
# no receipt claims a version the code does not implement. The marks are strict: the
# moment a constant is bumped to match, the test passes, the suite fails, and the mark
# has to be removed in the same commit.
_NOT_IMPLEMENTED_YET = "Q66: the code implements {what} 0.1; the document is at 0.2"


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason=_NOT_IMPLEMENTED_YET.format(what="policy"),
)
def test_policy_version_is_the_policy_documents_version() -> None:
    text = (repo_root() / "docs" / "representation-policy.md").read_text(encoding="utf-8")
    assert declared(POLICY_LINE, text) == POLICY_VERSION


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason=_NOT_IMPLEMENTED_YET.format(what="SPEC"),
)
def test_spec_version_is_the_specs_status_version() -> None:
    text = (repo_root() / "SPEC.md").read_text(encoding="utf-8")
    assert declared(SPEC_LINE, text) == SPEC_VERSION


def test_run_specs_accept_exactly_this_spec_version() -> None:
    annotation = RunSpec.model_fields["spec_version"].annotation
    assert get_args(annotation) == (SPEC_VERSION,)


@pytest.mark.parametrize(
    ("pattern", "text", "expected"),
    [
        (POLICY_LINE, "# Policy\n\n- **Policy version:** 0.2\n- **Owner:** x\n", "0.2"),
        (SPEC_LINE, "# Spec\n\n- License: MIT\n- Status: v1.3, covering **slice 2**\n", "1.3"),
    ],
)
def test_a_bumped_document_reads_as_its_new_version(
    pattern: re.Pattern[str], text: str, expected: str
) -> None:
    """A bump in the document is seen, so the comparisons above would fail on it."""
    assert declared(pattern, text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "# Policy\n\nNo version here.\n",
        "- **Policy version:** 0.1\n- **Policy version:** 0.2\n",
        "Policy version: 0.1\n",
    ],
    ids=["missing", "repeated", "reformatted"],
)
def test_a_missing_or_ambiguous_version_line_is_an_error(text: str) -> None:
    with pytest.raises(ValueError, match="exactly one version line"):
        declared(POLICY_LINE, text)
