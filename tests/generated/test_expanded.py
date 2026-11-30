"""Independent replay and coverage requirements for the version 2 campaign."""

import json
from copy import deepcopy
from pathlib import Path

import pytest

from tests.generated.cases import DEFAULT_SEEDS, digest
from tests.generated.expanded_cases import (
    BINARY_OPERATIONS,
    FRAMINGS,
    coverage,
    generate,
    render,
)
from tests.generated.expanded_replay import differences, python_observation
from tests.generated.test_evidence import audit_states, profile
from tests.reference.runner import sha256

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = json.loads(
    (ROOT / "tests/fixtures/reference/m13/windows/generated-expanded.json").read_text(
        encoding="utf-8"
    )
)
CASES = EVIDENCE["cases"]
REPLAYS = [
    (case, transport)
    for case in CASES
    for transport in (
        ["binary", "text", "forward"]
        if case.get("source") == "external" and case.get("engine") != "binary"
        else (
            ["binary", "forward"]
            if case.get("source") == "external" or case["generator_engine"] == "binary"
            else ["binary"]
        )
    )
]


@pytest.mark.parametrize(
    "case,transport",
    REPLAYS,
    ids=[f"{case['id']}-{transport}" for case, transport in REPLAYS],
)
def test_expanded_components_kinds_dependencies_and_recovery(
    case, transport, profile, audit_states
):
    native = EVIDENCE["observations"][case["id"]]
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
    actual = python_observation(case, profile, transport=transport)
    assert not differences(case, native, actual, transport=transport), dict(
        recipe=case, native=native, actual=actual
    )


def test_version_two_seeds_rendering_and_native_provenance():
    cases = [case for seed in DEFAULT_SEEDS for case in generate(seed)]
    assert cases == CASES
    assert EVIDENCE["catalogue_sha256"] == digest(cases)
    assert coverage(cases) == EVIDENCE["coverage"]
    assert all(render(case) == case for case in cases)
    assert (
        EVIDENCE["python_compared"]
        and not EVIDENCE["mismatches"]
        and not EVIDENCE["capture_failures"]
    )
    for name, value in EVIDENCE["harness_sha256"].items():
        assert sha256(ROOT / name) == value


def test_required_binary_and_dependent_complex_cells_have_native_results():
    for operation in BINARY_OPERATIONS:
        for framing in FRAMINGS:
            for scenario in ("success", "partial", "oversized", "short-payload", "eof"):
                matches = [
                    case
                    for case in CASES
                    if case["generator_engine"] == "binary"
                    and case["structure"]["operation"] == operation
                    and case["framing"] == framing
                    and case["scenario"] == scenario
                ]
                assert len(matches) == len(DEFAULT_SEEDS), (
                    operation,
                    framing,
                    scenario,
                )
                condition = (
                    "ERROR"
                    if scenario in ("oversized", "short-payload")
                    else "EOF" if scenario == "eof" else "OK"
                )
                assert all(
                    EVIDENCE["observations"][case["id"]]["first.condition"] == condition
                    for case in matches
                )
    for engine in ("list", "formatted"):
        for kind in (4, 8):
            for source in ("external", "scalar", "array"):
                for scenario in ("success", "zero", "bad-imaginary", "eof"):
                    matches = [
                        case
                        for case in CASES
                        if case.get("engine") == engine
                        and case["kind"] == kind
                        and case["layout"] == "dependent"
                        and case["source"] == source
                        and case["scenario"] == scenario
                    ]
                    assert len(matches) == len(DEFAULT_SEEDS), (
                        engine,
                        kind,
                        source,
                        scenario,
                    )
                    condition = (
                        "ERROR"
                        if scenario == "bad-imaginary"
                        else "EOF" if scenario == "eof" else "OK"
                    )
                    assert all(
                        EVIDENCE["observations"][case["id"]]["first_condition"]
                        == condition
                        for case in matches
                    )
    for kind in (4, 8):
        for layout in ("dependent", "mixed"):
            for framing in FRAMINGS:
                for scenario in (
                    "success",
                    "short-imaginary",
                    "eof",
                    "backspace",
                    "recover-error",
                    "recover-eof",
                ):
                    matches = [
                        case
                        for case in CASES
                        if case.get("engine") == "binary"
                        and case["kind"] == kind
                        and case["layout"] == layout
                        and case["framing"] == framing
                        and case["scenario"] == scenario
                    ]
                    assert len(matches) == len(DEFAULT_SEEDS), (
                        kind,
                        layout,
                        framing,
                        scenario,
                    )


@pytest.mark.reference
def test_fresh_expanded_native_capture(reference_compiler):
    from tools.probe_generated_expanded import capture

    fresh = capture(reference_compiler.executable, DEFAULT_SEEDS, compare=True)
    assert not fresh["mismatches"] and not fresh["capture_failures"]
    assert fresh["observations"] == EVIDENCE["observations"]
