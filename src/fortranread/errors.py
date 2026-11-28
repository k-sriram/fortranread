"""API errors and normalized Fortran I/O exceptions."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .results import ReadResult
    from .plans import PlanProgress


class UnsupportedFeatureError(ValueError):
    """The request is meaningful, but its capability is not implemented."""


class ReaderStateError(RuntimeError):
    """An operation is incompatible with the reader's current state."""


class ReadPlanError(ValueError):
    """A dynamic input-list dependency failed; progress is diagnostic only."""

    def __init__(self, message: str, *, progress: "PlanProgress | None" = None) -> None:
        super().__init__(message)
        self.progress = progress


class FortranReadError(Exception):
    """An I/O condition, with the complete resulting destination state."""

    def __init__(self, result: "ReadResult") -> None:
        from .results import ReadResult

        if not isinstance(result, ReadResult):
            raise TypeError("result must be a ReadResult")
        self.result = result
        message = result.diagnostic.message if result.diagnostic else result.condition.value
        super().__init__(message)


class EndOfFileError(FortranReadError):
    """The operation encountered an endfile condition."""


class EndOfRecordError(FortranReadError):
    """The operation encountered an end-of-record condition."""


class InputError(FortranReadError):
    """The operation encountered an input error."""
