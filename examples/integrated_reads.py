"""Compose input styles, internal numeric reads and explicit error recovery."""

from io import BytesIO

from fortranread import Character, FortranReader, Integer, IOCondition, Real

with FortranReader.from_stream(BytesIO(b"2 1.25 extra\n0042\n0012  2.50\n")) as reader:
    assert reader.read(Integer(), Real(8)) == (2, 1.25)
    assert reader.read(Integer(), format="(I4)") == (42,)
    (text,) = reader.read(Character(12), format="(A)")
    with FortranReader.internal(text) as internal:
        assert internal.read(Integer(), Real(8), format="(I4,F6.2)") == (12, 2.5)
    assert reader.read_result(Integer()).condition is IOCondition.EOF

with FortranReader.from_stream(BytesIO(b"bad\n2.50\n")) as reader:
    assert reader.read_result(Integer()).condition is IOCondition.ERROR
    reader.rewind()
    assert reader.read(Character(3), format="(A3)") == ("bad",)
    assert reader.read(Real(8), format="(F4.2)") == (2.5,)

print("Mixed input styles, internal numeric parsing and legal recovery verified.")
