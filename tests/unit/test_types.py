import math
import struct
from dataclasses import FrozenInstanceError

import pytest

from fortranread import (
    UNCHANGED,
    UNDEFINED,
    Character,
    DoublePrecision,
    Integer,
    Logical,
    ReadPlan,
    Real,
    ResolvedType,
    UnsupportedFeatureError,
)


@pytest.mark.parametrize(
    "declaration,family,kind,bits",
    [
        (Integer(), "integer", 4, 32),
        (Integer(16), "integer", 16, 128),
        (Real(), "real", 4, 32),
        (Real(8), "real", 8, 64),
        (DoublePrecision(), "real", 8, 64),
        (Logical(), "logical", 4, 32),
        (Logical(1), "logical", 1, 8),
        (Character(3), "character", 1, 24),
        (Character(0), "character", 1, 0),
    ],
)
def test_resolution(profile, declaration, family, kind, bits):
    result = declaration.resolve(profile)
    assert (result.family, result.kind, result.storage_bits) == (family, kind, bits)
    with pytest.raises(FrozenInstanceError):
        result.kind = 9
    for marker in (UNCHANGED, UNDEFINED):
        assert result.validate_initial(marker) is marker


@pytest.mark.parametrize(
    "factory", [Integer, Real, Logical, lambda **kw: Character(2, **kw)]
)
@pytest.mark.parametrize("kind", [0, -1, True, 4.0, "4"])
def test_invalid_kind_argument(factory, kind):
    with pytest.raises(ValueError):
        factory(kind=kind)


@pytest.mark.parametrize("length", [-1, True, 2.0, "2"])
def test_invalid_character_length(length):
    with pytest.raises(ValueError):
        Character(length)


@pytest.mark.parametrize(
    "declaration", [Real(10), Real(16), Character(2, 4), Integer(99)]
)
def test_unimplemented_and_unavailable_kinds(profile, declaration):
    with pytest.raises(UnsupportedFeatureError):
        declaration.resolve(profile)


@pytest.mark.parametrize("declaration", [int, float, bool, str, Integer, object(), 4])
def test_python_types_are_not_destinations(declaration):
    with pytest.raises(TypeError, match="destination"):
        ReadPlan.from_types(declaration)


def test_integer_range_and_bool_separation(profile):
    for kind in profile.declaration_kinds("integer"):
        resolved = Integer(kind).resolve(profile)
        low, high = int(resolved.model["minimum"]), int(resolved.model["maximum"])
        assert resolved.validate_initial(low) == low
        assert resolved.validate_initial(high) == high
        for value in (low - 1, high + 1):
            with pytest.raises(ValueError):
                resolved.validate_initial(value)
        for value in (True, 1.0, "1"):
            with pytest.raises(TypeError):
                resolved.validate_initial(value)


def test_logical_is_not_python_truth_testing(profile):
    resolved = Logical(1).resolve(profile)
    assert resolved.validate_initial(False) is False
    assert resolved.validate_initial(True) is True
    for value in (0, 1, "", "F", None):
        with pytest.raises(TypeError):
            resolved.validate_initial(value)


def test_existing_real_values_are_never_rounded(profile):
    single, double = Real().resolve(profile), DoublePrecision().resolve(profile)
    assert single.validate_initial(1.5) == 1.5
    exact_tenth = struct.unpack(">f", struct.pack(">f", 0.1))[0]
    assert single.validate_initial(exact_tenth) == exact_tenth
    with pytest.raises(ValueError, match="exactly"):
        single.validate_initial(0.1)
    with pytest.raises(ValueError):
        single.validate_initial(1e100)
    assert double.validate_initial(0.1) == 0.1
    assert double.validate_initial(2**53) == float(2**53)
    with pytest.raises(ValueError):
        double.validate_initial(2**53 + 1)
    with pytest.raises(ValueError):
        double.validate_initial(10**1000)
    for resolved in (single, double):
        for value in (True, "1.0", None):
            with pytest.raises(TypeError):
                resolved.validate_initial(value)
        assert struct.pack(">d", resolved.validate_initial(-0.0)) == struct.pack(
            ">d", -0.0
        )
        assert resolved.validate_initial(float("inf")) == float("inf")
        assert math.isnan(resolved.validate_initial(float("nan")))


def test_initial_real_boundaries_are_exact_carriers(profile):
    single = Real().resolve(profile)
    for bits in ("00000001", "007fffff", "00800000", "7f7fffff", "80000000"):
        value = struct.unpack(">f", bytes.fromhex(bits))[0]
        assert struct.pack(">f", single.validate_initial(value)).hex() == bits
    with pytest.raises(ValueError):
        single.validate_initial(2**24 + 1)
    with pytest.raises(ValueError):
        single.validate_initial(2.0**-150)
    double = Real(8).resolve(profile)
    assert double.validate_initial(float.fromhex("0x0.0000000000001p-1022")) != 0


def test_character_initial_values_are_already_stored_values(profile):
    resolved = Character(3).resolve(profile)
    for value in ("A  ", "\x00\r\n", "\xffAB"):
        assert resolved.validate_initial(value) == value
    for value in ("A", "ABCD", "A\u0100B"):
        with pytest.raises(ValueError):
            resolved.validate_initial(value)
    with pytest.raises(TypeError):
        resolved.validate_initial(b"ABC")
    assert Character(0).resolve(profile).validate_initial("") == ""


def test_resolved_types_cannot_bypass_declarations(profile):
    with pytest.raises(ValueError):
        ResolvedType(Integer(), profile, "real", 4)
    with pytest.raises(TypeError):
        Integer().resolve("profile")
