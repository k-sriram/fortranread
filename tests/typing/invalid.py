"""Every marked line must fail static checking with its stated error code."""

from fortranread import (
    BinaryConverter, Character, Field, FortranReader, Integer, PlanExecution,
    ReadPlan, ReadValue, Real, Repeat, ScalarValue, TextConverter, UNCHANGED,
)


def rejected(reader: FortranReader, execution: PlanExecution) -> None:
    reader.read(float)  # E: arg-type
    reader.read(Integer(), decimals="COMMA")  # E: call-arg
    reader.read(Integer(), pad=False)  # E: arg-type
    reader.read_array(Integer(), count=1.5)  # E: arg-type
    reader.execute("plan")  # E: arg-type
    Integer(kind="4")  # E: arg-type
    Character(length=1.5)  # E: arg-type
    Field("x", int)  # E: arg-type
    ReadPlan(Integer())  # E: arg-type
    TextConverter(Real()).convert(b"1")  # E: arg-type
    BinaryConverter(Integer()).convert("bytes")  # E: arg-type
    scalar: ScalarValue = [1, 2]  # E: assignment
    result: ReadValue = {"n": 1}  # E: assignment
    reader.read(Integer(), initial=({"n": 1},))  # E: arg-type
    execution.assign(UNCHANGED)  # E: arg-type
    Repeat("x", Integer(), 2, initial=1)  # E: arg-type
    assert scalar is not None and result is not None
