"""Complex values, component metadata and shared plans without a compiler."""

import struct
from io import BytesIO
from typing import cast

from fortranread import (
    Character,
    Complex,
    ComplexValue,
    Field,
    Format,
    FortranReader,
    Integer,
    ReadPlan,
    RealNaN,
    Repeat,
)


def main() -> None:
    plan = ReadPlan(
        Field("n", Integer()),
        Repeat("z", Complex(8), lambda context: cast(int, context["n"])),
    )
    with FortranReader.internal("2 (1.25,-2.5) (3.5,4.0)") as reader:
        result = reader.execute(plan)
        assert result.values == (2, (ComplexValue(1.25, -2.5), ComplexValue(3.5, 4.0)))
        metadata = result.destinations[1].complex
        assert metadata is not None
        assert (metadata.real.bits, metadata.imag.bits) == (
            "3FF4000000000000",
            "C004000000000000",
        )

    layout = Format("(1P,F4.1,0P,EN4.1,:,/)")
    with FortranReader.from_stream(BytesIO(b"1.252.50\nNEXT\n")) as reader:
        assert reader.read(Complex(8), format=layout) == (ComplexValue(0.125, 2.5),)
        assert reader.read(Character(4), format="(A)") == ("NEXT",)

    # The named GNU profile uses little-endian components and four-byte markers.
    # This complex(kind=4) has a signaling NaN real part and negative-zero imaginary part.
    payload = bytes.fromhex("4523A17F00000080")
    marker = struct.pack("<i", len(payload))
    with FortranReader.from_stream(
        BytesIO(marker + payload + marker), form="unformatted"
    ) as reader:
        result = reader.read_result(Complex(), format=None)
        stored = result.values[0]
        assert isinstance(stored, ComplexValue)
        assert isinstance(stored.real, RealNaN) and stored.real.signaling
        assert result.destinations[0].complex is not None
        assert result.destinations[0].complex.real.rounding is None
        assert result.destinations[0].complex.imag.bits == "80000000"
    print(
        "Complex plans, two-edit formatting and exact binary component storage verified."
    )


if __name__ == "__main__":
    main()
