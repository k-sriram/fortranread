"""Immutable logical positions and reader lifecycle transitions."""

from dataclasses import dataclass, replace
from enum import Enum
from .typing import StreamCookie

from .errors import ReaderStateError


class PositionKnowledge(str, Enum):
    KNOWN = "KNOWN"
    INDETERMINATE = "INDETERMINATE"
    UNAVAILABLE = "UNAVAILABLE"


class EndfileState(str, Enum):
    BEFORE = "BEFORE"
    AT = "AT"
    AFTER = "AFTER"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class FilePosition:
    """Record/column are one-based; byte offsets are zero-based.

    A stream cookie is opaque. Consumers must never do arithmetic on it.
    """

    knowledge: PositionKnowledge = PositionKnowledge.UNAVAILABLE
    record: int | None = None
    column: int | None = None
    byte_offset: int | None = None
    cookie: StreamCookie | None = None
    endfile: EndfileState = EndfileState.UNKNOWN

    def __post_init__(self) -> None:
        if not isinstance(self.knowledge, PositionKnowledge):
            raise TypeError("knowledge must be PositionKnowledge")
        if not isinstance(self.endfile, EndfileState):
            raise TypeError("endfile must be EndfileState")
        for name, minimum in (("record", 1), ("column", 1), ("byte_offset", 0)):
            value = getattr(self, name)
            if value is not None and (type(value) is not int or value < minimum):
                raise ValueError(f"{name} must be an integer >= {minimum}")
        if self.column is not None and self.record is None:
            raise ValueError("column requires a record")
        if self.cookie is not None and type(self.cookie) not in (int, str, bytes):
            raise TypeError("cookie must be an opaque integer, string or bytes")
        coordinates = (self.record, self.column, self.byte_offset, self.cookie)
        if self.knowledge is not PositionKnowledge.KNOWN:
            if any(value is not None for value in coordinates) or self.endfile is not EndfileState.UNKNOWN:
                raise ValueError("an unknown position cannot expose resumable coordinates")
        elif all(value is None for value in coordinates) and self.endfile is EndfileState.UNKNOWN:
            raise ValueError("a known position needs coordinates or endfile state")

    @classmethod
    def indeterminate(cls) -> "FilePosition":
        return cls(PositionKnowledge.INDETERMINATE)


class ReaderLifecycle(str, Enum):
    READY = "READY"
    EXECUTING = "EXECUTING"
    RECOVERY_REQUIRED = "RECOVERY_REQUIRED"
    CLOSED = "CLOSED"


@dataclass(frozen=True)
class ReaderState:
    lifecycle: ReaderLifecycle = ReaderLifecycle.READY
    position: FilePosition = FilePosition()

    def __post_init__(self) -> None:
        if not isinstance(self.lifecycle, ReaderLifecycle) or not isinstance(self.position, FilePosition):
            raise TypeError("invalid reader lifecycle or position")

    def begin(self) -> "ReaderState":
        self._require(ReaderLifecycle.READY)
        return replace(self, lifecycle=ReaderLifecycle.EXECUTING)

    def complete(self, position: FilePosition) -> "ReaderState":
        self._require(ReaderLifecycle.EXECUTING)
        if not isinstance(position, FilePosition):
            raise TypeError("position must be a FilePosition")
        lifecycle = (ReaderLifecycle.RECOVERY_REQUIRED
                     if position.knowledge is PositionKnowledge.INDETERMINATE
                     else ReaderLifecycle.READY)
        return ReaderState(lifecycle, position)

    def abort(self) -> "ReaderState":
        self._require(ReaderLifecycle.EXECUTING)
        return ReaderState(ReaderLifecycle.RECOVERY_REQUIRED, FilePosition.indeterminate())

    def recover(self, position: FilePosition) -> "ReaderState":
        if self.lifecycle not in (ReaderLifecycle.READY, ReaderLifecycle.RECOVERY_REQUIRED):
            raise ReaderStateError(f"cannot recover a {self.lifecycle.value} reader")
        if not isinstance(position, FilePosition) or position.knowledge is not PositionKnowledge.KNOWN:
            raise ReaderStateError("recovery must establish a known position")
        return ReaderState(position=position)

    def close(self) -> "ReaderState":
        if self.lifecycle is ReaderLifecycle.EXECUTING:
            raise ReaderStateError("cannot close during a transfer")
        return replace(self, lifecycle=ReaderLifecycle.CLOSED)

    def _require(self, lifecycle: ReaderLifecycle) -> None:
        if self.lifecycle is not lifecycle:
            raise ReaderStateError(f"expected {lifecycle.value}, found {self.lifecycle.value}")
