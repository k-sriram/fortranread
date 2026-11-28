"""Explicit format execution on the shared statement, record and value services."""

from dataclasses import replace

from ._execution import _Statement, _Stop
from .conversion import ConversionContext, TextConverter
from .binary import BinaryConverter
from .types import Character


_MODES = {
    "BN": ("blank", "NULL"), "BZ": ("blank", "ZERO"),
    "DC": ("decimal", "COMMA"), "DP": ("decimal", "POINT"),
    "RU": ("rounding", "UP"), "RD": ("rounding", "DOWN"),
    "RZ": ("rounding", "ZERO"), "RN": ("rounding", "NEAREST"),
    "RC": ("rounding", "COMPATIBLE"), "RP": ("rounding", "PROCESSOR_DEFINED"),
}


class _Formatted:
    def __init__(self, statement, format, modes):
        self.statement = statement
        self.source = statement.source
        self.format = format
        self.modes = modes
        self.virtual_padding = False
        self.touched = False
        self.converters = {}

    def record(self):
        if self.source.current_record is None:
            if (self.source.capabilities.internal and self.modes.pad == "YES" and
                    self.source.record_length == 0 and (self.source.internal_scalar or
                    self.source.record_count == 0 and self.source.position.record == 1)):
                return  # This build supplies virtual empty fields, without a data record.
            # Internal positioning can precede acquisition of the actual record.
            skipped = self.source.position.column - 1 if self.source.capabilities.internal else 0
            self.statement.record()
            if skipped:
                self.source.skip(skipped)

    def advance(self, count=1):
        if self.source.internal_scalar:
            self.source.finish_internal_record(count)
        else:
            self.record()
            if self.source.capabilities.internal and self.source.current_record is None:
                self.source.finish_internal_record()
            for _ in range(count):
                self.statement.record()
        self.virtual_padding = False

    def field(self, edit, destination):
        source = self.source
        self.record()
        if source.capabilities.internal and source.record_length == 0 and self.modes.pad == "NO":
            event = source.internal_endfile()
            raise _Stop(event.condition, event.diagnostic)
        position = source.position
        storage_a = edit.code == "A" and destination.family == "real"
        length = destination.storage_bits // 8 if storage_a else destination.length
        width = length if edit.width is None else edit.width
        record = source.current_record
        record_text = record.text if record is not None else ""
        offset = position.column - 1
        window = record_text[offset:offset + width]
        end = (window.find(",") if not source.capabilities.internal and edit.code != "A" and
               self.modes.decimal == "POINT" else -1)
        if end >= 0:
            text = source.take(end + 1)[:-1]
        else:
            text = source.take(width) if record is not None else ""
            missing = width - len(text)
            if missing and not source.capabilities.internal and self.modes.pad == "NO" and not self.virtual_padding:
                if not record.terminator:
                    self.statement.record()  # A physically unterminated short field detects EOF.
                self.statement.fail("short external field with PAD=NO", position=source.position,
                                    excerpt=text, category="padding")
            if missing:
                source.skip(missing)
                self.virtual_padding = True
        # Measured GNU behavior differs by editing family: integer editing
        # interprets virtual blanks, while real/A editing use the available field.
        if edit.code == "I" and self.modes.blank == "ZERO":
            maximum_digits = len(str(destination.model["maximum"]))
            text += " " * min(width - len(text), maximum_digits + 1)
        if not text:
            text = "" if edit.code == "A" and length == 0 else " "
        effective_width = len(text) or None
        context = ConversionContext(edit.code, width=effective_width, digits=edit.digits,
                                    decimal=self.modes.decimal, blank=self.modes.blank,
                                    rounding=self.modes.rounding)
        key = destination.declaration, context
        if storage_a:
            # GNU's legacy A input transfers character units into real storage.
            # Reuse character field sizing and exact primitive representation.
            character = TextConverter(Character(length), profile=source.profile, context=context).convert(text)
            if destination.declaration not in self.converters:
                self.converters[destination.declaration] = BinaryConverter(destination)
            self.statement.convert(self.converters[destination.declaration], character.value.encode("latin-1"), position)
            self.touched = True
            return
        if key not in self.converters:
            self.converters[key] = TextConverter(destination, context=context)
        self.statement.convert(self.converters[key], text, position)
        self.touched = True

    def transfer(self):
        if not self.format.has_data and self.statement.next_destination() is not None:
            self.statement.fail("format has no data edit descriptor", category="format-reversion")
        edits = self.format._edits()
        while True:
            for edit in edits:
                if edit.code == "X":
                    if not self.source.capabilities.internal:
                        self.record()
                        available = max(0, len(self.source.current_record.text) - self.source.position.column + 1)
                        if (self.modes.pad == "NO" and not self.source.current_record.terminator and
                                edit.repeat >= available):
                            self.statement.record()
                        if edit.repeat > available:
                            self.virtual_padding = True
                    self.source.skip(edit.repeat)
                    self.touched = True
                elif edit.code == "/":
                    self.advance(edit.repeat)
                elif edit.code in _MODES:
                    name, value = _MODES[edit.code]
                    self.modes = replace(self.modes, **{name: value})
                else:
                    destination = self.statement.next_destination()
                    if destination is None:
                        return self.complete()
                    expected = {"A": "character", "I": "integer", "F": "real", "E": "real"}[edit.code]
                    storage_a = (edit.code == "A" and destination.type.family == "real" and
                                 destination.type.kind in self.source.profile.formatted_policy["a_real_storage_kinds"])
                    if destination.type.family != expected and not storage_a:
                        self.statement.fail(f"{edit.code} editing requires a {expected} destination",
                                            category="edit-type")
                    self.field(edit, destination.type)
            if self.statement.next_destination() is None:
                return self.complete()
            if not self.format.reversion_has_data:
                self.statement.fail("format reversion has no data edit descriptor", category="format-reversion")
            self.advance()
            edits = self.format._edits(revert=True)

    def complete(self):
        if self.source.capabilities.internal:
            if self.source.current_record is None:
                self.source.finish_internal_record()
        else:
            self.record()  # An empty effective input list still skips a record.
            if not self.touched and not self.source.current_record.terminator:
                self.statement.record()
        return False


def execute_formatted(source, plan, format, modes):
    statement = _Statement(source, plan)
    return statement.run(_Formatted(statement, format, modes).transfer)
