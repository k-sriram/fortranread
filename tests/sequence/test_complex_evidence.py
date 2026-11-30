import json
from hashlib import sha256
from pathlib import Path

import pytest

from fortranread import ProcessorProfile
from fortranread.profiles import _complex_supplement, _thaw
from tests.reference.complex_cases import (
    FIXTURE,
    PROGRAM,
    cases,
    expected_observation,
    python_observation,
)
from tests.reference.runner import DEFAULT_FLAGS
from tests.reference.runner import sha256 as filehash
from tools.probe_complex import measurement_supplement
from tools.probe_conversion import catalogue_hash

FROZEN = json.loads(FIXTURE.read_text(encoding="utf-8"))
SEQUENCES = [
    (case, transport)
    for case in FROZEN["cases"]
    for transport in (
        ["binary"]
        if case["source"] != "external"
        else (
            ["binary", "text", "forward"]
            if case["engine"] != "binary"
            else ["binary", "forward"] if case["mutation"] == "normal" else ["binary"]
        )
    )
]


def test_complex_reference_and_packaged_measurements_have_complete_provenance():
    assert FROZEN["cases"] == cases()
    assert FROZEN["catalogue_sha256"] == catalogue_hash(cases())
    assert FROZEN["program_sha256"] == filehash(PROGRAM)
    assert FROZEN["flags"] == list(DEFAULT_FLAGS)
    assert set(FROZEN["observations"]) == {case["id"] for case in cases()}
    supplement = _thaw(_complex_supplement())
    assert supplement == measurement_supplement(FROZEN, filehash(FIXTURE))
    assert supplement["policy_id"] == ProcessorProfile.load().policy_id
    for item in FROZEN["files"].values():
        assert sha256(bytes.fromhex(item["hex"])).hexdigest() == item["sha256"]
    for case in FROZEN["cases"]:
        observed = FROZEN["observations"][case["id"]]
        if case["source"] == "array":
            assert (
                observed["array_preparation_sha256"]
                == sha256(case["data"].encode("latin-1")).hexdigest()
            )
        if observed.get("first_condition") != "OK":
            assert not any(key.startswith("value_") for key in observed)
    assert len(SEQUENCES) == 2888


@pytest.mark.parametrize(
    "case,transport",
    SEQUENCES,
    ids=[f'{case["id"]}-{transport}' for case, transport in SEQUENCES],
)
def test_complex_values_conditions_and_next_read_match_reviewed_native_sequences(
    case, transport
):
    observed = FROZEN["observations"][case["id"]]
    actual = python_observation(
        case, FROZEN["files"], transport, reusable=transport != "binary"
    )
    if "native_timeout_seconds" in observed:
        assert case["engine"] == "binary" and case["mutation"] != "normal"
        assert actual["first_condition"] in ("ERROR", "EOF")
        return
    expected = expected_observation(case, observed)
    if transport == "forward" and case["post"] in ("rewind", "backspace"):
        expected = {
            key: value for key, value in expected.items() if not key.startswith("next_")
        }
    assert actual == expected
