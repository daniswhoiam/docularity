"""Splits the test suite into shards for CI, and proves that the shards ran every test once.

``shards.py split I N`` prints the test files of shard I of N. Whole files are dealt to
the shards, the longest first and each to the shard with the least work so far, by the seconds
in ``.github/test-durations.json``; a file not listed there counts as the mean of those listed.
Every shard computes the same deal, so each file lands in exactly one shard.

``shards.py collect OUT [PYTEST ARGS]`` collects the suite as pytest would run it and
writes the name each test gets in a JUnit report, one per line. It needs pytest.

``shards.py check EXPECTED REPORT...`` reads the JUnit report of every shard. It fails
unless each expected test appears in exactly one report, nothing else appears, and no test
failed or errored. It needs only the standard library. It also writes the seconds per file to
``test-durations.json``, which replaces ``.github/test-durations.json`` when the shards drift
apart. The shards run on processors of different speeds, so each report's seconds are first
divided by how much slower its runner was than ``.github/test-durations.json`` says, over the
files listed there.
"""

from __future__ import annotations

import heapq
import json
import sys
import xml.etree.ElementTree as ElementTree
from collections import Counter, defaultdict
from pathlib import Path

DURATIONS = Path(".github/test-durations.json")
TEST_PATHS = ("tests", "adapters")  # pytest's testpaths, in its order


def suite_files() -> list[str]:
    """The files pytest collects tests from: ``test_*.py`` and ``*_test.py`` under TEST_PATHS."""
    files: list[str] = []
    for root in TEST_PATHS:
        found = {*Path(root).rglob("test_*.py"), *Path(root).rglob("*_test.py")}
        files += sorted(p.as_posix() for p in found if not any(part[0] in "._" for part in p.parts))
    return files


def split(index: int, count: int) -> list[str]:
    durations: dict[str, float] = json.loads(DURATIONS.read_text(encoding="utf-8"))
    files = suite_files()
    default = sum(durations.values()) / len(durations)
    weight = {f: durations.get(f, default) for f in files}
    load = [(0.0, shard) for shard in range(count)]
    owner: dict[str, int] = {}
    for f in sorted(files, key=lambda f: (-weight[f], f)):
        work, shard = heapq.heappop(load)
        owner[f] = shard
        heapq.heappush(load, (work + weight[f], shard))
    return [f for f in files if owner[f] == index - 1]


def collect(out: Path, args: list[str]) -> int:
    import pytest
    from _pytest.junitxml import mangle_test_address  # the names pytest's report gives

    ids: list[str] = []

    class Names:
        def pytest_collection_finish(self, session: pytest.Session) -> None:
            ids.extend(item.nodeid for item in session.items)

    code = pytest.main(["--collect-only", "-qq", *args], plugins=[Names()])
    if code != 0:
        return int(code)
    junit = ["\t".join((".".join(n[:-1]), n[-1])) for n in map(mangle_test_address, ids)]
    if not junit or len(set(junit)) != len(junit):
        print("no tests, or two collected tests with the same JUnit name", file=sys.stderr)
        return 1
    out.write_text("".join(f"{name}\n" for name in junit), encoding="utf-8")
    print(f"{len(junit)} tests collected")
    return 0


def check(expected_file: Path, reports: list[Path]) -> int:
    expected = set(expected_file.read_text(encoding="utf-8").splitlines())
    dotted = {f.removesuffix(".py").replace("/", "."): f for f in suite_files()}
    listed: dict[str, float] = json.loads(DURATIONS.read_text(encoding="utf-8"))
    ran: Counter[str] = Counter()
    failed: list[str] = []
    seconds: dict[str, float] = {}
    for report in reports:
        cases = list(ElementTree.parse(report).getroot().iter("testcase"))
        took: defaultdict[str, float] = defaultdict(float)
        for case in cases:
            classname = case.get("classname", "")
            name = f"{classname}\t{case.get('name')}"
            ran[name] += 1
            if case.find("failure") is not None or case.find("error") is not None:
                failed.append(name)
            module = classname
            while module and module not in dotted:
                module = module.rpartition(".")[0]
            took[dotted.get(module, classname)] += float(case.get("time", "0"))
        known = [f for f in took if listed.get(f)]
        slower = sum(took[f] for f in known) / sum(listed[f] for f in known) if known else 0
        slower = slower or 1.0
        seconds.update({f: s / slower for f, s in took.items()})
        print(f"{report.name}: {len(cases)} tests, runner {slower:.2f} times as slow as listed")
    problems = [
        *(["no tests collected"] if not expected else []),
        *(f"in no shard: {n}" for n in sorted(expected - ran.keys())),
        *(f"not collected: {n}" for n in sorted(ran.keys() - expected)),
        *(f"in {c} shards: {n}" for n, c in sorted(ran.items()) if c > 1),
        *(f"failed: {n}" for n in failed),
    ]
    for problem in problems:
        print(problem.replace("\t", "::"), file=sys.stderr)
    print(f"{len(expected)} collected, {sum(ran.values())} run in {len(reports)} shards")
    rounded = {f: round(s, 1) for f, s in sorted(seconds.items())}
    Path("test-durations.json").write_text(json.dumps(rounded, indent=0) + "\n", encoding="utf-8")
    return 1 if problems else 0


def main(argv: list[str]) -> int | str:
    mode, *args = argv
    if mode == "split":
        files = split(int(args[0]), int(args[1]))
        print("\n".join(files))
        # A shard without files must fail: pytest without arguments runs the whole suite.
        return 0 if files else f"shard {args[0]} of {args[1]} has no test files"
    if mode == "collect":
        return collect(Path(args[0]), args[1:])
    return check(Path(args[0]), [Path(p) for p in args[1:]])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
