"""Every marked line must fail static checking with its stated error code."""

from fortranread import (
    UNCHANGED,
    BinaryConverter,
    Character,
    Complex,
    ComplexInfo,
    ComplexValue,
    Diagnostic,
    Field,
    FortranReader,
    Integer,
    PlanExecution,
    ReadPlan,
    ReadValue,
    Real,
    RealInfo,
    Repeat,
    ScalarValue,
    TextConverter,
)


def rejected(reader: FortranReader, execution: PlanExecution, info: RealInfo) -> None:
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
    reader.read(complex)  # E: arg-type
    reader.read(Complex(), initial=(1 + 2j,))  # E: arg-type
    Complex(kind="4")  # E: arg-type
    ComplexValue("1", 0.0)  # E: arg-type
    ComplexInfo(real=info, imag=object())  # E: arg-type
    Diagnostic("input", component="imaginary")  # E: arg-type
    execution.assign(ComplexValue(1.0, 2.0), complex=object())  # E: arg-type
    ComplexValue(1.0, 2.0).imag = 3.0  # E: misc
    assert scalar is not None and result is not None
