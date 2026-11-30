import ast
import hashlib
import json
from collections import Counter
from pathlib import Path

import pytest

from tests.reference.phase1_cases import (
    CATALOGUE,
    FIXTURE,
    ROOT,
    native_program,
    operation,
    python_observation,
    witness_rows,
)
from tools.probe_conversion import catalogue_hash

CATALOGUE_DATA = json.loads(CATALOGUE.read_text(encoding="utf-8"))
FROZEN = json.loads(FIXTURE.read_text(encoding="utf-8"))


def test_mapping_accounts_for_every_inventory_location_and_feature():
    inventory_path = ROOT / "docs/audit/phase1-read-inventory.json"
    inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    sites = {
        site["id"]: source
        for source in inventory["sources"]
        for site in source["read_sites"]
    }
    rows = CATALOGUE_DATA["operations"]
    assert len(rows) == len(sites) == 430
    assert CATALOGUE_DATA["status"] == "reader-validated"
    assert {row["id"] for row in rows} == set(sites)
    assert (
        CATALOGUE_DATA["inventory_sha256"]
        == hashlib.sha256(inventory_path.read_bytes()).hexdigest()
    )
    features = Counter(feature for row in rows for feature in row["features"])
    assert dict(features) == CATALOGUE_DATA["feature_counts"]
    classifications = Counter(row["classification"] for row in rows)
    assert classifications == {
        "supported-typed-operation": 426,
        "gnu-A-real-storage-extension": 4,
    }
    for row in rows:
        assert row["source_sha256"] == sites[row["id"]]["source_sha256"]
        assert row["requirements_status"] == "compiler-resolved"
        assert row["api_mapping_status"] == "implemented"
        assert row["regression_status"] == "verified"
        assert row["api_operation"] == operation(row)
        assert row["regression"]["case_id"] == row["id"]
        assert row["id"] in FROZEN["observations"]
        assert row["connection_resolution"]["status"] == "resolved"
        if "dependent-input-list" in row["features"]:
            assert row["regression"]["dependent_cases"] == [
                row["id"] + suffix for suffix in ("::zero", "::one")
            ]
            assert all(
                name in FROZEN["observations"]
                for name in row["regression"]["dependent_cases"]
            )


def test_witness_provenance_and_generated_program_are_reproducible():
    rows = CATALOGUE_DATA["operations"]
    specs = [{"id": row["id"], "operation": operation(row)} for row in rows]
    assert FROZEN["operations_sha256"] == catalogue_hash(specs)
    assert (
        CATALOGUE_DATA["runtime_mapping"]["witness_operations_sha256"]
        == FROZEN["operations_sha256"]
    )
    witnesses = witness_rows(rows)
    assert len(witnesses) == 448
    assert FROZEN["cases"] == [
        dict(
            id=row["id"],
            operation=operation(row),
            initial_integer_state=row.get("witness_initial", {}),
        )
        for row in witnesses
    ]
    assert (
        FROZEN["program_sha256"]
        == hashlib.sha256(native_program(witnesses).encode()).hexdigest()
    )
    assert FROZEN["compiler"]["sha256"] == CATALOGUE_DATA["compiler"]["sha256"]
    for data in FROZEN["fixtures"].values():
        assert data["sha256"] == hashlib.sha256(bytes.fromhex(data["hex"])).hexdigest()
    assert all(
        row["condition"] == "OK" and row["next_condition"] == "OK"
        for row in FROZEN["observations"].values()
    )


@pytest.mark.parametrize("case", FROZEN["cases"], ids=lambda case: case["id"])
def test_source_operation_matches_native_witness(case):
    data = bytes.fromhex(FROZEN["fixtures"][case["id"]]["hex"])
    expected = {
        key: value
        for key, value in FROZEN["observations"][case["id"]].items()
        if key != "iostat"
    }
    assert python_observation(case["operation"], data) == expected


def test_capability_matrix_links_real_generic_tests_and_reviewed_evidence():
    features = json.loads(
        (ROOT / "docs/coverage/phase1-features.json").read_text(encoding="utf-8")
    )["capabilities"]
    assert len({row["id"] for row in features}) == len(features)
    required = set(CATALOGUE_DATA["feature_counts"])
    assert required <= {
        feature for row in features for feature in row["inventory_features"]
    }
    for row in features:
        assert row["tests"] and row["evidence"]
        for link in row["tests"]:
            filename, name = link.split("::")
            source = ast.parse((ROOT / filename).read_text(encoding="utf-8"))
            assert any(
                isinstance(node, ast.FunctionDef) and node.name == name
                for node in source.body
            ), link
        for name in row["evidence"]:
            assert (ROOT / name).is_file(), name
