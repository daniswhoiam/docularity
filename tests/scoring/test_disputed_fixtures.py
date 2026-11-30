"""Reviewer cases the policy does not decide: recorded, and watched for changes.

See ``tests/fixtures/scorer-disputes/README.md``. These cases are not part of the
agreed fixtures; each must still disagree with the scorers, or it no longer
belongs here.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from docularity.scoring import fixtures as fx

DISPUTES = Path(__file__).resolve().parents[1] / "fixtures" / "scorer-disputes"
AGREED = Path(__file__).resolve().parents[1] / "fixtures" / "scorers"

_FIXTURES = fx.load_fixtures(DISPUTES)


def test_the_disputed_cases_are_the_ones_the_readme_lists() -> None:
    readme = (DISPUTES / "README.md").read_text(encoding="utf-8")
    assert _FIXTURES, "no disputed fixtures found"
    for fixture in _FIXTURES:
        assert f"`{fixture.path.name}`" in readme, f"{fixture.path.name} is not in the README"
        assert fixture.content.author == "reviewer"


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
