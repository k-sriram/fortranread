import struct
from io import BytesIO

import pytest

from fortranread import (
    UNCHANGED,
    UNDEFINED,
    AssignmentState,
    Character,
    Complex,
    ComplexValue,
    DefinitionState,
    Field,
    Format,
    FortranReader,
    Integer,
    IOCondition,
    ReaderLifecycle,
    ReaderStateError,
    ReadPlan,
    ReadPlanError,
    Real,
    Repeat,
    TextStreamPolicy,
    UnsupportedFeatureError,
)
from tests.sequence.test_sources import ForwardBytes, OpaqueText


def record(payload):
    marker = struct.pack("<i", len(payload))
    return marker + payload + marker


@pytest.mark.parametrize(
    "format,text",
    [
        ("*", "(1.25,-2.5)"),
        ("(2F4.1)", "1.25-2.5"),
        ("(G4.1,D4.1)", "1.25-2.5"),
    ],
)
def test_read_and_detailed_api_share_one_atomic_complex_destination(format, text):
    reader = FortranReader.internal(text)
    result = reader.read_result(Complex(), format=format)
    assert (
        result.values
        == reader.read(Complex(), format=format)
        == (ComplexValue(1.25, -2.5),)
    )
    assert len(result.destinations) == 1
    item = result.destinations[0]
    assert item.path == ("_0",) and item.real is None and item.complex is not None


@pytest.mark.parametrize("format,text", [("*", "(1,bad)"), ("(2F4.1)", "1.25bad!")])
def test_second_component_failure_never_assigns_a_half_value_or_enters_dependencies(
    format, text
):
    calls = []
    plan = ReadPlan(
        Field("z", Complex()),
        Repeat("later", Integer(), lambda ctx: calls.append(ctx["z"]) or 0),
    )
    reader = FortranReader.internal(text)
    result = reader.execute(plan, format=format)
    assert result.condition is IOCondition.ERROR and calls == []
    assert result.values == (UNDEFINED, UNDEFINED)
    assert result.destinations[0].real is result.destinations[0].complex is None
    assert result.diagnostic.component == "imag" and result.diagnostic.path == ("z",)
    assert result.diagnostic.expected.family == "complex"


@pytest.mark.parametrize("source", ["scalar", "array", "external", "forward"])
def test_list_pairs_cross_records_and_keep_following_reads(source):
    text = "(1,\n2)\nNEXT\n"
    if source == "scalar":
        reader = FortranReader.internal("(1,\n2)")
    elif source == "array":
        reader = FortranReader.internal(("(1,", "2) "))
    else:
        stream = (
            ForwardBytes(text.encode())
            if source == "forward"
            else BytesIO(text.encode())
        )
        reader = FortranReader.from_stream(stream)
    assert reader.read(Complex(8)) == (ComplexValue(1.0, 2.0),)
    if source in ("external", "forward"):
        assert reader.read(Character(4), format="(A)") == ("NEXT",)


def test_repetitions_nulls_and_slash_preserve_whole_complex_initial_state():
    initial = ComplexValue(1.25, -0.0)
    reader = FortranReader.internal("2*/")
    result = reader.read_result(Complex(4), Complex(8), initial=(initial, initial))
    assert result.values == (initial, initial)
    assert all(
        item.assignment is AssignmentState.UNCHANGED and item.complex is None
        for item in result.destinations
    )
    result = FortranReader.internal("/").read_result(Complex(), initial=(UNDEFINED,))
    assert result.condition is IOCondition.OK and result.values == (UNDEFINED,)
    assert result.destinations[0].definition is DefinitionState.UNDEFINED
    assert (
        FortranReader.internal("2*(1,2)").read_array(Complex(), count=2)
        == (ComplexValue(1.0, 2.0),) * 2
    )


def test_dependency_context_receives_a_complete_complex_carrier():
    calls = []

    def count(context):
        calls.append(context["z"])
        return int(context["z"].real)

    plan = ReadPlan(Field("z", Complex()), Repeat("samples", Integer(), count))
    result = FortranReader.internal("(2,0) 7 8").execute(plan)
    assert result.values == (ComplexValue(2.0, 0.0), (7, 8))
    assert calls == [ComplexValue(2.0, 0.0)]


def test_colon_waits_for_the_imaginary_component_and_then_stops_trailing_controls():
    reader = FortranReader.from_stream(BytesIO(b"1.252.50\nNEXT\n"))
    layout = Format("(F4.1,:,F4.1,:,/)")
    assert reader.read(Complex(8), format=layout) == (ComplexValue(1.25, 2.5),)
    assert reader.read(Character(4), format="(A)") == ("NEXT",)


def test_reversion_and_scale_controls_can_separate_components_without_leaking_to_next_statement():
    reader = FortranReader.internal(("1.25", "2.50"))
    result = reader.read_result(Complex(8), format="(1P,F4.1,0P)")
    assert result.values == (ComplexValue(0.125, 0.25),)
    assert reader.read(Complex(8), format="(F4.1)") == (ComplexValue(1.25, 2.5),)
    reader = FortranReader.internal("1.252.50")
    assert reader.read(Complex(8), format="(1P,F4.1,-1P,F4.1)") == (
        ComplexValue(0.125, 25.0),
    )


def test_left_tabbing_uses_the_buffer_on_an_opaque_text_stream():
    stream = OpaqueText("1.252.50\nNEXT\n")
    reader = FortranReader.from_stream(stream, text_policy=TextStreamPolicy())
    assert reader.read(Complex(8), format="(T5,F4.1,TL8,F4.1)") == (
        ComplexValue(2.5, 1.25),
    )
    assert stream.seeks == []


@pytest.mark.parametrize("edit", ["A4", "L4", "I4"])
def test_typed_component_edits_exclude_unchecked_storage_transfers(edit):
    reader = FortranReader.internal("1.25ABCD")
    result = reader.read_result(Complex(), format=f"(F4.1,{edit})")
    assert result.condition is IOCondition.ERROR and result.values == (UNDEFINED,)
    assert (
        result.diagnostic.component == "imag"
        and result.diagnostic.category == "edit-type"
    )


@pytest.mark.parametrize(
    "form,text", [("list", "(1,bad)\nNEXT\n"), ("formatted", "1.25bad!\nNEXT\n")]
)
def test_external_error_requires_recovery_and_internal_reads_restart(form, text):
    fmt = "*" if form == "list" else "(2F4.1)"
    reader = FortranReader.from_stream(BytesIO(text.encode()))
    assert reader.read_result(Complex(), format=fmt).condition is IOCondition.ERROR
    with pytest.raises(ReaderStateError):
        reader.read(Integer())
    reader.rewind()
    assert reader.read(Character(1), format="(A)") == (text[0],)
    internal = FortranReader.internal(text)
    assert internal.read_result(Complex(), format=fmt).condition is IOCondition.ERROR
    assert internal.read(Character(1), format="(A)") == (text[0],)


@pytest.mark.parametrize("engine", ["list", "formatted", "binary"])
def test_python_dependency_abort_retains_only_diagnostic_progress_and_requires_recovery(
    engine,
):
    def fail(context):
        assert context["z"] == ComplexValue(1.0, 2.0)
        raise RuntimeError("dependency failure")

    plan = ReadPlan(Field("z", Complex()), Repeat("later", Integer(), fail))
    if engine == "binary":
        reader = FortranReader.from_stream(
            BytesIO(record(struct.pack("<ff", 1.0, 2.0))), form="unformatted"
        )
        fmt = None
    else:
        reader = FortranReader.internal("(1,2)" if engine == "list" else "1.002.00")
        fmt = "*" if engine == "list" else "(2F4.1)"
    with pytest.raises(ReadPlanError) as error:
        reader.execute(plan, format=fmt)
    assert error.value.progress.destinations[0].complex is not None
    assert reader.state.lifecycle is ReaderLifecycle.RECOVERY_REQUIRED
    reader.resynchronize()
    assert reader.read(Complex(), format=fmt) == (ComplexValue(1.0, 2.0),)


@pytest.mark.parametrize("available,component", [(2, "real"), (6, "imag")])
def test_binary_short_component_invalidates_the_whole_destination(available, component):
    data = struct.pack("<ff", 1.0, 2.0)[:available]
    reader = FortranReader.from_stream(BytesIO(record(data)), form="unformatted")
    result = reader.read_result(Complex(), format=None)
    assert result.condition is IOCondition.ERROR and result.values == (UNDEFINED,)
    assert (
        result.destinations[0].complex is None
        and result.diagnostic.component == component
    )


def test_static_complex_errors_and_zero_count_validation_consume_no_stream_units():
    stream = ForwardBytes(b"(1,2)\n")
    reader = FortranReader.from_stream(stream)
    for call, error in [
        (lambda: reader.read(complex), TypeError),
        (lambda: reader.read(Complex(), initial=(1 + 2j,)), TypeError),
        (lambda: reader.read(Complex(), initial=(ComplexValue(0.1, 0.0),)), ValueError),
        (lambda: reader.read_array(Complex(10), count=0), UnsupportedFeatureError),
    ]:
        with pytest.raises(error):
            call()
    assert stream.reads == 0


def test_internal_ff_is_an_engine_eof_inside_a_pair_but_not_after_a_complete_destination():
    reader = FortranReader.internal("(1,\xff)")
    result = reader.read_result(Complex())
    assert result.condition is IOCondition.EOF and result.diagnostic.component == "imag"
    assert result.values == (UNDEFINED,)
    assert reader.read(Character(5), format="(A)") == ("(1,\xff)",)
    assert FortranReader.internal("(1,2)\xff").read(Complex()) == (
        ComplexValue(1.0, 2.0),
    )


@pytest.mark.parametrize(
    "engine,data,format",
    [
        ("list", b"(1,2)\rNEXT\nAFTER\n", "*"),
        ("formatted", b"1.252.50\rNEXT\nAFTER\n", "(2F4.1)"),
    ],
)
def test_native_lone_cr_completion_discards_through_lf_without_seeking(
    engine, data, format
):
    reader = FortranReader.from_stream(ForwardBytes(data))
    assert reader.read_result(Complex(), format=format).condition is IOCondition.OK
    assert reader.read(Character(6), format="(A)") == ("AFTER ",)
