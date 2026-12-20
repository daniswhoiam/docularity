"""Mutation tests for V8: each one breaks a healthy run and expects V8 to fire.

V8: "Isolation: a fresh container and a fresh output directory for every
attempt, and no shared writable volumes between attempts."
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from docularity.adapters.runtime import IN_MOUNT, OUT_MOUNT, ContainerFacts, MountFact
from docularity.runner.layout import RunLayout
from docularity.verify import checks
from support.evidence_edits import (
    DAMAGES,
    SENTINEL,
    chained,
    checked,
    copied,
    edit_evidence,
    evidence_of,
    fired,
    for_attempt,
    make_resumed_run,
    make_run_reporting,
    mount_added,
    mount_at,
    mount_replaced,
    moved,
    replaced,
    source_renamed,
)
from support.factories import make_run_env
from support.fake_runtime import FakeRuntime
from support.pipeline import (
    DOCS,
    ENGINES,
    Json,
    ScoredRun,
    assert_passes,
    edit_jsonl,
    is_attempt,
    make_scored_run,
    mixed_behavior,
)
from support.templates import Template, alone

MOUNTS = (
    "container(s) whose mounts are not exactly a read-only bind at /in and a read-write bind "
    "at /out"
)


@pytest.fixture(autouse=True)
def v8_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    """verify runs V8 alone, found through the registry as always.

    The other checks have tests of their own; here they would only cost time
    and make these tests depend on code they do not test.
    """
    monkeypatch.setattr(
        checks,
        "_CHECKS",
        (("V8", "Isolation: fresh container and output directory per attempt", "v08_isolation"),),
    )


@pytest.fixture(scope="session")
def template(tmp_path_factory: pytest.TempPathFactory) -> Template:
    """steady converts everything; shaky ends in every status there is."""
    healthy = make_scored_run(tmp_path_factory.mktemp("v08"))
    with alone("V8"):
        report = healthy.verify()
    assert_passes(report, "V8")
    assert checked(report, "V8") == "12 container(s), 12 distinct output directories"
    return Template.of(healthy)


@pytest.fixture
def run(template: Template, tmp_path: Path) -> Iterator[ScoredRun]:
    yield from template.lend(tmp_path)


def findings(run: ScoredRun) -> str:
    return fired(run.verify(), "V8")


def reporting(
    tmp_path: Path, engine: str, doc_id: str, change: Callable[[ContainerFacts], ContainerFacts]
) -> str:
    """The findings of V8 on a run whose runtime reported ``change`` for one container."""
    return findings(make_run_reporting(tmp_path, for_attempt(engine, doc_id, change)))


# ---------------------------------------------------------------------------
# A fresh container for every attempt
# ---------------------------------------------------------------------------


def test_two_attempts_in_one_container_are_caught(tmp_path: Path) -> None:
    same = replaced(container_id="c" * 64)
    run = make_run_reporting(
        tmp_path,
        chained(
            for_attempt("steady", "alpha-doc-0", same), for_attempt("shaky", "beta-doc-2", same)
        ),
    )
    assert (
        "2 evidence record(s) naming a container another record names too: "
        "steady/default/alpha-doc-0#0, shaky/default/beta-doc-2#0"
    ) in findings(run)


def test_a_container_that_was_not_removed_is_caught(tmp_path: Path) -> None:
    text = reporting(tmp_path, "shaky", "beta-doc-0", replaced(removed=False))
    assert (
        "1 container(s) the runtime did not confirm as removed after their attempt, so that a "
        "later attempt could meet them again: shaky/default/beta-doc-0#0"
    ) in text


# ---------------------------------------------------------------------------
# A fresh output directory of the attempt's own
# ---------------------------------------------------------------------------


def test_an_output_directory_that_was_not_fresh_is_caught(run: ScoredRun) -> None:
    edit_evidence(run, "steady", "beta-doc-1", lambda record: record.update(output_dir_fresh=False))
    assert (
        "1 attempt(s) whose output directory the harness did not create fresh for them: "
        "steady/default/beta-doc-1#0"
    ) in findings(run)


def test_two_attempts_with_one_output_directory_are_caught(run: ScoredRun) -> None:
    """The definition of done's "caching or shared state": a second attempt is handed the
    first one's output directory, consistently in every field of its evidence."""
    first = evidence_of(run, "steady", "alpha-doc-0")

    def share(record: Json) -> None:
        record["output_dir"] = first["output_dir"]
        mount_at(record, OUT_MOUNT)["source"] = mount_at(first, OUT_MOUNT)["source"]

    edit_evidence(run, "steady", "alpha-doc-1", share)
    text = findings(run)
    assert (
        "2 attempt(s) sharing an output directory with another attempt: "
        "steady/default/alpha-doc-0#0, steady/default/alpha-doc-1#0"
    ) in text
    assert (
        "1 attempt(s) whose output directory is not the run layout's directory for that "
        "attempt: steady/default/alpha-doc-1#0"
    ) in text
    assert "2 attempt(s) whose directory mounted at /out another attempt mounted too" in text


def test_an_output_directory_outside_the_layout_is_caught(run: ScoredRun) -> None:
    def elsewhere(record: Json) -> None:
        mount = mount_at(record, OUT_MOUNT)
        run_dir = mount["source"].removesuffix(record["output_dir"])
        assert run_dir != mount["source"]
        record["output_dir"] = "outputs/cache/steady"
        mount["source"] = run_dir + record["output_dir"]

    edit_evidence(run, "steady", "alpha-doc-2", elsewhere)
    text = findings(run)
    assert (
        "1 attempt(s) whose output directory is not the run layout's directory for that "
        "attempt: steady/default/alpha-doc-2#0"
    ) in text
    assert "directory mounted at /out is not" not in text, "the edit is consistent"


def test_an_input_directory_of_another_document_is_caught(run: ScoredRun) -> None:
    def other_document(record: Json) -> None:
        record["input_dir"] = "inputs/beta-doc-0"
        mount = mount_at(record, IN_MOUNT)
        mount["source"] = mount["source"].removesuffix("alpha-doc-0") + "beta-doc-0"

    edit_evidence(run, "shaky", "alpha-doc-0", other_document)
    text = findings(run)
    assert (
        "1 attempt(s) whose input directory is not the run layout's input directory of their "
        "document: shaky/default/alpha-doc-0#0"
    ) in text
    assert "an attempt of another document mounted too" in text


# ---------------------------------------------------------------------------
# What a container could write
# ---------------------------------------------------------------------------


def test_a_writable_root_filesystem_is_caught(tmp_path: Path) -> None:
    text = reporting(tmp_path, "steady", "alpha-doc-1", replaced(readonly_rootfs=False))
    assert "1 container(s) with a writable root filesystem: steady/default/alpha-doc-1#0" in text


def test_a_second_tmpfs_is_caught(tmp_path: Path) -> None:
    text = reporting(tmp_path, "shaky", "alpha-doc-0", replaced(tmpfs=("/tmp", "/var/tmp")))
    assert (
        "1 container(s) whose tmpfs mounts are not exactly one at /tmp: "
        "shaky/default/alpha-doc-0#0 ('/tmp', '/var/tmp')"
    ) in text


def test_a_missing_tmpfs_is_caught(tmp_path: Path) -> None:
    text = reporting(tmp_path, "shaky", "alpha-doc-0", replaced(tmpfs=()))
    assert "shaky/default/alpha-doc-0#0 (none)" in text


def test_many_tmpfs_mounts_are_listed_briefly(tmp_path: Path) -> None:
    tmpfs = ("/tmp", *(f"/scratch/{n}" for n in range(4)))
    text = reporting(tmp_path, "shaky", "alpha-doc-0", replaced(tmpfs=tmpfs))
    assert "('/tmp', '/scratch/0', '/scratch/1', and 2 more)" in text


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        (
            mount_added(
                MountFact("/var/lib/docker/volumes/cache/_data", "/root/.cache", True, "volume")
            ),
            "a 'volume' mount at '/root/.cache'",
        ),
        (
            mount_added(
                MountFact("/var/lib/docker/volumes/0123abcd/_data", "/data", True, "volume")
            ),
            "a 'volume' mount at '/data'",
        ),
        (mount_added(MountFact("/srv/shared", "/srv", True, "bind")), "a 'bind' mount at '/srv'"),
        (mount_replaced(IN_MOUNT, read_write=True), "/in mounted read-write"),
        (mount_replaced(OUT_MOUNT, read_write=False), "/out mounted read-only"),
        (mount_replaced(OUT_MOUNT, type="volume"), "/out is a 'volume' mount"),
        (mount_replaced(IN_MOUNT, destination="/input"), "no mount at /in"),
        (mount_added(MountFact("/srv/more", IN_MOUNT, False, "bind")), "2 mounts at /in"),
    ],
    ids=[
        "anonymous-volume",
        "named-volume",
        "third-bind",
        "writable-in",
        "read-only-out",
        "out-as-volume",
        "no-in",
        "second-in",
    ],
)
def test_a_mount_other_than_the_two_binds_is_caught(
    tmp_path: Path, change: Callable[[ContainerFacts], ContainerFacts], problem: str
) -> None:
    text = reporting(tmp_path, "steady", "beta-doc-2", change)
    assert f"1 {MOUNTS}: steady/default/beta-doc-2#0 ({problem}" in text


def test_many_extra_mounts_are_listed_briefly(tmp_path: Path) -> None:
    extras = tuple(MountFact(f"/srv/{n}", f"/mnt/{n}", True, "bind") for n in range(5))
    change = replaced(
        mounts=(
            MountFact("/r/inputs/beta-doc-2", IN_MOUNT, False, "bind"),
            MountFact("/r/outputs/steady/default/beta-doc-2/rep-0", OUT_MOUNT, True, "bind"),
            *extras,
        )
    )
    text = reporting(tmp_path, "steady", "beta-doc-2", change)
    assert (
        "(a 'bind' mount at '/mnt/0'; a 'bind' mount at '/mnt/1'; a 'bind' mount at '/mnt/2'; "
        "and 2 more mount(s))"
    ) in text


def test_reported_mount_values_are_cut_short_and_escaped(run: ScoredRun) -> None:
    destination = "/data\n" + "d" * 1000 + SENTINEL
    kind = "volume\x1b[2J" + "v" * 40 + SENTINEL
    extra = {"source": f"/{SENTINEL}", "destination": destination, "read_write": True}
    edit_evidence(
        run,
        "steady",
        "alpha-doc-0",
        lambda record: record["mounts"].append({**extra, "type": kind}),
    )
    text = findings(run)
    assert "a 'volume\\x1b[2J" in text
    assert SENTINEL not in text
    assert "\n" not in text
    assert len(text) < 1000


# ---------------------------------------------------------------------------
# Mount sources: nothing writable shared between attempts
# ---------------------------------------------------------------------------


def test_an_output_directory_mounted_by_two_attempts_is_caught(tmp_path: Path) -> None:
    """The runner gave each attempt its own directory, but the runtime mounted another one."""
    text = reporting(
        tmp_path,
        "steady",
        "alpha-doc-1",
        source_renamed(OUT_MOUNT, "/alpha-doc-1/", "/alpha-doc-0/"),
    )
    assert (
        "2 attempt(s) whose directory mounted at /out another attempt mounted too: "
        "steady/default/alpha-doc-0#0, steady/default/alpha-doc-1#0"
    ) in text
    assert (
        "1 attempt(s) whose directory mounted at /out is not the output directory their "
        "evidence names: steady/default/alpha-doc-1#0"
    ) in text


def test_an_output_directory_mounted_into_another_attempt_at_in_is_caught(tmp_path: Path) -> None:
    """One attempt reads what another one is writing."""

    def read_other_output(facts: ContainerFacts) -> ContainerFacts:
        (out,) = [mount for mount in facts.mounts if mount.destination == OUT_MOUNT]
        other = out.source.replace("/shaky/", "/steady/")
        return mount_replaced(IN_MOUNT, source=other)(facts)

    text = reporting(tmp_path, "shaky", "beta-doc-1", read_other_output)
    assert (
        "1 attempt(s) whose directory mounted at /out another attempt mounted too: "
        "steady/default/beta-doc-1#0"
    ) in text


def test_an_input_directory_shared_across_documents_is_caught(tmp_path: Path) -> None:
    text = reporting(
        tmp_path, "steady", "alpha-doc-1", source_renamed(IN_MOUNT, "/alpha-doc-1", "/alpha-doc-0")
    )
    assert (
        "3 attempt(s) whose directory mounted at /in an attempt of another document mounted "
        "too: steady/default/alpha-doc-0#0, steady/default/alpha-doc-1#0, "
        "shaky/default/alpha-doc-0#0"
    ) in text
    assert (
        "1 attempt(s) whose directory mounted at /in is not the input directory their evidence "
        "names: steady/default/alpha-doc-1#0"
    ) in text


def test_an_output_mount_from_elsewhere_is_caught_without_quoting_it(tmp_path: Path) -> None:
    source = f"/{SENTINEL}/outputs/steady/default/beta-doc-0"
    text = reporting(tmp_path, "steady", "beta-doc-0", mount_replaced(OUT_MOUNT, source=source))
    assert (
        "1 attempt(s) whose directory mounted at /out is not the output directory their "
        "evidence names: steady/default/beta-doc-0#0"
    ) in text
    assert SENTINEL not in text


def test_an_input_mount_from_elsewhere_is_caught(tmp_path: Path) -> None:
    source = "/srv/documents/beta-doc-0"
    text = reporting(tmp_path, "steady", "beta-doc-0", mount_replaced(IN_MOUNT, source=source))
    assert (
        "1 attempt(s) whose directory mounted at /in is not the input directory their evidence "
        "names: steady/default/beta-doc-0#0"
    ) in text


def test_a_mount_source_that_only_ends_like_the_directory_is_caught(run: ScoredRun) -> None:
    """Endings are compared as path components, not as text."""
    edit_evidence(
        run,
        "steady",
        "alpha-doc-0",
        lambda record: mount_at(record, IN_MOUNT).update(source="/srv/xinputs/alpha-doc-0"),
    )
    assert "is not the input directory their evidence names: steady/default/alpha-doc-0#0" in (
        findings(run)
    )


def rerooted(prefix: Callable[[Path], str]) -> Callable[[ContainerFacts], ContainerFacts]:
    """Facts whose /in and /out lie in another run directory: ``prefix(run directory)``.

    Each source keeps the ending the evidence names (``inputs/<doc>``,
    ``outputs/<engine>/<config>/<doc>/rep-<n>``), so only the run directory moves.
    """

    def change(facts: ContainerFacts) -> ContainerFacts:
        mounts: list[MountFact] = []
        for mount in facts.mounts:
            source = Path(mount.source)
            root = source.parents[1 if mount.destination == IN_MOUNT else 4]
            relative = source.relative_to(root).as_posix()
            mounts.append(dataclasses.replace(mount, source=f"{prefix(root)}/{relative}"))
        return dataclasses.replace(facts, mounts=tuple(mounts))

    return change


def test_a_container_whose_directories_lie_inside_another_attempts_output_is_caught(
    tmp_path: Path,
) -> None:
    """Shared writable state without a shared source: shaky's /in and /out lie inside the
    directory steady wrote to, which no comparison of whole sources or endings shows."""
    inside = rerooted(lambda root: f"{root}/outputs/steady/default/beta-doc-0/rep-0/nested")
    text = reporting(tmp_path, "shaky", "beta-doc-1", inside)
    assert (
        "2 attempt(s) with a mounted directory that lies inside, or contains, another directory "
        "mounted in the run: steady/default/beta-doc-0#0, shaky/default/beta-doc-1#0"
    ) in text
    assert "is not the" not in text, "both sources end as the evidence says"
    assert "different run directories" not in text, "both sources lie in one run directory"


def test_a_directory_inside_another_is_found_past_a_sibling_that_continues_its_name(
    tmp_path: Path,
) -> None:
    """``rep-0-sibling`` sorts between ``rep-0`` and ``rep-0/nested`` as text; directories
    are compared by their components."""
    within = "outputs/steady/default/beta-doc-0/rep-0"
    run = make_run_reporting(
        tmp_path,
        chained(
            for_attempt("shaky", "beta-doc-1", rerooted(lambda root: f"{root}/{within}/nested")),
            for_attempt("shaky", "beta-doc-2", rerooted(lambda root: f"{root}/{within}-sibling")),
        ),
    )
    assert (
        "2 attempt(s) with a mounted directory that lies inside, or contains, another directory "
        "mounted in the run: steady/default/beta-doc-0#0, shaky/default/beta-doc-1#0"
    ) in findings(run)


def test_the_host_root_mounted_anywhere_contains_every_directory(tmp_path: Path) -> None:
    host = mount_added(MountFact("/", "/host", False, "bind"))
    text = reporting(tmp_path, "steady", "alpha-doc-0", host)
    assert (
        "12 attempt(s) with a mounted directory that lies inside, or contains, another directory "
        "mounted in the run: steady/default/alpha-doc-0#0"
    ) in text


def test_an_input_directory_inside_another_documents_input_is_caught(tmp_path: Path) -> None:
    """A container whose /in holds another document: read-only, but no longer alone."""
    inside = rerooted(lambda root: f"{root}/inputs/beta-doc-0/nested")
    assert (
        "3 attempt(s) with a mounted directory that lies inside, or contains, another directory "
        "mounted in the run: steady/default/alpha-doc-2#0, steady/default/beta-doc-0#0, "
        "shaky/default/beta-doc-0#0"
    ) in reporting(tmp_path, "steady", "alpha-doc-2", inside)


def test_mounts_from_two_run_directories_in_one_container_are_caught(tmp_path: Path) -> None:
    """/out from a directory of another run, with the ending this attempt's would have."""
    to_elsewhere = rerooted(lambda _root: "/srv/another-run")

    def only_out(facts: ContainerFacts) -> ContainerFacts:
        (out,) = [mount for mount in to_elsewhere(facts).mounts if mount.destination == OUT_MOUNT]
        return mount_replaced(OUT_MOUNT, source=out.source)(facts)

    text = reporting(tmp_path, "steady", "beta-doc-0", only_out)
    assert (
        "1 attempt(s) whose directories mounted at /in and /out lie in different run "
        "directories: steady/default/beta-doc-0#0"
    ) in text
    assert "is not the" not in text, "both sources end as the evidence says"


def test_relative_mount_sources_are_caught(run: ScoredRun) -> None:
    """A relative source names no directory: it cannot be compared with any other."""

    def relative(record: Json) -> None:
        mount_at(record, IN_MOUNT)["source"] = record["input_dir"]
        mount_at(record, OUT_MOUNT)["source"] = record["output_dir"]

    edit_evidence(run, "shaky", "alpha-doc-1", relative)
    text = findings(run)
    assert (
        "1 attempt(s) whose directory mounted at /out is not the output directory their evidence "
        "names: shaky/default/alpha-doc-1#0"
    ) in text
    assert (
        "1 attempt(s) whose directory mounted at /in is not the input directory their evidence "
        "names: shaky/default/alpha-doc-1#0"
    ) in text


def test_mount_sources_that_climb_with_dotdot_are_caught(run: ScoredRun) -> None:
    """``/elsewhere/..`` hides that both directories lie inside another attempt's output."""
    other_out = mount_at(evidence_of(run, "steady", "beta-doc-0"), OUT_MOUNT)["source"]

    def climbing(record: Json) -> None:
        inside = f"/elsewhere/..{other_out}/nested"
        mount_at(record, IN_MOUNT)["source"] = f"{inside}/{record['input_dir']}"
        mount_at(record, OUT_MOUNT)["source"] = f"{inside}/{record['output_dir']}"

    edit_evidence(run, "shaky", "beta-doc-1", climbing)
    text = findings(run)
    assert (
        "whose directory mounted at /out is not the output directory their evidence names: "
        "shaky/default/beta-doc-1#0"
    ) in text
    assert (
        "whose directory mounted at /in is not the input directory their evidence names: "
        "shaky/default/beta-doc-1#0"
    ) in text


def test_a_nul_in_a_mount_source_is_caught(tmp_path: Path) -> None:
    """No path holds a NUL. A source that did would sort between a directory and the ones
    inside it, and hide that shaky's beta-doc-1 container wrote inside steady's output."""
    within = "outputs/steady/default/beta-doc-0/rep-0"
    run = make_run_reporting(
        tmp_path,
        chained(
            for_attempt("shaky", "beta-doc-1", rerooted(lambda root: f"{root}/{within}/z")),
            for_attempt("shaky", "beta-doc-2", rerooted(lambda root: f"{root}/{within}\0x")),
        ),
    )
    text = findings(run)
    assert "is not the input directory their evidence names: shaky/default/beta-doc-2#0" in text
    assert (
        "2 attempt(s) with a mounted directory that lies inside, or contains, another directory "
        "mounted in the run: steady/default/beta-doc-0#0, shaky/default/beta-doc-1#0"
    ) in text


# ---------------------------------------------------------------------------
# Evidence: one record for every attempt of the log
# ---------------------------------------------------------------------------


def test_an_attempt_without_evidence_is_caught(run: ScoredRun) -> None:
    edit_jsonl(
        run.layout.evidence,
        lambda records: [r for r in records if not is_attempt(r, "steady", "beta-doc-2")],
    )
    assert (
        "cannot show that a fresh, isolated container ran for 1 attempt(s) without an evidence "
        "record: steady/default/beta-doc-2#0"
    ) in findings(run)


def test_an_attempt_with_two_evidence_records_is_caught(run: ScoredRun) -> None:
    edit_jsonl(run.layout.evidence, lambda records: [*records, dict(records[11])])
    assert (
        "cannot show that a fresh, isolated container ran for 1 attempt(s) with more than one "
        "evidence record: shaky/default/beta-doc-2#0"
    ) in findings(run)


def test_two_emptied_logs_are_caught(run: ScoredRun) -> None:
    """No attempt and no container: nothing is left that could be isolated or not."""
    run.layout.attempts.write_text("", encoding="utf-8")
    run.layout.evidence.write_text("", encoding="utf-8")
    assert (
        "cannot show that a fresh, isolated container ran: neither the attempt log nor "
        "evidence.jsonl holds a record"
    ) in findings(run)


# ---------------------------------------------------------------------------
# Healthy runs that must not fire
# ---------------------------------------------------------------------------


def test_two_repetitions_pass(tmp_path: Path) -> None:
    """Both engines and both repetitions mount each document's one input directory."""
    report = make_scored_run(tmp_path, repetitions=2).verify()
    assert_passes(report, "V8")
    assert checked(report, "V8") == "24 container(s), 24 distinct output directories"


def test_a_run_moved_after_the_run_passes(run: ScoredRun) -> None:
    """Every mount source names where the run directory was, not where it is."""
    assert_passes(moved(run).verify(), "V8")


@pytest.mark.parametrize("move", [False, True], ids=["in-place", "moved-before-resume"])
def test_a_resumed_run_passes(tmp_path: Path, move: bool) -> None:
    """Moved before it resumed, its containers mounted directories under two different roots."""
    assert_passes(make_resumed_run(tmp_path, move_before_resume=move).verify(), "V8")


def test_a_copied_run_directory_passes(run: ScoredRun) -> None:
    """The original stays where every source names it; the copy is verified."""
    assert_passes(copied(run).verify(), "V8")


def test_a_run_of_one_engine_on_one_document_passes(tmp_path: Path) -> None:
    report = make_scored_run(tmp_path, docs=DOCS[:1], engines=("steady",)).verify()
    assert_passes(report, "V8")
    assert checked(report, "V8") == "1 container(s), 1 distinct output directories"


def test_a_run_executed_in_parallel_passes(tmp_path: Path) -> None:
    """Four containers at a time: evidence in completion order, inputs staged concurrently."""
    env = make_run_env(tmp_path, docs=DOCS, engines=ENGINES, repetitions=2)
    outcome = env.execute(FakeRuntime(mixed_behavior), jobs=4)
    run = ScoredRun(env=env, layout=RunLayout(outcome.run_dir))
    assert_passes(run.verify(), "V8")


# ---------------------------------------------------------------------------
# Damaged files: V8 fails without raising and without quoting them
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("damage", sorted(DAMAGES))
@pytest.mark.parametrize("name", ["attempts.jsonl", "evidence.jsonl"])
def test_a_damaged_run_file_fails_v8_without_echo(run: ScoredRun, name: str, damage: str) -> None:
    DAMAGES[damage](run.run_dir / name)
    text = findings(run)
    assert f"cannot check isolation: {name}" in text
    assert SENTINEL not in text
