"""Convert isolated values and fields without reading or advancing a source."""

from fortranread import (
    Character,
    ConversionContext,
    Integer,
    IOCondition,
    Logical,
    ProcessorProfile,
    Real,
    RoundingMode,
    convert_text,
    round_decimal,
)


def main() -> None:
    profile = ProcessorProfile.load()
    assert convert_text("127", Integer(kind=1), profile=profile).value == 127
    assert (
        convert_text("128", Integer(kind=1), profile=profile).condition
        is IOCondition.ERROR
    )
    assert convert_text("1.25D+2", Real(kind=8), profile=profile).value == 125.0
    assert convert_text(".FALSE.", Logical(kind=1), profile=profile).value is False
    title = convert_text(
        "ABCDEFGHIJKLM", Character(6), context=ConversionContext("A", width=13)
    ).value
    assert title == "HIJKLM"
    print("converted character field:", repr(title))

    token = "1.0000000596046447753906250000000000000000001"
    single = convert_text(token, Real(), profile=profile)
    assert single.real.bits == "3F800001"
    print("direct binary32 conversion:", single.real.bits, single.value)

    midpoint = 1000000059604644775390625
    upward = round_decimal(midpoint, -24, Real(), rounding=RoundingMode.UP)
    assert upward.real.bits == "3F800001"
    requested = convert_text(
        "1.000000059604644775390625",
        Real(),
        context=ConversionContext(rounding=RoundingMode.UP),
    )
    assert requested.real.bits == "3F800000"
    assert requested.real.rounding is RoundingMode.NEAREST
    print(
        "mathematical UP versus measured I/O policy:",
        upward.real.bits,
        requested.real.bits,
    )


if __name__ == "__main__":
    main()
