"""Destination-aware advancing list input on the shared source/plan protocol."""

from __future__ import annotations

from dataclasses import dataclass, replace

from .conversion import ConversionContext, TextConverter
from .plans import Field, ReadPlan
from .results import Diagnostic, IOCondition
from .state import ReaderLifecycle
from .state import FilePosition


class _Stop(Exception):
    def __init__(self, condition, diagnostic):
        self.condition, self.diagnostic = condition, diagnostic


@dataclass(frozen=True)
class _Value:
    text: str | None
    position: FilePosition


class _Scanner:
    def __init__(self, source, decimal):
        self.source = source
        self.separator = ";" if decimal == "COMMA" else ","
        self.after_value = False
        self.terminated = False
        self.repeat_left = 0
        self.repeated = None
        self.repeat_type = None
        self.internal_ff = False
        self.policy = source.profile.list_directed_policy
        self.needs_finish = False

    def peek(self):
        record = self.source.current_record
        if record is None:
            return None
        offset = self.source.position.column - 1
        return record.text[offset:offset + 1] or None

    def take(self):
        return self.source.take(1)

    def record(self):
        event = self.source.next_record()
        if event.condition is not IOCondition.OK:
            diagnostic = replace(event.diagnostic, position=event.position) if event.diagnostic else None
            raise _Stop(event.condition, diagnostic)

    def fail(self, message, position=None, excerpt=None):
        raise _Stop(IOCondition.ERROR, Diagnostic(
            message, position=position or self.source.position,
            source=self.source.identity, excerpt=excerpt, category="list-directed"))

    def space(self, cross_records):
        while True:
            char = self.peek()
            if char is None:
                if not cross_records:
                    return
                self.record()
            elif char in " \t\r\n":
                self.take()
            else:
                return

    def finish_value(self):
        """Inspect only the current record, never the unused next record."""
        self.after_value = True
        self.space(False)
        char = self.peek()
        if char == self.separator:
            self.take()
            self.after_value = False
        elif char == "/":
            self.slash()

    def unterminated_external_end(self):
        record = self.source.current_record
        return (not self.source.capabilities.internal and record is not None and not record.terminator
                and self.peek() is None)

    def slash(self):
        self.take()
        if self.unterminated_external_end():
            self.record()  # The measured scanner requests one unit beyond slash.
        self.terminated = True

    def next(self, destination):
        if self.repeat_left:
            if self.repeated.text is not None and self.repeat_type != (destination.family, destination.kind):
                self.fail("a repeated value requires the same destination type and kind",
                          self.repeated.position, self.repeated.text)
            self.repeat_left -= 1
            value = self.repeated
            if not self.repeat_left:
                self.needs_finish = True
            return value
        self.space(True)
        # A separator following the previous value may occur on a later record.
        if self.after_value and self.peek() == self.separator:
            self.take()
            self.after_value = False
            self.space(True)
        self.after_value = False
        position = self.source.position
        char = self.peek()
        if char == "/":
            self.slash()
            return None
        if char == self.separator:
            self.take()
            return _Value(None, position)

        # An unsigned decimal prefix immediately followed by * is a repeat.
        prefix = []
        while self.peek() is not None and self.peek() in "0123456789":
            prefix.append(self.take())
        count = 1
        if prefix and self.peek() == "*":
            self.take()
            digits = "".join(prefix).lstrip("0") or "0"
            maximum = str(self.policy["max_repeat"])
            if len(digits) > len(maximum) or (len(digits) == len(maximum) and digits > maximum) or digits == "0":
                self.fail(f"repeat count must be in 1..{maximum}", position, "".join(prefix[:256]))
            count = int(digits)
            prefix = []
            char = self.peek()
            if char is None or char in " \t\r\n" or char == self.separator or char == "/":
                if self.unterminated_external_end():
                    self.record()
                if char == "/" and not self.source.capabilities.internal:
                    record = self.source.current_record
                    if not record.terminator and self.source.position.column == len(record.text):
                        self.record()
                value = _Value(None, position)
            else:
                value = _Value(self.literal(destination, prefix), position)
        else:
            value = _Value(self.literal(destination, prefix), position)
        if count > 1:
            self.repeat_left = count - 1
            self.repeated = value
            self.repeat_type = (destination.family, destination.kind)
        else:
            self.needs_finish = True
        return value

    def accepted(self):
        # Conversion errors take precedence over separator/EOF lookahead.
        if self.needs_finish:
            self.needs_finish = False
            self.finish_value()

    def literal(self, destination, prefix):
        char = self.peek()
        if not prefix and destination.family == "character" and char in ("'", '"'):
            quote = self.take()
            content = []
            while True:
                char = self.peek()
                if char is None:
                    if self.internal_ff and self.source.current_record.index == self.source.record_count:
                        return "".join(content)
                    self.record()
                    continue
                self.take()
                # GNU's internal-file scanner uses 0xff as a quote terminator.
                if char == "\xff" and self.source.capabilities.internal:
                    self.internal_ff = True
                    return "".join(content)
                if char == quote:
                    if self.peek() == quote:
                        self.take()
                        content.append(quote)
                        continue
                    following = self.peek()
                    if following is not None and following not in " \t\r\n/" and following != self.separator:
                        self.fail("quoted character value is followed by a nonseparator",
                                  excerpt="".join(content[:256]))
                    return "".join(content)
                if char not in "\r\n":
                    content.append(char)
        content = prefix
        while True:
            char = self.peek()
            if char is None or char in " \t\r\n/" or char == self.separator:
                break
            if char == "\xff" and self.source.capabilities.internal and destination.family == "character":
                self.take()
                self.internal_ff = True
                break
            if destination.family == "character" and char == ("," if self.separator == ";" else ";"):
                self.fail("unquoted character value contains an inactive numeric separator",
                          excerpt="".join(content[:256]))
            content.append(self.take())
        return "".join(content)


def execute_list(source, plan, modes):
    """Preflight every declaration before beginning one shared statement."""
    execution = plan.start(source.profile)
    context = ConversionContext(decimal=modes.decimal, blank=modes.blank, rounding=modes.rounding)
    converters = {}

    def prepare(body):
        for item in body.items:
            descriptor = item.type if isinstance(item, Field) else item.body
            if isinstance(descriptor, ReadPlan):
                prepare(descriptor)
            elif descriptor not in converters:
                converter = TextConverter(descriptor, profile=source.profile, context=context)
                converters[descriptor] = converter
    prepare(plan)
    scanner = _Scanner(source, modes.decimal)
    pending = None
    source.begin()
    try:
        while not scanner.terminated:
            pending = execution.next_destination()
            if pending is None:
                # Even an empty input list skips one record.
                if source.current_record is None:
                    scanner.record()
                break
            token = scanner.next(pending.type)
            if token is None:
                break
            if token.text is None:
                execution.retain()
            else:
                converted = converters[pending.type.declaration].convert(token.text, path=pending.path)
                if converted.condition is not IOCondition.OK:
                    raise _Stop(converted.condition, replace(converted.diagnostic,
                        position=token.position, source=source.identity))
                execution.assign(converted.value, real=converted.real)
            scanner.accepted()
        position = source.complete()
        return execution.finish(position=position, terminated=scanner.terminated)
    except _Stop as stop:
        diagnostic = stop.diagnostic
        if pending is not None and diagnostic is not None:
            diagnostic = replace(diagnostic, path=pending.path, expected=pending.type)
        position = source.complete(stop.condition)
        return execution.finish(stop.condition, position=position, diagnostic=diagnostic)
    except BaseException:
        if source.state.lifecycle is ReaderLifecycle.EXECUTING:
            source.abort()
        raise
