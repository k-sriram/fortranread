"""Explicit destination declarations and validation of existing target values."""

from __future__ import annotations

import math
import struct
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, TypeAlias, cast

from ._complex import ComplexValue
from ._real import RealNaN
from ._sentinels import is_marker
from .errors import UnsupportedFeatureError
from .profiles import ProcessorProfile, real_layout
from .typing import ScalarValue


@dataclass(frozen=True)
class ResolvedType:
    """Bind a destination declaration to one profile's exact value model.

    Parameters
    ----------
    declaration : DestinationType
        Original immutable descriptor.
    profile : ProcessorProfile
        Profile supplying the declaration's kind and representation.
    family : str
        Resolved family: integer, real, logical, character or complex.
    kind : int
        Explicit kind, agreeing with the declaration and profile defaults.
    length : int, optional
        Character length; None for other families.

    Notes
    -----
    Usually obtained with descriptor.resolve(profile). Manual construction must
    agree with that resolution. Invalid combinations raise TypeError or ValueError;
    unsupported exact models raise UnsupportedFeatureError.
    """

    declaration: "DestinationType"
    profile: ProcessorProfile
    family: str
    kind: int
    length: int | None = None

    def __post_init__(self) -> None:
        """Validate declaration/profile agreement and exact value-carrier support."""
        require_descriptor(self.declaration)
        declaration = cast(_Descriptor, self.declaration)
        if not isinstance(self.profile, ProcessorProfile):
            raise TypeError("profile must be a ProcessorProfile")
        family = _FAMILIES[type(self.declaration)]
        expected_kind = (
            self.profile.catalogue["double_precision"]
            if isinstance(declaration, DoublePrecision)
            else (
                declaration.kind
                if declaration.kind is not None
                else self.profile.catalogue.get(f"default_{family}")
            )
        )
        expected_length = (
            cast(Character, declaration).length if family == "character" else None
        )
        if (self.family, self.kind, self.length) != (
            family,
            expected_kind,
            expected_length,
        ) or type(self.kind) is not int:
            raise ValueError("resolved type disagrees with its declaration")
        if self.length is not None and type(self.length) is not int:
            raise ValueError("resolved character length must be an integer")
        if self.kind not in self.profile.declaration_kinds(family):
            raise UnsupportedFeatureError(
                f"no exact value contract for {family} kind {self.kind}"
            )

    @property
    def model(self) -> Mapping[str, Any]:
        """Immutable model for this type, including any complex component layout."""
        return self.profile.model(self.family, self.kind)

    @property
    def storage_bits(self) -> int:
        """Total storage in bits, including character units and complex components."""
        if self.family == "character":
            return cast(int, self.model["unit_bits"]) * cast(int, self.length)
        return cast(int, self.model["storage_bits"])

    def validate_initial(self, value: ScalarValue) -> ScalarValue:
        """Validate an already stored value without parsing or rounding it.

        Parameters
        ----------
        value : ScalarValue
            Defined carrier, UNCHANGED or UNDEFINED. Character values need exact length;
            real/complex components must fit the target representation exactly.

        Returns
        -------
        ScalarValue
            Valid carrier or unchanged state marker. An exact integer supplied for a
            real destination is returned as a Python float after exactness checks.

        Raises
        ------
        TypeError
            The Python carrier does not match the destination family.
        ValueError
            Range, length, units or exact representation do not fit the destination.
        UnsupportedFeatureError
            The host cannot supply the required IEEE binary64 float carrier.
        """
        if is_marker(value):
            return value
        if self.family == "integer":
            if type(value) is not int:
                raise TypeError(
                    "integer initial value must be a Python integer (excluding bool)"
                )
            if not int(self.model["minimum"]) <= value <= int(self.model["maximum"]):
                raise ValueError(f"initial integer is outside kind {self.kind}'s range")
        elif self.family == "logical":
            if type(value) is not bool:
                raise TypeError("logical initial value must be a Python bool")
        elif self.family == "complex":
            if not isinstance(value, ComplexValue):
                raise TypeError(
                    "complex initial value must be ComplexValue or a whole-destination "
                    "marker"
                )
            component = _component_type(self)
            component.validate_initial(value.real)
            component.validate_initial(value.imag)
        elif self.family == "character":
            if type(value) is not str:
                raise TypeError("character initial value must be a string")
            if len(value) != self.length or any(ord(char) > 255 for char in value):
                raise ValueError(
                    "initial character value must have the exact length in Latin-1 "
                    "units"
                )
        else:
            if isinstance(value, RealNaN):
                if value.storage_bits != self.storage_bits:
                    raise ValueError(
                        "initial NaN does not match the target real representation"
                    )
                return value
            if type(value) not in (int, float):
                raise TypeError(
                    "real initial value must be a Python int/float or RealNaN "
                    "(excluding bool)"
                )
            if (
                sys.float_info.radix,
                sys.float_info.mant_dig,
                sys.float_info.max_exp,
            ) != (2, 53, 1024):
                raise UnsupportedFeatureError(
                    "real carriers require an IEEE binary64 Python float"
                )
            try:
                converted = float(cast(int | float, value))
                if isinstance(value, int) and (
                    not math.isfinite(converted) or int(converted) != value
                ):
                    raise ValueError(
                        "initial integer is not exactly representable as a real"
                    )
                if real_layout(self.model) == "binary32":
                    expanded = struct.unpack(">f", struct.pack(">f", converted))[0]
                    if struct.pack(">d", expanded) != struct.pack(">d", converted):
                        raise ValueError(
                            "initial real is not exactly representable in binary32"
                        )
            except OverflowError as error:
                raise ValueError("initial real is out of range") from error
            return converted
        return value


class DestinationType:
    """Common annotation base for the library's Fortran destination descriptors.

    Use Integer, Real, DoublePrecision, Logical, Character or Complex instances.
    This base is not a custom-descriptor extension hook: user subclasses are
    rejected by read plans and resolution. Python scalar classes do not declare
    Fortran destinations.
    """

    def resolve(self, profile: ProcessorProfile) -> ResolvedType:
        """Resolve this declaration against a measured processor profile.

        Parameters
        ----------
        profile : ProcessorProfile
            Supplies default kinds, exact models and supported value representations.

        Returns
        -------
        ResolvedType
            Immutable declaration/profile binding with family, kind and character
            length.

        Raises
        ------
        TypeError
            The declaration or profile is not a supported library object.
        UnsupportedFeatureError
            No exact value-carrier contract exists for the selected family/kind.

        Notes
        -----
        Successful resolution does not establish text or binary input-engine support.
        """
        if type(self) not in _DESCRIPTORS:
            raise TypeError("use a library destination descriptor")
        if not isinstance(profile, ProcessorProfile):
            raise TypeError("profile must be a ProcessorProfile")
        family = _FAMILIES[type(self)]
        declaration = cast(_Descriptor, self)
        if isinstance(declaration, DoublePrecision):
            kind = profile.catalogue["double_precision"]
        else:
            kind = (
                declaration.kind
                if declaration.kind is not None
                else profile.catalogue.get(f"default_{family}")
            )
        if kind not in profile.declaration_kinds(family):
            raise UnsupportedFeatureError(
                f"{profile.id}: no exact value contract for {family} kind {kind}"
            )
        return ResolvedType(
            self,
            profile,
            family,
            kind,
            declaration.length if isinstance(declaration, Character) else None,
        )


def _kind(kind: int | None) -> None:
    if kind is not None and (type(kind) is not int or kind <= 0):
        raise ValueError("kind must be a positive integer or None")


@dataclass(frozen=True)
class Integer(DestinationType):
    """Declare one Fortran integer destination.

    Parameters
    ----------
    kind : int, optional
        Positive processor kind identifier. None selects the profile's default
        integer kind. Kind identifiers are not universal byte counts.

    Notes
    -----
    Defined values use Python int values, excluding bool.
    Resolution checks exact value-carrier support;
    an available measured kind does not by itself establish input-engine support.
    The descriptor is immutable and can be reused across statements. Invalid
    kind arguments raise ValueError; unsupported resolved kinds raise
    UnsupportedFeatureError when resolved against a profile.
    """

    kind: int | None = None

    def __post_init__(self) -> None:
        """Validate that kind is None or a positive integer, excluding bool."""
        _kind(self.kind)


@dataclass(frozen=True)
class Real(DestinationType):
    """Declare one Fortran real destination.

    Parameters
    ----------
    kind : int, optional
        Positive processor kind identifier. None selects the profile's default
        real kind. Kind identifiers are not universal byte counts.

    Notes
    -----
    Defined values use Python floats or exact RealNaN values.
    Resolution checks exact value-carrier support;
    an available measured kind does not by itself establish input-engine support.
    The descriptor is immutable and can be reused across statements. Invalid
    kind arguments raise ValueError; unsupported resolved kinds raise
    UnsupportedFeatureError when resolved against a profile.
    """

    kind: int | None = None

    def __post_init__(self) -> None:
        """Validate that kind is None or a positive integer, excluding bool."""
        _kind(self.kind)


@dataclass(frozen=True)
class Complex(DestinationType):
    """Declare one Fortran complex destination.

    Parameters
    ----------
    kind : int, optional
        Positive processor kind identifier. None selects the profile's default
        complex kind. Kind identifiers are not universal byte counts.

    Notes
    -----
    Defined values use ComplexValue objects with independently preserved components.
    Resolution checks exact value-carrier support;
    an available measured kind does not by itself establish input-engine support.
    The descriptor is immutable and can be reused across statements. Invalid
    kind arguments raise ValueError; unsupported resolved kinds raise
    UnsupportedFeatureError when resolved against a profile.
    """

    kind: int | None = None

    def __post_init__(self) -> None:
        """Validate that kind is None or a positive integer, excluding bool."""
        _kind(self.kind)


@dataclass(frozen=True)
class DoublePrecision(DestinationType):
    """Declare a Fortran DOUBLE PRECISION real destination.

    The profile selects its double-precision kind; this declaration takes no kind
    argument and does not assume a universal storage size. Values use the same
    carriers and exact initial-value rules as Real. Resolution can reject a
    profile without a supported exact representation.
    """

    pass


@dataclass(frozen=True)
class Logical(DestinationType):
    """Declare one Fortran logical destination.

    Parameters
    ----------
    kind : int, optional
        Positive processor kind identifier. None selects the profile's default
        logical kind. Kind identifiers are not universal byte counts.

    Notes
    -----
    Defined values use Python bool values.
    Resolution checks exact value-carrier support;
    an available measured kind does not by itself establish input-engine support.
    The descriptor is immutable and can be reused across statements. Invalid
    kind arguments raise ValueError; unsupported resolved kinds raise
    UnsupportedFeatureError when resolved against a profile.
    """

    kind: int | None = None

    def __post_init__(self) -> None:
        """Validate that kind is None or a positive integer, excluding bool."""
        _kind(self.kind)


@dataclass(frozen=True)
class Character(DestinationType):
    """Declare one fixed-length Fortran character destination.

    Parameters
    ----------
    length : int
        Nonnegative number of character units, excluding bool. Zero length is valid.
    kind : int, optional
        Positive processor character-kind identifier, or the default when None.

    Notes
    -----
    The implemented representation uses Latin-1 units. Input editing can pad or
    truncate a value; supplied initial values must already have the exact length
    and supported units. Construction rejects invalid length/kind values with
    ValueError; resolution rejects unsupported kinds with UnsupportedFeatureError.
    """

    length: int
    kind: int | None = None

    def __post_init__(self) -> None:
        """Validate the kind and nonnegative character length."""
        _kind(self.kind)
        if type(self.length) is not int or self.length < 0:
            raise ValueError("character length must be a nonnegative integer")


_DESCRIPTORS = (Integer, Real, DoublePrecision, Logical, Character, Complex)
_FAMILIES = {
    Integer: "integer",
    Real: "real",
    DoublePrecision: "real",
    Logical: "logical",
    Character: "character",
    Complex: "complex",
}


def require_descriptor(value: Any) -> DestinationType:
    """Validate and return an exact library destination descriptor.

    This internal guard accepts supported descriptor classes, excluding Python
    scalar classes and user-defined descriptor subclasses.

    Parameters
    ----------
    value : Any
        Object to check as a Fortran destination declaration.

    Returns
    -------
    DestinationType
        The same descriptor instance.

    Raises
    ------
    TypeError
        value is not an exact supported library descriptor instance.
    """
    if type(value) not in _DESCRIPTORS:
        raise TypeError(
            "destination must be a library Integer, Real, DoublePrecision, Logical, "
            "Character or Complex instance"
        )
    return cast(DestinationType, value)


def _component_type(resolved: ResolvedType) -> ResolvedType:
    return Real(resolved.model["component_kind"]).resolve(resolved.profile)


_Descriptor: TypeAlias = (
    Integer | Real | DoublePrecision | Logical | Character | Complex
)
