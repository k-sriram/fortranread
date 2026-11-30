"""Exact decimal-to-IEEE conversion, independent of host floating arithmetic."""

from __future__ import annotations

import struct
from dataclasses import dataclass
from enum import Enum
from typing import cast


class RoundingMode(str, Enum):
    """Requested real rounding control, represented by string enum values.

    NEAREST selects nearest with ties to even; COMPATIBLE selects nearest with
    ties away from zero. UP and DOWN round toward positive and negative infinity,
    respectively. ZERO rounds toward zero. PROCESSOR_DEFINED asks an I/O policy
    to resolve the processor's behavior and is not a mathematical rounding mode
    accepted by round_decimal.
    """

    NEAREST = "NEAREST"
    COMPATIBLE = "COMPATIBLE"
    UP = "UP"
    DOWN = "DOWN"
    ZERO = "ZERO"
    PROCESSOR_DEFINED = "PROCESSOR_DEFINED"


class RealClass(str, Enum):
    """IEEE representation class: ZERO, SUBNORMAL, NORMAL, INFINITY or NAN.

    Classification describes stored bits, independent of the conversion flags in
    RealInfo. Enum values use the corresponding uppercase strings.
    """

    ZERO = "ZERO"
    SUBNORMAL = "SUBNORMAL"
    NORMAL = "NORMAL"
    INFINITY = "INFINITY"
    NAN = "NAN"


@dataclass(frozen=True)
class RealNaN:
    """Exact IEEE NaN carrier preserving sign, signaling state and payload.

    Binary conversion uses this value instead of a Python float for every NaN.
    Converting explicitly with as_float may quiet a signaling NaN or change its
    payload; retaining this object preserves the original representation.

    Parameters
    ----------
    bits : str
        Eight or sixteen hexadecimal digits encoding a binary32 or binary64 NaN.
        Stored in uppercase.

    Raises
    ------
    ValueError
        bits has an unsupported width or does not encode an IEEE NaN.
    """

    bits: str

    def __post_init__(self) -> None:
        """Normalize hexadecimal bits and require an IEEE NaN representation."""
        if (
            type(self.bits) is not str
            or len(self.bits) not in (8, 16)
            or any(c not in "0123456789abcdefABCDEF" for c in self.bits)
        ):
            raise ValueError(
                "NaN bits must be a binary32 or binary64 hexadecimal string"
            )
        object.__setattr__(self, "bits", self.bits.upper())
        if classification(int(self.bits, 16), self.storage_bits) is not RealClass.NAN:
            raise ValueError("RealNaN requires a NaN representation")

    @property
    def storage_bits(self) -> int:
        """Storage width of this NaN in bits: 32 or 64."""
        return len(self.bits) * 4

    @property
    def signaling(self) -> bool:
        """Whether the encoded quiet bit is clear, indicating a signaling NaN."""
        return not bool(
            int(self.bits, 16) & (1 << (22 if self.storage_bits == 32 else 51))
        )

    @property
    def negative(self) -> bool:
        """Whether the encoded sign bit is set."""
        return bool(int(self.bits, 16) >> (self.storage_bits - 1))

    @property
    def payload(self) -> int:
        """Payload as an integer, excluding the sign, exponent and quiet bit."""
        return int(self.bits, 16) & ((1 << (22 if self.storage_bits == 32 else 51)) - 1)

    def as_float(self) -> float:
        """Return a Python float approximation of this NaN representation.

        The host may quiet a signaling NaN or alter payload bits. The RealNaN object
        is unchanged; use bits when exact storage matters.
        """
        return value_from_bits(int(self.bits, 16), self.storage_bits)


def representation_bits(value: float | RealNaN, width: int) -> str:
    """Return uppercase IEEE storage bits for an internal real carrier.

    Internal callers supply a validated binary width of 32 or 64. RealNaN
    values must have that exact width; Python numeric values use struct's
    floating-point packing rules.
    """
    if isinstance(value, RealNaN):
        if value.storage_bits != width:
            raise ValueError("NaN representation and target model disagree")
        return value.bits
    return struct.pack(">f" if width == 32 else ">d", value).hex().upper()


@dataclass(frozen=True)
class RealInfo:
    """Immutable representation and conversion metadata for one real component.

    Parameters
    ----------
    bits : str
        Eight or sixteen hexadecimal digits for IEEE binary32 or binary64 storage.
        The stored spelling is uppercase and preserves sign and NaN payload bits.
    classification : RealClass
        Must agree with the encoded representation.
    rounding : RoundingMode or None
        Effective conversion mode; None for a representation obtained without
        rounding, such as binary input.
    inexact : bool, default False
        Whether the conversion changed the exact input value.
    overflow : bool, default False
        Reported overflow flag; implies inexact.
    underflow : bool, default False
        Reported underflow flag; implies inexact and excludes overflow.
    deviation : str or None, default None
        Description of a measured processor deviation, when applicable.

    Notes
    -----
    With rounding=None, flags must be false and deviation must be None. Metadata
    describes the conversion that produced the value; it is not a Python floating
    point exception state.
    """

    bits: str
    classification: RealClass
    rounding: RoundingMode | None
    inexact: bool = False
    overflow: bool = False
    underflow: bool = False
    deviation: str | None = None

    def __post_init__(self) -> None:
        """Validate representation, classification, rounding and conversion flags."""
        if (
            not isinstance(self.classification, RealClass)
            or self.rounding is not None
            and not isinstance(self.rounding, RoundingMode)
        ):
            raise TypeError("invalid real classification or rounding mode")
        if (
            type(self.bits) is not str
            or len(self.bits) not in (8, 16)
            or any(c not in "0123456789ABCDEF" for c in self.bits)
        ):
            raise ValueError(
                "real bits must be an uppercase binary32 or binary64 hex string"
            )
        if any(
            type(getattr(self, key)) is not bool
            for key in ("inexact", "overflow", "underflow")
        ):
            raise TypeError("real conversion flags must be booleans")
        if (
            classification(int(self.bits, 16), len(self.bits) * 4)
            is not self.classification
        ):
            raise ValueError("real classification disagrees with its bits")
        if (
            self.overflow
            and self.underflow
            or (self.overflow or self.underflow)
            and not self.inexact
        ):
            raise ValueError("inconsistent real conversion flags")
        if self.deviation is not None and (
            type(self.deviation) is not str or not self.deviation
        ):
            raise ValueError("a real deviation must be a nonempty string")
        if self.rounding is None and (
            self.inexact
            or self.overflow
            or self.underflow
            or self.deviation is not None
        ):
            raise ValueError(
                "unrounded binary representations have no conversion flags or "
                "deviations"
            )


@dataclass(frozen=True)
class _Rounded:
    value: float
    info: RealInfo
    subnormal_tie_carry: bool = False


def mode(value: RoundingMode | str) -> RoundingMode:
    """Normalize an internal rounding choice to a RoundingMode.

    Accept a RoundingMode or case-insensitive string. Raise TypeError for a
    non-string value and ValueError for an unrecognized choice.
    """
    if not isinstance(value, str):
        raise TypeError("rounding must be a RoundingMode or string")
    try:
        return RoundingMode(value.upper())
    except ValueError as error:
        raise ValueError(f"invalid rounding mode {value!r}") from error


def classification(bits: int, width: int) -> RealClass:
    """Classify a validated IEEE binary32 or binary64 bit pattern.

    Internal callers supply unsigned integer bits and a width of 32 or 64.
    Return the corresponding RealClass without decoding a Python float.
    """
    fraction_bits, exponent_bits = (23, 8) if width == 32 else (52, 11)
    exponent = (bits >> fraction_bits) & ((1 << exponent_bits) - 1)
    fraction = bits & ((1 << fraction_bits) - 1)
    if exponent == (1 << exponent_bits) - 1:
        return RealClass.NAN if fraction else RealClass.INFINITY
    if exponent == 0:
        return RealClass.SUBNORMAL if fraction else RealClass.ZERO
    return RealClass.NORMAL


def value_from_bits(bits: int, width: int) -> float:
    """Decode a validated IEEE bit pattern as a Python float.

    Internal callers supply unsigned integer bits and a width of 32 or 64.
    Host conversion may quiet a signaling NaN; exact binary input retains a
    RealNaN carrier instead.
    """
    return cast(
        float,
        struct.unpack(">f" if width == 32 else ">d", bits.to_bytes(width // 8, "big"))[
            0
        ],
    )


def info(
    bits: int,
    width: int,
    rounding: RoundingMode | None,
    *,
    inexact: bool = False,
    overflow: bool = False,
    underflow: bool = False,
    deviation: str | None = None,
) -> RealInfo:
    """Build internal RealInfo metadata from an IEEE bit pattern.

    Parameters
    ----------
    bits : int
        Unsigned stored representation.
    width : int
        Validated IEEE storage width, 32 or 64.
    rounding : RoundingMode or None
        Effective rounding mode, or None for unrounded binary storage.
    inexact : bool, default False
        Whether conversion changed the exact input value.
    overflow : bool, default False
        Reported overflow flag; implies inexact.
    underflow : bool, default False
        Reported underflow flag; implies inexact and excludes overflow.
    deviation : str or None, default None
        Description of a measured processor deviation, when applicable.

    Returns
    -------
    RealInfo
        Uppercase hexadecimal representation, classification and supplied
        conversion metadata. Construction validates their consistency.
    """
    return RealInfo(
        f"{bits:0{width // 4}X}",
        classification(bits, width),
        rounding,
        inexact,
        overflow,
        underflow,
        deviation,
    )


def digits_to_int(digits: str) -> int:
    # Do not alter Python's process-wide integer-string security limit.
    """Convert validated decimal digits to an integer in small chunks.

    This internal helper avoids Python's whole-string conversion limit without
    changing the process-wide limit.
    """
    value = 0
    for index in range(0, len(digits), 9):
        chunk = digits[index : index + 9]
        value = value * 10 ** len(chunk) + int(chunk)
    return value


def int_to_digits(value: int) -> str:
    """Format a nonnegative integer as decimal digits in small chunks.

    This internal helper avoids Python's whole-string conversion limit without
    changing the process-wide limit.
    """
    chunks = []
    while value >= 10**9:
        value, remainder = divmod(value, 10**9)
        chunks.append(f"{remainder:09d}")
    return str(value) + "".join(reversed(chunks))


def _overflow(width: int, negative: bool, rounding: RoundingMode) -> _Rounded:
    fraction_bits = 23 if width == 32 else 52
    exponent_bits = 8 if width == 32 else 11
    infinity = ((1 << exponent_bits) - 1) << fraction_bits
    outward = (
        rounding in (RoundingMode.NEAREST, RoundingMode.COMPATIBLE)
        or rounding is RoundingMode.UP
        and not negative
        or rounding is RoundingMode.DOWN
        and negative
    )
    bits = (infinity if outward else infinity - 1) | (int(negative) << (width - 1))
    return _Rounded(
        value_from_bits(bits, width),
        info(bits, width, rounding, inexact=True, overflow=True),
    )


def round_digits(
    digits: str, exponent: int, negative: bool, width: int, rounding: RoundingMode
) -> _Rounded:
    """Round digits * 10**exponent exactly; digits are unsigned ASCII digits."""
    if rounding is RoundingMode.PROCESSOR_DEFINED:
        raise ValueError("the backend requires a resolved rounding mode")
    sign = int(negative) << (width - 1)
    digits = digits.lstrip("0")
    if not digits:
        return _Rounded(value_from_bits(sign, width), info(sign, width, rounding))
    trailing = len(digits) - len(digits.rstrip("0"))
    if trailing:
        digits = digits[:-trailing]
        exponent += trailing
    adjusted = len(digits) - 1 + exponent
    if adjusted > 400:
        return _overflow(width, negative, rounding)
    if adjusted < -400:
        outward = (
            rounding is RoundingMode.UP
            and not negative
            or rounding is RoundingMode.DOWN
            and negative
        )
        bits = sign | int(outward)
        return _Rounded(
            value_from_bits(bits, width),
            info(bits, width, rounding, inexact=True, underflow=True),
        )
    coefficient = digits_to_int(digits)
    numerator = coefficient * 10**exponent if exponent >= 0 else coefficient
    denominator = 1 if exponent >= 0 else 10 ** (-exponent)
    binary_exponent = numerator.bit_length() - denominator.bit_length()
    if (
        numerator < denominator << binary_exponent
        if binary_exponent >= 0
        else numerator << -binary_exponent < denominator
    ):
        binary_exponent -= 1
    precision, minimum, maximum, bias = (
        (24, -126, 127, 127) if width == 32 else (53, -1022, 1023, 1023)
    )
    quantum = max(binary_exponent, minimum) - (precision - 1)
    if quantum >= 0:
        scaled_numerator, scaled_denominator = numerator, denominator << quantum
    else:
        scaled_numerator, scaled_denominator = numerator << -quantum, denominator
    significand, remainder = divmod(scaled_numerator, scaled_denominator)
    inexact = remainder != 0
    increment = False
    if inexact:
        if rounding is RoundingMode.NEAREST:
            doubled = 2 * remainder
            increment = (
                doubled > scaled_denominator
                or doubled == scaled_denominator
                and significand % 2 == 1
            )
        elif rounding is RoundingMode.COMPATIBLE:
            increment = 2 * remainder >= scaled_denominator
        elif rounding is RoundingMode.UP:
            increment = not negative
        elif rounding is RoundingMode.DOWN:
            increment = negative
    significand += int(increment)
    if significand < 1 << (precision - 1):
        bits = sign | significand
        tie_carry = (
            increment
            and 2 * remainder == scaled_denominator
            and significand > 1
            and significand & (significand - 1) == 0
        )
        return _Rounded(
            value_from_bits(bits, width),
            info(bits, width, rounding, inexact=inexact, underflow=inexact),
            tie_carry,
        )
    binary_exponent = max(binary_exponent, minimum)
    if significand >= 1 << precision:
        significand >>= 1
        binary_exponent += 1
    if binary_exponent > maximum:
        return _overflow(width, negative, rounding)
    bits = (
        sign
        | ((binary_exponent + bias) << (precision - 1))
        | (significand - (1 << (precision - 1)))
    )
    return _Rounded(
        value_from_bits(bits, width), info(bits, width, rounding, inexact=inexact)
    )
