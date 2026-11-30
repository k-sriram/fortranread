from io import BytesIO

import pytest

from fortranread import (
    UNDEFINED,
    Character,
    Field,
    Format,
    FormattedSource,
    FortranReader,
    Integer,
    IOCondition,
    Logical,
    ReaderLifecycle,
    ReaderStateError,
    ReadPlan,
    Real,
    Repeat,
    TextStreamPolicy,
    UnsupportedFeatureError,
)
from tests.sequence.test_sources import ForwardBytes, OpaqueText


def test_common_families_can_be_composed_and_formats_reused_without_leaking_scale():
    layout = Format("(L1,1P,D4.0,0P,ES4.0,EN4.0,G2.0)")
    reader = FortranReader.internal("T1.002.003.0012")
    assert reader.read(
        Logical(), Real(8), Real(8), Real(8), Integer(), format=layout
    ) == (True, 0.1, 2.0, 3.0, 12)
    assert reader.read(
        Logical(), Real(8), Real(8), Real(8), Integer(), format=layout
    ) == (True, 0.1, 2.0, 3.0, 12)
    assert reader.read(Character(1), Real(8), format="(A1,F4.0)") == ("T", 1.0)


def test_colon_terminates_after_effective_empty_groups_and_evaluates_counts_once():
    calls = []
    plan = ReadPlan(
        Field("n", Integer()),
        Repeat("values", Integer(), lambda c: calls.append(c["n"]) or c["n"]),
    )
    reader = FortranReader.from_stream(BytesIO(b"0\n12\n"))
    result = reader.execute(plan, format="(G1.0:/(G2.0))")
    assert result.values == (0, ()) and calls == [0]
    assert reader.read(Integer(), format="(I2)") == (12,)


def test_T_TL_TR_reuse_buffered_units_on_forward_only_input():
    stream = ForwardBytes(b"12345\nNEXT\n")
    reader = FortranReader.from_stream(stream)
    assert reader.read(
        Integer(), Integer(), Integer(), format="(T3,I1,TL3,I1,TR2,I1)"
    ) == (3, 1, 4)
    assert reader.read(Character(4), format="(A4)") == ("NEXT",)
    with pytest.raises(UnsupportedFeatureError):
        reader.backspace()


@pytest.mark.parametrize(
    "target,next_text", [(1, "1234  "), (2, "234   "), (3, "34    ")]
)
def test_GNU_padded_backtab_retains_the_native_next_read_and_known_position(
    target, next_text
):
    reader = FortranReader.from_stream(BytesIO(b"1234\nNEXT\n"))
    result = reader.read_result(Integer(), Integer(), format=f"(I1,TR9,T{target},I1)")
    assert result.values == (1, 0)
    assert (
        reader.position.record,
        reader.position.column,
        reader.position.byte_offset,
    ) == (1, target, target - 1)
    assert reader.read(Character(6), format="(T1,A6)") == (next_text,)
    assert reader.read(Character(4), format="(A4)") == ("NEXT",)


def test_padded_backtab_and_backspace_preserve_opaque_text_cookies():
    stream = OpaqueText("1234\r\nNEXT\r\n")
    reader = FortranReader.from_stream(stream, text_policy=TextStreamPolicy())
    assert reader.read(Integer(), Integer(), format="(I1,TR9,T2,I1)") == (1, 0)
    assert stream.seeks == [] and reader.position.cookie is None
    reader.backspace()
    assert reader.read(Character(4), format="(A4)") == ("1234",)
    reader.rewind()
    assert reader.read(Integer(), Integer(), format="(I1,TR9,T2,I1)") == (1, 0)
    assert reader.read(Character(6), format="(T1,A6)") == ("234   ",)


def test_source_column_positioning_reuses_units_without_moving_the_stream():
    stream = OpaqueText("ABCDE\nNEXT\n")
    source = FormattedSource.from_stream(stream, text_policy=TextStreamPolicy())
    source.begin()
    source.next_record()
    assert source.take(3) == "ABC"
    source.position_column(2)
    assert source.position.column == 2 and source.position.cookie is None
    assert source.take(3) == "BCD"
    source.position_column(1)
    assert source.position.cookie in stream.cookies and not stream.seeks
    source.complete()
    with pytest.raises(ReaderStateError):
        source.position_column(1)


@pytest.mark.parametrize(
    "format", ["(T0)", "(2TL1)", "(L0)", "(G0.2)", "(G8)", "(D8.2E3)", "(2:)", "(P)"]
)
def test_new_format_syntax_errors_consume_no_input(format):
    stream = ForwardBytes(b"1234\n")
    reader = FortranReader.from_stream(stream)
    with pytest.raises(ValueError):
        reader.read(Integer(), format=format)
    assert stream.reads == 0 and reader.state.lifecycle is ReaderLifecycle.READY


def test_logical_padding_errors_and_explicit_completion_eof_invalidate_destinations():
    reader = FortranReader.internal("1    ")
    result = reader.read_result(Integer(), Logical(), format="(I1,L4)")
    assert result.condition is IOCondition.ERROR and result.values == (
        UNDEFINED,
        UNDEFINED,
    )
    assert reader.read(Integer(), format="(G1.0)") == (1,)
    reader = FortranReader.from_stream(BytesIO(b"1234"))
    result = reader.read_result(Integer(), format="(G1.0)", pad="NO")
    assert result.condition is IOCondition.EOF and result.values == (UNDEFINED,)


def test_new_families_keep_typed_mismatches_separate_from_G_dispatch():
    for descriptor, fmt in [
        (Integer(), "(L1)"),
        (Logical(), "(D4.1)"),
        (Character(3), "(ES4.1)"),
    ]:
        result = FortranReader.internal("1234").read_result(descriptor, format=fmt)
        assert (
            result.condition is IOCondition.ERROR
            and result.diagnostic.category == "edit-type"
        )
    assert FortranReader.internal("T any").read(Logical(), format="(G5.0)") == (True,)
