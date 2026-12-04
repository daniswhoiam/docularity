"""The rule index: ``docs/rules.yaml``, the checks that keep it true, and its readable copies.

Question Q130 (a), decided 2026-12-04, built as work package WP0 of S1.5. The index is kept by
hand. Each rule names where it was decided, the code that implements it and what holds it (a
test, a fixture or a check of ``docularity verify``). A rule without code says so, with a
reason. Two pages are generated from the same file: ``docs/rules.md`` and the index of the
decision records, ``docs/decisions/README.md``.

The checks here find what a person reading the index could not see at a glance:

- a pointer to a file, function, class, test, fixture, check, decision record or question that
  does not exist. Functions, classes and tests are found by parsing the files with :mod:`ast`;
  nothing is imported and nothing is grepped;
- a check of ``verify``, a metric, a published output limit or a decision record that no rule
  refers to;
- an id used twice, a decision record listed twice or not at all;
- a generated page that differs from what the index gives now.

This module is repository tooling, not part of the package. It lives with the tests so that the
neutrality lint (V12), which reads the package, never sees it.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Final, cast

from docularity.yamlio import parse_yaml

#: The checkout this module belongs to.
ROOT: Final = Path(__file__).resolve().parents[2]

INDEX: Final = PurePosixPath("docs/rules.yaml")
RULES_PAGE: Final = PurePosixPath("docs/rules.md")
DECISIONS_PAGE: Final = PurePosixPath("docs/decisions/README.md")
DECISIONS_DIR: Final = PurePosixPath("docs/decisions")
CHECKS_MODULE: Final = PurePosixPath("src/docularity/verify/checks/__init__.py")
WRITER: Final = "tests/rules/write_rules_index.py"
TEST: Final = "tests/rules/test_rules_index.py"

SPEC: Final = PurePosixPath("SPEC.md")
POLICY: Final = PurePosixPath("docs/representation-policy.md")
SLICE_PLAN: Final = PurePosixPath("docs/slices/s1-remainder.md")

#: The files that define questions, each as a heading, a bold bullet or the first cell of a
#: table row. Numbering runs on from the checkpoint notes into the questions logs.
QUESTION_FILES: Final = (
    PurePosixPath("docs/checkpoints/M0.md"),
    PurePosixPath("docs/checkpoints/M1.md"),
    PurePosixPath("docs/checkpoints/M2.md"),
    PurePosixPath("docs/slices/s1-remainder-questions.md"),
    PurePosixPath("docs/slices/s1.5-questions.md"),
)

DECIDED_KINDS: Final = ("spec", "policy", "adr", "question", "slice", "doc")
HELD_KINDS: Final = ("test", "fixture", "check")
ABOUT_KINDS: Final = ("check", "metric", "limit")

_ID: Final = re.compile(r"[a-z0-9]+(?:[.-][a-z0-9]+)*")
_RECORD_NUMBER: Final = re.compile(r"\d{4}")
_RECORD_FILE: Final = re.compile(r"(\d{4})-[a-z0-9-]+\.md")
_SECTION: Final = re.compile(r"\d+(?:\.\d+)*")
_QUESTION: Final = re.compile(r"(?:S15-)?Q\d+")
_SLICE_DECISION: Final = re.compile(r"D\d+")
_IDENTIFIER: Final = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


class RulesIndexError(ValueError):
    """``docs/rules.yaml`` does not have the shape this module reads."""


# --------------------------------------------------------------------------- the data


@dataclass(frozen=True)
class Ref:
    """One typed reference of an entry: ``kind`` is one of the kinds of its field."""

    kind: str
    value: str


@dataclass(frozen=True)
class Absent:
    """A field left empty on purpose, with the reason."""

    reason: str


@dataclass(frozen=True)
class Rule:
    id: str
    group: str
    rule: str
    decided: tuple[Ref, ...]
    code: tuple[str, ...] | Absent
    held_by: tuple[Ref, ...] | Absent
    about: tuple[Ref, ...]
    note: str | None


@dataclass(frozen=True)
class Group:
    id: str
    title: str
    about: str


@dataclass(frozen=True)
class Record:
    """One decision record, as the index of the records shows it."""

    number: str
    title: str
    status: str
    builds_on: tuple[str, ...]
    replaces: str | None


@dataclass(frozen=True)
class Gap:
    """A record number that was never used."""

    number: str
    note: str


@dataclass(frozen=True)
class Index:
    groups: tuple[Group, ...]
    rules: tuple[Rule, ...]
    records: tuple[Record, ...]
    gaps: tuple[Gap, ...]


# --------------------------------------------------------------------------- reading


def _text(value: object, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise RulesIndexError(f"{where}: expected a non-empty string")
    if value != value.strip() or "\n" in value.strip():
        raise RulesIndexError(f"{where}: expected one line without surrounding space")
    return value


def _mapping(
    value: object, where: str, keys: Iterable[str], required: Iterable[str]
) -> dict[str, object]:
    if not isinstance(value, dict):
        raise RulesIndexError(f"{where}: expected a mapping")
    items = cast("dict[object, object]", value)
    allowed = set(keys)
    found: dict[str, object] = {}
    for key, item in items.items():
        if not isinstance(key, str) or key not in allowed:
            raise RulesIndexError(f"{where}: unknown key {key!r}")
        found[key] = item
    missing = [key for key in required if key not in found]
    if missing:
        raise RulesIndexError(f"{where}: missing {', '.join(missing)}")
    return found


def _sequence(value: object, where: str) -> list[object]:
    if not isinstance(value, list) or not value:
        raise RulesIndexError(f"{where}: expected a non-empty list")
    return cast("list[object]", value)


def _refs(value: object, where: str, kinds: Sequence[str]) -> tuple[Ref, ...]:
    refs: list[Ref] = []
    for number, item in enumerate(_sequence(value, where)):
        place = f"{where}[{number}]"
        if not isinstance(item, dict) or len(cast("dict[object, object]", item)) != 1:
            raise RulesIndexError(f"{place}: expected one of {', '.join(kinds)}: <value>")
        ((kind, target),) = cast("dict[object, object]", item).items()
        if kind not in kinds:
            raise RulesIndexError(f"{place}: unknown kind {kind!r}")
        refs.append(Ref(cast("str", kind), _text(target, f"{place}.{kind}")))
    return tuple(refs)


def _absent(value: object, where: str) -> Absent | None:
    """``{none: <reason>}``, or None for a value of any other shape."""
    if not isinstance(value, dict):
        return None
    fields = _mapping(cast("object", value), where, ("none",), ("none",))
    return Absent(_text(fields["none"], f"{where}.none"))


def _rule(value: object, where: str) -> Rule:
    keys = ("id", "group", "rule", "decided", "code", "held_by", "about", "note")
    fields = _mapping(value, where, keys, ("id", "group", "rule", "decided", "code", "held_by"))
    rule_id = _text(fields["id"], f"{where}.id")
    where = f"rule {rule_id}"
    if _ID.fullmatch(rule_id) is None:
        raise RulesIndexError(f"{where}: an id is lowercase words, digits, dots and hyphens")
    code_absent = _absent(fields["code"], f"{where}.code")
    code: tuple[str, ...] | Absent
    if code_absent is not None:
        code = code_absent
    else:
        code = tuple(
            _text(item, f"{where}.code[{number}]")
            for number, item in enumerate(_sequence(fields["code"], f"{where}.code"))
        )
    held_absent = _absent(fields["held_by"], f"{where}.held_by")
    held: tuple[Ref, ...] | Absent = (
        held_absent
        if held_absent is not None
        else _refs(fields["held_by"], f"{where}.held_by", HELD_KINDS)
    )
    about = _refs(fields["about"], f"{where}.about", ABOUT_KINDS) if "about" in fields else ()
    note = _text(fields["note"], f"{where}.note") if "note" in fields else None
    return Rule(
        id=rule_id,
        group=_text(fields["group"], f"{where}.group"),
        rule=_text(fields["rule"], f"{where}.rule"),
        decided=_refs(fields["decided"], f"{where}.decided", DECIDED_KINDS),
        code=code,
        held_by=held,
        about=about,
        note=note,
    )


def _group(value: object, where: str) -> Group:
    fields = _mapping(value, where, ("id", "title", "about"), ("id", "title", "about"))
    return Group(
        id=_text(fields["id"], f"{where}.id"),
        title=_text(fields["title"], f"{where}.title"),
        about=_text(fields["about"], f"{where}.about"),
    )


def _record(value: object, where: str) -> Record:
    keys = ("number", "title", "status", "builds_on", "replaces")
    fields = _mapping(value, where, keys, ("number", "title", "status"))
    number = _text(fields["number"], f"{where}.number")
    if _RECORD_NUMBER.fullmatch(number) is None:
        raise RulesIndexError(f"{where}: a record number has four digits")
    builds_on: tuple[str, ...] = ()
    if "builds_on" in fields:
        builds_on = tuple(
            _text(item, f"record {number}.builds_on[{position}]")
            for position, item in enumerate(_sequence(fields["builds_on"], f"record {number}"))
        )
    replaces = (
        _text(fields["replaces"], f"record {number}.replaces") if "replaces" in fields else None
    )
    return Record(
        number=number,
        title=_text(fields["title"], f"record {number}.title"),
        status=_text(fields["status"], f"record {number}.status"),
        builds_on=builds_on,
        replaces=replaces,
    )


def _gap(value: object, where: str) -> Gap:
    fields = _mapping(value, where, ("number", "note"), ("number", "note"))
    return Gap(_text(fields["number"], f"{where}.number"), _text(fields["note"], f"{where}.note"))


def parse_index(data: bytes) -> Index:
    """The index in ``data``. Raises :class:`RulesIndexError` on any departure from its shape."""
    try:
        document = parse_yaml(data, unique_keys=True)
    except ValueError as exc:
        raise RulesIndexError(f"{INDEX}: {exc}") from exc
    fields = _mapping(
        document, str(INDEX), ("groups", "rules", "records", "gaps"), ("groups", "rules", "records")
    )
    groups = tuple(
        _group(item, f"groups[{n}]") for n, item in enumerate(_sequence(fields["groups"], "groups"))
    )
    rules = tuple(
        _rule(item, f"rules[{n}]") for n, item in enumerate(_sequence(fields["rules"], "rules"))
    )
    records = tuple(
        _record(item, f"records[{n}]")
        for n, item in enumerate(_sequence(fields["records"], "records"))
    )
    gaps = (
        tuple(_gap(item, f"gaps[{n}]") for n, item in enumerate(_sequence(fields["gaps"], "gaps")))
        if "gaps" in fields
        else ()
    )
    return Index(groups=groups, rules=rules, records=records, gaps=gaps)


def load_index(root: Path = ROOT) -> Index:
    return parse_index((root / INDEX).read_bytes())


# --------------------------------------------------------------------------- the repository


class Repository:
    """What the checks read of a checkout, each file read and parsed once."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self._texts: dict[PurePosixPath, str | None] = {}
        self._trees: dict[PurePosixPath, ast.Module | None] = {}

    def path(self, relative: str) -> PurePosixPath | None:
        """``relative`` as a path inside the checkout, or None if it could lead outside it."""
        path = PurePosixPath(relative)
        if path.is_absolute() or ".." in path.parts or "\\" in relative or not path.parts:
            return None
        return path

    def exists(self, path: PurePosixPath) -> bool:
        return (self.root / path).exists()

    def is_file(self, path: PurePosixPath) -> bool:
        return (self.root / path).is_file()

    def text(self, path: PurePosixPath) -> str | None:
        if path not in self._texts:
            try:
                self._texts[path] = (self.root / path).read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                self._texts[path] = None
        return self._texts[path]

    def module(self, path: PurePosixPath) -> ast.Module | None:
        if path not in self._trees:
            text = self.text(path)
            try:
                self._trees[path] = None if text is None else ast.parse(text, filename=str(path))
            except SyntaxError:
                self._trees[path] = None
        return self._trees[path]

    def records(self) -> dict[str, PurePosixPath]:
        """Every decision record of the checkout, by number."""
        found: dict[str, PurePosixPath] = {}
        directory = self.root / DECISIONS_DIR
        for entry in sorted(directory.iterdir()) if directory.is_dir() else []:
            match = _RECORD_FILE.fullmatch(entry.name)
            if match is not None:
                found[match.group(1)] = DECISIONS_DIR / entry.name
        return found

    def check_ids(self) -> tuple[str, ...]:
        """The ids of the checks of ``verify``, read from the literal table of the checks."""
        module = self.module(CHECKS_MODULE)
        if module is None:
            return ()
        for node in module.body:
            target = node.target if isinstance(node, ast.AnnAssign) else None
            if isinstance(node, ast.Assign) and len(node.targets) == 1:
                target = node.targets[0]
            value = node.value if isinstance(node, ast.Assign | ast.AnnAssign) else None
            if isinstance(target, ast.Name) and target.id == "_CHECKS" and value is not None:
                table = cast("tuple[tuple[str, str, str], ...]", ast.literal_eval(value))
                return tuple(row[0] for row in table)
        return ()


def _has_heading(text: str, section: str) -> bool:
    pattern = re.compile(rf"^#{{1,6}}\s+{re.escape(section)}(?:\.|\s|$)", re.MULTILINE)
    return pattern.search(text) is not None


def _headings(text: str) -> set[str]:
    return {
        match.group(1).strip() for match in re.finditer(r"^#{1,6}\s+(.+?)\s*$", text, re.MULTILINE)
    }


def defines_question(text: str, question: str) -> bool:
    """Whether ``text`` defines ``question``: in a heading, a bold bullet or a row's first cell.

    The id must stand on its own: Q13 is not found in Q130, nor Q1 in S15-Q1.
    """
    name = rf"(?<![\w-]){re.escape(question)}(?!\w)"
    pattern = re.compile(rf"^(?:#{{2,4}}\s+.*?{name}|-\s+\*\*{name}|\|\s*\**{name})", re.MULTILINE)
    return pattern.search(text) is not None


def _names_part(text: str, part: str) -> bool:
    """Whether a record names ``part``: as a word, or as item ``n`` under a heading ``X.``.

    ADR 0022 numbers its additions under "### D. Additions ..." as "1.", "2.", "3.", and
    other records call them D1, D2 and D3.
    """
    pattern = re.compile(rf"(?<![A-Za-z0-9]){re.escape(part)}(?![A-Za-z0-9])")
    if pattern.search(text) is not None:
        return True
    item = re.fullmatch(r"([A-Z])(\d+)", part)
    if item is None:
        return False
    section = re.search(
        rf"^#{{2,4}}\s+{item.group(1)}\.\s.*?$(.*?)(?=^#|\Z)", text, re.MULTILINE | re.DOTALL
    )
    return (
        section is not None
        and re.search(rf"^{item.group(2)}\.\s", section.group(1), re.MULTILINE) is not None
    )


def _symbol_in(body: Sequence[ast.stmt], name: str) -> Sequence[ast.stmt] | bool | None:
    """The body of class ``name`` in ``body``, True for any other definition, None if absent."""
    for node in body:
        if isinstance(node, ast.ClassDef) and node.name == name:
            return node.body
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name == name:
            return True
        if isinstance(node, ast.TypeAlias) and node.name.id == name:
            return True
        targets: list[ast.expr] = []
        if isinstance(node, ast.Assign):
            targets = list(node.targets)
        elif isinstance(node, ast.AnnAssign):
            targets = [node.target]
        if any(isinstance(target, ast.Name) and target.id == name for target in targets):
            return True
    return None


def find_symbol(module: ast.Module, dotted: str) -> bool:
    """Whether ``dotted`` (``name``, ``Class.name``, ...) is defined in ``module``."""
    body: Sequence[ast.stmt] = module.body
    parts = dotted.split(".")
    for position, part in enumerate(parts):
        found = _symbol_in(body, part)
        if found is None:
            return False
        if position == len(parts) - 1:
            return True
        if found is True:
            return False
        body = cast("Sequence[ast.stmt]", found)
    return False


def find_test(module: ast.Module, names: Sequence[str]) -> bool:
    """Whether the test ``names`` (``test`` or ``Class``, ``test``) is defined in ``module``."""
    body: Sequence[ast.stmt] = module.body
    for position, name in enumerate(names):
        last = position == len(names) - 1
        for node in body:
            if last and isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                if node.name == name:
                    return name.startswith("test")
            elif not last and isinstance(node, ast.ClassDef) and node.name == name:
                body = node.body
                break
        else:
            return False
    return False


# --------------------------------------------------------------------------- the checks


def _code_problem(repository: Repository, pointer: str) -> str | None:
    location, _, symbol = pointer.partition("::")
    path = repository.path(location)
    if path is None:
        return f"code {pointer!r}: not a path inside the checkout"
    if not repository.is_file(path):
        return f"code {pointer!r}: no such file"
    if not symbol:
        if path.suffix == ".py":
            return f"code {pointer!r}: a Python file is named with its function or class"
        return None
    if path.suffix != ".py":
        return f"code {pointer!r}: only a Python file has functions or classes"
    if not all(_IDENTIFIER.fullmatch(part) for part in symbol.split(".")):
        return f"code {pointer!r}: not a dotted name"
    module = repository.module(path)
    if module is None:
        return f"code {pointer!r}: the file does not parse"
    if not find_symbol(module, symbol):
        return f"code {pointer!r}: {symbol} is not defined in {path}"
    return None


def _test_problem(repository: Repository, pointer: str) -> str | None:
    location, _, name = pointer.partition("::")
    path = repository.path(location)
    if path is None or not name:
        return f"test {pointer!r}: expected <path>::<test>"
    in_tests = path.parts[0] == "tests" or (
        len(path.parts) > 2 and path.parts[0] == "adapters" and path.parts[2] == "tests"
    )
    if not in_tests or path.suffix != ".py" or not path.name.startswith("test_"):
        return f"test {pointer!r}: not a test module"
    module = repository.module(path) if repository.is_file(path) else None
    if module is None:
        return f"test {pointer!r}: no such test module"
    if not find_test(module, name.split("::")):
        return f"test {pointer!r}: no such test"
    return None


def _decided_problem(
    repository: Repository, ref: Ref, records: Mapping[str, PurePosixPath]
) -> str | None:
    def missing(what: str) -> str:
        return f"decided {ref.kind} {ref.value!r}: {what}"

    if ref.kind in ("spec", "policy"):
        source = SPEC if ref.kind == "spec" else POLICY
        if _SECTION.fullmatch(ref.value) is None:
            return missing("expected a section number")
        text = repository.text(source)
        if text is None or not _has_heading(text, ref.value):
            return missing(f"no such section in {source}")
        return None
    if ref.kind == "adr":
        number, _, part = ref.value.partition(" ")
        record = records.get(number)
        if record is None:
            return missing("no such decision record")
        text = repository.text(record) or ""
        if part and not _names_part(text, part):
            return missing(f"{record} does not name {part}")
        return None
    if ref.kind == "question":
        if _QUESTION.fullmatch(ref.value) is None:
            return missing("expected Q<number> or S15-Q<number>")
        for source in QUESTION_FILES:
            text = repository.text(source)
            if text is not None and defines_question(text, ref.value):
                return None
        return missing("no question file defines it")
    if ref.kind == "slice":
        text = repository.text(SLICE_PLAN) or ""
        if _SLICE_DECISION.fullmatch(ref.value) is None or not re.search(
            rf"^\|\s*{ref.value}\s*\|", text, re.MULTILINE
        ):
            return missing(f"no such decision in {SLICE_PLAN}")
        return None
    location, _, heading = ref.value.partition("#")
    path = repository.path(location)
    if path is None or not repository.is_file(path):
        return missing("no such file")
    if heading and heading not in _headings(repository.text(path) or ""):
        return missing(f"no such heading in {path}")
    return None


def pointer_problems(index: Index, root: Path = ROOT) -> list[str]:
    """Every pointer of the index that leads nowhere, as one line each."""
    repository = Repository(root)
    records = repository.records()
    checks = set(repository.check_ids())
    problems: list[str] = []
    for rule in index.rules:

        def report(problem: str | None, rule: Rule = rule) -> None:
            if problem is not None:
                problems.append(f"{rule.id}: {problem}")

        for ref in rule.decided:
            report(_decided_problem(repository, ref, records))
        if not isinstance(rule.code, Absent):
            for pointer in rule.code:
                report(_code_problem(repository, pointer))
        if not isinstance(rule.held_by, Absent):
            for ref in rule.held_by:
                if ref.kind == "test":
                    report(_test_problem(repository, ref.value))
                elif ref.kind == "fixture":
                    path = repository.path(ref.value)
                    if path is None or not repository.exists(path):
                        report(f"fixture {ref.value!r}: no such file or directory")
                elif ref.value not in checks:
                    report(f"check {ref.value!r}: no such check of verify")
        for ref in rule.about:
            if ref.kind == "check" and ref.value not in checks:
                report(f"about check {ref.value!r}: no such check of verify")
    return problems


def coverage_problems(
    index: Index,
    *,
    metrics: Iterable[str],
    limits: Iterable[str],
    root: Path = ROOT,
) -> list[str]:
    """What the index leaves out or repeats.

    Every check of ``verify``, every metric of the scorer registry, every published output limit
    and every decision record must have a rule that refers to it; ids and groups must be unique,
    and every group must be known and hold a rule.
    """
    repository = Repository(root)
    records = repository.records()
    checks = repository.check_ids()
    problems: list[str] = []

    seen: set[str] = set()
    for rule in index.rules:
        if rule.id in seen:
            problems.append(f"{rule.id}: the id is used more than once")
        seen.add(rule.id)
    groups = [group.id for group in index.groups]
    problems += [f"group {group}: listed more than once" for group in _repeated(groups)]
    for rule in index.rules:
        if rule.group not in groups:
            problems.append(f"{rule.id}: unknown group {rule.group!r}")
    problems += [
        f"group {group}: no rule belongs to it"
        for group in groups
        if not any(rule.group == group for rule in index.rules)
    ]

    referred: dict[str, set[str]] = {"check": set(), "metric": set(), "limit": set(), "adr": set()}
    for rule in index.rules:
        for ref in rule.about:
            referred[ref.kind].add(ref.value)
        if not isinstance(rule.held_by, Absent):
            referred["check"] |= {ref.value for ref in rule.held_by if ref.kind == "check"}
        referred["adr"] |= {ref.value.split(" ")[0] for ref in rule.decided if ref.kind == "adr"}

    known = {"metric": set(metrics), "limit": set(limits)}
    for rule in index.rules:
        for ref in rule.about:
            if ref.kind in known and ref.value not in known[ref.kind]:
                problems.append(f"{rule.id}: about {ref.kind} {ref.value!r}: no such {ref.kind}")
    problems += [
        f"check {check}: no rule refers to it" for check in checks if check not in referred["check"]
    ]
    problems += [
        f"metric {name}: no rule refers to it"
        for name in sorted(known["metric"])
        if name not in referred["metric"]
    ]
    problems += [
        f"limit {name}: no rule refers to it"
        for name in sorted(known["limit"])
        if name not in referred["limit"]
    ]
    problems += [
        f"decision record {number}: no rule refers to it"
        for number in records
        if number not in referred["adr"]
    ]
    return problems


def _repeated(values: Sequence[str]) -> list[str]:
    seen: set[str] = set()
    repeated: list[str] = []
    for value in values:
        if value in seen and value not in repeated:
            repeated.append(value)
        seen.add(value)
    return repeated


def _flat(text: str) -> str:
    return " ".join(text.replace("**", "").split())


def record_title(text: str, number: str) -> str | None:
    """The title of record ``number``: its first line, ``# NNNN — Title``, without the number.

    None if the first line has another shape or another number.
    """
    first = text.split("\n", 1)[0]
    match = re.fullmatch(r"#\s+(\d{4})\s+—\s+(.+?)\s*", first)
    return match.group(2) if match and match.group(1) == number else None


def record_status(text: str) -> str | None:
    """The status line of a record, with its continuation lines, flattened to one line."""
    match = re.search(
        r"^-\s+(?:\*\*)?Status:(?:\*\*)?\s*(.*?)(?=^-\s|^\s*$)", text, re.MULTILINE | re.DOTALL
    )
    return _flat(match.group(1)) if match else None


def record_problems(index: Index, root: Path = ROOT) -> list[str]:
    """Where the list of decision records departs from the records themselves.

    Every record is listed once, in order, with its own title, the opening words of its own
    status and only existing records as its basis; every number up to the last is a record
    or a listed gap.
    """
    repository = Repository(root)
    records = repository.records()
    problems: list[str] = []
    numbers = [record.number for record in index.records]
    problems += [f"record {number}: listed more than once" for number in _repeated(numbers)]
    if numbers != sorted(numbers):
        problems.append("records: not listed in the order of their numbers")
    gaps = {gap.number for gap in index.gaps}
    for number in records:
        if number not in numbers:
            problems.append(f"record {number}: {records[number]} is not listed")
    for record in index.records:
        path = records.get(record.number)
        if path is None:
            problems.append(f"record {record.number}: no such decision record")
            continue
        text = repository.text(path) or ""
        if record_title(text, record.number) != record.title:
            problems.append(f"record {record.number}: the title is not the record's own")
        status = record_status(text)
        if status is None or not status.startswith(_flat(record.status)):
            problems.append(f"record {record.number}: the status is not how the record begins it")
        for other in record.builds_on:
            if other not in records:
                problems.append(f"record {record.number}: builds on {other}, which does not exist")
    for gap in index.gaps:
        if gap.number in records:
            problems.append(f"gap {gap.number}: a record has that number")
    if records:
        last = int(max(records))
        for value in range(1, last + 1):
            number = f"{value:04d}"
            if number not in records and number not in gaps:
                problems.append(f"record {number}: neither a record nor a listed gap")
    return problems


# --------------------------------------------------------------------------- the pages


def _cell(text: str) -> str:
    return text.replace("|", "\\|")


def _decided_text(ref: Ref, records: Mapping[str, PurePosixPath]) -> str:
    if ref.kind == "spec":
        return f"SPEC §{ref.value}"
    if ref.kind == "policy":
        return f"policy §{ref.value}"
    if ref.kind == "adr":
        number, _, part = ref.value.partition(" ")
        path = records.get(number)
        name = f"ADR {number}" if path is None else f"[ADR {number}](decisions/{path.name})"
        return f"{name} {part}".rstrip()
    if ref.kind == "slice":
        return f"[S1 remainder](slices/s1-remainder.md) {ref.value}"
    if ref.kind == "doc":
        location, _, heading = ref.value.partition("#")
        return f"`{location}`" + (f', "{heading}"' if heading else "")
    return ref.value


def _held_text(ref: Ref) -> str:
    if ref.kind == "check":
        return f"verify {ref.value}"
    return f"`{ref.value}`"


def render_rules(index: Index, root: Path = ROOT) -> str:
    """The exact content of ``docs/rules.md``."""
    records = Repository(root).records()
    lines = [
        "# The rule index",
        "",
        f"Generated from `{INDEX}` by `{WRITER}`.",
        "Do not edit this page: change the YAML file and run the script.",
        f"`{TEST}` fails when this page is out of date,",
        "when a rule points at something that does not exist, and when a check of `verify`,",
        "a metric, a published output limit or a decision record has no rule.",
        "",
        "Each rule names where it was decided, the code that implements it and what holds it:",
        "a test, a fixture or a check of `docularity verify`.",
        "A rule without code or without anything that holds it says why.",
        "Decision records are listed in [`decisions/README.md`](decisions/README.md).",
        "",
        f"{len(index.rules)} rules in {len(index.groups)} groups:",
        "",
    ]
    for group in index.groups:
        count = sum(rule.group == group.id for rule in index.rules)
        lines.append(f"- {group.title}: {count}")
    for group in index.groups:
        lines += ["", f"## {group.title}", "", group.about, ""]
        lines += ["| Rule | Decided | Code | Held by |", "|---|---|---|---|"]
        for rule in index.rules:
            if rule.group != group.id:
                continue
            sentence = rule.rule if rule.note is None else f"{rule.rule} *Note:* {rule.note}"
            decided = "<br>".join(_decided_text(ref, records) for ref in rule.decided)
            code = (
                f"none: {rule.code.reason}"
                if isinstance(rule.code, Absent)
                else "<br>".join(f"`{pointer}`" for pointer in rule.code)
            )
            held = (
                f"none: {rule.held_by.reason}"
                if isinstance(rule.held_by, Absent)
                else "<br>".join(_held_text(ref) for ref in rule.held_by)
            )
            cells = [f"`{rule.id}`<br>{sentence}", decided, code, held]
            lines.append("| " + " | ".join(_cell(cell) for cell in cells) + " |")
    return "\n".join(lines) + "\n"


def render_decisions(index: Index, root: Path = ROOT) -> str:
    """The exact content of ``docs/decisions/README.md``."""
    records = Repository(root).records()
    cited: dict[str, int] = {}
    for rule in index.rules:
        for number in {ref.value.split(" ")[0] for ref in rule.decided if ref.kind == "adr"}:
            cited[number] = cited.get(number, 0) + 1
    lines = [
        "# Decision records",
        "",
        f"Generated from `{INDEX}` by `{WRITER}`.",
        "Do not edit this page: change the YAML file and run the script.",
        "",
        "Each record with its title, its status as the record states it (its opening words),",
        "the records it names as its basis, and what it replaces.",
        "The last column counts the rules of the [rule index](../rules.md) that cite the record.",
        "",
        "| Record | Title | Status | Builds on | Replaces | Rules |",
        "|---|---|---|---|---|---|",
    ]
    for record in index.records:
        path = records.get(record.number)
        number = record.number if path is None else f"[{record.number}]({path.name})"
        builds_on = ", ".join(record.builds_on) or "—"
        cells = [
            number,
            record.title,
            record.status,
            builds_on,
            record.replaces or "—",
            str(cited.get(record.number, 0)),
        ]
        lines.append("| " + " | ".join(_cell(cell) for cell in cells) + " |")
    if index.gaps:
        lines.append("")
        lines += [f"No record is numbered {gap.number}: {gap.note}" for gap in index.gaps]
    return "\n".join(lines) + "\n"


PAGES: Final[Mapping[PurePosixPath, Callable[[Index, Path], str]]] = {
    RULES_PAGE: render_rules,
    DECISIONS_PAGE: render_decisions,
}


def stale_pages(index: Index, root: Path = ROOT) -> list[str]:
    """The generated pages whose bytes differ from what the index gives now."""
    stale: list[str] = []
    for page, render in PAGES.items():
        path = root / page
        expected = render(index, root).encode("utf-8")
        if not path.is_file() or path.read_bytes() != expected:
            stale.append(f"{page}: out of date; run {WRITER}")
    return stale


def write_pages(root: Path = ROOT) -> list[PurePosixPath]:
    """Write both generated pages from the index of ``root``; return those that changed."""
    index = load_index(root)
    changed: list[PurePosixPath] = []
    for page, render in PAGES.items():
        path = root / page
        content = render(index, root).encode("utf-8")
        if not path.is_file() or path.read_bytes() != content:
            path.write_bytes(content)
            changed.append(page)
    return changed
