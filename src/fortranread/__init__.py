"""Typed Fortran sequential input, record sources, positioning and conversion."""

from ._complex import ComplexInfo, ComplexValue
from ._real import RealNaN
from ._sentinels import UNCHANGED, UNDEFINED
from .binary import BinaryConverter
from .conversion import (
    ConversionContext,
    ConversionResult,
    RealClass,
    RealInfo,
    RoundingMode,
    TextConverter,
    convert_text,
    round_decimal,
)
from .errors import (
    EndOfFileError,
    EndOfRecordError,
    FortranReadError,
    InputError,
    ReaderStateError,
    ReadPlanError,
    UnsupportedFeatureError,
)
from .formats import Format
from .plans import (
    Field,
    PendingDestination,
    PlanExecution,
    PlanProgress,
    ReadContext,
    ReadPlan,
    Repeat,
)
from .profiles import DEFAULT_PROFILE, ProcessorProfile
from .reader import FortranReader
from .results import (
    AssignmentState,
    DefinitionState,
    DestinationPath,
    DestinationResult,
    Diagnostic,
    GroupResult,
    IOCondition,
    ReadResult,
)
from .sources import (
    ConnectionModes,
    FormattedSource,
    RecordEvent,
    SourceCapabilities,
    SourceRecord,
    TextStreamPolicy,
)
from .state import (
    EndfileState,
    FilePosition,
    PositionKnowledge,
    ReaderLifecycle,
    ReaderState,
)
from .types import (
    Character,
    Complex,
    DestinationType,
    DoublePrecision,
    Integer,
    Logical,
    Real,
    ResolvedType,
)
from .typing import (
    BinaryStream,
    InitialValue,
    ReadValue,
    ScalarValue,
    StateMarker,
    StreamCookie,
    TextStream,
)
from .unformatted import UnformattedEvent, UnformattedSource

__version__ = "0.1.0.dev0"

__all__ = [
    "FortranReader",
    "Format",
    "UNCHANGED",
    "UNDEFINED",
    "Integer",
    "Real",
    "DoublePrecision",
    "Logical",
    "Complex",
    "ComplexValue",
    "ComplexInfo",
    "Character",
    "DestinationType",
    "ResolvedType",
    "ProcessorProfile",
    "DEFAULT_PROFILE",
    "ScalarValue",
    "ReadValue",
    "InitialValue",
    "StateMarker",
    "StreamCookie",
    "BinaryStream",
    "TextStream",
    "Field",
    "Repeat",
    "ReadPlan",
    "ReadContext",
    "PlanExecution",
    "PlanProgress",
    "PendingDestination",
    "IOCondition",
    "DefinitionState",
    "AssignmentState",
    "DestinationPath",
    "DestinationResult",
    "GroupResult",
    "Diagnostic",
    "ReadResult",
    "FilePosition",
    "PositionKnowledge",
    "EndfileState",
    "ReaderLifecycle",
    "ReaderState",
    "FortranReadError",
    "EndOfFileError",
    "EndOfRecordError",
    "InputError",
    "UnsupportedFeatureError",
    "ReaderStateError",
    "ReadPlanError",
    "FormattedSource",
    "SourceRecord",
    "RecordEvent",
    "SourceCapabilities",
    "TextStreamPolicy",
    "ConnectionModes",
    "ConversionContext",
    "ConversionResult",
    "RealClass",
    "RealInfo",
    "RoundingMode",
    "TextConverter",
    "convert_text",
    "round_decimal",
    "RealNaN",
    "BinaryConverter",
    "UnformattedSource",
    "UnformattedEvent",
]
