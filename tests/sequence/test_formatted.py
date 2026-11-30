import io

import pytest

from fortranread import (
    UNDEFINED,
    Character,
    ConnectionModes,
    Field,
    Format,
    FormattedSource,
    FortranReader,
    InputError,
    Integer,
    IOCondition,
    PositionKnowledge,
    ProcessorProfile,
    ReaderLifecycle,
    ReaderStateError,
    ReadPlan,
    ReadPlanError,
    Real,
    Repeat,
    UnsupportedFeatureError,
)
from tests.sequence.test_sources import ForwardBytes


def external(data, **kwargs):
    return FortranReader.from_stream(io.BytesIO(data.encode("latin-1")), **kwargs)


def test_reusable_format_and_mixed_input_styles_share_one_connection():
    format = Format("(I1,2(1X,I1))")
    for _ in range(2):
        reader = external("1 2 3\n 4 5\nNEXT\n6 7\n")
        assert reader.read_array(Integer(), count=5, format=format) == (1, 2, 3, 4, 5)
        assert reader.position.record == 3
        assert reader.read(Character(4), format="(A)") == ("NEXT",)
        assert reader.read_array(Integer(), count=2) == (6, 7)
    assert format.text == "(I1,2(1X,I1))"


@pytest.mark.parametrize("format,text", [("*", "2 1.0 2.0"), ("(I1,2F3.1)", "21.02.0")])
def test_one_dependent_plan_works_under_both_input_styles(format, text):
    plan = ReadPlan(Field("n", Integer()), Repeat("values", Real(8), lambda c: c["n"]))
    result = FortranReader.internal(text).execute(plan, format=format)
    assert result.values == (2, (1.0, 2.0))
    assert [d.path for d in result.destinations] == [
        ("n",),
        ("values", 0),
        ("values", 1),
    ]
    assert result.destinations[1].real.bits == "3FF0000000000000"


@pytest.mark.parametrize(
    "format,expected,record",
    [
        ("()", (), 2),
        ("(/)", (), 3),
        ("(//)", (), 4),
        ("(I1,/)", (1,), 3),
        ("(I1,/,I1,/)", (1,), 3),
        ("(I1,20X,I1,/)", (1,), 2),
    ],
)
def test_empty_lists_and_effective_trailing_controls(format, expected, record):
    reader = external("1\n2\n3\n4\n")
    types = (Integer(),) if expected else ()
    assert reader.read(*types, format=format) == expected
    assert reader.position.record == record
    assert reader.read(Character(1), format="(A)") == (str(record),)


def test_zero_trip_plan_still_executes_empty_list_controls():
    reader = external("A\nB\nC\n")
    result = reader.execute(ReadPlan(Repeat("empty", Integer(), 0)), format="(/)")
    assert result.values == ((),)
    assert reader.read(Character(1), format="(A)") == ("C",)


def test_internal_scalar_and_array_control_exhaustion_are_distinct():
    scalar = FortranReader.internal("1")
    assert scalar.read(Integer(), format="(I1,//)") == (1,)
    assert scalar.position.record == 4
    array = FortranReader.internal(("1",))
    result = array.read_result(Integer(), format="(I1,/)")
    assert result.condition is IOCondition.EOF
    assert result.values == (UNDEFINED,)
    assert array.read(Integer(), format="(I1)") == (1,)
    assert scalar.read(Integer(), format="(I1)") == (1,)


@pytest.mark.parametrize("records", ["", (), ("",), ("", "")])
def test_zero_length_internal_fields_follow_pad_policy(records):
    reader = FortranReader.internal(records)
    assert reader.read(Integer(), Character(2), Real(), format="(I2,A,F2.1)") == (
        0,
        "  ",
        0.0,
    )
    result = reader.read_result(Integer(), format="(I2)", pad="NO")
    assert result.condition is IOCondition.EOF
    assert result.values == (UNDEFINED,)
    assert reader.read(Integer(), format="(I1)") == (0,)


def test_scalar_zero_length_padding_can_survive_reversion_but_array_checks_bounds():
    assert (
        FortranReader.internal("").read_array(Integer(), count=4, format="(I1)")
        == (0,) * 4
    )
    assert FortranReader.internal(("", "")).read_array(
        Integer(), count=2, format="(I1)"
    ) == (0, 0)
    assert (
        FortranReader.internal(())
        .read_result(Integer(), Integer(), format="(I1)")
        .condition
        is IOCondition.EOF
    )


def test_fixed_character_widths_and_short_fields():
    for format, value in [("(A)", "ABCDEF"), ("(A3)", "ABC   "), ("(A13)", "HIJKLM")]:
        assert FortranReader.internal("ABCDEFGHIJKLM").read(
            Character(6), format=format
        ) == (value,)
    assert FortranReader.internal("AB").read(Character(6), format="(A10)") == (
        "AB    ",
    )
    reader = FortranReader.internal("A\0\xff\r\nB")
    assert reader.read(Character(6), format="(A)") == ("A\0\xff\r\nB",)
    assert reader.read(Character(2)) == (
        "A\0",
    )  # The list scanner's FF policy is separate.


def test_padding_is_edit_specific_and_x_can_enable_virtual_blanks():
    for reader in (FortranReader.internal("1"), external("1\nNEXT\n")):
        assert reader.read(Integer(), format="(I4)", blank="ZERO") == (1000,)
    for reader in (FortranReader.internal("1"), external("1\nNEXT\n")):
        assert reader.read(Real(8), format="(F4.1)", blank="ZERO") == (0.1,)
    assert external("1\nNEXT\n").read(
        Integer(), Integer(), format="(I1,X,I1)", pad="NO"
    ) == (1, 0)
    assert (
        external("1\nNEXT\n")
        .read_result(Integer(), Integer(), format="(2I1)", pad="NO")
        .condition
        is IOCondition.ERROR
    )
    assert (
        external("1").read_result(Integer(), format="(I4)", pad="NO").condition
        is IOCondition.EOF
    )
    assert (
        external("1").read_result(Integer(), format="(I1,X)", pad="NO").condition
        is IOCondition.EOF
    )


def test_mode_controls_persist_during_reversion_and_never_leak():
    modes = ConnectionModes()
    reader = external("11221 2 \n1 2 \n1 2 \n", modes=modes)
    # Last nested group is the reversion point; BZ before it remains active.
    assert reader.read_array(Integer(), count=3, format="(I4,BZ,(I4))") == (
        1122,
        1020,
        1020,
    )
    assert reader.read(Integer(), format="(I4)") == (12,)
    assert reader.modes is modes
    reader = FortranReader.internal("1,2 1.2 ")
    assert reader.read(Real(8), Real(8), format="(DC,F4.1,DP,F4.1)") == (1.2, 1.2)
    assert reader.modes.decimal == "POINT"


def test_huge_repeats_and_field_widths_do_not_allocate_virtual_input():
    reader = FortranReader.internal("1")
    assert reader.read(Integer(), format="(2147483647(I1))") == (1,)
    assert reader.read(Integer(), format="(I2147483647)") == (1,)
    assert reader.read(Real(), format="(F2147483647.0)") == (1.0,)
    assert reader.read(Character(3), format="(A2147483647)") == ("1  ",)
    assert (
        reader.read_result(Integer(), format="(I2147483647)", blank="ZERO").condition
        is IOCondition.ERROR
    )
    assert FortranReader.internal("").read(format="(2147483647/)") == ()


@pytest.mark.parametrize(
    "format,exception",
    [
        ("(I4", ValueError),
        ("(I1.3)", ValueError),
        ("(A0)", ValueError),
        ("(EX8.2)", UnsupportedFeatureError),
        ("(L0)", ValueError),
        ("(I4,'literal')", UnsupportedFeatureError),
        ("(*(I4))", UnsupportedFeatureError),
        ("(T0)", ValueError),
        ("(2:)", ValueError),
        (3, TypeError),
        (None, UnsupportedFeatureError),
    ],
)
def test_syntax_and_unsupported_features_fail_before_reading(format, exception):
    stream = ForwardBytes(b"1234\n")
    reader = FortranReader.from_stream(stream)
    with pytest.raises(exception):
        reader.read(Integer(), format=format)
    assert stream.reads == 0
    assert reader.state.lifecycle is ReaderLifecycle.READY
    assert reader.read(Integer(), format="(I4)") == (1234,)


def test_preflight_validates_unentered_types_and_initial_values():
    stream = ForwardBytes(b"1234\n")
    reader = FortranReader.from_stream(stream)
    with pytest.raises(UnsupportedFeatureError):
        reader.execute(ReadPlan(Repeat("x", Real(16), 0)), format="(F4.0)")
    with pytest.raises(ValueError):
        reader.execute(ReadPlan(Field("x", Character(3), "x")), format="(A)")
    assert stream.reads == 0


def test_incompatible_edits_are_typed_io_errors_without_storage_reinterpretation():
    for type, format in [
        (Integer(), "(F4.1)"),
        (Real(), "(I4)"),
        (Character(4), "(I4)"),
        (Integer(), "(A4)"),
    ]:
        result = FortranReader.internal("1234").read_result(type, format=format)
        assert result.condition is IOCondition.ERROR
        assert result.values == (UNDEFINED,)
        assert result.diagnostic.category == "edit-type"


def test_simple_and_detailed_results_have_identical_errors_and_position():
    simple, detailed = external("1 bad\n"), external("1 bad\n")
    expected = detailed.read_result(Integer(), Real(), format="(I1,X,F3.1)")
    with pytest.raises(InputError) as caught:
        simple.read(Integer(), Real(), format="(I1,X,F3.1)")
    assert expected == caught.value.result
    assert simple.state == detailed.state
    assert expected.values == (UNDEFINED, UNDEFINED)
    assert expected.position.knowledge is PositionKnowledge.INDETERMINATE
    assert expected.diagnostic.position.column == 3
    assert expected.diagnostic.path == ("_1",)


def test_dependency_abort_keeps_progress_and_requires_explicit_internal_recovery():
    reader = FortranReader.internal("3 10 20 30")
    plan = ReadPlan(
        Field("n", Integer()), Repeat("x", Integer(), lambda c: c["n"], initial=(0, 0))
    )
    with pytest.raises(ReadPlanError) as caught:
        reader.execute(plan, format="(I1,3(X,I2))")
    assert caught.value.progress.destinations[0].value == 3
    with pytest.raises(ReaderStateError):
        reader.read(Integer(), format="(I1)")
    reader.resynchronize()
    assert reader.read(Integer(), format="(I1)") == (3,)


def test_controls_update_the_logical_cursor_before_a_dependent_count():
    reader = FortranReader.internal("120")
    positions = []

    def count(context):
        positions.append(reader.position)
        return 0

    result = reader.execute(
        ReadPlan(Field("n", Integer()), Repeat("x", Integer(), count)),
        format="(I1,20X,I1)",
    )
    assert result.values == (1, ())
    assert (positions[0].record, positions[0].column) == (1, 22)
    assert positions[0].byte_offset is None


def test_shared_source_virtual_positioning_does_not_invent_bytes_or_records():
    source = FormattedSource.from_stream(io.BytesIO(b"AB\nCD\n"))
    source.begin()
    source.next_record()
    assert source.take(1) == "A"
    position = source.skip(10)
    assert (position.record, position.column, position.byte_offset) == (1, 12, None)
    assert source.take(1) == ""
    assert source.position.byte_offset is None
    source.complete()
    source.begin()
    assert source.next_record().record.text == "CD"
    source.complete()
    internal = FormattedSource.internal(("AB", "CD"))
    assert internal.internal_scalar is False and internal.record_length == 2
    internal.begin()
    internal.finish_internal_record()
    assert internal.current_record is None and internal.position.record == 2
    internal.skip(1)
    assert internal.position.column == 2
    assert internal.next_record().record.text == "CD"
    assert internal.take(1) == "C"  # Explicit acquisition starts at column one.
    internal.complete()
    internal.begin()
    event = internal.internal_endfile()
    assert event.condition is IOCondition.EOF
    internal.complete(event.condition)
    internal.begin()
    assert internal.next_record().record.text == "AB"
    internal.complete()


def test_format_profile_policy_is_verified_and_immutable():
    profile = ProcessorProfile.load()
    assert "explicit-formatted" in profile.supported_operations
    with pytest.raises(TypeError):
        profile.formatted_policy["bare_x_count"] = 4
    data = profile.to_dict()
    data["compiler"]["sha256"] = "0" * 64
    with pytest.raises(UnsupportedFeatureError):
        ProcessorProfile.from_dict(data).formatted_policy
