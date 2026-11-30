"""Replay the independently captured GNU/Linux build on any Python host."""

import json
from io import BytesIO
from pathlib import Path

import pytest

from fortranread import FormattedSource, IOCondition, ProcessorProfile, convert_text
from tests.reference import (
    binary_cases,
    complex_cases,
    extended_formats_cases,
    formatted_cases,
    integration_cases,
    list_cases,
    phase1_cases,
    source_sequences,
)
from tests.unit.test_conversion_evidence import context, descriptor

ROOT = Path(__file__).resolve().parents[2]
DIRECTORY = ROOT / "tests/fixtures/reference/gnu-linux-15.1.0"
EVIDENCE = {
    name: json.loads((DIRECTORY / (name + ".json")).read_text(encoding="utf-8"))
    for name in (
        "conversion",
        "list-directed",
        "formatted",
        "extended-formats",
        "complex",
        "binary",
        "phase1",
        "source-sequences",
    )
}
SCALARS = [
    item
    for item in EVIDENCE["conversion"]["cases"]
    if item.get("scope", "scalar") == "scalar"
]
MODULES = {
    "list-directed": list_cases,
    "formatted": formatted_cases,
    "extended-formats": extended_formats_cases,
    "complex": complex_cases,
}
STATEMENTS = [
    (name, case, transport)
    for name in MODULES
    for case in EVIDENCE[name]["cases"]
    for transport in (
        ["binary"]
        if case["source"] != "external"
        else (
            ["binary", "text", "forward"]
            if name == "complex" and case["engine"] != "binary"
            else (
                ["binary", "forward"]
                if name == "complex" and case["mutation"] == "normal"
                else ["binary"] if name == "complex" else ["binary", "text"]
            )
        )
    )
]
BINARY = EVIDENCE["binary"]
BINARY_CASES = {case["id"]: case for case in BINARY["cases"]}
BINARY_SEQUENCES = [
    (variant, BINARY_CASES[name], False)
    for variant, cases in BINARY["observations"].items()
    for name in cases
]
for variant, case, _ in list(BINARY_SEQUENCES):
    if "raw_hex" in case:
        continue
    steps = []
    for step in case["steps"]:
        if step["operation"] in ("rewind", "backspace"):
            break
        steps.append(step)
    if steps:
        BINARY_SEQUENCES.append((variant, dict(case, steps=steps), True))


@pytest.fixture(scope="module")
def linux():
    return ProcessorProfile.load("gfortran-15.1.0-x86_64-linux-gnu")


@pytest.mark.parametrize("item", SCALARS, ids=lambda item: item["id"])
def test_scalar_conversion_matches_linux_native_bits(item, linux):
    result = convert_text(
        item["text"], descriptor(item), profile=linux, context=context(item)
    )
    if result.condition is IOCondition.ERROR:
        actual = "ERROR"
    elif result.real is not None:
        actual = "OK:" + result.real.bits
    elif item["family"] == "logical":
        actual = "OK:T" if result.value else "OK:F"
    elif item["family"] == "character":
        actual = "OK:" + result.value.encode("latin-1").hex().upper()
    else:
        actual = "OK:" + str(result.value)
    assert actual == EVIDENCE["conversion"]["observations"][item["id"]]


@pytest.mark.parametrize(
    "name,case,transport",
    STATEMENTS,
    ids=[f'{name}-{case["id"]}-{transport}' for name, case, transport in STATEMENTS],
)
def test_statements_components_conditions_and_following_reads(
    name, case, transport, linux
):
    native = EVIDENCE[name]["observations"][case["id"]]
    if name == "complex":
        actual = complex_cases.python_observation(
            case,
            EVIDENCE[name]["files"],
            transport,
            reusable=transport != "binary",
            profile=linux,
        )
        if "native_timeout_seconds" in native:
            assert case["engine"] == "binary" and case["mutation"] != "normal"
            assert actual["first_condition"] in ("ERROR", "EOF")
            return
        expected = complex_cases.expected_observation(case, native)
        if transport == "forward" and case["post"] in ("rewind", "backspace"):
            expected = {
                key: value
                for key, value in expected.items()
                if not key.startswith("next_")
            }
    else:
        kwargs = dict(profile=linux, transport=transport)
        if name != "list-directed":
            kwargs["reusable"] = transport != "binary"
        actual = MODULES[name].python_observation(case, **kwargs)
        expected = {
            key: value
            for key, value in native.items()
            if key
            not in ("first_iostat", "first_message", "next_iostat", "next_message")
        }
        if name == "list-directed" and case["operation"] in ("dependent", "nested"):
            assert "first_condition" in actual
            assert ("next_condition" in actual) == ("next_condition" in expected)
            expected = {key: expected[key] for key in actual}
    assert actual == expected


@pytest.mark.parametrize(
    "variant,case,forward",
    BINARY_SEQUENCES,
    ids=[
        f'{variant}-{case["id"]}-{forward}'
        for variant, case, forward in BINARY_SEQUENCES
    ],
)
def test_binary_values_records_and_positioning(variant, case, forward, linux):
    raw = bytes.fromhex(
        case["raw_hex"]
        if "raw_hex" in case
        else BINARY["fixtures"][variant][case["file"]]["hex"]
    )
    actual = binary_cases.python_observation(case, raw, forward=forward, profile=linux)
    labels = {step["label"] for step in case["steps"]}
    expected = {
        key: value
        for key, value in BINARY["observations"][variant][case["id"]].items()
        if not key.endswith((".iostat", ".message")) and key.split(".")[0] in labels
    }
    assert actual == expected


@pytest.mark.parametrize(
    "case", EVIDENCE["phase1"]["cases"], ids=lambda case: case["id"]
)
def test_source_operation_witnesses(case, linux):
    evidence = EVIDENCE["phase1"]
    raw = bytes.fromhex(evidence["fixtures"][case["id"]]["hex"])
    expected = {
        key: value
        for key, value in evidence["observations"][case["id"]].items()
        if key != "iostat"
    }
    assert (
        phase1_cases.python_observation(case["operation"], raw, profile=linux)
        == expected
    )


@pytest.mark.parametrize("name", source_sequences.INPUTS)
def test_source_record_lifecycle(name, linux):
    with FormattedSource.from_stream(
        BytesIO(source_sequences.INPUTS[name]), profile=linux
    ) as source:
        actual = source_sequences.trace(source)
    expected = EVIDENCE["source-sequences"]["cases"][name]["observations"]
    assert actual == {
        key: value for key, value in expected.items() if not key.startswith("internal_")
    }


def test_mixed_engines_and_recovery(linux):
    expected = {
        key: value
        for key, value in EVIDENCE["phase1"]["integration"].items()
        if not key.startswith("connection.")
    }
    assert integration_cases.integration_observation(profile=linux) == expected


@pytest.mark.parametrize(
    "case", EVIDENCE["phase1"]["legacy_cases"], ids=lambda case: case["id"]
)
def test_reviewed_a_to_real_storage_extension(case, linux):
    expected = {
        key: value
        for key, value in EVIDENCE["phase1"]["legacy_observations"][case["id"]].items()
        if key not in ("first_iostat", "next_iostat", "first_message", "next_message")
    }
    assert integration_cases.legacy_observation(case, profile=linux) == expected
