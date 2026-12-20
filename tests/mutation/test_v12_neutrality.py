"""Mutation tests for V12: each one breaks a healthy setup and expects V12 to fire.

V12: "Neutrality lint: core packages contain no engine names or engine-specific
branches. Engine names may appear only under adapters/."

The core under test is a copy of one small module of the real core in a
directory of its own, so that a test can break it. The fake adapters of the run
are called ``steady`` and ``shaky`` (engines ``steady-engine`` and
``shaky-engine``); those words occur nowhere in that module.
"""

from __future__ import annotations

import json
import os
import shutil
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from docularity.adapters.runtime import ContainerRequest
from docularity.paths import core_package
from docularity.report.build import report_run
from docularity.runner.execute import RunError
from docularity.scoring.run import score_run
from docularity.verify import checks
from docularity.verify.checks import all_checks
from docularity.verify.checks.v12_neutrality import check as v12_check
from docularity.verify.model import CheckResult, VerifyReport
from docularity.verify.run import verify_run
from support.factories import make_run_env, write_adapter
from support.fake_runtime import (
    FakeBehavior,
    FakeRuntime,
    doc_of,
    markdown_for,
    ok_by_doc,
    ok_markdown,
    runtime_failure,
)
from support.pipeline import (
    ALL_METRICS,
    DOCS,
    ENGINES,
    WITH_BASELINES,
    ScoredRun,
    assert_passes,
    baseline_behavior,
    make_scored_run,
    one_repetition_fails,
)
from support.templates import Template

SENTINEL = "SENTINEL-6a5b4c3d2e1f"

#: The module of the real core that the tests copy and break. It compares
#: adapter names with the baseline constants, which must not fire.
MODULE = "baselines.py"

BRANCHES = "place(s) in the core that branch on which engine or adapter something is"


@pytest.fixture(autouse=True)
def v12_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    """verify runs V12 alone, found through the registry as always.

    The other checks have tests of their own; here they would only cost time
    and make these tests depend on code they do not test.
    """
    monkeypatch.setattr(checks, "_CHECKS", (("V12", "Neutrality lint", "v12_neutrality"),))


@pytest.fixture(scope="session")
def template(tmp_path_factory: pytest.TempPathFactory) -> Template:
    return Template.of(make_scored_run(tmp_path_factory.mktemp("v12") / "work"))


@pytest.fixture
def run(template: Template, tmp_path: Path) -> Iterator[ScoredRun]:
    yield from template.lend(tmp_path / "work")


@pytest.fixture
def core(tmp_path: Path, run: ScoredRun) -> Path:
    """A one-module core on which V12 passes for the run."""
    directory = tmp_path / "core"
    directory.mkdir()
    shutil.copyfile(core_package() / MODULE, directory / MODULE)
    report = run.verify(core_dir=directory)
    assert_passes(report, "V12")
    assert v12(report).checked == (
        f"1 file(s) of the core with {lines(directory / MODULE)} line(s), 1 of them Python "
        "modules, against 4 name(s) from 2 adapter description(s) and 2 engine(s) of the receipt"
    )
    return directory


def v12(report: VerifyReport) -> CheckResult:
    return next(result for result in report.results if result.id == "V12")


def findings(run: ScoredRun, **overrides: object) -> str:
    """V12's findings on the run; V12 must have fired and must not echo the sentinel."""
    report = run.verify(**overrides)
    assert "V12" in report.failed_ids, f"V12 did not fire: {report.failed_ids}"
    text = " ".join(v12(report).findings)
    assert SENTINEL not in text
    return text


def lines(path: Path) -> int:
    return len(path.read_text(encoding="utf-8").splitlines())


def append(path: Path, text: str) -> int:
    """Append ``text`` to ``path``; the number of the line its first line lands on."""
    first = lines(path) + 1
    with path.open("a", encoding="utf-8") as handle:
        handle.write(text)
    return first


# ---------------------------------------------------------------------------
# The check is found, and healthy setups pass
# ---------------------------------------------------------------------------


def test_v12_is_registered() -> None:
    assert next(c for c in all_checks() if c.id == "V12").run is v12_check


def test_the_real_core_passes_against_the_adapters_of_the_run(run: ScoredRun) -> None:
    """The core that is running, linted for steady and shaky (and their engines)."""
    report = run.verify()
    assert_passes(report, "V12")
    assert "against 4 name(s) from 2 adapter description(s)" in v12(report).checked


def test_comparing_identities_with_the_baseline_constants_passes(
    core: Path, run: ScoredRun
) -> None:
    """The way the core is allowed to tell a baseline from an engine."""
    append(
        core / MODULE,
        "\n\ndef named_baseline(adapter: str, other_adapter: str) -> bool:\n"
        "    return adapter == EMPTY or adapter in BASELINE_ADAPTERS or adapter == other_adapter\n",
    )
    assert_passes(run.verify(core_dir=core), "V12")


def test_the_adapter_names_of_baselines_in_the_run_are_not_engine_names(
    tmp_path: Path, core: Path
) -> None:
    """The module names both baselines; a run that includes them still passes. What each
    baseline's description calls its engine is linted like any other name."""
    with_baselines = make_scored_run(
        tmp_path / "baselines",
        engines=WITH_BASELINES,
        behavior=baseline_behavior,
        metrics=ALL_METRICS,
    )
    report = with_baselines.verify(core_dir=core)
    assert_passes(report, "V12")
    # steady and steady-engine, plus the two baselines' engine names.
    assert "against 4 name(s) from 3 adapter description(s) and 3 engine(s)" in v12(report).checked


def test_a_run_with_several_repetitions_passes(tmp_path: Path, core: Path) -> None:
    repeated = make_scored_run(tmp_path / "rep", repetitions=2, behavior=one_repetition_fails)
    assert_passes(repeated.verify(core_dir=core), "V12")


def test_a_resumed_run_passes(tmp_path: Path, core: Path) -> None:
    env = make_run_env(tmp_path / "resumed", docs=DOCS, engines=ENGINES)
    seen = 0

    def interrupted(request: ContainerRequest) -> FakeBehavior:
        nonlocal seen
        seen += 1
        if seen == 4:
            return runtime_failure()
        return ok_markdown(markdown_for(doc_of(request)))

    run_dir = env.runs_root / "resumed"
    with pytest.raises(RunError):
        env.execute(FakeRuntime(interrupted), run_dir=run_dir)
    outcome = env.execute(FakeRuntime(ok_by_doc), run_dir=run_dir)
    assert (outcome.skipped, outcome.complete) == (3, True)
    score_run(run_dir)
    report_run(run_dir)
    report = verify_run(run_dir, adapters_dir=env.adapters_dir, core_dir=core, write=False)
    assert_passes(report, "V12")


def test_a_moved_run_directory_passes(run: ScoredRun, core: Path, tmp_path: Path) -> None:
    moved = tmp_path / "elsewhere" / "run"
    moved.parent.mkdir()
    run.run_dir.rename(moved)
    report = verify_run(moved, adapters_dir=run.env.adapters_dir, core_dir=core, write=False)
    assert_passes(report, "V12")


# ---------------------------------------------------------------------------
# Engine names and engine-specific branches in the core
# ---------------------------------------------------------------------------


def test_an_engine_specific_branch_in_core_is_caught(run: ScoredRun, core: Path) -> None:
    """SPEC 3.8's example, branching on the name of an adapter of the run."""
    first = append(
        core / MODULE,
        '\n\ndef special_case(engine: str) -> bool:\n    if engine == "steady":\n'
        "        return True\n    return False\n",
    )
    line = first + 3
    text = findings(run, core_dir=core)
    assert f"1 place(s) in the core naming 'steady': {MODULE}:{line}" in text
    assert f"{BRANCHES}, against a string literal: {MODULE}:{line} (comparison)" in text


def test_a_branch_on_an_engine_without_an_adapter_here_is_caught(
    run: ScoredRun, core: Path
) -> None:
    """Rule 2 alone: the literals name no engine anyone knows of."""
    first = append(
        core / MODULE,
        '\n\ndef pick(engine: str) -> bool:\n    return engine in ("unheard-of", "another")\n',
    )
    text = findings(run, core_dir=core)
    assert f"{BRANCHES}, against a string literal: {MODULE}:{first + 3} (comparison)" in text
    assert "naming" not in text


def test_a_lookup_and_a_match_on_identity_are_caught(run: ScoredRun, core: Path) -> None:
    first = append(
        core / MODULE,
        "\n\ndef timeout(adapter: str) -> float:\n"
        '    return {"slow-one": 120.0}.get(adapter, 60.0)\n\n\n'
        "def label(spec: object) -> str:\n"
        "    match spec:\n"
        '        case Spec(engine="other-one"):\n'
        '            return "other"\n'
        "    return spec\n",
    )
    text = findings(run, core_dir=core)
    assert f"{MODULE}:{first + 3} (lookup)" in text
    assert f"{MODULE}:{first + 8} (match pattern)" in text


def test_a_branch_through_a_local_name_and_a_method_is_caught(run: ScoredRun, core: Path) -> None:
    """A literal bound inside a function, lowered, and looked for among the engines."""
    first = append(
        core / MODULE,
        "\n\ndef special(engines: list[str]) -> bool:\n"
        '    preferred = "Unheard-Of"\n'
        "    return preferred.lower() in engines\n",
    )
    text = findings(run, core_dir=core)
    assert f"{BRANCHES}, against a string literal: {MODULE}:{first + 4} (comparison)" in text


def test_a_module_in_another_source_encoding_is_caught(run: ScoredRun, core: Path) -> None:
    """Python decodes the escapes and runs a name the lint, reading UTF-8, would not see."""
    (core / "hidden.py").write_text(
        "# -*- coding: unicode_escape -*-\nLABEL = '\\x73teady'\n", encoding="utf-8"
    )
    text = findings(run, core_dir=core)
    assert (
        f"1 {UNLINTABLE}: hidden.py (declares a source encoding other than UTF-8, which the "
        "lint does not read)"
    ) in text


def test_an_engine_name_in_a_comment_is_caught(run: ScoredRun, core: Path) -> None:
    line = append(core / MODULE, f"# rounds the way shaky expects {SENTINEL}\n")
    assert f"1 place(s) in the core naming 'shaky': {MODULE}:{line}" in findings(run, core_dir=core)


def test_an_engine_name_in_a_docstring_is_caught(run: ScoredRun, core: Path) -> None:
    first = append(
        core / MODULE, '\n\ndef helper() -> None:\n    """Like the SteadyEngine does."""\n'
    )
    assert f"naming 'steady-engine': {MODULE}:{first + 3}" in findings(run, core_dir=core)


def test_an_engine_name_in_a_data_file_is_caught(run: ScoredRun, core: Path) -> None:
    data = core / "data" / "defaults.json"
    data.parent.mkdir()
    data.write_text(json.dumps({"preferred": "Shaky Engine"}, indent=2) + "\n", encoding="utf-8")
    assert "naming 'shaky-engine': data/defaults.json:2" in findings(run, core_dir=core)


def test_an_engine_name_in_a_file_name_is_caught(run: ScoredRun, core: Path) -> None:
    (core / "steady_quirks.py").write_text("value = 1\n", encoding="utf-8")
    assert "naming 'steady': steady_quirks.py (in its path)" in findings(run, core_dir=core)


def test_an_engine_name_only_the_receipt_knows_is_caught(run: ScoredRun, core: Path) -> None:
    """An engine whose adapter is gone from the adapters directory is still an engine."""
    shutil.rmtree(run.env.adapters_dir / "shaky")
    line = append(core / MODULE, "SHAKY_TIMEOUT = 3\n")
    assert f"naming 'shaky': {MODULE}:{line}" in findings(run, core_dir=core)


def test_an_engine_display_name_only_the_receipt_knows_is_caught(
    run: ScoredRun, core: Path
) -> None:
    """The receipt's ``engine`` field is searched as well as its ``adapter`` field."""
    shutil.rmtree(run.env.adapters_dir / "shaky")
    line = append(core / MODULE, "# as the Shaky Engine rounds\n")
    assert f"naming 'shaky-engine': {MODULE}:{line}" in findings(run, core_dir=core)


def test_an_adapter_named_like_an_ordinary_word_of_the_core_is_caught_by_design(
    tmp_path: Path, core: Path
) -> None:
    """The copied module uses the word "bound"; an adapter of that name is named in the core."""
    plain = make_scored_run(
        tmp_path / "plain",
        engines=("bound",),
        behavior=lambda request: ok_markdown(markdown_for(doc_of(request))),
    )
    assert "naming 'bound'" in findings(plain, core_dir=core)


# ---------------------------------------------------------------------------
# Where the names come from
# ---------------------------------------------------------------------------


def with_name_in_core(core: Path) -> int:
    return append(core / MODULE, "# steady\n")


def test_a_missing_adapters_directory_falls_back_on_the_receipt(
    run: ScoredRun, core: Path, tmp_path: Path
) -> None:
    line = with_name_in_core(core)
    text = findings(run, core_dir=core, adapters_dir=tmp_path / "nowhere")
    assert f"cannot list the adapters directory {tmp_path / 'nowhere'}" in text
    assert f"naming 'steady': {MODULE}:{line}" in text


def test_an_empty_adapters_directory_falls_back_on_the_receipt(
    run: ScoredRun, core: Path, tmp_path: Path
) -> None:
    line = with_name_in_core(core)
    (tmp_path / "no-adapters").mkdir()
    text = findings(run, core_dir=core, adapters_dir=tmp_path / "no-adapters")
    assert f"the adapters directory {tmp_path / 'no-adapters'} holds no adapter" in text
    assert f"naming 'steady': {MODULE}:{line}" in text


def test_unknown_adapters_fall_back_on_the_receipt(run: ScoredRun, core: Path) -> None:
    line = with_name_in_core(core)
    text = findings(run, core_dir=core, adapters_dir=None, repo=None)
    assert "cannot read the adapter descriptions: the adapters of the harness are unknown" in text
    assert f"naming 'steady': {MODULE}:{line}" in text


def test_a_missing_receipt_falls_back_on_the_adapters(run: ScoredRun, core: Path) -> None:
    line = with_name_in_core(core)
    run.layout.receipt.unlink()
    text = findings(run, core_dir=core)
    assert "cannot read the engines of the receipt: receipt.json is missing" in text
    assert f"naming 'steady': {MODULE}:{line}" in text


NOTHING = "there is no engine name to lint the core against"


@pytest.mark.parametrize("adapters", ["missing", "empty"])
def test_no_adapters_and_no_receipt_is_nothing_to_lint_against(
    run: ScoredRun, core: Path, tmp_path: Path, adapters: str
) -> None:
    directory = tmp_path / "adapters-here"
    if adapters == "empty":
        directory.mkdir()
    run.layout.receipt.unlink()
    text = findings(run, core_dir=core, adapters_dir=directory)
    assert "cannot read the engines of the receipt" in text
    assert NOTHING in text


def test_an_engine_passed_off_as_a_baseline_is_still_linted(tmp_path: Path, core: Path) -> None:
    """Calling an adapter ``empty`` exempts that name, not what the adapter says its engine is."""
    baselines = make_scored_run(
        tmp_path / "only",
        engines=("empty", "raw-text"),
        behavior=baseline_behavior,
        metrics=ALL_METRICS,
    )
    report = baselines.verify(core_dir=core)
    assert_passes(report, "V12")
    assert "against 2 name(s) from 2 adapter description(s) and 2 engine(s)" in v12(report).checked

    # The description of the empty baseline now names an engine the core mentions.
    (core / "notes.txt").write_text("handled like Paper Owl output\n", encoding="utf-8")
    description = baselines.env.adapters_dir / "empty" / "adapter.yaml"
    text = description.read_text(encoding="utf-8")
    assert text.count("engine: empty-engine") == 1
    description.write_text(text.replace("engine: empty-engine", "engine: Paper Owl"), "utf-8")
    assert "notes.txt" in findings(baselines, core_dir=core)


def test_a_description_that_cannot_be_loaded_is_caught_and_its_directory_name_linted(
    run: ScoredRun, core: Path
) -> None:
    """Without the receipt, only the directory name says that steady is an engine."""
    (run.env.adapters_dir / "steady" / "adapter.yaml").write_text(
        f"name: [{SENTINEL}\n", encoding="utf-8"
    )
    run.layout.receipt.unlink()
    line = with_name_in_core(core)
    text = findings(run, core_dir=core)
    assert "the adapter description in 'steady' cannot be loaded (adapter.yaml: not valid" in text
    assert f"naming 'steady': {MODULE}:{line}" in text


def test_an_engine_name_without_letters_or_digits_is_caught(run: ScoredRun, core: Path) -> None:
    write_adapter(run.env.adapters_dir, "odd")
    description = run.env.adapters_dir / "odd" / "adapter.yaml"
    text = description.read_text(encoding="utf-8").replace("engine: odd-engine", 'engine: "--"')
    description.write_text(text, encoding="utf-8")
    assert (
        "the adapter description in 'odd' gives a name without any letter or digit, which the "
        "lint cannot search for"
    ) in findings(run, core_dir=core)


# ---------------------------------------------------------------------------
# The core itself
# ---------------------------------------------------------------------------


def test_a_core_that_does_not_exist_is_caught(run: ScoredRun, tmp_path: Path) -> None:
    text = findings(run, core_dir=tmp_path / "nowhere")
    assert f"the core package at {tmp_path / 'nowhere'} cannot be linted: it does not exist" in text


def test_an_empty_core_is_caught(run: ScoredRun, tmp_path: Path) -> None:
    (tmp_path / "hollow").mkdir()
    assert f"the core package at {tmp_path / 'hollow'} holds no file to lint" in findings(
        run, core_dir=tmp_path / "hollow"
    )


UNLINTABLE = "file(s) of the core that cannot be linted and so cannot be shown to be neutral"


def _compiled(core: Path) -> str:
    (core / "fast.pyc").write_bytes(b"\xcb\r\r\n" + SENTINEL.encode())
    return "fast.pyc (compiled code, which the lint cannot read)"


def _undecodable(core: Path) -> str:
    (core / "notes.txt").write_bytes(SENTINEL.encode() + b"\xff")
    return f"notes.txt (not valid UTF-8 (byte {len(SENTINEL)}))"


def _unparseable(core: Path) -> str:
    (core / "broken.py").write_text(f"def broken(: {SENTINEL}\n", encoding="utf-8")
    return "broken.py (does not parse as Python (line 1))"


def _fifo(core: Path) -> str:
    os.mkfifo(core / "pipe.py")
    return "pipe.py (is not a regular file)"


def _huge(core: Path) -> str:
    with (core / "huge.py").open("wb") as handle:
        handle.truncate(1 << 43)
    return "huge.py (is larger than 4194304 bytes)"


def _linked_directory(core: Path) -> str:
    target = core.parent / "elsewhere"
    target.mkdir()
    (target / "module.py").write_text(f'if engine == "{SENTINEL}": pass\n', encoding="utf-8")
    (core / "linked").symlink_to(target, target_is_directory=True)
    return "linked (a symbolic link to a directory, which the lint does not follow)"


CORE_DAMAGE: dict[str, Callable[[Path], str]] = {
    "compiled": _compiled,
    "undecodable": _undecodable,
    "unparseable": _unparseable,
    "fifo": _fifo,
    "huge": _huge,
    "linked-directory": _linked_directory,
}


@pytest.mark.parametrize("damage", CORE_DAMAGE.values(), ids=CORE_DAMAGE.keys())
def test_a_file_of_the_core_that_cannot_be_linted_is_caught_without_echo(
    run: ScoredRun, core: Path, damage: Callable[[Path], str]
) -> None:
    expected = damage(core)
    assert f"1 {UNLINTABLE}: {expected}" in findings(run, core_dir=core)


@pytest.mark.skipif(os.geteuid() == 0, reason="permission bits do not stop root from reading")
def test_an_unreadable_file_of_the_core_is_caught(run: ScoredRun, core: Path) -> None:
    (core / MODULE).chmod(0)
    try:
        text = findings(run, core_dir=core)
    finally:
        (core / MODULE).chmod(0o644)
    assert f"{MODULE} (cannot be read (Permission denied))" in text


def test_compiled_caches_are_not_linted(run: ScoredRun, core: Path) -> None:
    cache = core / "__pycache__"
    cache.mkdir()
    (cache / "baselines.cpython-312.pyc").write_bytes(b"\xcb\r\r\nsteady" + SENTINEL.encode())
    assert_passes(run.verify(core_dir=core), "V12")


# ---------------------------------------------------------------------------
# What V12 reads from the run and the adapters, damaged
# ---------------------------------------------------------------------------


def outside_secret(run: ScoredRun) -> Path:
    secret = run.env.root.parent / "outside" / "secret.json"
    secret.parent.mkdir(parents=True, exist_ok=True)
    secret.write_text(json.dumps({"engines": [SENTINEL]}), encoding="utf-8")
    return secret


def _missing(path: Path, run: ScoredRun) -> None:
    path.unlink()


def _directory(path: Path, run: ScoredRun) -> None:
    path.unlink()
    (path / "inside").mkdir(parents=True)


def _garbage(path: Path, run: ScoredRun) -> None:
    path.write_bytes(b"\xff{" + SENTINEL.encode() + b": [")


def _fifo_in_place(path: Path, run: ScoredRun) -> None:
    path.unlink()
    os.mkfifo(path)


def _huge_in_place(path: Path, run: ScoredRun) -> None:
    path.unlink()
    with path.open("wb") as handle:
        handle.truncate(1 << 43)


def _link_to_secret(path: Path, run: ScoredRun) -> None:
    path.unlink()
    path.symlink_to(outside_secret(run))


FILE_DAMAGE: dict[str, Callable[[Path, ScoredRun], None]] = {
    "missing": _missing,
    "directory": _directory,
    "garbage": _garbage,
    "fifo": _fifo_in_place,
    "huge": _huge_in_place,
    "link-to-a-secret": _link_to_secret,
}


@pytest.mark.parametrize("damage", FILE_DAMAGE.values(), ids=FILE_DAMAGE.keys())
def test_a_damaged_receipt_fails_without_echo(
    run: ScoredRun, core: Path, damage: Callable[[Path, ScoredRun], None]
) -> None:
    damage(run.layout.receipt, run)
    assert "cannot read the engines of the receipt" in findings(run, core_dir=core)


@pytest.mark.parametrize("damage", FILE_DAMAGE.values(), ids=FILE_DAMAGE.keys())
def test_a_damaged_adapter_description_fails_without_echo(
    run: ScoredRun, core: Path, damage: Callable[[Path, ScoredRun], None]
) -> None:
    damage(run.env.adapters_dir / "shaky" / "adapter.yaml", run)
    text = findings(run, core_dir=core)
    assert "the adapter description in 'shaky' cannot be loaded" in text
    assert str(run.env.adapters_dir) not in text
