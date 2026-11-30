"""One preflight, completion and condition path for input engines."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from typing import Generic, Literal, NoReturn, Protocol, TypeVar, cast

from .conversion import ConversionResult, TextConverter
from .plans import Field, PendingDestination, ReadPlan
from .profiles import ProcessorProfile
from .results import DestinationPath, Diagnostic, IOCondition, ReadResult
from .sources import FormattedSource
from .state import FilePosition, ReaderLifecycle
from .types import DestinationType, ResolvedType
from .typing import _DefinedValue
from .unformatted import UnformattedSource


class _Stop(Exception):
    def __init__(self, condition: IOCondition, diagnostic: Diagnostic | None) -> None:
        self.condition, self.diagnostic = condition, diagnostic


_SourceT = TypeVar("_SourceT", FormattedSource, UnformattedSource)
_DataT = TypeVar("_DataT")
_DataT_contra = TypeVar("_DataT_contra", contravariant=True)


class _PreparedConverter(Protocol):
    @property
    def type(self) -> ResolvedType: ...


class _ConverterFactory(Protocol):
    def __call__(
        self, destination: DestinationType, *, profile: ProcessorProfile
    ) -> _PreparedConverter: ...


class _Converter(Protocol[_DataT_contra]):
    """Convert a positional payload without prescribing its parameter name."""

    def convert(
        self, data: _DataT_contra, /, *, path: DestinationPath | None = None
    ) -> ConversionResult: ...


class _Statement(Generic[_SourceT]):
    def __init__(
        self,
        source: _SourceT,
        plan: ReadPlan,
        *,
        converter: _ConverterFactory = TextConverter,
    ) -> None:
        self.source: _SourceT = source
        self.execution = plan.start(source.profile)
        self.pending: PendingDestination | None = None
        self.current: PendingDestination | None = None
        self.component: Literal["real", "imag"] | None = None
        self.types: dict[DestinationType, ResolvedType] = {}

        def prepare(body: ReadPlan) -> None:
            for item in body.items:
                descriptor = item.type if isinstance(item, Field) else item.body
                if isinstance(descriptor, ReadPlan):
                    prepare(descriptor)
                elif descriptor not in self.types:
                    # Validate every conversion kind, even unentered groups.
                    self.types[descriptor] = converter(
                        descriptor, profile=source.profile
                    ).type

        prepare(plan)

    def next_destination(self) -> PendingDestination | None:
        if self.pending is None:
            self.pending = self.execution.next_destination()
        self.current = self.pending
        return self.pending

    def retain(self) -> None:
        self.execution.retain()
        self.pending = None

    def convert(
        self,
        converter: _Converter[_DataT],
        data: _DataT,
        position: FilePosition,
        *,
        assign: bool = True,
    ) -> ConversionResult:
        converted = converter.convert(
            data, path=cast(PendingDestination, self.pending).path
        )
        if converted.condition is not IOCondition.OK:
            raise _Stop(
                converted.condition,
                replace(
                    cast(Diagnostic, converted.diagnostic),
                    position=position,
                    source=self.source.identity,
                ),
            )
        if assign:
            self.execution.assign(
                cast(_DefinedValue, converted.value),
                real=converted.real,
                complex=converted.complex,
            )
            self.pending = None
        return converted

    def record(self) -> None:
        event = self.source.next_record()
        if event.condition is not IOCondition.OK:
            diagnostic = (
                replace(event.diagnostic, position=event.position)
                if event.diagnostic
                else None
            )
            raise _Stop(event.condition, diagnostic)

    def fail(
        self,
        message: str,
        *,
        position: FilePosition | None = None,
        excerpt: str | None = None,
        category: str = "format",
    ) -> NoReturn:
        raise _Stop(
            IOCondition.ERROR,
            Diagnostic(
                message,
                position=position or self.source.position,
                source=self.source.identity,
                excerpt=excerpt,
                category=category,
            ),
        )

    def run(self, transfer: Callable[[], bool]) -> ReadResult:
        self.source.begin()
        try:
            terminated = transfer()
            position = self.source.complete()
            return self.execution.finish(position=position, terminated=terminated)
        except _Stop as stop:
            diagnostic = stop.diagnostic
            if self.current is not None and diagnostic is not None:
                diagnostic = replace(
                    diagnostic,
                    path=self.current.path,
                    expected=self.current.type,
                    component=diagnostic.component or self.component,
                )
            position = self.source.complete(stop.condition)
            return self.execution.finish(
                stop.condition, position=position, diagnostic=diagnostic
            )
        except BaseException:
            if self.source.state.lifecycle is ReaderLifecycle.EXECUTING:
                self.source.abort()
            raise
