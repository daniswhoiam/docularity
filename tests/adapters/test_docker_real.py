"""The isolation flags do what the integrity checks assume, proven against a real daemon.

These tests build a tiny probe image (``tests/adapters/images/probe``) whose
entrypoint reports, per config, whether it could reach the network, write the
root filesystem, write ``/tmp`` or modify its input. They are the empirical
basis for V7 (networking disabled) and V8 (isolation) and are skipped, with a
visible reason, when no Docker daemon is reachable.
"""

from __future__ import annotations

import shutil
import subprocess
import uuid
from pathlib import Path

import pytest

from docularity.adapters.contract import parse_result
from docularity.adapters.docker import DockerRuntime
from docularity.adapters.runtime import ContainerOutcome, ContainerRequest
from docularity.runner.attempts import read_attempts, read_evidence
from docularity.runner.layout import RunLayout
from support.factories import make_run_env, revision_labelled, write_adapter, write_run_spec

pytestmark = pytest.mark.docker

PROBE_DIR = Path(__file__).parent / "images" / "probe"
PROBE_REPOSITORY = "docularity-test/probe"
PROBE_TAG = f"{PROBE_REPOSITORY}:1"


@pytest.fixture(scope="session")
def runtime() -> DockerRuntime:
    return DockerRuntime()


@pytest.fixture(scope="session")
def probe_image(runtime: DockerRuntime) -> str:
    # Labelled with the revision of the probe's files, so that the runner accepts it
    # as the image of an adapter holding exactly those files (question Q104).
    runtime.build_image(PROBE_DIR, PROBE_TAG, revision_labelled(PROBE_DIR))
    assert runtime.inspect_image(PROBE_TAG) is not None
    return PROBE_TAG


def _request(tmp_path: Path, image: str, config: str, timeout_s: float = 60) -> ContainerRequest:
    input_dir = tmp_path / "in"
    output_dir = tmp_path / "out"
    input_dir.mkdir()
    output_dir.mkdir()
    output_dir.chmod(0o777)
    (input_dir / "input.docx").write_bytes(b"probe input")
    return ContainerRequest(
        image_ref=image,
        args=("--config", config, "/in/input.docx", "/out/result.json"),
        input_dir=input_dir,
        output_dir=output_dir,
        timeout_s=timeout_s,
        name=f"docularity-test-probe-{config}-{uuid.uuid4().hex[:12]}",
        labels={"docularity.test": "probe"},
    )


def _container_exists(name: str) -> bool:
    docker = shutil.which("docker")
    assert docker is not None
    listed = subprocess.run(
        [docker, "ps", "--all", "--filter", f"name=^/{name}$", "--format", "{{.ID}}"],
        capture_output=True,
        check=True,
        timeout=60,
    )
    return bool(listed.stdout.strip())


def _probe(runtime: DockerRuntime, request: ContainerRequest) -> tuple[ContainerOutcome, str]:
    outcome = runtime.run(request)
    assert not _container_exists(request.name)
    assert outcome.facts.removed
    result = parse_result((request.output_dir / "result.json").read_bytes())
    assert result.output is not None
    return outcome, result.output.content


def test_runtime_describes_itself(runtime: DockerRuntime) -> None:
    info = runtime.info()
    assert info.runtime == "docker"
    assert info.server_version
    assert info.cpus > 0


def test_ok_path(runtime: DockerRuntime, probe_image: str, tmp_path: Path) -> None:
    outcome, content = _probe(runtime, _request(tmp_path, probe_image, "ok"))
    assert content == "probe ok"
    assert (outcome.timed_out, outcome.exit_code) == (False, 0)


def test_reported_facts_match_the_isolation_flags(
    runtime: DockerRuntime, probe_image: str, tmp_path: Path
) -> None:
    request = _request(tmp_path, probe_image, "ok")
    outcome, _ = _probe(runtime, request)
    facts = outcome.facts
    assert facts.container_name == request.name
    assert facts.args == request.args
    assert facts.image_id.startswith("sha256:")
    assert facts.network_mode == "none"
    assert facts.networks == ("none",)
    assert facts.readonly_rootfs is True
    assert facts.tmpfs == ("/tmp",)
    assert [(m.destination, m.read_write, m.type) for m in facts.mounts] == [
        ("/in", False, "bind"),
        ("/out", True, "bind"),
    ]
    assert Path(facts.mounts[0].source).name == request.input_dir.name
    assert Path(facts.mounts[1].source).name == request.output_dir.name
    assert facts.oom_killed is False


def test_timeout_kills_and_removes_the_container(
    runtime: DockerRuntime, probe_image: str, tmp_path: Path
) -> None:
    request = _request(tmp_path, probe_image, "sleep", timeout_s=3)
    outcome = runtime.run(request)
    assert outcome.timed_out is True
    assert outcome.exit_code is None
    assert 3000 <= outcome.wall_ms < 60_000
    assert outcome.facts.removed
    assert not _container_exists(request.name)
    assert not (request.output_dir / "result.json").exists()


def test_crash_is_an_outcome_with_its_exit_code_and_stderr(
    runtime: DockerRuntime, probe_image: str, tmp_path: Path
) -> None:
    request = _request(tmp_path, probe_image, "crash")
    outcome = runtime.run(request)
    assert (outcome.timed_out, outcome.exit_code) == (False, 3)
    assert "crashed on purpose" in outcome.stderr_tail
    assert not (request.output_dir / "result.json").exists()
    assert not _container_exists(request.name)


def test_network_is_unreachable(runtime: DockerRuntime, probe_image: str, tmp_path: Path) -> None:
    _, content = _probe(runtime, _request(tmp_path, probe_image, "network"))
    assert content == "network:unreachable up:lo"


def test_root_filesystem_is_read_only(
    runtime: DockerRuntime, probe_image: str, tmp_path: Path
) -> None:
    _, content = _probe(runtime, _request(tmp_path, probe_image, "rootfs"))
    assert content == "rootfs:readonly"


def test_tmp_is_writable(runtime: DockerRuntime, probe_image: str, tmp_path: Path) -> None:
    _, content = _probe(runtime, _request(tmp_path, probe_image, "tmp"))
    assert content == "tmp:writable"


def test_input_is_read_only(runtime: DockerRuntime, probe_image: str, tmp_path: Path) -> None:
    request = _request(tmp_path, probe_image, "input")
    _, content = _probe(runtime, request)
    assert content == "input:readonly"
    assert sorted(path.name for path in request.input_dir.iterdir()) == ["input.docx"]
    assert (request.input_dir / "input.docx").read_bytes() == b"probe input"


def test_runner_end_to_end_with_the_probe(
    runtime: DockerRuntime, probe_image: str, tmp_path: Path
) -> None:
    image = runtime.inspect_image(probe_image)
    assert image is not None
    pinned = [d for d in image.repo_digests if d.startswith(f"{PROBE_REPOSITORY}@")]
    if not pinned:
        pytest.skip("this image store assigns no content digest to locally built images")
    env = make_run_env(tmp_path, docs=2, engines=("probe",))
    write_adapter(env.adapters_dir, "probe", image=pinned[0], configs=("default", "ok"))
    # The adapter holds exactly the files the probe image was built from (question Q104).
    for name in ("Dockerfile", "entrypoint.sh"):
        shutil.copy(PROBE_DIR / name, env.adapters_dir / "probe" / name)
    write_run_spec(env.spec_path, env.corpus, [("probe", "ok")])

    outcome = env.execute(runtime)

    layout = RunLayout(outcome.run_dir)
    assert [a.status for a in read_attempts(layout.attempts)] == ["ok", "ok"]
    for evidence in read_evidence(layout.evidence):
        assert evidence.network_mode == "none"
        assert evidence.readonly_rootfs
        assert evidence.removed
        assert evidence.image_id == image.image_id
    assert layout.receipt.exists()
