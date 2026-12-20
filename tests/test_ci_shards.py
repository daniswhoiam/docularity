"""CI runs the suite in shards: the deal leaves no file out, and the check catches a gap."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("ci_shards", REPO / ".github/scripts/shards.py")
assert _spec is not None
assert _spec.loader is not None
shards = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(shards)

FILES = ["adapters/x/tests/test_c.py", "tests/sub/b_test.py", "tests/test_a.py", "tests/test_d.py"]
TESTS = ["tests.test_a\ttest_one", "tests.test_a\ttest_two[x]", "tests.sub.b_test.TestB\ttest_m"]


@pytest.fixture
def checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for name in [*FILES, "tests/support/helper.py", "tests/__pycache__/test_old.py"]:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("", encoding="utf-8")
    (tmp_path / ".github").mkdir()
    durations = {"tests/test_a.py": 60.0, "tests/test_d.py": 50.0, "tests/sub/b_test.py": 1.0}
    (tmp_path / ".github/test-durations.json").write_text(json.dumps(durations), encoding="utf-8")
    (tmp_path / "collected.txt").write_text("".join(f"{t}\n" for t in TESTS), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def report(path: Path, tests: list[str], inside: str = "") -> Path:
    cases = "".join(
        f'<testcase classname="{t.split("\t")[0]}" name="{t.split("\t")[1]}" time="1.5">{inside}'
        "</testcase>"
        for t in tests
    )
    path.write_text(f"<testsuites><testsuite>{cases}</testsuite></testsuites>", encoding="utf-8")
    return path


def check(checkout: Path, *reports: Path) -> int:
    return shards.check(checkout / "collected.txt", list(reports))


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_every_file_is_dealt_to_exactly_one_shard(checkout: Path, count: int) -> None:
    dealt = [f for index in range(1, count + 1) for f in shards.split(index, count)]
    assert sorted(dealt) == FILES


def test_the_two_longest_files_go_to_different_shards(checkout: Path) -> None:
    first, second = shards.split(1, 2), shards.split(2, 2)
    assert ("tests/test_a.py" in first) != ("tests/test_d.py" in first)
    assert first
    assert second


def test_a_shard_without_files_fails_and_does_not_run_the_whole_suite(checkout: Path) -> None:
    assert shards.main(["split", "5", "5"]) != 0


def test_the_files_of_this_repository_are_each_dealt_once(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(REPO)
    dealt = [f for index in range(1, 7) for f in shards.split(index, 6)]
    assert len(dealt) == len(set(dealt))
    assert "tests/test_ci_shards.py" in dealt
    assert all(shards.split(index, 6) for index in range(1, 7))


def test_reports_that_hold_every_test_once_pass(checkout: Path) -> None:
    one = report(checkout / "shard-1.xml", TESTS[:2])
    two = report(checkout / "shard-2.xml", TESTS[2:], "<skipped/>")
    assert check(checkout, one, two) == 0


def test_new_durations_keep_the_listed_total_and_take_the_measured_shares(checkout: Path) -> None:
    # Listed: 60 s and 1 s. Measured on some runner: 3 s and 1.5 s, so two parts to one.
    assert check(checkout, report(checkout / "shard-1.xml", TESTS)) == 0
    assert json.loads((checkout / "test-durations.json").read_text(encoding="utf-8")) == {
        "tests/sub/b_test.py": 20.3,
        "tests/test_a.py": 40.7,
    }


@pytest.mark.parametrize(
    ("first", "second", "inside"),
    [
        (TESTS[:2], [], ""),
        (TESTS[:2], TESTS[1:], ""),
        (TESTS[:2], [*TESTS[2:], "tests.test_a\ttest_three"], ""),
        (TESTS[:2], TESTS[2:], '<failure message="no"/>'),
        (TESTS[:2], TESTS[2:], '<error message="no"/>'),
    ],
    ids=["missing", "twice", "not-collected", "failed", "errored"],
)
def test_a_gap_a_repeat_a_stranger_and_a_failure_are_each_refused(
    checkout: Path, first: list[str], second: list[str], inside: str
) -> None:
    one = report(checkout / "shard-1.xml", first)
    two = report(checkout / "shard-2.xml", second, inside)
    assert check(checkout, one, two) == 1


def test_an_empty_collection_is_refused(checkout: Path) -> None:
    (checkout / "collected.txt").write_text("", encoding="utf-8")
    assert check(checkout, report(checkout / "shard-1.xml", [])) == 1
