"""Mutation tests for V7: each one breaks a healthy run and expects V7 to fire.

V7: "Adapters ran with networking disabled."
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from docularity.verify import checks
from support.evidence_edits import (
    DAMAGES,
    SENTINEL,
    checked,
    edit_evidence,
    fired,
    for_attempt,
    for_every_attempt,
    make_resumed_run,
    make_run_reporting,
    moved,
    replaced,
)
from support.pipeline import (
    ScoredRun,
    assert_passes,
    edit_jsonl,
    is_attempt,
    make_scored_run,
)
from support.templates import Template, alone


@pytest.fixture(autouse=True)
def v7_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    """verify runs V7 alone, found through the registry as always.

    The other checks have tests of their own; here they would only cost time
    and make these tests depend on code they do not test.
    """
    monkeypatch.setattr(
        checks, "_CHECKS", (("V7", "Adapters ran with networking disabled", "v07_network"),)
    )


@pytest.fixture(scope="session")
def template(tmp_path_factory: pytest.TempPathFactory) -> Template:
    """steady converts everything; shaky ends in every status there is."""
    healthy = make_scored_run(tmp_path_factory.mktemp("v07"))
    with alone("V7"):
        report = healthy.verify()
    assert_passes(report, "V7")
    assert (
        checked(report, "V7") == "12 container(s) against network mode 'none' and no other network"
    )
    return Template.of(healthy)


@pytest.fixture
def run(template: Template, tmp_path: Path) -> Iterator[ScoredRun]:
    yield from template.lend(tmp_path)


def findings(run: ScoredRun) -> str:
    return fired(run.verify(), "V7")


# ---------------------------------------------------------------------------
# The runtime reports a network, and the runner records it
# ---------------------------------------------------------------------------


def test_one_attempt_in_bridge_mode_is_caught(tmp_path: Path) -> None:
    run = make_run_reporting(
        tmp_path, for_attempt("shaky", "beta-doc-0", replaced(network_mode="bridge"))
    )
    assert (
        "1 container(s) that ran in a network mode other than none: "
        "shaky/default/beta-doc-0#0 (network mode 'bridge')"
    ) in findings(run)


def test_every_attempt_in_bridge_mode_is_caught(tmp_path: Path) -> None:
    """The definition of done's "network enabled": the whole run had a network."""
    run = make_run_reporting(
        tmp_path, for_every_attempt(replaced(network_mode="bridge", networks=("bridge",)))
    )
    text = findings(run)
    assert (
        "12 container(s) that ran in a network mode other than none: "
        "steady/default/alpha-doc-0#0 (network mode 'bridge')"
    ) in text
    assert "and 7 more" in text
    assert "12 container(s) attached to a network other than none" in text


def test_an_extra_network_next_to_none_is_caught(tmp_path: Path) -> None:
    run = make_run_reporting(
        tmp_path, for_attempt("steady", "alpha-doc-2", replaced(networks=("bridge", "none")))
    )
    assert (
        "1 container(s) attached to a network other than none: "
        "steady/default/alpha-doc-2#0 (network(s) 'bridge')"
    ) in findings(run)


def test_host_networking_in_one_repetition_is_caught(tmp_path: Path) -> None:
    run = make_run_reporting(
        tmp_path,
        for_attempt("steady", "beta-doc-1", replaced(network_mode="host"), repetition=1),
        repetitions=2,
    )
    assert "steady/default/beta-doc-1#1 (network mode 'host')" in findings(run)


# ---------------------------------------------------------------------------
# The evidence edited after the fact
# ---------------------------------------------------------------------------


def test_a_network_mode_edited_into_the_evidence_is_caught(run: ScoredRun) -> None:
    edit_evidence(run, "shaky", "alpha-doc-2", lambda record: record.update(network_mode="host"))
    assert "shaky/default/alpha-doc-2#0 (network mode 'host')" in findings(run)


def test_an_empty_network_mode_is_caught(run: ScoredRun) -> None:
    edit_evidence(run, "steady", "alpha-doc-0", lambda record: record.update(network_mode=""))
    assert "steady/default/alpha-doc-0#0 (network mode '')" in findings(run)


@pytest.mark.parametrize(
    "mode",
    ["None", "NONE", "none ", " none", "n" + chr(0x43E) + "ne", "none\x00"],
    ids=["capitalized", "upper-case", "trailing-space", "leading-space", "cyrillic-o", "nul"],
)
def test_a_look_alike_of_none_is_caught(run: ScoredRun, mode: str) -> None:
    """Only the runtime's exact value means no network."""
    edit_evidence(run, "shaky", "beta-doc-2", lambda record: record.update(network_mode=mode))
    assert f"shaky/default/beta-doc-2#0 (network mode {mode!r})" in findings(run)


def test_a_look_alike_of_none_among_the_networks_is_caught(run: ScoredRun) -> None:
    edit_evidence(run, "steady", "alpha-doc-1", lambda record: record.update(networks=["none "]))
    assert "steady/default/alpha-doc-1#0 (network(s) 'none ')" in findings(run)


def test_a_container_on_many_networks_is_listed_briefly(run: ScoredRun) -> None:
    networks = [f"net-{n}" for n in range(10)]
    edit_evidence(run, "steady", "beta-doc-0", lambda record: record.update(networks=networks))
    assert "(network(s) 'net-0', 'net-1', 'net-2', and 7 more)" in findings(run)


def test_a_reported_value_is_cut_short_and_escaped(run: ScoredRun) -> None:
    """What the evidence says is shown only as far as it identifies the problem."""
    mode = "bridge\n\x1b[2J" + "x" * 1000 + SENTINEL
    edit_evidence(run, "steady", "beta-doc-0", lambda record: record.update(network_mode=mode))
    text = findings(run)
    shown = "bridge\\n\\x1b[2J" + "x" * 29  # the first 40 characters, escaped
    assert f"(network mode '{shown}'...)" in text
    assert SENTINEL not in text
    assert "\n" not in text
    assert len(text) < 500


# ---------------------------------------------------------------------------
# Evidence: one record for every attempt of the log
# ---------------------------------------------------------------------------


def test_an_attempt_without_evidence_is_caught(run: ScoredRun) -> None:
    edit_jsonl(
        run.layout.evidence,
        lambda records: [r for r in records if not is_attempt(r, "shaky", "beta-doc-0")],
    )
    assert (
        "cannot show that networking was disabled for 1 attempt(s) without an evidence record: "
        "shaky/default/beta-doc-0#0"
    ) in findings(run)


def test_an_attempt_with_two_evidence_records_is_caught(run: ScoredRun) -> None:
    edit_jsonl(run.layout.evidence, lambda records: [*records, dict(records[0])])
    assert (
        "cannot show that networking was disabled for 1 attempt(s) with more than one evidence "
        "record: steady/default/alpha-doc-0#0"
    ) in findings(run)


def test_an_empty_evidence_log_is_caught(run: ScoredRun) -> None:
    run.layout.evidence.write_text("", encoding="utf-8")
    assert "for 12 attempt(s) without an evidence record" in findings(run)


def test_two_emptied_logs_are_caught(run: ScoredRun) -> None:
    """No container is not a container without network."""
    run.layout.attempts.write_text("", encoding="utf-8")
    run.layout.evidence.write_text("", encoding="utf-8")
    assert (
        "cannot show that networking was disabled: neither the attempt log nor evidence.jsonl "
        "holds a record"
    ) in findings(run)


# ---------------------------------------------------------------------------
# Healthy runs that must not fire
# ---------------------------------------------------------------------------


def test_a_container_on_no_network_at_all_passes(tmp_path: Path) -> None:
    """Mode none and attached to nothing: as offline as a container gets."""
    run = make_run_reporting(tmp_path, for_every_attempt(replaced(networks=())))
    assert_passes(run.verify(), "V7")


def test_two_repetitions_pass(tmp_path: Path) -> None:
    assert_passes(make_scored_run(tmp_path, repetitions=2).verify(), "V7")


def test_a_run_moved_after_the_run_passes(run: ScoredRun) -> None:
    assert_passes(moved(run).verify(), "V7")


@pytest.mark.parametrize("move", [False, True], ids=["in-place", "moved-before-resume"])
def test_a_resumed_run_passes(tmp_path: Path, move: bool) -> None:
    assert_passes(make_resumed_run(tmp_path, move_before_resume=move).verify(), "V7")


# ---------------------------------------------------------------------------
# Damaged files: V7 fails without raising and without quoting them
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("damage", sorted(DAMAGES))
@pytest.mark.parametrize("name", ["attempts.jsonl", "evidence.jsonl"])
def test_a_damaged_run_file_fails_v7_without_echo(run: ScoredRun, name: str, damage: str) -> None:
    DAMAGES[damage](run.run_dir / name)
    text = findings(run)
    assert f"cannot check networking: {name}" in text
    assert SENTINEL not in text
