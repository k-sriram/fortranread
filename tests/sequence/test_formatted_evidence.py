import json

import pytest

from fortranread import (
    Character,
    FortranReader,
    Integer,
    IOCondition,
    ProcessorProfile,
    Real,
)
from tests.reference.formatted_cases import FIXTURE, PROGRAM, cases, python_observation
from tests.reference.runner import DEFAULT_FLAGS, sha256
from tools.probe_conversion import catalogue_hash

FROZEN = json.loads(FIXTURE.read_text(encoding="utf-8"))
M4 = json.loads((FIXTURE.parent / "conversion.json").read_text(encoding="utf-8"))
FIELDS = [c for c in M4["cases"] if c["edit"] != "LIST"]


def test_format_evidence_covers_the_catalogue_and_exact_compiler_build():
    profile = ProcessorProfile.load()
    assert FROZEN["profile_id"] == profile.id
    assert FROZEN["compiler"]["sha256"] == profile.data["compiler"]["sha256"]
    assert FROZEN["flags"] == list(DEFAULT_FLAGS)
    assert FROZEN["program_sha256"] == sha256(PROGRAM)
    assert FROZEN["cases"] == cases()
    assert FROZEN["catalogue_sha256"] == catalogue_hash(cases())
    assert set(FROZEN["observations"]) == {c["id"] for c in cases()}
    # Raw processor codes are evidence, never the source of API enum values.
    assert any(
        o["first_iostat"] == "-2" and o["first_condition"] == "ERROR"
        for o in FROZEN["observations"].values()
    )


@pytest.mark.parametrize("transport,reusable", [("binary", False), ("text", True)])
@pytest.mark.parametrize("case", FROZEN["cases"], ids=lambda c: c["id"])
def test_explicit_statements_and_following_read_match_compiler(
    case, transport, reusable
):
    expected = {
        k: v
        for k, v in FROZEN["observations"][case["id"]].items()
        if k not in ("first_iostat", "first_message")
    }
    assert python_observation(case, transport=transport, reusable=reusable) == expected


@pytest.mark.parametrize("case", FIELDS, ids=lambda c: c["id"])
def test_m4_complete_fields_and_deferred_record_padding_now_execute(case):
    family = case["family"]
    descriptor = (
        Integer(case["kind"])
        if family == "integer"
        else (
            Real(case["kind"])
            if family == "real"
            else Character(case["length"], case["kind"])
        )
    )
    width = case["width"]
    if width is None:
        width = "" if case["edit"] == "A" else len(case["text"])
    digits = f'.{case["digits"]}' if case["edit"] in ("F", "E") else ""
    format = f'({case["edit"]}{width}{digits})'
    result = FortranReader.internal(case["text"]).read_result(
        descriptor,
        format=format,
        decimal=case["decimal"],
        blank=case["blank"],
        pad=case["pad"],
        rounding=case["rounding"],
    )
    if result.condition is IOCondition.OK:
        value = result.destinations[0]
        encoded = (
            value.real.bits
            if family == "real"
            else (
                str(value.value)
                if family == "integer"
                else value.value.encode("latin-1").hex().upper()
            )
        )
        observed = "OK:" + encoded
    else:
        observed = result.condition.value
    assert observed == M4["observations"][case["id"]]
