import struct
from dataclasses import FrozenInstanceError, replace

import pytest

import fortranread.profiles as profiles
from fortranread import (
    UNDEFINED,
    AssignmentState,
    BinaryConverter,
    Complex,
    ComplexInfo,
    ComplexValue,
    ConversionContext,
    ConversionResult,
    DestinationResult,
    Diagnostic,
    Integer,
    IOCondition,
    ProcessorProfile,
    Real,
    RealClass,
    RealNaN,
    RoundingMode,
    TextConverter,
    UnsupportedFeatureError,
    convert_text,
    round_decimal,
)


@pytest.mark.parametrize("kind,component,bits", [(4, 4, 64), (8, 8, 128)])
def test_complex_model_is_measured_and_has_an_exact_component_contract(
    kind, component, bits
):
    profile = ProcessorProfile.load()
    resolved = Complex(kind).resolve(profile)
    assert profile.available_kinds("complex") == (4, 8, 10, 16)
    assert (
        profile.declaration_kinds("complex")
        == profile.conversion_kinds("complex")
        == (4, 8)
    )
    assert profile.binary_kinds("complex") == (4, 8)
    assert (
        profile.list_directed_policy["internal_ff_complex"]
        == "EOF_INSIDE_PAIR_BOUNDARY_AFTER_PAIR"
    )
    assert profile.formatted_policy["lone_cr_completion_without_eor"] == "DISCARD_TO_LF"
    assert resolved.kind == kind and resolved.storage_bits == bits
    assert resolved.model["component_kind"] == component
    assert resolved.model["component_order"] == ("real", "imag")
    assert "complex_kinds" not in profile.data["measured"]["catalogue"]
    with pytest.raises(TypeError):
        resolved.model["component_kind"] = 99


def test_complex_kind_identifiers_do_not_determine_storage_or_component_kind(
    monkeypatch,
):
    supplement = profiles._thaw(profiles._complex_supplement())
    supplement["catalogue"]["complex_kinds"] = [77]
    supplement["catalogue"]["default_complex"] = 77
    supplement["models"] = {"77": supplement["models"]["8"]}
    monkeypatch.setattr(
        profiles, "_complex_supplement", lambda policy_id: profiles._freeze(supplement)
    )
    resolved = Complex().resolve(ProcessorProfile.load())
    assert resolved.kind == 77 and resolved.storage_bits == 128
    assert resolved.model["component_kind"] == 8
    assert convert_text("(1.25,2.5)", resolved).value == ComplexValue(1.25, 2.5)


@pytest.mark.parametrize("kind", [10, 16, 77])
def test_unimplemented_complex_models_do_not_narrow(kind):
    with pytest.raises(UnsupportedFeatureError):
        Complex(kind).resolve(ProcessorProfile.load())


def test_changed_profile_has_no_complex_supplement_or_implicit_default():
    data = ProcessorProfile.load().to_dict()
    data["compiler"]["target"] = "unverified-target"
    profile = ProcessorProfile.from_dict(data)
    assert (
        profile.available_kinds("complex") == profile.declaration_kinds("complex") == ()
    )
    with pytest.raises(UnsupportedFeatureError):
        Complex().resolve(profile)


@pytest.mark.parametrize(
    "real,imag", [(1, 2.0), (True, 2.0), (1.0, "2"), (1 + 2j, 0.0)]
)
def test_complex_carrier_does_not_parse_or_implicitly_coerce_components(real, imag):
    with pytest.raises(TypeError):
        ComplexValue(real, imag)


def test_carrier_preserves_zero_signs_and_requires_explicit_complex_conversion():
    value = ComplexValue(-0.0, 0.0)
    converted = value.as_complex()
    assert type(converted) is complex
    assert struct.pack(">d", converted.real).hex() == "8000000000000000"
    assert struct.pack(">d", converted.imag).hex() == "0000000000000000"
    with pytest.raises(FrozenInstanceError):
        value.imag = -0.0


@pytest.mark.parametrize("kind", [4, 8])
def test_initial_components_must_already_fit_the_selected_model(kind):
    resolved = Complex(kind).resolve(ProcessorProfile.load())
    initial = ComplexValue(1.25, -0.0)
    assert resolved.validate_initial(initial) is initial
    for invalid in [1 + 2j, (1.25, -0.0), "(1.25,0)"]:
        with pytest.raises(TypeError):
            resolved.validate_initial(invalid)
    if kind == 4:
        with pytest.raises(ValueError):
            resolved.validate_initial(ComplexValue(1.25, 0.1))
        with pytest.raises(ValueError):
            resolved.validate_initial(ComplexValue(RealNaN("7FF0123456789ABC"), 0.0))


@pytest.mark.parametrize(
    "kind,pair",
    [
        (4, ("7FA12345", "FFC12345")),
        (8, ("7FF0123456789ABC", "FFF8123456789ABC")),
    ],
)
def test_binary_components_preserve_independent_nan_sign_payload_and_signaling(
    kind, pair
):
    payload = b"".join(bytes.fromhex(bits)[::-1] for bits in pair)
    result = BinaryConverter(Complex(kind)).convert(payload)
    assert result.condition is IOCondition.OK and result.real is None
    assert (result.complex.real.bits, result.complex.imag.bits) == pair
    assert isinstance(result.value.real, RealNaN) and result.value.real.signaling
    assert isinstance(result.value.imag, RealNaN) and result.value.imag.negative
    assert result.complex.real.rounding is result.complex.imag.rounding is None
    assert (
        Complex(kind).resolve(ProcessorProfile.load()).validate_initial(result.value)
        is result.value
    )
    result.value.as_complex()
    assert (
        result.value.real.bits == pair[0]
    )  # Explicit conversion cannot mutate stored bits.


@pytest.mark.parametrize("kind", [4, 8])
def test_list_components_round_directly_and_report_metadata_separately(kind):
    text = "(1.0000000596046447753906250000000000000000001,-0)"
    result = convert_text(text, Complex(kind))
    assert result.real is None and result.complex.real.inexact
    assert (
        not result.complex.imag.inexact
        and result.complex.imag.classification is RealClass.ZERO
    )
    assert result.complex.imag.bits.startswith("8")
    assert result.complex.real.rounding is RoundingMode.NEAREST
    if kind == 4:
        assert result.complex.real.bits == "3F800001"


@pytest.mark.parametrize(
    "text,component", [("(bad,2)", "real"), ("(1,bad)", "imag"), ("(1,)", "imag")]
)
def test_pure_complex_conversion_errors_do_not_publish_a_half_value(text, component):
    result = convert_text(text, Complex())
    assert result.condition is IOCondition.ERROR and result.value is UNDEFINED
    assert result.real is result.complex is None
    assert result.diagnostic.component == component
    assert result.diagnostic.expected.family == "complex"


def test_complex_context_and_exact_mathematical_converter_boundaries():
    result = convert_text(
        "(1,25;-2,5)", Complex(8), context=ConversionContext(decimal="COMMA")
    )
    assert result.value == ComplexValue(1.25, -2.5)
    for edit in ["F", "E", "D", "ES", "EN", "G", "A", "L", "I"]:
        with pytest.raises(ValueError):
            TextConverter(Complex(), context=ConversionContext(edit))
    with pytest.raises(TypeError):
        round_decimal(1, 0, Complex())


def test_metadata_cannot_be_attached_to_the_wrong_value_width_state_or_family():
    result = convert_text("(1,2)", Complex())
    with pytest.raises(ValueError):
        replace(result, value=ComplexValue(2.0, 1.0))
    with pytest.raises(ValueError):
        replace(result, real=result.complex.real)
    with pytest.raises(ValueError):
        replace(
            result,
            condition=IOCondition.ERROR,
            value=UNDEFINED,
            diagnostic=Diagnostic("failed"),
        )
    with pytest.raises(ValueError):
        ConversionResult(
            IOCondition.OK,
            Real().resolve(ProcessorProfile.load()),
            1.0,
            real=result.complex.real,
            complex=result.complex,
        )
    assigned = DestinationResult(
        ("z",),
        result.type,
        result.value,
        AssignmentState.ASSIGNED,
        complex=result.complex,
    )
    assert assigned.complex is result.complex
    with pytest.raises(ValueError):
        replace(assigned, assignment=AssignmentState.UNCHANGED)
    wide = convert_text("(1,2)", Complex(8))
    with pytest.raises(ValueError):
        ComplexInfo(result.complex.real, wide.complex.imag)
    with pytest.raises(ValueError):
        replace(wide, complex=result.complex)


def test_diagnostic_component_is_a_closed_optional_choice():
    assert Diagnostic("input", component="imag").component == "imag"
    with pytest.raises(ValueError):
        Diagnostic("input", component="imaginary")
