import math
import struct
import sys
from dataclasses import FrozenInstanceError

import pytest

from fortranread import (
    UNCHANGED,
    UNDEFINED,
    Character,
    ConversionContext,
    Integer,
    IOCondition,
    Logical,
    ProcessorProfile,
    Real,
    RealClass,
    RoundingMode,
    TextConverter,
    UnsupportedFeatureError,
    convert_text,
    round_decimal,
)


def test_direct_target_rounding_avoids_a_binary64_intermediate():
    token = "1.0000000596046447753906250000000000000000001"
    converted = convert_text(token, Real())
    assert converted.real.bits == "3F800001"
    assert struct.pack(">f", float(token)).hex().upper() == "3F800000"
    assert converted.value == struct.unpack(">f", bytes.fromhex("3F800001"))[0]
    assert converted.real.inexact and converted.real.classification is RealClass.NORMAL


@pytest.mark.parametrize(
    "rounding,positive,negative",
    [
        ("NEAREST", "3F800000", "BF800000"),
        ("COMPATIBLE", "3F800001", "BF800001"),
        ("UP", "3F800001", "BF800000"),
        ("DOWN", "3F800000", "BF800001"),
        ("ZERO", "3F800000", "BF800000"),
    ],
)
def test_exact_backend_rounding_modes(rounding, positive, negative):
    # Exact midpoint 1 + 2**-24, represented without any float arithmetic.
    coefficient, exponent = 1000000059604644775390625, -24
    assert (
        round_decimal(coefficient, exponent, Real(), rounding=rounding).real.bits
        == positive
    )
    assert (
        round_decimal(-coefficient, exponent, Real(), rounding=rounding).real.bits
        == negative
    )


@pytest.mark.parametrize(
    "rounding,last_positive,last_negative",
    [
        ("NEAREST", "0", "0"),
        ("COMPATIBLE", "1", "1"),
        ("UP", "1", "0"),
        ("DOWN", "0", "1"),
        ("ZERO", "0", "0"),
    ],
)
def test_binary64_backend_rounding_modes(rounding, last_positive, last_negative):
    coefficient = 100000000000000011102230246251565404236316680908203125
    assert (
        round_decimal(coefficient, -53, Real(8), rounding=rounding).real.bits
        == "3FF000000000000" + last_positive
    )
    assert (
        round_decimal(-coefficient, -53, Real(8), rounding=rounding).real.bits
        == "BFF000000000000" + last_negative
    )


@pytest.mark.parametrize("rounding", tuple(RoundingMode))
def test_measured_text_rounding_policy_is_distinct_from_mathematical_modes(rounding):
    context = ConversionContext(rounding=rounding)
    result = convert_text("1.000000059604644775390625", Real(), context=context)
    assert result.real.bits == "3F800000"
    assert result.real.rounding is RoundingMode.NEAREST
    assert context.rounding is rounding


@pytest.mark.parametrize(
    "rounding,positive,negative",
    [
        ("NEAREST", "7F800000", "FF800000"),
        ("COMPATIBLE", "7F800000", "FF800000"),
        ("UP", "7F800000", "FF7FFFFF"),
        ("DOWN", "7F7FFFFF", "FF800000"),
        ("ZERO", "7F7FFFFF", "FF7FFFFF"),
    ],
)
def test_backend_overflow_is_directed(rounding, positive, negative):
    result = round_decimal(1, 10**6, Real(), rounding=rounding)
    assert result.real.bits == positive and result.real.overflow and result.real.inexact
    assert round_decimal(-1, 10**6, Real(), rounding=rounding).real.bits == negative


@pytest.mark.parametrize(
    "rounding,positive,negative",
    [
        ("NEAREST", "00000000", "80000000"),
        ("COMPATIBLE", "00000000", "80000000"),
        ("UP", "00000001", "80000000"),
        ("DOWN", "00000000", "80000001"),
        ("ZERO", "00000000", "80000000"),
    ],
)
def test_backend_tiny_values_preserve_sign_and_directed_rounding(
    rounding, positive, negative
):
    result = round_decimal(1, -(10**6), Real(), rounding=rounding)
    assert (
        result.real.bits == positive and result.real.underflow and result.real.inexact
    )
    assert round_decimal(-1, -(10**6), Real(), rounding=rounding).real.bits == negative
    assert (
        round_decimal(0, -(10**6), Real(), negative_zero=True).real.bits == "80000000"
    )


@pytest.mark.parametrize("kind", [1, 2, 4, 8, 16])
def test_all_integer_conversion_ranges(profile, kind):
    resolved = Integer(kind).resolve(profile)
    low, high = int(resolved.model["minimum"]), int(resolved.model["maximum"])
    for value in (low, high, 0, -1):
        assert convert_text(str(value), resolved).value == value
    for value in (low - 1, high + 1):
        result = convert_text(str(value), resolved)
        assert result.condition is IOCondition.ERROR and result.value is UNDEFINED
        assert result.diagnostic.category == "range"


def test_long_input_does_not_change_python_integer_string_limits():
    before = sys.get_int_max_str_digits()
    assert convert_text("0" * 5000 + "12", Integer()).value == 12
    assert convert_text("1" * 5000, Integer()).condition is IOCondition.ERROR
    value = convert_text("1." + "0" * 5000 + "1", Real())
    assert value.real.bits == "3F800000" and value.real.inexact
    assert sys.get_int_max_str_digits() == before


@pytest.mark.parametrize(
    "value", ["True", "tRuEx", ".F.", ".Fjunk", "T(foo)", "T\x00X"]
)
def test_logical_input_is_explicit_and_not_truth_testing(value):
    expected = value.lstrip(".")[0].upper() == "T"
    result = convert_text(value, Logical(1))
    assert result.value is expected


@pytest.mark.parametrize("value", ["1", "0", "yes", "no", ".", ""])
def test_bad_logicals_are_input_conditions(value):
    assert convert_text(value, Logical()).condition is IOCondition.ERROR


def test_character_policies_keep_width_and_length_separate():
    assert convert_text("ABCDEFGHIJKLM", Character(6)).value == "ABCDEF"
    assert (
        convert_text(
            "ABCDEFGHIJKLM", Character(6), context=ConversionContext("A", width=13)
        ).value
        == "HIJKLM"
    )
    assert (
        convert_text("ABC", Character(6), context=ConversionContext("A", width=3)).value
        == "ABC   "
    )
    assert (
        convert_text("ABCDEF", Character(6), context=ConversionContext("A")).value
        == "ABCDEF"
    )
    assert convert_text("", Character(6)).value == " " * 6
    assert convert_text("", Character(0), context=ConversionContext("A")).value == ""
    assert convert_text("A\r\n\x00\xff", Character(5)).value == "A\r\n\x00\xff"
    # Quoting is handled by the engine; literal quotes in decoded content remain.
    assert convert_text("'AB'", Character(4)).value == "'AB'"


def test_complete_formatted_fields_and_representation_failures():
    padded = convert_text(
        "12  ", Integer(), context=ConversionContext("I", width=4, blank="ZERO")
    )
    assert padded.value == 1200
    with pytest.raises(ValueError, match="complete isolated field"):
        convert_text("12", Integer(), context=ConversionContext("I", width=4))
    assert convert_text("\u0100", Character(1)).diagnostic.category == "representation"


def test_successful_blank_numeric_input_is_assignment_not_initialization():
    assert convert_text("   ", Integer(), context=ConversionContext("I")).value == 0
    assert (
        convert_text("   ", Real(), context=ConversionContext("F")).real.bits
        == "00000000"
    )
    for marker in (UNCHANGED, UNDEFINED):
        with pytest.raises(TypeError):
            convert_text(marker, Integer())


def test_conversion_errors_have_no_fabricated_source_position():
    result = convert_text("x" * 1000, Real(), path=("rows", 2, "x"))
    assert result.value is UNDEFINED and result.real is None
    assert result.diagnostic.position is None
    assert result.diagnostic.path == ("rows", 2, "x")
    assert len(result.diagnostic.excerpt) == 256


@pytest.mark.parametrize(
    "kwargs",
    [
        {"edit": "EX"},
        {"edit": "Z"},
        {"width": True},
        {"width": 0},
        {"digits": -1},
        {"digits": True},
        {"decimal": "unknown"},
        {"blank": "BAD"},
        {"rounding": "bad"},
    ],
)
def test_invalid_conversion_contexts_are_api_errors(kwargs):
    with pytest.raises((TypeError, ValueError)):
        ConversionContext(**kwargs)


def test_static_validation_can_be_prepared_without_any_input(profile):
    converter = TextConverter(Real(), profile=profile)
    assert converter.type.kind == 4
    assert converter.convert("1.5").value == 1.5
    with pytest.raises(FrozenInstanceError):
        converter.context = ConversionContext()
    for descriptor in (int, float, bool, str):
        with pytest.raises(TypeError):
            TextConverter(descriptor)
    for descriptor in (Real(10), Real(16), Character(1, 4)):
        with pytest.raises(UnsupportedFeatureError):
            TextConverter(descriptor)
    with pytest.raises(ValueError):
        TextConverter(Integer(), context=ConversionContext("F"))
    data = profile.to_dict()
    data["compiler"]["sha256"] = "0" * 64
    unverified = ProcessorProfile(data)
    assert unverified.conversion_kinds("real") == ()
    with pytest.raises(UnsupportedFeatureError):
        TextConverter(Real(), profile=unverified)
    # Exact mathematical rounding depends on the representation, not a C runtime.
    assert round_decimal(1, 0, Real(), profile=unverified).value == 1.0


def test_special_values_are_canonical_and_sign_preserving():
    for token, bits, classification in [
        ("-Infinity", "FF800000", RealClass.INFINITY),
        ("+Inf", "7F800000", RealClass.INFINITY),
        ("-NaN(payload)", "FFC00000", RealClass.NAN),
        ("-0", "80000000", RealClass.ZERO),
    ]:
        result = convert_text(token, Real())
        assert result.real.bits == bits and result.real.classification is classification
    assert math.isnan(convert_text("NaN()", Real(8)).value)
    result = convert_text("1e99999999999999999999999999999999", Real())
    assert result.condition is IOCondition.OK and result.real.overflow
    assert (
        convert_text("1e10000", Real(), context=ConversionContext("F")).condition
        is IOCondition.ERROR
    )
