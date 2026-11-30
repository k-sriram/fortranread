import copy
import io
import json
from pathlib import Path

import pytest

from tests.reference.fixtures import (
    FIXTURES,
    PROGRAMS,
    compare_case,
    initializer_text,
    load_json,
    load_manifest,
    validate_schema,
)
from tests.reference.runner import ReferenceError, sha256

ROOT = Path(__file__).resolve().parents[2]
PROFILE = ROOT / "src/fortranread/data/profiles/gfortran-15.1.0-x86_64-w64-mingw32.json"
MANIFEST = load_manifest()


@pytest.mark.parametrize("case", MANIFEST["cases"], ids=lambda case: case["id"])
def test_frozen_case_matches_declared_expectation(case):
    frozen = load_json(FIXTURES / "observations.json")
    actual = {item["id"]: item for item in frozen["cases"]}[case["id"]]
    compare_case(case, actual["observations"])
    assert actual["program_sha256"] == sha256(PROGRAMS / case["program"])
    for binary in actual["generated_files"].values():
        import hashlib

        assert (
            hashlib.sha256(bytes.fromhex(binary["hex"])).hexdigest() == binary["sha256"]
        )


def test_profile_schema_and_provenance_are_consistent():
    profile = load_json(PROFILE)
    validate_schema(profile, FIXTURES / "profile-schema.json")
    observations = load_json(FIXTURES / "observations.json")
    validate_schema(observations, FIXTURES / "observations-schema.json")
    assert (
        sha256(FIXTURES / "observations.json")
        == profile["provenance"]["observations_sha256"]
    )
    assert observations["case_manifest_sha256"] == sha256(FIXTURES / "cases.json")
    assert profile["implementation"]["state"] == "unimplemented"
    assert profile["implementation"]["supported_operations"] == []
    measured = profile["measured"]
    for name in ("integer", "real", "logical", "character"):
        available = measured["catalogue"][name + "_kinds"]
        assert set(map(int, measured["models"][name])) == set(available)
        assert profile["implementation"]["supported_kinds"][name] == []
    # This measured kind is concrete evidence that kind numbers are not byte counts.
    assert measured["models"]["real"]["10"]["storage_bits"] == 128


def test_schemas_reject_incomplete_or_falsely_implemented_data():
    broken = copy.deepcopy(load_json(PROFILE))
    broken["implementation"]["supported_operations"] = ["read"]
    with pytest.raises(ReferenceError):
        validate_schema(broken, FIXTURES / "profile-schema.json")
    broken = copy.deepcopy(MANIFEST)
    del broken["cases"][0]["operations"][0]["expected_condition"]
    with pytest.raises(ReferenceError):
        validate_schema(broken, FIXTURES / "case-schema.json")


def test_eof_and_error_observations_do_not_evaluate_destinations():
    frozen = {
        item["id"]: item for item in load_json(FIXTURES / "observations.json")["cases"]
    }
    for identifier in ("empty-file", "conversion-error"):
        observations = frozen[identifier]["observations"]
        assert set(observations) == {"condition", "condition_iostat"}
        case = next(item for item in MANIFEST["cases"] if item["id"] == identifier)
        assert case["operations"][0]["definition_after"] == "undefined"
        assert "12.11" in case["operations"][0]["definition_basis"]


def test_initializers_follow_declarations_and_keep_arrays_in_order():
    case = next(item for item in MANIFEST["cases"] if item["id"] == "binary-records")
    case = copy.deepcopy(case)
    case["initial"] = dict(reversed(list(case["initial"].items())))
    assert initializer_text(case) == "1 2 3 -7\n"


def test_real_initial_state_does_not_silently_use_json_float():
    broken = copy.deepcopy(MANIFEST)
    broken["cases"][0]["initial"]["x4"] = {"state": "defined", "value": 0.1}
    with pytest.raises(ReferenceError):
        validate_schema(broken, FIXTURES / "case-schema.json")


def test_default_character_policy_preserves_bytes_and_records():
    measured = load_json(PROFILE)["measured"]
    assert measured["characters"]["unit_bits"] == 8
    assert measured["characters"]["all_internal_codes_preserved"]
    assert measured["characters"]["all_external_data_codes_preserved"]
    raw = bytes(range(256))
    assert raw.decode("latin-1").encode("latin-1") == raw
    utf8 = bytes.fromhex("41c3a980ff5a")
    assert len(utf8.decode("latin-1")) == len(utf8)
    assert len(b"A\xc3\xa9Z".decode("utf-8")) != len(b"A\xc3\xa9Z")
    with pytest.raises(UnicodeEncodeError):
        "\U0001f600".encode("latin-1")
    wrapper = io.TextIOWrapper(io.BytesIO(b"A\rB\n"), encoding="latin-1", newline="")
    assert wrapper.read() == "A\rB\n"
    records = measured["external_records"]
    for name in ("lf", "crlf", "cr", "incomplete_final_record"):
        assert records[name]["records"] == "3"
    assert records["embedded_cr"]["records"] == "2"


def test_inventory_mapping_resolves_every_destination():
    inventory = load_json(ROOT / "docs/audit/phase1-read-inventory.json")
    catalogue = load_json(ROOT / "docs/coverage/phase1-operations.json")
    expected = {
        site["id"] for source in inventory["sources"] for site in source["read_sites"]
    }
    assert (
        len(catalogue["operations"])
        == catalogue["statement_count"]
        == len(expected)
        == 430
    )
    assert {row["id"] for row in catalogue["operations"]} == expected
    assert catalogue["inventory_sha256"] == sha256(
        ROOT / "docs/audit/phase1-read-inventory.json"
    )
    assert catalogue["required_kinds"] == {
        "character": [1],
        "integer": [4],
        "logical": [1, 4],
        "real": [8],
    }
    measured = load_json(PROFILE)["measured"]["models"]
    for row in catalogue["operations"]:
        assert row["requirements_status"] == "compiler-resolved"
        for item in row["destinations"]:
            assert str(item["kind"]) in measured[item["type"]]
            if item["type"] == "character":
                assert isinstance(item["length"], int)
    assert "dependent-input-list" in catalogue["feature_counts"]
