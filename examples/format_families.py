"""Compose logical, real and general editing with scale and position controls."""

from io import BytesIO

from fortranread import Character, Format, FortranReader, Integer, Logical, Real


def main():
    layout = Format("(L1,1PD4.2,0P,ES4.2,EN4.2,G2.0,G6.0)")
    with FortranReader.internal("T1.252.003.0012abcdef") as reader:
        values = reader.read(
            Logical(1),
            Real(8),
            Real(8),
            Real(8),
            Integer(),
            Character(4),
            format=layout,
        )
        assert values == (True, 0.125, 2.0, 3.0, 12, "cdef")
        # Scale is local to a read, including when a Format instance is reused.
        assert reader.read(Character(1), Real(8), format="(A1,F4.2)") == ("T", 1.25)

    with FortranReader.from_stream(BytesIO(b"12345\nNEXT\n")) as reader:
        assert reader.read_array(
            Integer(), count=3, format="(T3,I1,TL3,I1,TR2,I1,:,/)"
        ) == (3, 1, 4)
        # Colon stops the trailing slash once the effective input list is empty.
        assert reader.read(Character(4), format="(A)") == ("NEXT",)

    with FortranReader.internal("1251E2") as reader:
        # An explicit exponent suppresses P scaling; implied digits still apply.
        assert reader.read(Real(8), Real(8), format="(1P,2G3.1)") == (1.25, 10.0)
    print("Logical, D/ES/EN/G, scale, column positioning and colon editing verified.")


if __name__ == "__main__":
    main()
