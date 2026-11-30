"""Linux policy registration is explicit, compiler-free and dependency-bound."""

import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from fortranread import (
    ConversionContext,
    ProcessorProfile,
    Real,
    UnsupportedFeatureError,
    convert_text,
)
from tests.reference.runner import ReferenceError
from tools.check_native_profile import dependencies, verify

PROFILE = "gfortran-15.1.0-x86_64-linux-gnu"
DIRECTORY = Path(__file__).resolve().parents[1] / "fixtures/reference/gnu-linux-15.1.0"


def test_frozen_linux_capture_and_derived_profile_have_verified_provenance():
    manifest = json.loads((DIRECTORY / "manifest.json").read_text())
    assert manifest["status"] == "captured"
    assert len(manifest["components"]) == 9
    for item in (*manifest["components"].values(), manifest["profile"]):
        assert (
            hashlib.sha256((DIRECTORY / item["path"]).read_bytes()).hexdigest()
            == item["sha256"]
        )
    profile = ProcessorProfile.load(PROFILE)
    raw = ProcessorProfile.from_file(DIRECTORY / (PROFILE + ".json"))
    assert raw.policy_id is None
    assert raw.data["measured"] == profile.data["measured"]
    assert profile.policy_id == "gnu-15.1.0-linux-gnu-v1"
    assert profile.to_dict()["provenance"]["runtime_dependencies"] == dependencies(
        manifest
    )
    assert (
        profile.data["provenance"]["capture_manifest_sha256"]
        == hashlib.sha256((DIRECTORY / "manifest.json").read_bytes()).hexdigest()
    )
    assert profile.declaration_kinds("complex") == (4, 8)


@pytest.mark.parametrize(
    "change",
    ["libc", "frontend", "manifest", "missing-dependencies", "environment", "model"],
)
def test_linux_binding_rejects_changed_semantic_or_build_identity(change):
    data = ProcessorProfile.load(PROFILE).to_dict()
    if change == "libc":
        data["provenance"]["runtime_dependencies"]["libc.so.6"] = "0" * 64
    elif change == "frontend":
        data["provenance"]["runtime_dependencies"]["f951"] = "0" * 64
    elif change == "manifest":
        data["provenance"]["capture_manifest_sha256"] = "0" * 64
    elif change == "missing-dependencies":
        del data["provenance"]["runtime_dependencies"]
    elif change == "environment":
        data["compiler"]["environment"]["LC_NUMERIC"] = "C"
    else:
        data["measured"]["connection_modes"]["pad"] = "NO"
    profile = ProcessorProfile.from_dict(data)
    assert profile.policy_id is None and not profile.supported_operations
    with pytest.raises(UnsupportedFeatureError):
        convert_text("1", Real(), profile=profile)


def test_linux_policy_loads_and_reads_without_subprocesses(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("runtime attempted to invoke a compiler")

    monkeypatch.setattr(subprocess, "run", forbidden)
    monkeypatch.setattr(subprocess, "Popen", forbidden)
    monkeypatch.setenv("PATH", "")
    profile = ProcessorProfile.load(PROFILE)
    data = profile.to_dict()
    data["id"] = "relocated-linux-copy"
    data["compiler"]["executable"] = "/another/gfortran"
    data["compiler"]["runtime"]["path"] = "/another/libgfortran.so.5"
    renamed = ProcessorProfile.from_dict(data)
    assert renamed.policy_id == profile.policy_id
    result = convert_text(
        "0.1", Real(), profile=renamed, context=ConversionContext(rounding="DOWN")
    )
    assert result.real.bits == "3DCCCCCC" and result.real.deviation is None
    assert (
        convert_text(
            "0.1", Real(), context=ConversionContext(rounding="DOWN")
        ).real.bits
        == "3DCCCCCD"
    )


def test_native_gate_checks_all_components_and_does_not_need_a_compiler():
    result = verify(DIRECTORY)
    assert result["status"] == "passed" and len(result["components"]) == 9


def test_every_native_difference_has_a_reviewed_classification():
    manifest = json.loads((DIRECTORY / "manifest.json").read_text())
    review = json.loads((DIRECTORY / "review.json").read_text())
    assert review["status"] == "reviewed" and review["unexplained_differences"] == 0
    assert review["classification_counts"] == {
        "directed-rounding": 57,
        "subnormal-rounding": 348,
        "formatted-output-newline": 860,
    }
    assert sum(review["classification_counts"].values()) == 1265
    for name, component in manifest["components"].items():
        changes = json.loads((DIRECTORY / component["differences"]).read_text())[
            "differences"
        ]
        classified = review["components"][name]["classified_differences"]
        assert len(classified) == len(changes) == component["change_count"]
        assert [(row["index"], row["path"]) for row in classified] == list(
            enumerate(row["path"] for row in changes)
        )


def test_complex_supplement_is_derived_from_linux_measurements():
    from fortranread.profiles import _complex_supplement, _thaw
    from tools.probe_complex import measurement_supplement

    evidence_path = DIRECTORY / "complex.json"
    evidence = json.loads(evidence_path.read_text())
    evidence["policy_id"] = "gnu-15.1.0-linux-gnu-v1"
    derived = measurement_supplement(
        evidence, hashlib.sha256(evidence_path.read_bytes()).hexdigest()
    )
    derived["provenance"][
        "evidence_path"
    ] = "tests/fixtures/reference/gnu-linux-15.1.0/complex.json"
    assert _thaw(_complex_supplement(evidence["policy_id"])) == derived


@pytest.mark.parametrize(
    "change", ["incomplete", "runtime", "libc", "source", "observation"]
)
def test_native_gate_rejects_incomplete_drifted_or_changed_captures(tmp_path, change):
    # Mutate captured data and metadata independently, preserving a valid hash
    # where needed so the gate must also check identity and actual observations.
    for path in DIRECTORY.glob("*.json"):
        (tmp_path / path.name).write_bytes(path.read_bytes())
    manifest_path = tmp_path / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    if change == "incomplete":
        manifest["status"] = "failed"
    elif change == "runtime":
        manifest["reference"]["compiler"]["runtime"]["sha256"] = "0" * 64
    elif change == "libc":
        key = next(
            key for key in manifest["linkage"]["libraries"] if key.endswith("libc.so.6")
        )
        manifest["linkage"]["libraries"][key] = "0" * 64
    elif change == "source":
        key = next(key for key in manifest["inputs"] if key.endswith("conversion.f90"))
        manifest["inputs"][key] = "0" * 64
    else:
        path = tmp_path / "conversion.json"
        evidence = json.loads(path.read_text())
        key = next(iter(evidence["observations"]))
        evidence["observations"][key] = "CHANGED"
        path.write_text(json.dumps(evidence))
        manifest["components"]["conversion"]["sha256"] = hashlib.sha256(
            path.read_bytes()
        ).hexdigest()
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(ReferenceError):
        verify(tmp_path)
