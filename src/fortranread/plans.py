"""Validated input lists and a source-independent, lazy transfer protocol.

PlanExecution accepts values already converted to their target representations.
It neither parses input nor creates a reader or a statement boundary.
"""

from __future__ import annotations

from collections.abc import Callable, Generator, Iterator, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Literal

from ._complex import ComplexInfo, ComplexValue
from ._real import RealInfo, RealNaN
from ._sentinels import INHERIT, UNCHANGED, UNDEFINED, _Marker, is_marker
from .errors import ReaderStateError, ReadPlanError, UnsupportedFeatureError
from .profiles import ProcessorProfile
from .results import (
    AssignmentState,
    DestinationPath,
    DestinationResult,
    Diagnostic,
    GroupResult,
    IOCondition,
    ReadResult,
)
from .state import FilePosition
from .types import DestinationType, ResolvedType, require_descriptor
from .typing import InitialValue, ReadValue, ScalarValue, StateMarker


def _name(name: str) -> None:
    if not isinstance(name, str) or not name.isidentifier():
        raise ValueError("plan names must be nonempty Python identifiers")


def _initial(value: Any, active: set[int] | None = None) -> Any:
    """Freeze nested initial capacities and reject mutable/arbitrary values."""
    if (
        is_marker(value)
        or value is INHERIT
        or type(value) in (int, float, bool, str, RealNaN, ComplexValue)
    ):
        return value
    if isinstance(value, (list, tuple)):
        active = set() if active is None else active
        if id(value) in active:
            raise ValueError("initial values cannot contain cycles")
        active.add(id(value))
        result = tuple(_initial(item, active) for item in value)
        active.remove(id(value))
        return result
    raise TypeError(
        "initial values must be scalar carriers, state markers or sequences"
    )


@dataclass(frozen=True)
class Field:
    """Describe one named scalar destination in a READ input list.

    Parameters
    ----------
    name : str
        Python identifier unique within the enclosing plan. Earlier defined fields
        can be referenced by this name in dependent-count callbacks.
    type : DestinationType
        Library destination descriptor, not a Python scalar class.
    initial : ScalarValue, optional
        Existing target value or state marker; defaults to UNCHANGED. Exact target
        validation occurs when the plan is resolved against a profile.

    Notes
    -----
    Fields are immutable. Invalid names raise ValueError; invalid descriptors or
    initial carriers raise TypeError. A field does not read input by itself.
    """

    name: str
    type: DestinationType
    initial: ScalarValue = UNCHANGED

    def __post_init__(self) -> None:
        """Validate the name, descriptor and supported initial-value carrier."""
        _name(self.name)
        require_descriptor(self.type)
        if type(self.initial) not in (
            int,
            float,
            bool,
            str,
            RealNaN,
            ComplexValue,
        ) and not is_marker(self.initial):
            raise TypeError(
                "field initial value must be a scalar carrier or state marker"
            )


@dataclass(frozen=True)
class Repeat:
    """Repeat one descriptor or nested input plan within a single READ.

    Parameters
    ----------
    name : str
        Identifier for the repeat group, unique within the enclosing plan.
    body : DestinationType or ReadPlan
        Scalar declaration or nested input list repeated in transfer order.
    count : int or callable
        Nonnegative integer, excluding bool, or a callback taking a ReadContext
        and returning such an integer. Callbacks run only when expansion reaches
        the group and can use defined earlier values in scope.
    initial : sequence or state marker, optional
        Per-iteration initial capacity, UNCHANGED or UNDEFINED. Omission inherits
        the enclosing capacity. Lists are snapshotted to tuples; extra capacity
        can accommodate a dependent count, but insufficient capacity is invalid.

    Raises
    ------
    TypeError, ValueError
        Name, body, count or initial capacity is invalid. Dependency failures at
        execution time are reported as ReadPlanError.

    Notes
    -----
    A repeat is an input-list group, not another statement. A zero count still
    validates static declarations but does not execute the body or its dependencies.
    """

    name: str
    body: DestinationType | ReadPlan
    count: int | Callable[[ReadContext], int]
    initial: (
        list[InitialValue]
        | tuple[InitialValue, ...]
        | StateMarker
        | Literal[_Marker.INHERIT]
    ) = INHERIT

    def __post_init__(self) -> None:
        """Validate repetition and snapshot its nested initial capacity."""
        _name(self.name)
        if not isinstance(self.body, ReadPlan):
            require_descriptor(self.body)
        if type(self.count) is not int and not callable(self.count):
            raise TypeError("repeat count must be an integer or callable")
        if isinstance(self.count, int) and self.count < 0:
            raise ValueError("repeat count cannot be negative")
        object.__setattr__(self, "initial", _initial(self.initial))
        if (
            self.initial is not INHERIT
            and not is_marker(self.initial)
            and type(self.initial) is not tuple
        ):
            raise TypeError("repeat initial state must be a sequence or state marker")
        if (
            isinstance(self.count, int)
            and isinstance(self.initial, tuple)
            and len(self.initial) < self.count
        ):
            raise ValueError("repeat initial capacity is shorter than the fixed count")


@dataclass(frozen=True, init=False)
class ReadPlan:
    """An immutable ordered input list for one Fortran-style READ.

    Parameters
    ----------
    *items : Field or Repeat
        Destinations and groups in transfer order. Names must be unique within
        this plan; an empty plan is valid.

    Attributes
    ----------
    items : tuple
        Immutable Field/Repeat sequence.

    Notes
    -----
    Pass a plan to FortranReader.execute for input. start creates a lower-level
    PlanExecution that accepts already converted values, without reading a source.
    Invalid item types raise TypeError and duplicate names raise ValueError.
    """

    items: tuple[Field | Repeat, ...]

    def __init__(self, *items: Field | Repeat) -> None:
        """Snapshot Field and Repeat items in transfer order.

        Parameters
        ----------
        *items : Field or Repeat
            Input-list entries, with distinct names at this nesting level.

        Raises
        ------
        TypeError
            An item is not an exact library Field or Repeat instance.
        ValueError
            Two entries have the same name.
        """
        if any(type(item) not in (Field, Repeat) for item in items):
            raise TypeError("a read plan contains Field and Repeat instances")
        if len({item.name for item in items}) != len(items):
            raise ValueError("names must be unique within a plan")
        object.__setattr__(self, "items", items)

    @classmethod
    def from_types(
        cls, *types: DestinationType, initial: Sequence[ScalarValue] | None = None
    ) -> ReadPlan:
        """Build a flat named plan from destination descriptors.

        Parameters
        ----------
        *types : DestinationType
            Library descriptors in transfer order, including an empty sequence.
        initial : sequence of ScalarValue, optional
            One existing value or state marker per descriptor. Omission uses UNCHANGED.

        Returns
        -------
        ReadPlan
            Fields named _0, _1, and so on, preserving the original order.

        Raises
        ------
        TypeError, ValueError
            A descriptor, initial sequence or destination count is invalid.

        Notes
        -----
        This normalizes declarations only. Profile-specific exact initial validation
        occurs during validate/start or execution.
        """
        for descriptor in types:
            require_descriptor(descriptor)
        if initial is None:
            values: tuple[ScalarValue, ...] = (UNCHANGED,) * len(types)
        else:
            if not isinstance(initial, Sequence) or isinstance(initial, (str, bytes)):
                raise TypeError("initial must be a sequence in destination order")
            values = tuple(initial)
            if len(values) != len(types):
                raise ValueError("initial values must match the destination count")
        return cls(
            *(
                Field(f"_{index}", descriptor, value)
                for index, (descriptor, value) in enumerate(zip(types, values))
            )
        )

    def validate(self, profile: ProcessorProfile) -> None:
        """Validate static declarations and initial capacities without reading input.

        Parameters
        ----------
        profile : ProcessorProfile
            Supplies destination kind/default and exact-value contracts.

        Returns
        -------
        None
            Successful validation changes neither the plan nor a source.

        Raises
        ------
        TypeError, ValueError, UnsupportedFeatureError
            A declaration or initial capacity is invalid or unsupported by the profile.

        Notes
        -----
        All static branches are checked, including zero-trip groups. Dependent-count
        callbacks are not evaluated; their values are validated when reached.
        """
        _compile(self, profile)

    def start(self, profile: ProcessorProfile) -> PlanExecution:
        """Create a single-use transfer cursor after static profile validation.

        Parameters
        ----------
        profile : ProcessorProfile
            Profile used to resolve every destination.

        Returns
        -------
        PlanExecution
            Cursor for an input engine to request, assign/retain and finalize
            destinations. No source is read and no dependent callback runs until
            expansion reaches it.
        """
        return PlanExecution(self, profile)


@dataclass(frozen=True)
class _Field:
    name: str
    type: ResolvedType
    initial: Any


@dataclass(frozen=True)
class _Repeat:
    name: str
    body: ResolvedType | tuple[_Field | _Repeat, ...]
    count: int | Callable[[ReadContext], int]
    initial: Any


def _compile(plan: ReadPlan, profile: ProcessorProfile) -> tuple[_Field | _Repeat, ...]:
    if not isinstance(profile, ProcessorProfile):
        raise TypeError("profile must be a ProcessorProfile")
    result: list[_Field | _Repeat] = []
    for item in plan.items:
        if isinstance(item, Field):
            resolved = item.type.resolve(profile)
            result.append(
                _Field(item.name, resolved, resolved.validate_initial(item.initial))
            )
        else:
            body = (
                _compile(item.body, profile)
                if isinstance(item.body, ReadPlan)
                else item.body.resolve(profile)
            )
            compiled = _Repeat(item.name, body, item.count, item.initial)
            _validate_repeat_initial(compiled, item.initial)
            result.append(compiled)
    return tuple(result)


def _validate_repeat_initial(spec: _Repeat, initial: Any) -> None:
    if initial is INHERIT or is_marker(initial):
        return
    if type(initial) is not tuple:
        raise TypeError("repeat initial state must be a sequence or marker")
    if isinstance(spec.count, int) and len(initial) < spec.count:
        raise ValueError("repeat initial capacity is shorter than the fixed count")
    # Validate even unused capacity before transfer; callbacks remain unevaluated.
    for value in initial:
        _validate_body_initial(spec.body, value)


def _validate_body_initial(
    body: ResolvedType | tuple[_Field | _Repeat, ...], initial: Any
) -> None:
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
    """Read-only defined earlier values supplied to a dependent-count callback.

    Index by a Field or Repeat name in scope. A scalar field yields its carrier;
    an established group can yield nested tuples. Local names shadow outer names.
    Unavailable, undefined or not-yet-read values are absent.

    Notes
    -----
    The library constructs these immutable snapshots while expanding a plan.
    Callers annotate callback parameters as ReadContext and use mapping operations;
    direct construction is outside the supported API. Looking up an absent name
    raises ReadPlanError rather than providing a default or inventing an extent.
    """

    _values: Mapping[str, ReadValue]

    def __post_init__(self) -> None:
        """Snapshot named defined values for dependency lookup."""
        object.__setattr__(self, "_values", MappingProxyType(dict(self._values)))
        for name in self._values:
            _name(name)
        if any(not _defined(value) for value in self._values.values()):
            raise ValueError("a dependency context contains defined values only")

    def __getitem__(self, name: str) -> ReadValue:
        """Return a defined earlier value by name.

        Raises
        ------
        ReadPlanError
            The dependency is unavailable, undefined or not earlier in transfer order.
        """
        try:
            return self._values[name]
        except KeyError as error:
            raise ReadPlanError(
                f"dependency {name!r} is unavailable, undefined or not earlier"
            ) from error

    def __iter__(self) -> Iterator[str]:
        """Iterate the names of available defined earlier values in snapshot order."""
        return iter(self._values)

    def __len__(self) -> int:
        """Return the number of available named values in this snapshot."""
        return len(self._values)

    def __contains__(self, name: object) -> bool:
        """Return whether a named dependency is available."""
        return name in self._values


@dataclass(frozen=True)
class PendingDestination:
    """The next scalar transfer requested by a PlanExecution.

    Parameters
    ----------
    path : DestinationPath
        Nonempty tuple of field/group names and zero-based repeat indices.
    type : ResolvedType
        Destination already resolved against the execution profile.
    initial : ScalarValue
        Prior exact stored value or state marker, retained for null input.

    Notes
    -----
    The object is immutable and normally returned by next_destination. Satisfy it
    with assign or retain before requesting another destination.
    """

    path: DestinationPath
    type: ResolvedType
    initial: ScalarValue


@dataclass(frozen=True)
class PlanProgress:
    """Immutable observations captured before completion or a Python dependency abort.

    Parameters
    ----------
    destinations : tuple of DestinationResult
        Transfers observed so far, in their established order.
    pending : DestinationPath or None
        Current destination awaiting assign/retain, if any.
    extents : tuple of (DestinationPath, int)
        Repeat extents established so far, preserving expansion order.
    aborted : bool
        Whether expansion has aborted.

    Notes
    -----
    Progress is diagnostic evidence, not a valid post-error result. Do not treat
    earlier observed assignments as defined destinations after EOF or ERROR.
    """

    destinations: tuple[DestinationResult, ...]
    pending: DestinationPath | None
    extents: tuple[tuple[DestinationPath, int], ...]
    aborted: bool


def _defined(value: Any) -> bool:
    return (
        isinstance(value, (int, float, bool, str, RealNaN, ComplexValue))
        or isinstance(value, tuple)
        and all(_defined(item) for item in value)
    )


class PlanExecution:
    """Transfer already converted values through one lazy READ input list.

    Parameters
    ----------
    plan : ReadPlan
        Immutable input list to resolve and traverse once.
    profile : ProcessorProfile
        Profile for static declarations and exact initial-value checks.

    Notes
    -----
    This is an engine-composition service, not a parser or file connection. Request
    one destination with next_destination, then assign a defined target value or
    retain its initial state before advancing. finish publishes the result once.
    Callbacks cannot re-enter the cursor; dependency failures abort it and carry
    diagnostic progress in ReadPlanError.
    """

    def __init__(self, plan: ReadPlan, profile: ProcessorProfile) -> None:
        """Create a fresh single-use cursor and validate its static plan.

        Parameters
        ----------
        plan : ReadPlan
            Immutable input list to resolve and traverse once.
        profile : ProcessorProfile
            Profile for static declarations and exact initial-value checks.
        """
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
        """Observed transfers, pending path, repeat extents and abort state."""
        return PlanProgress(
            tuple(self._observed.values()),
            self._pending.path if self._pending else None,
            tuple(self._extents.items()),
            self._aborted,
        )

    def _active(self) -> None:
        if self._finished or self._aborted:
            raise ReaderStateError("plan execution is already finished or aborted")
        if self._advancing:
            raise ReaderStateError("a dependency cannot re-enter its plan execution")

    def next_destination(self) -> PendingDestination | None:
        """Expand lazily to the next scalar destination.

        Returns
        -------
        PendingDestination or None
            Next transfer request, or None when the effective input list is exhausted.

        Raises
        ------
        ReaderStateError
            A prior destination is still pending, execution has ended/aborted, or a
            callback attempts recursive access.
        ReadPlanError
            A dependent count or expansion fails. The cursor aborts and the exception
            carries diagnostic progress; unentered dependencies are not evaluated.
        """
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
            raise ReadPlanError(
                f"read-plan expansion failed: {error}", progress=self.progress
            ) from error
        finally:
            self._advancing = False
        return self._pending

    def assign(
        self,
        value: int | float | bool | str | RealNaN | ComplexValue,
        *,
        real: RealInfo | None = None,
        complex: ComplexInfo | None = None,
    ) -> None:
        """Assign an already converted defined value to the pending destination.

        Parameters
        ----------
        value : scalar carrier
            Exact stored value for the pending type. State markers are not assignments;
            use retain for null input.
        real : RealInfo, optional
            Matching representation metadata for an assigned scalar real.
        complex : ComplexInfo, optional
            Matching paired metadata for an assigned complex value.

        Raises
        ------
        ReaderStateError
            No destination is pending or execution is not active.
        TypeError, ValueError
            Carrier, exact target fit or metadata is invalid.

        Notes
        -----
        This validates a value; it does not parse, pad, truncate or round input. A
        complex assignment is atomic and requires both components.
        """
        self._active()
        if self._pending is None:
            raise ReaderStateError("there is no pending destination")
        if is_marker(value):
            raise ValueError("assign needs a defined value; use retain for a null")
        pending = self._pending
        result = DestinationResult(
            pending.path, pending.type, value, AssignmentState.ASSIGNED, real, complex
        )
        self._observed[pending.path] = result
        self._pending = None

    def retain(self) -> None:
        """Retain the pending destination's initial state, as for null input.

        Raises ReaderStateError if no destination is pending or execution is not active.
        The retained value can be a defined prior carrier, UNCHANGED or UNDEFINED;
        retaining an undefined value does not make it available to dependencies.
        """
        self._active()
        if self._pending is None:
            raise ReaderStateError("there is no pending destination")
        pending = self._pending
        self._observed[pending.path] = DestinationResult(
            pending.path, pending.type, pending.initial
        )
        self._pending = None

    def _walk(
        self,
        specs: tuple[_Field | _Repeat, ...],
        prefix: DestinationPath,
        outer: Mapping[str, ReadValue],
        initial: Any,
    ) -> Generator[PendingDestination, None, None]:
        # Local names shadow outer names, including before they are defined.
        context: dict[str, ReadValue] = {
            key: value
            for key, value in outer.items()
            if key not in {s.name for s in specs}
        }
        value: ReadValue
        for index, spec in enumerate(specs):
            path = prefix + (spec.name,)
            prior = _child_initial(initial, index, spec.initial)
            if isinstance(spec, _Field):
                yield PendingDestination(
                    path, spec.type, spec.type.validate_initial(prior)
                )
                value = self._observed[path].value
            else:
                if isinstance(spec.count, int):
                    count = spec.count
                else:
                    try:
                        count = spec.count(ReadContext(context))
                    except Exception as error:
                        raise ReadPlanError(
                            f"count for {path!r} failed: {error}"
                        ) from error
                    if type(count) is not int or count < 0:
                        raise ReadPlanError(
                            f"count for {path!r} must be a nonnegative integer, "
                            "excluding bool"
                        )
                if isinstance(prior, tuple) and len(prior) < count:
                    raise ReadPlanError(
                        f"count for {path!r} exceeds its initial capacity"
                    )
                self._extents[path] = count
                values: list[ReadValue] = []
                for iteration in range(count):
                    item_path = path + (iteration,)
                    item_initial = _child_initial(prior, iteration, INHERIT)
                    if isinstance(spec.body, ResolvedType):
                        if item_initial is INHERIT:
                            item_initial = UNCHANGED
                        yield PendingDestination(
                            item_path,
                            spec.body,
                            spec.body.validate_initial(item_initial),
                        )
                        values.append(self._observed[item_path].value)
                    else:
                        yield from self._walk(
                            spec.body, item_path, context, item_initial
                        )
                        group_values: tuple[ReadValue, ...] = tuple(
                            item.value
                            for item in self._project(
                                spec.body, item_path, item_initial, False
                            )
                        )
                        values.append(group_values)
                value = tuple(values)
            if _defined(value):
                context[spec.name] = value

    def _project(
        self,
        specs: tuple[_Field | _Repeat, ...],
        prefix: DestinationPath,
        initial: Any,
        invalid: bool,
    ) -> tuple[DestinationResult | GroupResult, ...]:
        items: list[DestinationResult | GroupResult] = []
        for index, spec in enumerate(specs):
            path = prefix + (spec.name,)
            prior = _child_initial(initial, index, spec.initial)
            if isinstance(spec, _Field):
                items.append(self._scalar(path, spec.type, prior, invalid))
                continue
            count = self._extents.get(
                path, spec.count if isinstance(spec.count, int) else None
            )
            if count is None:
                marker = UNDEFINED if invalid or prior is UNDEFINED else UNCHANGED
                items.append(GroupResult(path, marker=marker))
                continue
            children: list[DestinationResult | GroupResult] = []
            for iteration in range(count):
                item_path = path + (iteration,)
                item_initial = _child_initial(prior, iteration, INHERIT)
                if isinstance(spec.body, ResolvedType):
                    if item_initial is INHERIT:
                        item_initial = UNCHANGED
                    children.append(
                        self._scalar(item_path, spec.body, item_initial, invalid)
                    )
                else:
                    children.append(
                        GroupResult(
                            item_path,
                            self._project(spec.body, item_path, item_initial, invalid),
                        )
                    )
            items.append(GroupResult(path, tuple(children)))
        return tuple(items)

    def _scalar(
        self, path: DestinationPath, resolved: ResolvedType, prior: Any, invalid: bool
    ) -> DestinationResult:
        if invalid:
            return DestinationResult(
                path, resolved, UNDEFINED, AssignmentState.INDETERMINATE
            )
        return self._observed.get(path) or DestinationResult(path, resolved, prior)

    def finish(
        self,
        condition: IOCondition = IOCondition.OK,
        *,
        position: FilePosition | None = None,
        diagnostic: Diagnostic | None = None,
        terminated: bool = False,
    ) -> ReadResult:
        """Finalize this input list and publish its immutable result once.

        Parameters
        ----------
        condition : IOCondition, optional
            Statement condition, default OK. EOR finalization is unsupported.
        position : FilePosition, optional
            Resulting source position. Omission leaves it unavailable; ERROR always
            replaces it with an indeterminate position.
        diagnostic : Diagnostic, optional
            Statement detection details to attach to the result.
        terminated : bool, optional
            True permits successful early termination, such as a slash, retaining
            unconsumed initial state without evaluating unentered dependencies.

        Returns
        -------
        ReadResult
            Shaped result. EOF/ERROR invalidate every effective destination and
            unexpanded group, including assignments observed before the failure.

        Raises
        ------
        ReaderStateError
            Execution has ended/aborted or successful completion is requested before
            exhaustion without explicit termination.
        UnsupportedFeatureError
            EOR finalization is requested.
        TypeError, ValueError
            Condition, position, diagnostic or termination arguments are invalid.
        """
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
            raise ReaderStateError(
                "successful completion requires exhaustion or explicit termination"
            )
        invalid = condition in (IOCondition.EOF, IOCondition.ERROR)
        if condition is IOCondition.ERROR:
            position = FilePosition.indeterminate()
        elif position is None:
            position = FilePosition()
        result = ReadResult(
            condition,
            self._project(self._specs, (), INHERIT, invalid),
            position,
            diagnostic,
        )
        self._finished = True
        self._iterator.close()
        return result
