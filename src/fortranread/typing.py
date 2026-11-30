"""Public annotations for values and caller-supplied blocking streams.

These describe Python carriers, not Fortran destination declarations. Runtime
validation still checks kinds, exact initial representations and stream modes.
"""

from typing import Literal, Protocol, TypeAlias

from ._complex import ComplexValue
from ._real import RealNaN
from ._sentinels import _Marker

StateMarker: TypeAlias = Literal[_Marker.UNCHANGED, _Marker.UNDEFINED]
_DefinedValue: TypeAlias = int | float | bool | str | RealNaN | ComplexValue
ScalarValue: TypeAlias = int | float | bool | str | RealNaN | ComplexValue | StateMarker
ReadValue: TypeAlias = ScalarValue | tuple["ReadValue", ...]
InitialValue: TypeAlias = (
    ScalarValue | list["InitialValue"] | tuple["InitialValue", ...]
)
StreamCookie: TypeAlias = int | str | bytes


class BinaryStream(Protocol):
    """Structural interface for a binary input stream's read operation.

    Implement read(size) returning bytes. Forward-only streams are supported;
    seek and tell are optional and enable positioning when available. A connection
    requires exclusive access to its stream until it is closed or resynchronized.
    Passing a stream transfers ownership only when owned=True is requested.
    """

    def read(self, size: int, /) -> bytes:
        """Read up to size bytes, or the remaining input when size is negative.

        Parameters
        ----------
        size : int
            Maximum number of bytes to read; a negative value requests all remaining
            bytes.

        Returns
        -------
        bytes
            Available input, using b"" for end of input. Short reads are allowed.
        """
        ...


class TextStream(Protocol):
    """Structural interface for an already decoded text input stream.

    Implement read(size) returning str. Attachment also requires an explicit
    TextStreamPolicy certifying Latin-1 decoding without newline translation.
    Optional seek and tell methods enable positioning; their cookies are opaque.
    The connection requires exclusive access until close or resynchronization.
    """

    def read(self, size: int, /) -> str:
        """Read up to size characters, or the remaining input when size is negative.

        Parameters
        ----------
        size : int
            Maximum number of characters to read; a negative value requests all
            remaining characters.

        Returns
        -------
        str
            Available input, using an empty string for end of input. Short reads are
            allowed.
        """
        ...
