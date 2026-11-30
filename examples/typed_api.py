"""A compiler-free example checked as a strict, typed library consumer."""

from io import BytesIO
from typing import assert_type, cast

from fortranread import (
    UNDEFINED,
    Character,
    ConversionResult,
    Field,
    Format,
    FortranReader,
    Integer,
    IOCondition,
    Logical,
    ReadContext,
    ReadPlan,
    ReadResult,
    ReadValue,
    Real,
    Repeat,
    ScalarValue,
    convert_text,
)


def sample_count(context: ReadContext) -> int:
    # This plan declares n as an integer. Dynamic field names need a narrowing
    # annotation; the library still checks definition and count validity.
    return cast(int, context["n"])


def main() -> None:
    plan = ReadPlan(Field("n", Integer()), Repeat("samples", Real(8), sample_count))
    with FortranReader.internal("2 1.25 2.5") as reader:
        result = reader.execute(plan)
        assert_type(result, ReadResult)
        assert_type(result.values, tuple[ReadValue, ...])
        assert result.values == (2, (1.25, 2.5))
        assert_type(result.destinations[0].value, ScalarValue)

    with FortranReader.from_stream(BytesIO(b"T1.25\nNEXT\n")) as reader:
        values = reader.read(Logical(), Real(8), format=Format("(L1,F4.2)"))
        assert_type(values, tuple[ReadValue, ...])
        assert values == (True, 1.25)
        assert reader.read(Character(4), format="(A)") == ("NEXT",)
        failed = reader.read_result(Integer())
        assert failed.condition is IOCondition.EOF and failed.values == (UNDEFINED,)

    conversion = convert_text("1D0", Real(8))
    assert_type(conversion, ConversionResult)
    assert conversion.real is not None
    assert conversion.real.bits == "3FF0000000000000"
    print(
        "Typed declarations, dependent plans, results and exact real metadata verified."
    )


if __name__ == "__main__":
    main()
