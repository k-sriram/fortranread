"""Immutable result trees, scalar state and normalized I/O conditions."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Literal
from .typing import ReadValue, ScalarValue, StateMarker

from ._real import RealInfo, representation_bits
from ._complex import ComplexInfo, _validate_metadata
from ._sentinels import UNCHANGED, UNDEFINED, is_marker
from .state import FilePosition, PositionKnowledge
from .types import ResolvedType

DestinationPath = tuple[str | int, ...]


def validate_path(path: DestinationPath) -> None:
    if (type(path) is not tuple or not path or
            any(not (type(part) is str and part or type(part) is int and part >= 0) for part in path)):
        raise ValueError("a destination path is a nonempty tuple of names and nonnegative indices")


class IOCondition(str, Enum):
    OK = "OK"
    EOF = "EOF"
    EOR = "EOR"
    ERROR = "ERROR"


class DefinitionState(str, Enum):
    DEFINED = "DEFINED"
    UNSPECIFIED = "UNSPECIFIED"
    UNDEFINED = "UNDEFINED"


class AssignmentState(str, Enum):
    ASSIGNED = "ASSIGNED"
    UNCHANGED = "UNCHANGED"
    INDETERMINATE = "INDETERMINATE"


@dataclass(frozen=True)
class DestinationResult:
    path: DestinationPath
    type: ResolvedType
    value: ScalarValue = UNCHANGED
    assignment: AssignmentState = AssignmentState.UNCHANGED
    real: RealInfo | None = None
    complex: ComplexInfo | None = None

    def __post_init__(self) -> None:
        validate_path(self.path)
        if not isinstance(self.type, ResolvedType) or not isinstance(self.assignment, AssignmentState):
            raise TypeError("invalid resolved type or assignment state")
        object.__setattr__(self, "value", self.type.validate_initial(self.value))
        if self.assignment is AssignmentState.ASSIGNED and is_marker(self.value):
            raise ValueError("an assigned destination must have a defined value")
        if self.assignment is AssignmentState.INDETERMINATE and self.value is not UNDEFINED:
            raise ValueError("an indeterminate assignment must have an undefined value")
        if self.real is not None:
            if not isinstance(self.real, RealInfo):
                raise TypeError("real metadata must be RealInfo")
            if self.type.family != "real" or self.assignment is not AssignmentState.ASSIGNED:
                raise ValueError("real metadata requires an assigned real destination")
            bits = representation_bits(self.value, self.type.storage_bits)
            if self.real.bits != bits:
                raise ValueError("real metadata disagrees with the destination representation")

        if self.complex is not None:
            if self.type.family != "complex" or self.assignment is not AssignmentState.ASSIGNED:
                raise ValueError("complex metadata requires an assigned complex destination")
            _validate_metadata(self.value, self.complex, self.type.model["component_storage_bits"])

    @property
    def definition(self) -> DefinitionState:
        if self.value is UNCHANGED:
            return DefinitionState.UNSPECIFIED
        if self.value is UNDEFINED:
            return DefinitionState.UNDEFINED
        return DefinitionState.DEFINED


@dataclass(frozen=True)
class GroupResult:
    """Known children, or one aggregate marker for an unexpanded group."""

    path: DestinationPath
    items: tuple[DestinationResult | GroupResult, ...] | None = None
    marker: StateMarker = UNCHANGED

    def __post_init__(self) -> None:
        validate_path(self.path)
        if not is_marker(self.marker):
            raise ValueError("group marker must be UNCHANGED or UNDEFINED")
        if self.items is not None:
            _validate_items(self.items, self.path)
            if self.marker is not UNCHANGED:
                raise ValueError("a known group uses its children's states")

    @property
    def value(self) -> ReadValue:
        if self.items is None:
            return self.marker
        return tuple(item.value for item in self.items)


def _validate_items(items: tuple, parent: DestinationPath = ()) -> None:
    if type(items) is not tuple or any(not isinstance(item, (DestinationResult, GroupResult)) for item in items):
        raise TypeError("result items must be a tuple of destination or group results")
    paths = set()
    for item in items:
        if item.path[:-1] != parent or item.path in paths:
            raise ValueError("result paths must be unique immediate children of their parent")
        paths.add(item.path)


@dataclass(frozen=True)
class Diagnostic:
    message: str
    path: DestinationPath | None = None
    expected: ResolvedType | None = None
    position: FilePosition | None = None
    source: str | None = None
    excerpt: str | None = None
    category: str | None = None
    component: Literal["real", "imag"] | None = None

    def __post_init__(self) -> None:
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
    condition: IOCondition
    items: tuple[DestinationResult | GroupResult, ...] = ()
    position: FilePosition = FilePosition()
    diagnostic: Diagnostic | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.condition, IOCondition) or not isinstance(self.position, FilePosition):
            raise TypeError("invalid I/O condition or position")
        if self.diagnostic is not None and not isinstance(self.diagnostic, Diagnostic):
            raise TypeError("diagnostic must be a Diagnostic")
        _validate_items(self.items)
        if self.condition in (IOCondition.EOF, IOCondition.ERROR):
            if any(item.value is not UNDEFINED for item in self.destinations):
                raise ValueError("EOF and input errors make all effective destinations undefined")
            if any(item.marker is not UNDEFINED for item in self.unexpanded_groups):
                raise ValueError("unexpanded groups must be undefined after EOF or an input error")
        if self.condition is IOCondition.ERROR and self.position.knowledge is not PositionKnowledge.INDETERMINATE:
            raise ValueError("an input error requires an indeterminate resulting file position")

    @property
    def values(self) -> tuple[ReadValue, ...]:
        return tuple(item.value for item in self.items)

    @property
    def destinations(self) -> tuple[DestinationResult, ...]:
        def walk(items):
            for item in items:
                if isinstance(item, DestinationResult):
                    yield item
                elif item.items is not None:
                    yield from walk(item.items)
        return tuple(walk(self.items))

    @property
    def unexpanded_groups(self) -> tuple[GroupResult, ...]:
        def walk(items):
            for item in items:
                if isinstance(item, GroupResult):
                    if item.items is None:
                        yield item
                    else:
                        yield from walk(item.items)
        return tuple(walk(self.items))

    def raise_for_condition(self) -> None:
        from .errors import EndOfFileError, EndOfRecordError, InputError

        exception = {IOCondition.EOF: EndOfFileError, IOCondition.EOR: EndOfRecordError,
                     IOCondition.ERROR: InputError}.get(self.condition)
        if exception is not None:
            raise exception(self)
