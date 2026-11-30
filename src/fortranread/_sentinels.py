"""Identity-stable markers for destination state."""

from enum import Enum
from typing import Final, Literal


class _Marker(Enum):
    UNCHANGED = "UNCHANGED"
    UNDEFINED = "UNDEFINED"
    INHERIT = "INHERIT"

    def __repr__(self) -> str:
        return self.value

    def __bool__(self) -> bool:
        raise TypeError(f"{self.value} has no truth value")


UNCHANGED: Final[Literal[_Marker.UNCHANGED]] = _Marker.UNCHANGED
UNDEFINED: Final[Literal[_Marker.UNDEFINED]] = _Marker.UNDEFINED
INHERIT: Final[Literal[_Marker.INHERIT]] = _Marker.INHERIT


def is_marker(value: object) -> bool:
    """Return whether value is exactly UNCHANGED or UNDEFINED."""
    return value is UNCHANGED or value is UNDEFINED
