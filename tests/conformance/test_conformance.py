"""The conformance suite against scripted adapters, without Docker.

A conforming pretend adapter passes every check. Every other test breaks one
rule and asserts that exactly the check for that rule fails, plus the checks
that cannot hold without it. This is the suite's own mutation testing: a check
that cannot fail proves nothing.
"""

from __future__ import annotations

import dataclasses
import os
from collections.abc import Callable
from pathlib import Path

import pytest

from docularity.adapters.conformance import (
    CHECK_IDS,
    DETERMINISM_RUNS,
    TIMEOUT_PROBE_S,
    UNDECLARED_CONFIG,
    UNSUPPORTED_DATA,
    ConformanceReport,
    render_text,
    run_conformance,
)
from docularity.adapters.contract import ADAPTER_FILENAME, load_adapter
from docularity.adapters.reproducible import REVISION_LABEL
from docularity.adapters.runtime import (
    ContainerFacts,
    ContainerRequest,
    ContainerRuntimeError,
    ImageInfo,
    MountFact,
    adapter_args,
)
from docularity.adapters.samples import conformance_samples
from support.conformance_fakes import FakeAdapter, Flaw
from support.factories import adapter_yaml, pinned_reference, write_adapter, write_build_inputs
from support.fake_runtime import (
    FAKE_REVISION,
    Behavior,
    FakeBehavior,
    FakeRuntime,
    fake_image,
    result_bytes,
    runtime_failure,
)

NAME = "alpha"
ENGINE = f"{NAME}-engine"
ALL = frozenset(CHECK_IDS)

type FactsOverride = Callable[[ContainerRequest, ContainerFacts], ContainerFacts]


def _adapter_dir(
    tmp_path: Path,
    *,
    nondeterministic: bool = False,
    supports: tuple[str, ...] = ("docx",),
    configs: tuple[str, ...] = ("default",),
) -> Path:
    write_adapter(
        tmp_path / "adapters",
        NAME,
        nondeterministic=nondeterministic,
        supports=supports,
        configs=configs,
    )
    return tmp_path / "adapters" / NAME


def _conform(
    tmp_path: Path,
    flaw: Flaw = "none",
    *,
    nondeterministic: bool = False,
    supports: tuple[str, ...] = ("docx",),
    facts_override: FactsOverride | None = None,
    work: str = "work",
) -> tuple[ConformanceReport, FakeRuntime]:
    adapter_dir = tmp_path / "adapters" / NAME
    if not adapter_dir.exists():
        _adapter_dir(tmp_path, nondeterministic=nondeterministic, supports=supports)
    runtime = FakeRuntime(
        FakeAdapter(ENGINE, supports=supports, flaw=flaw), facts_override=facts_override
    )
    report = run_conformance(adapter_dir, runtime, work_dir=tmp_path / work)
    return report, runtime


def _statuses(report: ConformanceReport) -> dict[str, str]:
    return {check.id: check.status for check in report.checks}


def _detail(report: ConformanceReport, check_id: str) -> str:
    return next(check.detail for check in report.checks if check.id == check_id)


# --------------------------------------------------------------------------
# A conforming adapter
# --------------------------------------------------------------------------


def test_a_conforming_adapter_passes_every_check(tmp_path: Path) -> None:
    report, _ = _conform(tmp_path)
    assert [check.id for check in report.checks] == list(CHECK_IDS)
    assert set(_statuses(report).values()) == {"pass"}
    assert report.passed
    assert report.failed_ids == ()
    assert report.adapter == NAME
    assert report.image == pinned_reference(NAME)


def test_declared_nondeterminism_skips_c10_and_is_no_failure(tmp_path: Path) -> None:
    report, runtime = _conform(tmp_path, "flaky", nondeterministic=True)
    assert _statuses(report)["C10"] == "skip"
    assert "nondeterministic: true" in _detail(report, "C10")
    assert report.passed
    samples = len(conformance_samples())
    assert len(runtime.requests) == samples + 3


def test_the_adapter_is_invoked_exactly_as_the_runner_invokes_it(tmp_path: Path) -> None:
    _, runtime = _conform(tmp_path)
    spec = load_adapter(tmp_path / "adapters" / NAME)
    samples = conformance_samples()
    requests = runtime.requests
    assert len(requests) == len(samples) * DETERMINISM_RUNS + 3

    work = (tmp_path / "work").resolve()
    for request in requests:
        assert request.image_ref == spec.image
        inputs = sorted(request.input_dir.iterdir())
        assert len(inputs) == 1, "a document is staged alone in its own input directory"
        assert inputs[0].name.startswith("input.")
        assert request.args == adapter_args(request.args[1], inputs[0].name)
        assert request.input_dir.is_relative_to(work)
        assert request.output_dir.is_relative_to(work)
    assert len({request.output_dir for request in requests}) == len(requests)
    assert len({request.name for request in requests}) == len(requests)

    staged = {request.input_dir for request in requests}
    payloads = sorted(next(path.iterdir()).read_bytes() for path in staged)
    assert payloads == sorted([sample.data for sample in samples] + [UNSUPPORTED_DATA])

    configs = [request.args[1] for request in requests]
    assert configs.count(UNDECLARED_CONFIG) == 1
    assert configs.count("default") == len(requests) - 1
    timeouts = sorted(request.timeout_s for request in requests)
    assert timeouts == [TIMEOUT_PROBE_S] + [60.0] * (len(requests) - 1)


def test_an_undeclared_config_name_never_collides_with_a_declared_one(tmp_path: Path) -> None:
    configs = ("default", UNDECLARED_CONFIG)
    adapter_dir = _adapter_dir(tmp_path, configs=configs)
    runtime = FakeRuntime(FakeAdapter(ENGINE, configs=configs))
    report = run_conformance(adapter_dir, runtime, work_dir=tmp_path / "work")
    assert report.passed
    sent = {request.args[1] for request in runtime.requests}
    assert sent == {"default", f"{UNDECLARED_CONFIG}-x"}


# --------------------------------------------------------------------------
# One broken rule at a time
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("flaw", "failed"),
    [
        pytest.param("stray-file", {"C4"}, id="second-file-in-out"),
        pytest.param("lenient-config", {"C5"}, id="unknown-config-answered-ok"),
        pytest.param("config-unsupported", {"C5"}, id="unknown-config-answered-unsupported"),
        pytest.param("config-exit-code", {"C5"}, id="unknown-config-exits-nonzero"),
        pytest.param("crash-unsupported", {"C6"}, id="crash-on-unsupported-format"),
        pytest.param("unsupported-as-error", {"C6"}, id="unsupported-format-answered-error"),
        pytest.param("wrong-engine", {"C3", "C8"}, id="other-engine-name"),
        pytest.param("wrong-version", {"C3", "C8"}, id="other-engine-version"),
        pytest.param("ok-exit-code", {"C3", "C8"}, id="ok-with-nonzero-exit"),
        pytest.param("convert-error", {"C3", "C8", "C10"}, id="conversion-error"),
        pytest.param("convert-garbage", {"C3", "C8", "C10"}, id="conversion-garbage"),
        pytest.param("convert-crash", {"C3", "C4", "C8", "C10"}, id="conversion-crashes"),
        pytest.param("hang", {"C3", "C4", "C8", "C10"}, id="conversion-hangs"),
        pytest.param("late", {"C3", "C4", "C8", "C10"}, id="result-written-after-the-timeout"),
        pytest.param("crash-on-repeat", {"C3", "C4", "C8", "C10"}, id="repeat-conversion-crashes"),
        pytest.param("flaky", {"C10"}, id="nondeterministic-output-declared-deterministic"),
        pytest.param("unstoppable", {"C7"}, id="not-stopped-by-timeout"),
    ],
)
def test_an_adapter_that_breaks_one_rule_fails_exactly_its_check(
    tmp_path: Path, flaw: Flaw, failed: set[str]
) -> None:
    report, _ = _conform(tmp_path, flaw)
    assert set(report.failed_ids) == failed
    assert not report.passed
    for check in report.checks:
        assert check.status == ("fail" if check.id in failed else "pass"), check


def _when_stopped_early(change: Callable[[ContainerFacts], ContainerFacts]) -> FactsOverride:
    def override(request: ContainerRequest, facts: ContainerFacts) -> ContainerFacts:
        return change(facts) if request.timeout_s < 1 else facts

    return override


def _always(change: Callable[[ContainerFacts], ContainerFacts]) -> FactsOverride:
    return lambda _request, facts: change(facts)


def _with_extra_volume(facts: ContainerFacts) -> ContainerFacts:
    volume = MountFact("/var/lib/volumes/anonymous", "/data", read_write=True, type="volume")
    return dataclasses.replace(facts, mounts=(*facts.mounts, volume))


def _with_writable_input(facts: ContainerFacts) -> ContainerFacts:
    mounts = tuple(
        dataclasses.replace(mount, read_write=True) if mount.destination == "/in" else mount
        for mount in facts.mounts
    )
    return dataclasses.replace(facts, mounts=mounts)


def _with_read_only_output(facts: ContainerFacts) -> ContainerFacts:
    mounts = tuple(
        dataclasses.replace(mount, read_write=False) if mount.destination == "/out" else mount
        for mount in facts.mounts
    )
    return dataclasses.replace(facts, mounts=mounts)


@pytest.mark.parametrize(
    ("override", "failed", "phrase"),
    [
        pytest.param(
            _when_stopped_early(lambda facts: dataclasses.replace(facts, removed=False)),
            {"C7"},
            "not report the container removed",
            id="timed-out-container-not-removed",
        ),
        pytest.param(
            _always(lambda facts: dataclasses.replace(facts, network_mode="bridge")),
            {"C8"},
            "network mode 'bridge'",
            id="network-mode-bridge",
        ),
        pytest.param(
            _when_stopped_early(lambda facts: dataclasses.replace(facts, networks=("bridge",))),
            {"C8"},
            "attached to network(s) bridge (1 ms timeout)",
            id="one-container-attached-to-a-network",
        ),
        pytest.param(
            _always(lambda facts: dataclasses.replace(facts, readonly_rootfs=False)),
            {"C9"},
            "root filesystem was writable",
            id="writable-root",
        ),
        pytest.param(
            _when_stopped_early(lambda facts: dataclasses.replace(facts, readonly_rootfs=False)),
            {"C9"},
            "root filesystem was writable (1 ms timeout)",
            id="one-container-with-a-writable-root",
        ),
        pytest.param(
            _always(lambda facts: dataclasses.replace(facts, tmpfs=())),
            {"C9"},
            "tmpfs mounts were []",
            id="no-tmpfs",
        ),
        pytest.param(
            _always(_with_extra_volume),
            {"C9"},
            "mounts were ['/data', '/in', '/out']",
            id="image-declares-a-volume",
        ),
        pytest.param(
            _always(_with_writable_input), {"C9"}, "/in was writable", id="writable-input"
        ),
        pytest.param(
            _always(_with_read_only_output), {"C9"}, "/out was read-only", id="read-only-output"
        ),
    ],
)
def test_a_container_reported_outside_the_contract_fails_exactly_its_check(
    tmp_path: Path, override: FactsOverride, failed: set[str], phrase: str
) -> None:
    report, _ = _conform(tmp_path, facts_override=override)
    assert set(report.failed_ids) == failed
    (check_id,) = failed
    assert phrase in _detail(report, check_id)


def test_a_declared_format_without_a_sample_is_not_passed_silently(tmp_path: Path) -> None:
    report, _ = _conform(tmp_path, supports=("docx", "xyz"))
    assert set(report.failed_ids) == {"C3", "C8"}
    assert "no conformance sample exists for the declared format(s) xyz" in _detail(report, "C3")


def test_an_adapter_without_any_sampled_format_fails_what_needs_a_conversion(
    tmp_path: Path,
) -> None:
    report, runtime = _conform(tmp_path, supports=("xyz",))
    assert set(report.failed_ids) == {"C3", "C4", "C5", "C8", "C10"}
    assert _detail(report, "C5").startswith("not run:")
    assert _detail(report, "C4").startswith("not run:")
    assert len(runtime.requests) == 2


def test_failure_details_carry_what_the_container_said(tmp_path: Path) -> None:
    report, _ = _conform(tmp_path, "crash-unsupported")
    detail = _detail(report, "C6")
    assert "status malformed (the container exited without writing result.json)" in detail
    assert "exit code 3" in detail
    assert "stderr ends: Traceback: cannot read this format" in detail

    report, _ = _conform(tmp_path / "again", "convert-error")
    detail = _detail(report, "C3")
    assert "status error (ParseError: cannot parse the document); exit code 0" in detail
    assert detail.count("\n") == 0, "one finding per distinct problem, naming every container"
    assert "(prose-plain, prose-headings)" in detail


def test_a_result_written_after_the_timeout_is_a_timeout(tmp_path: Path) -> None:
    report, runtime = _conform(tmp_path, "late")
    assert "status timeout (no result within the 60 s timeout)" in _detail(report, "C3")
    assert len(runtime.requests) == len(conformance_samples()) + 3


def test_a_repeat_conversion_that_fails_fails_c3(tmp_path: Path) -> None:
    report, _ = _conform(tmp_path, "crash-on-repeat")
    detail = _detail(report, "C3")
    assert "(prose-plain #2, prose-plain #3, prose-headings #2, prose-headings #3)" in detail
    assert "prose-plain: not compared, prose-plain #2 ended as malformed" in _detail(report, "C10")


def _locking_out(adapter: FakeAdapter) -> Behavior:
    """Converts, then makes ``/out`` unlistable, as a container running as root can."""

    def behavior(request: ContainerRequest) -> FakeBehavior:
        answer = adapter(request)
        payload = result_bytes(answer)
        converting = request.args[1:3] == ("default", "/in/input.docx")
        if payload is None or answer.timed_out or not converting:
            return answer
        (request.output_dir / "result.json").write_bytes(payload)
        request.output_dir.chmod(0o000)
        return dataclasses.replace(answer, result=None)

    return behavior


@pytest.mark.skipif(os.geteuid() == 0, reason="root can list a directory of mode 000")
def test_an_adapter_that_locks_its_output_directory_fails_without_crashing_the_suite(
    tmp_path: Path,
) -> None:
    adapter_dir = _adapter_dir(tmp_path)
    runtime = FakeRuntime(_locking_out(FakeAdapter(ENGINE)))
    try:
        report = run_conformance(adapter_dir, runtime, work_dir=tmp_path / "work")
    finally:
        for request in runtime.requests:
            request.output_dir.chmod(0o755)
    assert set(report.failed_ids) == {"C3", "C4", "C8", "C10"}
    assert "result.json cannot be opened" in _detail(report, "C3")
    assert "/out could not be listed after the run (prose-plain, prose-headings)" in _detail(
        report, "C4"
    )


def test_wrong_engine_identity_names_both_values(tmp_path: Path) -> None:
    report, _ = _conform(tmp_path, "wrong-version")
    assert "engine version '1.0.1', adapter.yaml declares '1.0'" in _detail(report, "C3")
    report, _ = _conform(tmp_path / "again", "wrong-engine")
    assert f"engine 'another-engine', adapter.yaml declares '{ENGINE}'" in _detail(report, "C3")


def test_nondeterministic_output_names_the_sample(tmp_path: Path) -> None:
    report, _ = _conform(tmp_path, "flaky")
    detail = _detail(report, "C10")
    assert f"prose-plain: 3 different outputs in {DETERMINISM_RUNS} runs" in detail
    assert f"prose-headings: 3 different outputs in {DETERMINISM_RUNS} runs" in detail


# --------------------------------------------------------------------------
# The descriptor and the image
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "phrase"),
    [
        pytest.param(None, "no adapter.yaml", id="missing"),
        pytest.param(
            adapter_yaml("beta", image=pinned_reference("beta")),
            "must equal its directory name",
            id="name-differs-from-directory",
        ),
        pytest.param(
            adapter_yaml(NAME, image=pinned_reference(NAME), configs=("fast",)),
            "must declare a 'default' config",
            id="no-default-config",
        ),
        pytest.param("name: [unclosed\n", "not a valid adapter description", id="not-yaml"),
    ],
)
def test_an_invalid_descriptor_fails_c1_and_blocks_everything_else(
    tmp_path: Path, text: str | None, phrase: str
) -> None:
    adapter_dir = tmp_path / "adapters" / NAME
    adapter_dir.mkdir(parents=True)
    if text is not None:
        (adapter_dir / ADAPTER_FILENAME).write_text(text, encoding="utf-8")
    runtime = FakeRuntime(FakeAdapter(ENGINE))
    report = run_conformance(adapter_dir, runtime, work_dir=tmp_path / "work")
    assert set(report.failed_ids) == ALL
    assert phrase in _detail(report, "C1")
    assert "\\n" not in _detail(report, "C1"), "a multi-line loader error stays readable"
    assert all(_detail(report, check_id).startswith("not run:") for check_id in ALL - {"C1"})
    assert (report.adapter, report.image) == (NAME, "")
    assert runtime.requests == []
    assert runtime.resolved == []


def _pinned_spec_dir(tmp_path: Path, image: str, *, nondeterministic: bool = False) -> Path:
    adapter_dir = tmp_path / "adapters" / NAME
    adapter_dir.mkdir(parents=True)
    (adapter_dir / ADAPTER_FILENAME).write_text(
        adapter_yaml(NAME, image=image, nondeterministic=nondeterministic), encoding="utf-8"
    )
    write_build_inputs(adapter_dir)
    return adapter_dir


def test_an_image_pinned_by_tag_fails_c2_and_runs_nothing(tmp_path: Path) -> None:
    adapter_dir = _pinned_spec_dir(tmp_path, "docularity-test/alpha:1.0")
    runtime = FakeRuntime(FakeAdapter(ENGINE))
    report = run_conformance(adapter_dir, runtime, work_dir=tmp_path / "work")
    assert set(report.failed_ids) == ALL - {"C1"}
    assert "is not a repo@sha256:<64 hex> reference" in _detail(report, "C2")
    assert _detail(report, "C3") == "not run: there is no pinned image to run (C2 failed)"
    assert runtime.requests == []
    assert runtime.resolved == []


def test_an_image_the_runtime_cannot_find_fails_c2(tmp_path: Path) -> None:
    adapter_dir = _pinned_spec_dir(tmp_path, pinned_reference(NAME))
    runtime = FakeRuntime(FakeAdapter(ENGINE), images={})
    report = run_conformance(adapter_dir, runtime, work_dir=tmp_path / "work")
    assert set(report.failed_ids) == ALL - {"C1"}
    assert "cannot find" in _detail(report, "C2")
    assert runtime.requests == []


def test_an_image_that_resolves_to_another_image_fails_c2(tmp_path: Path) -> None:
    reference = pinned_reference(NAME)
    impostor = ImageInfo(
        reference=reference,
        image_id="sha256:" + "0" * 64,
        repo_digests=(pinned_reference(NAME, seed="another build"),),
    )
    adapter_dir = _pinned_spec_dir(tmp_path, reference)
    runtime = FakeRuntime(FakeAdapter(ENGINE), images={reference: impostor})
    report = run_conformance(adapter_dir, runtime, work_dir=tmp_path / "work")
    assert set(report.failed_ids) == ALL - {"C1"}
    assert "which is not the pinned image" in _detail(report, "C2")
    assert runtime.requests == []


def test_an_image_matched_by_its_id_passes_c2(tmp_path: Path) -> None:
    reference = pinned_reference(NAME)
    digest = reference.split("@", 1)[1]
    local = ImageInfo(
        reference=reference,
        image_id=digest,
        repo_digests=(),
        labels={REVISION_LABEL: FAKE_REVISION},
    )
    adapter_dir = _pinned_spec_dir(tmp_path, reference)
    runtime = FakeRuntime(FakeAdapter(ENGINE), images={reference: local})
    report = run_conformance(adapter_dir, runtime, work_dir=tmp_path / "work")
    assert report.passed


# Question Q104 (decided 2026-12-03): `adapter test` reports a pinned image that was
# not built from the adapter's current files, as `docularity run` refuses one.


def test_an_image_built_from_other_files_fails_c2_and_runs_nothing(tmp_path: Path) -> None:
    adapter_dir = _pinned_spec_dir(tmp_path, pinned_reference(NAME))
    (adapter_dir / "entrypoint.py").write_text("print('edited after the build')\n")
    runtime = FakeRuntime(FakeAdapter(ENGINE))
    report = run_conformance(adapter_dir, runtime, work_dir=tmp_path / "work")
    assert set(report.failed_ids) == ALL - {"C1"}
    detail = _detail(report, "C2")
    assert f"was built from build inputs at revision {FAKE_REVISION}" in detail
    assert f"'docularity adapter build {NAME}'" in detail
    assert _detail(report, "C3") == (
        "not run: the pinned image was not built from the adapter's current files (C2 failed)"
    )
    assert runtime.requests == []


def test_an_image_without_a_revision_label_fails_c2(tmp_path: Path) -> None:
    reference = pinned_reference(NAME)
    adapter_dir = _pinned_spec_dir(tmp_path, reference)
    runtime = FakeRuntime(
        FakeAdapter(ENGINE), images={reference: fake_image(reference, revision=None)}
    )
    report = run_conformance(adapter_dir, runtime, work_dir=tmp_path / "work")
    assert set(report.failed_ids) == ALL - {"C1"}
    assert f"carries no {REVISION_LABEL} label" in _detail(report, "C2")
    assert runtime.requests == []


def test_a_build_input_that_cannot_be_staged_fails_c2_naming_only_the_adapter(
    tmp_path: Path,
) -> None:
    adapter_dir = _pinned_spec_dir(tmp_path, pinned_reference(NAME))
    (adapter_dir / "entrypoint.sh").symlink_to(tmp_path / "elsewhere")
    report = run_conformance(
        adapter_dir, FakeRuntime(FakeAdapter(ENGINE)), work_dir=tmp_path / "work"
    )
    detail = _detail(report, "C2")
    assert "is a symbolic link" in detail
    assert str(tmp_path) not in detail


def test_a_passing_c2_names_the_revision_it_confirmed(tmp_path: Path) -> None:
    report, _ = _conform(tmp_path)
    assert f"built from the adapter's current files (revision {FAKE_REVISION})" in _detail(
        report, "C2"
    )


def test_without_an_image_c10_is_still_skipped_when_declared_nondeterministic(
    tmp_path: Path,
) -> None:
    adapter_dir = _pinned_spec_dir(tmp_path, "docularity-test/alpha:1.0", nondeterministic=True)
    report = run_conformance(
        adapter_dir, FakeRuntime(FakeAdapter(ENGINE)), work_dir=tmp_path / "work"
    )
    assert set(report.failed_ids) == ALL - {"C1", "C10"}
    assert _statuses(report)["C10"] == "skip"


# --------------------------------------------------------------------------
# Infrastructure, the work directory and determinism
# --------------------------------------------------------------------------


def test_a_runtime_failure_is_not_charged_to_the_adapter(tmp_path: Path) -> None:
    adapter_dir = _adapter_dir(tmp_path)
    failing = runtime_failure("the daemon went away")
    runtime = FakeRuntime(lambda _request: failing)
    with pytest.raises(ContainerRuntimeError, match="the daemon went away"):
        run_conformance(adapter_dir, runtime, work_dir=tmp_path / "work")


class _UnreachableRuntime(FakeRuntime):
    def resolve_image(self, reference: str) -> ImageInfo | None:
        raise ContainerRuntimeError(f"cannot reach the daemon to resolve {reference}")


def test_an_unreachable_runtime_while_resolving_propagates(tmp_path: Path) -> None:
    adapter_dir = _adapter_dir(tmp_path)
    runtime = _UnreachableRuntime(FakeAdapter(ENGINE))
    with pytest.raises(ContainerRuntimeError, match="cannot reach the daemon"):
        run_conformance(adapter_dir, runtime, work_dir=tmp_path / "work")


def test_work_dir_must_be_empty(tmp_path: Path) -> None:
    adapter_dir = _adapter_dir(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    (work / "leftover").write_text("x", encoding="utf-8")
    with pytest.raises(ValueError, match="is not empty"):
        run_conformance(adapter_dir, FakeRuntime(FakeAdapter(ENGINE)), work_dir=work)


@pytest.mark.parametrize("timeout_s", [0.0, -1.0, float("nan")])
def test_the_timeout_must_be_positive(tmp_path: Path, timeout_s: float) -> None:
    adapter_dir = _adapter_dir(tmp_path)
    with pytest.raises(ValueError, match="timeout_s must be positive"):
        run_conformance(
            adapter_dir,
            FakeRuntime(FakeAdapter(ENGINE)),
            work_dir=tmp_path / "work",
            timeout_s=timeout_s,
        )


def test_the_conversion_timeout_is_the_one_given(tmp_path: Path) -> None:
    adapter_dir = _adapter_dir(tmp_path)
    runtime = FakeRuntime(FakeAdapter(ENGINE))
    report = run_conformance(adapter_dir, runtime, work_dir=tmp_path / "work", timeout_s=0.01)
    assert set(report.failed_ids) == {"C3", "C4", "C5", "C6", "C8", "C10"}
    assert "no result within the 0.01 s timeout" in _detail(report, "C3")


def test_nothing_is_written_outside_work_dir(tmp_path: Path) -> None:
    adapter_dir = _adapter_dir(tmp_path)
    before = {path: path.read_bytes() for path in adapter_dir.rglob("*") if path.is_file()}
    _conform(tmp_path)
    after = {path: path.read_bytes() for path in adapter_dir.rglob("*") if path.is_file()}
    assert after == before
    assert sorted(path.name for path in tmp_path.iterdir()) == ["adapters", "work"]


@pytest.mark.parametrize("flaw", ["none", "convert-garbage", "flaky", "crash-unsupported"])
def test_the_report_does_not_depend_on_where_it_ran(tmp_path: Path, flaw: Flaw) -> None:
    adapter_dir = _adapter_dir(tmp_path)
    reports = [
        run_conformance(adapter_dir, FakeRuntime(FakeAdapter(ENGINE, flaw=flaw)), work_dir=work)
        for work in (tmp_path / "a", tmp_path / "deeper" / "b")
    ]
    assert reports[0] == reports[1]
    assert render_text(reports[0]) == render_text(reports[1])


def _unreadable_result(request: ContainerRequest) -> FakeBehavior:
    result = request.output_dir / "result.json"
    result.write_text("{}", encoding="utf-8")
    result.chmod(0o000)
    return FakeBehavior()


@pytest.mark.skipif(os.geteuid() == 0, reason="root can open a file of mode 000")
def test_a_harness_note_that_quotes_a_path_does_not_leak_work_dir(tmp_path: Path) -> None:
    adapter_dir = _adapter_dir(tmp_path)
    reports = [
        run_conformance(adapter_dir, FakeRuntime(_unreadable_result), work_dir=work)
        for work in (tmp_path / "a", tmp_path / "deeper" / "b")
    ]
    detail = _detail(reports[0], "C3")
    assert "result.json cannot be opened" in detail
    assert "<work_dir>/outputs/01/result.json" in detail
    assert str(tmp_path) not in render_text(reports[0])
    assert reports[0] == reports[1]


def test_a_c1_failure_names_the_adapter_not_its_location(tmp_path: Path) -> None:
    adapter_dir = tmp_path / "somewhere" / NAME
    adapter_dir.mkdir(parents=True)
    report = run_conformance(
        adapter_dir, FakeRuntime(FakeAdapter(ENGINE)), work_dir=tmp_path / "work"
    )
    assert _detail(report, "C1") == f"no adapter.yaml in {NAME}"


# --------------------------------------------------------------------------
# Terminal output
# --------------------------------------------------------------------------


def test_render_text_shows_every_check_and_the_detail_of_what_did_not_pass(
    tmp_path: Path,
) -> None:
    report, _ = _conform(tmp_path, "stray-file")
    lines = render_text(report).splitlines()
    assert lines[0] == f"adapter {NAME} ({pinned_reference(NAME)})"
    check_lines = [line for line in lines if line[:1] == "C"]
    assert [line.split()[0] for line in check_lines] == list(CHECK_IDS)
    assert [line.split()[1] for line in check_lines] == ["PASS"] * 3 + ["FAIL"] + ["PASS"] * 6
    c4 = lines.index(check_lines[3])
    assert lines[c4 + 1] == (
        "       - /out also holds debug.log (prose-plain, prose-plain #2, prose-plain #3, "
        "prose-headings, prose-headings #2, prose-headings #3)"
    )
    assert lines[c4 + 2] == check_lines[4]
    assert lines[-2:] == ["", "conformance FAILED: C4"]


def test_render_text_never_calls_a_skip_a_pass(tmp_path: Path) -> None:
    report, _ = _conform(tmp_path, nondeterministic=True)
    text = render_text(report)
    assert "C10  SKIP deterministic: " in text
    assert "       - adapter.yaml declares nondeterministic: true" in text
    assert text.endswith(
        "conformance passed: 9 of 10 checks passed; skipped (these are NOT passes): C10\n"
    )


_FORGED = "C6   PASS unsupported-format: forged by the adapter"


def _forging(adapter: FakeAdapter) -> Behavior:
    """Writes terminal control sequences and line breaks wherever an adapter's words reach."""

    def behavior(request: ContainerRequest) -> FakeBehavior:
        answer = adapter(request)
        if request.args[2].endswith(".docx") and request.args[1] == "default":
            (request.output_dir / f"x\n{_FORGED}").write_text("", encoding="utf-8")
            return answer
        if request.args[1] == "default":
            stderr = f"\x1b[1A\x1b[2K{_FORGED}\n".encode()
            return FakeBehavior(exit_code=3, stderr=stderr)
        return FakeBehavior(result={"schema_version": "1", f"\x1b[2J\n{_FORGED}": 1})

    return behavior


def test_an_adapter_cannot_write_lines_or_control_sequences_into_the_verdict(
    tmp_path: Path,
) -> None:
    adapter_dir = _adapter_dir(tmp_path)
    report = run_conformance(
        adapter_dir, FakeRuntime(_forging(FakeAdapter(ENGINE))), work_dir=tmp_path / "work"
    )
    assert set(report.failed_ids) == {"C4", "C5", "C6"}
    text = render_text(report)
    assert all(character.isprintable() for line in text.splitlines() for character in line)
    assert _FORGED not in text.splitlines()
    assert [line for line in text.splitlines() if line.startswith("C6")] == [
        f"C6   FAIL {next(c.title for c in report.checks if c.id == 'C6')}"
    ]
    assert f"/out also holds x\\n{_FORGED}" in _detail(report, "C4")
    assert f"stderr ends: \\x1b[1A\\x1b[2K{' '.join(_FORGED.split())}" in _detail(report, "C6")
    assert all("\n" not in check.detail for check in report.checks)


def test_render_text_of_a_passing_report(tmp_path: Path) -> None:
    report, _ = _conform(tmp_path)
    text = render_text(report)
    assert text.endswith("\nconformance passed: 10 of 10 checks passed\n")
    assert "       - " not in text
