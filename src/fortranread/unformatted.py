"""Sequential binary records, chained subrecords and logical positioning.

Forward traversal follows the named GNU runtime: leading lengths control
input, and trailing markers are skipped. BACKSPACE uses trailing lengths.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from types import TracebackType
from typing import cast

from ._streams import _StreamAdapter
from .errors import ReaderStateError, UnsupportedFeatureError
from .profiles import ProcessorProfile
from .results import Diagnostic, IOCondition
from .sources import SourceCapabilities
from .state import (
    EndfileState,
    FilePosition,
    PositionKnowledge,
    ReaderLifecycle,
    ReaderState,
)
from .typing import BinaryStream


@dataclass(frozen=True)
class UnformattedEvent:
    """Result of an unformatted record-control or payload operation.

    Parameters
    ----------
    condition : IOCondition
        OK, EOF or ERROR; sequential-unformatted input has no EOR condition.
    position : FilePosition
        Resulting source position; indeterminate on ERROR.
    data : bytes or None, default None
        Payload returned by a successful take, including b"" for a zero-byte
        request. Control events and unsuccessful events have no data.
    diagnostic : Diagnostic or None, default None
        Descriptive source failure context.
    start : FilePosition or None, default None
        Start of a payload transfer when supplied. A transfer may cross chained
        physical subrecords within one logical record.
    """

    condition: IOCondition
    position: FilePosition
    data: bytes | None = None
    diagnostic: Diagnostic | None = None
    start: FilePosition | None = None

    def __post_init__(self) -> None:
        """Validate condition, positions and optional immutable payload bytes."""
        if not isinstance(self.condition, IOCondition) or not isinstance(
            self.position, FilePosition
        ):
            raise TypeError("invalid unformatted condition or position")
        if self.data is not None and type(self.data) is not bytes:
            raise TypeError("binary event data must be immutable bytes")
        if self.condition is not IOCondition.OK and self.data is not None:
            raise ValueError("an unsuccessful event exposes no primitive bytes")
        if self.diagnostic is not None and not isinstance(self.diagnostic, Diagnostic):
            raise TypeError("diagnostic must be a Diagnostic")
        if self.start is not None and not isinstance(self.start, FilePosition):
            raise TypeError("transfer start must be a FilePosition")


def _profile(profile: ProcessorProfile | None) -> ProcessorProfile:
    selected = ProcessorProfile.load() if profile is None else profile
    if not isinstance(selected, ProcessorProfile):
        raise TypeError("profile must be a ProcessorProfile")
    if "sequential-unformatted" not in selected.supported_operations:
        raise UnsupportedFeatureError(
            "this processor has no verified sequential unformatted representation"
        )
    return selected


class UnformattedSource:
    """Streaming sequential-unformatted record and positioning services.

    Use open or from_stream; direct construction is unsupported. This source
    interprets the profile's record markers and chained subrecords while keeping
    bounded record history. It does not buffer a whole logical record or decode
    primitive values. FortranReader composes it with a binary input engine.

    Attached streams require exclusive access. Forward-only streams can read;
    seekable streams additionally support record positioning and recovery.

    Attributes
    ----------
    form : str
        Always "unformatted".
    access : str
        Always "sequential".
    advancing : bool
        Always True.
    modes : None
        Formatted connection modes do not apply.
    """

    _profile: ProcessorProfile
    _adapter: _StreamAdapter
    _owned: bool
    _identity: str | None
    _capabilities: SourceCapabilities
    _index: int
    _endfile: EndfileState
    _condition: IOCondition
    _active: bool
    _remaining: int
    _continued: bool
    _state: ReaderState

    form = "unformatted"
    access = "sequential"
    advancing = True
    modes = None
    __slots__ = (
        "_profile",
        "_adapter",
        "_owned",
        "_identity",
        "_capabilities",
        "_index",
        "_endfile",
        "_condition",
        "_active",
        "_remaining",
        "_continued",
        "_state",
    )

    def __init__(self) -> None:
        """Reject direct construction with TypeError.

        Use open or from_stream to establish a binary connection.
        """
        raise TypeError("use UnformattedSource.open() or from_stream()")

    @classmethod
    def _create(
        cls,
        stream: BinaryStream,
        profile: ProcessorProfile,
        owned: bool,
        identity: str | None,
    ) -> UnformattedSource:
        if type(owned) is not bool:
            raise TypeError("owned must be bool")
        if identity is not None and not isinstance(identity, str):
            raise TypeError("source identity must be a string")
        obj = object.__new__(cls)
        obj._profile = profile
        obj._adapter = _StreamAdapter(stream, None)
        obj._owned = owned
        obj._identity = identity
        seekable = obj._adapter.seekable
        obj._capabilities = SourceCapabilities(
            False, seekable, seekable, seekable, seekable
        )
        obj._index = 1
        obj._endfile = EndfileState.BEFORE
        obj._condition = IOCondition.OK
        obj._active = False
        obj._remaining = 0
        obj._continued = False
        obj._state = ReaderState(position=obj._where())
        return obj

    @classmethod
    def open(
        cls, path: str | Path, *, profile: ProcessorProfile | None = None
    ) -> UnformattedSource:
        """Open an owned sequential-unformatted binary file.

        Parameters
        ----------
        path : str or pathlib.Path
            File opened in binary input mode. The source owns and closes this stream.
        profile : ProcessorProfile or None, optional
            Processor behavior; None loads DEFAULT_PROFILE independently of the host.

        Returns
        -------
        UnformattedSource
            Connected source. Context-manager exit closes the owned file.

        Raises
        ------
        OSError
            The file cannot be opened.
        UnsupportedFeatureError
            The profile has no supported binary policy.
        """
        selected = _profile(profile)
        stream = Path(path).open("rb")
        try:
            return cls._create(stream, selected, True, str(Path(path)))
        except BaseException:
            stream.close()
            raise

    @classmethod
    def from_stream(
        cls,
        stream: BinaryStream,
        *,
        profile: ProcessorProfile | None = None,
        owned: bool = False,
        identity: str | None = None,
    ) -> UnformattedSource:
        """Attach a binary stream at its current checkpoint.

        Parameters
        ----------
        stream : BinaryStream
            Exclusively used bytes-returning input stream. Forward-only streams are
            supported; usable seek/tell methods enable positioning capabilities.
        profile : ProcessorProfile or None, optional
            Processor behavior; None loads DEFAULT_PROFILE independently of the host.
        owned : bool, default False
            If True, closing the source also closes the supplied stream.
        identity : str or None, optional
            Descriptive source label for diagnostics, not a path to open.

        Returns
        -------
        UnformattedSource
            Connected source; borrowed streams remain open on close.

        Raises
        ------
        TypeError, ValueError
            The stream or connection arguments are invalid.
        UnsupportedFeatureError
            The profile has no supported binary policy.
        """
        return cls._create(stream, _profile(profile), owned, identity)

    @property
    def profile(self) -> ProcessorProfile:
        """Processor profile for binary framing and representation."""
        return self._profile

    @property
    def identity(self) -> str | None:
        """Descriptive source label, or None when no label was supplied."""
        return self._identity

    @property
    def capabilities(self) -> SourceCapabilities:
        """Supported stream positioning and recovery capabilities."""
        return self._capabilities

    @property
    def state(self) -> ReaderState:
        """Current immutable ReaderState snapshot."""
        return self._state

    @property
    def position(self) -> FilePosition:
        """Current FilePosition snapshot, including any known byte offset."""
        return self._state.position

    @property
    def owned(self) -> bool:
        """Whether closing this source also closes its attached stream."""
        return self._owned

    def _where(self) -> FilePosition:
        return FilePosition(
            PositionKnowledge.KNOWN,
            record=self._index,
            byte_offset=self._adapter.boundary.offset,
            endfile=self._endfile,
        )

    def _require(self, lifecycle: ReaderLifecycle) -> None:
        if self.state.lifecycle is not lifecycle:
            raise ReaderStateError(
                f"source is {self.state.lifecycle.value}; expected {lifecycle.value}"
            )

    def _check(self) -> None:
        try:
            self._adapter.check_position()
        except (OSError, TypeError, ValueError, ReaderStateError):
            self._state = ReaderState(
                ReaderLifecycle.RECOVERY_REQUIRED, FilePosition.indeterminate()
            )
            raise ReaderStateError(
                "source changed outside the connection; explicitly resynchronize it"
            ) from None

    def _update(self) -> None:
        self._state = ReaderState(ReaderLifecycle.EXECUTING, self._where())

    def _event(
        self,
        condition: IOCondition,
        message: str | None = None,
        *,
        excerpt: str | None = None,
        category: str = "binary-record",
    ) -> UnformattedEvent:
        self._condition = condition
        if condition is IOCondition.ERROR:
            position = FilePosition.indeterminate()
        else:
            if condition is IOCondition.EOF:
                self._endfile = EndfileState.AFTER
            position = self._where()
        self._state = ReaderState(ReaderLifecycle.EXECUTING, position)
        diagnostic = (
            Diagnostic(
                message,
                position=position,
                source=self.identity,
                excerpt=excerpt,
                category=category,
            )
            if message is not None
            else None
        )
        return UnformattedEvent(condition, position, diagnostic=diagnostic)

    def _exact(self, count: int) -> bytes:
        chunks = []
        while count:
            data = self._adapter.read_bytes(min(count, 65536))
            if not data:
                break
            chunks.append(data)
            count -= len(data)
        return b"".join(chunks)

    def _header(self) -> UnformattedEvent:
        width = self.profile.binary_policy["record_marker_bytes"]
        data = self._exact(width)
        if not data:
            return self._event(IOCondition.EOF, "end of file", category="endfile")
        if len(data) != width:
            return self._event(
                IOCondition.ERROR,
                "incomplete unformatted leading marker",
                excerpt=data.hex().upper(),
            )
        value = int.from_bytes(
            data, self.profile.binary_policy["byte_order"], signed=True
        )
        self._remaining = abs(value)
        self._continued = value < 0
        self._update()
        return UnformattedEvent(IOCondition.OK, self.position)

    def begin(self) -> None:
        """Enter EXECUTING for one transfer; return None.

        Raise ReaderStateError unless the connection is READY and its attached stream
        still matches the source checkpoint. This does not acquire a record.
        """
        self._require(ReaderLifecycle.READY)
        self._check()
        self._condition = IOCondition.OK
        self._active = False
        self._state = self._state.begin()

    def _executing(self) -> None:
        self._require(ReaderLifecycle.EXECUTING)
        if self._condition is not IOCondition.OK:
            raise ReaderStateError(
                "complete the current condition before another transfer"
            )
        self._check()

    def next_record(self) -> UnformattedEvent:
        """Acquire a logical record's leading marker during an active transfer.

        Returns
        -------
        UnformattedEvent
            OK after record acquisition, EOF on exhaustion, or ERROR with a diagnostic.
            Payload remains in the stream for take or finish_record.

        Raises
        ------
        ReaderStateError
            No transfer is active, a condition is pending, or a logical record is
            already active.
        """
        self._executing()
        if self._active:
            raise ReaderStateError("finish the current logical record first")
        if self._endfile is EndfileState.AFTER:
            return self._event(
                IOCondition.ERROR,
                "sequential input after endfile requires positioning",
                category="endfile",
            )
        try:
            event = self._header()
            self._active = event.condition is IOCondition.OK
            return event
        except (OSError, TypeError, ValueError) as error:
            return self._event(IOCondition.ERROR, str(error), category="source")

    def take(self, count: int) -> UnformattedEvent:
        """Read payload bytes within the current logical record.

        Parameters
        ----------
        count : int
            Nonnegative byte count, excluding bool. Chained physical subrecords may
            be traversed; a following logical record is never consumed as payload.

        Returns
        -------
        UnformattedEvent
            OK with exactly count bytes and a transfer start position, or ERROR with
            a diagnostic on short input or record overrun. Failed transfers expose
            no partial data. A zero-byte request succeeds with b"".

        Raises
        ------
        ValueError
            count is invalid.
        ReaderStateError
            No transfer or logical record is active, or a source condition is pending.
        """
        if type(count) is not int or count < 0:
            raise ValueError("byte count must be a nonnegative integer")
        self._executing()
        if not self._active:
            raise ReaderStateError("acquire a logical record before reading bytes")
        chunks = []
        start = None
        try:
            while count:
                if not self._remaining:
                    self._adapter.skip_bytes(
                        self.profile.binary_policy["record_marker_bytes"]
                    )
                    if not self._continued:
                        return self._event(
                            IOCondition.ERROR,
                            "input list exceeds the logical record",
                            category="record-length",
                        )
                    event = self._header()
                    if event.condition is not IOCondition.OK:
                        return event
                    continue
                size = min(count, self._remaining)
                if start is None:
                    start = self._where()
                data = self._exact(size)
                self._remaining -= len(data)
                self._update()
                if len(data) != size:
                    return self._event(
                        IOCondition.ERROR,
                        "payload ended before the declared subrecord length",
                        excerpt=data[:128].hex().upper(),
                        category="binary-record",
                    )
                chunks.append(data)
                count -= len(data)
            return UnformattedEvent(
                IOCondition.OK,
                self.position,
                b"".join(chunks),
                start=start or self.position,
            )
        except (OSError, TypeError, ValueError) as error:
            return self._event(IOCondition.ERROR, str(error), category="source")

    def finish_record(self) -> UnformattedEvent:
        """Finish the current logical record, skipping unread payload and framing.

        Returns
        -------
        UnformattedEvent
            OK at the following boundary, or ERROR with a diagnostic. Remaining
            chained subrecords are included. Under the reviewed GNU policy, seeking
            over skipped payload does not guarantee that every skipped byte exists;
            forward-only streams must consume the bytes.

        Raises
        ------
        ReaderStateError
            No transfer or logical record is active, or a source condition is pending.
        """
        self._executing()
        if not self._active:
            raise ReaderStateError("acquire a logical record before completing it")
        try:
            while True:
                self._adapter.skip_bytes(
                    self._remaining + self.profile.binary_policy["record_marker_bytes"]
                )
                self._remaining = 0
                if not self._continued:
                    self._active = False
                    self._index += 1
                    self._update()
                    return UnformattedEvent(IOCondition.OK, self.position)
                event = self._header()
                if event.condition is not IOCondition.OK:
                    return event
        except (OSError, TypeError, ValueError) as error:
            return self._event(IOCondition.ERROR, str(error), category="source")

    def complete(self, condition: IOCondition | None = None) -> FilePosition:
        """Complete a transfer after its advancing record effects are finished.

        An OK completion requires finish_record to have ended an acquired logical
        record. This method does not silently skip outstanding payload or markers.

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
        condition = self._condition if condition is None else condition
        if not isinstance(condition, IOCondition):
            raise TypeError("condition must be IOCondition")
        if condition is IOCondition.EOR:
            raise UnsupportedFeatureError(
                "unformatted sequential input has no EOR condition"
            )
        if self._condition is not IOCondition.OK and condition not in (
            self._condition,
            IOCondition.ERROR,
        ):
            raise ValueError("completion cannot hide its source condition")
        if condition is IOCondition.EOF and self._condition is not IOCondition.EOF:
            raise ValueError("EOF completion requires an encountered end of file")
        if condition is IOCondition.OK and self._active:
            raise ReaderStateError(
                "finish_record must complete the advancing record effects first"
            )
        if condition is not IOCondition.ERROR:
            self._check()
        position = (
            FilePosition.indeterminate()
            if condition is IOCondition.ERROR
            else self._where()
        )
        self._active = False
        self._state = self._state.complete(position)
        return position

    def abort(self) -> None:
        """Abort the active transfer after a Python-level failure; return None.

        Discard active buffers and mark the connection RECOVERY_REQUIRED with
        indeterminate position. No stream rollback is attempted. Explicit recovery is
        required before reuse. Raise ReaderStateError unless a transfer is executing.
        """
        self._require(ReaderLifecycle.EXECUTING)
        self._active = False
        self._state = self._state.abort()

    def _positionable(self, supported: bool) -> None:
        if self.state.lifecycle in (ReaderLifecycle.EXECUTING, ReaderLifecycle.CLOSED):
            raise ReaderStateError("cannot reposition an executing or closed source")
        if not supported:
            raise UnsupportedFeatureError(
                "source does not support this positioning operation"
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
        self._positionable(self.capabilities.rewind)
        try:
            self._adapter.rewind()
        except (OSError, TypeError, ValueError):
            self._state = ReaderState(
                ReaderLifecycle.RECOVERY_REQUIRED, FilePosition.indeterminate()
            )
            raise
        self._index = 1
        self._endfile = EndfileState.BEFORE
        self._active = False
        self._condition = IOCondition.OK
        self._state = ReaderState(position=self._where())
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
        self._positionable(self.capabilities.backspace)
        self._require(ReaderLifecycle.READY)
        self._check()
        if self._endfile is EndfileState.AFTER:
            self._endfile = EndfileState.AT
            self._state = ReaderState(position=self._where())
            return self.position
        width = self.profile.binary_policy["record_marker_bytes"]
        origin = cast(int, self._adapter.origin.offset)
        cursor = cast(int, self._adapter.boundary.offset)
        try:
            while cursor > origin:
                if cursor - width < origin:
                    raise OSError("incomplete trailing marker during BACKSPACE")
                self._adapter.seek_bytes(cursor - width)
                data = self._exact(width)
                if len(data) != width:
                    raise OSError("missing trailing marker during BACKSPACE")
                marker = int.from_bytes(
                    data, self.profile.binary_policy["byte_order"], signed=True
                )
                cursor -= abs(marker) + 2 * width
                if cursor < origin:
                    raise OSError(
                        "trailing marker crosses the connected view's beginning"
                    )
                if marker < 0 and cursor == origin:
                    raise OSError("continuation trailer has no preceding subrecord")
                if marker >= 0:
                    break
            self._adapter.seek_bytes(cursor)
            self._index = max(1, self._index - 1)
            self._endfile = EndfileState.BEFORE
            self._state = ReaderState(position=self._where())
        except (OSError, TypeError, ValueError):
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
        return self.rewind()

    def close(self) -> None:
        """Close the connection; close its stream only when owned=True.

        Return None. Repeated close is harmless. Raise ReaderStateError during an
        active transfer; context-manager exit aborts such a transfer before closing.
        """
        state = self.state.close()
        if self.state.lifecycle is not ReaderLifecycle.CLOSED and self.owned:
            try:
                self._adapter.stream.close()
            finally:
                self._state = state
        else:
            self._state = state

    def __enter__(self) -> UnformattedSource:
        """Return this source, or raise ReaderStateError if it is closed."""
        if self.state.lifecycle is ReaderLifecycle.CLOSED:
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
        if self.state.lifecycle is ReaderLifecycle.EXECUTING:
            self.abort()
        self.close()
