"""Execute complete typed reads with no compiler or third-party dependency."""

from io import BytesIO

from fortranread import (
    UNCHANGED,
    Character,
    Field,
    FortranReader,
    Integer,
    IOCondition,
    ReadPlan,
    Real,
    Repeat,
)


def main():
    stream = BytesIO(b"1,,3 unread 'bad\n2 1D0 2D0\n3*'ABCD'\n")
    with FortranReader.from_stream(stream) as reader:
        assert reader.read(Integer(), Integer(), Integer(), initial=(0, 20, 0)) == (
            1,
            20,
            3,
        )
        plan = ReadPlan(
            Field("n", Integer()), Repeat("samples", Real(8), lambda c: c["n"])
        )
        result = reader.execute(plan)
        assert result.values == (2, (1.0, 2.0))
        assert result.destinations[1].real.bits == "3FF0000000000000"
        assert reader.read(Character(3), Character(6), Character(1)) == (
            "ABC",
            "ABCD  ",
            "A",
        )
        assert reader.read_result(Integer()).condition is IOCondition.EOF
        reader.rewind()
        assert reader.read_array(Integer(), count=3) == (1, UNCHANGED, 3)
    assert not stream.closed

    with FortranReader.internal(("'A ", "B' ")) as reader:
        assert reader.read(Character(5)) == ("A B  ",)
        assert reader.read(Character(3)) == ("A B",)  # Each internal READ restarts.
    print("List-directed statements, dependent plans, metadata and recovery verified.")


if __name__ == "__main__":
    main()
