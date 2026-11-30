"""Replay the independently reviewed M13 Linux observations on every Python host."""

import json
from copy import deepcopy
from pathlib import Path

import pytest

from fortranread import ProcessorProfile
from tests.generated import corpus
from tests.generated.expanded_replay import differences as expanded_differences
from tests.generated.expanded_replay import python_observation as expanded_python
from tests.generated.replay import differences, python_observation, reviewed_boundary
from tests.generated.test_evidence import REPLAYS as ORIGINAL
from tests.generated.test_evidence import audit_states
from tests.generated.test_expanded import REPLAYS as EXPANDED
from tests.reference.runner import ReferenceError, sha256
from tools.check_m13_capture import check_suite

ROOT = Path(__file__).resolve().parents[2]
DIRECTORY = ROOT / "tests/fixtures/reference/m13/linux"
DATA = {
    name: json.loads((DIRECTORY / (name + ".json")).read_text(encoding="utf-8"))
    for name in ("generated", "generated-expanded", "corpus")
}


@pytest.fixture(scope="module")
def linux():
    return ProcessorProfile.load("gfortran-15.1.0-x86_64-linux-gnu")


@pytest.mark.parametrize(
    "case,transport",
    ORIGINAL,
    ids=[f"linux-{case['id']}-{transport}" for case, transport in ORIGINAL],
)
def test_original_linux_values_conditions_and_boundary(
    case, transport, linux, audit_states
):
    native = DATA["generated"]["observations"][case["id"]]
    actual = python_observation(case, linux, transport=transport)
    delta = differences(case, native, actual)
    assert not delta or reviewed_boundary(case, native, actual, linux.id), dict(
        recipe=case, differences=delta
    )


@pytest.mark.parametrize(
    "case,transport",
    EXPANDED,
    ids=[f"linux-{case['id']}-{transport}" for case, transport in EXPANDED],
)
def test_expanded_linux_components_dependencies_and_recovery(
    case, transport, linux, audit_states
):
    native = DATA["generated-expanded"]["observations"][case["id"]]
    if transport == "forward" and case["generator_engine"] == "binary":
        case = deepcopy(case)
        stop = next(
            i
            for i, step in enumerate(case["steps"])
            if step["operation"] in ("rewind", "backspace")
        )
        case["steps"] = case["steps"][:stop]
        labels = {step["label"] for step in case["steps"]}
        native = {
            key: value for key, value in native.items() if key.split(".")[0] in labels
        }
    actual = expanded_python(case, linux, transport=transport)
    assert not expanded_differences(case, native, actual, transport=transport), dict(
        recipe=case, native=native, actual=actual
    )


@pytest.mark.parametrize("recipe", DATA["corpus"]["cases"], ids=lambda case: case["id"])
@pytest.mark.parametrize("transport", ("binary", "text", "forward"))
def test_linux_public_corpus_through_eof(recipe, transport, linux, audit_states):
    expected = {
        key: value
        for key, value in DATA["corpus"]["observations"][recipe["id"]].items()
        if not key.endswith(".iostat")
    }
    assert corpus.python_observation(recipe, linux, transport=transport) == expected


def test_reviewed_linux_inputs_and_raw_protocol_provenance():
    manifest = json.loads((DIRECTORY / "manifest.json").read_text(encoding="utf-8"))
    for name, record in manifest["files"].items():
        assert sha256(DIRECTORY / record["path"]) == record["sha256"]
        windows = json.loads(
            (ROOT / "tests/fixtures/reference/m13/windows" / record["path"]).read_text(
                encoding="utf-8"
            )
        )
        evidence = DATA[name]
        assert evidence["cases"] == windows["cases"]
        if name != "corpus":
            assert evidence["python_compared"] is False
        assert check_suite(name, evidence, evidence)["status"] == "passed"


@pytest.mark.parametrize(
    "field",
    (
        "compiler",
        "flags",
        "sources",
        "harness_sha256",
        "cases",
        "python_compared",
        "capture_failures",
    ),
)
def test_native_gate_rejects_changed_identity_inputs_or_capture_failure(field):
    expected = DATA["generated-expanded"]
    changed = deepcopy(expected)
    if field == "compiler":
        changed[field]["sha256"] = "0" * 64
    elif field == "flags":
        changed[field] = changed[field][:-1]
    elif field == "sources":
        changed[field]["complex"]["compiled_sha256"] = "0" * 64
    elif field == "harness_sha256":
        changed[field].pop(next(iter(changed[field])))
    elif field == "cases":
        changed[field][0]["scenario"] = "injected-input-change"
    elif field == "python_compared":
        changed[field] = True
    else:
        changed[field] = [dict(error="injected native failure")]
    with pytest.raises(ReferenceError):
        check_suite("generated-expanded", expected, changed)


def test_native_gate_detects_changed_observation_and_incomplete_execution_log():
    expected = DATA["generated-expanded"]
    changed = deepcopy(expected)
    name = changed["cases"][0]["id"]
    observed = changed["observations"][name]
    observed["first.condition"] = "ERROR"
    with pytest.raises(ReferenceError, match="stdout"):
        check_suite("generated-expanded", expected, changed)
    changed = deepcopy(expected)
    changed["commands"].pop()
    with pytest.raises(ReferenceError, match="execution log"):
        check_suite("generated-expanded", expected, changed)
    changed = deepcopy(expected)
    before = changed["observations"][name]["first.value_1"]
    changed["observations"][name]["first.value_1"] = "123"
    command = next(
        command for command in changed["commands"] if command.get("case_id") == name
    )
    command["stdout"] = command["stdout"].replace(
        f"first.value_1 {before}", "first.value_1 123", 1
    )
    result = check_suite("generated-expanded", expected, changed)
    assert result["status"] == "failed" and result["differences"][0]["path"] == [
        name,
        "first.value_1",
    ]


def test_linux_boundary_is_exact_and_never_masks_another_observation(linux):
    evidence = DATA["generated"]
    case = next(
        case for case in evidence["cases"] if case["id"] == "s8675309-00249-formatted"
    )
    native = evidence["observations"][case["id"]]
    actual = python_observation(case, linux)
    assert actual == {"first_condition": "ERROR"} and reviewed_boundary(
        case, native, actual, linux.id
    )
    changed = dict(native, value_1="1")
    assert not reviewed_boundary(case, changed, actual, linux.id)
    assert not reviewed_boundary(dict(case, pad="YES"), native, actual, linux.id)
