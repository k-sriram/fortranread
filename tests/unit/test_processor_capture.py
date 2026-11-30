"""Capture validation must bind to the selected identity, including on non-Linux hosts."""

import copy
import json

import pytest

from fortranread import ProcessorProfile
from tests.reference.fixtures import FIXTURES, load_json, validate_schema
from tests.reference.runner import Compiler, ReferenceError, sha256
from tools import probe_processor


def linux_identity():
    # Synthetic identity for testing validation; this is not native Linux evidence.
    compiler = Compiler(
        "/opt/gcc/bin/gfortran",
        "15.1.0",
        "x86_64-linux-gnu",
        "GNU Fortran",
        "a" * 64,
        {"path": "/opt/gcc/lib/libgfortran.so.5", "sha256": "b" * 64},
        {"LC_ALL": "C.UTF-8"},
    )
    return compiler, dict(
        id="gfortran-15.1.0-x86_64-linux-gnu", compiler=compiler.as_dict()
    )


def test_processor_capture_accepts_selected_linux_identity_without_granting_a_policy(
    tmp_path, monkeypatch
):
    compiler, identity = linux_identity()
    recorded = load_json(FIXTURES / "observations.json")
    monkeypatch.setattr(probe_processor, "identify_compiler", lambda _: compiler)

    def collect(runner, work):
        (work / "models.f90").write_text(
            "! synthetic probe for capture validation\n", encoding="ascii"
        )
        runner.records.append(
            dict(
                operation="execute",
                argv=["synthetic-model-probe"],
                cwd=str(work),
                returncode=0,
                stdout="",
                stderr="",
                path_prepend="synthetic",
            )
        )
        return copy.deepcopy(recorded["catalogue"]), copy.deepcopy(recorded["models"])

    def cases(runner, directory, manifest, *, verify_expected):
        assert not verify_expected
        return copy.deepcopy(recorded["cases"])

    monkeypatch.setattr(probe_processor, "collect_models", collect)
    monkeypatch.setattr(probe_processor, "run_cases", cases)
    profile, observations = probe_processor.capture(
        "synthetic", tmp_path, reference_profile=identity, verify_expected=False
    )
    assert profile["id"] == observations["profile_id"] == identity["id"]
    assert profile["compiler"] == observations["compiler"] == compiler.as_dict()
    assert profile["provenance"]["observations_sha256"] == sha256(
        tmp_path / "observations.json"
    )
    assert json.loads((tmp_path / (identity["id"] + ".json")).read_text()) == profile
    loaded = ProcessorProfile.from_file(tmp_path / (identity["id"] + ".json"))
    assert loaded.policy_id is None and loaded.supported_operations == frozenset()


@pytest.fixture(params=["profile", "observations"])
def selected_capture(request):
    _, identity = linux_identity()
    if request.param == "profile":
        data = ProcessorProfile.load().to_dict()
        data["id"] = identity["id"]
        schema = FIXTURES / "profile-schema.json"
        identifier = "id"
    else:
        data = load_json(FIXTURES / "observations.json")
        data["profile_id"] = identity["id"]
        schema = FIXTURES / "observations-schema.json"
        identifier = "profile_id"
    data["compiler"] = copy.deepcopy(identity["compiler"])
    return data, schema, identifier, identity


def test_selected_capture_schema_keeps_the_frozen_windows_default_strict(
    selected_capture,
):
    data, schema, _, identity = selected_capture
    original_schema_hash = sha256(schema)
    validate_schema(data, schema, processor_identity=identity)
    with pytest.raises(ReferenceError, match="was expected"):
        validate_schema(data, schema)
    assert sha256(schema) == original_schema_hash


@pytest.mark.parametrize(
    "change", ["identifier", "version", "target", "hash", "measurement", "provenance"]
)
def test_selected_capture_schema_rejects_mismatched_or_incomplete_data(
    selected_capture, change
):
    data, schema, identifier, identity = selected_capture
    if change == "identifier":
        data[identifier] = "gfortran-15.1.0-x86_64-w64-mingw32"
    elif change in ("version", "target"):
        data["compiler"][change] = "different"
    elif change == "hash":
        data["compiler"]["runtime"]["sha256"] = "invalid"
    elif change == "measurement":
        del (data["measured"] if identifier == "id" else data)["models"]
    elif identifier == "id":
        del data["provenance"]["observations_sha256"]
    else:
        del data["generated_model_source_sha256"]
    with pytest.raises(ReferenceError):
        validate_schema(data, schema, processor_identity=identity)


def test_selected_profile_schema_does_not_allow_claiming_runtime_support():
    profile = ProcessorProfile.load().to_dict()
    _, identity = linux_identity()
    profile["id"], profile["compiler"] = identity["id"], identity["compiler"]
    profile["implementation"]["supported_operations"] = ["list-directed"]
    with pytest.raises(ReferenceError):
        validate_schema(
            profile, FIXTURES / "profile-schema.json", processor_identity=identity
        )
