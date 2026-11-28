"""Typed Fortran sequential input, record sources, positioning and conversion."""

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
from ._complex import ComplexInfo, ComplexValue
from .types import Complex, Character, DestinationType, DoublePrecision, Integer, Logical, Real, ResolvedType
from .typing import BinaryStream, InitialValue, ReadValue, ScalarValue, StateMarker, StreamCookie, TextStream
from .conversion import (
    ConversionContext, ConversionResult, RealClass, RealInfo, RoundingMode,
    TextConverter, convert_text, round_decimal,
)
from .reader import FortranReader
from .formats import Format
from .binary import BinaryConverter
from .unformatted import UnformattedEvent, UnformattedSource
from ._real import RealNaN

__version__ = "0.1.0.dev0"

__all__ = [
    "FortranReader", "Format", "UNCHANGED", "UNDEFINED", "Integer", "Real", "DoublePrecision", "Logical",
    "Complex", "ComplexValue", "ComplexInfo", "Character", "DestinationType", "ResolvedType", "ProcessorProfile", "DEFAULT_PROFILE",
    "ScalarValue", "ReadValue", "InitialValue", "StateMarker", "StreamCookie", "BinaryStream", "TextStream",
    "Field", "Repeat", "ReadPlan", "ReadContext", "PlanExecution", "PlanProgress",
    "PendingDestination", "IOCondition", "DefinitionState", "AssignmentState",
    "DestinationPath", "DestinationResult", "GroupResult", "Diagnostic", "ReadResult",
    "FilePosition", "PositionKnowledge", "EndfileState", "ReaderLifecycle", "ReaderState",
    "FortranReadError", "EndOfFileError", "EndOfRecordError", "InputError",
    "UnsupportedFeatureError", "ReaderStateError", "ReadPlanError",
    "FormattedSource", "SourceRecord", "RecordEvent", "SourceCapabilities",
    "TextStreamPolicy", "ConnectionModes",
    "ConversionContext", "ConversionResult", "RealClass", "RealInfo",
    "RoundingMode", "TextConverter", "convert_text", "round_decimal",
    "RealNaN", "BinaryConverter", "UnformattedSource", "UnformattedEvent",
]
