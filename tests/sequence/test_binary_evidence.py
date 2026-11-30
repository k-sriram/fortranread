import hashlib
import json

import pytest

from fortranread import ProcessorProfile
from tests.reference.binary_cases import (
    FILES,
    FIXTURE,
    PROGRAM,
    VARIANTS,
    cases,
    python_observation,
)
from tests.reference.runner import DEFAULT_FLAGS, sha256
from tools.probe_conversion import catalogue_hash

FROZEN = json.loads(FIXTURE.read_text(encoding="utf-8"))
CASES = {case["id"]: case for case in FROZEN["cases"]}
SEQUENCES = [
    (variant, CASES[name])
    for variant, observations in FROZEN["observations"].items()
    for name in observations
]
FORWARD = []
for variant, case in SEQUENCES:
    if "raw_hex" in case:
        continue
    steps = []
    for step in case["steps"]:
        if step["operation"] in ("rewind", "backspace"):
            break
        steps.append(step)
    if steps:
        FORWARD.append((variant, dict(case, steps=steps)))


def data_for(variant, case):
    return bytes.fromhex(
        case["raw_hex"]
        if "raw_hex" in case
        else FROZEN["fixtures"][variant][case["file"]]["hex"]
    )


def expected_for(variant, case):
    labels = {step["label"] for step in case["steps"]}
    return {
        key: value
        for key, value in FROZEN["observations"][variant][case["id"]].items()
        if not key.endswith((".iostat", ".message")) and key.split(".")[0] in labels
    }


def test_binary_provenance_kinds_variants_and_original_m1_bytes():
    profile = ProcessorProfile.load()
    assert FROZEN["profile_id"] == profile.id
    assert FROZEN["compiler"]["sha256"] == profile.data["compiler"]["sha256"]
    assert FROZEN["flags"] == list(DEFAULT_FLAGS)
    assert FROZEN["program_sha256"] == sha256(PROGRAM)
    assert FROZEN["cases"] == cases()
    assert FROZEN["catalogue_sha256"] == catalogue_hash(cases())
    assert set(FROZEN["variants"]) == set(VARIANTS)
    for variant, flags in VARIANTS.items():
        assert FROZEN["variants"][variant] == dict(
            flags=list(flags), byte_order="little", record_marker_bytes=4
        )
        assert set(FROZEN["fixtures"][variant]) == set(FILES)
        for fixture in FROZEN["fixtures"][variant].values():
            raw = bytes.fromhex(fixture["hex"])
            assert (
                len(raw) == fixture["bytes"]
                and hashlib.sha256(raw).hexdigest() == fixture["sha256"]
            )
    baseline = profile.data["measured"]["binary_sequential"]
    assert FROZEN["fixtures"]["default"]["sequence"]["hex"] == baseline["default_hex"]
    assert FROZEN["fixtures"]["chain8"]["sequence"]["hex"] == baseline["chained_hex"]


@pytest.mark.parametrize(
    "variant,case",
    SEQUENCES,
    ids=[f'{variant}-{case["id"]}' for variant, case in SEQUENCES],
)
def test_binary_statements_and_positioning_match_named_compiler(variant, case):
    assert python_observation(case, data_for(variant, case)) == expected_for(
        variant, case
    )


@pytest.mark.parametrize(
    "variant,case",
    FORWARD,
    ids=[f'{variant}-{case["id"]}' for variant, case in FORWARD],
)
def test_valid_forward_only_short_chunk_reads_match_file_values(variant, case):
    assert python_observation(
        case, data_for(variant, case), forward=True
    ) == expected_for(variant, case)
