import json
import subprocess
from dataclasses import FrozenInstanceError

import pytest

import fortranread as fr


def test_measured_and_contract_capabilities_are_separate(profile):
    assert profile.available_kinds("real") == (4, 8, 10, 16)
    assert profile.declaration_kinds("real") == (4, 8)
    assert profile.declaration_kinds("integer") == (1, 2, 4, 8, 16)
    assert profile.declaration_kinds("logical") == (1, 2, 4, 8, 16)
    assert profile.declaration_kinds("character") == (1,)
    assert profile.supported_operations == frozenset(
        {"list-directed", "explicit-formatted", "sequential-unformatted"}
    )
    assert profile.data["implementation"]["state"] == "unimplemented"
    assert hasattr(fr, "FortranReader")


def test_loader_never_probes_compiler(monkeypatch, tmp_path, profile):
    def forbidden(*args, **kwargs):
        pytest.fail("profile loading attempted to run a subprocess")

    monkeypatch.setattr(subprocess, "run", forbidden)
    monkeypatch.setattr(subprocess, "Popen", forbidden)
    monkeypatch.setenv("PATH", "")
    path = tmp_path / "profile.json"
    path.write_text(json.dumps(profile.to_dict()), encoding="utf-8")
    assert fr.ProcessorProfile.load().id == profile.id
    assert fr.ProcessorProfile.from_file(path).id == profile.id


def test_profile_is_deeply_immutable_and_detached(profile):
    source = profile.to_dict()
    other = fr.ProcessorProfile.from_dict(source)
    source["measured"]["models"]["integer"]["4"]["maximum"] = "1"
    assert other.model("integer", 4)["maximum"] == "2147483647"
    with pytest.raises(TypeError):
        other.model("integer", 4)["maximum"] = "1"
    with pytest.raises(FrozenInstanceError):
        other.data = {}
    assert isinstance(other.catalogue["integer_kinds"], tuple)


@pytest.mark.parametrize(
    "key,value",
    [
        ("schema_version", True),
        ("schema_version", 2),
        ("id", "../escape"),
        ("measured", []),
        ("adapter_policy", None),
    ],
)
def test_malformed_top_level(profile, key, value):
    data = profile.to_dict()
    data[key] = value
    with pytest.raises(ValueError):
        fr.ProcessorProfile(data)


@pytest.mark.parametrize(
    "path,value",
    [
        (("catalogue", "real_kinds"), [4, 4, 8, 10, 16]),
        (("catalogue", "default_integer"), True),
        (("catalogue", "double_precision"), 77),
        (("models", "integer", "4", "minimum"), "zero"),
        (("models", "integer", "4", "maximum"), "2147483648"),
        (("models", "real", "8", "digits"), 65),
        (("models", "real", "8", "radix"), 1),
        (("models", "real", "8", "one_bits"), "0"),
        (("models", "logical", "4", "true_hex"), "00000000"),
        (("models", "character", "1", "unit_bits"), 7),
        (("connection_modes", "decimal"), "UNKNOWN"),
        (("characters", "unit_bits"), 32),
        (("binary_sequential", "record_marker_bytes"), 3),
    ],
)
def test_malformed_model(profile, path, value):
    data = profile.to_dict()
    node = data["measured"]
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value
    with pytest.raises(ValueError):
        fr.ProcessorProfile(data)


def test_missing_and_unavailable_profile_data(profile):
    data = profile.to_dict()
    del data["measured"]["models"]["real"]["8"]
    with pytest.raises(ValueError, match="match catalogue"):
        fr.ProcessorProfile(data)
    with pytest.raises(ValueError, match="unknown type family"):
        profile.available_kinds("derived")
    with pytest.raises(fr.UnsupportedFeatureError):
        profile.model("integer", True)
    with pytest.raises(ValueError):
        fr.ProcessorProfile.load("../somewhere")
    with pytest.raises(fr.UnsupportedFeatureError):
        fr.ProcessorProfile.load("missing-profile")


def test_kind_numbers_are_identifiers_not_byte_counts(profile):
    data = profile.to_dict()
    data["id"] = "synthetic-kind-remapping"
    cat = data["measured"]["catalogue"]
    cat["real_kinds"] = [4, 77, 10, 16]
    cat["default_real"] = 77
    cat["double_precision"] = 77
    models = data["measured"]["models"]["real"]
    models["77"] = models.pop("8")
    remapped = fr.ProcessorProfile(data)
    resolved = fr.Real().resolve(remapped)
    assert resolved.kind == 77
    assert resolved.storage_bits == 64
    assert resolved.validate_initial(0.1) == 0.1
    assert fr.DoublePrecision().resolve(remapped).kind == 77
    assert remapped.supported_operations == frozenset()


def test_unknown_character_mapping_is_not_advertised(profile):
    data = profile.to_dict()
    data["adapter_policy"]["lossless_codec"] = "utf-8"
    unknown = fr.ProcessorProfile(data)
    assert unknown.declaration_kinds("character") == ()
    with pytest.raises(fr.UnsupportedFeatureError):
        fr.Character(4).resolve(unknown)


def test_models_without_verified_real_layouts_remain_available_only(profile):
    data = profile.to_dict()
    del data["measured"]["models"]["real"]["8"]["one_bits"]
    unknown = fr.ProcessorProfile(data)
    assert 8 in unknown.available_kinds("real")
    assert 8 not in unknown.declaration_kinds("real")


@pytest.mark.parametrize("value", [object(), float("nan"), {1: "invalid"}])
def test_profile_metadata_must_be_json_data(profile, value):
    data = profile.to_dict()
    data["extra"] = value
    with pytest.raises(ValueError):
        fr.ProcessorProfile(data)


@pytest.mark.parametrize(
    "path,value",
    [
        (("compiler", "sha256"), "not-a-hash"),
        (("compiler", "environment"), {"LANG": 7}),
        (("provenance", "observations_sha256"), None),
        (("provenance", "flags"), "-O3"),
        (("implementation", "supported_operations"), ["read"]),
        (("implementation", "supported_kinds"), {"real": [8]}),
    ],
)
def test_invalid_evidence_metadata_is_rejected(profile, path, value):
    data = profile.to_dict()
    node = data
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value
    with pytest.raises(ValueError):
        fr.ProcessorProfile(data)
