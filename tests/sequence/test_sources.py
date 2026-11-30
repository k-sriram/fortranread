import io
from dataclasses import FrozenInstanceError

import pytest

from fortranread import (
    ConnectionModes,
    EndfileState,
    FormattedSource,
    IOCondition,
    PositionKnowledge,
    ProcessorProfile,
    ReaderLifecycle,
    ReaderStateError,
    TextStreamPolicy,
    UnsupportedFeatureError,
)


def read_one(source):
    source.begin()
    event = source.next_record()
    source.complete()
    return event


class ForwardBytes:
    def __init__(self, data):
        self.buffer = io.BytesIO(data)
        self.reads = 0
        self.closed = False

    def read(self, size):
        self.reads += 1
        return self.buffer.read(size)

    def seekable(self):
        return False

    def close(self):
        self.closed = True


class OpaqueText:
    """Only cookies returned by tell may be passed back to seek."""

    encoding = "latin-1"

    def __init__(self, data):
        self.buffer = io.StringIO(data)
        self.cookies = {}
        self.seeks = []
        self.reads = 0

    def read(self, size):
        self.reads += 1
        return self.buffer.read(size)

    def seekable(self):
        return True

    def tell(self):
        index = self.buffer.tell()
        cookie = f"opaque:{index * index + 17}:{index}"
        self.cookies[cookie] = index
        return cookie

    def seek(self, cookie, whence):
        assert whence == 0 and cookie in self.cookies
        self.seeks.append(cookie)
        self.buffer.seek(self.cookies[cookie])


@pytest.mark.parametrize(
    "data,records,terminators",
    [
        (b"", [], []),
        (b"\n", [""], ["\n"]),
        (b"\r\n", [""], ["\r\n"]),
        (b"\r", [""], ["\r"]),
        (b"A\nB\r\n\rC", ["A", "B", "", "C"], ["\n", "\r\n", "\r", ""]),
        (b"A\rB\r\nC\n", ["A", "B", "C"], ["\r", "\r\n", "\n"]),
        (b"A\r\r\nB", ["A", "", "B"], ["\r", "\r\n", ""]),
        (b"A\x00\xff ", ["A\x00\xff "], [""]),
    ],
)
@pytest.mark.parametrize("forward_only", [False, True])
def test_external_records_preserve_units_and_delimiters(
    data, records, terminators, forward_only
):
    stream = ForwardBytes(data) if forward_only else io.BytesIO(data)
    source = FormattedSource.from_stream(stream)
    for index, (text, terminator) in enumerate(zip(records, terminators), 1):
        event = read_one(source)
        assert event.condition is IOCondition.OK
        assert (event.record.index, event.record.text, event.record.terminator) == (
            index,
            text,
            terminator,
        )
        assert source.position.record == index + 1
    eof = read_one(source)
    assert eof.condition is IOCondition.EOF
    assert eof.position.endfile is EndfileState.AFTER
    assert source.state.lifecycle is ReaderLifecycle.READY
    assert (
        source.position.byte_offset is None
        if forward_only
        else source.position.byte_offset == len(data)
    )


def test_record_cursor_and_advancing_completion():
    source = FormattedSource.from_stream(io.BytesIO(b"1 2\r\n3 4 5 6\r7 8"))
    source.begin()
    record = source.next_record().record
    assert source.position.byte_offset == 0
    assert source.take(1) == "1"
    assert (
        source.position.record,
        source.position.column,
        source.position.byte_offset,
    ) == (1, 2, 1)
    record = source.next_record().record
    assert record.text == "3 4 5 6"
    assert record.start.byte_offset == 5
    assert source.take(1) == "3"
    position = source.complete()
    assert position.record == 3 and position.column == 1 and position.byte_offset == 13
    assert source.current_record is None
    assert read_one(source).record.text == "7 8"
    source.rewind()
    source.begin()
    source.next_record()
    assert source.take(999) == "1 2"
    assert source.take(1) == ""
    assert source.position.column == 4
    source.complete()


def test_empty_operation_has_no_implicit_record_effects():
    source = FormattedSource.from_stream(io.BytesIO(b"A\nB"))
    source.begin()
    source.complete()
    assert read_one(source).record.text == "A"
    source.begin()
    source.next_record()  # Engine explicitly requests an empty-list statement's record.
    source.complete()
    assert read_one(source).condition is IOCondition.EOF


@pytest.mark.parametrize("kind", ["bytes", "opaque", "wrapper"])
def test_backspace_endfile_and_rewind_sequences(kind):
    if kind == "bytes":
        source = FormattedSource.from_stream(io.BytesIO(b"A\r\n\rB"))
    elif kind == "opaque":
        source = FormattedSource.from_stream(
            OpaqueText("A\r\n\rB"), text_policy=TextStreamPolicy()
        )
    else:
        wrapper = io.TextIOWrapper(
            io.BytesIO(b"A\r\n\rB"), encoding="latin-1", newline=""
        )
        source = FormattedSource.from_stream(wrapper, text_policy=TextStreamPolicy())
    source.backspace()  # Initial-point backspace has no record to cross.
    assert read_one(source).record.text == "A"
    assert read_one(source).record.text == ""
    source.backspace()
    assert read_one(source).record.text == ""
    assert read_one(source).record.text == "B"
    assert read_one(source).condition is IOCondition.EOF
    assert source.backspace().endfile is EndfileState.AT
    assert read_one(source).condition is IOCondition.EOF
    source.backspace()
    source.backspace()
    # GNU's lone-CR extension uses LF boundaries for BACKSPACE.
    assert read_one(source).record.text == ""
    source.rewind()
    assert read_one(source).record.text == "A"
    if kind == "opaque":
        assert all(
            cookie.startswith("opaque:") for cookie in source._adapter.stream.seeks
        )


def test_read_after_endfile_is_not_a_permanent_eof_response():
    source = FormattedSource.from_stream(io.BytesIO(b""))
    assert read_one(source).condition is IOCondition.EOF
    error = read_one(source)
    assert error.condition is IOCondition.ERROR
    assert error.position.knowledge is PositionKnowledge.INDETERMINATE
    assert source.state.lifecycle is ReaderLifecycle.RECOVERY_REQUIRED
    with pytest.raises(ReaderStateError):
        source.begin()
    with pytest.raises(ReaderStateError):
        source.backspace()
    source.rewind()
    assert read_one(source).condition is IOCondition.EOF


def test_nonseekable_positioning_never_reads_or_discards_pending_units():
    stream = ForwardBytes(b"A\rB\n")
    source = FormattedSource.from_stream(stream)
    assert read_one(source).record.text == "A"
    reads = stream.reads
    for operation in (source.backspace, source.rewind, source.resynchronize):
        with pytest.raises(UnsupportedFeatureError):
            operation()
        assert stream.reads == reads
        assert source.position.record == 2
    assert read_one(source).record.text == "B"


def test_ownership_context_management_and_use_after_close(tmp_path):
    path = tmp_path / "records.dat"
    path.write_bytes(b"A\n")
    with FormattedSource.open(path) as source:
        assert source.owned
        stream = source._adapter.stream
        assert read_one(source).record.text == "A"
    assert stream.closed
    attached = io.BytesIO(b"A")
    with FormattedSource.from_stream(attached) as source:
        source.begin()
        source.next_record()
    assert not attached.closed
    assert source.state.lifecycle is ReaderLifecycle.CLOSED
    source.close()
    for operation in (
        source.begin,
        source.next_record,
        source.rewind,
        source.backspace,
        source.resynchronize,
    ):
        with pytest.raises(ReaderStateError):
            operation()
    owned = io.BytesIO(b"A")
    with FormattedSource.from_stream(owned, owned=True):
        pass
    assert owned.closed


def test_context_exception_aborts_then_closes_without_masking_failure():
    stream = io.BytesIO(b"A")
    source = FormattedSource.from_stream(stream)
    with pytest.raises(RuntimeError, match="original"):
        with source:
            source.begin()
            source.next_record()
            raise RuntimeError("original")
    assert source.state.lifecycle is ReaderLifecycle.CLOSED and not stream.closed


@pytest.mark.parametrize(
    "records,expected",
    [
        ("A\r\nB", ("A\r\nB",)),
        (["A ", "B "], ("A ", "B ")),
        ("", ("",)),
        ([], ()),
        (["", ""], ("", "")),
    ],
)
def test_internal_records_are_fixed_and_each_statement_restarts(records, expected):
    source = FormattedSource.internal(records)
    for _ in range(2):
        source.begin()
        for text in expected:
            record = source.next_record().record
            assert record.text == text and record.terminator == ""
        assert source.next_record().condition is IOCondition.EOF
        assert source.complete().endfile is EndfileState.UNKNOWN
    assert source.capabilities.internal and not source.capabilities.rewind


def test_internal_snapshot_and_external_memory_have_different_lifetimes():
    records = ["A", "B"]
    internal = FormattedSource.internal(records)
    records[0] = "Z"
    assert read_one(internal).record.text == "A"
    assert read_one(internal).record.text == "A"
    external = FormattedSource.from_stream(io.BytesIO(b"A\nB"))
    assert read_one(external).record.text == "A"
    assert read_one(external).record.text == "B"


@pytest.mark.parametrize(
    "records,error",
    [
        (["A", "BB"], ValueError),
        ("\u0100", ValueError),
        ([b"A"], TypeError),
        (b"A", TypeError),
        ((value for value in ["A"]), TypeError),
    ],
)
def test_invalid_internal_files_are_rejected(records, error):
    with pytest.raises(error):
        FormattedSource.internal(records)


def test_ordinary_internal_errors_restart_but_python_abort_requires_explicit_recovery():
    source = FormattedSource.internal("bad")
    source.begin()
    source.next_record()
    assert source.take(1) == "b"
    assert (
        source.complete(IOCondition.ERROR).knowledge is PositionKnowledge.INDETERMINATE
    )
    assert read_one(source).record.text == "bad"
    source.begin()
    source.next_record()
    source.take(1)
    source.abort()
    with pytest.raises(ReaderStateError):
        source.begin()
    for operation in (source.rewind, source.backspace):
        with pytest.raises(UnsupportedFeatureError):
            operation()
    source.resynchronize()
    assert read_one(source).record.text == "bad"


def test_external_abort_has_no_rollback_and_nonseekable_cannot_recover():
    stream = ForwardBytes(b"A\nB\n")
    source = FormattedSource.from_stream(stream)
    source.begin()
    source.next_record()
    source.abort()
    assert stream.buffer.tell() >= 2
    with pytest.raises(ReaderStateError):
        source.begin()
    with pytest.raises(UnsupportedFeatureError):
        source.resynchronize()
    seekable = FormattedSource.from_stream(io.BytesIO(b"A\nB"))
    seekable.begin()
    seekable.next_record()
    seekable.abort()
    seekable.rewind()
    assert read_one(seekable).record.text == "A"


def test_text_policies_are_explicit_and_validated_without_consumption():
    for stream in (
        io.StringIO("A"),
        io.TextIOWrapper(io.BytesIO(b"A"), encoding="latin-1", newline=""),
    ):
        before = stream.tell()
        with pytest.raises(UnsupportedFeatureError):
            FormattedSource.from_stream(stream)
        assert stream.tell() == before
    with pytest.raises(UnsupportedFeatureError):
        TextStreamPolicy(newline_translation=True)
    with pytest.raises(UnsupportedFeatureError):
        TextStreamPolicy(codec="utf-8")
    with pytest.raises(UnsupportedFeatureError):
        TextStreamPolicy(codec="no-such-codec")
    wrapper = io.TextIOWrapper(io.BytesIO(b"A"), encoding="utf-8", newline="")
    with pytest.raises(UnsupportedFeatureError):
        FormattedSource.from_stream(wrapper, text_policy=TextStreamPolicy())
    assert wrapper.tell() == 0
    stream = io.StringIO("A\x00\xff\r\nB")
    source = FormattedSource.from_stream(
        stream, text_policy=TextStreamPolicy(codec="iso-8859-1")
    )
    assert read_one(source).record.text == "A\x00\xff"
    assert source.position.byte_offset is None


def test_opaque_midrecord_positions_have_no_fabricated_seek_cookie():
    stream = OpaqueText("AB\r\nC")
    source = FormattedSource.from_stream(stream, text_policy=TextStreamPolicy())
    source.begin()
    record = source.next_record().record
    assert record.start.cookie.startswith("opaque:")
    assert source.position.cookie == record.start.cookie
    source.take(1)
    assert source.position.cookie is None and source.position.byte_offset is None
    assert source.position.column == 2
    source.complete()
    assert source.position.cookie == record.after.cookie
    assert source.position.record == 2


def test_a_bad_later_text_unit_does_not_invalidate_the_previous_cr_record():
    source = FormattedSource.from_stream(
        io.StringIO("A\r\u0100"), text_policy=TextStreamPolicy()
    )
    assert read_one(source).record.text == "A"
    error = read_one(source)
    assert (
        error.condition is IOCondition.ERROR and error.diagnostic.category == "source"
    )
    assert source.state.lifecycle is ReaderLifecycle.RECOVERY_REQUIRED


def test_stream_changes_require_resynchronization_and_discard_buffered_records():
    stream = io.BytesIO(b"ABC\nDEF")
    source = FormattedSource.from_stream(stream)
    source.begin()
    source.next_record()
    stream.seek(0)
    with pytest.raises(ReaderStateError, match="resynchronize"):
        source.take(1)
    assert source.state.lifecycle is ReaderLifecycle.RECOVERY_REQUIRED
    stream.write(b"XYZ")
    source.resynchronize()
    assert read_one(source).record.text == "XYZ"
    stream.seek(0)
    stream.write(b"NEW")
    stream.seek(4)  # Same-position modification requires caller-declared resync.
    source.resynchronize()
    assert read_one(source).record.text == "NEW"


def test_attachment_checkpoint_defines_the_connected_view():
    stream = io.BytesIO(b"PREFIX\nA\nB")
    stream.seek(7)
    source = FormattedSource.from_stream(stream)
    assert source.position.byte_offset == 7
    assert read_one(source).record.text == "A"
    source.rewind()
    assert read_one(source).record.text == "A"


def test_connection_metadata_and_api_errors_are_static():
    modes = ConnectionModes(decimal="comma", blank="zero", pad="no", rounding="nearest")
    source = FormattedSource.internal("A", modes=modes)
    assert (
        source.modes is modes
        and source.form == "formatted"
        and source.access == "sequential"
    )
    with pytest.raises(AttributeError):
        source.modes = ConnectionModes()
    with pytest.raises(FrozenInstanceError):
        modes.pad = "YES"
    with pytest.raises(ValueError):
        ConnectionModes(pad="maybe")
    with pytest.raises(TypeError):
        ConnectionModes(pad=True)
    stream = ForwardBytes(b"A")
    with pytest.raises(TypeError):
        FormattedSource.from_stream(stream, owned=1)
    with pytest.raises(TypeError):
        FormattedSource.from_stream(stream, modes="bad")
    assert stream.reads == 0
    profile = ProcessorProfile.load().to_dict()
    profile["measured"]["external_records"]["lf"]["records"] = "99"
    with pytest.raises(UnsupportedFeatureError):
        FormattedSource.from_stream(stream, profile=ProcessorProfile(profile))
    assert stream.reads == 0


def test_source_protocol_rejects_invalid_lifecycle_and_completion():
    source = FormattedSource.internal("A")
    with pytest.raises(ReaderStateError):
        source.next_record()
    with pytest.raises(ReaderStateError):
        source.take(1)
    source.begin()
    for operation in (source.begin, source.close, source.resynchronize):
        with pytest.raises(ReaderStateError):
            operation()
    with pytest.raises(UnsupportedFeatureError):
        source.complete(IOCondition.EOR)
    with pytest.raises(ValueError):
        source.complete(IOCondition.EOF)
    with pytest.raises(ValueError):
        source.take(True)
    source.next_record()
    source.next_record()
    with pytest.raises(ValueError):
        source.complete(IOCondition.OK)
    with pytest.raises(ReaderStateError):
        source.next_record()
    source.complete()


def test_complete_character_alphabet_and_multibyte_data_are_not_normalized():
    units = bytes(range(256)).decode("latin-1")
    internal = FormattedSource.internal(units)
    internal.begin()
    assert internal.next_record().record.text == units
    assert internal.take(256) == units
    internal.complete()
    data = bytes(code for code in range(256) if code not in (10, 13))
    assert (
        read_one(FormattedSource.from_stream(io.BytesIO(data))).record.text.encode(
            "latin-1"
        )
        == data
    )
    multibyte = read_one(
        FormattedSource.from_stream(io.BytesIO("é".encode("utf-8")))
    ).record.text
    assert len(multibyte) == 2 and multibyte.encode("latin-1") == "é".encode("utf-8")


def test_source_failures_publish_conditions_and_bounded_detection_context():
    class FailsDuringRead(ForwardBytes):
        def read(self, size):
            if self.buffer.tell() >= 300:
                raise OSError("expected read failure")
            return super().read(size)

    source = FormattedSource.from_stream(FailsDuringRead(b"A" * 400), identity="broken")
    error = read_one(source)
    assert error.condition is IOCondition.ERROR
    assert error.position.knowledge is PositionKnowledge.INDETERMINATE
    assert (
        error.diagnostic.position.record == 1
        and error.diagnostic.position.column == 301
    )
    assert error.diagnostic.source == "broken" and len(error.diagnostic.excerpt) == 256
    assert source.state.lifecycle is ReaderLifecycle.RECOVERY_REQUIRED


def test_invalid_stream_units_do_not_insert_empty_records_or_spin():
    class Nonblocking(ForwardBytes):
        def read(self, size):
            return None

    assert (
        read_one(FormattedSource.from_stream(Nonblocking(b""))).condition
        is IOCondition.ERROR
    )
    source = FormattedSource.from_stream(
        io.StringIO("A\u0100"), text_policy=TextStreamPolicy()
    )
    event = read_one(source)
    assert event.condition is IOCondition.ERROR and event.record is None
    assert event.diagnostic.position.column == 2


def test_failed_seek_marks_position_indeterminate_without_claiming_recovery():
    class BrokenSeek(io.BytesIO):
        broken = False

        def seek(self, *args):
            if self.broken:
                raise OSError("expected seek failure")
            return super().seek(*args)

    stream = BrokenSeek(b"A\nB")
    source = FormattedSource.from_stream(stream)
    read_one(source)
    stream.broken = True
    for operation in (source.rewind, source.resynchronize):
        with pytest.raises(OSError, match="seek failure"):
            operation()
        assert source.position.knowledge is PositionKnowledge.INDETERMINATE
    stream.broken = False
    source.rewind()
    assert read_one(source).record.text == "A"


def test_unverified_backspace_model_is_rejected_before_input_moves():
    data = ProcessorProfile.load().to_dict()
    data["compiler"]["sha256"] = "0" * 64
    stream = io.BytesIO(b"A\nB")
    source = FormattedSource.from_stream(stream, profile=ProcessorProfile(data))
    assert source.capabilities.rewind and not source.capabilities.backspace
    assert read_one(source).record.text == "A"
    checkpoint = stream.tell()
    with pytest.raises(UnsupportedFeatureError):
        source.backspace()
    assert stream.tell() == checkpoint
    assert read_one(source).record.text == "B"


def test_empty_file_endfile_repositioning_and_single_record_backspace():
    source = FormattedSource.from_stream(io.BytesIO(b""))
    assert read_one(source).condition is IOCondition.EOF
    source.backspace()
    source.backspace()
    assert read_one(source).condition is IOCondition.EOF
    for data in (b"A", b"A\n", b"A\r\n"):
        source = FormattedSource.from_stream(io.BytesIO(data))
        assert read_one(source).record.text == "A"
        source.backspace()
        assert read_one(source).record.text == "A"


def test_plan_dependency_abort_uses_shared_source_lifecycle():
    from fortranread import Field, Integer, ReadPlan, ReadPlanError, Repeat

    source = FormattedSource.from_stream(io.BytesIO(b", 1 2\nNEXT"))
    plan = ReadPlan(
        Field("count", Integer()),
        Repeat("samples", Integer(), lambda values: values["count"]),
    ).start(source.profile)
    source.begin()
    source.next_record()
    plan.next_destination()
    source.take(1)
    plan.retain()
    with pytest.raises(ReadPlanError) as caught:
        plan.next_destination()
    source.abort()
    assert caught.value.progress.aborted
    assert source.state.lifecycle is ReaderLifecycle.RECOVERY_REQUIRED
    with pytest.raises(ReaderStateError):
        source.begin()
    source.rewind()
    assert read_one(source).record.text == ", 1 2"
