"""Immutable input formats with compact repeats and an explicit reversion tail."""

from __future__ import annotations

from dataclasses import dataclass, field
from collections.abc import Iterator

from .errors import UnsupportedFeatureError


@dataclass(frozen=True)
class _Edit:
    code: str
    width: int | None = None
    digits: int = 0
    exponent_width: int | None = None
    repeat: int = 1


@dataclass(frozen=True)
class _Group:
    items: tuple
    repeat: int = 1


_MODES = {"BN", "BZ", "DC", "DP", "RU", "RD", "RZ", "RN", "RC", "RP"}
_DATA = {"A", "I", "F", "E"}


class _Parser:
    def __init__(self, text):
        if not isinstance(text, str):
            raise TypeError("format specification must be a string")
        self.text = "".join(c for c in text.upper() if c not in " \t\r\n")
        self.index = 0

    def peek(self):
        return self.text[self.index:self.index + 1]

    def invalid(self, message):
        raise ValueError(f"invalid input format at normalized column {self.index + 1}: {message}")

    def number(self, *, required=False, positive=True):
        start = self.index
        while self.peek() and self.peek() in "0123456789":
            self.index += 1
        if self.index == start:
            if required:
                self.invalid("expected an unsigned integer")
            return None
        digits = self.text[start:self.index].lstrip("0") or "0"
        if len(digits) > 10 or len(digits) == 10 and digits > "2147483647":
            raise UnsupportedFeatureError("format parameters greater than 2147483647 are unsupported")
        value = int(digits)
        if positive and value == 0:
            self.invalid("repeat counts, field widths and positions must be positive")
        return value

    def group(self, depth=0):
        if depth > 100:
            raise UnsupportedFeatureError("format nesting deeper than 100 groups is unsupported")
        if self.peek() != "(":
            self.invalid("expected '('")
        self.index += 1
        items = []
        if self.peek() == ")" and depth == 0:
            self.index += 1
            return tuple(items)
        while True:
            if not self.peek():
                self.invalid("unclosed group")
            if self.peek() in ("+", "-"):
                tail = self.text[self.index + 1:]
                digits = len(tail) - len(tail.lstrip("0123456789"))
                if digits and tail[digits:digits + 1] == "P":
                    raise UnsupportedFeatureError("scale-factor editing is not implemented")
            count = self.number()
            code = self.peek()
            if code == "(":
                item = _Group(self.group(depth + 1), count or 1)
            elif code == "/":
                self.index += 1
                item = _Edit("/", repeat=count or 1)
            elif code.isascii() and code.isalpha():
                start = self.index
                while self.peek() and self.peek().isascii() and self.peek().isalpha():
                    self.index += 1
                code = self.text[start:self.index]
                if code in _DATA:
                    width = self.number(required=code != "A")
                    digits = 0
                    exponent = None
                    if code in ("F", "E") or code == "I" and self.peek() == ".":
                        if self.peek() != ".":
                            self.invalid("F and E require a fractional-digit specification")
                        self.index += 1
                        digits = self.number(required=True, positive=False)
                    if code == "I" and digits > width:
                        self.invalid("minimum integer digits exceed the field width")
                    if code == "E" and self.peek() == "E":
                        self.index += 1
                        exponent = self.number(required=True)
                    item = _Edit(code, width, digits, exponent, count or 1)
                elif code == "X":
                    item = _Edit("X", repeat=count or 1)
                elif code in _MODES:
                    if count is not None:
                        self.invalid("mode descriptors cannot have repeat counts")
                    item = _Edit(code)
                else:
                    raise UnsupportedFeatureError(f"edit descriptor {code[:32]!r} is not implemented")
            elif code in ("*", ":", "'", '"', "$", "\\"):
                raise UnsupportedFeatureError(f"format feature {code!r} is not implemented for input")
            else:
                self.invalid("expected an edit descriptor or group")
            items.append(item)
            if self.peek() == ")":
                self.index += 1
                return tuple(items)
            if self.peek() == ",":
                self.index += 1
            elif self.peek() in ("/", ":") or isinstance(item, _Edit) and item.code == "/":
                pass
            else:
                self.invalid("expected ',' or ')'")


def _edits(items) -> Iterator[_Edit]:
    for item in items:
        if isinstance(item, _Group):
            for _ in range(item.repeat):
                yield from _edits(item.items)
        elif item.code in ("X", "/"):
            yield item  # Position counts are arithmetic, not expanded edits.
        else:
            for _ in range(item.repeat):
                yield item


def _has_data(items):
    return any(_has_data(item.items) if isinstance(item, _Group) else item.code in _DATA for item in items)


@dataclass(frozen=True, init=False)
class Format:
    """Parse once and reuse a sequential input format across readers/statements.

    Supports A, I, F, E, X, slash, finite groups and blank/decimal/round modes.
    Parsing has no processor lookup, input consumption or repeat expansion.
    """

    text: str
    _items: tuple = field(repr=False)
    _reversion: tuple = field(repr=False)

    def __init__(self, specification: str):
        parser = _Parser(specification)
        items = parser.group()
        if parser.peek():
            parser.invalid("text follows the outer closing parenthesis")
        last_group = max((i for i, item in enumerate(items) if isinstance(item, _Group)), default=0)
        object.__setattr__(self, "text", specification)
        object.__setattr__(self, "_items", items)
        object.__setattr__(self, "_reversion", items[last_group:])

    def _edits(self, *, revert=False):
        return _edits(self._reversion if revert else self._items)

    @property
    def has_data(self) -> bool:
        return _has_data(self._items)

    @property
    def reversion_has_data(self) -> bool:
        return _has_data(self._reversion)
