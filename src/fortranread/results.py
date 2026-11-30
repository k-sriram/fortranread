"""Immutable result trees, scalar state and normalized I/O conditions."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from enum import Enum
from typing import Literal, cast

from ._complex import ComplexInfo, ComplexValue, _validate_metadata
from ._real import RealInfo, RealNaN, representation_bits
from ._sentinels import UNCHANGED, UNDEFINED, is_marker
from .state import FilePosition, PositionKnowledge
from .types import ResolvedType
from .typing import ReadValue, ScalarValue, StateMarker

DestinationPath = tuple[str | int, ...]


def validate_path(path: DestinationPath) -> None:
    """Validate a path used by internal destination/result construction.

    Parameters
    ----------
    path : DestinationPath
        Nonempty tuple of nonempty strings or nonnegative integer indices.
        Boolean values are not indices.

    Returns
    -------
    None
        Successful validation leaves the path unchanged.

    Raises
    ------
    ValueError
        The path shape or a component is invalid.
    """
    if (
        type(path) is not tuple
        or not path
        or any(
            not (type(part) is str and part or type(part) is int and part >= 0)
            for part in path
        )
    ):
        raise ValueError(
            "a destination path is a nonempty tuple of names and nonnegative indices"
        )


class IOCondition(str, Enum):
    """Normalized outcome of a Fortran input operation.

    OK denotes success; EOF denotes end of file; ERROR denotes an input failure.
    EOR represents end of record for the shared result model, although nonadvancing
    input is not implemented. The string values are stable public identifiers.
    """

    OK = "OK"
    EOF = "EOF"
    EOR = "EOR"
    ERROR = "ERROR"


class DefinitionState(str, Enum):
    """Whether a destination has a usable value after the statement.

    DEFINED has a stored carrier. UNSPECIFIED corresponds to UNCHANGED without a
    supplied prior value. UNDEFINED corresponds to UNDEFINED, including invalidation
    after EOF or ERROR. Definition is separate from whether an assignment occurred.
    """

    DEFINED = "DEFINED"
    UNSPECIFIED = "UNSPECIFIED"
    UNDEFINED = "UNDEFINED"


class AssignmentState(str, Enum):
    """Whether a statement assigned, retained or invalidated a destination.

    ASSIGNED records a defined transfer; UNCHANGED records retention of prior
    state; INDETERMINATE records an invalidated assignment with an undefined value.
    Use DestinationResult.definition separately to determine value validity.
    """

    ASSIGNED = "ASSIGNED"
    UNCHANGED = "UNCHANGED"
    INDETERMINATE = "INDETERMINATE"


@dataclass(frozen=True)
class DestinationResult:
    """Immutable state and representation of one effective scalar destination.

    Parameters
    ----------
    path : DestinationPath
        Nonempty tuple of names and nonnegative repeat indices.
    type : ResolvedType
        Exact destination declaration/profile binding.
    value : ScalarValue, optional
        Stored carrier or state marker; defaults to UNCHANGED.
    assignment : AssignmentState, optional
        Transfer state, default UNCHANGED, independent of value definition.
    real : RealInfo, optional
        Matching metadata for an ASSIGNED scalar real only.
    complex : ComplexInfo, optional
        Matching paired metadata for an ASSIGNED complex only.

    Notes
    -----
    Construction validates exact target fit and representation agreement. An
    ASSIGNED result cannot contain a marker; INDETERMINATE requires UNDEFINED.
    Invalid paths/carriers/state combinations raise TypeError or ValueError.
    """

    path: DestinationPath
    type: ResolvedType
    value: ScalarValue = UNCHANGED
    assignment: AssignmentState = AssignmentState.UNCHANGED
    real: RealInfo | None = None
    complex: ComplexInfo | None = None

    def __post_init__(self) -> None:
        """Validate destination state, exact value fit and any component metadata."""
        validate_path(self.path)
        if not isinstance(self.type, ResolvedType) or not isinstance(
            self.assignment, AssignmentState
        ):
            raise TypeError("invalid resolved type or assignment state")
        object.__setattr__(self, "value", self.type.validate_initial(self.value))
        if self.assignment is AssignmentState.ASSIGNED and is_marker(self.value):
            raise ValueError("an assigned destination must have a defined value")
        if (
            self.assignment is AssignmentState.INDETERMINATE
            and self.value is not UNDEFINED
        ):
            raise ValueError("an indeterminate assignment must have an undefined value")
        if self.real is not None:
            if not isinstance(self.real, RealInfo):
                raise TypeError("real metadata must be RealInfo")
            if (
                self.type.family != "real"
                or self.assignment is not AssignmentState.ASSIGNED
            ):
                raise ValueError("real metadata requires an assigned real destination")
            bits = representation_bits(
                cast(float | RealNaN, self.value), self.type.storage_bits
            )
            if self.real.bits != bits:
                raise ValueError(
                    "real metadata disagrees with the destination representation"
                )

        if self.complex is not None:
            if (
                self.type.family != "complex"
                or self.assignment is not AssignmentState.ASSIGNED
            ):
                raise ValueError(
                    "complex metadata requires an assigned complex destination"
                )
            _validate_metadata(
                cast(ComplexValue, self.value),
                self.complex,
                self.type.model["component_storage_bits"],
            )

    @property
    def definition(self) -> DefinitionState:
        """Value definition state, independent of whether assignment occurred."""
        if self.value is UNCHANGED:
            return DefinitionState.UNSPECIFIED
        if self.value is UNDEFINED:
            return DefinitionState.UNDEFINED
        return DefinitionState.DEFINED


@dataclass(frozen=True)
class GroupResult:
    """Preserve a repeated/nested group or its unknown extent in a read result.

    Parameters
    ----------
    path : DestinationPath
        Path identifying the group.
    items : tuple of DestinationResult or GroupResult, optional
        Established immediate children. An empty tuple is a known empty group;
        None means the shape has not been expanded.
    marker : StateMarker, optional
        UNCHANGED or UNDEFINED for an unknown group. Known children require the
        default UNCHANGED marker and supply their own state.

    Notes
    -----
    No child paths or repeat extents are invented for an unentered dependency.
    Invalid child paths or marker combinations raise TypeError or ValueError.
    """

    path: DestinationPath
    items: tuple[DestinationResult | GroupResult, ...] | None = None
    marker: StateMarker = UNCHANGED

    def __post_init__(self) -> None:
        """Validate the group path and agreement between children and marker."""
        validate_path(self.path)
        if not is_marker(self.marker):
            raise ValueError("group marker must be UNCHANGED or UNDEFINED")
        if self.items is not None:
            _validate_items(self.items, self.path)
            if self.marker is not UNCHANGED:
                raise ValueError("a known group uses its children's states")

    @property
    def value(self) -> ReadValue:
        """Nested child-value tuple or the marker for an unexpanded group."""
        if self.items is None:
            return self.marker
        values: tuple[ReadValue, ...] = tuple(item.value for item in self.items)
        return values


def _validate_items(
    items: tuple[DestinationResult | GroupResult, ...], parent: DestinationPath = ()
) -> None:
    if type(items) is not tuple or any(
        not isinstance(item, (DestinationResult, GroupResult)) for item in items
    ):
        raise TypeError("result items must be a tuple of destination or group results")
    paths = set()
    for item in items:
        if item.path[:-1] != parent or item.path in paths:
            raise ValueError(
                "result paths must be unique immediate children of their parent"
            )
        paths.add(item.path)


@dataclass(frozen=True)
class Diagnostic:
    """Immutable structured context for an input or conversion failure.

    Parameters
    ----------
    message : str
        Human-readable explanation; wording is not a machine-readable protocol.
    path : DestinationPath, optional
        Effective destination path where the condition was detected.
    expected : ResolvedType, optional
        Expected destination type.
    position : FilePosition, optional
        Available detection position, which can differ from the final position.
    source : str, optional
        Descriptive source identity.
    excerpt : str, optional
        Input context, truncated to at most 256 units.
    category : str, optional
        Descriptive failure category supplied by the engine or converter.
    component : {"real", "imag"}, optional
        Failing complex component, while path/type still identify the whole value.

    Notes
    -----
    Use structured fields rather than parsing message or excerpt text. Invalid
    field types, paths or component labels raise TypeError or ValueError.
    """

    message: str
    path: DestinationPath | None = None
    expected: ResolvedType | None = None
    position: FilePosition | None = None
    source: str | None = None
    excerpt: str | None = None
    category: str | None = None
    component: Literal["real", "imag"] | None = None

    def __post_init__(self) -> None:
        """Validate diagnostic fields and truncate the excerpt to 256 units."""
        if not isinstance(self.message, str):
            raise TypeError("diagnostic message must be a string")
        if self.path is not None:
            validate_path(self.path)
        if self.expected is not None and not isinstance(self.expected, ResolvedType):
            raise TypeError("expected must be a resolved destination type")
        if self.position is not None and not isinstance(self.position, FilePosition):
            raise TypeError("diagnostic position must be a FilePosition")
        for key in ("source", "excerpt", "category"):
            value = getattr(self, key)
            if value is not None and not isinstance(value, str):
                raise TypeError(f"{key} must be a string")
        if self.component is not None and self.component not in ("real", "imag"):
            raise ValueError("diagnostic component must be real, imag or None")
        if self.excerpt is not None:
            object.__setattr__(self, "excerpt", self.excerpt[:256])


@dataclass(frozen=True)
class ReadResult:
    """Immutable condition, shaped destinations and final position of one READ.

    Parameters
    ----------
    condition : IOCondition
        Normalized statement outcome.
    items : tuple of DestinationResult or GroupResult, optional
        Immediate result children in input-list order; default is empty.
    position : FilePosition, optional
        Final source position, unavailable by default. ERROR requires an
        indeterminate position.
    diagnostic : Diagnostic, optional
        Detection context for the condition.

    Notes
    -----
    EOF/ERROR require all effective destinations and unexpanded groups to be
    UNDEFINED, regardless of earlier observed transfers. Successful nulls and
    early termination can retain initial values or markers. Invalid trees or
    condition/state combinations raise TypeError or ValueError.
    """

    condition: IOCondition
    items: tuple[DestinationResult | GroupResult, ...] = ()
    position: FilePosition = FilePosition()
    diagnostic: Diagnostic | None = None

    def __post_init__(self) -> None:
        """Validate result shape, value definition and final position."""
        if not isinstance(self.condition, IOCondition) or not isinstance(
            self.position, FilePosition
        ):
            raise TypeError("invalid I/O condition or position")
        if self.diagnostic is not None and not isinstance(self.diagnostic, Diagnostic):
            raise TypeError("diagnostic must be a Diagnostic")
        _validate_items(self.items)
        if self.condition in (IOCondition.EOF, IOCondition.ERROR):
            if any(item.value is not UNDEFINED for item in self.destinations):
                raise ValueError(
                    "EOF and input errors make all effective destinations undefined"
                )
            if any(item.marker is not UNDEFINED for item in self.unexpanded_groups):
                raise ValueError(
                    "unexpanded groups must be undefined after EOF or an input error"
                )
        if (
            self.condition is IOCondition.ERROR
            and self.position.knowledge is not PositionKnowledge.INDETERMINATE
        ):
            raise ValueError(
                "an input error requires an indeterminate resulting file position"
            )

    @property
    def values(self) -> tuple[ReadValue, ...]:
        """Values in plan order, retaining nested tuples and state markers."""
        return tuple(item.value for item in self.items)

    @property
    def destinations(self) -> tuple[DestinationResult, ...]:
        """Established scalar destinations in depth-first order."""

        def walk(
            items: tuple[DestinationResult | GroupResult, ...],
        ) -> Iterator[DestinationResult]:
            for item in items:
                if isinstance(item, DestinationResult):
                    yield item
                elif item.items is not None:
                    yield from walk(item.items)

        return tuple(walk(self.items))

    @property
    def unexpanded_groups(self) -> tuple[GroupResult, ...]:
        """Depth-first tuple of groups whose expansion was never reached."""

        def walk(
            items: tuple[DestinationResult | GroupResult, ...],
        ) -> Iterator[GroupResult]:
            for item in items:
                if isinstance(item, GroupResult):
                    if item.items is None:
                        yield item
                    else:
                        yield from walk(item.items)

        return tuple(walk(self.items))

    def raise_for_condition(self) -> None:
        """Return None for OK, otherwise raise an I/O exception carrying this result.

        Raises
        ------
        EndOfFileError
            condition is EOF.
        EndOfRecordError
            condition is EOR.
        InputError
            condition is ERROR.

        Notes
        -----
        The exception's result is this same completed snapshot; raising does not
        execute another read or change its values, definition states or position.
        """
        from .errors import EndOfFileError, EndOfRecordError, InputError

        exception = {
            IOCondition.EOF: EndOfFileError,
            IOCondition.EOR: EndOfRecordError,
            IOCondition.ERROR: InputError,
        }.get(self.condition)
        if exception is not None:
            raise exception(self)
