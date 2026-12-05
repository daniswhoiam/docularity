"""The official reference values of the table metrics hold together (S1.5 WP1).

The fixtures in ``tests/reference/official/`` were produced by the official TEDS and GriTS
code inside a container (``README.md`` there). These tests need neither Docker, nor the
network, nor the official code. They check the fixtures' shape and consistency: every pair has
a recorded value or failure, the values lie in their ranges, the provenance is complete and
agrees with the Dockerfile and the lock, and ``pairs.json`` is what ``write_pairs.py`` writes.
There is no docularity implementation of these metrics here; WP3 and WP4 test theirs against
these values.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import tomllib
from pathlib import Path
from typing import Any, cast

import pytest

from reference.official import fetch_samples, write_pairs

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent / "official"
DOCKERFILE = HERE / "image" / "Dockerfile"
LOCK = HERE / "image" / "requirements.lock"

GRITS_KEYS = (
    "grits_top",
    "grits_precision_top",
    "grits_recall_top",
    "grits_top_upper_bound",
    "grits_con",
    "grits_precision_con",
    "grits_recall_con",
    "grits_con_upper_bound",
)
# The pairs whose prediction is written differently for the two implementations: an entity
# that strict XML does not define is written as a character reference for GriTS.
DIFFERENT_FORMS = {"nbsp-vs-space"}
SHA256 = re.compile(r"[0-9a-f]{64}")
COMMIT = re.compile(r"[0-9a-f]{40}")
WHERE = re.compile(r"(metric|grits)\.py:[0-9]+ in [A-Za-z_]+")

Json = dict[str, Any]


def _load(name: str) -> Json:
    return cast(Json, json.loads((HERE / name).read_text("utf-8")))


@pytest.fixture(scope="module")
def pairs() -> list[Json]:
    return cast(list[Json], _load("pairs.json")["pairs"])


@pytest.fixture(scope="module")
def values() -> Json:
    return _load("official_values.json")


@pytest.fixture(scope="module")
def samples() -> Json:
    return _load("pubtabnet_samples.json")


def _wrapped(table: str) -> str:
    return "" if table == "" else f"<html><body>{table}</body></html>"


def _score(value: object) -> float:
    assert isinstance(value, float), value
    assert 0.0 <= value <= 1.0, value
    return value


def _check_failure(result: Json) -> None:
    assert set(result) <= {"raised", "message", "where", "printed", "warned"}
    assert isinstance(result["raised"], str)
    assert result["raised"]
    assert isinstance(result["message"], str)
    assert result["where"]
    for frame in result["where"]:
        assert WHERE.fullmatch(frame), frame


def _lock_pins() -> dict[str, str]:
    pins = re.findall(r"^([A-Za-z0-9_.-]+)==(\S+) \\$", LOCK.read_text("utf-8"), re.MULTILINE)
    return dict(pins)


# --------------------------------------------------------------------------- the pairs


def test_the_pairs_are_what_write_pairs_writes() -> None:
    assert (HERE / "pairs.json").read_text("ascii") == write_pairs.render()


def test_every_pair_has_a_unique_id_and_says_in_one_line_what_it_shows(pairs: list[Json]) -> None:
    ids = [pair["id"] for pair in pairs]
    assert 30 <= len(ids) <= 60
    assert len(set(ids)) == len(ids)
    for pair in pairs:
        assert re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", pair["id"])
        assert pair["shows"].strip()
        assert "\n" not in pair["shows"]


def test_each_pair_is_written_in_the_form_each_implementation_reads(pairs: list[Json]) -> None:
    for pair in pairs:
        teds, grits = pair["teds"], pair["grits"]
        for side in ("true", "pred"):
            assert grits[side] == "" or (
                grits[side].startswith("<table>") and grits[side].endswith("</table>")
            )
            if pair["id"] in DIFFERENT_FORMS and side == "pred":
                assert teds[side] != _wrapped(grits[side])
                assert teds[side].startswith("<html><body><table>")
            else:
                assert teds[side] == _wrapped(grits[side]), (pair["id"], side)


# --------------------------------------------------------------------------- the values


def test_there_is_a_result_for_every_pair_in_order(pairs: list[Json], values: Json) -> None:
    assert [entry["id"] for entry in values["values"]] == [pair["id"] for pair in pairs]
    assert values["pairs"]["file"] == "pairs.json"
    digest = hashlib.sha256((HERE / "pairs.json").read_bytes()).hexdigest()
    assert values["pairs"]["sha256"] == digest


def test_every_result_is_a_value_in_range_or_a_recorded_failure(values: Json) -> None:
    for entry in values["values"]:
        assert set(entry) == {"id", "teds", "teds_s", "grits"}
        for metric in ("teds", "teds_s"):
            result = entry[metric]
            if "value" in result:
                assert set(result) <= {"value", "printed", "warned"}
                _score(result["value"])
            else:
                _check_failure(result)
        result = entry["grits"]
        if "value" in result:
            assert set(result) <= {"value", "printed", "warned"}
            assert tuple(result["value"]) == GRITS_KEYS
            for key in GRITS_KEYS:
                _score(result["value"][key])
        else:
            _check_failure(result)


def test_structure_only_never_scores_below_teds(values: Json) -> None:
    for entry in values["values"]:
        teds, teds_s = entry["teds"], entry["teds_s"]
        assert ("value" in teds) == ("value" in teds_s), entry["id"]
        if "value" in teds:
            assert teds_s["value"] >= teds["value"] - 1e-12, entry["id"]


def test_each_grits_f_is_the_harmonic_mean_of_its_precision_and_recall(values: Json) -> None:
    for entry in values["values"]:
        if "value" not in entry["grits"]:
            continue
        scores = entry["grits"]["value"]
        for kind in ("top", "con"):
            f = scores[f"grits_{kind}"]
            p = scores[f"grits_precision_{kind}"]
            r = scores[f"grits_recall_{kind}"]
            expected = 0.0 if p + r == 0 else 2 * p * r / (p + r)
            assert math.isclose(f, expected, rel_tol=0, abs_tol=1e-12), (entry["id"], kind)


def test_identical_tables_score_one_wherever_a_value_was_returned(
    pairs: list[Json], values: Json
) -> None:
    identical = [
        pair["id"]
        for pair in pairs
        if pair["teds"]["true"] == pair["teds"]["pred"]
        and pair["grits"]["true"] == pair["grits"]["pred"]
    ]
    assert len(identical) >= 5
    by_id = {entry["id"]: entry for entry in values["values"]}
    for pair_id in identical:
        entry = by_id[pair_id]
        for metric in ("teds", "teds_s"):
            if "value" in entry[metric]:
                assert entry[metric]["value"] == 1.0, (pair_id, metric)
        if "value" in entry["grits"]:
            assert all(entry["grits"]["value"][key] == 1.0 for key in GRITS_KEYS), pair_id


# --------------------------------------------------------------------------- provenance


def test_the_provenance_names_the_sources_the_dockerfile_fetches(values: Json) -> None:
    provenance = values["provenance"]
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", provenance["date"])
    dockerfile = DOCKERFILE.read_text("utf-8")
    sources = provenance["sources"]
    assert [source["path"] for source in sources] == ["src/metric.py", "src/grits.py"]
    for source in sources:
        assert COMMIT.fullmatch(source["commit"])
        assert SHA256.fullmatch(source["sha256"])
        assert source["repository"].startswith("https://github.com/")
        assert source["licence"] in {"Apache-2.0", "MIT"}
        assert source["called"]
        name = source["path"].removeprefix("src/")
        repository = source["repository"].removeprefix("https://github.com/")
        url = f"https://raw.githubusercontent.com/{repository}/{source['commit']}/{source['path']}"
        assert f"--checksum=sha256:{source['sha256']} \\\n    {url} \\\n" in dockerfile
        assert provenance["environment"]["sources"][name] == source["sha256"]


def test_the_provenance_names_the_image_and_its_environment(values: Json) -> None:
    provenance = values["provenance"]
    image = provenance["image"]
    base = re.search(r"^FROM (\S+)$", DOCKERFILE.read_text("utf-8"), re.MULTILINE)
    assert base is not None
    assert image["base"] == base.group(1)
    assert re.fullmatch(r"[a-z0-9.:-]+@sha256:[0-9a-f]{64}", image["base"])
    assert re.fullmatch(r"sha256:[0-9a-f]{64}", image["id"])
    assert image["platform"].startswith("linux/")
    assert "--network none --read-only --tmpfs /tmp" in image["run"]
    assert "--no-cache" in image["build"]
    environment = provenance["environment"]
    assert re.fullmatch(r"3\.\d+\.\d+", environment["python"])
    assert image["base"].startswith(f"python:{environment['python']}-")
    assert environment["packages"] == _lock_pins()
    assert environment["libxml2"]
    assert environment["mupdf"]
    assert provenance["runner"] == "tests/reference/official/image/runner.py"


# --------------------------------------------------------------------------- PubTabNet samples


def test_the_samples_are_the_pinned_files_and_their_tables_are_not_committed(
    samples: Json,
) -> None:
    assert samples["repository"] == fetch_samples.REPOSITORY
    assert samples["commit"] == fetch_samples.COMMIT
    assert {entry["path"]: entry["sha256"] for entry in samples["files"]} == {
        f"src/{name}": digest for name, digest in fetch_samples.FILES.items()
    }
    text = (HERE / "pubtabnet_samples.json").read_text("ascii")
    assert "<table" not in text
    assert "<td" not in text
    assert "/tests/reference/official/cache/" in (ROOT / ".gitignore").read_text("utf-8")


def test_each_sample_has_the_notebook_score_and_the_container_scores(samples: Json) -> None:
    entries = samples["samples"]
    ids = [entry["id"] for entry in entries]
    assert len(ids) == 20
    assert len(set(ids)) == len(ids)
    assert ids == sorted(ids)
    for entry in [*entries, samples["demo"]]:
        published = _score(entry["notebook"])
        container = entry["container"]
        assert set(container) == {"teds", "teds_s"}
        for metric in ("teds", "teds_s"):
            if "value" in container[metric]:
                _score(container[metric]["value"])
            else:
                _check_failure(container[metric])
        if "value" in container["teds"]:
            value = container["teds"]["value"]
            assert entry["equal"] == (value == published)
            assert entry["difference"] == value - published
        else:
            assert entry["equal"] is False


def test_the_agreement_counts_what_the_entries_say(samples: Json) -> None:
    compared = [*samples["samples"], samples["demo"]]
    agreement = samples["agreement"]
    assert agreement["compared"] == len(compared) == 21
    assert agreement["equal"] == sum(1 for entry in compared if entry["equal"])
    differences = [abs(entry["difference"]) for entry in compared if "difference" in entry]
    assert agreement["largest_difference"] == max(differences)


def test_the_samples_were_scored_in_the_image_the_values_were(samples: Json, values: Json) -> None:
    assert samples["provenance"]["image"] == values["provenance"]["image"]
    assert samples["provenance"]["environment"] == values["provenance"]["environment"]


# --------------------------------------------------------------------------- licences


def test_the_gpl_and_agpl_packages_are_no_dependency_of_docularity() -> None:
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))
    project = cast(Json, pyproject["project"])
    groups = cast(dict[str, list[str]], pyproject.get("dependency-groups", {}))
    declared = [*cast(list[str], project["dependencies"])]
    for group in groups.values():
        declared += group
    names = {re.split(r"[<>=!~\[; ]", spec, maxsplit=1)[0].lower() for spec in declared}
    locked = {
        str(package["name"]).lower()
        for package in cast(
            list[Json], tomllib.loads((ROOT / "uv.lock").read_text("utf-8"))["package"]
        )
    }
    for name in ("distance", "pymupdf"):
        assert name not in names
        assert name not in locked
