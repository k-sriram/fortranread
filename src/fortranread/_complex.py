"""Exact complex carriers and independent component representation metadata."""

from dataclasses import dataclass

from ._real import RealInfo, RealNaN, representation_bits


@dataclass(frozen=True)
class ComplexValue:
    """One complex value with independently preserved float/NaN components.

    This is a value carrier, not a destination descriptor. Both components are
    required; exact target-kind validation belongs to the resolved declaration.
    """

    real: float | RealNaN
    imag: float | RealNaN

    def __post_init__(self) -> None:
        if any(type(part) is not float and not isinstance(part, RealNaN) for part in (self.real, self.imag)):
            raise TypeError("complex components must be floats or exact RealNaN values")

    def as_complex(self) -> complex:
        """Explicitly allow Python complex conversion, including possible NaN quieting."""
        return complex(self.real.as_float() if isinstance(self.real, RealNaN) else self.real,
                       self.imag.as_float() if isinstance(self.imag, RealNaN) else self.imag)


@dataclass(frozen=True)
class ComplexInfo:
    """Representation and conversion observations for real then imaginary parts."""

    real: RealInfo
    imag: RealInfo

    def __post_init__(self) -> None:
        if not isinstance(self.real, RealInfo) or not isinstance(self.imag, RealInfo):
            raise TypeError("complex metadata requires two RealInfo values")
        if len(self.real.bits) != len(self.imag.bits):
            raise ValueError("complex components must have the same representation width")


def _validate_metadata(value: ComplexValue, metadata: ComplexInfo, width: int) -> None:
    if not isinstance(metadata, ComplexInfo):
        raise TypeError("complex representation metadata must be ComplexInfo")
    for part, details in [(value.real, metadata.real), (value.imag, metadata.imag)]:
        if len(details.bits) * 4 != width or representation_bits(part, width) != details.bits:
            raise ValueError("complex value and component representation disagree")
