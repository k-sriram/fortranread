"""Public statement facade over the shared destination and source services."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from types import TracebackType
from typing import cast

from .binary import execute_unformatted
from .errors import ReaderStateError, UnsupportedFeatureError
from .formats import Format
from .formatted import execute_formatted
from .list_directed import execute_list
from .plans import ReadPlan
from .profiles import ProcessorProfile
from .results import ReadResult
from .sources import (
    ConnectionModes,
    FormattedSource,
    SourceCapabilities,
    TextStreamPolicy,
)
from .state import FilePosition, ReaderState
from .types import DestinationType
from .typing import BinaryStream, ReadValue, ScalarValue, TextStream
from .unformatted import UnformattedSource


def _connection(form: str, access: str, advancing: bool) -> str:
    if not isinstance(form, str) or not isinstance(access, str):
        raise TypeError("form and access must be strings")
    if type(advancing) is not bool:
        raise TypeError("advancing must be bool")
    if (
        form.lower() not in ("formatted", "unformatted")
        or access.lower() != "sequential"
        or not advancing
    ):
        raise UnsupportedFeatureError(
            "only sequential advancing formatted or unformatted input is implemented"
        )
    return form.lower()


class FortranReader:
    """Read Fortran input from one sequential file connection.

    Each read or execute call performs one complete Fortran-style READ. Declare
    destinations with Integer, Real, DoublePrecision, Logical, Character or Complex
    descriptors. Python values are the returned carriers. Use from_stream for an
    existing stream and internal for an in-memory Fortran internal file.

    Parameters
    ----------
    path : str or pathlib.Path
        Existing external input file. The reader opens it in binary mode and owns
        the connection; closing the reader closes this file.
    profile : ProcessorProfile, optional
        Recorded processor semantics. None loads the packaged Windows reference
        profile on every Python host; Linux semantics require explicit selection.
    modes : ConnectionModes, optional
        Formatted connection defaults. None uses the profile's defaults.
        Unformatted connections reject an explicit modes argument.
    form : {"formatted", "unformatted"}, optional
        Connection form, independent of each statement's format argument.
    access : {"sequential"}, optional
        Fortran access mode. Direct and stream access are unsupported.
    advancing : bool, optional
        Must be True; nonadvancing input is unsupported.

    Raises
    ------
    OSError
        The file cannot be opened.
    TypeError, ValueError
        A connection argument or mode is invalid.
    UnsupportedFeatureError
        The requested access, form/mode combination or profile representation is
        unsupported.

    Notes
    -----
    Use a context manager to close an owned file reliably. External reads advance
    through records. Ordinary internal reads restart at the first record on each
    statement. read raises for I/O conditions; read_result and execute return the
    condition and resulting destination/position state.

    Examples
    --------
    >>> from fortranread import FortranReader, Integer, Real
    >>> with FortranReader.internal("2 1D0") as reader:
    ...     values = reader.read(Integer(), Real(8))
    >>> values
    (2, 1.0)
    """

    _source: FormattedSource | UnformattedSource

    def __init__(
        self,
        path: str | Path,
        *,
        profile: ProcessorProfile | None = None,
        modes: ConnectionModes | None = None,
        form: str = "formatted",
        access: str = "sequential",
        advancing: bool = True,
    ) -> None:
        """Open and own an external sequential input file.

        Parameters
        ----------
        path : str or pathlib.Path
            Existing external input file. The reader opens it in binary mode and owns
            the connection; closing the reader closes this file.
        profile : ProcessorProfile, optional
            Recorded processor semantics. None loads the packaged Windows reference
            profile on every Python host; Linux semantics require explicit selection.
        modes : ConnectionModes, optional
            Formatted connection defaults. None uses the profile's defaults.
            Unformatted connections reject an explicit modes argument.
        form : {"formatted", "unformatted"}, optional
            Connection form, independent of each statement's format argument.
        access : {"sequential"}, optional
            Fortran access mode. Direct and stream access are unsupported.
        advancing : bool, optional
            Must be True; nonadvancing input is unsupported.

        Raises
        ------
        OSError
            The file cannot be opened.
        TypeError, ValueError
            A connection argument or mode is invalid.
        UnsupportedFeatureError
            The requested access, form/mode combination or profile representation is
            unsupported.
        """
        selected = _connection(form, access, advancing)
        if selected == "unformatted":
            if modes is not None:
                raise UnsupportedFeatureError(
                    "formatted connection modes do not apply to unformatted input"
                )
            self._source = UnformattedSource.open(path, profile=profile)
        else:
            self._source = FormattedSource.open(path, profile=profile, modes=modes)
        self._busy = False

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
        form: str = "formatted",
        access: str = "sequential",
        advancing: bool = True,
    ) -> FortranReader:
        """Attach a reader to an existing blocking input stream.

        Parameters
        ----------
        stream : BinaryStream or TextStream
            Readable stream positioned at the connection's origin. Byte streams can
            be seekable or forward-only. Decoded text is for formatted input only.
        profile : ProcessorProfile, optional
            Processor semantics; None selects the packaged default profile.
        text_policy : TextStreamPolicy, optional
            Required for decoded text, including StringIO. Certifies Latin-1 units
            and untranslated newlines. Rejected for unformatted input.
        owned : bool, optional
            False borrows the stream. True transfers close responsibility after
            successful attachment; a failed attachment leaves ownership with the caller.
        modes : ConnectionModes, optional
            Formatted defaults, derived from the profile when omitted. Rejected for
            unformatted input.
        identity : str, optional
            Descriptive source label for diagnostics; None leaves it anonymous.
        form : {"formatted", "unformatted"}, optional
            Connection form. Statements must select a matching format.
        access : {"sequential"}, optional
            Only sequential access is implemented.
        advancing : bool, optional
            Must be True.

        Returns
        -------
        FortranReader
            Connected reader whose origin is the stream's attachment checkpoint.

        Raises
        ------
        TypeError, ValueError
            The stream or a connection argument is invalid.
        UnsupportedFeatureError
            The requested representation, text policy or access mode is unsupported.

        Notes
        -----
        Do not move or modify the stream outside the reader while attached. Rewind
        and resynchronization return to the attachment checkpoint, not necessarily
        physical byte zero. Closing a borrowed reader leaves the stream open;
        buffering may nevertheless have read ahead.
        """
        selected = _connection(form, access, advancing)
        obj = cls.__new__(cls)
        if selected == "unformatted":
            if modes is not None or text_policy is not None:
                raise UnsupportedFeatureError(
                    "text policies and formatted modes do not apply to unformatted "
                    "input"
                )
            obj._source = UnformattedSource.from_stream(
                cast(BinaryStream, stream),
                profile=profile,
                owned=owned,
                identity=identity,
            )
        else:
            obj._source = FormattedSource.from_stream(
                stream,
                profile=profile,
                text_policy=text_policy,
                owned=owned,
                modes=modes,
                identity=identity,
            )
        obj._busy = False
        return obj

    @classmethod
    def internal(
        cls,
        records: str | Sequence[str],
        *,
        profile: ProcessorProfile | None = None,
        modes: ConnectionModes | None = None,
        identity: str | None = None,
    ) -> FortranReader:
        """Create a formatted reader over an immutable snapshot of internal records.

        Parameters
        ----------
        records : str or sequence of str
            One scalar character record, or an array of equal-length records. Newline
            characters are record contents, not separators. Units must fit Latin-1.
        profile : ProcessorProfile, optional
            Processor semantics; None selects the packaged default profile.
        modes : ConnectionModes, optional
            Formatted defaults, or the profile defaults when omitted.
        identity : str, optional
            Descriptive source label for diagnostics.

        Returns
        -------
        FortranReader
            Internal-file reader. Each ordinary read restarts at the first record.

        Raises
        ------
        TypeError, ValueError
            Records or modes are invalid, lengths differ or characters exceed the
            supported unit range.
        UnsupportedFeatureError
            The profile has no supported internal-character representation.

        Notes
        -----
        There is no external resource to own. REWIND and BACKSPACE are unavailable
        on internal files. A Python dependency abort requires resynchronize before
        another statement; ordinary EOF or input errors permit the next restart.
        """
        obj = cls.__new__(cls)
        obj._source = FormattedSource.internal(
            records, profile=profile, modes=modes, identity=identity
        )
        obj._busy = False
        return obj

    @property
    def profile(self) -> ProcessorProfile:
        """Recorded processor profile selected for this connection."""
        return self._source.profile

    @property
    def modes(self) -> ConnectionModes | None:
        """Immutable formatted connection defaults, or None for unformatted input."""
        return self._source.modes

    @property
    def form(self) -> str:
        """Connection form: "formatted" or "unformatted"."""
        return self._source.form

    @property
    def state(self) -> ReaderState:
        """Current immutable lifecycle and file-position snapshot."""
        return self._source.state

    @property
    def position(self) -> FilePosition:
        """Current logical coordinates and available physical checkpoint."""
        return self._source.position

    @property
    def capabilities(self) -> SourceCapabilities:
        """Positioning and internal-file capabilities of the connected source."""
        return self._source.capabilities

    @property
    def identity(self) -> str | None:
        """Descriptive source label, or None for an anonymous connection."""
        return self._source.identity

    def _idle(self) -> None:
        if self._busy:
            raise ReaderStateError("a dependency cannot re-enter its reader")

    def read(
        self,
        *types: DestinationType,
        initial: Sequence[ScalarValue] | None = None,
        format: str | Format | None = "*",
        decimal: str | None = None,
        blank: str | None = None,
        pad: str | None = None,
        rounding: str | None = None,
    ) -> tuple[ReadValue, ...]:
        """Execute one READ and return its values, raising for I/O conditions.

        Parameters
        ----------
        *types : DestinationType
            Library destination descriptors in transfer order. An empty list still
            executes one statement.
        initial : sequence of ScalarValue, optional
            Existing stored values or UNCHANGED/UNDEFINED markers, one per destination.
            Values must already fit exactly; they are not parsed or implicitly rounded.
        format : str, Format or None, optional
            "*" selects list-directed input. A parenthesized string or Format selects
            explicit editing. None requires an unformatted connection. The default
            is "*", including on a connection opened as unformatted.
        decimal : {"POINT", "COMMA"}, optional
            Statement decimal mode, inherited from the connection when None.
        blank : {"NULL", "ZERO"}, optional
            Numeric-field blank handling, inherited when None.
        pad : {"YES", "NO"}, optional
            Short-record padding mode, inherited when None.
        rounding : str, optional
            UP, DOWN, ZERO, NEAREST, COMPATIBLE or PROCESSOR_DEFINED. None inherits
            the connection mode; the profile determines effective input rounding.
            Formatted controls are case-insensitive and rejected on unformatted input.

        Returns
        -------
        tuple of ReadValue
            Values in destination order. Null input or slash termination retains
            supplied initial values or their state markers.

        Raises
        ------
        EndOfFileError, EndOfRecordError, InputError
            The statement returns EOF, EOR or ERROR. The exception's result contains
            the completed destination and position state; earlier transfers are not
            a rollback guarantee.
        TypeError, ValueError, UnsupportedFeatureError
            A declaration, initial value, format, mode or capability is invalid.
        ReaderStateError
            The connection is closed, busy or requires recovery.

        See Also
        --------
        read_result : Return ordinary I/O conditions as data instead of raising.
        """
        result = self.read_result(
            *types,
            initial=initial,
            format=format,
            decimal=decimal,
            blank=blank,
            pad=pad,
            rounding=rounding,
        )
        result.raise_for_condition()
        return result.values

    def read_result(
        self,
        *types: DestinationType,
        initial: Sequence[ScalarValue] | None = None,
        format: str | Format | None = "*",
        decimal: str | None = None,
        blank: str | None = None,
        pad: str | None = None,
        rounding: str | None = None,
    ) -> ReadResult:
        """Execute one flat READ and return its condition, values and state.

        Parameters
        ----------
        *types : DestinationType
            Library destination descriptors in transfer order. An empty list still
            executes one statement.
        initial : sequence of ScalarValue, optional
            Existing stored values or UNCHANGED/UNDEFINED markers, one per destination.
            Values must already fit exactly; they are not parsed or implicitly rounded.
        format : str, Format or None, optional
            "*" selects list-directed input. A parenthesized string or Format selects
            explicit editing. None requires an unformatted connection. The default
            is "*", including on a connection opened as unformatted.
        decimal : {"POINT", "COMMA"}, optional
            Statement decimal mode, inherited from the connection when None.
        blank : {"NULL", "ZERO"}, optional
            Numeric-field blank handling, inherited when None.
        pad : {"YES", "NO"}, optional
            Short-record padding mode, inherited when None.
        rounding : str, optional
            UP, DOWN, ZERO, NEAREST, COMPATIBLE or PROCESSOR_DEFINED. None inherits
            the connection mode; the profile determines effective input rounding.
            Formatted controls are case-insensitive and rejected on unformatted input.

        Returns
        -------
        ReadResult
            Immutable result, including ordinary EOF and input errors. EOF/ERROR
            invalidate effective destinations; inspect condition before using values.

        Raises
        ------
        TypeError, ValueError, UnsupportedFeatureError
            A declaration, initial value, format, mode or capability is invalid.
        ReaderStateError
            The connection is closed, busy or requires recovery.

        Notes
        -----
        I/O conditions are returned rather than raised. Python dependency/API failures
        remain exceptions. This is the detailed counterpart of read, not an extra
        statement or a different parsing path.
        """
        return self.execute(
            ReadPlan.from_types(*types, initial=initial),
            format=format,
            decimal=decimal,
            blank=blank,
            pad=pad,
            rounding=rounding,
        )

    def read_array(
        self,
        descriptor: DestinationType,
        *,
        count: int,
        initial: Sequence[ScalarValue] | None = None,
        format: str | Format | None = "*",
        decimal: str | None = None,
        blank: str | None = None,
        pad: str | None = None,
        rounding: str | None = None,
    ) -> tuple[ScalarValue, ...]:
        """Read a fixed number of homogeneous destinations in one statement.

        Parameters
        ----------
        descriptor : DestinationType
            Library descriptor shared by every element, validated even for count zero.
        count : int
            Nonnegative number of destinations; bool is not a count.
        initial : sequence of ScalarValue, optional
            Existing values or state markers, with exactly count entries.
        format : str, Format or None, optional
            "*" selects list-directed input. A parenthesized string or Format selects
            explicit editing. None requires an unformatted connection. The default
            is "*", including on a connection opened as unformatted.
        decimal : {"POINT", "COMMA"}, optional
            Statement decimal mode, inherited from the connection when None.
        blank : {"NULL", "ZERO"}, optional
            Numeric-field blank handling, inherited when None.
        pad : {"YES", "NO"}, optional
            Short-record padding mode, inherited when None.
        rounding : str, optional
            UP, DOWN, ZERO, NEAREST, COMPATIBLE or PROCESSOR_DEFINED. None inherits
            the connection mode; the profile determines effective input rounding.
            Formatted controls are case-insensitive and rejected on unformatted input.

        Returns
        -------
        tuple of ScalarValue
            Flat tuple in transfer order. Count zero returns an empty tuple after
            executing an empty-list statement, including its record-consumption rules.

        Raises
        ------
        EndOfFileError, EndOfRecordError, InputError
            An ordinary I/O condition occurs, as for read.
        TypeError, ValueError, UnsupportedFeatureError
            Count, declarations, initial values, modes or format are invalid.
        ReaderStateError
            The connection cannot execute a statement.
        """
        if type(count) is not int:
            raise TypeError("array count must be an integer, excluding bool")
        if count < 0:
            raise ValueError("array count cannot be negative")
        # Validate the descriptor even for a zero-size input list.
        from .types import require_descriptor

        require_descriptor(descriptor)
        if count == 0:
            descriptor.resolve(self.profile)
        return cast(
            tuple[ScalarValue, ...],
            self.read(
                *((descriptor,) * count),
                initial=initial,
                format=format,
                decimal=decimal,
                blank=blank,
                pad=pad,
                rounding=rounding,
            ),
        )

    def execute(
        self,
        plan: ReadPlan,
        *,
        format: str | Format | None = "*",
        decimal: str | None = None,
        blank: str | None = None,
        pad: str | None = None,
        rounding: str | None = None,
    ) -> ReadResult:
        """Execute one READ described by a nested or dependent input plan.

        Parameters
        ----------
        plan : ReadPlan
            Immutable input list. Dependent counts run only when expansion reaches
            them; repeat groups do not introduce extra READ statements.
        format : str, Format or None, optional
            "*" selects list-directed input. A parenthesized string or Format selects
            explicit editing. None requires an unformatted connection. The default
            is "*", including on a connection opened as unformatted.
        decimal : {"POINT", "COMMA"}, optional
            Statement decimal mode, inherited from the connection when None.
        blank : {"NULL", "ZERO"}, optional
            Numeric-field blank handling, inherited when None.
        pad : {"YES", "NO"}, optional
            Short-record padding mode, inherited when None.
        rounding : str, optional
            UP, DOWN, ZERO, NEAREST, COMPATIBLE or PROCESSOR_DEFINED. None inherits
            the connection mode; the profile determines effective input rounding.
            Formatted controls are case-insensitive and rejected on unformatted input.

        Returns
        -------
        ReadResult
            Detailed result preserving the plan's group shape, paths, destination
            states and resulting file position. Ordinary I/O conditions are returned.

        Raises
        ------
        ReadPlanError
            A dependent count or plan expansion fails. Attached progress is diagnostic
            only; the connection requires explicit recovery after a Python abort.
        ReaderStateError
            The connection is busy, closed or awaiting recovery, including recursive
            access from a dependency callback.
        TypeError, ValueError, UnsupportedFeatureError
            A plan, format, mode, initial capacity or capability is invalid.

        Notes
        -----
        Static declarations and capacities are checked before input, including
        unentered and zero-trip groups. Successful early termination retains initial
        state without evaluating dependencies it never reaches. EOF/ERROR make
        effective destinations undefined; ERROR makes position indeterminate.
        """
        self._idle()
        if not isinstance(plan, ReadPlan):
            raise TypeError("plan must be a ReadPlan")
        if format is None:
            if self.form != "unformatted":
                raise UnsupportedFeatureError(
                    "format=None requires an unformatted connection"
                )
            if any(value is not None for value in (decimal, blank, pad, rounding)):
                raise UnsupportedFeatureError(
                    "formatted statement controls do not apply to unformatted input"
                )
            self._busy = True
            try:
                return execute_unformatted(cast(UnformattedSource, self._source), plan)
            finally:
                self._busy = False
        if not isinstance(format, (str, Format)):
            raise TypeError("format must be a string, Format or None")
        if self.form != "formatted":
            raise UnsupportedFeatureError(
                "formatted input requires a formatted connection"
            )
        parsed = (
            None
            if format == "*"
            else Format(format) if isinstance(format, str) else format
        )
        operation = "list-directed" if parsed is None else "explicit-formatted"
        if operation not in self.profile.supported_operations:
            raise UnsupportedFeatureError(
                f"this processor build has no verified {operation} engine"
            )
        if cast(ConnectionModes, self.modes).encoding.upper() not in (
            "UNKNOWN",
            "DEFAULT",
        ):
            raise UnsupportedFeatureError(
                "only default-character encoding is implemented"
            )
        overrides = {
            key: value
            for key, value in (
                ("decimal", decimal),
                ("blank", blank),
                ("pad", pad),
                ("rounding", rounding),
            )
            if value is not None
        }
        modes = replace(cast(ConnectionModes, self.modes), **overrides)
        self._busy = True
        try:
            if parsed is None:
                return execute_list(cast(FormattedSource, self._source), plan, modes)
            return execute_formatted(
                cast(FormattedSource, self._source), plan, parsed, modes
            )
        finally:
            self._busy = False

    def rewind(self) -> FilePosition:
        """Restore the initial point of this external connection.

        Returns
        -------
        FilePosition
            New position after the supported source operation.

        Raises
        ------
        UnsupportedFeatureError
            The source does not advertise this operation. Internal files support
            resynchronization but not external REWIND/BACKSPACE.
        ReaderStateError
            The reader is busy, closed or in a state incompatible with the operation.
        OSError
            Underlying positioning fails; the resulting position can be indeterminate.

        Notes
        -----
        The initial point of an attached stream is its attachment checkpoint. Text
        cookies are opaque and are never adjusted with byte arithmetic.
        """
        self._idle()
        return self._source.rewind()

    def backspace(self) -> FilePosition:
        """Position before the previous record or endfile boundary.

        Returns
        -------
        FilePosition
            New position after the supported source operation.

        Raises
        ------
        UnsupportedFeatureError
            The source does not advertise this operation. Internal files support
            resynchronization but not external REWIND/BACKSPACE.
        ReaderStateError
            The reader is busy, closed or in a state incompatible with the operation.
        OSError
            Underlying positioning fails; the resulting position can be indeterminate.

        Notes
        -----
        The initial point of an attached stream is its attachment checkpoint. Text
        cookies are opaque and are never adjusted with byte arithmetic.
        """
        self._idle()
        return self._source.backspace()

    def resynchronize(self) -> FilePosition:
        """Discard buffered state and restore the connection's initial point.

        Returns
        -------
        FilePosition
            New position after the supported source operation.

        Raises
        ------
        UnsupportedFeatureError
            The source does not advertise this operation. Internal files support
            resynchronization but not external REWIND/BACKSPACE.
        ReaderStateError
            The reader is busy, closed or in a state incompatible with the operation.
        OSError
            Underlying positioning fails; the resulting position can be indeterminate.

        Notes
        -----
        The initial point of an attached stream is its attachment checkpoint. Text
        cookies are opaque and are never adjusted with byte arithmetic.
        """
        self._idle()
        return self._source.resynchronize()

    def close(self) -> None:
        """Close this connection, closing its underlying stream only when owned.

        Repeated close is harmless. Borrowed streams stay open. A busy transfer cannot
        be closed directly and raises ReaderStateError; context-manager exit first
        aborts active source execution. Source-close errors propagate.
        """
        self._idle()
        self._source.close()

    def __enter__(self) -> FortranReader:
        """Return this reader for a with statement; raise ReaderStateError if closed."""
        self._source.__enter__()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Abort active source execution and close the connection on context exit.

        The exception arguments are supplied by Python. Returns None, so an exception
        from the with block is not suppressed. Borrowed streams remain open.
        """
        return self._source.__exit__(exc_type, exc_value, traceback)
