"""Immutable input formats with compact repeats and an explicit reversion tail."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Literal, NoReturn, cast, overload

from .errors import UnsupportedFeatureError


@dataclass(frozen=True)
class _Edit:
    code: str
    width: int | None = None
    digits: int = 0
    exponent_width: int | None = None
    repeat: int = 1
    scale: int = 0


@dataclass(frozen=True)
class _Group:
    items: tuple[_Edit | _Group, ...]
    repeat: int = 1


_MODES = {"BN", "BZ", "DC", "DP", "RU", "RD", "RZ", "RN", "RC", "RP"}
_REAL = {"F", "E", "D", "EN", "ES", "G"}
_DATA = {"A", "I", "L"} | _REAL


class _Parser:
    def __init__(self, text: str) -> None:
        if not isinstance(text, str):
            raise TypeError("format specification must be a string")
        self.text = "".join(c for c in text.upper() if c not in " \t\r\n")
        self.index = 0

    def peek(self) -> str:
        return self.text[self.index : self.index + 1]

    def invalid(self, message: str) -> NoReturn:
        raise ValueError(
            f"invalid input format at normalized column {self.index + 1}: {message}"
        )

    @overload
    def number(self, *, required: Literal[True], positive: bool = True) -> int: ...

    @overload
    def number(
        self, *, required: Literal[False] = False, positive: bool = True
    ) -> int | None: ...

    @overload
    def number(self, *, required: bool, positive: bool = True) -> int | None: ...

    def number(self, *, required: bool = False, positive: bool = True) -> int | None:
        start = self.index
        while self.peek() and self.peek() in "0123456789":
            self.index += 1
        if self.index == start:
            if required:
                self.invalid("expected an unsigned integer")
            return None
        digits = self.text[start : self.index].lstrip("0") or "0"
        if len(digits) > 10 or len(digits) == 10 and digits > "2147483647":
            raise UnsupportedFeatureError(
                "format parameters greater than 2147483647 are unsupported"
            )
        value = int(digits)
        if positive and value == 0:
            self.invalid("repeat counts, field widths and positions must be positive")
        return value

    def group(self, depth: int = 0) -> tuple[_Edit | _Group, ...]:
        if depth > 100:
            raise UnsupportedFeatureError(
                "format nesting deeper than 100 groups is unsupported"
            )
        if self.peek() != "(":
            self.invalid("expected '('")
        self.index += 1
        items: list[_Edit | _Group] = []
        item: _Edit | _Group
        if self.peek() == ")" and depth == 0:
            self.index += 1
            return tuple(items)
        while True:
            if not self.peek():
                self.invalid("unclosed group")
            signed = self.peek() in ("+", "-")
            sign = -1 if self.peek() == "-" else 1
            if signed:
                self.index += 1
            count = self.number(positive=False)
            code = self.peek()
            if signed and (count is None or code != "P"):
                self.invalid("a signed prefix is valid only for kP")
            if count == 0 and code != "P":
                self.invalid("repeat counts and positions must be positive")
            if code == "P":
                if count is None:
                    self.invalid("P requires an explicit signed scale factor")
                self.index += 1
                item = _Edit("P", scale=sign * count)
            elif code == "(":
                item = _Group(self.group(depth + 1), count or 1)
            elif code == "/":
                self.index += 1
                item = _Edit("/", repeat=count or 1)
            elif code == ":":
                if count is not None:
                    self.invalid("colon cannot have a repeat count")
                self.index += 1
                item = _Edit(":")
            elif code.isascii() and code.isalpha():
                start = self.index
                while self.peek() and self.peek().isascii() and self.peek().isalpha():
                    self.index += 1
                code = self.text[start : self.index]
                if code in _DATA:
                    width = self.number(required=code != "A")
                    digits = 0
                    exponent = None
                    if code in _REAL or code == "I" and self.peek() == ".":
                        if self.peek() != ".":
                            self.invalid(
                                "real editing requires a fractional-digit specification"
                            )
                        self.index += 1
                        digits = self.number(required=True, positive=False)
                    if code == "I" and digits > cast(int, width):
                        self.invalid("minimum integer digits exceed the field width")
                    if code in ("E", "EN", "ES", "G") and self.peek() == "E":
                        self.index += 1
                        exponent = self.number(required=True, positive=False)
                    item = _Edit(code, width, digits, exponent, count or 1)
                elif code == "X":
                    item = _Edit("X", repeat=count or 1)
                elif code in ("T", "TL", "TR"):
                    if count is not None:
                        self.invalid("T, TL and TR do not take repeat prefixes")
                    item = _Edit(code, width=self.number(required=True))
                elif code in _MODES:
                    if count is not None:
                        self.invalid("mode descriptors cannot have repeat counts")
                    item = _Edit(code)
                else:
                    raise UnsupportedFeatureError(
                        f"edit descriptor {code[:32]!r} is not implemented"
                    )
            elif code in ("*", "'", '"', "$", "\\"):
                raise UnsupportedFeatureError(
                    f"format feature {code!r} is not implemented for input"
                )
            else:
                self.invalid("expected an edit descriptor or group")
            items.append(item)
            if self.peek() == ")":
                self.index += 1
                return tuple(items)
            if self.peek() == ",":
                self.index += 1
            elif (
                self.peek() in ("/", ":")
                or isinstance(item, _Edit)
                and item.code in ("/", ":")
            ):
                pass
            elif (
                isinstance(item, _Edit)
                and item.code == "P"
                and re.match(r"[0-9]*(?:EN|ES|E|D|G|F)", self.text[self.index :])
            ):
                pass
            else:
                self.invalid("expected ',' or ')'")


def _edits(items: tuple[_Edit | _Group, ...]) -> Iterator[_Edit]:
    for item in items:
        if isinstance(item, _Group):
            for _ in range(item.repeat):
                yield from _edits(item.items)
        elif item.code in ("X", "/", "T", "TL", "TR", "P", ":"):
            yield item  # Position counts are arithmetic, not expanded edits.
        else:
            for _ in range(item.repeat):
                yield item


def _has_data(items: tuple[_Edit | _Group, ...]) -> bool:
    return any(
        _has_data(item.items) if isinstance(item, _Group) else item.code in _DATA
        for item in items
    )


@dataclass(frozen=True, init=False)
class Format:
    """An immutable, parsed explicit input format.

    Parsing checks the entire format before a statement consumes input. The format
    does not select a processor profile or expand repeated edits into a flat list.
    Supported edits include A, I, L, F, E, D, ES, EN and G, finite groups and
    repeats, record and column controls, and input-mode controls.

    Parameters
    ----------
    specification : str
        Complete parenthesized Fortran format, for example "(I4,F8.4)".

    Raises
    ------
    TypeError
        specification is not a string.
    ValueError
        The format is malformed.
    UnsupportedFeatureError
        An edit or feature is outside the supported subset, or a repeat,
        parameter or nesting depth exceeds the parser's supported limits.

    Attributes
    ----------
    text : str
        Original format specification.

    Examples
    --------
    >>> layout = Format("(I4,F8.4)")
    >>> layout.has_data
    True
    """

    text: str
    _items: tuple[_Edit | _Group, ...] = field(repr=False)
    _reversion: tuple[_Edit | _Group, ...] = field(repr=False)

    def __init__(self, specification: str) -> None:
        """Parse a complete explicit input format.

        Parameters
        ----------
        specification : str
            Complete parenthesized Fortran format, for example "(I4,F8.4)".

        Raises
        ------
        TypeError
            specification is not a string.
        ValueError
            The format is malformed.
        UnsupportedFeatureError
            An edit or feature is outside the supported subset, or a repeat,
            parameter or nesting depth exceeds the parser's supported limits.
        """
        parser = _Parser(specification)
        items = parser.group()
        if parser.peek():
            parser.invalid("text follows the outer closing parenthesis")
        last_group = max(
            (i for i, item in enumerate(items) if isinstance(item, _Group)), default=0
        )
        object.__setattr__(self, "text", specification)
        object.__setattr__(self, "_items", items)
        object.__setattr__(self, "_reversion", items[last_group:])

    def _edits(self, *, revert: bool = False) -> Iterator[_Edit]:
        return _edits(self._reversion if revert else self._items)

    @property
    def has_data(self) -> bool:
        """Whether the complete format contains an edit that transfers a value."""
        return _has_data(self._items)

    @property
    def reversion_has_data(self) -> bool:
        """Whether the portion repeated at format reversion contains a data edit."""
        return _has_data(self._reversion)
