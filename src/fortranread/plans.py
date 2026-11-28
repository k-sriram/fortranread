"""Validated input lists and a source-independent, lazy transfer protocol.

PlanExecution accepts values already converted to their target representations.
It neither parses input nor creates a reader or a statement boundary.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Literal

from .typing import InitialValue, ReadValue, ScalarValue, StateMarker
from ._sentinels import _Marker

from ._sentinels import INHERIT, UNCHANGED, UNDEFINED, is_marker
from ._real import RealInfo, RealNaN
from ._complex import ComplexInfo, ComplexValue
from .errors import ReadPlanError, ReaderStateError, UnsupportedFeatureError
from .profiles import ProcessorProfile
from .results import (AssignmentState, DestinationPath, DestinationResult, Diagnostic,
                      GroupResult, IOCondition, ReadResult)
from .state import FilePosition
from .types import DestinationType, ResolvedType, require_descriptor


def _name(name: str) -> None:
    if not isinstance(name, str) or not name.isidentifier():
        raise ValueError("plan names must be nonempty Python identifiers")


def _initial(value: Any, active: set[int] | None = None) -> Any:
    """Freeze nested initial capacities and reject mutable/arbitrary values."""
    if is_marker(value) or value is INHERIT or type(value) in (int, float, bool, str, RealNaN, ComplexValue):
        return value
    if isinstance(value, (list, tuple)):
        active = set() if active is None else active
        if id(value) in active:
            raise ValueError("initial values cannot contain cycles")
        active.add(id(value))
        result = tuple(_initial(item, active) for item in value)
        active.remove(id(value))
        return result
    raise TypeError("initial values must be scalar carriers, state markers or sequences")


@dataclass(frozen=True)
class Field:
    name: str
    type: DestinationType
    initial: ScalarValue = UNCHANGED

    def __post_init__(self) -> None:
        _name(self.name)
        require_descriptor(self.type)
        if type(self.initial) not in (int, float, bool, str, RealNaN, ComplexValue) and not is_marker(self.initial):
            raise TypeError("field initial value must be a scalar carrier or state marker")


@dataclass(frozen=True)
class Repeat:
    name: str
    body: DestinationType | ReadPlan
    count: int | Callable[[ReadContext], int]
    initial: list[InitialValue] | tuple[InitialValue, ...] | StateMarker | Literal[_Marker.INHERIT] = INHERIT

    def __post_init__(self) -> None:
        _name(self.name)
        if not isinstance(self.body, ReadPlan):
            require_descriptor(self.body)
        if type(self.count) is not int and not callable(self.count):
            raise TypeError("repeat count must be an integer or callable")
        if type(self.count) is int and self.count < 0:
            raise ValueError("repeat count cannot be negative")
        object.__setattr__(self, "initial", _initial(self.initial))
        if self.initial is not INHERIT and not is_marker(self.initial) and type(self.initial) is not tuple:
            raise TypeError("repeat initial state must be a sequence or state marker")
        if type(self.count) is int and type(self.initial) is tuple and len(self.initial) < self.count:
            raise ValueError("repeat initial capacity is shorter than the fixed count")


@dataclass(frozen=True, init=False)
class ReadPlan:
    items: tuple[Field | Repeat, ...]

    def __init__(self, *items: Field | Repeat) -> None:
        if any(type(item) not in (Field, Repeat) for item in items):
            raise TypeError("a read plan contains Field and Repeat instances")
        if len({item.name for item in items}) != len(items):
            raise ValueError("names must be unique within a plan")
        object.__setattr__(self, "items", items)

    @classmethod
    def from_types(cls, *types: DestinationType, initial: Sequence[ScalarValue] | None = None) -> ReadPlan:
        """Normalize a flat destination list; paths use names _0, _1, ..."""
        for descriptor in types:
            require_descriptor(descriptor)
        if initial is None:
            values = (UNCHANGED,) * len(types)
        else:
            if not isinstance(initial, Sequence) or isinstance(initial, (str, bytes)):
                raise TypeError("initial must be a sequence in destination order")
            values = tuple(initial)
            if len(values) != len(types):
                raise ValueError("initial values must match the destination count")
        return cls(*(Field(f"_{index}", descriptor, value)
                     for index, (descriptor, value) in enumerate(zip(types, values))))

    def validate(self, profile: ProcessorProfile) -> None:
        _compile(self, profile)

    def start(self, profile: ProcessorProfile) -> PlanExecution:
        return PlanExecution(self, profile)


@dataclass(frozen=True)
class _Field:
    name: str
    type: ResolvedType
    initial: Any


@dataclass(frozen=True)
class _Repeat:
    name: str
    body: ResolvedType | tuple
    count: int | Callable
    initial: Any


def _compile(plan: ReadPlan, profile: ProcessorProfile) -> tuple:
    if not isinstance(profile, ProcessorProfile):
        raise TypeError("profile must be a ProcessorProfile")
    result = []
    for item in plan.items:
        if isinstance(item, Field):
            resolved = item.type.resolve(profile)
            result.append(_Field(item.name, resolved, resolved.validate_initial(item.initial)))
        else:
            body = (_compile(item.body, profile) if isinstance(item.body, ReadPlan)
                    else item.body.resolve(profile))
            compiled = _Repeat(item.name, body, item.count, item.initial)
            _validate_repeat_initial(compiled, item.initial)
            result.append(compiled)
    return tuple(result)


def _validate_repeat_initial(spec: _Repeat, initial: Any) -> None:
    if initial is INHERIT or is_marker(initial):
        return
    if type(initial) is not tuple:
        raise TypeError("repeat initial state must be a sequence or marker")
    if type(spec.count) is int and len(initial) < spec.count:
        raise ValueError("repeat initial capacity is shorter than the fixed count")
    # Validate even unused capacity before transfer; callbacks remain unevaluated.
    for value in initial:
        _validate_body_initial(spec.body, value)


def _validate_body_initial(body: ResolvedType | tuple, initial: Any) -> None:
    if isinstance(body, ResolvedType):
        body.validate_initial(initial)
        return
    if initial is INHERIT or is_marker(initial):
        return
    if type(initial) is not tuple or len(initial) != len(body):
        raise ValueError("group initial values must match its field/group count")
    for spec, value in zip(body, initial):
        if isinstance(spec, _Field):
            spec.type.validate_initial(value)
        else:
            _validate_repeat_initial(spec, value)


def _child_initial(initial: Any, index: int, fallback: Any) -> Any:
    if initial is INHERIT:
        return fallback
    if is_marker(initial):
        return initial
    return initial[index]


@dataclass(frozen=True)
class ReadContext(Mapping[str, ReadValue]):
    """A read-only snapshot containing only defined earlier values."""

    _values: Mapping[str, ReadValue]

    def __post_init__(self) -> None:
        object.__setattr__(self, "_values", MappingProxyType(dict(self._values)))
        for name in self._values:
            _name(name)
        if any(not _defined(value) for value in self._values.values()):
            raise ValueError("a dependency context contains defined values only")

    def __getitem__(self, name: str) -> ReadValue:
        try:
            return self._values[name]
        except KeyError as error:
            raise ReadPlanError(f"dependency {name!r} is unavailable, undefined or not earlier") from error

    def __iter__(self) -> Iterator[str]:
        return iter(self._values)

    def __len__(self) -> int:
        return len(self._values)

    def __contains__(self, name: object) -> bool:
        return name in self._values


@dataclass(frozen=True)
class PendingDestination:
    path: DestinationPath
    type: ResolvedType
    initial: ScalarValue


@dataclass(frozen=True)
class PlanProgress:
    """Observations before an abort, not valid post-error destination values."""

    destinations: tuple[DestinationResult, ...]
    pending: DestinationPath | None
    extents: tuple[tuple[DestinationPath, int], ...]
    aborted: bool


def _defined(value: Any) -> bool:
    return (type(value) in (int, float, bool, str, RealNaN, ComplexValue) or
            type(value) is tuple and all(_defined(item) for item in value))


class PlanExecution:
    """A single-use transfer cursor shared by future input engines.

    Request one destination, then assign an already converted value or retain
    its initial state. Completion never evaluates an unentered dependency.
    """

    def __init__(self, plan: ReadPlan, profile: ProcessorProfile) -> None:
        if not isinstance(plan, ReadPlan):
            raise TypeError("plan must be a ReadPlan")
        self._specs = _compile(plan, profile)
        self._observed: dict[DestinationPath, DestinationResult] = {}
        self._extents: dict[DestinationPath, int] = {}
        self._pending: PendingDestination | None = None
        self._aborted = False
        self._finished = False
        self._exhausted = False
        self._advancing = False
        self._iterator = self._walk(self._specs, (), {}, INHERIT)

    @property
    def progress(self) -> PlanProgress:
        return PlanProgress(tuple(self._observed.values()), self._pending.path if self._pending else None,
                            tuple(self._extents.items()), self._aborted)

    def _active(self) -> None:
        if self._finished or self._aborted:
            raise ReaderStateError("plan execution is already finished or aborted")
        if self._advancing:
            raise ReaderStateError("a dependency cannot re-enter its plan execution")

    def next_destination(self) -> PendingDestination | None:
        self._active()
        if self._pending is not None:
            raise ReaderStateError("assign or retain the pending destination first")
        if self._exhausted:
            return None
        self._advancing = True
        try:
            self._pending = next(self._iterator)
        except StopIteration:
            self._exhausted = True
        except Exception as error:
            self._aborted = True
            raise ReadPlanError(f"read-plan expansion failed: {error}", progress=self.progress) from error
        finally:
            self._advancing = False
        return self._pending

    def assign(self, value: int | float | bool | str | RealNaN | ComplexValue, *,
               real: RealInfo | None = None, complex: ComplexInfo | None = None) -> None:
        self._active()
        if self._pending is None:
            raise ReaderStateError("there is no pending destination")
        if is_marker(value):
            raise ValueError("assign needs a defined value; use retain for a null")
        pending = self._pending
        result = DestinationResult(pending.path, pending.type, value, AssignmentState.ASSIGNED, real, complex)
        self._observed[pending.path] = result
        self._pending = None

    def retain(self) -> None:
        self._active()
        if self._pending is None:
            raise ReaderStateError("there is no pending destination")
        pending = self._pending
        self._observed[pending.path] = DestinationResult(pending.path, pending.type, pending.initial)
        self._pending = None

    def _walk(self, specs: tuple, prefix: DestinationPath, outer: Mapping, initial: Any):
        # Local names shadow outer names, including before they are defined.
        context = {key: value for key, value in outer.items() if key not in {s.name for s in specs}}
        for index, spec in enumerate(specs):
            path = prefix + (spec.name,)
            prior = _child_initial(initial, index, spec.initial)
            if isinstance(spec, _Field):
                yield PendingDestination(path, spec.type, spec.type.validate_initial(prior))
                value = self._observed[path].value
            else:
                try:
                    count = spec.count if type(spec.count) is int else spec.count(ReadContext(context))
                except Exception as error:
                    raise ReadPlanError(f"count for {path!r} failed: {error}") from error
                if type(count) is not int or count < 0:
                    raise ReadPlanError(f"count for {path!r} must be a nonnegative integer, excluding bool")
                if type(prior) is tuple and len(prior) < count:
                    raise ReadPlanError(f"count for {path!r} exceeds its initial capacity")
                self._extents[path] = count
                values = []
                for iteration in range(count):
                    item_path = path + (iteration,)
                    item_initial = _child_initial(prior, iteration, INHERIT)
                    if isinstance(spec.body, ResolvedType):
                        if item_initial is INHERIT:
                            item_initial = UNCHANGED
                        yield PendingDestination(item_path, spec.body, spec.body.validate_initial(item_initial))
                        values.append(self._observed[item_path].value)
                    else:
                        yield from self._walk(spec.body, item_path, context, item_initial)
                        values.append(tuple(item.value for item in self._project(spec.body, item_path, item_initial, False)))
                value = tuple(values)
            if _defined(value):
                context[spec.name] = value

    def _project(self, specs: tuple, prefix: DestinationPath, initial: Any, invalid: bool) -> tuple:
        items = []
        for index, spec in enumerate(specs):
            path = prefix + (spec.name,)
            prior = _child_initial(initial, index, spec.initial)
            if isinstance(spec, _Field):
                items.append(self._scalar(path, spec.type, prior, invalid))
                continue
            count = self._extents.get(path, spec.count if type(spec.count) is int else None)
            if count is None:
                marker = UNDEFINED if invalid or prior is UNDEFINED else UNCHANGED
                items.append(GroupResult(path, marker=marker))
                continue
            children = []
            for iteration in range(count):
                item_path = path + (iteration,)
                item_initial = _child_initial(prior, iteration, INHERIT)
                if isinstance(spec.body, ResolvedType):
                    if item_initial is INHERIT:
                        item_initial = UNCHANGED
                    children.append(self._scalar(item_path, spec.body, item_initial, invalid))
                else:
                    children.append(GroupResult(item_path, self._project(spec.body, item_path, item_initial, invalid)))
            items.append(GroupResult(path, tuple(children)))
        return tuple(items)

    def _scalar(self, path: DestinationPath, resolved: ResolvedType, prior: Any, invalid: bool) -> DestinationResult:
        if invalid:
            return DestinationResult(path, resolved, UNDEFINED, AssignmentState.INDETERMINATE)
        return self._observed.get(path) or DestinationResult(path, resolved, prior)

    def finish(self, condition: IOCondition = IOCondition.OK, *, position: FilePosition | None = None,
               diagnostic: Diagnostic | None = None, terminated: bool = False) -> ReadResult:
        self._active()
        if not isinstance(condition, IOCondition):
            raise TypeError("condition must be IOCondition")
        if type(terminated) is not bool:
            raise TypeError("terminated must be bool")
        if position is not None and not isinstance(position, FilePosition):
            raise TypeError("position must be a FilePosition")
        if condition is IOCondition.EOR:
            raise UnsupportedFeatureError("nonadvancing EOR completion is deferred")
        if condition is IOCondition.OK and not terminated and not self._exhausted:
            raise ReaderStateError("successful completion requires exhaustion or explicit termination")
        invalid = condition in (IOCondition.EOF, IOCondition.ERROR)
        if condition is IOCondition.ERROR:
            position = FilePosition.indeterminate()
        elif position is None:
            position = FilePosition()
        result = ReadResult(condition, self._project(self._specs, (), INHERIT, invalid), position, diagnostic)
        self._finished = True
        self._iterator.close()
        return result
