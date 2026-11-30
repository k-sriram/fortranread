"""Read the original compiler-verified binary records without a compiler."""

from io import BytesIO

from fortranread import (
    BinaryConverter,
    FortranReader,
    Integer,
    IOCondition,
    Real,
    RealNaN,
)


def main():
    # The named compiler wrote INTEGER(4) values [1,2,3], then [-7].
    data = bytes.fromhex(
        "0c0000000100000002000000030000000c00000004000000f9ffffff04000000"
    )
    with FortranReader.from_stream(BytesIO(data), form="unformatted") as reader:
        assert reader.read(Integer(), format=None) == (1,)
        assert reader.read(Integer(), format=None) == (-7,)
        assert reader.read_result(Integer(), format=None).condition is IOCondition.EOF
        reader.rewind()
        assert reader.read_array(Integer(), count=3, format=None) == (1, 2, 3)
        reader.backspace()
        assert reader.read_array(Integer(), count=2, format=None) == (1, 2)
        assert reader.read(Integer(), format=None) == (-7,)

    decoded = BinaryConverter(Real()).convert(bytes.fromhex("0100807f"))
    assert decoded.value == RealNaN("7F800001")
    assert decoded.value.signaling and decoded.value.payload == 1
    assert decoded.real.bits == "7F800001" and decoded.real.rounding is None
    print(
        "Binary records, partial reads, positioning and exact NaN representations verified."
    )


if __name__ == "__main__":
    main()
