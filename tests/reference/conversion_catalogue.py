"""Independent language/model expectations for M4's compiler comparisons."""

import struct
from fractions import Fraction

from .conversion_cases import case

MODES = ("PROCESSOR_DEFINED", "NEAREST", "COMPATIBLE", "UP", "DOWN", "ZERO")
# Independently measured by testing every subnormal power-of-two boundary.
PROMOTED_POWERS = {
    4: tuple(range(1, 23)),
    8: (*range(1, 28), 36, 37, 38, 46, 47, 48, 50),
}


def exact_decimal(value):
    """Finite decimal expansion of a fraction whose denominator is a power of 2."""
    value = Fraction(value)
    sign = "-" if value < 0 else ""
    value = abs(value)
    exponent = value.denominator.bit_length() - 1
    assert value.denominator == 1 << exponent
    coefficient = str(value.numerator * 5**exponent)
    if exponent == 0:
        return sign + coefficient
    coefficient = coefficient.zfill(exponent + 1)
    return sign + coefficient[:-exponent] + "." + coefficient[-exponent:]


def expected_real(integer, kind):
    # These helper inputs are small exactly representable integers.
    return (
        "OK:" + struct.pack(">f" if kind == 4 else ">d", float(integer)).hex().upper()
    )


def cases():
    result = []
    for kind, width in ((1, 8), (2, 16), (4, 32), (8, 64), (16, 128)):
        low, high = -(1 << (width - 1)), (1 << (width - 1)) - 1
        for edit in ("LIST", "I"):
            for name, value in (
                ("minimum", low),
                ("maximum", high),
                ("zero", 0),
                ("negative", -12),
            ):
                result.append(
                    case(
                        f"i{kind}_{edit}_{name}",
                        str(value),
                        family="integer",
                        kind=kind,
                        edit=edit,
                        expected=f"OK:{value}",
                    )
                )
            for name, value in (("below", low - 1), ("above", high + 1)):
                result.append(
                    case(
                        f"i{kind}_{edit}_{name}",
                        str(value),
                        family="integer",
                        kind=kind,
                        edit=edit,
                        expected="ERROR",
                        classification="invalid-input",
                    )
                )
        for index, text in enumerate(("1.0", "1D2", "1_4", "0x10", "+", "--1", "12X")):
            result.append(
                case(
                    f"i{kind}_bad_{index}",
                    text,
                    family="integer",
                    kind=kind,
                    expected="ERROR",
                    classification="invalid-input",
                )
            )
        for index, (text, value) in enumerate(
            (
                ("T", True),
                (".true.", True),
                ("False", False),
                (".Fjunk", False),
                ("T(foo)", True),
                ("T\x00X", True),
            )
        ):
            result.append(
                case(
                    f"l{kind}_{index}",
                    text,
                    family="logical",
                    kind=kind,
                    expected="OK:T" if value else "OK:F",
                )
            )
        for index, text in enumerate(("0", "1", "yes", ".", "null")):
            result.append(
                case(
                    f"l{kind}_bad_{index}",
                    text,
                    family="logical",
                    kind=kind,
                    expected="ERROR",
                    classification="invalid-input",
                )
            )

    for kind, width, precision, minimum, maximum in (
        (4, 32, 24, -126, 127),
        (8, 64, 53, -1022, 1023),
    ):
        exponent_bits = 8 if kind == 4 else 11
        one = ((1 << (exponent_bits - 1)) - 1) << (precision - 1)
        infinity = ((1 << exponent_bits) - 1) << (precision - 1)
        min_normal = 1 << (precision - 1)
        quantum = Fraction(1, 1 << (-minimum + precision - 1))
        normal = Fraction(1, 1 << -minimum)
        midpoint = 1 + Fraction(1, 1 << precision)
        odd_midpoint = 1 + Fraction(3, 1 << precision)
        huge = Fraction((1 << precision) - 1) * 2 ** (maximum - precision + 1)
        overflow_midpoint = huge + 2 ** (maximum - precision)
        boundaries = [
            ("zero", Fraction(0), 0),
            ("one", Fraction(1), one),
            ("below_one", 1 - Fraction(1, 1 << precision), one - 1),
            ("above_one", 1 + Fraction(1, 1 << (precision - 1)), one + 1),
            ("even_midpoint", midpoint, one),
            ("odd_midpoint", odd_midpoint, one + 2),
            ("min_normal", normal, min_normal),
            ("max_subnormal", normal - quantum, min_normal - 1),
            ("min_subnormal", quantum, 1),
            ("half_subnormal", quantum / 2, 0),
            ("below_half_subnormal", quantum / 4, 0),
            ("above_half_subnormal", 3 * quantum / 4, 1),
            ("subnormal_midpoint", 3 * quantum / 2, min_normal),
            ("normal_transition", normal - quantum / 2, min_normal),
            ("below_normal_transition", normal - 3 * quantum / 4, min_normal - 1),
            ("above_normal_transition", normal - quantum / 4, min_normal),
            ("huge", huge, infinity - 1),
            ("overflow_midpoint", overflow_midpoint, infinity),
            ("below_overflow_midpoint", overflow_midpoint - 1, infinity - 1),
        ]
        for name, number, bits in boundaries:
            for negative in (False, True):
                text = ("-" if negative else "") + exact_decimal(number)
                output_bits = bits | (int(negative) << (width - 1))
                for edit in ("LIST", "F", "E"):
                    result.append(
                        case(
                            f"r{kind}_{edit}_{name}_{int(negative)}",
                            text,
                            kind=kind,
                            edit=edit,
                            expected=f"OK:{output_bits:0{width // 4}X}",
                            classification=(
                                "processor-subnormal-deviation"
                                if name == "subnormal_midpoint"
                                else "language"
                            ),
                        )
                    )
        # Every power-of-two carry within the subnormal range is checked.
        for power in range(1, precision - 1):
            number = ((1 << power) - Fraction(1, 2)) * quantum
            for negative in (False, True):
                text = ("-" if negative else "") + exact_decimal(number)
                promoted = power in PROMOTED_POWERS[kind]
                bits = (min_normal if promoted else 1 << power) | (
                    int(negative) << (width - 1)
                )
                for edit in ("LIST", "F"):
                    result.append(
                        case(
                            f"r{kind}_{edit}_subnormal_carry_{power}_{int(negative)}",
                            text,
                            kind=kind,
                            edit=edit,
                            expected=f"OK:{bits:0{width // 4}X}",
                            classification=(
                                "processor-subnormal-deviation"
                                if promoted
                                else "language"
                            ),
                        )
                    )
            # Equivalent spellings and nearby non-ties constrain the measured
            # exception; they are not an unconditional subnormal clamp.
            plain = exact_decimal(number)
            significant = plain.replace(".", "").lstrip("0")
            places = len(plain) - plain.index(".") - 1
            target = min_normal if power in PROMOTED_POWERS[kind] else 1 << power
            for variant, text, bits in (
                ("scientific", significant + "e-" + str(places), target),
                ("zeros", "000" + plain + "000", target),
                ("above", exact_decimal(number + quantum / (1 << 100)), 1 << power),
                (
                    "below",
                    exact_decimal(number - quantum / (1 << 100)),
                    (1 << power) - 1,
                ),
            ):
                result.append(
                    case(
                        f"r{kind}_subnormal_{power}_{variant}",
                        text,
                        kind=kind,
                        expected=f"OK:{bits:0{width // 4}X}",
                        classification=(
                            "processor-subnormal-deviation"
                            if bits == min_normal
                            else "language"
                        ),
                    )
                )
        for name, number, bits in (
            ("noncarry_midpoint", 5 * quantum / 2, 2),
            ("nonpower_midpoint", 11 * quantum / 2, 6),
        ):
            result.append(
                case(
                    f"r{kind}_{name}",
                    exact_decimal(number),
                    kind=kind,
                    expected=f"OK:{bits:0{width // 4}X}",
                )
            )
        for edit in ("LIST", "F", "E"):
            for rounding in MODES:
                for name, text, bits in (
                    ("even", exact_decimal(midpoint), one),
                    ("odd", exact_decimal(odd_midpoint), one + 2),
                    (
                        "negative",
                        "-" + exact_decimal(midpoint),
                        one | (1 << (width - 1)),
                    ),
                ):
                    result.append(
                        case(
                            f"r{kind}_{edit}_{rounding}_{name}",
                            text,
                            kind=kind,
                            edit=edit,
                            rounding=rounding,
                            expected=f"OK:{bits:0{width // 4}X}",
                            classification=(
                                "processor-rounding-deviation"
                                if rounding in ("COMPATIBLE", "UP", "DOWN", "ZERO")
                                else "processor-rounding-policy"
                            ),
                        )
                    )
        for edit in ("LIST", "F", "E"):
            for name, text, bits in (
                ("overflow", "1e999", infinity),
                ("negative_overflow", "-1e999", infinity | (1 << (width - 1))),
                ("underflow", "1e-9999", 0),
                ("negative_underflow", "-1e-9999", 1 << (width - 1)),
                ("inf", "Infinity", infinity),
                ("neg_inf", "-inf", infinity | (1 << (width - 1))),
                ("nan", "NaN(payload)", infinity | (1 << (precision - 2))),
                (
                    "neg_nan",
                    "-NaN(123)",
                    infinity | (1 << (precision - 2)) | (1 << (width - 1)),
                ),
            ):
                result.append(
                    case(
                        f"r{kind}_{edit}_{name}",
                        text,
                        kind=kind,
                        edit=edit,
                        expected=f"OK:{bits:0{width // 4}X}",
                        classification="processor",
                    )
                )
            for name, text, value in (
                ("d_exponent", "1.25D2", 125),
                ("q_exponent", "1.25Q2", 125),
                ("bare_exponent", "1.25+2", 125),
                ("decimal_comma", "1,25+2", 125),
            ):
                result.append(
                    case(
                        f"r{kind}_{edit}_{name}",
                        text,
                        kind=kind,
                        edit=edit,
                        decimal="COMMA" if name == "decimal_comma" else "POINT",
                        expected=expected_real(value, kind),
                        classification=(
                            "processor" if name == "q_exponent" else "language"
                        ),
                    )
                )
            for index, text in enumerate(
                ("1_4", "1e", "1e+", "x", "0x1.8p1", "1.2.3", "infxxx", "nan(")
            ):
                result.append(
                    case(
                        f"r{kind}_{edit}_bad_{index}",
                        text,
                        kind=kind,
                        edit=edit,
                        expected="ERROR",
                        classification="invalid-input",
                    )
                )
        # Straddles a binary32 midpoint by much less than binary64 precision.
        if kind == 4:
            for index, (text, bits) in enumerate(
                (
                    ("1.0000000596046447753906250000000000000000001", "3F800001"),
                    ("1.0000000596046447753906249999999999999999999", "3F800000"),
                    ("1.0000001788139343261718749999999999999999999", "3F800001"),
                    ("1.0000001788139343261718750000000000000000001", "3F800002"),
                )
            ):
                for edit in ("LIST", "F"):
                    result.append(
                        case(
                            f"double_round_{edit}_{index}",
                            text,
                            edit=edit,
                            expected="OK:" + bits,
                        )
                    )

    for index, (text, blank, expected) in enumerate(
        (
            ("1 2 ", "NULL", 12),
            ("1 2 ", "ZERO", 1020),
            ("  -  2", "ZERO", -2),
            ("   ", "NULL", 0),
            ("12 ", "ZERO", 120),
        )
    ):
        result.append(
            case(
                f"integer_blanks_{index}",
                text,
                family="integer",
                edit="I",
                blank=blank,
                expected=f"OK:{expected}",
            )
        )
    for edit in ("F", "E"):
        for index, (text, digits, expected) in enumerate(
            (
                ("123", 2, "3F9D70A4"),
                ("123e2", 2, "42F60000"),
                ("123+2", 2, "42F60000"),
                ("1.2", 9, "3F99999A"),
                ("   ", 0, "00000000"),
                (".", 2, "00000000"),
                ("+", 0, "00000000"),
                ("-", 0, "00000000"),
                ("-.", 0, "80000000"),
            )
        ):
            result.append(
                case(
                    f"{edit}_field_{index}",
                    text,
                    edit=edit,
                    digits=digits,
                    expected="OK:" + expected,
                    classification=(
                        "processor"
                        if text.strip() in ("+", "-", ".", "-.")
                        else "language"
                    ),
                )
            )
        result.append(
            case(
                f"{edit}_bz",
                "1 2 ",
                edit=edit,
                blank="ZERO",
                expected=expected_real(1020, 4),
            )
        )
        result.append(
            case(
                f"{edit}_bz_exponent_blanks",
                "1e  -2",
                edit=edit,
                blank="ZERO",
                expected="OK:3C23D70A",
            )
        )
        result.append(
            case(
                f"{edit}_large_exp",
                "1e10000",
                edit=edit,
                expected="ERROR",
                classification="processor",
            )
        )
    result.append(
        case(
            "list_large_exp",
            "1e99999999999999999999999999",
            expected="OK:7F800000",
            classification="processor",
        )
    )

    for length in (0, 1, 3, 6, 80):
        for index, text in enumerate(
            ("", "A", "ABCDEFGHIJKLM", "A'B", "A  B", "\x00\xfe")
        ):
            result.append(
                case(
                    f"char_list_{length}_{index}",
                    text,
                    family="character",
                    kind=1,
                    length=length,
                    oracle_text="'" + text.replace("'", "''") + "'",
                    expected="OK:"
                    + text[:length].ljust(length).encode("latin-1").hex().upper(),
                )
            )
        for field_width in (None, 3, 13):
            actual_width = length if field_width is None else field_width
            field = "ABCDEFGHIJKLM".ljust(actual_width)[:actual_width]
            value = (
                (field[-length:] if length else "")
                if actual_width > length
                else field.ljust(length)
            )
            result.append(
                case(
                    f"char_A_{length}_{field_width}",
                    field,
                    family="character",
                    kind=1,
                    edit="A",
                    width=field_width,
                    length=length,
                    expected="OK:" + value.encode("latin-1").hex().upper(),
                )
            )
    all_units = bytes(range(256)).decode("latin-1")
    result.append(
        case(
            "transport_all_units",
            all_units,
            family="character",
            kind=1,
            edit="A",
            length=256,
            expected="OK:" + all_units.encode("latin-1").hex().upper(),
        )
    )
    for family, edit, text, length, expected in (
        ("integer", "I", "12", 0, "OK:12"),
        ("real", "F", "12", 0, expected_real(12, 4)),
        ("character", "A", "AB", 6, "OK:" + b"AB    ".hex().upper()),
    ):
        for pad in ("YES", "NO"):
            result.append(
                case(
                    f"short_{family}_{pad}",
                    text,
                    family=family,
                    kind=1 if family == "character" else 4,
                    edit=edit,
                    width=4,
                    length=length,
                    pad=pad,
                    expected=expected,
                    classification="processor-internal-padding",
                )
            )
            result[-1]["scope"] = "record-padding"
    for length in (3, 6, 80):
        result.append(
            case(
                f"quoted_ff_{length}",
                "\x00\xff",
                family="character",
                kind=1,
                length=length,
                oracle_text="'\x00\xff'",
                expected="OK:"
                + ("\x00" + " " * (length - 1)).encode("latin-1").hex().upper(),
                classification="processor-list-lexing",
            )
        )
        result[-1]["scope"] = "list-lexing"
    assert len({item["id"] for item in result}) == len(result)
    return result
