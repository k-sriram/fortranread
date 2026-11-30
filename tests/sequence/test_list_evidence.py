import json

import pytest

from tests.reference.list_cases import FIXTURE, PROGRAM, cases, python_observation
from tests.reference.runner import sha256
from tools.probe_conversion import catalogue_hash

FROZEN = json.loads(FIXTURE.read_text(encoding="utf-8"))


def test_list_evidence_is_complete_and_tied_to_reviewed_program():
    from fortranread import ProcessorProfile

    profile = ProcessorProfile.load()
    assert FROZEN["profile_id"] == profile.id
    assert FROZEN["compiler"]["sha256"] == profile.data["compiler"]["sha256"]
    actual, expected = (
        FROZEN["compiler"]["runtime"],
        profile.data["compiler"]["runtime"],
    )
    assert (actual["sha256"] if actual else None) == (
        expected["sha256"] if expected else None
    )
    assert FROZEN["cases"] == cases()
    assert FROZEN["catalogue_sha256"] == catalogue_hash(cases())
    assert FROZEN["program_sha256"] == sha256(PROGRAM)
    assert set(FROZEN["observations"]) == {c["id"] for c in cases()}


@pytest.mark.parametrize("transport", ["binary", "text"])
@pytest.mark.parametrize("case", FROZEN["cases"], ids=lambda c: c["id"])
def test_complete_statements_match_frozen_processor_sequences(case, transport):
    expected = FROZEN["observations"][case["id"]]
    observed = python_observation(case, transport)
    # An unentered dynamic group has no scalar destinations in the Python
    # result. The oracle's initialized backing arrays are not its inferred size.
    if case["operation"] in ("dependent", "nested"):
        assert observed == {key: expected[key] for key in observed}
        assert "first_condition" in observed
        assert ("next_condition" in observed) == ("next_condition" in expected)
    else:
        assert observed == expected


def test_m4_deferred_list_lexing_observations_are_now_executed():
    from fortranread import Character, FortranReader, IOCondition

    conversion = json.loads(
        (FIXTURE.parent / "conversion.json").read_text(encoding="utf-8")
    )
    items = [c for c in conversion["cases"] if c.get("scope") == "list-lexing"]
    assert len(items) == 3
    for item in items:
        result = FortranReader.internal(item["oracle_text"]).read_result(
            Character(item["length"])
        )
        assert result.condition is IOCondition.OK
        assert (
            "OK:" + result.values[0].encode("latin-1").hex().upper() == item["expected"]
        )
