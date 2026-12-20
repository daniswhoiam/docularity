"""Mutation tests for V2: each one breaks a healthy run and expects V2 to fire.

V2: "Every adapter image is referenced by digest, and the pulled digest equals
the declared one."
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from docularity.adapters.contract import ADAPTER_FILENAME
from docularity.verify import checks
from support.evidence_edits import (
    DAMAGES,
    SENTINEL,
    checked,
    edit_evidence,
    fired,
    for_attempt,
    make_resumed_run,
    make_run_reporting,
    moved,
    replaced,
)
from support.factories import fake_digest, pinned_reference, write_adapter
from support.pipeline import (
    ALL_METRICS,
    WITH_BASELINES,
    Json,
    ScoredRun,
    assert_passes,
    baseline_behavior,
    edit_json,
    edit_jsonl,
    is_attempt,
    make_scored_run,
)
from support.templates import Template, alone

#: A reference by tag: what an unpinned adapter declares.
TAGGED = "docularity-test/shaky:latest"


@pytest.fixture(autouse=True)
def v2_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    """verify runs V2 alone, found through the registry as always.

    The other checks have tests of their own; here they would only cost time
    and make these tests depend on code they do not test.
    """
    monkeypatch.setattr(
        checks,
        "_CHECKS",
        (("V2", "Adapter images are pinned by digest and ran as pinned", "v02_images"),),
    )


@pytest.fixture(scope="session")
def template(tmp_path_factory: pytest.TempPathFactory) -> Template:
    """steady converts everything; shaky ends in every status there is."""
    healthy = make_scored_run(tmp_path_factory.mktemp("v02"))
    with alone("V2"):
        report = healthy.verify()
    assert_passes(report, "V2")
    assert checked(report, "V2") == (
        "2 engine(s) of receipt.json against the run spec and their adapter descriptions, "
        "12 container(s) against their engine's pin"
    )
    return Template.of(healthy)


@pytest.fixture
def run(template: Template, tmp_path: Path) -> Iterator[ScoredRun]:
    yield from template.lend(tmp_path)


def findings(run: ScoredRun, **overrides: object) -> str:
    return fired(run.verify(**overrides), "V2")


def edit_receipt_entry(run: ScoredRun, adapter: str, **fields: object) -> None:
    def edit(receipt: Json) -> None:
        (entry,) = [entry for entry in receipt["engines"] if entry["adapter"] == adapter]
        entry.update(fields)

    edit_json(run.layout.receipt, edit)


def edit_engine_evidence(run: ScoredRun, adapter: str, **fields: object) -> None:
    edit_jsonl(
        run.layout.evidence,
        lambda records: [
            {**record, **fields} if record["engine"] == adapter else record for record in records
        ],
    )


def adapter_file(run: ScoredRun, adapter: str) -> Path:
    return run.env.adapters_dir / adapter / ADAPTER_FILENAME


# ---------------------------------------------------------------------------
# Rule 2: pinned by digest, and the digest that resolved is the declared one
# ---------------------------------------------------------------------------


def test_an_image_declared_by_tag_only_is_caught(run: ScoredRun) -> None:
    """The definition of done's "unpinned image".

    The runner refuses to start a run with an unpinned adapter, so the forgery
    rewrites everything consistently: the adapter, the receipt and the evidence
    of every container of the engine all name the tag.
    """
    write_adapter(run.env.adapters_dir, "shaky", image=TAGGED)
    edit_receipt_entry(run, "shaky", image_declared=TAGGED, image_digest=None)
    edit_engine_evidence(run, "shaky", image_ref=TAGGED)

    text = findings(run)
    assert (
        "1 engine(s) whose declared image is not referenced by digest (repo@sha256:<64 hex>): "
        "shaky/default"
    ) in text
    assert "1 engine(s) for which receipt.json records no resolved digest: shaky/default" in text
    assert "adapter description" not in text, "the forgery is consistent with the adapter"
    assert "container(s)" not in text, "the forgery is consistent with the evidence"


def test_a_recorded_digest_other_than_the_declared_one_is_caught(run: ScoredRun) -> None:
    edit_receipt_entry(run, "steady", image_digest=fake_digest("something else"))
    assert (
        "1 engine(s) whose recorded digest is not the digest of the declared image: steady/default"
    ) in findings(run)


def test_a_recorded_digest_for_an_image_declared_by_tag_is_caught(run: ScoredRun) -> None:
    """A digest in the receipt does not pin an image the adapter declared by tag."""
    write_adapter(run.env.adapters_dir, "shaky", image=TAGGED)
    edit_receipt_entry(run, "shaky", image_declared=TAGGED)
    edit_engine_evidence(run, "shaky", image_ref=TAGGED)
    text = findings(run)
    assert "declared image is not referenced by digest" in text
    assert "recorded digest is not the digest of the declared image: shaky/default" in text


def test_a_null_digest_is_caught(run: ScoredRun) -> None:
    edit_receipt_entry(run, "steady", image_digest=None)
    assert "1 engine(s) for which receipt.json records no resolved digest: steady/default" in (
        findings(run)
    )


UNTIED = (
    "engine(s) whose recorded image is not tied to the declared digest: the runtime did not "
    "know the image by the declared reference, and its image ID is not the digest"
)


def test_an_image_the_runtime_did_not_know_by_the_declared_reference_is_caught(
    run: ScoredRun,
) -> None:
    """The receipt keeps the names the runtime knew the image by when the run started. An
    image known by other names only, whose ID is not the digest either, is not the pinned one."""
    edit_receipt_entry(
        run, "steady", image_repo_digests=["docularity-test/other@" + fake_digest("other")]
    )
    assert f"1 {UNTIED}: steady/default" in findings(run)
    edit_receipt_entry(run, "steady", image_repo_digests=[])
    assert f"1 {UNTIED}: steady/default" in findings(run)


def test_an_image_whose_id_is_the_declared_digest_needs_no_other_name(run: ScoredRun) -> None:
    """An image store that identifies images by their manifest digest: the ID is the pin."""
    digest = pinned_reference("steady").split("@", 1)[1]
    edit_receipt_entry(run, "steady", image_repo_digests=[], image_id=digest)
    edit_engine_evidence(run, "steady", image_id=digest)
    assert_passes(run.verify(), "V2")


def test_an_empty_image_id_is_caught(run: ScoredRun) -> None:
    """Consistent with the evidence, so only the receipt's missing ID gives it away."""
    edit_receipt_entry(run, "steady", image_id="")
    edit_engine_evidence(run, "steady", image_id="")
    text = findings(run)
    assert "1 engine(s) for which receipt.json records no image ID: steady/default" in text
    assert "container(s)" not in text


# ---------------------------------------------------------------------------
# Rule 3: every container ran from its engine's pinned image
# ---------------------------------------------------------------------------


def test_one_container_from_another_image_is_caught(tmp_path: Path) -> None:
    """The runtime reports another image for one container; the runner records it."""
    run = make_run_reporting(
        tmp_path,
        for_attempt("shaky", "alpha-doc-1", replaced(image_id="sha256:" + "e" * 64)),
    )
    assert (
        "1 container(s) that ran from another image than the one receipt.json records for "
        "their engine: shaky/default/alpha-doc-1#0"
    ) in findings(run)


def test_a_container_created_from_another_reference_is_caught(run: ScoredRun) -> None:
    edit_evidence(
        run,
        "steady",
        "beta-doc-2",
        lambda record: record.update(image_ref=pinned_reference("steady", seed="elsewhere")),
    )
    assert (
        "1 container(s) created from another image reference than their engine declares: "
        "steady/default/beta-doc-2#0"
    ) in findings(run)


def test_every_container_of_an_engine_on_another_image_is_caught(run: ScoredRun) -> None:
    """The receipt pins one image, every container of the engine ran another."""
    edit_engine_evidence(run, "steady", image_id="sha256:" + "d" * 64)
    assert "6 container(s) that ran from another image" in findings(run)


# ---------------------------------------------------------------------------
# Rule 1: the receipt pins exactly the engines of the run spec
# ---------------------------------------------------------------------------


def test_a_missing_receipt_entry_is_caught(run: ScoredRun) -> None:
    edit_json(
        run.layout.receipt,
        lambda receipt: receipt.update(
            engines=[entry for entry in receipt["engines"] if entry["adapter"] != "shaky"]
        ),
    )
    text = findings(run)
    assert "1 engine(s) of the run spec without an entry in receipt.json: shaky/default" in text
    assert "6 container(s) of an engine receipt.json does not pin: shaky/default/alpha-doc-0#0" in (
        text
    )


def test_an_extra_receipt_entry_is_caught(run: ScoredRun) -> None:
    def add(receipt: Json) -> None:
        receipt["engines"].append({**receipt["engines"][0], "adapter": "ghost"})

    edit_json(run.layout.receipt, add)
    text = findings(run)
    assert "1 engine(s) in receipt.json that the run spec does not list: ghost/default" in text
    assert "ghost: the adapter description cannot be read" in text


def test_an_engine_pinned_twice_is_caught(run: ScoredRun) -> None:
    def duplicate(receipt: Json) -> None:
        receipt["engines"].append(dict(receipt["engines"][1]))

    edit_json(run.layout.receipt, duplicate)
    assert "1 engine(s) with more than one entry in receipt.json: shaky/default" in findings(run)


def test_an_engine_pinned_under_another_config_is_caught(run: ScoredRun) -> None:
    edit_receipt_entry(run, "steady", config="fast")
    text = findings(run)
    assert "engine(s) of the run spec without an entry in receipt.json: steady/default" in text
    assert "engine(s) in receipt.json that the run spec does not list: steady/fast" in text
    assert "steady/fast (config)" in text


# ---------------------------------------------------------------------------
# Rule 4: the receipt's declarations are those of the adapters of this checkout
# ---------------------------------------------------------------------------


def _other_image(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    other = pinned_reference("steady", seed="rebuilt")
    path.write_text(text.replace(pinned_reference("steady"), other), encoding="utf-8")


def _other_engine_version(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace('engine_version: "1.0"', 'engine_version: "2.0"'), "utf-8")


def _flipped_determinism(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("nondeterministic: false", "nondeterministic: true"), "utf-8")


def _other_license(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("license: MIT", "license: Apache-2.0"), "utf-8")


def _other_engine(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("engine: steady-engine", "engine: other-engine"), "utf-8")


@pytest.mark.parametrize(
    ("edit", "field"),
    [
        (_other_image, "image"),
        (_other_engine_version, "engine_version"),
        (_flipped_determinism, "nondeterministic"),
        (_other_license, "license"),
        (_other_engine, "engine"),
    ],
    ids=["image", "engine-version", "nondeterministic", "license", "engine"],
)
def test_an_adapter_description_that_changed_since_the_run_is_caught(
    run: ScoredRun, edit: Callable[[Path], None], field: str
) -> None:
    path = adapter_file(run, "steady")
    before = path.read_text(encoding="utf-8")
    edit(path)
    assert path.read_text(encoding="utf-8") != before, "the edit changed nothing"

    text = findings(run)
    assert (
        "1 engine(s) whose entry in receipt.json differs from the adapter description of this "
        f"checkout (differing fields in brackets): steady/default ({field})"
    ) in text
    assert "a run is verified with the checkout it was made with" in text


def test_a_config_the_adapter_no_longer_declares_is_caught(tmp_path: Path) -> None:
    run = make_scored_run(tmp_path, engines=("steady", ("steady", "fast")))
    assert_passes(run.verify(), "V2")
    write_adapter(run.env.adapters_dir, "steady")
    assert "steady/fast (config)" in findings(run)


def test_a_run_verified_with_other_adapters_is_caught(run: ScoredRun, tmp_path: Path) -> None:
    """Adapters of another checkout, each pinning an image of its own."""
    elsewhere = tmp_path / "other-checkout" / "adapters"
    for name in ("steady", "shaky"):
        write_adapter(elsewhere, name, image=pinned_reference(name, seed=f"{name}-elsewhere"))
    text = findings(run, adapters_dir=elsewhere)
    assert "2 engine(s) whose entry in receipt.json differs" in text
    assert "steady/default (image), shaky/default (image)" in text


def test_a_missing_adapters_directory_is_caught(run: ScoredRun, tmp_path: Path) -> None:
    text = findings(run, adapters_dir=tmp_path / "nowhere")
    assert "cannot compare receipt.json with the adapter descriptions" in text
    assert "does not exist or is not a directory" in text


def test_unknown_adapters_are_caught(run: ScoredRun) -> None:
    """A harness that runs from no checkout and is given no adapters directory."""
    text = findings(run, adapters_dir=None, repo=None)
    assert "the adapters of the harness are unknown" in text


def test_a_missing_adapter_is_caught(run: ScoredRun) -> None:
    adapter_file(run, "shaky").unlink()
    assert "shaky: the adapter description cannot be read: there is no" in findings(run)


# ---------------------------------------------------------------------------
# Evidence: one record for every attempt of the log
# ---------------------------------------------------------------------------


def test_an_attempt_without_evidence_is_caught(run: ScoredRun) -> None:
    edit_jsonl(
        run.layout.evidence,
        lambda records: [r for r in records if not is_attempt(r, "shaky", "beta-doc-0")],
    )
    assert (
        "cannot show that the pinned image ran for 1 attempt(s) without an evidence record: "
        "shaky/default/beta-doc-0#0"
    ) in findings(run)


def test_an_attempt_with_two_evidence_records_is_caught(run: ScoredRun) -> None:
    edit_jsonl(run.layout.evidence, lambda records: [*records, dict(records[7])])
    assert (
        "cannot show that the pinned image ran for 1 attempt(s) with more than one evidence "
        "record: shaky/default/alpha-doc-1#0"
    ) in findings(run)


def test_two_emptied_logs_are_caught(run: ScoredRun) -> None:
    """A receipt that matches its adapters shows no container that ran from its image."""
    run.layout.attempts.write_text("", encoding="utf-8")
    run.layout.evidence.write_text("", encoding="utf-8")
    assert (
        "cannot show that the pinned image ran: neither the attempt log nor evidence.jsonl holds "
        "a record"
    ) in findings(run)


# ---------------------------------------------------------------------------
# Healthy runs that must not fire
# ---------------------------------------------------------------------------


def test_two_repetitions_pass(tmp_path: Path) -> None:
    assert_passes(make_scored_run(tmp_path, repetitions=2).verify(), "V2")


def test_a_run_moved_after_the_run_passes(run: ScoredRun) -> None:
    assert_passes(moved(run).verify(), "V2")


@pytest.mark.parametrize("move", [False, True], ids=["in-place", "moved-before-resume"])
def test_a_resumed_run_passes(tmp_path: Path, move: bool) -> None:
    assert_passes(make_resumed_run(tmp_path, move_before_resume=move).verify(), "V2")


def test_several_configs_of_one_adapter_pass(tmp_path: Path) -> None:
    run = make_scored_run(tmp_path, engines=("steady", ("steady", "fast"), "shaky"))
    assert_passes(run.verify(), "V2")


def test_a_run_with_the_baselines_and_every_metric_passes(tmp_path: Path) -> None:
    run = make_scored_run(
        tmp_path, engines=WITH_BASELINES, behavior=baseline_behavior, metrics=ALL_METRICS
    )
    assert_passes(run.verify(), "V2")


# ---------------------------------------------------------------------------
# Damaged files: V2 fails without raising and without quoting them
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("damage", sorted(DAMAGES))
@pytest.mark.parametrize("name", ["run.yaml", "receipt.json", "attempts.jsonl", "evidence.jsonl"])
def test_a_damaged_run_file_fails_v2_without_echo(run: ScoredRun, name: str, damage: str) -> None:
    DAMAGES[damage](run.run_dir / name)
    text = findings(run)
    assert "cannot check the images: " in text
    assert name in text
    assert SENTINEL not in text


@pytest.mark.parametrize("damage", sorted(DAMAGES))
def test_a_damaged_adapter_description_fails_v2_without_echo(run: ScoredRun, damage: str) -> None:
    DAMAGES[damage](adapter_file(run, "steady"))
    text = findings(run)
    assert "steady: the adapter description cannot be read" in text
    assert SENTINEL not in text


@pytest.mark.parametrize(
    "value",
    [f"2001-13-45 # {SENTINEL}", "9" * 5000],
    ids=["date-with-month-13", "integer-of-5000-digits"],
)
def test_an_adapter_description_the_yaml_loader_cannot_build_fails_v2_without_raising(
    run: ScoredRun, value: str
) -> None:
    """The loader lets these escape as a plain ValueError instead of a refusal."""
    path = adapter_file(run, "steady")
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace('engine_version: "1.0"', f"engine_version: {value}"), "utf-8")
    text = findings(run)
    assert "steady: the adapter description cannot be read" in text
    assert "is not a valid adapter description" in text
    assert SENTINEL not in text


def test_an_adapter_description_linked_to_a_secret_is_not_quoted(
    run: ScoredRun, tmp_path: Path
) -> None:
    secret = tmp_path / "outside" / "creds.yaml"
    secret.parent.mkdir()
    secret.write_text(f"api_token: {SENTINEL}\n", encoding="utf-8")
    path = adapter_file(run, "steady")
    path.unlink()
    path.symlink_to(secret)
    text = findings(run)
    assert "steady: the adapter description cannot be read" in text
    assert SENTINEL not in text


def test_a_fifo_in_place_of_an_adapter_description_does_not_hang(run: ScoredRun) -> None:
    path = adapter_file(run, "steady")
    path.unlink()
    os.mkfifo(path)
    assert "is not a regular file" in findings(run)


def test_a_huge_adapter_description_is_refused_unread(run: ScoredRun) -> None:
    """Eight tebibytes, sparse (ext4 refuses 16 TiB or more): reading it would take hours."""
    path = adapter_file(run, "steady")
    path.unlink()
    with path.open("wb") as handle:
        handle.truncate(1 << 43)
    started = time.process_time()
    text = findings(run)
    assert time.process_time() - started < 10.0
    assert "is larger than" in text
