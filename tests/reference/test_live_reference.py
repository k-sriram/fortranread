"""Live compiler tests, never run implicitly."""

import copy

import pytest

from tests.reference.fixtures import (
    FIXTURES,
    load_json,
    load_manifest,
    run_cases,
    semantic_observations,
)
from tests.reference.runner import CommandFailed, CompilerRunner
from tools.probe_processor import capture

pytestmark = pytest.mark.reference


def test_live_capture_matches_frozen_baseline(reference_compiler, tmp_path):
    profile, observations = capture(reference_compiler.executable, tmp_path)
    frozen = load_json(FIXTURES / "observations.json")
    assert observations["catalogue"] == frozen["catalogue"]
    assert observations["models"] == frozen["models"]
    baseline = {case["id"]: case for case in frozen["cases"]}
    assert len(observations["cases"]) == len(baseline)
    for case in observations["cases"]:
        old = baseline[case["id"]]
        assert semantic_observations(case["observations"]) == semantic_observations(
            old["observations"]
        )
        assert case["generated_files"] == old["generated_files"]
    assert profile["implementation"]["supported_operations"] == []


def test_compilation_failure_is_reported(reference_compiler, tmp_path):
    source = tmp_path / "invalid.f90"
    source.write_text("program invalid\nthis is invalid Fortran\nend program\n")
    with pytest.raises(CommandFailed, match="Command exited"):
        CompilerRunner(reference_compiler).compile(source, tmp_path)


def test_execution_failure_is_reported(reference_compiler, tmp_path):
    source = tmp_path / "failure.f90"
    source.write_text(
        "program failure\nerror stop 'expected execution failure'\nend program\n"
    )
    runner = CompilerRunner(reference_compiler)
    executable = runner.compile(source, tmp_path)
    with pytest.raises(CommandFailed, match="expected execution failure"):
        runner.run(executable, tmp_path)


def test_initial_state_metadata_drives_the_program(reference_compiler, tmp_path):
    manifest = copy.deepcopy(load_manifest())
    case = next(
        item for item in manifest["cases"] if item["id"] == "null-retains-value"
    )
    case["initial"]["b"]["value"] = 71
    case["expected"]["observations"]["values"] = "1 71 3"
    manifest["cases"] = [case]
    reports = run_cases(CompilerRunner(reference_compiler), tmp_path, manifest)
    assert reports[0]["observations"]["values"] == "1 71 3"
