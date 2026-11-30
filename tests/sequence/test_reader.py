import io
from dataclasses import FrozenInstanceError

import pytest

from fortranread import (
    UNCHANGED,
    UNDEFINED,
    AssignmentState,
    Character,
    ConnectionModes,
    DefinitionState,
    DoublePrecision,
    EndfileState,
    EndOfFileError,
    Field,
    FortranReader,
    InputError,
    Integer,
    IOCondition,
    Logical,
    PositionKnowledge,
    ProcessorProfile,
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


def external(text, **kwargs):
    return FortranReader.from_stream(io.BytesIO(text.encode("latin-1")), **kwargs)


def test_path_context_and_statement_boundaries(tmp_path):
    path = tmp_path / "input.dat"
    path.write_bytes(b"1 2 unread 'bad\n\n3 4\n5 6\n")
    with FortranReader(path) as reader:
        assert reader.read_array(Integer(), count=2) == (1, 2)
        assert (reader.position.record, reader.position.column) == (2, 1)
        assert reader.read(Integer(), Integer()) == (3, 4)
        assert (reader.position.record, reader.position.column) == (4, 1)
        assert reader.read() == ()
        assert reader.read_result(Integer()).condition is IOCondition.EOF
    assert reader.state.lifecycle is ReaderLifecycle.CLOSED


def test_empty_lists_skip_one_record_without_scanning_its_contents():
    reader = external("not a value\n2\n/\n4\n")
    assert reader.read_array(Real(), count=0) == ()
    assert reader.read(Integer()) == (2,)
    assert reader.execute(ReadPlan()).values == ()
    assert reader.read(Integer()) == (4,)
    with pytest.raises(EndOfFileError) as caught:
        reader.read()
    assert caught.value.result.values == ()


@pytest.mark.parametrize("initial", [(7, UNCHANGED, UNDEFINED), (UNCHANGED,) * 3])
@pytest.mark.parametrize("text", [",,/", "/", "3*"])
def test_retained_definition_and_assignment_states(initial, text):
    result = FortranReader.internal(text).read_result(
        Integer(), Integer(), Integer(), initial=initial
    )
    assert result.values == initial
    assert all(d.assignment is AssignmentState.UNCHANGED for d in result.destinations)
    assert [d.definition for d in result.destinations] == [
        (
            DefinitionState.UNDEFINED
            if v is UNDEFINED
            else (
                DefinitionState.UNSPECIFIED
                if v is UNCHANGED
                else DefinitionState.DEFINED
            )
        )
        for v in initial
    ]


def test_each_character_repeat_is_resized_for_its_destination():
    result = FortranReader.internal("4*'A''BCD'").read_result(
        Character(0), Character(1), Character(3), Character(8)
    )
    assert result.values == ("", "A", "A'B", "A'BCD   ")


def test_repeat_aliases_resolve_to_one_type_and_kind():
    assert FortranReader.internal("2*1D0").read(Real(8), DoublePrecision()) == (
        1.0,
        1.0,
    )
    result = FortranReader.internal("2*1").read_result(Integer(1), Integer(4))
    assert result.condition is IOCondition.ERROR
    assert result.values == (UNDEFINED, UNDEFINED)
    assert result.diagnostic.path == ("_1",)
    assert FortranReader.internal("2*").read(Integer(1), Logical(16)) == (
        UNCHANGED,
        UNCHANGED,
    )


def test_excess_repeats_are_not_expanded_or_transferred():
    reader = external("200000000*1 unread 'bad\n2\n")
    assert reader.read(Integer()) == (1,)
    assert reader.read(Integer()) == (2,)


@pytest.mark.parametrize(
    "text", ["3 10\n20 30 ignored\nNEXT\n", ",10 20 30 ignored\nNEXT\n"]
)
def test_retained_or_assigned_count_expands_one_statement(text):
    plan = ReadPlan(Field("n", Integer(), 3), Repeat("x", Integer(), lambda c: c["n"]))
    reader = external(text)
    result = reader.execute(plan)
    assert result.values == (3, (10, 20, 30))
    assert [d.path for d in result.destinations] == [
        ("n",),
        ("x", 0),
        ("x", 1),
        ("x", 2),
    ]
    assert reader.read(Character(4)) == ("NEXT",)


def test_nested_groups_and_zero_trip_transfer_order():
    calls = []

    def count(context):
        calls.append(context["n"])
        return context["n"]

    body = ReadPlan(Field("n", Integer()), Repeat("x", DoublePrecision(), count))
    plan = ReadPlan(Repeat("rows", body, 3), Field("tail", Logical()))
    result = FortranReader.internal("0 2 1D0 2D0 1 3D0 T").execute(plan)
    assert result.values == (((0, ()), (2, (1.0, 2.0)), (1, (3.0,))), True)
    assert calls == [0, 2, 1]


@pytest.mark.parametrize("text", ["1 /", "/"])
def test_slash_does_not_evaluate_an_unentered_dependency(text):
    def forbidden(context):
        pytest.fail("unentered callback was evaluated")

    plan = ReadPlan(Field("n", Integer()), Repeat("later", Integer(), forbidden))
    result = FortranReader.internal(text).execute(plan)
    assert result.condition is IOCondition.OK
    assert result.values[1] is UNCHANGED
    assert result.unexpanded_groups[0].path == ("later",)


def test_slash_preserves_known_group_initials_without_running_later_counts():
    plan = ReadPlan(
        Field("n", Integer()),
        Repeat("x", Integer(), 3, initial=(10, UNDEFINED, 30)),
        Repeat("later", Integer(), lambda c: c["missing"], initial=UNDEFINED),
    )
    result = FortranReader.internal("5/").execute(plan)
    assert result.values == (5, (10, UNDEFINED, 30), UNDEFINED)


@pytest.mark.parametrize("initial", [UNCHANGED, UNDEFINED])
def test_unavailable_dependency_aborts_without_rollback(initial):
    stream = io.BytesIO(b",\n10 20\n")
    reader = FortranReader.from_stream(stream)
    plan = ReadPlan(
        Field("n", Integer(), initial), Repeat("x", Integer(), lambda c: c["n"])
    )
    with pytest.raises(ReadPlanError) as caught:
        reader.execute(plan)
    assert caught.value.progress.aborted
    assert caught.value.progress.destinations[0].value is initial
    assert stream.tell() > 0
    assert reader.state.lifecycle is ReaderLifecycle.RECOVERY_REQUIRED
    with pytest.raises(ReaderStateError):
        reader.read(Integer())
    reader.resynchronize()
    assert reader.read(Integer(), initial=(7,)) == (7,)


def test_short_dynamic_capacity_has_progress_and_internal_abort_needs_recovery():
    reader = FortranReader.internal("3 1 2 3")
    plan = ReadPlan(
        Field("n", Integer()), Repeat("x", Integer(), lambda c: c["n"], initial=(0, 0))
    )
    with pytest.raises(ReadPlanError) as caught:
        reader.execute(plan)
    assert caught.value.progress.destinations[0].value == 3
    with pytest.raises(ReaderStateError):
        reader.read(Integer())
    reader.resynchronize()
    assert reader.read(Integer()) == (3,)


@pytest.mark.parametrize(
    "action", [lambda r: r.read(Integer()), lambda r: r.rewind(), lambda r: r.close()]
)
def test_dependency_cannot_reenter_or_reposition_its_reader(action):
    reader = external("1 2\n")

    def count(context):
        action(reader)
        return 1

    with pytest.raises(ReadPlanError) as caught:
        reader.execute(ReadPlan(Field("n", Integer()), Repeat("x", Integer(), count)))
    assert isinstance(caught.value.__cause__.__cause__, ReaderStateError)
    assert reader.state.lifecycle is ReaderLifecycle.RECOVERY_REQUIRED


@pytest.mark.parametrize(
    "operation,exception",
    [
        (lambda r: r.read(float), TypeError),
        (lambda r: r.read(Real(16)), UnsupportedFeatureError),
        (lambda r: r.read(Character(1, 4)), UnsupportedFeatureError),
        (lambda r: r.read(Integer(), initial=(True,)), TypeError),
        (lambda r: r.read(Real(), initial=(0.1,)), ValueError),
        (lambda r: r.read(Character(2), initial=("x",)), ValueError),
        (lambda r: r.read(Integer(), format="(EX4.1)"), UnsupportedFeatureError),
        (lambda r: r.read(Integer(), format=None), UnsupportedFeatureError),
        (lambda r: r.read(Integer(), format=3), TypeError),
        (lambda r: r.read(Integer(), decimal="invalid"), ValueError),
        (lambda r: r.read(Integer(), blank=True), TypeError),
        (lambda r: r.read(Integer(), pad="invalid"), ValueError),
        (lambda r: r.read(Integer(), rounding="invalid"), ValueError),
        (lambda r: r.read(Integer(), unknown=True), TypeError),
        (lambda r: r.read_array(Integer(), count=True), TypeError),
        (lambda r: r.read_array(Integer(), count=-1), ValueError),
        (lambda r: r.read_array(Real(16), count=0), UnsupportedFeatureError),
        (lambda r: r.execute("plan"), TypeError),
        (
            lambda r: r.execute(ReadPlan(Repeat("x", Real(16), 0))),
            UnsupportedFeatureError,
        ),
    ],
)
def test_static_errors_consume_nothing(operation, exception):
    stream = ForwardBytes(b"1 2\n")
    reader = FortranReader.from_stream(stream)
    with pytest.raises(exception):
        operation(reader)
    assert stream.reads == 0
    assert reader.state.lifecycle is ReaderLifecycle.READY
    assert reader.read(Integer()) == (1,)


@pytest.mark.parametrize(
    "options",
    [
        {"form": "binary"},
        {"access": "direct"},
        {"access": "stream"},
        {"advancing": False},
    ],
)
def test_unsupported_connections_are_rejected_before_open(tmp_path, options):
    with pytest.raises(UnsupportedFeatureError):
        FortranReader(tmp_path / "missing", **options)


def test_unverified_profile_does_not_advertise_a_reader():
    profile = ProcessorProfile.load()
    data = profile.to_dict()
    data["compiler"]["sha256"] = "0" * 64
    custom = ProcessorProfile.from_dict(data)
    assert not custom.supported_operations
    reader = FortranReader.internal("1", profile=custom)
    with pytest.raises(UnsupportedFeatureError):
        reader.read(Integer())
    with pytest.raises(UnsupportedFeatureError):
        custom.list_directed_policy
    with pytest.raises(TypeError):
        profile.list_directed_policy["max_repeat"] = 1


def test_statement_modes_inherit_and_overrides_do_not_leak():
    modes = ConnectionModes(decimal="COMMA", blank="ZERO", pad="NO", rounding="UP")
    reader = external("1,5;2,5\n1.5,2.5\n1,5;2,5\n", modes=modes)
    assert reader.read_array(Real(8), count=2) == (1.5, 2.5)
    assert reader.read(
        Real(8), Real(8), decimal="POINT", blank="NULL", pad="YES", rounding="DOWN"
    ) == (1.5, 2.5)
    assert reader.read_array(Real(8), count=2) == (1.5, 2.5)
    assert reader.modes is modes
    with pytest.raises(FrozenInstanceError):
        modes.decimal = "POINT"


def test_unimplemented_encoding_is_rejected_before_input():
    stream = ForwardBytes(b"1\n")
    reader = FortranReader.from_stream(stream, modes=ConnectionModes(encoding="UTF-8"))
    with pytest.raises(UnsupportedFeatureError):
        reader.read(Integer())
    assert stream.reads == 0
    assert external("1\n", modes=ConnectionModes(encoding="DEFAULT")).read(
        Integer()
    ) == (1,)


def test_real_metadata_is_preserved_and_removed_on_a_later_condition():
    reader = FortranReader.internal("0.1 -0 1e9999999999")
    result = reader.read_result(Real(), DoublePrecision(), Real())
    assert result.destinations[0].real.bits == "3DCCCCCD"
    assert result.destinations[0].real.inexact
    assert result.destinations[1].real.bits == "8000000000000000"
    assert result.destinations[2].real.overflow
    invalid = reader.read_result(Real(), DoublePrecision(), Real(), Integer())
    assert invalid.condition is IOCondition.EOF
    assert all(d.value is UNDEFINED and d.real is None for d in invalid.destinations)


@pytest.mark.parametrize(
    "text,exception", [("1 bad\nNEXT\n", InputError), ("1\n", EndOfFileError)]
)
def test_simple_and_detailed_failures_have_identical_results_and_state(text, exception):
    simple, detailed = external(text, identity="test"), external(text, identity="test")
    expected = detailed.read_result(Integer(), Integer())
    with pytest.raises(exception) as caught:
        simple.read(Integer(), Integer())
    assert caught.value.result == expected
    assert simple.state == detailed.state
    assert expected.values == (UNDEFINED, UNDEFINED)
    assert all(
        d.assignment is AssignmentState.INDETERMINATE for d in expected.destinations
    )


def test_successful_simple_and_detailed_reads_share_position_and_state():
    simple, detailed = external("1 2 excess\n3\n"), external("1 2 excess\n3\n")
    expected = detailed.read_result(Integer(), Integer())
    assert simple.read(Integer(), Integer()) == expected.values
    assert simple.state == detailed.state
    assert simple.read(Integer()) == detailed.read_result(Integer()).values


def test_external_error_requires_recovery_but_internal_statement_restarts():
    for reader in (external("bad\n3\n"), FortranReader.internal("bad 3")):
        assert reader.read_result(Integer()).condition is IOCondition.ERROR
        assert reader.position.knowledge is PositionKnowledge.INDETERMINATE
        if reader.capabilities.internal:
            assert reader.read(Character(3)) == ("bad",)
        else:
            with pytest.raises(ReaderStateError):
                reader.read(Character(3))
            reader.rewind()
            assert reader.read(Character(3)) == ("bad",)


def test_eof_endfile_backspace_and_rewind_use_existing_source_rules():
    reader = external("1\n2\n")
    assert reader.read(Integer()) == (1,)
    assert reader.read(Integer()) == (2,)
    assert reader.read_result(Integer()).condition is IOCondition.EOF
    assert reader.position.endfile is EndfileState.AFTER
    reader.backspace()
    assert reader.position.endfile is EndfileState.AT
    reader.backspace()
    assert reader.read(Integer()) == (2,)
    reader.rewind()
    assert reader.read(Integer()) == (1,)


def test_io_failure_and_bounded_conversion_diagnostics():
    reader = external("1 " + "x" * 1000 + "\n", identity="broken-input")
    result = reader.read_result(Integer(), Logical())
    assert result.condition is IOCondition.ERROR
    assert result.diagnostic.source == "broken-input"
    assert result.diagnostic.path == ("_1",)
    assert result.diagnostic.expected.family == "logical"
    assert result.diagnostic.position.record == 1
    assert result.diagnostic.position.column == 3
    assert len(result.diagnostic.excerpt) <= 256

    class Broken(ForwardBytes):
        def read(self, size):
            if self.reads == 3:
                raise OSError("unavailable")
            return super().read(size)

    result = FortranReader.from_stream(Broken(b"1 2 3\n")).read_result(Integer())
    assert result.condition is IOCondition.ERROR
    assert result.values == (UNDEFINED,)
    assert result.diagnostic.category == "source"


def test_borrowed_stream_origin_text_cookies_and_ownership():
    stream = OpaqueText("skip\n1 2\n3\n")
    stream.buffer.seek(5)
    reader = FortranReader.from_stream(stream, text_policy=TextStreamPolicy())
    assert reader.read_array(Integer(), count=2) == (1, 2)
    reader.backspace()
    assert reader.read(Integer()) == (1,)
    reader.rewind()
    assert reader.read(Integer()) == (1,)
    reader.close()
    owned = io.BytesIO(b"1\n")
    with FortranReader.from_stream(owned, owned=True) as reader:
        assert reader.read(Integer()) == (1,)
    assert owned.closed
    borrowed = io.BytesIO(b"1\n")
    FortranReader.from_stream(borrowed).close()
    assert not borrowed.closed


def test_text_policy_and_external_movement_are_checked():
    with pytest.raises(ValueError):
        FortranReader.from_stream(io.StringIO("1"))
    stream = io.BytesIO(b"1\n2\n")
    reader = FortranReader.from_stream(stream)
    stream.seek(2)
    with pytest.raises(ReaderStateError):
        reader.read(Integer())
    assert reader.state.lifecycle is ReaderLifecycle.RECOVERY_REQUIRED
