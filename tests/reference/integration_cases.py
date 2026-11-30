"""Mixed-engine sequences and GNU A-to-real storage witnesses."""

import struct
from io import BytesIO
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROGRAM = ROOT / "tests/reference/programs/integration.f90"


def legacy_cases():
    cases = []
    for kind, operation in ((4, "singles"), (8, "doubles")):
        for source in ("external", "scalar"):
            texts = ["ABCDEFGH123", "AB", ""]
            for bits in (
                ["7F800001", "FFC00003"]
                if kind == 4
                else ["7FF0000000000001", "FFF8000000000003"]
            ):
                texts.append(bytes.fromhex(bits)[::-1].decode("latin-1"))
            for width in (None, 2, 4, 8, 11):
                for index, text in enumerate(texts):
                    cases.append(
                        dict(
                            id=f"a_real_{kind}_{source}_{width}_{index}",
                            operation=operation,
                            format="(A" + (str(width) if width else "") + ")",
                            count=1,
                            source=source,
                            data=text + "\nNEXT\n" if source == "external" else text,
                            records=None,
                            decimal="POINT",
                            blank="NULL",
                            pad="YES",
                            rounding="PROCESSOR_DEFINED",
                            post="none",
                        )
                    )
    return cases


def legacy_observation(case, *, profile=None):
    from fortranread import Character, FortranReader, IOCondition, Real

    reader = (
        FortranReader.internal(case["data"], profile=profile)
        if case["source"] == "scalar"
        else FortranReader.from_stream(
            BytesIO(case["data"].encode("latin-1")), profile=profile
        )
    )
    with reader:
        first = reader.read_result(
            Real(4 if case["operation"] == "singles" else 8), format=case["format"]
        )
        observed = {"first_condition": first.condition.value}
        if first.condition is IOCondition.OK:
            observed["value_1"] = first.destinations[0].real.bits
        after = reader.read_result(Character(6), format="(A6)")
        observed["next_condition"] = after.condition.value
        if after.condition is IOCondition.OK:
            observed["next_hex"] = (
                "hex:" + after.values[0].encode("latin-1").hex().upper()
            )
    return observed


def binary_records(*records):
    return b"".join(
        struct.pack("<i", len(data)) + data + struct.pack("<i", len(data))
        for data in records
    )


def integration_observation(*, profile=None):
    from fortranread import Character, FortranReader, Integer, IOCondition, Real

    observed = {}

    def read(reader, label, *types, format="*", names=()):
        result = reader.read_result(*types, format=format)
        observed[label] = result.condition.value
        if result.condition is IOCondition.OK:
            for name, destination in zip(names, result.destinations):
                family = destination.type.family
                observed[name] = (
                    destination.real.bits
                    if family == "real"
                    else (
                        "hex:" + destination.value.encode("latin-1").hex().upper()
                        if family == "character"
                        else str(destination.value)
                    )
                )
        return result

    with FortranReader.from_stream(
        BytesIO(b"2 1.25 extra\n0042\n0012  2.50\n7 8\n"), profile=profile
    ) as reader:
        read(reader, "mixed.list", Integer(), Real(8), names=("mixed.n", "mixed.x"))
        read(
            reader, "mixed.explicit", Integer(), format="(I4)", names=("mixed.answer",)
        )
        buffer = read(reader, "mixed.character", Character(12), format="(A)").values[0]
        with FortranReader.internal(buffer, profile=profile) as internal:
            read(
                internal,
                "mixed.internal",
                Integer(),
                Real(8),
                format="(I4,F6.2)",
                names=("mixed.internal_n", "mixed.internal_x"),
            )
        read(
            reader,
            "mixed.final",
            Integer(),
            Integer(),
            names=("mixed.final_n", "mixed.final_m"),
        )
        read(reader, "mixed.eof", Integer())
        reader.backspace()
        reader.backspace()
        result = read(
            reader, "mixed.backspace", Integer(), Integer(), format="(I1,1X,I1)"
        )
        observed["mixed.backspace_m"] = str(result.values[1])
    with FortranReader.from_stream(BytesIO(b"bad\n2.50\n"), profile=profile) as reader:
        read(reader, "text.failure", Integer())
        reader.rewind()
        read(
            reader, "text.recovered", Character(3), format="(A3)", names=("text.word",)
        )
        read(reader, "text.following", Real(8), format="(F4.2)", names=("text.x",))
    data = binary_records(struct.pack("<i", 11), struct.pack("<ii", 22, 33))
    with FortranReader.from_stream(
        BytesIO(data), profile=profile, form="unformatted"
    ) as reader:
        read(reader, "binary.failure", Integer(), Integer(), format=None)
        reader.rewind()
        read(reader, "binary.recovered", Integer(), format=None, names=("binary.n",))
        read(
            reader,
            "binary.partial",
            Integer(),
            format=None,
            names=("binary.partial_n",),
        )
        read(reader, "binary.eof", Integer(), format=None)
        reader.backspace()
        reader.backspace()
        result = read(reader, "binary.backspace", Integer(), Integer(), format=None)
        observed["binary.backspace_m"] = str(result.values[1])
    return observed
