"""One preflight, completion and condition path for input engines."""

from dataclasses import replace

from .conversion import TextConverter
from .plans import Field, ReadPlan
from .results import Diagnostic, IOCondition
from .state import ReaderLifecycle


class _Stop(Exception):
    def __init__(self, condition, diagnostic):
        self.condition, self.diagnostic = condition, diagnostic


class _Statement:
    def __init__(self, source, plan, *, converter=TextConverter):
        self.source = source
        self.execution = plan.start(source.profile)
        self.pending = None
        self.current = None
        self.component = None
        self.types = {}

        def prepare(body):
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

    def next_destination(self):
        if self.pending is None:
            self.pending = self.execution.next_destination()
        self.current = self.pending
        return self.pending

    def retain(self):
        self.execution.retain()
        self.pending = None

    def convert(self, converter, data, position, *, assign=True):
        converted = converter.convert(data, path=self.pending.path)
        if converted.condition is not IOCondition.OK:
            raise _Stop(
                converted.condition,
                replace(
                    converted.diagnostic, position=position, source=self.source.identity
                ),
            )
        if assign:
            self.execution.assign(
                converted.value, real=converted.real, complex=converted.complex
            )
            self.pending = None
        return converted

    def record(self):
        event = self.source.next_record()
        if event.condition is not IOCondition.OK:
            diagnostic = (
                replace(event.diagnostic, position=event.position)
                if event.diagnostic
                else None
            )
            raise _Stop(event.condition, diagnostic)

    def fail(self, message, *, position=None, excerpt=None, category="format"):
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

    def run(self, transfer):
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
