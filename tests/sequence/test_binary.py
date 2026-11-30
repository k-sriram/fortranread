import io
import struct

import pytest

from fortranread import (
    UNDEFINED,
    Character,
    ConnectionModes,
    EndfileState,
    Field,
    FortranReader,
    InputError,
    Integer,
    IOCondition,
    Logical,
    PositionKnowledge,
    ReaderLifecycle,
    ReaderStateError,
    ReadPlan,
    ReadPlanError,
    Real,
    RealNaN,
    Repeat,
    TextStreamPolicy,
    UnformattedSource,
    UnsupportedFeatureError,
)
from tests.sequence.test_sources import ForwardBytes


def record(payload):
    marker = struct.pack("<i", len(payload))
    return marker + payload + marker


def reader(data, **kwargs):
    return FortranReader.from_stream(io.BytesIO(data), form="unformatted", **kwargs)


def test_partial_empty_and_oversized_reads_preserve_statement_boundaries(tmp_path):
    data = record(struct.pack("<3i", 1, 2, 3)) + record(struct.pack("<i", -7))
    path = tmp_path / "records.bin"
    path.write_bytes(data)
    with FortranReader(path, form="UNFORMATTED") as r:
        assert r.read(Integer(), format=None) == (1,)
        assert r.form == "unformatted" and r.modes is None
        assert (r.position.record, r.position.column, r.position.byte_offset) == (
            2,
            None,
            20,
        )
        assert r.read(Integer(), format=None) == (-7,)
        assert r.read_result(Integer(), format=None).condition is IOCondition.EOF
        assert r.position.endfile is EndfileState.AFTER
        r.backspace()
        assert r.position.endfile is EndfileState.AT
        r.backspace()
        assert r.read(Integer(), format=None) == (-7,)
        r.rewind()
        assert r.read_array(Integer(), count=0, format=None) == ()
        assert r.read(Integer(), format=None) == (-7,)
        r.rewind()
        result = r.read_result(*([Integer()] * 4), format=None)
        assert (
            result.condition is IOCondition.ERROR and result.values == (UNDEFINED,) * 4
        )
        assert result.position.knowledge is PositionKnowledge.INDETERMINATE
        with pytest.raises(ReaderStateError):
            r.read(Integer(), format=None)
        r.resynchronize()
        assert r.read_array(Integer(), count=3, format=None) == (1, 2, 3)
    assert r.state.lifecycle is ReaderLifecycle.CLOSED


def test_nested_transfer_and_zero_trip_stay_inside_one_record():
    plan = ReadPlan(
        Repeat(
            "columns", ReadPlan(Field("row1", Integer()), Field("row2", Integer())), 3
        )
    )
    r = reader(
        record(struct.pack("<6i", 11, 12, 21, 22, 31, 32))
        + record(struct.pack("<i", 99))
    )
    result = r.execute(plan, format=None)
    assert result.values == (((11, 12), (21, 22), (31, 32)),)
    assert result.destinations[2].path == ("columns", 1, "row1")
    assert r.read(Integer(), format=None) == (99,)
    r = reader(record(struct.pack("<3i", 0, 99, 88)) + record(struct.pack("<i", 77)))
    result = r.execute(
        ReadPlan(Field("n", Integer()), Repeat("values", Integer(), lambda c: c["n"])),
        format=None,
    )
    assert result.values == (0, ()) and r.read(Integer(), format=None) == (77,)


def test_empty_records_and_zero_length_effective_destinations():
    r = reader(record(b"") + record(b"") + record(struct.pack("<i", 77)))
    assert r.read(format=None) == ()
    assert r.read(Character(0), format=None) == ("",)
    assert r.read(Integer(), format=None) == (77,)
    assert (
        reader(record(b"")).read_result(Integer(), format=None).condition
        is IOCondition.ERROR
    )
    assert reader(b"").read_result(format=None).condition is IOCondition.EOF
    assert (
        reader(b"").read_result(Character(0), format=None).condition is IOCondition.EOF
    )


def test_no_record_reversion_or_character_padding_occurs():
    r = reader(record(b"AB") + record(b"CD"))
    assert r.read_result(Character(3), format=None).condition is IOCondition.ERROR
    r.rewind()
    assert r.read(Character(1), format=None) == ("A",)
    assert r.read(Character(2), format=None) == ("CD",)


def test_common_result_path_preserves_nan_until_a_later_error():
    nan = RealNaN("7F800001")
    raw = record(bytes.fromhex(nan.bits)[::-1])
    result = reader(raw).read_result(Real(), format=None)
    assert result.values == (nan,) and result.destinations[0].real.bits == nan.bits
    failed = reader(raw).read_result(Real(), Integer(), format=None)
    assert failed.condition is IOCondition.ERROR and failed.values == (
        UNDEFINED,
        UNDEFINED,
    )
    assert all(d.real is None for d in failed.destinations)


def test_forward_only_streams_use_bounded_discard_and_detect_truncation():
    class Spy(ForwardBytes):
        def __init__(self, data):
            super().__init__(data)
            self.requests = []

        def read(self, size):
            self.requests.append(size)
            return super().read(size)

    stream = Spy(record(b"A" * 200000) + record(struct.pack("<i", 7)))
    r = FortranReader.from_stream(stream, form="unformatted")
    assert r.read(Character(2), format=None) == ("AA",)
    assert r.position.byte_offset is None and r.position.record == 2
    assert r.read(Integer(), format=None) == (7,)
    assert max(stream.requests) <= 65536
    with pytest.raises(UnsupportedFeatureError):
        r.rewind()
    with pytest.raises(UnsupportedFeatureError):
        r.backspace()
    # Native seekable completion skips this absent suffix; a stream cannot do so.
    truncated = struct.pack("<i", 1000000) + b"A"
    result = FortranReader.from_stream(
        ForwardBytes(truncated), form="unformatted"
    ).read_result(Character(1), format=None)
    assert result.condition is IOCondition.ERROR and result.values == (UNDEFINED,)


def test_native_skipping_does_not_validate_ignored_payload_or_trailing_markers():
    raw = struct.pack("<i", 12) + struct.pack("<i", 1)
    r = reader(raw)
    assert r.read(Integer(), format=None) == (1,)
    assert r.position.byte_offset == 20
    assert r.read_result(Integer(), format=None).condition is IOCondition.EOF
    raw = struct.pack("<3i", 4, 1, -100) + record(struct.pack("<i", 2))
    r = reader(raw)
    assert r.read(Integer(), format=None) == (1,) and r.read(
        Integer(), format=None
    ) == (2,)


def test_missing_continuation_headers_terminate_instead_of_spinning():
    raw = struct.pack("<3i", -4, 1, 4)
    result = reader(raw).read_result(Integer(), format=None)
    assert result.condition is IOCondition.EOF and result.values == (UNDEFINED,)


def test_invalid_logical_bytes_are_never_python_truth_tested():
    result = reader(record(struct.pack("<i", 2))).read_result(Logical(), format=None)
    assert result.condition is IOCondition.ERROR and result.values == (UNDEFINED,)
    assert (
        result.diagnostic.category == "representation"
        and result.diagnostic.excerpt == "02000000"
    )


def test_primitive_diagnostic_starts_after_intervening_subrecord_markers():
    raw = (
        struct.pack("<i", -1)
        + b"A"
        + struct.pack("<i", 1)
        + struct.pack("<i", 4)
        + struct.pack("<i", 2)
        + struct.pack("<i", -4)
    )
    result = reader(raw).read_result(Character(1), Logical(), format=None)
    assert result.condition is IOCondition.ERROR
    assert result.diagnostic.position.byte_offset == 13
    assert result.diagnostic.path == ("_1",)


def test_binary_dependency_failure_retains_progress_and_requires_recovery():
    r = reader(record(struct.pack("<3i", 3, 10, 20)))
    plan = ReadPlan(
        Field("n", Integer()),
        Repeat("values", Integer(), lambda c: c["n"], initial=(0, 0)),
    )
    with pytest.raises(ReadPlanError) as caught:
        r.execute(plan, format=None)
    assert caught.value.progress.destinations[0].value == 3
    assert r.state.lifecycle is ReaderLifecycle.RECOVERY_REQUIRED
    with pytest.raises(ReaderStateError):
        r.read(Integer(), format=None)
    r.rewind()
    assert r.read(Integer(), format=None) == (3,)


def test_simple_and_detailed_binary_errors_agree():
    raw = record(struct.pack("<i", 1))
    expected = reader(raw).read_result(Integer(), Integer(), format=None)
    with pytest.raises(InputError) as caught:
        reader(raw).read(Integer(), Integer(), format=None)
    assert caught.value.result == expected
    assert expected.diagnostic.path == ("_1",)


@pytest.mark.parametrize(
    "operation,exception",
    [
        (lambda r: r.read(Integer()), UnsupportedFeatureError),
        (lambda r: r.read(Integer(), format="(I4)"), UnsupportedFeatureError),
        (lambda r: r.read(Integer(), format=3), TypeError),
        (
            lambda r: r.read(Integer(), format=None, decimal="POINT"),
            UnsupportedFeatureError,
        ),
        (
            lambda r: r.read(Integer(), format=None, rounding="UP"),
            UnsupportedFeatureError,
        ),
        (lambda r: r.read(Integer(), format=None, pad="YES"), UnsupportedFeatureError),
        (lambda r: r.read(float, format=None), TypeError),
        (
            lambda r: r.execute(ReadPlan(Repeat("x", Real(16), 0)), format=None),
            UnsupportedFeatureError,
        ),
        (
            lambda r: r.read_array(Real(16), count=0, format=None),
            UnsupportedFeatureError,
        ),
        (lambda r: r.read(Integer(), format=None, initial=(True,)), TypeError),
    ],
)
def test_static_binary_errors_consume_nothing(operation, exception):
    stream = ForwardBytes(record(struct.pack("<i", 7)))
    r = FortranReader.from_stream(stream, form="unformatted")
    with pytest.raises(exception):
        operation(r)
    assert stream.reads == 0 and r.state.lifecycle is ReaderLifecycle.READY
    assert r.read(Integer(), format=None) == (7,)


def test_connection_form_and_policies_are_explicit_before_consumption(tmp_path):
    stream = ForwardBytes(b"")
    for options in (
        {"modes": ConnectionModes()},
        {"text_policy": TextStreamPolicy()},
        {"access": "stream"},
        {"advancing": False},
    ):
        with pytest.raises(UnsupportedFeatureError):
            FortranReader.from_stream(stream, form="unformatted", **options)
    with pytest.raises(UnsupportedFeatureError):
        FortranReader.from_stream(io.StringIO(""), form="unformatted")
    with pytest.raises(UnsupportedFeatureError):
        FortranReader(tmp_path / "absent", form="unformatted", modes=ConnectionModes())
    with pytest.raises(UnsupportedFeatureError):
        FortranReader.from_stream(stream).read(Integer(), format=None)
    assert stream.reads == 0


def test_ownership_attached_origin_and_external_movement():
    stream = io.BytesIO(
        b"PREFIX" + record(struct.pack("<i", 5)) + record(struct.pack("<i", 6))
    )
    stream.seek(6)
    with FortranReader.from_stream(stream, form="unformatted") as r:
        assert r.read(Integer(), format=None) == (5,)
        r.rewind()
        assert r.read(Integer(), format=None) == (5,)
        r.backspace()
        assert r.position.byte_offset == 6
        stream.seek(0)
        with pytest.raises(ReaderStateError):
            r.read(Integer(), format=None)
        assert r.state.lifecycle is ReaderLifecycle.RECOVERY_REQUIRED
        r.resynchronize()
        assert r.read(Integer(), format=None) == (5,)
    assert not stream.closed
    owned = io.BytesIO(record(b""))
    with FortranReader.from_stream(owned, form="unformatted", owned=True) as r:
        r.read(format=None)
    assert owned.closed


def test_source_protocol_and_indeterminate_backspace_failure():
    source = UnformattedSource.from_stream(io.BytesIO(record(b"ABCD")))
    with pytest.raises(AttributeError):
        source.form = "formatted"
    source.begin()
    assert source.next_record().condition is IOCondition.OK
    assert source.take(2).data == b"AB"
    with pytest.raises(ReaderStateError):
        source.complete()
    assert source.finish_record().condition is IOCondition.OK
    assert source.complete().record == 2
    source.backspace()
    source.begin()
    source.next_record()
    source.finish_record()
    source.complete()
    assert source.position.byte_offset == 12
    bad = reader(struct.pack("<3i", 4, 1, 100))
    bad.read(Integer(), format=None)
    with pytest.raises(OSError):
        bad.backspace()
    assert bad.state.lifecycle is ReaderLifecycle.RECOVERY_REQUIRED
    assert bad.position.knowledge is PositionKnowledge.INDETERMINATE


def test_underlying_io_failure_returns_shared_input_error():
    class Broken(ForwardBytes):
        def read(self, size):
            raise OSError("unavailable")

    r = FortranReader.from_stream(Broken(b""), form="unformatted", identity="broken")
    result = r.read_result(Integer(), format=None)
    assert result.condition is IOCondition.ERROR and result.values == (UNDEFINED,)
    assert (
        result.diagnostic.category == "source" and result.diagnostic.source == "broken"
    )


def test_callbacks_cannot_reenter_or_reposition_binary_reader():
    r = reader(record(struct.pack("<2i", 1, 2)))

    def count(context):
        r.rewind()
        return 1

    with pytest.raises(ReadPlanError):
        r.execute(
            ReadPlan(Field("n", Integer()), Repeat("x", Integer(), count)), format=None
        )
    assert r.state.lifecycle is ReaderLifecycle.RECOVERY_REQUIRED
