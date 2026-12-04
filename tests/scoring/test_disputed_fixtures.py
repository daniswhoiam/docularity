"""Reviewer cases the policy does not decide: recorded, and watched for changes.

See ``tests/fixtures/scorer-disputes/README.md``. These cases are not part of the
agreed fixtures; each must still disagree with the scorers, or it no longer
belongs here.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from docularity.scoring import fixtures as fx

DISPUTES = Path(__file__).resolve().parents[1] / "fixtures" / "scorer-disputes"
AGREED = Path(__file__).resolve().parents[1] / "fixtures" / "scorers"

_FIXTURES = fx.load_fixtures(DISPUTES)


def _listed(readme: str) -> set[str]:
    """The files the README's table lists: rows whose first column names a YAML file."""
    return set(re.findall(r"^\| `([^`]+\.yaml)` \|", readme, flags=re.MULTILINE))


def test_the_disputed_cases_are_the_ones_the_readme_lists() -> None:
    """Both ways: every file is listed and every listed file exists. The directory
    may be empty (every dispute decided), so a wrong path shows as a listed file
    that is not found rather than as an empty directory."""
    readme = (DISPUTES / "README.md").read_text(encoding="utf-8")
    present = {path.name for path in DISPUTES.glob("*.yaml")}
    assert {fixture.path.name for fixture in _FIXTURES} == present
    assert _listed(readme) == present
    for fixture in _FIXTURES:
        assert fixture.content.author == "reviewer"


def test_the_readme_check_reads_a_listed_file() -> None:
    """The check above would see a listed file: the pattern matches a table row."""
    row = "| `a-case.yaml` | A question. | today | expected |\n"
    assert _listed(row) == {"a-case.yaml"}


@pytest.mark.parametrize("fixture", _FIXTURES, ids=[fixture.name for fixture in _FIXTURES])
def test_a_disputed_case_still_disagrees_with_the_scorers(fixture: fx.LoadedFixture) -> None:
    """If this fails, the scorers now give what the reviewer expected: move the
    case to the agreed fixtures."""
    results = fx.run_fixture(fixture)
    assert any(not result.passed for result in results), [result.label for result in results]


def test_disputed_cases_are_kept_out_of_the_agreed_fixtures() -> None:
    agreed = {
        (case.id, case.output)
        for fixture in fx.load_fixtures(AGREED)
        for case in fixture.content.cases
    }
    for fixture in _FIXTURES:
        for case in fixture.content.cases:
            assert (case.id, case.output) not in agreed
