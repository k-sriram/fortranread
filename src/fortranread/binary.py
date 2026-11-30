"""Exact primitive decoding for the verified sequential binary representation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import cast

from ._complex import ComplexInfo, ComplexValue
from ._execution import _Statement, _Stop
from ._real import RealClass, RealInfo, RealNaN, classification, info, value_from_bits
from .conversion import ConversionResult, _resolve
from .errors import UnsupportedFeatureError
from .plans import ReadPlan
from .profiles import ProcessorProfile
from .results import DestinationPath, Diagnostic, IOCondition, ReadResult, validate_path
from .types import DestinationType, ResolvedType, _component_type
from .typing import _DefinedValue
from .unformatted import UnformattedSource


@dataclass(frozen=True, init=False)
class BinaryConverter:
    """Decode complete primitive values without text parsing or rounding.

    The converter accepts payload bytes only; sequential-unformatted record
    markers are the source layer's responsibility. Real and complex NaNs retain
    their exact representation through RealNaN. Logical input accepts only the
    profile's canonical true and false encodings.

    Parameters
    ----------
    destination : DestinationType or ResolvedType
        Library-defined descriptor or already resolved primitive model.
    profile : ProcessorProfile or None, optional
        Resolution profile. None uses the default for a descriptor and the existing
        profile for a resolved destination. An explicit profile must agree with
        the resolved destination.

    Raises
    ------
    ValueError
        An explicit profile disagrees with the resolved destination.
    UnsupportedFeatureError
        The kind has no supported binary conversion policy.

    Attributes
    ----------
    type : ResolvedType
        Resolved destination model.
    byte_count : int
        Exact number of payload bytes required per conversion.
    """

    type: ResolvedType
    byte_count: int

    def __init__(
        self,
        destination: DestinationType | ResolvedType,
        *,
        profile: ProcessorProfile | None = None,
    ) -> None:
        """Prepare a primitive destination for binary conversion.

        Parameters
        ----------
        destination : DestinationType or ResolvedType
            Library-defined descriptor or already resolved primitive model.
        profile : ProcessorProfile or None, optional
            Resolution profile. None uses the default for a descriptor and the existing
            profile for a resolved destination. An explicit profile must agree with
            the resolved destination.

        Raises
        ------
        ValueError
            An explicit profile disagrees with the resolved destination.
        UnsupportedFeatureError
            The kind has no supported binary conversion policy.
        """
        resolved = _resolve(destination, profile)
        if resolved.kind not in resolved.profile.binary_kinds(resolved.family):
            raise UnsupportedFeatureError(
                "this profile has no verified binary representation for the destination"
            )
        object.__setattr__(self, "type", resolved)
        object.__setattr__(self, "byte_count", resolved.storage_bits // 8)

    def convert(
        self, data: bytes, *, path: DestinationPath | None = None
    ) -> ConversionResult:
        """Decode one complete primitive payload according to the profile.

        Parameters
        ----------
        data : bytes
            Exactly byte_count payload bytes, without record markers.
        path : DestinationPath or None, optional
            Destination location to include in any diagnostic.

        Returns
        -------
        ConversionResult
            OK with an exact carrier and any component metadata. Invalid logical
            encodings return ERROR with UNDEFINED and a diagnostic. Real metadata
            has rounding=None because no numeric rounding takes place.

        Raises
        ------
        TypeError
            data is not bytes.
        ValueError
            The byte count or diagnostic path is invalid.
        """
        if type(data) is not bytes:
            raise TypeError("binary conversion needs immutable bytes")
        if len(data) != self.byte_count:
            raise ValueError("supply one complete primitive of the declared byte size")
        if path is not None:
            validate_path(path)
        destination = self.type
        order = destination.profile.binary_policy["byte_order"]
        if destination.family == "complex":
            converter = BinaryConverter(_component_type(destination))
            size = converter.byte_count
            real = converter.convert(data[:size], path=path)
            imag = converter.convert(data[size:], path=path)
            return ConversionResult(
                IOCondition.OK,
                destination,
                ComplexValue(
                    cast(float | RealNaN, real.value), cast(float | RealNaN, imag.value)
                ),
                complex=ComplexInfo(
                    cast(RealInfo, real.real), cast(RealInfo, imag.real)
                ),
            )
        value: _DefinedValue
        if destination.family == "integer":
            value = int.from_bytes(data, order, signed=True)
        elif destination.family == "character":
            value = data.decode("latin-1")
        elif destination.family == "logical":
            model = destination.model
            if data == bytes.fromhex(model["true_hex"]):
                value = True
            elif data == bytes.fromhex(model["false_hex"]):
                value = False
            else:
                return ConversionResult(
                    IOCondition.ERROR,
                    destination,
                    diagnostic=Diagnostic(
                        "logical bytes are outside the profile's canonical true/false "
                        "representations",
                        path=path,
                        expected=destination,
                        excerpt=data[:128].hex().upper(),
                        category="representation",
                    ),
                )
        else:
            bits = int.from_bytes(data, order)
            width = destination.storage_bits
            encoded = f"{bits:0{width // 4}X}"
            value = (
                RealNaN(encoded)
                if classification(bits, width) is RealClass.NAN
                else value_from_bits(bits, width)
            )
            return ConversionResult(
                IOCondition.OK, destination, value, info(bits, width, None)
            )
        return ConversionResult(IOCondition.OK, destination, value)


def execute_unformatted(source: UnformattedSource, plan: ReadPlan) -> ReadResult:
    """Execute one unformatted READ for the reader facade.

    This internal engine transfers a plan through one logical record and finishes
    its advancing record effects. Use FortranReader for the supported statement
    interface.

    Parameters
    ----------
    source : UnformattedSource
        Connected source supplying the profile's binary framing behavior.
    plan : ReadPlan
        Input list, including any lazily evaluated dependent repeats.

    Returns
    -------
    ReadResult
        Completed statement values, condition and resulting source position.
        Ordinary I/O conditions are returned; Python-level failures propagate.
    """
    statement = _Statement(source, plan, converter=BinaryConverter)
    converters = {
        descriptor: BinaryConverter(resolved)
        for descriptor, resolved in statement.types.items()
    }

    def transfer() -> bool:
        pending = statement.next_destination()
        statement.record()  # Even a zero-size effective list consumes one record.
        while pending is not None:
            converter = converters[pending.type.declaration]
            position = source.position
            if pending.type.family == "complex":
                component_size = pending.type.model["component_storage_bits"] // 8
                payload = []
                for component in ("real", "imag"):
                    statement.component = component
                    event = source.take(component_size)
                    if event.condition is not IOCondition.OK:
                        raise _Stop(event.condition, event.diagnostic)
                    payload.append(cast(bytes, event.data))
                statement.convert(converter, b"".join(payload), position)
                statement.component = None
            else:
                event = source.take(converter.byte_count)
                if event.condition is not IOCondition.OK:
                    raise _Stop(event.condition, event.diagnostic)
                statement.convert(
                    converter, cast(bytes, event.data), event.start or position
                )
            pending = statement.next_destination()
        event = source.finish_record()
        if event.condition is not IOCondition.OK:
            raise _Stop(event.condition, event.diagnostic)
        return False

    return statement.run(transfer)
