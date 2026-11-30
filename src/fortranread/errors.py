"""API errors and normalized Fortran I/O exceptions."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .plans import PlanProgress
    from .results import ReadResult


class UnsupportedFeatureError(ValueError):
    """A requested descriptor, mode, representation or operation is unsupported.

    This ValueError subclass reports a library capability boundary, not an ordinary
    Fortran I/O condition. It does not carry a ReadResult.
    """


class ReaderStateError(RuntimeError):
    """An operation conflicts with the connection or transfer lifecycle.

    Examples include reading a closed connection, re-entering from a dependency,
    advancing with a pending destination, and reuse before required recovery.
    This RuntimeError subclass is distinct from an ordinary input condition.
    """


class ReadPlanError(ValueError):
    """A dependent input-list callback or expansion failed.

    Parameters
    ----------
    message : str
        Description of the dependency or expansion failure.
    progress : PlanProgress, optional
        Partial observations for diagnosis, not valid post-error destination values.

    Attributes
    ----------
    progress : PlanProgress or None
        Snapshot captured by the failing execution, when available.
    """

    def __init__(self, message: str, *, progress: "PlanProgress | None" = None) -> None:
        """Create an input-list failure with optional diagnostic progress.

        Parameters
        ----------
        message : str
            Description of the dependency or expansion failure.
        progress : PlanProgress, optional
            Partial observations for diagnosis, not valid post-error destination values.
        """
        super().__init__(message)
        self.progress = progress


class FortranReadError(Exception):
    """Base exception for a completed statement's Fortran I/O condition.

    Parameters
    ----------
    result : ReadResult
        Complete immutable result of the failed statement.

    Attributes
    ----------
    result : ReadResult
        The supplied snapshot, including condition, destinations and final position.

    Notes
    -----
    The message comes from the diagnostic when available, otherwise the condition.
    Use result's structured fields instead of parsing the exception text.
    """

    def __init__(self, result: "ReadResult") -> None:
        """Create an I/O exception carrying the completed ReadResult.

        Parameters
        ----------
        result : ReadResult
            Complete immutable result of the failed statement.

        Attributes
        ----------
        result : ReadResult
            The supplied snapshot, including condition, destinations and final position.

        Notes
        -----
        The message comes from the diagnostic when available, otherwise the condition.
        Use result's structured fields instead of parsing the exception text.

        Raises
        ------
        TypeError
            result is not a ReadResult.
        """
        from .results import ReadResult

        if not isinstance(result, ReadResult):
            raise TypeError("result must be a ReadResult")
        self.result = result
        message = (
            result.diagnostic.message if result.diagnostic else result.condition.value
        )
        super().__init__(message)


class EndOfFileError(FortranReadError):
    """A READ encountered end of file (IOCondition.EOF).

    Parameters
    ----------
    result : ReadResult
        Complete immutable result of the failed statement.

    Attributes
    ----------
    result : ReadResult
        The supplied snapshot, including condition, destinations and final position.

    Notes
    -----
    The message comes from the diagnostic when available, otherwise the condition.
    Use result's structured fields instead of parsing the exception text.
    """


class EndOfRecordError(FortranReadError):
    """A READ encountered end of record (IOCondition.EOR).

    Parameters
    ----------
    result : ReadResult
        Complete immutable result of the failed statement.

    Attributes
    ----------
    result : ReadResult
        The supplied snapshot, including condition, destinations and final position.

    Notes
    -----
    The message comes from the diagnostic when available, otherwise the condition.
    Use result's structured fields instead of parsing the exception text.
    """


class InputError(FortranReadError):
    """A READ encountered an input error (IOCondition.ERROR).

    Parameters
    ----------
    result : ReadResult
        Complete immutable result of the failed statement.

    Attributes
    ----------
    result : ReadResult
        The supplied snapshot, including condition, destinations and final position.

    Notes
    -----
    The message comes from the diagnostic when available, otherwise the condition.
    Use result's structured fields instead of parsing the exception text.
    """
