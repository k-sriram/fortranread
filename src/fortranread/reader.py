"""Public statement facade over the shared destination and source services."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from types import TracebackType

from .typing import BinaryStream, ReadValue, ScalarValue, TextStream

from .errors import ReaderStateError, UnsupportedFeatureError
from .list_directed import execute_list
from .formats import Format
from .formatted import execute_formatted
from .binary import execute_unformatted
from .unformatted import UnformattedSource
from .plans import ReadPlan
from .profiles import ProcessorProfile
from .results import ReadResult
from .sources import ConnectionModes, FormattedSource, SourceCapabilities, TextStreamPolicy
from .state import FilePosition, ReaderState
from .types import DestinationType


def _connection(form, access, advancing):
    if not isinstance(form, str) or not isinstance(access, str):
        raise TypeError("form and access must be strings")
    if type(advancing) is not bool:
        raise TypeError("advancing must be bool")
    if form.lower() not in ("formatted", "unformatted") or access.lower() != "sequential" or not advancing:
        raise UnsupportedFeatureError("only sequential advancing formatted or unformatted input is implemented")
    return form.lower()


class FortranReader:
    """One connection; each read/execute call performs one complete statement.

    Use library descriptors as destinations. read returns a tuple or raises an
    I/O exception; read_result and execute retain detailed conditions/state.
    """

    def __init__(self, path: str | Path, *, profile: ProcessorProfile | None = None,
                 modes: ConnectionModes | None = None, form: str = "formatted",
                 access: str = "sequential", advancing: bool = True) -> None:
        selected = _connection(form, access, advancing)
        if selected == "unformatted":
            if modes is not None:
                raise UnsupportedFeatureError("formatted connection modes do not apply to unformatted input")
            self._source = UnformattedSource.open(path, profile=profile)
        else:
            self._source = FormattedSource.open(path, profile=profile, modes=modes)
        self._busy = False

    @classmethod
    def from_stream(cls, stream: BinaryStream | TextStream, *, profile: ProcessorProfile | None = None,
                    text_policy: TextStreamPolicy | None = None, owned: bool = False,
                    modes: ConnectionModes | None = None, identity: str | None = None,
                    form: str = "formatted", access: str = "sequential", advancing: bool = True) -> FortranReader:
        selected = _connection(form, access, advancing)
        obj = cls.__new__(cls)
        if selected == "unformatted":
            if modes is not None or text_policy is not None:
                raise UnsupportedFeatureError("text policies and formatted modes do not apply to unformatted input")
            obj._source = UnformattedSource.from_stream(stream, profile=profile, owned=owned, identity=identity)
        else:
            obj._source = FormattedSource.from_stream(stream, profile=profile, text_policy=text_policy,
                                                     owned=owned, modes=modes, identity=identity)
        obj._busy = False
        return obj

    @classmethod
    def internal(cls, records: str | Sequence[str], *, profile: ProcessorProfile | None = None,
                 modes: ConnectionModes | None = None, identity: str | None = None) -> FortranReader:
        obj = cls.__new__(cls)
        obj._source = FormattedSource.internal(records, profile=profile, modes=modes, identity=identity)
        obj._busy = False
        return obj

    @property
    def profile(self) -> ProcessorProfile:
        return self._source.profile

    @property
    def modes(self) -> ConnectionModes | None:
        return self._source.modes

    @property
    def form(self) -> str:
        return self._source.form

    @property
    def state(self) -> ReaderState:
        return self._source.state

    @property
    def position(self) -> FilePosition:
        return self._source.position

    @property
    def capabilities(self) -> SourceCapabilities:
        return self._source.capabilities

    @property
    def identity(self) -> str | None:
        return self._source.identity

    def _idle(self):
        if self._busy:
            raise ReaderStateError("a dependency cannot re-enter its reader")

    def read(self, *types: DestinationType, initial: Sequence[ScalarValue] | None = None,
             format: str | Format | None = "*", decimal: str | None = None, blank: str | None = None,
             pad: str | None = None, rounding: str | None = None) -> tuple[ReadValue, ...]:
        """Return statement values or raise an I/O exception carrying its result."""
        result = self.read_result(*types, initial=initial, format=format, decimal=decimal,
                                  blank=blank, pad=pad, rounding=rounding)
        result.raise_for_condition()
        return result.values

    def read_result(self, *types: DestinationType, initial: Sequence[ScalarValue] | None = None,
                    format: str | Format | None = "*", decimal: str | None = None, blank: str | None = None,
                    pad: str | None = None, rounding: str | None = None) -> ReadResult:
        """Return conditions, values and state using the same engine as read."""
        return self.execute(ReadPlan.from_types(*types, initial=initial), format=format, decimal=decimal,
                            blank=blank, pad=pad, rounding=rounding)

    def read_array(self, descriptor: DestinationType, *, count: int, initial: Sequence[ScalarValue] | None = None,
                   format: str | Format | None = "*", decimal: str | None = None, blank: str | None = None,
                   pad: str | None = None, rounding: str | None = None) -> tuple[ScalarValue, ...]:
        """Read a homogeneous flat tuple in one statement, including count zero."""
        if type(count) is not int:
            raise TypeError("array count must be an integer, excluding bool")
        if count < 0:
            raise ValueError("array count cannot be negative")
        # Validate the descriptor even for a zero-size input list.
        from .types import require_descriptor
        require_descriptor(descriptor)
        if count == 0:
            descriptor.resolve(self.profile)
        return self.read(*((descriptor,) * count), initial=initial, format=format, decimal=decimal,
                         blank=blank, pad=pad, rounding=rounding)

    def execute(self, plan: ReadPlan, *, format: str | Format | None = "*", decimal: str | None = None,
                blank: str | None = None, pad: str | None = None, rounding: str | None = None) -> ReadResult:
        """Execute a lazy destination plan without adding statement boundaries."""
        self._idle()
        if not isinstance(plan, ReadPlan):
            raise TypeError("plan must be a ReadPlan")
        if format is None:
            if self.form != "unformatted":
                raise UnsupportedFeatureError("format=None requires an unformatted connection")
            if any(value is not None for value in (decimal, blank, pad, rounding)):
                raise UnsupportedFeatureError("formatted statement controls do not apply to unformatted input")
            self._busy = True
            try:
                return execute_unformatted(self._source, plan)
            finally:
                self._busy = False
        if not isinstance(format, (str, Format)):
            raise TypeError("format must be a string, Format or None")
        if self.form != "formatted":
            raise UnsupportedFeatureError("formatted input requires a formatted connection")
        parsed = None if format == "*" else Format(format) if isinstance(format, str) else format
        operation = "list-directed" if parsed is None else "explicit-formatted"
        if operation not in self.profile.supported_operations:
            raise UnsupportedFeatureError(f"this processor build has no verified {operation} engine")
        if self.modes.encoding.upper() not in ("UNKNOWN", "DEFAULT"):
            raise UnsupportedFeatureError("only default-character encoding is implemented")
        overrides = {key: value for key, value in (
            ("decimal", decimal), ("blank", blank), ("pad", pad), ("rounding", rounding)) if value is not None}
        modes = replace(self.modes, **overrides)
        self._busy = True
        try:
            if parsed is None:
                return execute_list(self._source, plan, modes)
            return execute_formatted(self._source, plan, parsed, modes)
        finally:
            self._busy = False

    def rewind(self) -> FilePosition:
        self._idle()
        return self._source.rewind()

    def backspace(self) -> FilePosition:
        self._idle()
        return self._source.backspace()

    def resynchronize(self) -> FilePosition:
        self._idle()
        return self._source.resynchronize()

    def close(self) -> None:
        self._idle()
        self._source.close()

    def __enter__(self) -> FortranReader:
        self._source.__enter__()
        return self

    def __exit__(self, exc_type: type[BaseException] | None, exc_value: BaseException | None,
                 traceback: TracebackType | None) -> None:
        return self._source.__exit__(exc_type, exc_value, traceback)
