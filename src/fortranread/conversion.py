"""Pure target conversion for already isolated tokens and formatted fields.

Character LIST inputs are decoded content, supplied after lexical quoting is
handled by the engine. No function here traverses records or changes a source.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal, cast

from ._complex import ComplexInfo, ComplexValue, _validate_metadata
from ._real import (
    RealInfo,
    RealNaN,
    RoundingMode,
    info,
    int_to_digits,
    mode,
    representation_bits,
    round_digits,
    value_from_bits,
)
from ._sentinels import UNDEFINED, is_marker
from .errors import UnsupportedFeatureError
from .profiles import ProcessorProfile
from .results import DestinationPath, Diagnostic, IOCondition, validate_path
from .types import DestinationType, ResolvedType, _component_type, require_descriptor
from .typing import ScalarValue, _DefinedValue

_ASCII_UPPER = str.maketrans("abcdefghijklmnopqrstuvwxyz", "ABCDEFGHIJKLMNOPQRSTUVWXYZ")


def _choice(value: str, name: str, choices: tuple[str, ...]) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{name} must be a string")
    value = value.upper()
    if value not in choices:
        raise ValueError(f"invalid {name} {value!r}")
    return value


@dataclass(frozen=True)
class ConversionContext:
    """Describe one text field's input edit and numeric controls.

    This value supplies conversion rules; it does not acquire records, position a
    source or tokenize a list-directed statement. String choices are normalized to
    uppercase during construction.

    Parameters
    ----------
    edit : str, default "LIST"
        "LIST" for an isolated list-directed value, or "I", "L", "A", "F",
        "E", "D", "EN", "ES" or "G" for a formatted field.
    width : int or None, default None
        Positive explicit field width. None uses the destination character length
        for character edits, otherwise the supplied field length. LIST requires
        None. Conversion checks the field length; it does not fetch or pad input.
    digits : int, default 0
        Nonnegative digits parameter. For real input without a decimal symbol it
        supplies the implied fractional digits. I.m accepts m without changing
        input conversion. Other nonnumeric edits require zero.
    decimal : str, default "POINT"
        "POINT" uses a decimal point; "COMMA" uses a decimal comma.
    blank : str, default "NULL"
        "NULL" ignores blanks in numeric fields; "ZERO" treats them as zeros.
    rounding : RoundingMode or str, default RoundingMode.PROCESSOR_DEFINED
        Requested rounding control. A text converter resolves the profile's
        measured behavior and exposes the effective mode separately.
    scale : int, default 0
        Signed P scale factor for real input; other edits require zero.

    Raises
    ------
    ValueError
        A mode, width, digits parameter or scale factor is invalid for the edit.
    """

    edit: str = "LIST"
    width: int | None = None
    digits: int = 0
    decimal: str = "POINT"
    blank: str = "NULL"
    rounding: RoundingMode | str = RoundingMode.PROCESSOR_DEFINED
    scale: int = 0

    def __post_init__(self) -> None:
        """Normalize modes and validate edit, width, digits and scale choices."""
        object.__setattr__(
            self,
            "edit",
            _choice(
                self.edit,
                "edit",
                ("LIST", "I", "L", "F", "E", "D", "EN", "ES", "G", "A"),
            ),
        )
        for key, choices in (
            ("decimal", ("POINT", "COMMA")),
            ("blank", ("NULL", "ZERO")),
        ):
            object.__setattr__(self, key, _choice(getattr(self, key), key, choices))
        object.__setattr__(self, "rounding", mode(self.rounding))
        if self.width is not None and (type(self.width) is not int or self.width <= 0):
            raise ValueError("explicit field width must be a positive integer")
        if type(self.digits) is not int or self.digits < 0:
            raise ValueError("digits must be a nonnegative integer")
        if self.edit == "LIST" and self.width is not None:
            raise ValueError("a list-directed token has no field width")
        if self.edit not in ("F", "E", "D", "EN", "ES", "G", "I") and self.digits != 0:
            raise ValueError("digits apply only to numeric edit descriptors")
        if type(self.scale) is not int:
            raise TypeError("scale must be an integer, excluding bool")
        if self.scale and self.edit not in ("F", "E", "D", "EN", "ES", "G"):
            raise ValueError("scale applies only to real or generalized editing")


@dataclass(frozen=True)
class ConversionResult:
    """Immutable result of converting one complete primitive value.

    Conversion does not encounter record or file boundaries, so only OK and ERROR
    conditions are possible. On ERROR the value is UNDEFINED and conversion
    metadata is absent. Use FortranReader for complete statement behavior.

    Parameters
    ----------
    condition : IOCondition
        OK for a defined value or ERROR for failed conversion.
    type : ResolvedType
        Destination model used for conversion.
    value : ScalarValue, default UNDEFINED
        Exact destination carrier on success; UNDEFINED on error.
    real : RealInfo or None, default None
        Representation and rounding information for a real value only.
    diagnostic : Diagnostic or None, default None
        Required for an error; descriptive context rather than a parsing protocol.
    complex : ComplexInfo or None, default None
        Paired component information for a complex value only.

    Raises
    ------
    TypeError, ValueError
        The value, metadata or condition is inconsistent with the destination.
    """

    condition: IOCondition
    type: ResolvedType
    value: ScalarValue = UNDEFINED
    real: RealInfo | None = None
    diagnostic: Diagnostic | None = None
    complex: ComplexInfo | None = None

    def __post_init__(self) -> None:
        """Validate the condition, destination value and representation metadata."""
        if not isinstance(self.type, ResolvedType):
            raise TypeError("conversion destination must be resolved")
        if not isinstance(self.condition, IOCondition) or self.condition not in (
            IOCondition.OK,
            IOCondition.ERROR,
        ):
            raise ValueError("a scalar conversion produces OK or ERROR")
        if self.diagnostic is not None and not isinstance(self.diagnostic, Diagnostic):
            raise TypeError("diagnostic must be a Diagnostic")
        if self.condition is IOCondition.ERROR:
            if (
                self.value is not UNDEFINED
                or self.real is not None
                or self.complex is not None
            ):
                raise ValueError(
                    "a failed conversion has no usable value or representation"
                )
            if self.diagnostic is None:
                raise ValueError("a failed conversion needs a diagnostic")
        else:
            if is_marker(self.value):
                raise ValueError("a successful conversion has a defined value")
            object.__setattr__(self, "value", self.type.validate_initial(self.value))
            if self.type.family == "real":
                if not isinstance(self.real, RealInfo):
                    raise TypeError(
                        "a real conversion needs representation information"
                    )
                width = self.type.storage_bits
                actual = representation_bits(cast(float | RealNaN, self.value), width)
                if actual != self.real.bits:
                    raise ValueError("real value and representation disagree")
            elif self.real is not None:
                raise ValueError(
                    "only real destinations have real representation information"
                )
            if self.type.family == "complex":
                _validate_metadata(
                    cast(ComplexValue, self.value),
                    cast(ComplexInfo, self.complex),
                    self.type.model["component_storage_bits"],
                )
            elif self.complex is not None:
                raise ValueError(
                    "only complex destinations have complex representation metadata"
                )


def _resolve(
    destination: DestinationType | ResolvedType, profile: ProcessorProfile | None
) -> ResolvedType:
    if profile is not None and not isinstance(profile, ProcessorProfile):
        raise TypeError("profile must be a ProcessorProfile")
    if isinstance(destination, ResolvedType):
        if profile is not None and profile != destination.profile:
            raise ValueError("resolved destination and explicit profile disagree")
        return destination
    require_descriptor(destination)
    return destination.resolve(ProcessorProfile.load() if profile is None else profile)


class _BadValue(ValueError):
    def __init__(self, message: str, category: str = "lexical") -> None:
        super().__init__(message)
        self.category = category


def _exponent(text: str) -> int:
    negative = text.startswith("-")
    digits = text.lstrip("+-").lstrip("0") or "0"
    # Values beyond any supported range need no huge integer exponent.
    magnitude = int(digits) if len(digits) <= 9 else 10**10
    return -magnitude if negative else magnitude


def _integer(text: str, resolved: ResolvedType, context: ConversionContext) -> int:
    if context.edit == "LIST":
        token = text.strip(" \t\r\n")
    else:
        token = text.lstrip(" ")
        token = token.replace(" ", "" if context.blank == "NULL" else "0")
        if not token:
            return 0
    if re.fullmatch(r"[+-]?[0-9]+", token) is None:
        raise _BadValue("invalid integer input")
    negative = token.startswith("-")
    digits = token.lstrip("+-").lstrip("0") or "0"
    limit = resolved.model["minimum"][1:] if negative else resolved.model["maximum"]
    limit = limit.lstrip("0") or "0"
    if len(digits) > len(limit) or len(digits) == len(limit) and digits > limit:
        raise _BadValue("integer input is outside the destination range", "range")
    return -int(digits) if negative else int(digits)


def _logical(text: str, context: ConversionContext) -> bool:
    if context.edit != "LIST":
        token = text.lstrip(" ")
        if token.startswith("."):
            token = token[1:]
        if not token or token[0] not in "TtFf":
            raise _BadValue(
                "logical field must begin with optional spaces, an optional period and "
                "T or F"
            )
        return token[0] in "Tt"
    token = text.strip(" \t\r\n")
    if re.fullmatch(r"\.?[TtFf][^ \t\r\n,;/]*", token) is None:
        raise _BadValue("logical input must begin with T, F, .T or .F")
    return token.lstrip(".")[0] in "Tt"


def _special(text: str, formatted: bool, width: int) -> int | None:
    token = text.lstrip(" ")
    if not formatted:
        token = token.strip(" \t\r\n")
    negative = token.startswith("-")
    unsigned = token[1:] if token[:1] in ("+", "-") else token
    if formatted:
        unsigned = unsigned.lstrip(" ")
    unsigned = unsigned.rstrip(" ").translate(_ASCII_UPPER)
    fraction_bits, exponent_bits = (23, 8) if width == 32 else (52, 11)
    base = (((1 << exponent_bits) - 1) << fraction_bits) | (
        int(negative) << (width - 1)
    )
    if unsigned in ("INF", "INFINITY"):
        return base
    if unsigned == "NAN":
        return base | (1 << (fraction_bits - 1))
    pattern = r"NAN\([A-Z0-9]*\).*" if formatted else r"NAN\([^ ,;/\t\r\n]*\)"
    if re.fullmatch(pattern, unsigned):
        return base | (1 << (fraction_bits - 1))
    return None


def _real(
    text: str,
    resolved: ResolvedType,
    context: ConversionContext,
    effective: RoundingMode,
) -> tuple[float, RealInfo]:
    width = resolved.storage_bits
    formatted = context.edit != "LIST"
    special_text = text
    if formatted and context.blank == "ZERO":
        special_text = text.lstrip(" ")
        if special_text[:1] in ("+", "-"):
            special_text = special_text[0] + special_text[1:].lstrip(" ")
        special_text = special_text.replace(" ", "0")
    special = _special(special_text, formatted, width)
    if special is not None:
        return value_from_bits(special, width), info(special, width, effective)
    if formatted:
        token = text.lstrip(" ")
        # Leading blanks following a sign are insignificant for this runtime.
        if token[:1] in ("+", "-"):
            token = token[0] + token[1:].lstrip(" ")
        token = re.sub(r"([EeDdQq]) *([+-]?) *", r"\1\2", token)
        token = token.replace(" ", "" if context.blank == "NULL" else "0")
        if token in ("", "+", "-"):
            rounded = round_digits("0", 0, False, width, effective)
            return rounded.value, rounded.info
    else:
        token = text.strip(" \t\r\n")
    decimal = "." if context.decimal == "POINT" else ","
    wrong_decimal = "," if decimal == "." else "."
    if wrong_decimal in token:
        raise _BadValue("input uses the wrong decimal symbol")
    pattern = (
        r"([+-]?)([0-9]*)(?:"
        + re.escape(decimal)
        + r"([0-9]*))?(?:(?:[EeDdQq]([+-]?[0-9]+))|([+-][0-9]+))?"
    )
    match = re.fullmatch(pattern, token)
    if match is None:
        raise _BadValue("invalid real input")
    sign, whole, fraction, marked_exponent, bare_exponent = match.groups()
    digits = whole + (fraction or "")
    if not digits and not formatted:
        raise _BadValue("real input requires at least one digit")
    exponent_text = marked_exponent or bare_exponent
    exponent = (
        _exponent(exponent_text)
        if exponent_text
        else -context.scale if formatted else 0
    )
    if formatted and fraction is None:
        exponent -= context.digits
    if (
        formatted
        and abs(exponent)
        > resolved.profile.conversion_policy["formatted_exponent_maximum"]
    ):
        raise _BadValue(
            "formatted exponent after scale and implied digits exceeds the measured "
            "four-digit range",
            "range",
        )
    if fraction is not None:
        exponent -= len(fraction)
    rounded = round_digits(digits or "0", exponent, sign == "-", width, effective)
    magnitude = int(rounded.info.bits, 16) & ((1 << (width - 1)) - 1)
    power = magnitude.bit_length() - 1
    promotions = resolved.profile.conversion_policy["subnormal_midpoint_promotions"][
        str(width)
    ]
    if rounded.subnormal_tie_carry and power in promotions:
        # Measured behavior of the named runtime, isolated from the exact
        # mathematical backend: a tie carrying to a subnormal power of two
        # is promoted to the smallest normal representation.
        bits = (int(sign == "-") << (width - 1)) | (1 << (23 if width == 32 else 52))
        return value_from_bits(bits, width), info(
            bits,
            width,
            effective,
            inexact=True,
            deviation="subnormal-midpoint-promotion",
        )
    return rounded.value, rounded.info


@dataclass(frozen=True, init=False)
class TextConverter:
    """Prepared conversion of isolated text values to one destination type.

    Construction validates the type, edit and profile before any text is consumed.
    Each convert call is independent. This service does not process record
    boundaries, list-directed separators, repetition or null values. Complex input
    here uses LIST; formatted complex statements are handled by FortranReader.

    Parameters
    ----------
    destination : DestinationType or ResolvedType
        Library-defined destination descriptor or already resolved model.
    profile : ProcessorProfile or None, optional
        Profile used to resolve a descriptor. None uses the default profile for a
        descriptor and the existing profile for a resolved type. An explicit
        profile must agree with a resolved destination.
    context : ConversionContext or None, optional
        Field controls; None selects list-directed conversion.

    Raises
    ------
    ValueError
        The edit is incompatible with the destination, or profiles disagree.
    UnsupportedFeatureError
        The destination has no supported text conversion policy.

    Attributes
    ----------
    type : ResolvedType
        Resolved destination model.
    context : ConversionContext
        Validated field controls.
    effective_rounding : RoundingMode
        Profile-resolved rounding, which may differ from the requested control.
    """

    type: ResolvedType
    context: ConversionContext
    effective_rounding: RoundingMode

    def __init__(
        self,
        destination: DestinationType | ResolvedType,
        *,
        profile: ProcessorProfile | None = None,
        context: ConversionContext | None = None,
    ) -> None:
        """Prepare a destination and field controls for repeated conversions.

        Parameters
        ----------
        destination : DestinationType or ResolvedType
            Library-defined destination descriptor or already resolved model.
        profile : ProcessorProfile or None, optional
            Profile used to resolve a descriptor. None uses the default profile for a
            descriptor and the existing profile for a resolved type. An explicit
            profile must agree with a resolved destination.
        context : ConversionContext or None, optional
            Field controls; None selects list-directed conversion.

        Raises
        ------
        ValueError
            The edit is incompatible with the destination, or profiles disagree.
        UnsupportedFeatureError
            The destination has no supported text conversion policy.
        """
        resolved = _resolve(destination, profile)
        context = ConversionContext() if context is None else context
        if not isinstance(context, ConversionContext):
            raise TypeError("context must be a ConversionContext")
        allowed = {
            "integer": ("LIST", "I", "G"),
            "real": ("LIST", "F", "E", "D", "EN", "ES", "G"),
            "logical": ("LIST", "L", "G"),
            "character": ("LIST", "A", "G"),
            "complex": ("LIST",),
        }
        if context.edit not in allowed[resolved.family]:
            raise ValueError("edit descriptor and destination type disagree")
        if resolved.kind not in resolved.profile.conversion_kinds(resolved.family):
            raise UnsupportedFeatureError(
                "this profile has no verified text conversion policy for the "
                "destination"
            )
        object.__setattr__(self, "type", resolved)
        object.__setattr__(self, "context", context)
        object.__setattr__(
            self,
            "effective_rounding",
            RoundingMode(
                resolved.profile.conversion_policy["rounding"][
                    cast(RoundingMode, context.rounding).value
                ]
            ),
        )

    def convert(
        self, text: str, *, path: DestinationPath | None = None
    ) -> ConversionResult:
        """Convert one isolated text field without reading or repositioning a source.

        Parameters
        ----------
        text : str
            Complete isolated field. LIST character input supplies already decoded
            contents, without Fortran quote processing. LIST complex input supplies
            the complete parenthesized pair. An explicit-width field must already
            have exactly the required length, including any source-layer padding.
        path : DestinationPath or None, optional
            Destination location to include in any conversion diagnostic.

        Returns
        -------
        ConversionResult
            Defined value and metadata on OK, or UNDEFINED and a diagnostic on ERROR.
            Lexical errors and values outside the destination range are conditions,
            not raised I/O exceptions.

        Raises
        ------
        TypeError
            text is not a string.
        ValueError
            The explicit field length or diagnostic path is invalid.
        """
        if type(text) is not str:
            raise TypeError("conversion input must be a string")
        if path is not None:
            validate_path(path)
        context, resolved = self.context, self.type
        if resolved.family == "complex":
            return _convert_complex(text, resolved, context, path)
        width = context.width
        if context.edit != "LIST":
            if width is None:
                width = resolved.length if resolved.family == "character" else len(text)
            if width == 0 and resolved.family != "character":
                raise ValueError("numeric input field width must be positive")
            if len(text) != width:
                raise ValueError(
                    "supply one complete isolated field of the declared width"
                )
        value: _DefinedValue
        try:
            if any(ord(char) > 255 for char in text):
                raise _BadValue(
                    "input cannot be represented in the profile's character units",
                    "representation",
                )
            if resolved.family == "integer":
                value = _integer(text, resolved, context)
            elif resolved.family == "logical":
                value = _logical(text, context)
            elif resolved.family == "real":
                value, representation = _real(
                    text, resolved, context, self.effective_rounding
                )
                return ConversionResult(IOCondition.OK, resolved, value, representation)
            elif context.edit in ("A", "G") and cast(int, width) > cast(
                int, resolved.length
            ):
                value = text[-resolved.length :] if resolved.length else ""
            else:
                value = text[: resolved.length].ljust(cast(int, resolved.length))
            return ConversionResult(IOCondition.OK, resolved, value)
        except _BadValue as error:
            return ConversionResult(
                IOCondition.ERROR,
                resolved,
                diagnostic=Diagnostic(
                    str(error),
                    path=path,
                    expected=resolved,
                    excerpt=text,
                    category=error.category,
                ),
            )


def convert_text(
    text: str,
    destination: DestinationType | ResolvedType,
    *,
    profile: ProcessorProfile | None = None,
    context: ConversionContext | None = None,
    path: DestinationPath | None = None,
) -> ConversionResult:
    """Convert an isolated text value using a newly prepared TextConverter.

    Parameters
    ----------
    text : str
        Complete field or isolated LIST value. LIST character contents are already
        decoded; LIST complex input includes its parentheses and separator.
    destination : DestinationType or ResolvedType
        Library-defined destination descriptor or already resolved model.
    profile : ProcessorProfile or None, optional
        Resolution profile. None uses the default for a descriptor and the existing
        profile for a resolved destination.
    context : ConversionContext or None, optional
        Field controls; None selects LIST. Explicit fields must have the required
        width before conversion, including any padding.
    path : DestinationPath or None, optional
        Destination location to include in diagnostics.

    Returns
    -------
    ConversionResult
        OK with a value and metadata, or ERROR with UNDEFINED and a diagnostic.

    Raises
    ------
    TypeError, ValueError
        An API argument, field width, edit/type combination or profile is invalid.
    UnsupportedFeatureError
        The destination has no supported text conversion policy.

    See Also
    --------
    TextConverter : Reuse preparation when converting multiple values.
    """
    return TextConverter(destination, profile=profile, context=context).convert(
        text, path=path
    )


def _convert_complex(
    text: str,
    resolved: ResolvedType,
    context: ConversionContext,
    path: DestinationPath | None,
) -> ConversionResult:
    token = text.strip(" \t\r\n")
    separator = ";" if context.decimal == "COMMA" else ","
    boundaries = []
    depth = 0
    if token.startswith("(") and token.endswith(")"):
        for index, char in enumerate(token[1:-1], 1):
            if char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
            elif char == separator and depth == 0:
                boundaries.append(index)
    if len(boundaries) != 1 or depth:
        return ConversionResult(
            IOCondition.ERROR,
            resolved,
            diagnostic=Diagnostic(
                "complex input requires a parenthesized pair of real values",
                path=path,
                expected=resolved,
                excerpt=text,
                category="complex-pair",
            ),
        )
    boundary = boundaries[0]
    parts = token[1:boundary], token[boundary + 1 : -1]
    converter = TextConverter(_component_type(resolved), context=context)
    converted = []
    for name, part in zip(("real", "imag"), parts):
        result = converter.convert(part, path=path)
        if result.condition is not IOCondition.OK:
            from dataclasses import replace

            return ConversionResult(
                IOCondition.ERROR,
                resolved,
                diagnostic=replace(
                    cast(Diagnostic, result.diagnostic),
                    expected=resolved,
                    component=cast(Literal["real", "imag"], name),
                ),
            )
        converted.append(result)
    return ConversionResult(
        IOCondition.OK,
        resolved,
        ComplexValue(
            cast(float | RealNaN, converted[0].value),
            cast(float | RealNaN, converted[1].value),
        ),
        complex=ComplexInfo(
            cast(RealInfo, converted[0].real), cast(RealInfo, converted[1].real)
        ),
    )


def round_decimal(
    significand: int,
    exponent: int,
    destination: DestinationType | ResolvedType,
    *,
    rounding: RoundingMode | str = RoundingMode.NEAREST,
    negative_zero: bool = False,
    profile: ProcessorProfile | None = None,
) -> ConversionResult:
    """Round an exact decimal number to a supported binary real model.

    The mathematical input is significand * 10**exponent. This service follows the
    requested mathematical rounding mode; text conversion separately follows the
    profile's measured I/O behavior. No compiler or input stream is involved.

    Parameters
    ----------
    significand : int
        Exact signed integer coefficient, excluding bool.
    exponent : int
        Exact power of ten, excluding bool.
    destination : DestinationType or ResolvedType
        Supported real destination model, such as Real() or DoublePrecision().
    rounding : RoundingMode or str, default RoundingMode.NEAREST
        Explicit mathematical mode. PROCESSOR_DEFINED is not accepted here.
    negative_zero : bool, default False
        Preserve a negative sign for a zero significand. True requires a zero
        significand; nonzero inputs derive their sign from the coefficient.
    profile : ProcessorProfile or None, optional
        Resolution profile. None uses the default for a descriptor and the existing
        profile for a resolved destination.

    Returns
    -------
    ConversionResult
        OK with the rounded value and RealInfo. Overflow may produce infinity
        with flags; it does not by itself produce an ERROR condition here.

    Raises
    ------
    TypeError
        Integer arguments are not integers, negative_zero is not bool, or the
        destination is not real.
    ValueError
        The rounding mode, negative-zero request or profile combination is invalid.
    UnsupportedFeatureError
        The real model has no supported exact carrier.
    """
    if type(significand) is not int or type(exponent) is not int:
        raise TypeError("significand and exponent must be integers, excluding bool")
    if type(negative_zero) is not bool or negative_zero and significand != 0:
        raise ValueError("negative_zero applies only to a zero significand")
    resolved = _resolve(destination, profile)
    if resolved.family != "real":
        raise TypeError("round_decimal requires a real destination")
    rounding = mode(rounding)
    if rounding is RoundingMode.PROCESSOR_DEFINED:
        raise ValueError("select an explicit mathematical rounding mode")
    rounded = round_digits(
        int_to_digits(abs(significand)),
        exponent,
        significand < 0 or negative_zero,
        resolved.storage_bits,
        rounding,
    )
    return ConversionResult(IOCondition.OK, resolved, rounded.value, rounded.info)
