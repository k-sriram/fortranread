"""Destination-aware advancing list input on the shared source/plan protocol."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Literal, NoReturn, cast

from ._execution import _Statement, _Stop
from .conversion import ConversionContext, TextConverter
from .plans import ReadPlan
from .results import Diagnostic, IOCondition, ReadResult
from .sources import ConnectionModes, FormattedSource, SourceRecord
from .state import FilePosition
from .types import ResolvedType, _component_type


@dataclass(frozen=True)
class _Value:
    text: str | None
    position: FilePosition


class _Scanner:
    def __init__(self, source: FormattedSource, decimal: str, rounding: str) -> None:
        self.source = source
        self.separator = ";" if decimal == "COMMA" else ","
        self.after_value = False
        self.terminated = False
        self.repeat_left = 0
        self.repeated: _Value | None = None
        self.repeat_type: tuple[str, int] | None = None
        self.internal_ff = False
        self.policy = source.profile.list_directed_policy
        self.needs_finish = False
        self.context = ConversionContext(decimal=decimal, rounding=rounding)
        self.complex_component: Literal["real", "imag"] | None = None

    def peek(self) -> str | None:
        record = self.source.current_record
        if record is None:
            return None
        offset = cast(int, self.source.position.column) - 1
        return record.text[offset : offset + 1] or None

    def take(self) -> str:
        return self.source.take(1)

    def record(self) -> None:
        event = self.source.next_record()
        if event.condition is not IOCondition.OK:
            diagnostic = (
                replace(
                    event.diagnostic,
                    position=event.position,
                    component=self.complex_component,
                )
                if event.diagnostic
                else None
            )
            raise _Stop(event.condition, diagnostic)

    def fail(
        self,
        message: str,
        position: FilePosition | None = None,
        excerpt: str | None = None,
    ) -> NoReturn:
        raise _Stop(
            IOCondition.ERROR,
            Diagnostic(
                message,
                position=position or self.source.position,
                source=self.source.identity,
                excerpt=excerpt,
                category="list-directed",
                component=self.complex_component,
            ),
        )

    def space(self, cross_records: bool) -> None:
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

    def finish_value(self) -> None:
        """Inspect only the current record, never the unused next record."""
        self.after_value = True
        self.space(False)
        char = self.peek()
        if char == self.separator:
            self.take()
            self.after_value = False
        elif char == "/":
            self.slash()

    def unterminated_external_end(self) -> bool:
        record = self.source.current_record
        return (
            not self.source.capabilities.internal
            and record is not None
            and not record.terminator
            and self.peek() is None
        )

    def slash(self) -> None:
        self.take()
        if self.unterminated_external_end():
            self.record()  # The measured scanner requests one unit beyond slash.
        self.terminated = True

    def internal_ff_endfile(self) -> NoReturn:
        position = self.source.position
        event = self.source.internal_endfile()
        raise _Stop(
            event.condition,
            replace(
                cast(Diagnostic, event.diagnostic),
                position=position,
                component=self.complex_component,
            ),
        )

    def next(self, destination: ResolvedType) -> _Value | None:
        if self.repeat_left:
            if cast(_Value, self.repeated).text is not None and self.repeat_type != (
                destination.family,
                destination.kind,
            ):
                self.fail(
                    "a repeated value requires the same destination type and kind",
                    cast(_Value, self.repeated).position,
                    cast(_Value, self.repeated).text,
                )
            self.repeat_left -= 1
            value = cast(_Value, self.repeated)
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
        if (
            char == "\xff"
            and self.source.capabilities.internal
            and destination.family == "complex"
        ):
            self.internal_ff_endfile()
        if char == "/":
            self.slash()
            return None
        if char == self.separator:
            self.take()
            return _Value(None, position)

        # An unsigned decimal prefix immediately followed by * is a repeat.
        prefix = []
        while self.peek() is not None and cast(str, self.peek()) in "0123456789":
            prefix.append(self.take())
        count = 1
        if prefix and self.peek() == "*":
            self.take()
            digits = "".join(prefix).lstrip("0") or "0"
            maximum = str(self.policy["max_repeat"])
            if (
                len(digits) > len(maximum)
                or (len(digits) == len(maximum) and digits > maximum)
                or digits == "0"
            ):
                self.fail(
                    f"repeat count must be in 1..{maximum}",
                    position,
                    "".join(prefix[:256]),
                )
            count = int(digits)
            prefix = []
            char = self.peek()
            if (
                char is None
                or char in " \t\r\n"
                or char == self.separator
                or char == "/"
            ):
                if self.unterminated_external_end():
                    self.record()
                if char == "/" and not self.source.capabilities.internal:
                    record = self.source.current_record
                    if not cast(
                        SourceRecord, record
                    ).terminator and self.source.position.column == len(
                        cast(SourceRecord, record).text
                    ):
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

    def accepted(self) -> None:
        # Conversion errors take precedence over separator/EOF lookahead.
        if self.needs_finish:
            self.needs_finish = False
            self.finish_value()

    def literal(self, destination: ResolvedType, prefix: list[str]) -> str:
        char = self.peek()
        if not prefix and destination.family == "complex" and char == "(":
            return self.complex_literal(destination)
        if not prefix and destination.family == "character" and char in ("'", '"'):
            quote = self.take()
            content: list[str] = []
            while True:
                char = self.peek()
                if char is None:
                    if (
                        self.source.capabilities.internal
                        and cast(SourceRecord, self.source.current_record).index
                        == self.source.record_count
                    ):
                        # GNU accepts the final internal record as the end of
                        # an unterminated character literal. Another requested
                        # destination still encounters EOF in the usual way.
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
                    if (
                        following is not None
                        and following not in " \t\r\n/"
                        and following != self.separator
                    ):
                        self.fail(
                            "quoted character value is followed by a nonseparator",
                            excerpt="".join(content[:256]),
                        )
                    return "".join(content)
                if char not in "\r\n":
                    content.append(char)
        content = prefix
        while True:
            char = self.peek()
            if char is None or char in " \t\r\n/" or char == self.separator:
                break
            if (
                char == "\xff"
                and self.source.capabilities.internal
                and destination.family == "character"
            ):
                self.take()
                self.internal_ff = True
                break
            if destination.family == "character" and char == (
                "," if self.separator == ";" else ";"
            ):
                self.fail(
                    "unquoted character value contains an inactive numeric separator",
                    excerpt="".join(content[:256]),
                )
            content.append(self.take())
        return "".join(content)

    def complex_literal(self, destination: ResolvedType) -> str:
        content = [self.take()]
        part: list[str] = []
        converter = TextConverter(_component_type(destination), context=self.context)
        component: Literal["real", "imag"] = "real"
        self.complex_component = component
        depth = 1
        validated = False
        start = self.source.position

        def validate() -> None:
            # GNU diagnoses a completed bad component before requesting the
            # next record. Deferring all conversion until ')' would report a
            # later EOF in place of that error.
            nonlocal validated
            if not validated:
                result = converter.convert("".join(part))
                if result.condition is not IOCondition.OK:
                    raise _Stop(
                        result.condition,
                        replace(
                            cast(Diagnostic, result.diagnostic),
                            position=start,
                            source=self.source.identity,
                            component=component,
                        ),
                    )
                validated = True

        while True:
            char = self.peek()
            if char == "\xff" and self.source.capabilities.internal:
                if part:
                    validate()
                self.internal_ff_endfile()
            if char is None:
                if part:
                    validate()
                content.append("\n")
                self.record()
                continue
            if depth == 1 and char in " \t\r\n":
                if part:
                    validate()
                content.append(self.take())
                continue
            if depth == 1 and char == self.separator:
                if component != "real":
                    self.fail(
                        "complex value has more than two components",
                        excerpt="".join(content[:256]),
                    )
                validate()
                content.append(self.take())
                component = "imag"
                self.complex_component = component
                part = []
                validated = False
                start = self.source.position
                continue
            if depth == 1 and char == ")":
                if component != "imag":
                    self.fail(
                        "complex value requires a component separator",
                        excerpt="".join(content[:256]),
                    )
                validate()
                content.append(self.take())
                self.complex_component = None
                following = self.peek()
                if following == "\xff" and self.source.capabilities.internal:
                    # GNU consumes its EOF sentinel as a pair boundary here.
                    self.take()
                    return "".join(content)
                if (
                    following is not None
                    and following not in " \t\r\n/"
                    and following != self.separator
                ):
                    self.fail(
                        "complex value is followed by a nonseparator",
                        excerpt="".join(content[:256]),
                    )
                return "".join(content)
            if char == "/" or depth == 1 and validated:
                self.fail(
                    "invalid character after a complex component",
                    excerpt="".join(content[:256]),
                )
            if not part:
                start = self.source.position
            part.append(self.take())
            content.append(part[-1])
            if char == "(":
                depth += 1
            elif char == ")":
                depth -= 1


def execute_list(
    source: FormattedSource, plan: ReadPlan, modes: ConnectionModes
) -> ReadResult:
    """Execute list input through the shared statement protocol."""
    statement = _Statement(source, plan)
    context = ConversionContext(
        decimal=modes.decimal, blank=modes.blank, rounding=modes.rounding
    )
    converters = {
        descriptor: TextConverter(resolved, context=context)
        for descriptor, resolved in statement.types.items()
    }
    scanner = _Scanner(source, modes.decimal, modes.rounding)

    def transfer() -> bool:
        while not scanner.terminated:
            pending = statement.next_destination()
            if pending is None:
                # Even an empty input list skips one record.
                if source.current_record is None:
                    scanner.record()
                break
            token = scanner.next(pending.type)
            if token is None:
                break
            if token.text is None:
                statement.retain()
            else:
                statement.convert(
                    converters[pending.type.declaration], token.text, token.position
                )
            scanner.accepted()
        if (
            not source.capabilities.internal
            and cast(SourceRecord, source.current_record).terminator == "\r"
        ):
            event = source._discard_to_lf()
            if event is not None:
                raise _Stop(event.condition, event.diagnostic)
        return scanner.terminated

    return statement.run(transfer)
