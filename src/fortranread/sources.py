"""Sequential formatted records, source ownership and positioning.

No tokens, numbers, fields, padding or formats are interpreted here. Input
engines explicitly acquire records and decide statement-completion effects.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType
from typing import cast

from ._streams import TextStreamPolicy as TextStreamPolicy
from ._streams import _Checkpoint, _StreamAdapter
from .errors import ReaderStateError, UnsupportedFeatureError
from .profiles import ProcessorProfile
from .results import Diagnostic, IOCondition
from .state import (
    EndfileState,
    FilePosition,
    PositionKnowledge,
    ReaderLifecycle,
    ReaderState,
)
from .typing import BinaryStream, TextStream


@dataclass(frozen=True)
class ConnectionModes:
    """Immutable default modes for a formatted connection.

    A statement may override these defaults without changing the connection.
    String choices except encoding are normalized to uppercase.

    Parameters
    ----------
    decimal : str, default "POINT"
        "POINT" uses a decimal point and "COMMA" a decimal comma.
    blank : str, default "NULL"
        "NULL" ignores numeric-field blanks; "ZERO" treats them as zeros.
    pad : str, default "YES"
        "YES" permits virtual blanks beyond a short record. "NO" leaves a short
        transfer to report the applicable input condition.
    rounding : str, default "PROCESSOR_DEFINED"
        One of "NEAREST", "COMPATIBLE", "UP", "DOWN", "ZERO" or
        "PROCESSOR_DEFINED". Effective real rounding follows the profile policy.
    encoding : str, default "UNKNOWN"
        Fortran connection mode, distinct from a text stream's Python codec.
        The reader supports "UNKNOWN" and "DEFAULT"; constructing this object
        alone does not check whether an arbitrary encoding name is supported.

    Raises
    ------
    TypeError, ValueError
        A mode has the wrong type or an invalid choice.
    """

    decimal: str = "POINT"
    blank: str = "NULL"
    pad: str = "YES"
    rounding: str = "PROCESSOR_DEFINED"
    encoding: str = "UNKNOWN"

    def __post_init__(self) -> None:
        """Normalize and validate formatted mode choices and the encoding type."""
        for key, allowed in (
            ("decimal", ("POINT", "COMMA")),
            ("blank", ("NULL", "ZERO")),
            ("pad", ("YES", "NO")),
            (
                "rounding",
                ("UP", "DOWN", "ZERO", "NEAREST", "COMPATIBLE", "PROCESSOR_DEFINED"),
            ),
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
        """Build connection defaults from a profile's measured connection modes.

        Parameters
        ----------
        profile : ProcessorProfile
            Profile supplying decimal, blank, pad, rounding and encoding defaults.

        Returns
        -------
        ConnectionModes
            Immutable normalized connection defaults.
        """
        if not isinstance(profile, ProcessorProfile):
            raise TypeError("profile must be a ProcessorProfile")
        modes = profile.data["measured"]["connection_modes"]
        return cls(
            modes["decimal"],
            modes["blank"],
            modes["pad"],
            modes["round"],
            modes["encoding"],
        )


@dataclass(frozen=True)
class SourceCapabilities:
    """Immutable capabilities of a particular attached source.

    Parameters
    ----------
    internal : bool
        Whether input is an internal character snapshot.
    seekable : bool
        Whether the external stream supports usable seek/tell checkpoints.
    rewind : bool
        Whether REWIND to the connection's initial point is available.
    backspace : bool
        Whether the source supports the selected profile's BACKSPACE behavior.
    resynchronize : bool
        Whether explicit recovery can establish the connection's initial point.

    Notes
    -----
    These flags describe operations offered by the source, not every operation
    that an underlying Python stream might happen to implement.
    """

    internal: bool
    seekable: bool
    rewind: bool
    backspace: bool
    resynchronize: bool

    def __post_init__(self) -> None:
        """Require a boolean value for every capability flag."""
        if any(
            type(getattr(self, name)) is not bool
            for name in ("internal", "seekable", "rewind", "backspace", "resynchronize")
        ):
            raise TypeError("source capabilities must be booleans")


@dataclass(frozen=True)
class SourceRecord:
    r"""Immutable physical or internal formatted input record.

    Parameters
    ----------
    index : int
        One-based record number within the connection.
    text : str
        Latin-1 input units, excluding the external record terminator.
    terminator : str
        "\n", "\r", "\r\n", or an empty string. Internal records and an
        unterminated final external record use an empty string.
    start : FilePosition
        Position at the beginning of the record's contents.
    after : FilePosition
        Position after the physical record, including any terminator. This is not
        necessarily the active statement's current position.
    """

    index: int
    text: str
    terminator: str
    start: FilePosition
    after: FilePosition

    def __post_init__(self) -> None:
        """Validate the index, Latin-1 contents, terminator and record checkpoints."""
        if type(self.index) is not int or self.index < 1:
            raise ValueError("record index must be a positive integer")
        if type(self.text) is not str or any(ord(char) > 255 for char in self.text):
            raise ValueError("record text must contain Latin-1 character units")
        if self.terminator not in ("", "\n", "\r", "\r\n"):
            raise ValueError("invalid formatted record terminator")
        if not isinstance(self.start, FilePosition) or not isinstance(
            self.after, FilePosition
        ):
            raise TypeError("record checkpoints must be FilePosition instances")


@dataclass(frozen=True)
class RecordEvent:
    """Result of formatted record acquisition, before typed conversion.

    Parameters
    ----------
    condition : IOCondition
        OK, EOF or ERROR. EOR is outside the advancing source interface.
    position : FilePosition
        Event position; indeterminate after ERROR.
    record : SourceRecord or None, default None
        Acquired record on OK; absent for EOF or ERROR.
    diagnostic : Diagnostic or None, default None
        Descriptive context for a source condition.
    """

    condition: IOCondition
    position: FilePosition
    record: SourceRecord | None = None
    diagnostic: Diagnostic | None = None

    def __post_init__(self) -> None:
        """Validate record presence, condition and source position consistency."""
        if self.condition not in (
            IOCondition.OK,
            IOCondition.EOF,
            IOCondition.ERROR,
        ) or not isinstance(self.condition, IOCondition):
            raise ValueError("record events support OK, EOF and ERROR")
        if not isinstance(self.position, FilePosition):
            raise TypeError("event position must be a FilePosition")
        if (
            self.condition is IOCondition.OK
            and not isinstance(self.record, SourceRecord)
            or self.condition is not IOCondition.OK
            and self.record is not None
        ):
            raise ValueError("only a successful record event contains a record")
        if (
            self.condition is IOCondition.ERROR
            and self.position.knowledge is not PositionKnowledge.INDETERMINATE
        ):
            raise ValueError(
                "source errors require an indeterminate resulting position"
            )
        if self.diagnostic is not None and not isinstance(self.diagnostic, Diagnostic):
            raise TypeError("event diagnostic must be a Diagnostic")


def _profile(profile: ProcessorProfile | None, *, external: bool) -> ProcessorProfile:
    if profile is None:
        profile = ProcessorProfile.load()
    if not isinstance(profile, ProcessorProfile):
        raise TypeError("profile must be a ProcessorProfile")
    kind = profile.catalogue["default_character"]
    if kind not in profile.declaration_kinds("character"):
        raise UnsupportedFeatureError(
            "formatted sources require the verified Latin-1 character model"
        )
    if external:
        reference = ProcessorProfile.load().data["measured"]["external_records"]
        if profile.data["measured"]["external_records"] != reference:
            raise UnsupportedFeatureError(
                "external record conventions have no implemented adapter"
            )
    elif not profile.data["measured"]["characters"]["all_internal_codes_preserved"]:
        raise UnsupportedFeatureError(
            "internal character preservation is not established"
        )
    return profile


class FormattedSource:
    """Record and positioning services for sequential advancing formatted input.

    Use open, from_stream or internal; direct construction is unsupported. Most
    applications use FortranReader, which composes these services with an input
    engine. A source manages records and connection state, not value conversion
    or the full semantics of a READ statement.

    An attached stream's current checkpoint becomes the connection's initial point.
    Require exclusive access until close or explicit resynchronization. Binary
    streams preserve input units directly; decoded streams require TextStreamPolicy.
    An internal file snapshots character records and restarts for each statement.

    Attributes
    ----------
    form : str
        Always "formatted".
    access : str
        Always "sequential".
    advancing : bool
        Always True.
    """

    _profile: ProcessorProfile
    _modes: ConnectionModes
    _identity: str | None
    _adapter: _StreamAdapter | None
    _records: tuple[str, ...] | None
    _internal_scalar: bool | None
    _owned: bool
    _capabilities: SourceCapabilities
    _current: SourceRecord | None
    _column: int
    _next_index: int
    _endfile: EndfileState
    _condition: IOCondition
    _aborted: bool
    _scan_position: FilePosition | None
    _scan_excerpt: str
    _replay: tuple[SourceRecord, int, int] | None
    _record_units: int
    _state: ReaderState

    form = "formatted"
    access = "sequential"
    advancing = True
    __slots__ = (
        "_profile",
        "_modes",
        "_identity",
        "_adapter",
        "_records",
        "_internal_scalar",
        "_owned",
        "_capabilities",
        "_current",
        "_column",
        "_next_index",
        "_endfile",
        "_condition",
        "_aborted",
        "_state",
        "_scan_position",
        "_scan_excerpt",
        "_replay",
        "_record_units",
    )

    def __init__(self) -> None:
        """Reject direct construction with TypeError.

        Use open, from_stream or internal to establish a connection.
        """
        raise TypeError("use FormattedSource.open(), from_stream() or internal()")

    @classmethod
    def _create(
        cls,
        profile: ProcessorProfile,
        modes: ConnectionModes | None,
        identity: str | None,
        adapter: _StreamAdapter | None,
        records: tuple[str, ...] | None,
        owned: bool,
    ) -> FormattedSource:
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
        known_backspace = profile.policy_id is not None or all(
            profile.data["compiler"][key] == measured[key]
            for key in ("version", "target", "sha256")
        )
        obj._capabilities = SourceCapabilities(
            internal,
            seekable,
            seekable,
            seekable and known_backspace,
            internal or seekable,
        )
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
    def open(
        cls,
        path: str | Path,
        *,
        profile: ProcessorProfile | None = None,
        modes: ConnectionModes | None = None,
    ) -> FormattedSource:
        """Open an owned external formatted file.

        Parameters
        ----------
        path : str or pathlib.Path
            File opened in binary input mode. The source owns and closes this stream.
        profile : ProcessorProfile or None, optional
            Processor behavior; None loads DEFAULT_PROFILE independently of the host.
        modes : ConnectionModes or None, optional
            Connection defaults; None takes the measured profile defaults.

        Returns
        -------
        FormattedSource
            Connected source. Use it as a context manager to close the owned file.

        Raises
        ------
        OSError
            The file cannot be opened.
        TypeError, ValueError
            Connection arguments are invalid.
        """
        selected = _profile(profile, external=True)
        if modes is not None and not isinstance(modes, ConnectionModes):
            raise TypeError("modes must be ConnectionModes")
        stream = Path(path).open("rb")
        try:
            return cls._create(
                selected,
                modes,
                str(Path(path)),
                _StreamAdapter(stream, None),
                None,
                True,
            )
        except Exception:
            stream.close()
            raise

    @classmethod
    def from_stream(
        cls,
        stream: BinaryStream | TextStream,
        *,
        profile: ProcessorProfile | None = None,
        text_policy: TextStreamPolicy | None = None,
        owned: bool = False,
        modes: ConnectionModes | None = None,
        identity: str | None = None,
    ) -> FormattedSource:
        """Attach an external stream at its current checkpoint.

        Parameters
        ----------
        stream : BinaryStream or TextStream
            Exclusively used input stream. Forward-only streams support reading;
            positioning capabilities depend on usable seek/tell methods.
        text_policy : TextStreamPolicy or None, optional
            Required for decoded text: certify Latin-1 and no newline translation.
        modes : ConnectionModes or None, optional
            Connection defaults; None takes the measured profile defaults.
        profile : ProcessorProfile or None, optional
            Processor behavior; None loads DEFAULT_PROFILE independently of the host.
        owned : bool, default False
            If True, closing the source also closes the supplied stream.
        identity : str or None, optional
            Descriptive source label for diagnostics, not a path to open.

        Returns
        -------
        FormattedSource
            Connected source; the stream remains open on close unless owned=True.

        Raises
        ------
        TypeError, ValueError
            The stream or connection arguments are invalid.
        UnsupportedFeatureError
            The text stream's decoding contract is unsupported or uncertified.
        """
        if type(owned) is not bool:
            raise TypeError("owned must be bool")
        selected = _profile(profile, external=True)
        return cls._create(
            selected, modes, identity, _StreamAdapter(stream, text_policy), None, owned
        )

    @classmethod
    def internal(
        cls,
        records: str | Sequence[str],
        *,
        profile: ProcessorProfile | None = None,
        modes: ConnectionModes | None = None,
        identity: str | None = None,
    ) -> FormattedSource:
        """Snapshot an internal scalar character file or record array.

        Parameters
        ----------
        records : str or Sequence[str]
            One record or equal-length records containing Latin-1 units. Newline
            characters are ordinary contents and do not split records. The snapshot
            is independent of subsequent changes to the supplied sequence.
        profile : ProcessorProfile or None, optional
            Processor behavior; None loads DEFAULT_PROFILE.
        modes : ConnectionModes or None, optional
            Connection defaults; None takes the measured profile defaults.
        identity : str or None, optional
            Descriptive source label for diagnostics.

        Returns
        -------
        FormattedSource
            Internal source. Each begin restarts the file, except after a Python abort,
            which requires explicit resynchronization.

        Raises
        ------
        TypeError, ValueError
            Records or connection arguments are invalid.
        """
        frozen: tuple[str, ...]
        selected = _profile(profile, external=False)
        if isinstance(records, str):
            frozen = (records,)
        elif isinstance(records, Sequence) and not isinstance(
            records, (bytes, bytearray)
        ):
            frozen = tuple(records)
        else:
            raise TypeError("internal file must be a string or sequence of strings")
        length = len(frozen[0]) if frozen and isinstance(frozen[0], str) else 0
        for record in frozen:
            if type(record) is not str:
                raise TypeError("internal records must be strings")
            if len(record) != length or any(ord(char) > 255 for char in record):
                raise ValueError(
                    "internal records must have equal lengths in Latin-1 units"
                )
        obj = cls._create(selected, modes, identity, None, frozen, False)
        obj._internal_scalar = isinstance(records, str)
        return obj

    @property
    def profile(self) -> ProcessorProfile:
        """Processor profile selected for this connection."""
        return self._profile

    @property
    def modes(self) -> ConnectionModes:
        """Immutable formatted connection defaults."""
        return self._modes

    @property
    def record_count(self) -> int | None:
        """Number of internal records, or None for an external stream."""
        return len(self._records) if self._records is not None else None

    @property
    def internal_scalar(self) -> bool | None:
        """True for a scalar internal file, False for an array, or None externally."""
        return self._internal_scalar

    @property
    def record_length(self) -> int | None:
        """Internal length in units, zero for empty arrays, or None externally."""
        return (
            len(self._records[0])
            if self._records
            else 0 if self._records is not None else None
        )

    @property
    def identity(self) -> str | None:
        """Descriptive source label, or None when no label was supplied."""
        return self._identity

    @property
    def capabilities(self) -> SourceCapabilities:
        """Supported positioning and internal/external source capabilities."""
        return self._capabilities

    @property
    def state(self) -> ReaderState:
        """Current immutable ReaderState snapshot."""
        return self._state

    @property
    def position(self) -> FilePosition:
        """Current FilePosition snapshot, with one-based records and columns."""
        return self._state.position

    @property
    def current_record(self) -> SourceRecord | None:
        """Currently acquired SourceRecord, or None between acquisitions."""
        return self._current

    @property
    def owned(self) -> bool:
        """Whether closing this source also closes its attached stream."""
        return self._owned

    def _position(
        self, index: int, column: int, checkpoint: _Checkpoint
    ) -> FilePosition:
        return FilePosition(
            PositionKnowledge.KNOWN,
            record=index,
            column=column,
            byte_offset=checkpoint.offset,
            cookie=checkpoint.cookie,
            endfile=self._endfile,
        )

    def _boundary_position(self) -> FilePosition:
        if self._replay is not None:
            record, column, _ = self._replay
            start = record.start
            return self._position(
                record.index,
                column + 1,
                _Checkpoint(
                    offset=(
                        start.byte_offset + column
                        if start.byte_offset is not None
                        else None
                    ),
                    cookie=start.cookie if column == 0 else None,
                ),
            )
        checkpoint = (
            self._adapter.boundary if self._adapter is not None else _Checkpoint()
        )
        return self._position(self._next_index, 1, checkpoint)

    def _require(self, lifecycle: ReaderLifecycle) -> None:
        if self._state.lifecycle is not lifecycle:
            raise ReaderStateError(
                f"source is {self._state.lifecycle.value}; expected {lifecycle.value}"
            )

    def _check_stream(self) -> None:
        if self._adapter is not None:
            try:
                self._adapter.check_position()
            except (OSError, TypeError, ValueError, ReaderStateError):
                self._state = ReaderState(
                    ReaderLifecycle.RECOVERY_REQUIRED, FilePosition.indeterminate()
                )
                self._aborted = True
                raise ReaderStateError(
                    "source changed outside the connection; explicitly resynchronize it"
                ) from None

    def begin(self) -> None:
        """Enter EXECUTING for one transfer; return None.

        Internal files restart here. After a Python-level abort, explicitly
        resynchronize before reuse, including for internal files.

        Raises
        ------
        ReaderStateError
            The connection is closed, already executing, requires recovery, or its
            attached stream has been moved outside the source.
        """
        if self._records is not None:
            if (
                self._state.lifecycle
                in (ReaderLifecycle.EXECUTING, ReaderLifecycle.CLOSED)
                or self._aborted
            ):
                raise ReaderStateError(
                    "internal source is executing, closed or requires explicit abort "
                    "recovery"
                )
            self._reset()
        self._require(ReaderLifecycle.READY)
        self._check_stream()
        self._condition = IOCondition.OK
        self._state = self._state.begin()

    def _external_record(self) -> SourceRecord | None:
        adapter = cast(_StreamAdapter, self._adapter)
        start = adapter.boundary
        units: list[str] = []
        terminator = ""
        while True:
            self._scan_position = self._position(
                self._next_index, len(units) + 1, adapter.boundary
            )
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
                self._scan_position = self._position(
                    self._next_index + 1, 1, adapter.boundary
                )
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
        return SourceRecord(
            self._next_index,
            "".join(units),
            terminator,
            self._position(self._next_index, 1, start),
            self._position(self._next_index + 1, 1, adapter.boundary),
        )

    def next_record(self) -> RecordEvent:
        """Acquire the next formatted record during an active transfer.

        Returns
        -------
        RecordEvent
            OK with a buffered SourceRecord, EOF on exhaustion, or ERROR with a
            diagnostic. Acquisition replaces the previous current record and its
            unread suffix. A source condition must be completed before further input.

        Raises
        ------
        ReaderStateError
            No transfer is active, a condition is pending, or the stream was moved.
        """
        adapter = cast(_StreamAdapter, self._adapter)
        self._require(ReaderLifecycle.EXECUTING)
        if self._condition is not IOCondition.OK:
            raise ReaderStateError(
                "complete the current condition before requesting another record"
            )
        self._check_stream()
        record: SourceRecord | None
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
                self._record_units = adapter.boundary.units
                record = self._external_record()
            elif self._next_index > len(self._records):
                record = None
            else:
                record = SourceRecord(
                    self._next_index,
                    self._records[self._next_index - 1],
                    "",
                    detection,
                    self._position(self._next_index + 1, 1, _Checkpoint()),
                )
        except (OSError, UnicodeError, TypeError, ValueError) as error:
            self._condition = IOCondition.ERROR
            self._current = None
            self._state = ReaderState(
                ReaderLifecycle.EXECUTING, FilePosition.indeterminate()
            )
            return RecordEvent(
                IOCondition.ERROR,
                self.position,
                diagnostic=Diagnostic(
                    str(error),
                    position=self._scan_position or detection,
                    source=self.identity,
                    category="source",
                    excerpt=self._scan_excerpt,
                ),
            )
        self._current = record
        self._column = 0
        if record is None:
            self._condition = IOCondition.EOF
            if self._records is None:
                self._endfile = EndfileState.AFTER
            self._state = ReaderState(
                ReaderLifecycle.EXECUTING, self._boundary_position()
            )
            return RecordEvent(
                IOCondition.EOF,
                self.position,
                diagnostic=Diagnostic(
                    "end of file", source=self.identity, category="endfile"
                ),
            )
        self._next_index += 1
        self._state = ReaderState(ReaderLifecycle.EXECUTING, record.start)
        if column:
            self.position_column(column + 1)
        return RecordEvent(IOCondition.OK, self.position, record)

    def _replay_record(self, column: int) -> None:
        """Retain unread buffered units after the GNU padded-backtab effect."""
        self._require(ReaderLifecycle.EXECUTING)
        if (
            self._records is not None
            or self._current is None
            or not 0 <= column <= len(self._current.text)
        ):
            raise ReaderStateError(
                "record replay requires an external buffered position"
            )
        self._replay = self._current, column, self._record_units
        self._next_index = self._current.index

    def _discard_to_lf(self, *, detect_endfile: bool = False) -> RecordEvent | None:
        """Apply GNU's advancing discard after a lone CR.

        A field which already encountered EOR does not need this operation.
        List input and a transferred PAD=YES formatted field defer an endfile
        condition to the next acquisition. Empty formatted input and PAD=NO
        instead detect it while finishing the statement.
        """
        adapter = cast(_StreamAdapter, self._adapter)
        self._require(ReaderLifecycle.EXECUTING)
        self._check_stream()
        previous = ""
        try:
            while True:
                unit = adapter.unit()[0]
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
            self._state = ReaderState(
                ReaderLifecycle.EXECUTING, FilePosition.indeterminate()
            )
            return RecordEvent(
                IOCondition.ERROR,
                self.position,
                diagnostic=Diagnostic(
                    str(error), source=self.identity, category="source"
                ),
            )
        return None

    def take(self, count: int) -> str:
        """Consume available units from the current record.

        Parameters
        ----------
        count : int
            Nonnegative requested number of Latin-1 units, excluding bool.

        Returns
        -------
        str
            At most count units. This method neither pads nor crosses record boundaries.

        Raises
        ------
        ValueError
            count is not a nonnegative integer.
        ReaderStateError
            No transfer or current record is active, or the stream was moved.
        """
        if type(count) is not int or count < 0:
            raise ValueError("unit count must be a nonnegative integer")
        self._require(ReaderLifecycle.EXECUTING)
        if self._current is None:
            raise ReaderStateError("acquire a record before consuming units")
        self._check_stream()
        text = self._current.text[self._column : self._column + count]
        self._column += len(text)
        start = self._current.start
        checkpoint = _Checkpoint(
            offset=(
                start.byte_offset + self._column
                if start.byte_offset is not None
                and self._column <= len(self._current.text)
                else None
            ),
            cookie=start.cookie if self._column == 0 else None,
        )
        self._state = ReaderState(
            ReaderLifecycle.EXECUTING,
            self._position(self._current.index, self._column + 1, checkpoint),
        )
        return text

    def skip(self, count: int) -> FilePosition:
        """Move the logical column forward within the current record.

        Parameters
        ----------
        count : int
            Nonnegative unit count, excluding bool. Positions beyond the record's
            contents are allowed; this does not create padding or acquire a record.

        Returns
        -------
        FilePosition
            Updated logical position.

        Raises
        ------
        ValueError
            count is invalid.
        ReaderStateError
            The transfer cannot currently be positioned.
        """
        if type(count) is not int or count < 0:
            raise ValueError("position count must be a nonnegative integer")
        return self.position_column(self._column + count + 1)

    def position_column(self, column: int) -> FilePosition:
        """Set a one-based logical column without acquiring another record.

        Parameters
        ----------
        column : int
            Positive target column, excluding bool. Backward moves reuse buffered text;
            forward moves may extend beyond the physical contents.

        Returns
        -------
        FilePosition
            Updated position. Virtual columns need not have a physical byte offset.

        Raises
        ------
        ValueError
            column is invalid.
        ReaderStateError
            No transfer is active, a condition is pending, an external record has not
            been acquired, or the stream was moved.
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
                offset=(
                    start.byte_offset + self._column
                    if start.byte_offset is not None
                    and self._column <= len(self._current.text)
                    else None
                ),
                cookie=start.cookie if self._column == 0 else None,
            )
            position = self._position(self._current.index, self._column + 1, checkpoint)
        self._state = ReaderState(ReaderLifecycle.EXECUTING, position)
        return position

    def finish_internal_record(self, count: int = 1) -> FilePosition:
        """Advance internal record boundaries without requesting a following record.

        Parameters
        ----------
        count : int, default 1
            Nonnegative number of boundaries to advance, excluding bool. Zero leaves
            the position unchanged.

        Returns
        -------
        FilePosition
            Logical boundary position. Format controls may advance beyond the snapshot;
            subsequent acquisition, rather than this operation, detects exhaustion.

        Raises
        ------
        ValueError
            count is invalid.
        UnsupportedFeatureError
            The source is external.
        ReaderStateError
            No transfer is active or a source condition is pending.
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
        """Report internal-file exhaustion without acquiring another record.

        Returns
        -------
        RecordEvent
            EOF with a diagnostic and no current record. Engines use this when a
            transfer establishes exhaustion directly, such as a short unpadded field.

        Raises
        ------
        UnsupportedFeatureError
            The source is external.
        ReaderStateError
            No transfer is active or a source condition is pending.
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
        return RecordEvent(
            IOCondition.EOF,
            self.position,
            diagnostic=Diagnostic(
                "end of internal file",
                position=self.position,
                source=self.identity,
                category="endfile",
            ),
        )

    def complete(self, condition: IOCondition | None = None) -> FilePosition:
        """Complete the active transfer and discard the current record buffer.

        An input engine is responsible for statement-specific record effects before
        completion; this method does not tokenize, convert or virtually pad a field.

        Parameters
        ----------
        condition : IOCondition or None, optional
            None uses the current source condition. An engine may promote a condition
            to ERROR, but cannot hide an encountered failure or invent EOF.

        Returns
        -------
        FilePosition
            Final boundary snapshot. ERROR makes position indeterminate and requires
            recovery; a known completion returns the source to READY.

        Raises
        ------
        TypeError, ValueError
            The condition is invalid or contradicts the encountered source condition.
        UnsupportedFeatureError
            EOR is requested; these sources support advancing input only.
        ReaderStateError
            No transfer is active, required record effects are unfinished, or the
            stream was moved outside the source.
        """
        self._require(ReaderLifecycle.EXECUTING)
        if condition is None:
            condition = self._condition
        if not isinstance(condition, IOCondition):
            raise TypeError("condition must be IOCondition")
        if condition is IOCondition.EOR:
            raise UnsupportedFeatureError(
                "formatted sources currently support advancing input only"
            )
        if self._condition is not IOCondition.OK and condition not in (
            self._condition,
            IOCondition.ERROR,
        ):
            raise ValueError("statement completion cannot hide its source condition")
        if condition is IOCondition.EOF and self._condition is not IOCondition.EOF:
            raise ValueError("EOF completion requires an encountered end of file")
        if condition is not IOCondition.ERROR:
            self._check_stream()
        position = (
            FilePosition.indeterminate()
            if condition is IOCondition.ERROR
            else self._boundary_position()
        )
        self._current = None
        self._state = self._state.complete(position)
        return position

    def abort(self) -> None:
        """Abort the active transfer after a Python-level failure; return None.

        Discard active buffers and mark the connection RECOVERY_REQUIRED with
        indeterminate position. No stream rollback is attempted. Explicit recovery is
        required before reuse. Raise ReaderStateError unless a transfer is executing.
        """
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
        self._endfile = (
            EndfileState.UNKNOWN if self._records is not None else EndfileState.BEFORE
        )
        self._condition = IOCondition.OK
        self._aborted = False
        self._state = ReaderState(position=self._boundary_position())

    def _positionable(self, supported: bool) -> None:
        if self._state.lifecycle in (ReaderLifecycle.EXECUTING, ReaderLifecycle.CLOSED):
            raise ReaderStateError("cannot reposition an executing or closed source")
        if not supported:
            raise UnsupportedFeatureError(
                "this source does not support the requested positioning operation"
            )

    def rewind(self) -> FilePosition:
        """Reposition to the connection's initial attachment point.

        Returns
        -------
        FilePosition
            Recovered initial position. For an attached stream this is its original
            checkpoint, which need not be the physical beginning of the file.

        Raises
        ------
        UnsupportedFeatureError
            The connection has no REWIND capability.
        ReaderStateError
            The source is executing or closed.
        OSError, TypeError, ValueError
            Stream repositioning fails; the source is left requiring recovery.
        """
        adapter = cast(_StreamAdapter, self._adapter)
        self._positionable(self.capabilities.rewind)
        try:
            adapter.rewind()
        except (OSError, TypeError, ValueError):
            self._state = ReaderState(
                ReaderLifecycle.RECOVERY_REQUIRED, FilePosition.indeterminate()
            )
            raise
        self._reset()
        return self.position

    def backspace(self) -> FilePosition:
        """Move to the preceding record boundary using the profile's semantics.

        After an EOF encounter, BACKSPACE first moves across the endfile boundary
        without moving across an ordinary record. Positioning uses stream checkpoints
        and record structure, not arithmetic on opaque text cookies.

        Returns
        -------
        FilePosition
            Established boundary position.

        Raises
        ------
        UnsupportedFeatureError
            This connection has no BACKSPACE capability.
        ReaderStateError
            The connection is not READY.
        OSError, TypeError, ValueError
            Repositioning fails; position becomes indeterminate and recovery is needed.
        """
        adapter = cast(_StreamAdapter, self._adapter)
        self._positionable(self.capabilities.backspace)
        self._require(ReaderLifecycle.READY)
        self._check_stream()
        if self._endfile is EndfileState.AFTER:
            self._endfile = EndfileState.AT
            self._state = ReaderState(position=self._boundary_position())
            return self.position
        boundary_units = (
            self._replay[2] + self._replay[1]
            if self._replay is not None
            else adapter.boundary.units
        )
        try:
            adapter.rewind()
            record_index = candidate_index = 1
            candidate = adapter.origin
            pending_lf = None
            previous = ""
            # The verified GNU representation searches LF boundaries before the
            # final unit. Rescan with constant history and exact checkpoints;
            # this also reproduces its lone-CR extension's BACKSPACE behavior.
            while adapter.boundary.units != boundary_units:
                unit, _, after = adapter.unit()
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
            adapter.restore(candidate)
            self._reset()
            self._next_index = candidate_index
            self._state = ReaderState(position=self._boundary_position())
        except (OSError, UnicodeError, TypeError, ValueError):
            self._state = ReaderState(
                ReaderLifecycle.RECOVERY_REQUIRED, FilePosition.indeterminate()
            )
            raise
        return self.position

    def resynchronize(self) -> FilePosition:
        """Recover at the connection's initial point and return its FilePosition.

        This explicitly abandons the prior transfer position, including after a
        Python-level abort. Internal formatted files reset their snapshot; external
        streams seek to the attachment checkpoint. Raise UnsupportedFeatureError
        without this capability, or ReaderStateError while executing or closed.
        Stream repositioning errors propagate and leave recovery required.
        """
        self._positionable(self.capabilities.resynchronize)
        if self._adapter is not None:
            return self.rewind()
        self._reset()
        return self.position

    def close(self) -> None:
        """Close the connection; close its stream only when owned=True.

        Return None. Repeated close is harmless. Raise ReaderStateError during an
        active transfer; context-manager exit aborts such a transfer before closing.
        """
        adapter = cast(_StreamAdapter, self._adapter)
        state = self._state.close()
        if self._state.lifecycle is not ReaderLifecycle.CLOSED and self._owned:
            try:
                adapter.stream.close()
            finally:
                self._state = state
                self._current = None
                self._replay = None
        else:
            self._state = state
            self._current = None
            self._replay = None

    def __enter__(self) -> FormattedSource:
        """Return this source, or raise ReaderStateError if it is closed."""
        if self._state.lifecycle is ReaderLifecycle.CLOSED:
            raise ReaderStateError("source is closed")
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Abort active input and close without suppressing exceptions.

        The context-manager arguments carry the exiting exception, if any. Borrowed
        streams remain open. Return None.
        """
        if self._state.lifecycle is ReaderLifecycle.EXECUTING:
            self.abort()
        self.close()
