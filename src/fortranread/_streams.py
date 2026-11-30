"""Lossless external units and exact seek checkpoints for formatted sources."""

from __future__ import annotations

import codecs
import io
from dataclasses import dataclass
from typing import Any, cast

from .errors import ReaderStateError, UnsupportedFeatureError
from .typing import StreamCookie


@dataclass(frozen=True)
class TextStreamPolicy:
    """Certify how an attached text stream was decoded.

    The policy records a caller guarantee; it does not reconfigure or inspect the
    stream's decoder. It is required even for an in-memory text stream. For a
    TextIOWrapper, use encoding="latin-1" and newline="" when opening it.
    Binary streams do not need this policy.

    Parameters
    ----------
    codec : str, default "latin-1"
        Latin-1 codec or an equivalent recognized alias. Each character must
        preserve the corresponding input byte.
    newline_translation : bool, default False
        Must be False: CR, LF and CRLF must reach the reader unchanged.

    Raises
    ------
    UnsupportedFeatureError
        The codec is not Latin-1 or newline translation is not explicitly False.
    """

    codec: str = "latin-1"
    newline_translation: bool = False

    def __post_init__(self) -> None:
        """Require untranslated Latin-1 input and normalize the codec name."""
        if not isinstance(self.codec, str):
            raise TypeError("text codec must be a string")
        try:
            name = codecs.lookup(self.codec).name
        except LookupError as error:
            raise UnsupportedFeatureError(
                f"unknown text codec {self.codec!r}"
            ) from error
        if name != "iso8859-1" or self.newline_translation is not False:
            raise UnsupportedFeatureError(
                "text input requires Latin-1 and untranslated newlines"
            )
        object.__setattr__(self, "codec", "latin-1")


@dataclass(frozen=True)
class _Checkpoint:
    offset: int | None = None
    cookie: int | str | bytes | None = None
    units: int = 0


class _StreamAdapter:
    def __init__(self, stream: Any, policy: TextStreamPolicy | None) -> None:
        if not callable(getattr(stream, "read", None)):
            raise TypeError("stream must provide read(size)")
        if getattr(stream, "closed", False):
            raise ValueError("cannot attach a closed stream")
        readable = getattr(stream, "readable", None)
        if readable is not None and not readable():
            raise ValueError("stream must be readable")
        if policy is not None and not isinstance(policy, TextStreamPolicy):
            raise TypeError("text_policy must be a TextStreamPolicy")
        if isinstance(stream, io.TextIOBase) and policy is None:
            raise UnsupportedFeatureError(
                "decoded text input requires an explicit TextStreamPolicy"
            )
        encoding = getattr(stream, "encoding", None)
        if (
            policy is not None
            and encoding is not None
            and codecs.lookup(encoding).name != "iso8859-1"
        ):
            raise UnsupportedFeatureError(
                "text stream encoding disagrees with its Latin-1 policy"
            )
        self.stream: Any = stream
        self.text = policy is not None
        seekable = getattr(stream, "seekable", None)
        self.seekable = seekable() if seekable is not None else False
        if type(self.seekable) is not bool:
            raise TypeError("seekable() must return bool")
        self._expected = None
        self._units = 0
        if self.seekable:
            if not callable(getattr(stream, "seek", None)) or not callable(
                getattr(stream, "tell", None)
            ):
                raise TypeError("a seekable stream must provide seek and tell")
            self._expected = self._tell()
        self.origin = self._checkpoint()
        self.boundary = self.origin
        self._pending: tuple[str, _Checkpoint, _Checkpoint] | None = None

    def _tell(self) -> StreamCookie:
        cookie = self.stream.tell()
        if type(cookie) not in (int, str, bytes):
            raise TypeError("stream positions must be integer, string or bytes cookies")
        if not self.text and (type(cookie) is not int or cookie < 0):
            raise TypeError("binary stream positions must be nonnegative byte offsets")
        return cast(StreamCookie, cookie)

    def _checkpoint(self) -> _Checkpoint:
        return (
            _Checkpoint(cookie=self._expected, units=self._units)
            if self.text
            else _Checkpoint(offset=cast(int | None, self._expected), units=self._units)
        )

    def check_position(self) -> None:
        if getattr(self.stream, "closed", False):
            raise ReaderStateError(
                "the attached stream was closed outside its connection"
            )
        if self.seekable and self._tell() != self._expected:
            raise ReaderStateError(
                "the attached stream moved; explicitly resynchronize the source"
            )

    def unit(self) -> tuple[str, _Checkpoint, _Checkpoint]:
        if self._pending is not None:
            result = self._pending
            self._pending = None
            self.boundary = result[2]
            self._units = result[2].units
            return result
        before = self.boundary
        value = self.stream.read(1)
        if self.seekable:
            self._expected = self._tell()
        if self.text:
            if type(value) is not str or len(value) > 1:
                raise TypeError(
                    "a text stream must return at most one string unit from read(1)"
                )
        else:
            if type(value) is not bytes or len(value) > 1:
                raise TypeError(
                    "a binary stream must return at most one byte from read(1)"
                )
            value = value.decode("latin-1")
        self._units += len(value)
        after = self._checkpoint()
        self.boundary = after
        return value, before, after

    def pushback(self, item: tuple[str, _Checkpoint, _Checkpoint]) -> None:
        if self._pending is not None:
            raise ReaderStateError("only one unit of record lookahead is permitted")
        self._pending = item
        self.boundary = item[1]
        self._units = item[1].units

    def read_bytes(self, count: int) -> bytes:
        if self.text or self._pending is not None:
            raise ReaderStateError(
                "block byte input requires an unbuffered binary adapter"
            )
        if type(count) is not int or count < 0:
            raise ValueError("byte count must be a nonnegative integer")
        if not count:
            return b""
        self.check_position()
        value = self.stream.read(count)
        if self.seekable:
            self._expected = self._tell()
        if type(value) is not bytes or len(value) > count:
            raise TypeError("a binary stream must return at most the requested bytes")
        self._units += len(value)
        self.boundary = self._checkpoint()
        return value

    def seek_bytes(self, offset: int) -> None:
        if self.text or not self.seekable:
            raise UnsupportedFeatureError(
                "byte positioning requires a seekable binary adapter"
            )
        if type(offset) is not int or offset < cast(int, self.origin.offset):
            raise ValueError("byte position precedes the connected view")
        self.restore(
            _Checkpoint(offset=offset, units=offset - cast(int, self.origin.offset))
        )

    def skip_bytes(self, count: int) -> None:
        if self.text or self._pending is not None:
            raise ReaderStateError(
                "byte skipping requires an unbuffered binary adapter"
            )
        if type(count) is not int or count < 0:
            raise ValueError("byte count must be a nonnegative integer")
        self.check_position()
        if self.seekable:
            self.seek_bytes(cast(int, self._expected) + count)
            return
        while count:
            data = self.read_bytes(min(count, 65536))
            if not data:
                raise OSError(
                    "end of forward-only stream while skipping an unformatted record"
                )
            count -= len(data)

    def rewind(self) -> None:
        self.restore(self.origin)

    def restore(self, checkpoint: _Checkpoint) -> None:
        cookie = checkpoint.cookie if self.text else checkpoint.offset
        # This is an exact tell() result; never an adjusted cookie.
        self.stream.seek(cookie, 0)
        self._expected = self._tell()
        if not self.text and self._expected != cookie:
            raise OSError("stream did not restore its original checkpoint")
        self._units = checkpoint.units
        self.boundary = self._checkpoint()
        self._pending = None
