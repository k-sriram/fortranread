"""Identity-stable markers for destination state."""

from enum import Enum


class _Marker(Enum):
    UNCHANGED = "UNCHANGED"
    UNDEFINED = "UNDEFINED"
    INHERIT = "INHERIT"

    def __repr__(self) -> str:
        return self.value

    def __bool__(self) -> bool:
        raise TypeError(f"{self.value} has no truth value")


UNCHANGED = _Marker.UNCHANGED
UNDEFINED = _Marker.UNDEFINED
INHERIT = _Marker.INHERIT


def is_marker(value: object) -> bool:
    return value is UNCHANGED or value is UNDEFINED
