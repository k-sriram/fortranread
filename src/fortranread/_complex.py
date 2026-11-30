"""Exact complex carriers and independent component representation metadata."""

from dataclasses import dataclass

from ._real import RealInfo, RealNaN, representation_bits


@dataclass(frozen=True)
class ComplexValue:
    """A complex destination value with independently preserved real components.

    Parameters
    ----------
    real : float or RealNaN
        Real component. Integers are not implicitly converted.
    imag : float or RealNaN
        Imaginary component. Integers are not implicitly converted.

    Notes
    -----
    This carrier is independent of a destination kind. Resolving or assigning it
    checks that both components fit the selected real model exactly. Use
    as_complex only when a Python complex is needed.
    """

    real: float | RealNaN
    imag: float | RealNaN

    def __post_init__(self) -> None:
        """Require each component to be a float or an exact RealNaN."""
        if any(
            type(part) is not float and not isinstance(part, RealNaN)
            for part in (self.real, self.imag)
        ):
            raise TypeError("complex components must be floats or exact RealNaN values")

    def as_complex(self) -> complex:
        """Return a Python complex using the two components.

        Converting RealNaN components may quiet signaling NaNs or change payloads.
        The exact components in this object remain unchanged.
        """
        return complex(
            self.real.as_float() if isinstance(self.real, RealNaN) else self.real,
            self.imag.as_float() if isinstance(self.imag, RealNaN) else self.imag,
        )


@dataclass(frozen=True)
class ComplexInfo:
    """Immutable conversion metadata for both components of a complex value.

    Parameters
    ----------
    real : RealInfo
        Real component's representation, rounding and conversion flags.
    imag : RealInfo
        Imaginary component's independent representation and conversion flags.
        Both components must have the same storage width.
    """

    real: RealInfo
    imag: RealInfo

    def __post_init__(self) -> None:
        """Require RealInfo components with equal representation widths."""
        if not isinstance(self.real, RealInfo) or not isinstance(self.imag, RealInfo):
            raise TypeError("complex metadata requires two RealInfo values")
        if len(self.real.bits) != len(self.imag.bits):
            raise ValueError(
                "complex components must have the same representation width"
            )


def _validate_metadata(value: ComplexValue, metadata: ComplexInfo, width: int) -> None:
    if not isinstance(metadata, ComplexInfo):
        raise TypeError("complex representation metadata must be ComplexInfo")
    for part, details in [(value.real, metadata.real), (value.imag, metadata.imag)]:
        if (
            len(details.bits) * 4 != width
            or representation_bits(part, width) != details.bits
        ):
            raise ValueError("complex value and component representation disagree")
