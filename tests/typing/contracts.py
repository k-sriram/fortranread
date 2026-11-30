"""Static consumer contracts for the lower-level supported interfaces.

This file is analyzed by tools/check_typing.py; it is not a pytest test module.
"""

from io import BytesIO, StringIO
from typing import Literal, assert_type

from fortranread import (
    UNCHANGED,
    UNDEFINED,
    AssignmentState,
    BinaryConverter,
    BinaryStream,
    Character,
    Complex,
    ComplexInfo,
    ComplexValue,
    ConnectionModes,
    ConversionContext,
    ConversionResult,
    DefinitionState,
    DestinationPath,
    DestinationResult,
    DestinationType,
    Diagnostic,
    DoublePrecision,
    EndfileState,
    Field,
    FilePosition,
    Format,
    FormattedSource,
    FortranReader,
    FortranReadError,
    GroupResult,
    InitialValue,
    Integer,
    IOCondition,
    Logical,
    PendingDestination,
    PlanExecution,
    PlanProgress,
    PositionKnowledge,
    ProcessorProfile,
    ReadContext,
    ReaderLifecycle,
    ReaderState,
    ReadPlan,
    ReadPlanError,
    ReadResult,
    ReadValue,
    Real,
    RealClass,
    RealInfo,
    RealNaN,
    Repeat,
    RoundingMode,
    ScalarValue,
    SourceCapabilities,
    SourceRecord,
    StateMarker,
    StreamCookie,
    TextConverter,
    TextStream,
    TextStreamPolicy,
    UnformattedEvent,
    UnformattedSource,
    convert_text,
    round_decimal,
)
from fortranread._execution import _Converter


def _implementation_converter_protocols() -> None:
    """Check both payload types and preserve each public keyword spelling."""
    text = TextConverter(Integer())
    binary = BinaryConverter(Integer())
    text_protocol: _Converter[str] = text
    binary_protocol: _Converter[bytes] = binary
    assert_type(text_protocol.convert("1", path=("value",)), ConversionResult)
    assert_type(binary_protocol.convert(b"\0" * 4, path=("value",)), ConversionResult)
    assert_type(text.convert(text="1"), ConversionResult)
    assert_type(binary.convert(data=b"\0" * 4), ConversionResult)


class ForwardBytes:
    def read(self, size: int, /) -> bytes:
        return b""


def declarations_and_values(profile: ProcessorProfile, context: ReadContext) -> None:
    descriptor: DestinationType = Integer(1)
    resolved = descriptor.resolve(profile)
    assert_type(resolved.storage_bits, int)
    assert_type(resolved.validate_initial(1), ScalarValue)
    initial: InitialValue = [[1, 2], [UNCHANGED, UNDEFINED]]
    marker: StateMarker = UNDEFINED
    assert_type(marker, StateMarker)
    assert_type(context["n"], ReadValue)
    plan = ReadPlan(Field("n", Integer()), Repeat("x", Real(8), 2, initial=(1.0, 2.0)))
    assert_type(plan.items, tuple[Field | Repeat, ...])
    assert_type(RealNaN("7FA00001").as_float(), float)
    assert_type(RealNaN("7FA00001").payload, int)
    assert_type(RealNaN("7FA00001").negative, bool)
    assert_type(RealNaN("7FA00001").signaling, bool)
    assert_type(DoublePrecision().resolve(profile).kind, int)
    assert_type(Logical().resolve(profile).kind, int)
    assert_type(Character(0).resolve(profile).length, int | None)
    assert initial is not None


def transfer_cursor(profile: ProcessorProfile) -> ReadResult:
    plan = ReadPlan(Field("x", Integer(), UNCHANGED))
    plan.validate(profile)
    execution = plan.start(profile)
    assert_type(execution, PlanExecution)
    pending = execution.next_destination()
    assert_type(pending, PendingDestination | None)
    if pending is not None:
        assert_type(pending.path, DestinationPath)
        execution.assign(1)
    assert execution.next_destination() is None
    assert_type(execution.progress, PlanProgress)
    result = execution.finish()
    assert_type(result.items, tuple[DestinationResult | GroupResult, ...])
    assert_type(result.destinations[0].definition, DefinitionState)
    assert_type(result.destinations[0].assignment, AssignmentState)
    assert_type(result.values, tuple[ReadValue, ...])
    result.raise_for_condition()
    return result


def sources_and_streams(profile: ProcessorProfile) -> None:
    binary: BinaryStream = BytesIO(b"A\n")
    text: TextStream = StringIO("A\n")
    forward: BinaryStream = ForwardBytes()
    with FormattedSource.from_stream(binary, profile=profile) as source:
        assert_type(source.identity, str | None)
        assert_type(source.capabilities, SourceCapabilities)
        source.begin()
        event = source.next_record()
        assert_type(event.record, SourceRecord | None)
        assert_type(source.take(1), str)
        assert_type(source.position_column(1), FilePosition)
        assert_type(source.skip(1), FilePosition)
        assert_type(source.complete(), FilePosition)
        assert_type(source.rewind(), FilePosition)
    with FortranReader.from_stream(text, text_policy=TextStreamPolicy()) as reader:
        assert_type(reader.read_array(Character(1), count=1), tuple[ScalarValue, ...])
        assert_type(reader.modes, ConnectionModes | None)
        assert_type(reader.identity, str | None)
    reader = FortranReader.from_stream(forward)
    assert_type(reader.form, str)
    reader.close()
    with UnformattedSource.from_stream(BytesIO(), profile=profile) as unformatted:
        unformatted.begin()
        assert_type(unformatted.next_record(), UnformattedEvent)
        unformatted.complete()
        unformatted.resynchronize()


def conversions_and_state(profile: ProcessorProfile) -> None:
    context = ConversionContext("G", width=3, digits=1, scale=-1)
    prepared = TextConverter(Real(8), profile=profile, context=context)
    assert_type(prepared.convert("125"), ConversionResult)
    assert_type(prepared.effective_rounding, RoundingMode)
    binary = BinaryConverter(Integer(), profile=profile)
    assert_type(binary.byte_count, int)
    assert_type(binary.convert(b"\x01\x00\x00\x00"), ConversionResult)
    assert_type(convert_text("1D0", Real(8)).real, RealInfo | None)
    rounded = round_decimal(1, 0, Real(), rounding=RoundingMode.UP)
    if rounded.real is not None:
        assert_type(rounded.real.classification, RealClass)
    assert_type(Format("(I1)").has_data, bool)
    position = FilePosition(PositionKnowledge.KNOWN, record=1, column=1)
    assert_type(position.cookie, StreamCookie | None)
    assert_type(position.endfile, EndfileState)
    assert_type(ReaderState().begin().complete(position).lifecycle, ReaderLifecycle)
    assert_type(Diagnostic("input", position=position).position, FilePosition | None)
    assert_type(profile.policy_id, str | None)
    assert_type(profile.conversion_kinds("real"), tuple[int, ...])
    assert_type(profile.supported_operations, frozenset[str])


def exception_results(
    io_error: FortranReadError, dependency_error: ReadPlanError
) -> None:
    assert_type(io_error.result, ReadResult)
    assert_type(dependency_error.progress, PlanProgress | None)


def complex_values_and_metadata() -> None:
    converted = TextConverter(Complex()).convert("(1.25,-0)")
    assert_type(converted.value, ScalarValue)
    assert_type(converted.complex, ComplexInfo | None)
    assert_type(ComplexValue(1.25, -0.0).as_complex(), complex)
    assert_type(
        Diagnostic("input", component="imag").component, Literal["real", "imag"] | None
    )
    if converted.complex is not None:
        assert_type(converted.complex.real, RealInfo)
        assert_type(converted.complex.imag.bits, str)
    result = FortranReader.internal("(1,2)").read_result(Complex())
    assert_type(result.destinations[0].complex, ComplexInfo | None)
