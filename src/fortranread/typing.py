"""Public annotations for values and caller-supplied blocking streams.

These describe Python carriers, not Fortran destination declarations. Runtime
validation still checks kinds, exact initial representations and stream modes.
"""

from typing import Literal, Protocol, TypeAlias

from ._real import RealNaN
from ._complex import ComplexValue
from ._sentinels import _Marker


StateMarker: TypeAlias = Literal[_Marker.UNCHANGED, _Marker.UNDEFINED]
ScalarValue: TypeAlias = int | float | bool | str | RealNaN | ComplexValue | StateMarker
ReadValue: TypeAlias = ScalarValue | tuple["ReadValue", ...]
InitialValue: TypeAlias = ScalarValue | list["InitialValue"] | tuple["InitialValue", ...]
StreamCookie: TypeAlias = int | str | bytes


class BinaryStream(Protocol):
    """Minimum binary input: blocking read(size) returns bytes, including b'' at EOF."""

    def read(self, size: int, /) -> bytes: ...


class TextStream(Protocol):
    """Minimum decoded input; attaching it also requires TextStreamPolicy."""

    def read(self, size: int, /) -> str: ...
