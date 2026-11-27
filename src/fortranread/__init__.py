"""Shared contracts for Fortran input compatibility.

Shared contracts and sequential formatted record sources are available.
Input engines and the FortranReader facade follow in subsequent milestones.
"""

from ._sentinels import UNCHANGED, UNDEFINED
from .errors import (
    EndOfFileError, EndOfRecordError, FortranReadError, InputError,
    ReadPlanError, ReaderStateError, UnsupportedFeatureError,
)
from .plans import Field, PendingDestination, PlanExecution, PlanProgress, ReadContext, ReadPlan, Repeat
from .profiles import DEFAULT_PROFILE, ProcessorProfile
from .results import (
    AssignmentState, DefinitionState, DestinationPath, DestinationResult,
    Diagnostic, GroupResult, IOCondition, ReadResult,
)
from .state import EndfileState, FilePosition, PositionKnowledge, ReaderLifecycle, ReaderState
from .sources import (
    ConnectionModes, FormattedSource, RecordEvent, SourceCapabilities, SourceRecord, TextStreamPolicy,
)
from .types import Character, DoublePrecision, Integer, Logical, Real, ResolvedType

__version__ = "0.1.0.dev0"

__all__ = [
    "UNCHANGED", "UNDEFINED", "Integer", "Real", "DoublePrecision", "Logical",
    "Character", "ResolvedType", "ProcessorProfile", "DEFAULT_PROFILE",
    "Field", "Repeat", "ReadPlan", "ReadContext", "PlanExecution", "PlanProgress",
    "PendingDestination", "IOCondition", "DefinitionState", "AssignmentState",
    "DestinationPath", "DestinationResult", "GroupResult", "Diagnostic", "ReadResult",
    "FilePosition", "PositionKnowledge", "EndfileState", "ReaderLifecycle", "ReaderState",
    "FortranReadError", "EndOfFileError", "EndOfRecordError", "InputError",
    "UnsupportedFeatureError", "ReaderStateError", "ReadPlanError",
    "FormattedSource", "SourceRecord", "RecordEvent", "SourceCapabilities",
    "TextStreamPolicy", "ConnectionModes",
]
