import copy
import pickle
from dataclasses import FrozenInstanceError

import pytest

from fortranread import (
    UNCHANGED,
    UNDEFINED,
    AssignmentState,
    DefinitionState,
    DestinationResult,
    Diagnostic,
    EndfileState,
    EndOfFileError,
    EndOfRecordError,
    FilePosition,
    FortranReadError,
    GroupResult,
    InputError,
    Integer,
    IOCondition,
    PositionKnowledge,
    ReaderLifecycle,
    ReaderState,
    ReaderStateError,
    ReadResult,
)


def test_markers_are_identity_stable_and_not_false_defaults():
    for marker in (UNCHANGED, UNDEFINED):
        assert pickle.loads(pickle.dumps(marker)) is marker
        assert copy.deepcopy(marker) is marker
        with pytest.raises(TypeError):
            bool(marker)


def test_assignment_and_definition_are_independent(profile):
    resolved = Integer().resolve(profile)
    states = (
        DestinationResult(("a",), resolved, 7, AssignmentState.ASSIGNED),
        DestinationResult(("b",), resolved, 7),
        DestinationResult(("c",), resolved),
        DestinationResult(("d",), resolved, UNDEFINED),
    )
    result = ReadResult(IOCondition.OK, states)
    assert result.values == (7, 7, UNCHANGED, UNDEFINED)
    assert [item.definition for item in result.destinations] == [
        DefinitionState.DEFINED,
        DefinitionState.DEFINED,
        DefinitionState.UNSPECIFIED,
        DefinitionState.UNDEFINED,
    ]
    assert states[0].assignment is AssignmentState.ASSIGNED
    assert states[1].assignment is AssignmentState.UNCHANGED
    with pytest.raises(ValueError):
        DestinationResult(("a",), resolved, UNCHANGED, AssignmentState.ASSIGNED)
    with pytest.raises(ValueError):
        DestinationResult(("a",), resolved, 1, AssignmentState.INDETERMINATE)
    with pytest.raises(FrozenInstanceError):
        states[0].value = 0


def test_shapes_and_scalar_paths(profile):
    resolved = Integer().resolve(profile)
    result = ReadResult(
        IOCondition.OK,
        (
            GroupResult(
                ("rows",),
                (
                    GroupResult(
                        ("rows", 0), (DestinationResult(("rows", 0, "x"), resolved, 3),)
                    ),
                ),
            ),
            GroupResult(("later",)),
            GroupResult(("empty",), ()),
        ),
    )
    assert result.values == (((3,),), UNCHANGED, ())
    assert [item.path for item in result.destinations] == [("rows", 0, "x")]
    assert [item.path for item in result.unexpanded_groups] == [("later",)]
    with pytest.raises(ValueError):
        GroupResult(("rows",), (DestinationResult(("wrong",), resolved),))
    with pytest.raises(ValueError):
        ReadResult(IOCondition.OK, (GroupResult(("x",)), GroupResult(("x",))))


@pytest.mark.parametrize(
    "condition,exception",
    [
        (IOCondition.EOF, EndOfFileError),
        (IOCondition.EOR, EndOfRecordError),
        (IOCondition.ERROR, InputError),
    ],
)
def test_condition_exceptions_carry_the_same_result(condition, exception):
    position = (
        FilePosition.indeterminate()
        if condition is IOCondition.ERROR
        else FilePosition()
    )
    result = ReadResult(
        condition, position=position, diagnostic=Diagnostic("condition")
    )
    with pytest.raises(exception) as caught:
        result.raise_for_condition()
    assert isinstance(caught.value, FortranReadError)
    assert caught.value.result is result
    assert str(caught.value) == "condition"
    assert ReadResult(IOCondition.OK).raise_for_condition() is None


def test_error_destinations_and_position_must_not_look_successful(profile):
    scalar = DestinationResult(("n",), Integer().resolve(profile), 1)
    for condition in (IOCondition.EOF, IOCondition.ERROR):
        with pytest.raises(ValueError, match="undefined"):
            ReadResult(condition, (scalar,), FilePosition.indeterminate())
        with pytest.raises(ValueError, match="unexpanded"):
            ReadResult(condition, (GroupResult(("x",)),), FilePosition.indeterminate())
    with pytest.raises(ValueError, match="indeterminate"):
        ReadResult(IOCondition.ERROR)
    known = FilePosition(PositionKnowledge.KNOWN, record=2, column=4)
    diagnostic = Diagnostic("bad input", position=known, excerpt="x" * 1000)
    result = ReadResult(
        IOCondition.ERROR, position=FilePosition.indeterminate(), diagnostic=diagnostic
    )
    assert len(result.diagnostic.excerpt) == 256
    assert result.diagnostic.position is known
    assert result.position.record is None


@pytest.mark.parametrize(
    "kwargs",
    [
        {"record": 1},
        {"knowledge": PositionKnowledge.KNOWN},
        {"knowledge": PositionKnowledge.KNOWN, "record": 0},
        {"knowledge": PositionKnowledge.KNOWN, "column": 1},
        {"knowledge": PositionKnowledge.KNOWN, "byte_offset": True},
        {"knowledge": PositionKnowledge.INDETERMINATE, "endfile": EndfileState.AT},
    ],
)
def test_invalid_position_snapshots(kwargs):
    with pytest.raises(ValueError):
        FilePosition(**kwargs)


def test_opaque_cookies_and_lifecycle_transitions():
    known = FilePosition(
        PositionKnowledge.KNOWN,
        record=1,
        cookie="opaque-cookie",
        endfile=EndfileState.BEFORE,
    )
    ready = ReaderState(position=known)
    executing = ready.begin()
    assert ready.lifecycle is ReaderLifecycle.READY
    assert executing.complete(known).lifecycle is ReaderLifecycle.READY
    with pytest.raises(ReaderStateError):
        executing.begin()
    with pytest.raises(ReaderStateError):
        executing.close()
    recovery = executing.abort()
    assert recovery.lifecycle is ReaderLifecycle.RECOVERY_REQUIRED
    with pytest.raises(ReaderStateError):
        recovery.begin()
    with pytest.raises(ReaderStateError):
        recovery.recover(FilePosition())
    assert recovery.recover(known).begin().lifecycle is ReaderLifecycle.EXECUTING
    assert (
        executing.complete(FilePosition.indeterminate()).lifecycle
        is ReaderLifecycle.RECOVERY_REQUIRED
    )
    closed = ready.close()
    assert closed.close() == closed
    with pytest.raises(ReaderStateError):
        closed.begin()
    with pytest.raises(ReaderStateError):
        closed.recover(known)


def test_real_metadata_belongs_to_an_assigned_matching_representation(profile):
    from fortranread import Real, TextConverter

    resolved = Real().resolve(profile)
    converted = TextConverter(resolved).convert("0.1")
    result = DestinationResult(
        ("x",), resolved, converted.value, AssignmentState.ASSIGNED, converted.real
    )
    assert result.real.bits == "3DCCCCCD"
    with pytest.raises(ValueError):
        DestinationResult(
            ("x",), resolved, 1.0, AssignmentState.ASSIGNED, converted.real
        )
    with pytest.raises(ValueError):
        DestinationResult(("x",), resolved, converted.value, real=converted.real)
    with pytest.raises(ValueError):
        DestinationResult(
            ("x",),
            Integer().resolve(profile),
            1,
            AssignmentState.ASSIGNED,
            converted.real,
        )
    with pytest.raises(TypeError):
        DestinationResult(("x",), resolved, 1.0, AssignmentState.ASSIGNED, "metadata")
