import json

import pytest

from tests.reference.extended_formats_cases import (
    FIXTURE,
    PROGRAM,
    cases,
    python_observation,
)
from tests.reference.runner import DEFAULT_FLAGS, sha256
from tools.probe_conversion import catalogue_hash

FROZEN = json.loads(FIXTURE.read_text(encoding="utf-8"))
SEQUENCES = [
    (case, transport)
    for case in FROZEN["cases"]
    for transport in (
        ["binary", "text", "forward"] if case["source"] == "external" else ["binary"]
    )
]


def test_extended_format_evidence_has_complete_reproducible_provenance():
    assert FROZEN["cases"] == cases()
    assert FROZEN["catalogue_sha256"] == catalogue_hash(cases())
    assert FROZEN["program_sha256"] == sha256(PROGRAM)
    assert FROZEN["flags"] == list(DEFAULT_FLAGS)
    assert set(FROZEN["observations"]) == {case["id"] for case in cases()}
    assert len(FROZEN["cases"]) == len({case["id"] for case in cases()})


@pytest.mark.parametrize(
    "case,transport",
    SEQUENCES,
    ids=[f'{case["id"]}-{transport}' for case, transport in SEQUENCES],
)
def test_new_format_families_and_next_read_match_the_named_compiler(case, transport):
    expected = {
        key: value
        for key, value in FROZEN["observations"][case["id"]].items()
        if key not in ("first_iostat", "first_message", "next_iostat", "next_message")
    }
    if transport == "forward" and case["post"] in ("rewind", "backspace"):
        expected = {
            key: value for key, value in expected.items() if not key.startswith("next_")
        }
    assert (
        python_observation(case, transport, reusable=transport != "binary") == expected
    )
