from dataclasses import FrozenInstanceError

import pytest

from fortranread import Format, UnsupportedFeatureError


@pytest.mark.parametrize(
    "text",
    [
        "()",
        "(A)",
        "(A3)",
        "(I4.2)",
        "(F10.0)",
        "(E12.3E2)",
        "(3A5)",
        "(10F8.5)",
        "(2X,I4,F10.2,5F12.2/4X,5F12.2)",
        "(A8,E11.5,4E12.5,I1,(I2,I3),3(I2,I2))",
        "(/////////////////////10X,I3/)",
        "(2(I2,(F4.1,E4.1)),A)",
        "(BN,BZ,DC,DP,RU,RD,RZ,RN,RC,RP,I2)",
        " ( 2 i 4 , / , a ) ",
        "(X)",
        "(L8)",
        "(D12.3)",
        "(ES12.3)",
        "(EN12.3E0)",
        "(G8.2E3)",
        "(E4.1E0)",
        "(0P,F4.1)",
        "(-2PES8.2)",
        "(+1P2D8.2)",
        "(T3,TL2,TR1,I1)",
        "(:)",
        "(I1:T1,I1:/)",
        "(I1,2(:,TL1,I1))",
    ],
)
def test_parse_supported_families_and_groups(text):
    parsed = Format(text)
    assert parsed.text == text
    assert isinstance(hash(parsed), int)
    with pytest.raises(FrozenInstanceError):
        parsed.text = "()"


def test_compact_repeats_and_reversion_restart_at_last_outer_group():
    parsed = Format("(I1,2(I2,2(I3)),I4)")
    assert [e.width for e in parsed._edits()] == [1, 2, 3, 3, 2, 3, 3, 4]
    assert [e.width for e in parsed._edits(revert=True)] == [2, 3, 3, 2, 3, 3, 4]
    assert parsed.has_data and parsed.reversion_has_data
    assert not Format("(/,X)").has_data
    assert Format("(I1,(/))").has_data
    assert not Format("(I1,(/))").reversion_has_data
    huge = Format("(2147483647(I1))")
    assert next(huge._edits()).width == 1


@pytest.mark.parametrize(
    "text",
    [
        "",
        "I4",
        "(I4",
        "I4)",
        "(,I4)",
        "(I4,)",
        "(I4,,A)",
        "(())",
        "(I4)junk",
        "(0I4)",
        "(0(I4))",
        "(0/)",
        "(A0)",
        "(I0)",
        "(F0.1)",
        "(E0.1)",
        "(0X)",
        "(I)",
        "(F4)",
        "(E4)",
        "(I4.)",
        "(I1.3)",
        "(F4.-1)",
        "(G8)",
        "(2BN)",
        "(I4 A4)",
        "(A.1)",
        "(I₄)",
        "(I-4)",
        "(E4.1E)",
        "(P)",
        "(P,F4.1)",
        "(2T3)",
        "(3TL2)",
        "(T0)",
        "(TL0)",
        "(TR0)",
        "(T)",
        "(L0)",
        "(G0.2)",
        "(2:)",
        "(-2I4)",
        "(+P)",
        "(1P,I1 F4.1)",
    ],
)
def test_malformed_or_invalid_input_formats_fail_during_parse(text):
    with pytest.raises(ValueError):
        Format(text)


@pytest.mark.parametrize(
    "text",
    [
        "(EX8.2)",
        "(B4)",
        "(O4)",
        "(Z4)",
        "(AT)",
        "(S)",
        "(SP)",
        "(SS)",
        "(*(I3))",
        "('literal')",
        "(4HABCD)",
        "($)",
        "(2147483648I1)",
        "(A2147483648)",
        "(" * 102 + "I1" + ")" * 102,
    ],
)
def test_explicitly_deferred_features_and_limits_are_unsupported(text):
    with pytest.raises(UnsupportedFeatureError):
        Format(text)


@pytest.mark.parametrize("value", [None, 1, float, ("(I4)",)])
def test_format_requires_a_specification_string(value):
    with pytest.raises(TypeError):
        Format(value)
