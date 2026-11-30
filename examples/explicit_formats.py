"""Reuse formats and read internal/external records without a compiler."""

from io import BytesIO

from fortranread import (
    Character,
    Field,
    Format,
    FortranReader,
    Integer,
    ReadPlan,
    Real,
    Repeat,
)


def main():
    layout = Format("(I1,2(1X,I1))")
    with FortranReader.from_stream(BytesIO(b"1 2 3\n 4 5\nNEXT\n")) as reader:
        assert reader.read_array(Integer(), count=5, format=layout) == (1, 2, 3, 4, 5)
        assert reader.read(Character(4), format="(A)") == ("NEXT",)

    plan = ReadPlan(Field("n", Integer()), Repeat("samples", Real(8), lambda c: c["n"]))
    with FortranReader.internal("21.02.0") as reader:
        result = reader.execute(plan, format="(I1,2F3.1)")
        assert result.values == (2, (1.0, 2.0))
        assert result.destinations[1].real.bits == "3FF0000000000000"
        assert reader.execute(plan, format="(I1,2F3.1)").values == result.values

    with FortranReader.internal(("AB", "CD")) as reader:
        assert reader.read_array(Character(2), count=2, format="(A)") == ("AB", "CD")
        assert reader.read(Character(4), format="(A6)", pad="NO") == ("AB  ",)
    print(
        "Explicit formats, nested reversion, dependent plans and internal restart verified."
    )


if __name__ == "__main__":
    main()
