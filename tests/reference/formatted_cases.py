"""Whole-statement explicit formats and a following A6 read."""

import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROGRAM = ROOT / "tests/reference/programs/formatted.f90"
FIXTURE = ROOT / "tests/fixtures/reference/formatted.json"


def cases():
    items = []

    def add(
        name,
        operation,
        format,
        text,
        *,
        count=1,
        source="external",
        decimal="POINT",
        blank="NULL",
        pad="YES",
        rounding="PROCESSOR_DEFINED",
        post="none",
    ):
        records = list(text) if isinstance(text, tuple) else None
        data = "".join(records) if records is not None else text
        items.append(
            dict(
                id=name,
                operation=operation,
                format=format,
                data=data,
                records=records,
                count=count,
                source=source,
                decimal=decimal,
                blank=blank,
                pad=pad,
                rounding=rounding,
                post=post,
            )
        )

    for source in ("external", "scalar"):
        for blank in ("NULL", "ZERO"):
            for pad in ("YES", "NO"):
                for index, text in enumerate(
                    ["", "1", "12", "1 ", " 1", "-1", "+ 1", "1 2 ", "x", "1,2", "1;2"]
                ):
                    data = text + "\nNEXT\n" if source == "external" else text
                    for operation, format in (
                        ("integers", "(I4)"),
                        ("doubles", "(F4.1)"),
                        ("characters", "(A10)"),
                    ):
                        add(
                            f"field_{source}_{blank}_{pad}_{index}_{operation}",
                            operation,
                            format,
                            data,
                            source=source,
                            blank=blank,
                            pad=pad,
                        )
    for index, (operation, format, text, count) in enumerate(
        [
            ("integers", "(I1,I1)", "1", 2),
            ("integers", "(I1,1X,I1)", "1", 2),
            ("integers", "(I1,1X,I1)", "12", 2),
            ("integers", "(I1,2X,I1)", "12", 2),
            ("integers", "(I1,20X,I1)", "1", 2),
            ("integers", "(X,I1)", " 2", 1),
            ("characters", "(A3,A3)", "ABCD", 2),
            ("char0", "(A)", "", 1),
            ("char0", "(A)", "ABC", 1),
            ("char0", "(A4)", "ABC", 1),
            ("integers", "(I4,I1)", "1,2 3", 2),
            ("doubles", "(F4.1,F1.0)", "1,2 3", 2),
            ("integers", "(I4.2)", "0012", 1),
        ]
    ):
        for source in ("external", "scalar"):
            for pad in ("YES", "NO"):
                add(
                    f"position_{index}_{source}_{pad}",
                    operation,
                    format,
                    text + "\nNEXT\n" if source == "external" else text,
                    count=count,
                    source=source,
                    pad=pad,
                )
    for index, (format, count) in enumerate(
        [
            ("()", 0),
            ("(I1)", 0),
            ("(X)", 0),
            ("(20X)", 0),
            ("(/)", 0),
            ("(//)", 0),
            ("(3/)", 0),
            ("(2(/))", 0),
            ("(I1,/)", 1),
            ("(I1,//)", 1),
            ("(I1,/,I1,/)", 1),
            ("(I1,/,I1,/)", 2),
            ("(/,I1)", 0),
            ("(/,I1)", 1),
            ("(I1,20X)", 1),
            ("(I1,20X,I1,/)", 1),
            ("()", 1),
            ("(X)", 1),
            ("(I1,(/))", 2),
        ]
    ):
        for text_index, text in enumerate(["", "1", "1\n", "1\n2\n3\n4\n5\n6\nNEXT\n"]):
            add(f"controls_{index}_{text_index}", "integers", format, text, count=count)
            add(
                f"internal_controls_{index}_{text_index}",
                "integers",
                format,
                text,
                count=count,
                source="scalar",
            )
    for index, (format, text, count) in enumerate(
        [
            ("(2I1)", "12\n34\n56\nNEXT\n", 5),
            ("(I1,2(1X,I1))", "1 2 3\n 4 5\n 6 7\nNEXT\n", 7),
            ("(I1,2(I1,2(I1)),I1)", "12345678\n9012345\nNEXT\n", 15),
            ("(I1,(I1),(I1),I1)", "1234\n56\n78\nNEXT\n", 8),
            ("(I1,2(I1,/))", "12\n3\n4\n5\n6\nNEXT\n", 6),
        ]
    ):
        add(f"reversion_{index}", "integers", format, text, count=count)
    for source in ("external", "scalar"):
        for index, text in enumerate(
            [
                "1234",
                "1.25",
                "1D+0",
                "1E+0",
                "1-00",
                "  -0",
                "NaN ",
                "Inf ",
                "1Q+0",
                "1E0 ",
            ]
        ):
            for edit in ("F", "E"):
                add(
                    f"real_{source}_{index}_{edit}",
                    "doubles",
                    f"({edit}4.2)",
                    text + "\nNEXT\n" if source == "external" else text,
                    source=source,
                )
        add(
            f"exponent_width_{source}",
            "doubles",
            "(E4.2E3)",
            "1D+0\nNEXT\n" if source == "external" else "1D+0",
            source=source,
        )
    for index, (format, text, operation, count) in enumerate(
        [
            ("(A)", "ABCDEFGHIJKLM", "characters", 1),
            ("(A3)", "ABCDEFGHIJKLM", "characters", 1),
            ("(A13)", "ABCDEFGHIJKLM", "characters", 1),
            ("(A,A,A)", "ABCDEFGHIJ", "charsizes", 3),
            ("(3A4)", "ABCDEFGHIJKL", "charsizes", 3),
            ("(A10,1X,A3)", "ABC", "characters", 2),
            ("(A)", "A\0\xff\r\nB", "characters", 1),
        ]
    ):
        for source in ("external", "scalar"):
            add(
                f"characters_{index}_{source}",
                operation,
                format,
                text + "\nNEXT\n" if source == "external" else text,
                count=count,
                source=source,
            )
    for index, (format, text, operation) in enumerate(
        [
            ("(I1,F3.1)", "1123", "i_r"),
            ("(F3.1,I1)", "1234", "r_i"),
            ("(A3,I1)", "ABC4", "c_i"),
            ("(I1,A3)", "4ABC", "i_c"),
            ("(I1,F3.1)", "4ABC", "c_i"),
            ("(F4.1)", "1234", "integers"),
            ("(I4)", "1234", "doubles"),
            ("(I4)", "1234", "characters"),
        ]
    ):
        add(f"mixed_{index}", operation, format, text + "\nNEXT\n")
    for index, (format, text) in enumerate(
        [
            ("(BN,I4,BZ,I4)", "1 2 1 2 "),
            ("(BZ,I4,BN,I4)", "1 2 1 2 "),
            ("(DC,F4.1,DP,F4.1)", "1,2 1.2 "),
            ("(DP,F4.1,DC,F4.1)", "1.2 1,2 "),
        ]
    ):
        add(
            f"inline_modes_{index}",
            "integers" if "I4" in format else "doubles",
            format,
            text + "\nNEXT\n",
            count=2,
        )
    for code in ("RU", "RD", "RZ", "RN", "RC", "RP"):
        add(f"round_{code}", "singles", f"({code},F3.1)", "0.1\nNEXT\n")
    for blank in ("NULL", "ZERO"):
        for decimal in ("POINT", "COMMA"):
            for index, text in enumerate(["1,2;3,4", "1;2;3;4", "1,2,3,4"]):
                for operation, format in (
                    ("integers", "(I4,I4)"),
                    ("doubles", "(F4.1,E4.1)"),
                ):
                    add(
                        f"separator_{operation}_{decimal}_{blank}_{index}",
                        operation,
                        format,
                        text + "\nNEXT\n",
                        count=2,
                        decimal=decimal,
                        blank=blank,
                    )
    for index, (format, text, operation, count) in enumerate(
        [
            ("(I1,I2)", ("110", " 20", " 30", "NX "), "dependent", 1),
            ("(I1,3I2)", ("3102030", "NEXT   "), "dependent", 1),
            ("(I1,2(I1,2I2))", ("221011120", "NEXT     "), "nested", 1),
            ("(I1)", ("1", "2", "3", "N"), "integers", 3),
            ("(A)", ("AB", "CD", "EF"), "characters", 3),
            ("(/,A)", ("AB", "CD", "EF"), "characters", 1),
            ("(//)", ("AB",), "characters", 0),
            ("()", (), "characters", 0),
            ("(X)", (), "characters", 0),
            ("(/)", (), "characters", 0),
            ("(A)", (), "characters", 1),
            ("(I1,I1)", ("", ""), "integers", 2),
        ]
    ):
        for pad in ("YES", "NO"):
            add(
                f"array_{index}_{pad}",
                operation,
                format,
                text,
                count=count,
                source="array",
                pad=pad,
            )
    for index, (format, text) in enumerate(
        [
            ("(I1,3I2)", "3102030\nNEXT\n"),
            ("(I1,2I2)", "21020\nNEXT\n"),
            ("(I1,I2)", "210\n20\nNEXT\n"),
            ("(I1)", "0 unread\nNEXT\n"),
            ("(I1,I2)", "210\n"),
        ]
    ):
        add(f"dependent_{index}", "dependent", format, text)
    for index, (format, text) in enumerate(
        [
            ("(I1,2(I1,2I2))", "221011120\nNEXT\n"),
            ("(I1,2(I1,2I2))", "200120\nNEXT\n"),
            ("(I1,2(I1,2I2))", "0 junk\nNEXT\n"),
        ]
    ):
        add(f"nested_{index}", "nested", format, text)
    for index, (format, text) in enumerate(
        [("(I4)", "bad!\nNEXT\n"), ("(I1,/)", "1\n")]
    ):
        add(f"recovery_{index}", "integers", format, text, post="rewind")
    for source, records in (
        ("scalar", ""),
        ("array", ()),
        ("array", ("",)),
        ("array", ("", "")),
    ):
        for index, (format, count) in enumerate(
            [
                ("()", 0),
                ("(X)", 0),
                ("(/)", 0),
                ("(I1)", 1),
                ("(2I1)", 2),
                ("(I1)", 2),
                ("(I1,/)", 1),
                ("(I1,/,I1)", 2),
            ]
        ):
            for pad in ("YES", "NO"):
                add(
                    f"zero_{source}_{len(records)}_{index}_{pad}",
                    "integers",
                    format,
                    records,
                    count=count,
                    source=source,
                    pad=pad,
                )
    add("dependent_revert_group", "dependent", "(I1,(I2))", "210\n20\nNEXT\n")
    for index, (format, text, count) in enumerate(
        [
            ("(I1,X,I1)", "1", 2),
            ("(I1,20X,I1)", "1", 2),
            ("(I1,X)", "1", 1),
            ("(20X)", "1", 0),
            ("(X,I1)", "1", 1),
            ("(I1,X,I1)", "12", 2),
            ("(X)", "1", 0),
        ]
    ):
        for pad in ("YES", "NO"):
            add(
                f"unterminated_x_{index}_{pad}",
                "integers",
                format,
                text,
                count=count,
                pad=pad,
            )
    return items


def arguments(case, path):
    records = case["records"]
    return (
        case["operation"],
        str(path),
        case["source"],
        str(case["count"]),
        case["decimal"],
        str(len(records[0]) if records else 0),
        str(len(records) if records is not None else 0),
        case["post"],
        case["blank"],
        case["pad"],
        case["rounding"],
        case["format"],
    )


def python_observation(case, transport="binary", reusable=False, *, profile=None):
    from io import BytesIO, TextIOWrapper

    from fortranread import (
        Character,
        DoublePrecision,
        Field,
        Format,
        FortranReader,
        Integer,
        IOCondition,
        Logical,
        ReadPlan,
        Real,
        Repeat,
        TextStreamPolicy,
    )

    stream = BytesIO(case["data"].encode("latin-1"))
    if case["source"] == "external":
        if transport == "text":
            stream = TextIOWrapper(stream, encoding="latin-1", newline="")
            reader = FortranReader.from_stream(
                stream, profile=profile, text_policy=TextStreamPolicy()
            )
        else:
            reader = FortranReader.from_stream(stream, profile=profile)
    else:
        reader = FortranReader.internal(
            case["records"] if case["records"] is not None else case["data"],
            profile=profile,
        )
    operation = case["operation"]
    format = Format(case["format"]) if reusable else case["format"]
    controls = dict(
        format=format,
        decimal=case["decimal"],
        blank=case["blank"],
        pad=case["pad"],
        rounding=case["rounding"],
    )
    standard = {
        "integers": Integer(),
        "singles": Real(),
        "doubles": DoublePrecision(),
        "logicals": Logical(),
        "characters": Character(6),
    }
    mixed = {
        "i_r": (Integer(), DoublePrecision()),
        "r_i": (DoublePrecision(), Integer()),
        "i_c": (Integer(), Character(6)),
        "c_i": (Character(6), Integer()),
        "charsizes": (Character(3), Character(6), Character(1)),
        "char0": (Character(0),),
    }
    if operation in standard or operation in mixed:
        types = (
            (standard[operation],) * case["count"]
            if operation in standard
            else mixed[operation]
        )
        initial = tuple(
            (
                "INIT  "[: t.length]
                if isinstance(t, Character)
                else (
                    True
                    if isinstance(t, Logical)
                    else 99.0 if isinstance(t, (Real, DoublePrecision)) else 99
                )
            )
            for t in types
        )
        result = reader.read_result(*types, initial=initial, **controls)
        pairs = list(enumerate(result.destinations, 1))
    else:
        body = (
            Integer()
            if operation == "dependent"
            else ReadPlan(
                Field("size", Integer(), 2),
                Repeat(
                    "row", Integer(), lambda c: max(0, c["size"]), initial=(99,) * 8
                ),
            )
        )
        repeat = (
            Repeat("items", body, lambda c: max(0, c["n"]), initial=(99,) * 16)
            if operation == "dependent"
            else Repeat("items", body, lambda c: max(0, c["n"]))
        )
        result = reader.execute(ReadPlan(Field("n", Integer(), 2), repeat), **controls)
        pairs = [(1, result.items[0])]
        if result.condition is IOCondition.OK:
            if operation == "dependent":
                pairs.extend(enumerate(result.items[1].items, 2))
            else:
                for k, group in enumerate(result.items[1].items, 1):
                    pairs.append((10 * k, group.items[0]))
                    pairs.extend(
                        (10 * k + j, value)
                        for j, value in enumerate(group.items[1].items, 1)
                    )
    observed = {"first_condition": result.condition.value}
    if result.condition is IOCondition.OK:
        for index, item in pairs:
            if item.type.family == "real":
                value = (
                    struct.pack(
                        ">f" if item.type.storage_bits == 32 else ">d", item.value
                    )
                    .hex()
                    .upper()
                )
            elif item.type.family == "character":
                value = "hex:" + item.value.encode("latin-1").hex().upper()
            elif item.type.family == "logical":
                value = str(int(item.value))
            else:
                value = str(item.value)
            observed[f"value_{index}"] = value
    if case["post"] == "rewind":
        reader.rewind()
    if result.condition is IOCondition.OK or case["post"] == "rewind":
        following = reader.read_result(Character(6), initial=("NEXT  ",), format="(A6)")
        observed["next_condition"] = following.condition.value
        if following.condition is IOCondition.OK:
            observed["next_hex"] = (
                "hex:" + following.values[0].encode("latin-1").hex().upper()
            )
    reader.close()
    return observed
