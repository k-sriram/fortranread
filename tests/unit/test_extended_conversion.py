from dataclasses import FrozenInstanceError

import pytest

from fortranread import (
    Character,
    ConversionContext,
    Integer,
    IOCondition,
    Logical,
    Real,
    TextConverter,
    convert_text,
)


@pytest.mark.parametrize("edit", ["F", "E", "D", "EN", "ES", "G"])
@pytest.mark.parametrize("kind,bits", [(4, "3E000000"), (8, "3FC0000000000000")])
def test_scale_applies_before_target_rounding_and_explicit_exponents_override_it(
    edit, kind, bits
):
    context = ConversionContext(edit, scale=1)
    result = convert_text("1.25", Real(kind), context=context)
    assert result.value == 0.125 and result.real.bits == bits
    for token in ["1.25E0", "1.25D0", "1.25+0"]:
        assert convert_text(token, Real(kind), context=context).value == 1.25


def test_implied_digits_and_scale_share_the_effective_formatted_exponent_limit():
    assert (
        convert_text(
            "125", Real(8), context=ConversionContext("D", digits=1, scale=1)
        ).value
        == 1.25
    )
    assert convert_text(
        "1E10000", Real(8), context=ConversionContext("ES", digits=2)
    ).value == float("inf")
    assert (
        convert_text(
            "1E-9999", Real(8), context=ConversionContext("G", digits=1)
        ).condition
        is IOCondition.ERROR
    )
    assert (
        convert_text(
            "1", Real(), context=ConversionContext("EN", scale=10000)
        ).condition
        is IOCondition.ERROR
    )
    assert (
        convert_text("1E0", Real(), context=ConversionContext("EN", scale=10000)).value
        == 1.0
    )


@pytest.mark.parametrize("edit", ["L", "G"])
@pytest.mark.parametrize("kind", [1, 2, 4, 8, 16])
def test_formatted_logical_prefix_and_ignored_suffix_are_distinct_from_list_tokens(
    edit, kind
):
    converter = TextConverter(Logical(kind), context=ConversionContext(edit))
    assert converter.convert(" .T invalid,;/suffix").value is True
    assert converter.convert("f anything").value is False
    for text in ["  ", ". T", "\tT", "\rT", "1"]:
        assert converter.convert(text).condition is IOCondition.ERROR
    assert convert_text("T bad", Logical(kind)).condition is IOCondition.ERROR


def test_G_uses_destination_specific_conversion_without_storage_reinterpretation():
    context = ConversionContext("G", digits=9, scale=2)
    assert convert_text("123", Integer(), context=context).value == 123
    assert convert_text("T bad", Logical(), context=context).value is True
    assert (
        convert_text(
            "ABCDEFGH", Character(3), context=ConversionContext("G", width=8)
        ).value
        == "FGH"
    )
    assert (
        convert_text("AB", Character(4), context=ConversionContext("G", width=2)).value
        == "AB  "
    )
    assert convert_text("ABC", Character(3), context=context).value == "ABC"
    with pytest.raises(ValueError):
        convert_text("AB", Character(3), context=context)
    with pytest.raises(ValueError):
        TextConverter(Integer(), context=ConversionContext("L"))


@pytest.mark.parametrize("edit", ["F", "E", "D", "EN", "ES", "G"])
def test_blank_zero_applies_to_special_value_spelling(edit):
    assert (
        convert_text("Inf ", Real(), context=ConversionContext(edit)).condition
        is IOCondition.OK
    )
    assert (
        convert_text(
            "Inf ", Real(), context=ConversionContext(edit, blank="ZERO")
        ).condition
        is IOCondition.ERROR
    )
    assert (
        convert_text(
            "NaN ", Real(), context=ConversionContext(edit, blank="ZERO")
        ).condition
        is IOCondition.ERROR
    )


@pytest.mark.parametrize(
    "kwargs",
    [
        {"scale": True},
        {"scale": 1.0},
        {"scale": 1},
        {"edit": "L", "digits": 1},
        {"edit": "I", "scale": 1},
        {"edit": "A", "scale": 1},
    ],
)
def test_scale_and_new_context_controls_are_validated_before_conversion(kwargs):
    with pytest.raises((ValueError, TypeError)):
        ConversionContext(**kwargs)
    context = ConversionContext("G", scale=-2)
    with pytest.raises(FrozenInstanceError):
        context.scale = 0
