"""Exact primitive decoding for the verified sequential binary representation."""

from dataclasses import dataclass

from ._real import RealClass, RealNaN, classification, info, value_from_bits
from ._complex import ComplexInfo, ComplexValue
from .conversion import ConversionResult, _resolve
from .errors import UnsupportedFeatureError
from .results import DestinationPath, Diagnostic, IOCondition, validate_path
from ._execution import _Statement, _Stop
from .types import DestinationType, ResolvedType, _component_type
from .profiles import ProcessorProfile


@dataclass(frozen=True, init=False)
class BinaryConverter:
    """Decode one complete primitive from bytes, without rounding or text parsing."""

    type: ResolvedType
    byte_count: int

    def __init__(self, destination: DestinationType | ResolvedType, *, profile: ProcessorProfile | None = None) -> None:
        resolved = _resolve(destination, profile)
        if resolved.kind not in resolved.profile.binary_kinds(resolved.family):
            raise UnsupportedFeatureError("this profile has no verified binary representation for the destination")
        object.__setattr__(self, "type", resolved)
        object.__setattr__(self, "byte_count", resolved.storage_bits // 8)

    def convert(self, data: bytes, *, path: DestinationPath | None = None) -> ConversionResult:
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
            return ConversionResult(IOCondition.OK, destination, ComplexValue(real.value, imag.value),
                                    complex=ComplexInfo(real.real, imag.real))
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
                return ConversionResult(IOCondition.ERROR, destination, diagnostic=Diagnostic(
                    "logical bytes are outside the profile's canonical true/false representations",
                    path=path, expected=destination, excerpt=data[:128].hex().upper(), category="representation"))
        else:
            bits = int.from_bytes(data, order)
            width = destination.storage_bits
            encoded = f"{bits:0{width // 4}X}"
            value = (RealNaN(encoded) if classification(bits, width) is RealClass.NAN else
                     value_from_bits(bits, width))
            return ConversionResult(IOCondition.OK, destination, value, info(bits, width, None))
        return ConversionResult(IOCondition.OK, destination, value)


def execute_unformatted(source, plan):
    statement = _Statement(source, plan, converter=BinaryConverter)
    converters = {descriptor: BinaryConverter(resolved) for descriptor, resolved in statement.types.items()}

    def transfer():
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
                    payload.append(event.data)
                statement.convert(converter, b"".join(payload), position)
                statement.component = None
            else:
                event = source.take(converter.byte_count)
                if event.condition is not IOCondition.OK:
                    raise _Stop(event.condition, event.diagnostic)
                statement.convert(converter, event.data, event.start or position)
            pending = statement.next_destination()
        event = source.finish_record()
        if event.condition is not IOCondition.OK:
            raise _Stop(event.condition, event.diagnostic)
        return False

    return statement.run(transfer)
