"""Explicit destination declarations and validation of existing target values."""

from dataclasses import dataclass
import math
import struct
import sys
from collections.abc import Mapping
from typing import Any

from ._sentinels import is_marker
from .typing import ScalarValue
from ._real import RealNaN
from ._complex import ComplexValue
from .errors import UnsupportedFeatureError
from .profiles import ProcessorProfile, real_layout


@dataclass(frozen=True)
class ResolvedType:
    declaration: "DestinationType"
    profile: ProcessorProfile
    family: str
    kind: int
    length: int | None = None

    def __post_init__(self) -> None:
        require_descriptor(self.declaration)
        if not isinstance(self.profile, ProcessorProfile):
            raise TypeError("profile must be a ProcessorProfile")
        family = _FAMILIES[type(self.declaration)]
        expected_kind = (self.profile.catalogue["double_precision"] if type(self.declaration) is DoublePrecision
                         else self.declaration.kind if self.declaration.kind is not None
                         else self.profile.catalogue.get(f"default_{family}"))
        expected_length = self.declaration.length if family == "character" else None
        if (self.family, self.kind, self.length) != (family, expected_kind, expected_length) or type(self.kind) is not int:
            raise ValueError("resolved type disagrees with its declaration")
        if self.length is not None and type(self.length) is not int:
            raise ValueError("resolved character length must be an integer")
        if self.kind not in self.profile.declaration_kinds(family):
            raise UnsupportedFeatureError(f"no exact value contract for {family} kind {self.kind}")

    @property
    def model(self) -> Mapping[str, Any]:
        return self.profile.model(self.family, self.kind)

    @property
    def storage_bits(self) -> int:
        if self.family == "character":
            return self.model["unit_bits"] * self.length
        return self.model["storage_bits"]

    def validate_initial(self, value: ScalarValue) -> ScalarValue:
        """Validate a stored value; never round, pad, truncate or parse it."""
        if is_marker(value):
            return value
        if self.family == "integer":
            if type(value) is not int:
                raise TypeError("integer initial value must be a Python integer (excluding bool)")
            if not int(self.model["minimum"]) <= value <= int(self.model["maximum"]):
                raise ValueError(f"initial integer is outside kind {self.kind}'s range")
        elif self.family == "logical":
            if type(value) is not bool:
                raise TypeError("logical initial value must be a Python bool")
        elif self.family == "complex":
            if not isinstance(value, ComplexValue):
                raise TypeError("complex initial value must be ComplexValue or a whole-destination marker")
            component = _component_type(self)
            component.validate_initial(value.real)
            component.validate_initial(value.imag)
        elif self.family == "character":
            if type(value) is not str:
                raise TypeError("character initial value must be a string")
            if len(value) != self.length or any(ord(char) > 255 for char in value):
                raise ValueError("initial character value must have the exact length in Latin-1 units")
        else:
            if isinstance(value, RealNaN):
                if value.storage_bits != self.storage_bits:
                    raise ValueError("initial NaN does not match the target real representation")
                return value
            if type(value) not in (int, float):
                raise TypeError("real initial value must be a Python int/float or RealNaN (excluding bool)")
            if (sys.float_info.radix, sys.float_info.mant_dig, sys.float_info.max_exp) != (2, 53, 1024):
                raise UnsupportedFeatureError("real carriers require an IEEE binary64 Python float")
            try:
                converted = float(value)
                if type(value) is int and (not math.isfinite(converted) or int(converted) != value):
                    raise ValueError("initial integer is not exactly representable as a real")
                if real_layout(self.model) == "binary32":
                    expanded = struct.unpack(">f", struct.pack(">f", converted))[0]
                    if struct.pack(">d", expanded) != struct.pack(">d", converted):
                        raise ValueError("initial real is not exactly representable in binary32")
            except OverflowError as error:
                raise ValueError("initial real is out of range") from error
            return converted
        return value


class DestinationType:
    """Base for library-owned declarations; user subclasses are not accepted."""

    def resolve(self, profile: ProcessorProfile) -> ResolvedType:
        if type(self) not in _DESCRIPTORS:
            raise TypeError("use a library destination descriptor")
        if not isinstance(profile, ProcessorProfile):
            raise TypeError("profile must be a ProcessorProfile")
        family = _FAMILIES[type(self)]
        if type(self) is DoublePrecision:
            kind = profile.catalogue["double_precision"]
        else:
            kind = self.kind if self.kind is not None else profile.catalogue.get(f"default_{family}")
        if kind not in profile.declaration_kinds(family):
            raise UnsupportedFeatureError(f"{profile.id}: no exact value contract for {family} kind {kind}")
        return ResolvedType(self, profile, family, kind, self.length if type(self) is Character else None)


def _kind(kind: int | None) -> None:
    if kind is not None and (type(kind) is not int or kind <= 0):
        raise ValueError("kind must be a positive integer or None")


@dataclass(frozen=True)
class Integer(DestinationType):
    kind: int | None = None

    def __post_init__(self) -> None:
        _kind(self.kind)


@dataclass(frozen=True)
class Real(DestinationType):
    kind: int | None = None

    def __post_init__(self) -> None:
        _kind(self.kind)


@dataclass(frozen=True)
class Complex(DestinationType):
    kind: int | None = None

    def __post_init__(self) -> None:
        _kind(self.kind)


@dataclass(frozen=True)
class DoublePrecision(DestinationType):
    pass


@dataclass(frozen=True)
class Logical(DestinationType):
    kind: int | None = None

    def __post_init__(self) -> None:
        _kind(self.kind)


@dataclass(frozen=True)
class Character(DestinationType):
    length: int
    kind: int | None = None

    def __post_init__(self) -> None:
        _kind(self.kind)
        if type(self.length) is not int or self.length < 0:
            raise ValueError("character length must be a nonnegative integer")


_DESCRIPTORS = (Integer, Real, DoublePrecision, Logical, Character, Complex)
_FAMILIES = {Integer: "integer", Real: "real", DoublePrecision: "real",
             Logical: "logical", Character: "character", Complex: "complex"}


def require_descriptor(value: Any) -> DestinationType:
    if type(value) not in _DESCRIPTORS:
        raise TypeError("destination must be a library Integer, Real, DoublePrecision, Logical, Character or Complex instance")
    return value


def _component_type(resolved: ResolvedType) -> ResolvedType:
    return Real(resolved.model["component_kind"]).resolve(resolved.profile)
