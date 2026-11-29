"""Sequential formatted records, source ownership and positioning.

No tokens, numbers, fields, padding or formats are interpreted here. Input
engines explicitly acquire records and decide statement-completion effects.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType
from .typing import BinaryStream, TextStream

from ._streams import _Checkpoint, _StreamAdapter, TextStreamPolicy
from .errors import ReaderStateError, UnsupportedFeatureError
from .profiles import ProcessorProfile
from .results import Diagnostic, IOCondition
from .state import EndfileState, FilePosition, PositionKnowledge, ReaderLifecycle, ReaderState


@dataclass(frozen=True)
class ConnectionModes:
    decimal: str = "POINT"
    blank: str = "NULL"
    pad: str = "YES"
    rounding: str = "PROCESSOR_DEFINED"
    encoding: str = "UNKNOWN"

    def __post_init__(self) -> None:
        for key, allowed in (
            ("decimal", ("POINT", "COMMA")), ("blank", ("NULL", "ZERO")),
            ("pad", ("YES", "NO")), ("rounding", ("UP", "DOWN", "ZERO", "NEAREST",
                                                  "COMPATIBLE", "PROCESSOR_DEFINED")),
        ):
            value = getattr(self, key)
            if not isinstance(value, str):
                raise TypeError(f"{key} must be a string")
            value = value.upper()
            if value not in allowed:
                raise ValueError(f"invalid {key} mode {value!r}")
            object.__setattr__(self, key, value)
        if not isinstance(self.encoding, str):
            raise TypeError("encoding must be a string")

    @classmethod
    def from_profile(cls, profile: ProcessorProfile) -> ConnectionModes:
        if not isinstance(profile, ProcessorProfile):
            raise TypeError("profile must be a ProcessorProfile")
        modes = profile.data["measured"]["connection_modes"]
        return cls(modes["decimal"], modes["blank"], modes["pad"], modes["round"], modes["encoding"])


@dataclass(frozen=True)
class SourceCapabilities:
    internal: bool
    seekable: bool
    rewind: bool
    backspace: bool
    resynchronize: bool

    def __post_init__(self) -> None:
        if any(type(getattr(self, name)) is not bool for name in
               ("internal", "seekable", "rewind", "backspace", "resynchronize")):
            raise TypeError("source capabilities must be booleans")


@dataclass(frozen=True)
class SourceRecord:
    index: int
    text: str
    terminator: str
    start: FilePosition
    after: FilePosition

    def __post_init__(self) -> None:
        if type(self.index) is not int or self.index < 1:
            raise ValueError("record index must be a positive integer")
        if type(self.text) is not str or any(ord(char) > 255 for char in self.text):
            raise ValueError("record text must contain Latin-1 character units")
        if self.terminator not in ("", "\n", "\r", "\r\n"):
            raise ValueError("invalid formatted record terminator")
        if not isinstance(self.start, FilePosition) or not isinstance(self.after, FilePosition):
            raise TypeError("record checkpoints must be FilePosition instances")


@dataclass(frozen=True)
class RecordEvent:
    """A record-layer event using the shared condition and position model."""

    condition: IOCondition
    position: FilePosition
    record: SourceRecord | None = None
    diagnostic: Diagnostic | None = None

    def __post_init__(self) -> None:
        if self.condition not in (IOCondition.OK, IOCondition.EOF, IOCondition.ERROR) or not isinstance(self.condition, IOCondition):
            raise ValueError("record events support OK, EOF and ERROR")
        if not isinstance(self.position, FilePosition):
            raise TypeError("event position must be a FilePosition")
        if (self.condition is IOCondition.OK and not isinstance(self.record, SourceRecord) or
                self.condition is not IOCondition.OK and self.record is not None):
            raise ValueError("only a successful record event contains a record")
        if self.condition is IOCondition.ERROR and self.position.knowledge is not PositionKnowledge.INDETERMINATE:
            raise ValueError("source errors require an indeterminate resulting position")
        if self.diagnostic is not None and not isinstance(self.diagnostic, Diagnostic):
            raise TypeError("event diagnostic must be a Diagnostic")


def _profile(profile: ProcessorProfile | None, *, external: bool) -> ProcessorProfile:
    if profile is None:
        profile = ProcessorProfile.load()
    if not isinstance(profile, ProcessorProfile):
        raise TypeError("profile must be a ProcessorProfile")
    kind = profile.catalogue["default_character"]
    if kind not in profile.declaration_kinds("character"):
        raise UnsupportedFeatureError("formatted sources require the verified Latin-1 character model")
    if external:
        reference = ProcessorProfile.load().data["measured"]["external_records"]
        if profile.data["measured"]["external_records"] != reference:
            raise UnsupportedFeatureError("external record conventions have no implemented adapter")
    elif not profile.data["measured"]["characters"]["all_internal_codes_preserved"]:
        raise UnsupportedFeatureError("internal character preservation is not established")
    return profile


class FormattedSource:
    """An engine-facing source for sequential advancing formatted input.

    Use open(), from_stream() or internal(). An attached stream's current
    checkpoint is the connection's initial point. Exclusive stream access is
    required until close or explicit resynchronization.
    """

    form = "formatted"
    access = "sequential"
    advancing = True
    __slots__ = ("_profile", "_modes", "_identity", "_adapter", "_records", "_internal_scalar", "_owned",
                 "_capabilities", "_current", "_column", "_next_index", "_endfile",
                 "_condition", "_aborted", "_state", "_scan_position", "_scan_excerpt", "_replay", "_record_units")

    def __init__(self) -> None:
        raise TypeError("use FormattedSource.open(), from_stream() or internal()")

    @classmethod
    def _create(cls, profile, modes, identity, adapter, records, owned):
        obj = object.__new__(cls)
        obj._profile = profile
        obj._modes = ConnectionModes.from_profile(profile) if modes is None else modes
        if not isinstance(obj._modes, ConnectionModes):
            raise TypeError("modes must be ConnectionModes")
        if identity is not None and not isinstance(identity, str):
            raise TypeError("source identity must be a string")
        obj._identity = identity
        obj._adapter = adapter
        obj._records = records
        obj._internal_scalar = None
        obj._owned = owned
        internal = records is not None
        seekable = adapter is not None and adapter.seekable
        measured = ProcessorProfile.load().data["compiler"]
        known_backspace = profile.policy_id is not None or all(profile.data["compiler"][key] == measured[key]
                              for key in ("version", "target", "sha256"))
        obj._capabilities = SourceCapabilities(internal, seekable, seekable, seekable and known_backspace,
                                              internal or seekable)
        obj._current = None
        obj._column = 0
        obj._next_index = 1
        obj._endfile = EndfileState.UNKNOWN if internal else EndfileState.BEFORE
        obj._condition = IOCondition.OK
        obj._aborted = False
        obj._scan_position = None
        obj._scan_excerpt = ""
        obj._replay = None
        obj._record_units = 0
        obj._state = ReaderState(position=obj._boundary_position())
        return obj

    @classmethod
    def open(cls, path: str | Path, *, profile: ProcessorProfile | None = None,
             modes: ConnectionModes | None = None) -> FormattedSource:
        selected = _profile(profile, external=True)
        if modes is not None and not isinstance(modes, ConnectionModes):
            raise TypeError("modes must be ConnectionModes")
        stream = Path(path).open("rb")
        try:
            return cls._create(selected, modes, str(Path(path)), _StreamAdapter(stream, None), None, True)
        except Exception:
            stream.close()
            raise

    @classmethod
    def from_stream(cls, stream: BinaryStream | TextStream, *, profile: ProcessorProfile | None = None,
                    text_policy: TextStreamPolicy | None = None, owned: bool = False,
                    modes: ConnectionModes | None = None, identity: str | None = None) -> FormattedSource:
        if type(owned) is not bool:
            raise TypeError("owned must be bool")
        selected = _profile(profile, external=True)
        return cls._create(selected, modes, identity, _StreamAdapter(stream, text_policy), None, owned)

    @classmethod
    def internal(cls, records: str | Sequence[str], *, profile: ProcessorProfile | None = None,
                 modes: ConnectionModes | None = None, identity: str | None = None) -> FormattedSource:
        selected = _profile(profile, external=False)
        if isinstance(records, str):
            frozen = (records,)
        elif isinstance(records, Sequence) and not isinstance(records, (bytes, bytearray)):
            frozen = tuple(records)
        else:
            raise TypeError("internal file must be a string or sequence of strings")
        length = len(frozen[0]) if frozen and isinstance(frozen[0], str) else 0
        for record in frozen:
            if type(record) is not str:
                raise TypeError("internal records must be strings")
            if len(record) != length or any(ord(char) > 255 for char in record):
                raise ValueError("internal records must have equal lengths in Latin-1 units")
        obj = cls._create(selected, modes, identity, None, frozen, False)
        obj._internal_scalar = isinstance(records, str)
        return obj

    @property
    def profile(self) -> ProcessorProfile:
        return self._profile

    @property
    def modes(self) -> ConnectionModes:
        return self._modes

    @property
    def record_count(self) -> int | None:
        """Snapshot size for an internal file; unknown for external streams."""
        return len(self._records) if self._records is not None else None

    @property
    def internal_scalar(self) -> bool | None:
        """Scalar versus array internal file; None for an external connection."""
        return self._internal_scalar

    @property
    def record_length(self) -> int | None:
        """Fixed internal record length, zero for an empty array, or None externally."""
        return len(self._records[0]) if self._records else 0 if self._records is not None else None

    @property
    def identity(self) -> str | None:
        return self._identity

    @property
    def capabilities(self) -> SourceCapabilities:
        return self._capabilities

    @property
    def state(self) -> ReaderState:
        return self._state

    @property
    def position(self) -> FilePosition:
        return self._state.position

    @property
    def current_record(self) -> SourceRecord | None:
        return self._current

    @property
    def owned(self) -> bool:
        return self._owned

    def _position(self, index: int, column: int, checkpoint: _Checkpoint) -> FilePosition:
        return FilePosition(PositionKnowledge.KNOWN, record=index, column=column,
                            byte_offset=checkpoint.offset, cookie=checkpoint.cookie, endfile=self._endfile)

    def _boundary_position(self) -> FilePosition:
        if self._replay is not None:
            record, column, _ = self._replay
            start = record.start
            return self._position(record.index, column + 1, _Checkpoint(
                offset=start.byte_offset + column if start.byte_offset is not None else None,
                cookie=start.cookie if column == 0 else None))
        checkpoint = self._adapter.boundary if self._adapter is not None else _Checkpoint()
        return self._position(self._next_index, 1, checkpoint)

    def _require(self, lifecycle: ReaderLifecycle) -> None:
        if self._state.lifecycle is not lifecycle:
            raise ReaderStateError(f"source is {self._state.lifecycle.value}; expected {lifecycle.value}")

    def _check_stream(self) -> None:
        if self._adapter is not None:
            try:
                self._adapter.check_position()
            except (OSError, TypeError, ValueError, ReaderStateError):
                self._state = ReaderState(ReaderLifecycle.RECOVERY_REQUIRED, FilePosition.indeterminate())
                self._aborted = True
                raise ReaderStateError("source changed outside the connection; explicitly resynchronize it") from None

    def begin(self) -> None:
        if self._records is not None:
            if self._state.lifecycle in (ReaderLifecycle.EXECUTING, ReaderLifecycle.CLOSED) or self._aborted:
                raise ReaderStateError("internal source is executing, closed or requires explicit abort recovery")
            self._reset()
        self._require(ReaderLifecycle.READY)
        self._check_stream()
        self._condition = IOCondition.OK
        self._state = self._state.begin()

    def _external_record(self) -> SourceRecord | None:
        adapter = self._adapter
        start = adapter.boundary
        units = []
        terminator = ""
        while True:
            self._scan_position = self._position(self._next_index, len(units) + 1, adapter.boundary)
            item = adapter.unit()
            unit = item[0]
            if not unit:
                if not units:
                    return None
                break
            if unit == "\n":
                terminator = unit
                break
            if unit == "\r":
                terminator = unit
                self._scan_position = self._position(self._next_index + 1, 1, adapter.boundary)
                following = adapter.unit()
                if following[0] == "\n":
                    terminator += "\n"
                elif following[0]:
                    adapter.pushback(following)
                break
            unit.encode("latin-1", errors="strict")
            units.append(unit)
            if len(self._scan_excerpt) < 256:
                self._scan_excerpt += unit
        return SourceRecord(self._next_index, "".join(units), terminator,
                            self._position(self._next_index, 1, start),
                            self._position(self._next_index + 1, 1, adapter.boundary))

    def next_record(self) -> RecordEvent:
        self._require(ReaderLifecycle.EXECUTING)
        if self._condition is not IOCondition.OK:
            raise ReaderStateError("complete the current condition before requesting another record")
        self._check_stream()
        detection = self._boundary_position()
        self._scan_position = None
        self._scan_excerpt = ""
        column = 0
        try:
            if self._records is None and self._endfile is EndfileState.AFTER:
                raise OSError("sequential input after endfile requires positioning")
            if self._replay is not None:
                record, column, self._record_units = self._replay
                self._replay = None
                self._next_index = record.index
            elif self._records is None:
                self._record_units = self._adapter.boundary.units
                record = self._external_record()
            elif self._next_index > len(self._records):
                record = None
            else:
                record = SourceRecord(self._next_index, self._records[self._next_index - 1], "",
                                      detection, self._position(self._next_index + 1, 1, _Checkpoint()))
        except (OSError, UnicodeError, TypeError, ValueError) as error:
            self._condition = IOCondition.ERROR
            self._current = None
            self._state = ReaderState(ReaderLifecycle.EXECUTING, FilePosition.indeterminate())
            return RecordEvent(IOCondition.ERROR, self.position,
                               diagnostic=Diagnostic(str(error), position=self._scan_position or detection,
                                                     source=self.identity, category="source",
                                                     excerpt=self._scan_excerpt))
        self._current = record
        self._column = 0
        if record is None:
            self._condition = IOCondition.EOF
            if self._records is None:
                self._endfile = EndfileState.AFTER
            self._state = ReaderState(ReaderLifecycle.EXECUTING, self._boundary_position())
            return RecordEvent(IOCondition.EOF, self.position,
                               diagnostic=Diagnostic("end of file", source=self.identity, category="endfile"))
        self._next_index += 1
        self._state = ReaderState(ReaderLifecycle.EXECUTING, record.start)
        if column:
            self.position_column(column + 1)
        return RecordEvent(IOCondition.OK, self.position, record)

    def _replay_record(self, column: int) -> None:
        """Retain unread buffered units after the GNU padded-backtab effect."""
        self._require(ReaderLifecycle.EXECUTING)
        if self._records is not None or self._current is None or not 0 <= column <= len(self._current.text):
            raise ReaderStateError("record replay requires an external buffered position")
        self._replay = self._current, column, self._record_units
        self._next_index = self._current.index

    def _discard_to_lf(self, *, detect_endfile: bool = False) -> RecordEvent | None:
        """Apply GNU's advancing discard after a lone CR.

        A field which already encountered EOR does not need this operation.
        List input and a transferred PAD=YES formatted field defer an endfile
        condition to the next acquisition. Empty formatted input and PAD=NO
        instead detect it while finishing the statement.
        """
        self._require(ReaderLifecycle.EXECUTING)
        self._check_stream()
        previous = ""
        try:
            while True:
                unit = self._adapter.unit()[0]
                if not unit:
                    if detect_endfile:
                        return self.next_record()
                    break
                if unit == "\r":
                    self._next_index += 1
                elif unit == "\n":
                    if previous != "\r":
                        self._next_index += 1
                    break
                previous = unit
        except (OSError, UnicodeError, TypeError, ValueError) as error:
            self._condition = IOCondition.ERROR
            self._state = ReaderState(ReaderLifecycle.EXECUTING, FilePosition.indeterminate())
            return RecordEvent(IOCondition.ERROR, self.position,
                               diagnostic=Diagnostic(str(error), source=self.identity, category="source"))
        return None

    def take(self, count: int) -> str:
        """Consume at most count available units, without padding or crossing records."""
        if type(count) is not int or count < 0:
            raise ValueError("unit count must be a nonnegative integer")
        self._require(ReaderLifecycle.EXECUTING)
        if self._current is None:
            raise ReaderStateError("acquire a record before consuming units")
        self._check_stream()
        text = self._current.text[self._column:self._column + count]
        self._column += len(text)
        start = self._current.start
        checkpoint = _Checkpoint(
            offset=(start.byte_offset + self._column if start.byte_offset is not None and
                    self._column <= len(self._current.text) else None),
            cookie=start.cookie if self._column == 0 else None,
        )
        self._state = ReaderState(ReaderLifecycle.EXECUTING,
                                 self._position(self._current.index, self._column + 1, checkpoint))
        return text

    def skip(self, count: int) -> FilePosition:
        """Move forward within one logical record, including virtual columns.

        No record is crossed and no padding is returned. An internal boundary
        can be positioned before its record is acquired by an input engine.
        """
        if type(count) is not int or count < 0:
            raise ValueError("position count must be a nonnegative integer")
        return self.position_column(self._column + count + 1)

    def position_column(self, column: int) -> FilePosition:
        """Set a one-based logical column within the buffered current record.

        Moving backward reuses character units; it never adjusts a text cookie
        or seeks the underlying stream. Internal virtual positions are allowed.
        """
        if type(column) is not int or column < 1:
            raise ValueError("column must be a positive integer")
        self._require(ReaderLifecycle.EXECUTING)
        if self._condition is not IOCondition.OK:
            raise ReaderStateError("complete the current condition before positioning")
        if self._current is None and self._records is None:
            raise ReaderStateError("acquire an external record before positioning")
        self._check_stream()
        self._column = column - 1
        if self._current is None:
            position = self._position(self._next_index, self._column + 1, _Checkpoint())
        else:
            start = self._current.start
            checkpoint = _Checkpoint(
                offset=(start.byte_offset + self._column if start.byte_offset is not None and
                        self._column <= len(self._current.text) else None),
                cookie=start.cookie if self._column == 0 else None)
            position = self._position(self._current.index, self._column + 1, checkpoint)
        self._state = ReaderState(ReaderLifecycle.EXECUTING, position)
        return position

    def finish_internal_record(self, count: int = 1) -> FilePosition:
        """End a logical internal record without requiring a following one.

        Format controls can advance beyond the snapshot without performing a
        data transfer. A subsequent next_record still diagnoses exhaustion.
        """
        if type(count) is not int or count < 0:
            raise ValueError("record count must be a nonnegative integer")
        self._require(ReaderLifecycle.EXECUTING)
        if self._records is None:
            raise UnsupportedFeatureError("this operation requires an internal file")
        if self._condition is not IOCondition.OK:
            raise ReaderStateError("complete the current condition before positioning")
        if not count:
            return self.position
        self._next_index += count if self._current is None else count - 1
        self._current = None
        self._column = 0
        self._state = ReaderState(ReaderLifecycle.EXECUTING, self._boundary_position())
        return self.position

    def internal_endfile(self) -> RecordEvent:
        """Record an internal EOF detected by the input engine, without reading.

        The named processor's PAD=NO transfer from a zero-length internal
        record is one such condition. This does not create a data record.
        """
        self._require(ReaderLifecycle.EXECUTING)
        if self._records is None:
            raise UnsupportedFeatureError("this operation requires an internal file")
        if self._condition is not IOCondition.OK:
            raise ReaderStateError("complete the current condition first")
        if self._current is not None:
            self._next_index = self._current.index
        self._current = None
        self._column = 0
        self._condition = IOCondition.EOF
        self._state = ReaderState(ReaderLifecycle.EXECUTING, self._boundary_position())
        return RecordEvent(IOCondition.EOF, self.position,
                           diagnostic=Diagnostic("end of internal file", position=self.position,
                                                 source=self.identity, category="endfile"))

    def complete(self, condition: IOCondition | None = None) -> FilePosition:
        self._require(ReaderLifecycle.EXECUTING)
        if condition is None:
            condition = self._condition
        if not isinstance(condition, IOCondition):
            raise TypeError("condition must be IOCondition")
        if condition is IOCondition.EOR:
            raise UnsupportedFeatureError("formatted sources currently support advancing input only")
        if self._condition is not IOCondition.OK and condition not in (self._condition, IOCondition.ERROR):
            raise ValueError("statement completion cannot hide its source condition")
        if condition is IOCondition.EOF and self._condition is not IOCondition.EOF:
            raise ValueError("EOF completion requires an encountered end of file")
        if condition is not IOCondition.ERROR:
            self._check_stream()
        position = FilePosition.indeterminate() if condition is IOCondition.ERROR else self._boundary_position()
        self._current = None
        self._state = self._state.complete(position)
        return position

    def abort(self) -> None:
        self._require(ReaderLifecycle.EXECUTING)
        self._current = None
        self._aborted = True
        self._state = self._state.abort()

    def _reset(self) -> None:
        self._replay = None
        self._record_units = 0
        self._current = None
        self._column = 0
        self._next_index = 1
        self._endfile = EndfileState.UNKNOWN if self._records is not None else EndfileState.BEFORE
        self._condition = IOCondition.OK
        self._aborted = False
        self._state = ReaderState(position=self._boundary_position())

    def _positionable(self, supported: bool) -> None:
        if self._state.lifecycle in (ReaderLifecycle.EXECUTING, ReaderLifecycle.CLOSED):
            raise ReaderStateError("cannot reposition an executing or closed source")
        if not supported:
            raise UnsupportedFeatureError("this source does not support the requested positioning operation")

    def rewind(self) -> FilePosition:
        self._positionable(self.capabilities.rewind)
        try:
            self._adapter.rewind()
        except (OSError, TypeError, ValueError):
            self._state = ReaderState(ReaderLifecycle.RECOVERY_REQUIRED, FilePosition.indeterminate())
            raise
        self._reset()
        return self.position

    def backspace(self) -> FilePosition:
        self._positionable(self.capabilities.backspace)
        self._require(ReaderLifecycle.READY)
        self._check_stream()
        if self._endfile is EndfileState.AFTER:
            self._endfile = EndfileState.AT
            self._state = ReaderState(position=self._boundary_position())
            return self.position
        boundary_units = (self._replay[2] + self._replay[1] if self._replay is not None else
                          self._adapter.boundary.units)
        try:
            self._adapter.rewind()
            record_index = candidate_index = 1
            candidate = self._adapter.origin
            pending_lf = None
            previous = ""
            # The verified GNU representation searches LF boundaries before the
            # final unit. Rescan with constant history and exact checkpoints;
            # this also reproduces its lone-CR extension's BACKSPACE behavior.
            while self._adapter.boundary.units != boundary_units:
                unit, _, after = self._adapter.unit()
                if not unit:
                    raise OSError("source changed while locating the previous record")
                unit.encode("latin-1", errors="strict")
                if pending_lf is not None:
                    candidate, candidate_index = pending_lf
                    pending_lf = None
                if unit == "\r" or unit == "\n" and previous != "\r":
                    record_index += 1
                if unit == "\n":
                    pending_lf = (after, record_index)
                previous = unit
            self._adapter.restore(candidate)
            self._reset()
            self._next_index = candidate_index
            self._state = ReaderState(position=self._boundary_position())
        except (OSError, UnicodeError, TypeError, ValueError):
            self._state = ReaderState(ReaderLifecycle.RECOVERY_REQUIRED, FilePosition.indeterminate())
            raise
        return self.position

    def resynchronize(self) -> FilePosition:
        """Discard buffered state and restore this connection's initial point."""
        self._positionable(self.capabilities.resynchronize)
        if self._adapter is not None:
            return self.rewind()
        self._reset()
        return self.position

    def close(self) -> None:
        state = self._state.close()
        if self._state.lifecycle is not ReaderLifecycle.CLOSED and self._owned:
            try:
                self._adapter.stream.close()
            finally:
                self._state = state
                self._current = None
                self._replay = None
        else:
            self._state = state
            self._current = None
            self._replay = None

    def __enter__(self) -> FormattedSource:
        if self._state.lifecycle is ReaderLifecycle.CLOSED:
            raise ReaderStateError("source is closed")
        return self

    def __exit__(self, exc_type: type[BaseException] | None, exc_value: BaseException | None,
                 traceback: TracebackType | None) -> None:
        if self._state.lifecycle is ReaderLifecycle.EXECUTING:
            self.abort()
        self.close()
