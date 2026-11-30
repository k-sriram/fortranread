import copy
import pickle
import struct
from dataclasses import FrozenInstanceError

import pytest

from fortranread import (
    UNDEFINED,
    BinaryConverter,
    Character,
    ConversionContext,
    DestinationResult,
    Field,
    FortranReader,
    Integer,
    IOCondition,
    Logical,
    ProcessorProfile,
    ReadPlan,
    Real,
    RealClass,
    RealInfo,
    RealNaN,
    Repeat,
    RoundingMode,
    UnsupportedFeatureError,
)


@pytest.mark.parametrize("kind,size", [(1, 1), (2, 2), (4, 4), (8, 8), (16, 16)])
def test_integer_extrema_and_canonical_logicals_decode_exactly(kind, size):
    converter = BinaryConverter(Integer(kind))
    assert converter.byte_count == size
    for value in (-(1 << (8 * size - 1)), -1, 0, 1, (1 << (8 * size - 1)) - 1):
        result = converter.convert(value.to_bytes(size, "little", signed=True))
        assert result.condition is IOCondition.OK and result.value == value
    for value in (False, True):
        result = BinaryConverter(Logical(kind)).convert(
            int(value).to_bytes(size, "little")
        )
        assert result.value is value
    invalid = BinaryConverter(Logical(kind)).convert((2).to_bytes(size, "little"))
    assert invalid.condition is IOCondition.ERROR
    assert (
        invalid.value is UNDEFINED and invalid.diagnostic.category == "representation"
    )


@pytest.mark.parametrize(
    "kind,encoded",
    [
        (4, "00000000"),
        (4, "80000000"),
        (4, "00000001"),
        (4, "7F800000"),
        (4, "FF800000"),
        (4, "3DCCCCCD"),
        (8, "0000000000000001"),
        (8, "8000000000000000"),
        (8, "7FF0000000000000"),
        (8, "3FB999999999999A"),
    ],
)
def test_binary_reals_are_unrounded_stored_values(kind, encoded):
    result = BinaryConverter(Real(kind)).convert(bytes.fromhex(encoded)[::-1])
    assert result.condition is IOCondition.OK and result.real.bits == encoded
    assert result.real.rounding is None
    assert (
        not result.real.inexact
        and not result.real.overflow
        and not result.real.underflow
    )
    assert (
        struct.pack(">f" if kind == 4 else ">d", result.value).hex().upper() == encoded
    )


@pytest.mark.parametrize(
    "encoded,signaling,negative,payload",
    [
        ("7FC00000", False, False, 0),
        ("FFC12345", False, True, 0x12345),
        ("7F800001", True, False, 1),
        ("FF812345", True, True, 0x12345),
        ("7FF8000000000000", False, False, 0),
        ("FFF8123456789ABC", False, True, 0x123456789ABC),
        ("7FF0000000000001", True, False, 1),
        ("FFF123456789ABCD", True, True, 0x123456789ABCD),
    ],
)
def test_nan_carrier_preserves_every_representation_feature(
    encoded, signaling, negative, payload
):
    nan = RealNaN(encoded.lower())
    assert (
        nan.bits == encoded and nan.signaling is signaling and nan.negative is negative
    )
    assert nan.payload == payload
    assert pickle.loads(pickle.dumps(nan)) == nan and copy.deepcopy(nan) == nan
    with pytest.raises(FrozenInstanceError):
        nan.bits = "00000000"
    result = BinaryConverter(Real(4 if nan.storage_bits == 32 else 8)).convert(
        bytes.fromhex(encoded)[::-1]
    )
    assert (
        result.value == nan
        and result.real.bits == encoded
        and result.real.classification is RealClass.NAN
    )
    assert result.real.rounding is None
    assert nan.as_float() != nan.as_float()


@pytest.mark.parametrize(
    "bits",
    [
        "00000000",
        "7F800000",
        "FF800000",
        "7FF0000000000000",
        "abc",
        "GGGGGGGG",
        None,
        1,
    ],
)
def test_nan_carrier_rejects_non_nan_or_invalid_bits(bits):
    with pytest.raises(ValueError):
        RealNaN(bits)


def test_nan_initials_work_in_fields_repeats_and_dependency_contexts():
    nan = RealNaN("7F800001")
    seen = []

    def count(context):
        seen.append(context["nan"])
        return 2

    plan = ReadPlan(
        Field("nan", Real(), nan), Repeat("values", Real(), count, initial=(nan, nan))
    )
    result = FortranReader.internal(",2*").execute(plan)
    assert result.values == (nan, (nan, nan)) and seen == [nan]
    assert all(value.real is None for value in result.destinations)
    with pytest.raises(ValueError):
        FortranReader.internal("/").read(Real(8), initial=(nan,))


def test_real_metadata_accepts_exact_nan_and_rejects_disagreement():
    from fortranread import AssignmentState

    nan = RealNaN("7F800001")
    resolved = Real().resolve(ProcessorProfile.load())
    metadata = RealInfo(nan.bits, RealClass.NAN, None)
    assert (
        DestinationResult(
            ("x",), resolved, nan, AssignmentState.ASSIGNED, metadata
        ).real
        is metadata
    )
    with pytest.raises(ValueError):
        DestinationResult(
            ("x",), resolved, RealNaN("7FC00000"), AssignmentState.ASSIGNED, metadata
        )
    with pytest.raises(ValueError):
        RealInfo("3F800000", RealClass.NORMAL, None, inexact=True)
    assert (
        RealInfo("3F800000", RealClass.NORMAL, RoundingMode.NEAREST).rounding
        is RoundingMode.NEAREST
    )


def test_character_units_and_zero_length_have_no_text_editing():
    raw = bytes(range(256))
    assert BinaryConverter(Character(256)).convert(raw).value.encode("latin-1") == raw
    assert BinaryConverter(Character(0)).convert(b"").value == ""
    with pytest.raises(ValueError):
        BinaryConverter(Character(3)).convert(b"AB")
    with pytest.raises(ValueError):
        BinaryConverter(Character(3)).convert(b"ABCD")
    with pytest.raises(TypeError):
        BinaryConverter(Character(3)).convert("ABC")


def test_binary_converter_preflight_and_profile_capability():
    profile = ProcessorProfile.load()
    for family in ("integer", "logical", "real", "character"):
        assert profile.binary_kinds(family) == profile.declaration_kinds(family)
    for descriptor in (Real(10), Real(16), Character(1, 4)):
        with pytest.raises(UnsupportedFeatureError):
            BinaryConverter(descriptor)
    for descriptor in (int, float, bool, str):
        with pytest.raises(TypeError):
            BinaryConverter(descriptor)
    with pytest.raises(TypeError):
        BinaryConverter(Integer()).convert(bytearray(4))
    with pytest.raises(ValueError):
        BinaryConverter(Integer()).convert(b"x")
    data = profile.to_dict()
    data["measured"]["binary_sequential"]["byte_order"] = "big"
    custom = ProcessorProfile.from_dict(data)
    assert not custom.binary_kinds("real")
    with pytest.raises(UnsupportedFeatureError):
        BinaryConverter(Integer(), profile=custom)
    with pytest.raises(UnsupportedFeatureError):
        custom.binary_policy
    with pytest.raises(TypeError):
        profile.binary_policy["record_marker_bytes"] = 8
