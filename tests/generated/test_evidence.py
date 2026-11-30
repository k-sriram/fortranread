"""Compiler-free replay, state auditing, provenance and generator checks for M13."""

import hashlib
import json
import subprocess
import sys
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import pytest

from fortranread import (
    UNDEFINED,
    AssignmentState,
    FortranReader,
    IOCondition,
    ProcessorProfile,
)
from tests.generated import corpus
from tests.generated.cases import DEFAULT_SEEDS, digest, generate
from tests.generated.oracle import MODULES, instrument
from tests.generated.reduce import minimize, signature
from tests.generated.replay import differences, python_observation, reviewed_boundary
from tests.reference.runner import sha256

ROOT = Path(__file__).resolve().parents[2]
DIRECTORY = ROOT / "tests/fixtures/reference/m13/windows"
GENERATED = json.loads((DIRECTORY / "generated.json").read_text(encoding="utf-8"))
CORPUS = json.loads((DIRECTORY / "corpus.json").read_text(encoding="utf-8"))
BOUNDARIES = set(GENERATED["reviewed_boundaries"])
REPLAYS = [
    (case, transport)
    for case in GENERATED["cases"]
    for transport in (
        ["binary", "text"]
        if case.get("source") == "external" and case["generator_engine"] != "binary"
        else ["binary"]
    )
]
REPLAYS += [
    (case, "forward")
    for case in GENERATED["cases"]
    if case.get("source") == "external"
    and case["generator_engine"] in ("formatted", "complex")
    and case["post"] == "none"
]


@pytest.fixture(scope="module")
def profile():
    return ProcessorProfile.load(GENERATED["profile_id"])


@pytest.fixture
def audit_states():
    execute = FortranReader.execute

    def audited(reader, *args, **kwargs):
        result = execute(reader, *args, **kwargs)
        if result.condition in (IOCondition.ERROR, IOCondition.EOF):
            assert all(
                item.value is UNDEFINED
                and item.assignment is AssignmentState.INDETERMINATE
                and item.real is None
                and item.complex is None
                for item in result.destinations
            )
            assert all(group.marker is UNDEFINED for group in result.unexpanded_groups)
        for item in result.destinations:
            if (
                item.type.family == "complex"
                and item.assignment is AssignmentState.ASSIGNED
            ):
                assert item.complex is not None
                assert item.complex.real is not None and item.complex.imag is not None
        return result

    with patch.object(FortranReader, "execute", audited):
        yield


@pytest.mark.parametrize(
    "case,transport",
    REPLAYS,
    ids=[f"{case['id']}-{transport}" for case, transport in REPLAYS],
)
def test_generated_defined_values_conditions_and_recovery(
    case, transport, profile, audit_states
):
    native = GENERATED["observations"][case["id"]]
    actual = python_observation(case, profile, transport=transport)
    delta = differences(case, native, actual)
    if case["id"] in BOUNDARIES:
        assert delta and reviewed_boundary(case, native, actual, profile.id)
    else:
        assert not delta, dict(recipe=case, transport=transport, differences=delta)


@pytest.mark.parametrize("recipe", CORPUS["cases"], ids=lambda case: case["id"])
@pytest.mark.parametrize("transport", ("binary", "text", "forward"))
def test_complete_public_decks_through_eof(recipe, transport, profile, audit_states):
    expected = {
        key: value
        for key, value in CORPUS["observations"][recipe["id"]].items()
        if not key.endswith(".iostat")
    }
    assert corpus.python_observation(recipe, profile, transport=transport) == expected
    assert (
        sum(
            value == "EOF"
            for key, value in expected.items()
            if key.endswith(".condition")
        )
        == 1
    )


def test_seed_catalogue_provenance_and_coverage():
    cases = [
        case
        for seed in DEFAULT_SEEDS
        for case in generate(seed, GENERATED["cases_per_seed"])
    ]
    assert cases == GENERATED["cases"]
    assert digest(cases) == GENERATED["catalogue_sha256"]
    assert generate(DEFAULT_SEEDS[0], 8) == generate(DEFAULT_SEEDS[0], 256)[:8]
    assert not GENERATED["mismatches"] and not GENERATED["capture_failures"]
    assert GENERATED["python_compared"] is True
    for evidence in (GENERATED, CORPUS):
        for name, value in evidence["harness_sha256"].items():
            assert sha256(ROOT / name) == value
    assert {case["generator_engine"] for case in cases} == {
        "list",
        "formatted",
        "complex",
        "binary",
    }
    assert {case.get("source") for case in cases} >= {"external", "scalar", "array"}
    assert {case.get("operation") for case in cases} >= {
        *(
            f"{family}_{kind}"
            for family in ("integer", "logical")
            for kind in (1, 2, 4, 8, 16)
        ),
        "dependent",
        "nested",
        "singles",
        "doubles",
        "all_types",
    }
    assert {case.get("kind") for case in cases} >= {4, 8}
    assert {case.get("rounding") for case in cases} >= {
        "UP",
        "DOWN",
        "ZERO",
        "NEAREST",
        "COMPATIBLE",
        "PROCESSOR_DEFINED",
    }
    assert {
        observation.get("first_condition", observation.get("first.condition"))
        for observation in GENERATED["observations"].values()
    } >= {"OK", "ERROR", "EOF"}
    for engine, module in MODULES.items():
        assert sha256(module.PROGRAM) == GENERATED["sources"][engine]["template_sha256"]
        raw = (
            instrument(module.PROGRAM).encode()
            if engine in ("list", "formatted")
            else module.PROGRAM.read_bytes()
        )
        assert (
            hashlib.sha256(raw).hexdigest()
            == GENERATED["sources"][engine]["compiled_sha256"]
        )


def test_corpus_attribution_bytes_and_operation_recipes():
    manifest = json.loads(
        (corpus.DIRECTORY / "manifest.json").read_text(encoding="utf-8")
    )
    for filename, info in manifest["files"].items():
        raw = (corpus.DIRECTORY / filename).read_bytes()
        assert len(raw) == info["bytes"]
        assert hashlib.sha256(raw).hexdigest() == info["sha256"]
        assert (
            hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
            == info["git_blob_sha1"]
        )
        assert manifest["commit"] in info["url"]
    assert corpus.recipes() == CORPUS["cases"]
    assert sha256(corpus.PROGRAM) == CORPUS["program_sha256"]
    for filename, value in CORPUS["files"].items():
        assert sha256(corpus.DIRECTORY / filename) == value


def test_value_faults_and_changed_boundary_observations_are_not_hidden(profile):
    case = next(
        case
        for case in GENERATED["cases"]
        if case["id"] not in BOUNDARIES
        and GENERATED["observations"][case["id"]].get("value_1") is not None
    )
    native = GENERATED["observations"][case["id"]]
    actual = python_observation(case, profile)
    actual["value_1"] = "injected fault"
    assert "value_1" in differences(case, native, actual)
    assert not reviewed_boundary(case, native, actual, profile.id)
    case = next(case for case in GENERATED["cases"] if case["id"] in BOUNDARIES)
    changed = deepcopy(GENERATED["observations"][case["id"]])
    changed["value_1"] = "1"
    assert not reviewed_boundary(
        case, changed, {"first_condition": "ERROR"}, profile.id
    )


def test_reducer_preserves_the_failure_and_obeys_its_budget():
    case = dict(source="scalar", data="prefix!suffix")
    calls = []

    def still_fails(candidate):
        calls.append(candidate["data"])
        return "!" in candidate["data"]

    reduced, report = minimize(case, still_fails, max_attempts=100)
    assert reduced["data"] == "!" and report["attempts"] == len(calls)
    again, repeated = minimize(case, lambda c: "!" in c["data"], max_attempts=100)
    assert (again, repeated) == (reduced, report)
    _, report = minimize(case, lambda c: False, max_attempts=3)
    assert report["attempts"] == 3
    _, report = minimize(
        dict(case, operation="nested"), lambda c: pytest.fail("unsafe count reduction")
    )
    assert report["attempts"] == 0
    assert signature(
        {"first_condition": {"native": "OK", "python": "EOF"}}
    ) != signature({"first_condition": {"native": "EOF", "python": "OK"}})


def test_native_capture_modules_do_not_import_the_implementation():
    code = (
        "import sys; import tools.probe_generated; import tools.probe_generated_expanded; import tools.probe_corpus; import tools.check_m13_capture; "
        "assert not any(k=='fortranread' or k.startswith('fortranread.') for k in sys.modules)"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.reference
def test_fresh_generated_native_capture(reference_compiler):
    from tools.probe_generated import capture

    fresh = capture(
        reference_compiler.executable,
        DEFAULT_SEEDS,
        GENERATED["cases_per_seed"],
        compare=True,
    )
    assert not fresh["mismatches"] and not fresh["capture_failures"]
    assert fresh["observations"] == GENERATED["observations"]


@pytest.mark.reference
def test_fresh_corpus_native_capture(reference_compiler):
    from tools.probe_corpus import capture

    assert (
        capture(reference_compiler.executable)["observations"] == CORPUS["observations"]
    )
