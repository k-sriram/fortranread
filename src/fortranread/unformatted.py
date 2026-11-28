"""Sequential binary records, chained subrecords and logical positioning.

Forward traversal follows the named GNU runtime: leading lengths control
input, and trailing markers are skipped. BACKSPACE uses trailing lengths.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from types import TracebackType
from .typing import BinaryStream

from ._streams import _StreamAdapter
from .errors import ReaderStateError, UnsupportedFeatureError
from .profiles import ProcessorProfile
from .results import Diagnostic, IOCondition
from .sources import SourceCapabilities
from .state import EndfileState, FilePosition, PositionKnowledge, ReaderLifecycle, ReaderState


@dataclass(frozen=True)
class UnformattedEvent:
    condition: IOCondition
    position: FilePosition
    data: bytes | None = None
    diagnostic: Diagnostic | None = None
    start: FilePosition | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.condition, IOCondition) or not isinstance(self.position, FilePosition):
            raise TypeError("invalid unformatted condition or position")
        if self.data is not None and type(self.data) is not bytes:
            raise TypeError("binary event data must be immutable bytes")
        if self.condition is not IOCondition.OK and self.data is not None:
            raise ValueError("an unsuccessful event exposes no primitive bytes")
        if self.diagnostic is not None and not isinstance(self.diagnostic, Diagnostic):
            raise TypeError("diagnostic must be a Diagnostic")
        if self.start is not None and not isinstance(self.start, FilePosition):
            raise TypeError("transfer start must be a FilePosition")


def _profile(profile):
    selected = ProcessorProfile.load() if profile is None else profile
    if not isinstance(selected, ProcessorProfile):
        raise TypeError("profile must be a ProcessorProfile")
    if "sequential-unformatted" not in selected.supported_operations:
        raise UnsupportedFeatureError("this processor has no verified sequential unformatted representation")
    return selected


class UnformattedSource:
    """A binary source with bounded record history and no whole-record buffering."""

    form = "unformatted"
    access = "sequential"
    advancing = True
    modes = None
    __slots__ = ("_profile", "_adapter", "_owned", "_identity", "_capabilities", "_index",
                 "_endfile", "_condition", "_active", "_remaining", "_continued", "_state")

    def __init__(self) -> None:
        raise TypeError("use UnformattedSource.open() or from_stream()")

    @classmethod
    def _create(cls, stream, profile, owned, identity):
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
        obj._capabilities = SourceCapabilities(False, seekable, seekable, seekable, seekable)
        obj._index = 1
        obj._endfile = EndfileState.BEFORE
        obj._condition = IOCondition.OK
        obj._active = False
        obj._remaining = 0
        obj._continued = False
        obj._state = ReaderState(position=obj._where())
        return obj

    @classmethod
    def open(cls, path: str | Path, *, profile: ProcessorProfile | None = None) -> UnformattedSource:
        selected = _profile(profile)
        stream = Path(path).open("rb")
        try:
            return cls._create(stream, selected, True, str(Path(path)))
        except BaseException:
            stream.close()
            raise

    @classmethod
    def from_stream(cls, stream: BinaryStream, *, profile: ProcessorProfile | None = None, owned: bool = False,
                    identity: str | None = None) -> UnformattedSource:
        return cls._create(stream, _profile(profile), owned, identity)

    @property
    def profile(self) -> ProcessorProfile:
        return self._profile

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
    def owned(self) -> bool:
        return self._owned

    def _where(self):
        return FilePosition(PositionKnowledge.KNOWN, record=self._index,
                            byte_offset=self._adapter.boundary.offset, endfile=self._endfile)

    def _require(self, lifecycle):
        if self.state.lifecycle is not lifecycle:
            raise ReaderStateError(f"source is {self.state.lifecycle.value}; expected {lifecycle.value}")

    def _check(self):
        try:
            self._adapter.check_position()
        except (OSError, TypeError, ValueError, ReaderStateError):
            self._state = ReaderState(ReaderLifecycle.RECOVERY_REQUIRED, FilePosition.indeterminate())
            raise ReaderStateError("source changed outside the connection; explicitly resynchronize it") from None

    def _update(self):
        self._state = ReaderState(ReaderLifecycle.EXECUTING, self._where())

    def _event(self, condition, message=None, *, excerpt=None, category="binary-record"):
        self._condition = condition
        if condition is IOCondition.ERROR:
            position = FilePosition.indeterminate()
        else:
            if condition is IOCondition.EOF:
                self._endfile = EndfileState.AFTER
            position = self._where()
        self._state = ReaderState(ReaderLifecycle.EXECUTING, position)
        diagnostic = (Diagnostic(message, position=position, source=self.identity, excerpt=excerpt,
                                 category=category) if message is not None else None)
        return UnformattedEvent(condition, position, diagnostic=diagnostic)

    def _exact(self, count):
        chunks = []
        while count:
            data = self._adapter.read_bytes(min(count, 65536))
            if not data:
                break
            chunks.append(data)
            count -= len(data)
        return b"".join(chunks)

    def _header(self):
        width = self.profile.binary_policy["record_marker_bytes"]
        data = self._exact(width)
        if not data:
            return self._event(IOCondition.EOF, "end of file", category="endfile")
        if len(data) != width:
            return self._event(IOCondition.ERROR, "incomplete unformatted leading marker", excerpt=data.hex().upper())
        value = int.from_bytes(data, self.profile.binary_policy["byte_order"], signed=True)
        self._remaining = abs(value)
        self._continued = value < 0
        self._update()
        return UnformattedEvent(IOCondition.OK, self.position)

    def begin(self) -> None:
        self._require(ReaderLifecycle.READY)
        self._check()
        self._condition = IOCondition.OK
        self._active = False
        self._state = self._state.begin()

    def _executing(self):
        self._require(ReaderLifecycle.EXECUTING)
        if self._condition is not IOCondition.OK:
            raise ReaderStateError("complete the current condition before another transfer")
        self._check()

    def next_record(self) -> UnformattedEvent:
        self._executing()
        if self._active:
            raise ReaderStateError("finish the current logical record first")
        if self._endfile is EndfileState.AFTER:
            return self._event(IOCondition.ERROR, "sequential input after endfile requires positioning", category="endfile")
        try:
            event = self._header()
            self._active = event.condition is IOCondition.OK
            return event
        except (OSError, TypeError, ValueError) as error:
            return self._event(IOCondition.ERROR, str(error), category="source")

    def take(self, count: int) -> UnformattedEvent:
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
                    self._adapter.skip_bytes(self.profile.binary_policy["record_marker_bytes"])
                    if not self._continued:
                        return self._event(IOCondition.ERROR, "input list exceeds the logical record", category="record-length")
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
                    return self._event(IOCondition.ERROR, "payload ended before the declared subrecord length",
                                       excerpt=data[:128].hex().upper(), category="binary-record")
                chunks.append(data)
                count -= len(data)
            return UnformattedEvent(IOCondition.OK, self.position, b"".join(chunks),
                                    start=start or self.position)
        except (OSError, TypeError, ValueError) as error:
            return self._event(IOCondition.ERROR, str(error), category="source")

    def finish_record(self) -> UnformattedEvent:
        self._executing()
        if not self._active:
            raise ReaderStateError("acquire a logical record before completing it")
        try:
            while True:
                self._adapter.skip_bytes(self._remaining + self.profile.binary_policy["record_marker_bytes"])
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
        self._require(ReaderLifecycle.EXECUTING)
        condition = self._condition if condition is None else condition
        if not isinstance(condition, IOCondition):
            raise TypeError("condition must be IOCondition")
        if condition is IOCondition.EOR:
            raise UnsupportedFeatureError("unformatted sequential input has no EOR condition")
        if self._condition is not IOCondition.OK and condition not in (self._condition, IOCondition.ERROR):
            raise ValueError("completion cannot hide its source condition")
        if condition is IOCondition.EOF and self._condition is not IOCondition.EOF:
            raise ValueError("EOF completion requires an encountered end of file")
        if condition is IOCondition.OK and self._active:
            raise ReaderStateError("finish_record must complete the advancing record effects first")
        if condition is not IOCondition.ERROR:
            self._check()
        position = FilePosition.indeterminate() if condition is IOCondition.ERROR else self._where()
        self._active = False
        self._state = self._state.complete(position)
        return position

    def abort(self) -> None:
        self._require(ReaderLifecycle.EXECUTING)
        self._active = False
        self._state = self._state.abort()

    def _positionable(self, supported):
        if self.state.lifecycle in (ReaderLifecycle.EXECUTING, ReaderLifecycle.CLOSED):
            raise ReaderStateError("cannot reposition an executing or closed source")
        if not supported:
            raise UnsupportedFeatureError("source does not support this positioning operation")

    def rewind(self) -> FilePosition:
        self._positionable(self.capabilities.rewind)
        try:
            self._adapter.rewind()
        except (OSError, TypeError, ValueError):
            self._state = ReaderState(ReaderLifecycle.RECOVERY_REQUIRED, FilePosition.indeterminate())
            raise
        self._index = 1
        self._endfile = EndfileState.BEFORE
        self._active = False
        self._condition = IOCondition.OK
        self._state = ReaderState(position=self._where())
        return self.position

    def backspace(self) -> FilePosition:
        self._positionable(self.capabilities.backspace)
        self._require(ReaderLifecycle.READY)
        self._check()
        if self._endfile is EndfileState.AFTER:
            self._endfile = EndfileState.AT
            self._state = ReaderState(position=self._where())
            return self.position
        width = self.profile.binary_policy["record_marker_bytes"]
        origin = self._adapter.origin.offset
        cursor = self._adapter.boundary.offset
        try:
            while cursor > origin:
                if cursor - width < origin:
                    raise OSError("incomplete trailing marker during BACKSPACE")
                self._adapter.seek_bytes(cursor - width)
                data = self._exact(width)
                if len(data) != width:
                    raise OSError("missing trailing marker during BACKSPACE")
                marker = int.from_bytes(data, self.profile.binary_policy["byte_order"], signed=True)
                cursor -= abs(marker) + 2 * width
                if cursor < origin:
                    raise OSError("trailing marker crosses the connected view's beginning")
                if marker < 0 and cursor == origin:
                    raise OSError("continuation trailer has no preceding subrecord")
                if marker >= 0:
                    break
            self._adapter.seek_bytes(cursor)
            self._index = max(1, self._index - 1)
            self._endfile = EndfileState.BEFORE
            self._state = ReaderState(position=self._where())
        except (OSError, TypeError, ValueError):
            self._state = ReaderState(ReaderLifecycle.RECOVERY_REQUIRED, FilePosition.indeterminate())
            raise
        return self.position

    def resynchronize(self) -> FilePosition:
        return self.rewind()

    def close(self) -> None:
        state = self.state.close()
        if self.state.lifecycle is not ReaderLifecycle.CLOSED and self.owned:
            try:
                self._adapter.stream.close()
            finally:
                self._state = state
        else:
            self._state = state

    def __enter__(self) -> UnformattedSource:
        if self.state.lifecycle is ReaderLifecycle.CLOSED:
            raise ReaderStateError("source is closed")
        return self

    def __exit__(self, exc_type: type[BaseException] | None, exc_value: BaseException | None,
                 traceback: TracebackType | None) -> None:
        if self.state.lifecycle is ReaderLifecycle.EXECUTING:
            self.abort()
        self.close()
