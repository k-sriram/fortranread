"""Explicit format execution on the shared statement, record and value services."""

from __future__ import annotations

from dataclasses import replace
from typing import cast

from ._complex import ComplexInfo, ComplexValue
from ._execution import _Statement, _Stop
from ._real import RealInfo, RealNaN
from .binary import BinaryConverter
from .conversion import ConversionContext, ConversionResult, TextConverter
from .formats import Format, _Edit
from .plans import ReadPlan
from .results import ReadResult
from .sources import ConnectionModes, FormattedSource, SourceRecord
from .types import Character, DestinationType, ResolvedType, _component_type

_MODES = {
    "BN": ("blank", "NULL"),
    "BZ": ("blank", "ZERO"),
    "DC": ("decimal", "COMMA"),
    "DP": ("decimal", "POINT"),
    "RU": ("rounding", "UP"),
    "RD": ("rounding", "DOWN"),
    "RZ": ("rounding", "ZERO"),
    "RN": ("rounding", "NEAREST"),
    "RC": ("rounding", "COMPATIBLE"),
    "RP": ("rounding", "PROCESSOR_DEFINED"),
}


class _Formatted:
    def __init__(
        self,
        statement: _Statement[FormattedSource],
        format: Format,
        modes: ConnectionModes,
    ) -> None:
        self.statement = statement
        self.source = statement.source
        self.format = format
        self.modes = modes
        self.virtual_padding = False
        self.converters: dict[
            DestinationType | tuple[DestinationType, ConversionContext],
            TextConverter | BinaryConverter,
        ] = {}
        self.scale = 0
        self.complex_parts: list[ConversionResult] = []
        self.reset_cursor()

    def reset_cursor(self) -> None:
        # GNU distinguishes consumed field units, physical position (including
        # a consumed terminator), and pending virtual skips. Backward tabbing
        # can leave EOR active at an earlier physical column. Keep these apart
        # from Source.position, which describes the logical buffered cursor.
        self.used = self.furthest = self.pending = self.seen_eor = self.physical = (
            self.left_limit
        ) = 0
        self.started = False

    def start_cursor(self) -> None:
        if not self.started:
            self.left_limit = cast(int, self.source.position.column) - 1
            self.physical = self.left_limit
            self.started = True

    def record(self) -> None:
        if self.source.current_record is None:
            if (
                self.source.capabilities.internal
                and self.modes.pad == "YES"
                and self.source.record_length == 0
                and (
                    self.source.internal_scalar
                    or self.source.record_count == 0
                    and self.source.position.record == 1
                )
            ):
                # This build supplies virtual empty fields, without a data record.
                return
            # Internal positioning can precede acquisition of the actual record.
            skipped = (
                cast(int, self.source.position.column) - 1
                if self.source.capabilities.internal
                else 0
            )
            self.statement.record()
            if skipped:
                self.source.skip(skipped)
        self.start_cursor()

    def retain_unread(self) -> None:
        record = self.source.current_record
        if (
            self.seen_eor
            and record is not None
            and not self.source.capabilities.internal
            and self.physical <= len(record.text)
        ):
            self.source._replay_record(self.physical)

    def move_right(self, count: int) -> None:
        source = self.source
        length = (
            cast(int, source.record_length)
            if source.capabilities.internal
            else len(cast(SourceRecord, source.current_record).text)
        )
        available = max(0, length - self.physical)
        if source.capabilities.internal:
            moved = min(count, available)
        elif self.seen_eor:
            moved = 0
        else:
            record = cast(SourceRecord, source.current_record)
            if self.modes.pad == "NO" and not record.terminator and count >= available:
                self.statement.record()
            moved = min(count, available)
            if count > available and record.terminator:
                self.seen_eor = len(record.terminator)
                self.physical += self.seen_eor
                self.virtual_padding = True
        self.physical += moved
        self.used += moved

    def position(self, edit: _Edit) -> None:
        source = self.source
        if not source.capabilities.internal:
            self.record()
        self.start_cursor()
        if edit.code in ("X", "TR"):
            count = edit.repeat if edit.code == "X" else cast(int, edit.width)
            self.pending = self.used + count - self.furthest
            self.move_right(count)
            source.skip(count)
        else:
            target = (
                cast(int, edit.width) - 1
                if edit.code == "T"
                else max(0, self.used - cast(int, edit.width))
            )
            if edit.code == "TL" and self.used == 0:
                self.pending = max(0, self.pending - cast(int, edit.width))
            delta = target - self.used
            self.pending = max(0, self.pending + target - self.furthest)
            if delta:
                if self.seen_eor and not source.capabilities.internal:
                    delta -= self.seen_eor
                    self.used += self.seen_eor
                    if self.pending == 0:
                        self.seen_eor = 0
                if delta < 0:
                    if self.physical + delta >= self.left_limit:
                        self.physical += delta
                    self.used += delta
                    self.pending = 0
                    source.position_column(self.physical + 1)
                else:
                    self.move_right(delta)
                    source.skip(delta)
        self.furthest = max(self.furthest, self.used)

    def advance(self, count: int = 1) -> None:
        self.retain_unread()
        if self.source.internal_scalar:
            self.source.finish_internal_record(count)
        else:
            self.record()
            if self.source.capabilities.internal and self.source.current_record is None:
                self.source.finish_internal_record()
            for _ in range(count):
                if (
                    not self.source.capabilities.internal
                    and self.source.current_record is not None
                    and self.source.current_record.terminator == "\r"
                    and not self.seen_eor
                ):
                    event = self.source._discard_to_lf()
                    if event is not None:
                        raise _Stop(event.condition, event.diagnostic)
                self.statement.record()
        self.virtual_padding = False
        self.reset_cursor()

    def field(self, edit: _Edit, destination: ResolvedType) -> None:
        source = self.source
        if (
            destination.family == "logical"
            and source.capabilities.internal
            and source.record_length == 0
            and source.position.record == 1
        ):
            self.statement.fail("empty logical field", category="lexical")
        self.record()
        self.start_cursor()
        if (
            source.capabilities.internal
            and source.record_length == 0
            and self.modes.pad == "NO"
        ):
            event = source.internal_endfile()
            raise _Stop(event.condition, event.diagnostic)
        position = source.position
        storage_a = edit.code == "A" and destination.family == "real"
        length = destination.storage_bits // 8 if storage_a else destination.length
        width = cast(int, length if edit.width is None else edit.width)
        record = source.current_record
        record_text = record.text if record is not None else ""
        offset = cast(int, position.column) - 1
        window = "" if self.seen_eor else record_text[offset : offset + width]
        end = (
            window.find(",")
            if not source.capabilities.internal
            and destination.family != "character"
            and not storage_a
            and self.modes.decimal == "POINT"
            else -1
        )
        if end >= 0:
            text = source.take(end + 1)[:-1]
        else:
            text = (
                source.take(width) if record is not None and not self.seen_eor else ""
            )
            missing = width - len(text)
            if (
                missing
                and not source.capabilities.internal
                and self.modes.pad == "NO"
                and not self.virtual_padding
            ):
                if not cast(SourceRecord, record).terminator:
                    # A physically unterminated short field detects EOF.
                    self.statement.record()
                self.statement.fail(
                    "short external field with PAD=NO",
                    position=source.position,
                    excerpt=text,
                    category="padding",
                )
            if missing:
                source.skip(missing)
                self.virtual_padding = True
                if (
                    record is not None
                    and not source.capabilities.internal
                    and not self.seen_eor
                    and record.terminator
                ):
                    self.seen_eor = len(record.terminator)
                    self.physical += self.seen_eor
        self.used += len(text)
        self.physical += len(text) + (end >= 0)
        self.furthest = max(self.furthest, self.used)
        # Measured GNU behavior differs by editing family: integer editing
        # interprets virtual blanks; real, logical and character use the available
        # field.
        if destination.family == "integer" and self.modes.blank == "ZERO":
            maximum_digits = len(str(destination.model["maximum"]))
            text += " " * min(width - len(text), maximum_digits + 1)
        if not text:
            text = "" if destination.family == "character" and length == 0 else " "
        effective_width = len(text) or None
        context = ConversionContext(
            edit.code,
            width=effective_width,
            digits=edit.digits,
            decimal=self.modes.decimal,
            blank=self.modes.blank,
            rounding=self.modes.rounding,
            scale=self.scale if edit.code in ("F", "E", "D", "EN", "ES", "G") else 0,
        )
        key = destination.declaration, context
        if storage_a:
            # GNU's legacy A input transfers character units into real storage.
            # Reuse character field sizing and exact primitive representation.
            character = TextConverter(
                Character(cast(int, length)), profile=source.profile, context=context
            ).convert(text)
            if destination.declaration not in self.converters:
                self.converters[destination.declaration] = BinaryConverter(destination)
            self.statement.convert(
                cast(BinaryConverter, self.converters[destination.declaration]),
                cast(str, character.value).encode("latin-1"),
                position,
            )
            return
        if key not in self.converters:
            self.converters[key] = TextConverter(destination, context=context)
        converted = self.statement.convert(
            cast(TextConverter, self.converters[key]),
            text,
            position,
            assign=self.statement.component is None,
        )
        if self.statement.component is not None:
            self.complex_parts.append(converted)
            if len(self.complex_parts) == 2:
                real, imag = self.complex_parts
                self.statement.execution.assign(
                    ComplexValue(
                        cast(float | RealNaN, real.value),
                        cast(float | RealNaN, imag.value),
                    ),
                    complex=ComplexInfo(
                        cast(RealInfo, real.real), cast(RealInfo, imag.real)
                    ),
                )
                self.statement.pending = None
                self.statement.component = None
                self.complex_parts = []
            else:
                self.statement.component = "imag"

    def transfer(self) -> bool:
        if not self.format.has_data and self.statement.next_destination() is not None:
            self.statement.fail(
                "format has no data edit descriptor", category="format-reversion"
            )
        edits = self.format._edits()
        while True:
            for edit in edits:
                if edit.code in ("X", "TR", "T", "TL"):
                    self.position(edit)
                elif edit.code == "P":
                    self.scale = edit.scale
                elif edit.code == ":":
                    if self.statement.next_destination() is None:
                        return self.complete()
                elif edit.code == "/":
                    self.advance(edit.repeat)
                elif edit.code in _MODES:
                    name, value = _MODES[edit.code]
                    self.modes = replace(self.modes, **{name: value})
                else:
                    destination = self.statement.next_destination()
                    if destination is None:
                        return self.complete()
                    if destination.type.family == "complex":
                        self.statement.component = (
                            "imag" if self.complex_parts else "real"
                        )
                        if (
                            edit.code
                            not in self.source.profile.formatted_policy[
                                "complex_component_edits"
                            ]
                        ):
                            self.statement.fail(
                                "complex components require real data editing",
                                category="edit-type",
                            )
                        self.field(edit, _component_type(destination.type))
                        continue
                    expected = {
                        "A": "character",
                        "I": "integer",
                        "L": "logical",
                        "F": "real",
                        "E": "real",
                        "D": "real",
                        "EN": "real",
                        "ES": "real",
                        "G": destination.type.family,
                    }[edit.code]
                    storage_a = (
                        edit.code == "A"
                        and destination.type.family == "real"
                        and destination.type.kind
                        in self.source.profile.formatted_policy["a_real_storage_kinds"]
                    )
                    if destination.type.family != expected and not storage_a:
                        self.statement.fail(
                            f"{edit.code} editing requires a {expected} destination",
                            category="edit-type",
                        )
                    self.field(edit, destination.type)
            if self.statement.next_destination() is None:
                return self.complete()
            if not self.format.reversion_has_data:
                self.statement.fail(
                    "format reversion has no data edit descriptor",
                    category="format-reversion",
                )
            self.advance()
            edits = self.format._edits(revert=True)

    def complete(self) -> bool:
        if self.source.capabilities.internal:
            if self.source.current_record is None:
                self.source.finish_internal_record()
        else:
            self.record()  # An empty effective input list still skips a record.
            if not cast(SourceRecord, self.source.current_record).terminator and (
                self.modes.pad == "NO" or self.used == 0
            ):
                self.statement.record()
            if (
                cast(SourceRecord, self.source.current_record).terminator == "\r"
                and not self.seen_eor
            ):
                event = self.source._discard_to_lf(
                    detect_endfile=self.modes.pad == "NO" or self.used == 0
                )
                if event is not None:
                    raise _Stop(event.condition, event.diagnostic)
            self.retain_unread()
        return False


def execute_formatted(
    source: FormattedSource, plan: ReadPlan, format: Format, modes: ConnectionModes
) -> ReadResult:
    """Execute one explicit-format READ for the reader facade.

    This internal engine interprets data edits, record controls and format
    reversion. Use FortranReader for validation and the supported statement
    interface.

    Parameters
    ----------
    source : FormattedSource
        Connected external or internal formatted source.
    plan : ReadPlan
        Input list, including any lazily evaluated dependent repeats.
    format : Format
        Parsed explicit input format.
    modes : ConnectionModes
        Effective formatted modes for this statement.

    Returns
    -------
    ReadResult
        Completed statement values, condition and resulting source position.
        Ordinary I/O conditions are returned; Python-level failures propagate.
    """
    statement = _Statement(source, plan)
    return statement.run(_Formatted(statement, format, modes).transfer)
