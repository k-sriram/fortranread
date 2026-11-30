import json
import struct
from io import BytesIO

import pytest

from fortranread import (
    UNDEFINED,
    Character,
    Field,
    FortranReader,
    Integer,
    IOCondition,
    ReaderLifecycle,
    ReaderStateError,
    ReadPlan,
    ReadPlanError,
    Real,
    RealNaN,
    Repeat,
)
from tests.reference.integration_cases import (
    binary_records,
    integration_observation,
    legacy_cases,
    legacy_observation,
)
from tests.reference.phase1_cases import FIXTURE

FROZEN = json.loads(FIXTURE.read_text(encoding="utf-8"))


def test_mixed_engines_and_legal_recovery_match_native_sequences():
    assert integration_observation() == {
        key: value
        for key, value in FROZEN["integration"].items()
        if not key.startswith("connection.")
    }


@pytest.mark.parametrize("case", legacy_cases(), ids=lambda case: case["id"])
def test_legacy_a_real_storage_matches_native_bits(case):
    expected = FROZEN["legacy_observations"][case["id"]]
    assert legacy_observation(case) == {
        key: value
        for key, value in expected.items()
        if key not in ("first_iostat", "next_iostat", "first_message", "next_message")
    }


def test_native_implicit_binary_connection_is_classified():
    native = FROZEN["integration"]
    assert {
        key: value for key, value in native.items() if key.startswith("connection.")
    } == {
        "connection.implicit": "OK",
        "connection.value": "6",
        "connection.form": "UNFORMATTED",
        "connection.form_mismatch": "ERROR",
    }
    with FortranReader.from_stream(
        BytesIO(binary_records(struct.pack("<iii", 5, 6, 7))), form="unformatted"
    ) as reader:
        assert reader.read(Integer(), Integer(), format=None) == (5, 6)


@pytest.mark.parametrize("style", ["list", "explicit", "binary"])
def test_dependency_abort_has_shared_recovery_across_engines(style):
    data = binary_records(struct.pack("<ii", 2, 10)) if style == "binary" else b"2 10\n"
    reader = FortranReader.from_stream(
        BytesIO(data), form="unformatted" if style == "binary" else "formatted"
    )
    format = {"list": "*", "explicit": "(I1,X,I2)", "binary": None}[style]
    plan = ReadPlan(
        Field("n", Integer()),
        Repeat("values", Integer(), lambda c: c["n"], initial=(0,)),
    )
    with pytest.raises(ReadPlanError) as caught:
        reader.execute(plan, format=format)
    assert caught.value.progress.destinations[0].value == 2
    assert reader.state.lifecycle is ReaderLifecycle.RECOVERY_REQUIRED
    with pytest.raises(ReaderStateError):
        reader.read(Integer(), format=format)
    reader.rewind()
    assert reader.read(Integer(), format=format) == (2,)
    reader.close()


def test_legacy_real_storage_metadata_and_error_invalidation():
    payload = bytes.fromhex("0100807F").decode("latin-1")
    with FortranReader.internal(payload + "x") as reader:
        result = reader.read_result(Real(), format="(A4)")
        assert result.values == (RealNaN("7F800001"),)
        assert result.destinations[0].real.rounding is None
        result = reader.read_result(Real(), Integer(), format="(A4,I1)")
        assert result.condition is IOCondition.ERROR
        assert result.values == (UNDEFINED, UNDEFINED)
        assert all(item.real is None for item in result.destinations)
        assert reader.read_result(Real(), format="(A4)").values == (
            RealNaN("7F800001"),
        )
