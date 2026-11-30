"""Immutable logical positions and reader lifecycle transitions."""

from dataclasses import dataclass, replace
from enum import Enum

from .errors import ReaderStateError
from .typing import StreamCookie


class PositionKnowledge(str, Enum):
    """Availability of resumable source coordinates.

    KNOWN exposes established coordinates or endfile state. UNAVAILABLE means no
    such position was supplied. INDETERMINATE means a failure invalidated position;
    it must not be treated as a recoverable offset.
    """

    KNOWN = "KNOWN"
    INDETERMINATE = "INDETERMINATE"
    UNAVAILABLE = "UNAVAILABLE"


class EndfileState(str, Enum):
    """Logical relation to an external endfile boundary.

    BEFORE, AT and AFTER describe known endfile state; UNKNOWN means that relation
    is unavailable. Endfile state is independent of byte offsets and record indices.
    """

    BEFORE = "BEFORE"
    AT = "AT"
    AFTER = "AFTER"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class FilePosition:
    """Immutable logical coordinates and an optional physical checkpoint.

    Parameters
    ----------
    knowledge : PositionKnowledge, optional
        Availability of the position; defaults to UNAVAILABLE.
    record : int, optional
        One-based logical record number.
    column : int, optional
        One-based logical character column; requires a record number.
    byte_offset : int, optional
        Zero-based physical byte offset, when the source can establish it.
    cookie : StreamCookie, optional
        Opaque integer, string or bytes checkpoint, especially for decoded text.
        Pass it back unchanged; arithmetic on a cookie is invalid.
    endfile : EndfileState, optional
        Logical endfile relation, default UNKNOWN.

    Notes
    -----
    Unknown/indeterminate positions expose no coordinates or known endfile state.
    Known positions need at least one coordinate or endfile relation. Logical
    columns can be virtual and do not imply an equivalent physical offset.
    Invalid coordinates or state combinations raise TypeError or ValueError.
    """

    knowledge: PositionKnowledge = PositionKnowledge.UNAVAILABLE
    record: int | None = None
    column: int | None = None
    byte_offset: int | None = None
    cookie: StreamCookie | None = None
    endfile: EndfileState = EndfileState.UNKNOWN

    def __post_init__(self) -> None:
        """Validate coordinates against position knowledge and endfile state."""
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
            if (
                any(value is not None for value in coordinates)
                or self.endfile is not EndfileState.UNKNOWN
            ):
                raise ValueError(
                    "an unknown position cannot expose resumable coordinates"
                )
        elif (
            all(value is None for value in coordinates)
            and self.endfile is EndfileState.UNKNOWN
        ):
            raise ValueError("a known position needs coordinates or endfile state")

    @classmethod
    def indeterminate(cls) -> "FilePosition":
        """Return a position invalidated by failure, without resumable coordinates."""
        return cls(PositionKnowledge.INDETERMINATE)


class ReaderLifecycle(str, Enum):
    """Allowed connection states for statement execution and recovery.

    READY permits a statement, EXECUTING denotes an active transfer,
    RECOVERY_REQUIRED blocks normal reuse until supported recovery, and CLOSED
    ends the connection's lifetime.
    """

    READY = "READY"
    EXECUTING = "EXECUTING"
    RECOVERY_REQUIRED = "RECOVERY_REQUIRED"
    CLOSED = "CLOSED"


@dataclass(frozen=True)
class ReaderState:
    """An immutable lifecycle/position pair for source implementations.

    Parameters
    ----------
    lifecycle : ReaderLifecycle, optional
        Initial lifecycle, default READY.
    position : FilePosition, optional
        Position snapshot, unavailable by default.

    Notes
    -----
    Transition methods return new states; they do not perform I/O or establish
    coordinates themselves. The owning source supplies actual positions and
    capabilities. Invalid field types raise TypeError.
    """

    lifecycle: ReaderLifecycle = ReaderLifecycle.READY
    position: FilePosition = FilePosition()

    def __post_init__(self) -> None:
        """Require ReaderLifecycle and FilePosition instances."""
        if not isinstance(self.lifecycle, ReaderLifecycle) or not isinstance(
            self.position, FilePosition
        ):
            raise TypeError("invalid reader lifecycle or position")

    def begin(self) -> "ReaderState":
        """Return an EXECUTING state from READY; raise ReaderStateError in any other
        lifecycle.
        """
        self._require(ReaderLifecycle.READY)
        return replace(self, lifecycle=ReaderLifecycle.EXECUTING)

    def complete(self, position: FilePosition) -> "ReaderState":
        """Finish an EXECUTING state with an established position snapshot.

        Parameters
        ----------
        position : FilePosition
            Final position supplied by the source.

        Returns
        -------
        ReaderState
            RECOVERY_REQUIRED if position is indeterminate, otherwise READY.

        Raises
        ------
        ReaderStateError
            No statement is executing.
        TypeError
            position is not a FilePosition.
        """
        self._require(ReaderLifecycle.EXECUTING)
        if not isinstance(position, FilePosition):
            raise TypeError("position must be a FilePosition")
        lifecycle = (
            ReaderLifecycle.RECOVERY_REQUIRED
            if position.knowledge is PositionKnowledge.INDETERMINATE
            else ReaderLifecycle.READY
        )
        return ReaderState(lifecycle, position)

    def abort(self) -> "ReaderState":
        """Return RECOVERY_REQUIRED with indeterminate position; requires EXECUTING or
        raises ReaderStateError.
        """
        self._require(ReaderLifecycle.EXECUTING)
        return ReaderState(
            ReaderLifecycle.RECOVERY_REQUIRED, FilePosition.indeterminate()
        )

    def recover(self, position: FilePosition) -> "ReaderState":
        """Return READY at a known position established by the source.

        Parameters
        ----------
        position : FilePosition
            Must have PositionKnowledge.KNOWN.

        Raises
        ------
        ReaderStateError
            Current lifecycle is neither READY nor RECOVERY_REQUIRED, or the supplied
            position is not known. This method does not reposition a real stream.
        """
        if self.lifecycle not in (
            ReaderLifecycle.READY,
            ReaderLifecycle.RECOVERY_REQUIRED,
        ):
            raise ReaderStateError(f"cannot recover a {self.lifecycle.value} reader")
        if (
            not isinstance(position, FilePosition)
            or position.knowledge is not PositionKnowledge.KNOWN
        ):
            raise ReaderStateError("recovery must establish a known position")
        return ReaderState(position=position)

    def close(self) -> "ReaderState":
        """Return CLOSED without performing I/O; raise ReaderStateError if a transfer is
        EXECUTING.
        """
        if self.lifecycle is ReaderLifecycle.EXECUTING:
            raise ReaderStateError("cannot close during a transfer")
        return replace(self, lifecycle=ReaderLifecycle.CLOSED)

    def _require(self, lifecycle: ReaderLifecycle) -> None:
        if self.lifecycle is not lifecycle:
            raise ReaderStateError(
                f"expected {lifecycle.value}, found {self.lifecycle.value}"
            )
