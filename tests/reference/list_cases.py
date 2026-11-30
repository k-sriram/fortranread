"""Reproducible whole-statement cases, independent of the scanner's internals."""

import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROGRAM = ROOT / "tests/reference/programs/list_directed.f90"
FIXTURE = ROOT / "tests/fixtures/reference/list-directed.json"


def cases():
    items = []

    def add(
        name,
        operation,
        text,
        *,
        count=2,
        source="external",
        decimal="POINT",
        post="none",
        blank="NULL",
        pad="YES",
        rounding="PROCESSOR_DEFINED",
    ):
        records = list(text) if isinstance(text, tuple) else None
        data = "".join(records) if records is not None else text
        items.append(
            dict(
                id=name,
                operation=operation,
                data=data,
                records=records,
                source=source,
                count=count,
                decimal=decimal,
                post=post,
                blank=blank,
                pad=pad,
                rounding=rounding,
            )
        )

    integer_texts = [
        "1 2",
        "1,2",
        "1\t2",
        "1\r2",
        "1\n2",
        "1\r\n2",
        "\n\n1\n\n2",
        ",2",
        ",,",
        "1,,2",
        "1,\n2",
        "1\n,2",
        "1,\n,2",
        "1\n\n,2",
        "1/ ignored",
        "/ ignored",
        "2*1",
        "2*",
        "2*,",
        "2*/",
        "2* 3",
        "2*\n3",
        "3*1 junk",
        "3*1/",
        "1*1 2",
        "0002*1",
        "2147483647*1",
        "2147483648*1",
        "0*1",
        "+2*1",
        "-2*1",
        "2 *1",
        "2*1x",
        "1 2 ignored 'unterminated",
        "1;2",
        "1 ! comment\n2",
        "1\v2",
        "1\f2",
        "1\0 2",
        "2147483648 2",
        "-2147483648 2",
        "",
        " ",
        "1",
        "1,",
        "1\n",
        "1\n\n",
        "'1' 2",
        "1.0 2",
        "1_4 2",
    ]
    for index, text in enumerate(integer_texts):
        add(f"integer_{index:02}", "integers", text + "\nNEXT\n")
    for index, text in enumerate(["", " ", "1", "1,", "2*", "2*/", "1 2", "1 2\n"]):
        add(f"unterminated_{index}", "integers", text)
    for count in (0, 1, 2, 3):
        for index, text in enumerate(
            ["", "\n", "garbage\nNEXT\n", "1 2 3 4\nNEXT\n", "/\nNEXT\n"]
        ):
            add(f"empty_or_excess_{count}_{index}", "integers", text, count=count)
    for source in ("external", "scalar"):
        for index, text in enumerate(
            ["1 2", "1\n2", "1\r2", "1\r\n2", "1\n,2", "1,\n,2", "2*", "/", "", " "]
        ):
            add(f"{source}_records_{index}", "integers", text, source=source)
    for operation in ("singles", "doubles"):
        for index, text in enumerate(
            [
                "1D0 -2d+0",
                "1e0 2E000",
                "1Q0 2q0",
                "1-0 -2+0",
                "2*1.1",
                "NaN -Infinity",
                "-0 1e-9999999999",
                "1e9999999999 2",
                "1x 2",
            ]
        ):
            add(f"{operation}_{index}", operation, text + "\nNEXT\n")
    for index, text in enumerate(
        [
            "T F",
            ".true. .false.",
            "truejunk falsejunk",
            "2*T",
            "T/",
            ",F",
            "1 0",
            "'T' F",
        ]
    ):
        add(f"logical_{index}", "logicals", text + "\nNEXT\n")
    for index, text in enumerate(["2*1", "2*", "2*/", "1 2", "2*1.1"]):
        for operation in (
            "i_r",
            "r_i",
            "r4_r8",
            "r8_r4",
            "i_c",
            "c_i",
            "logical_kinds",
        ):
            add(f"mixed_{operation}_{index}", operation, text + "\nNEXT\n")
    character_texts = [
        "ABC DEF",
        "abcdefghi x",
        "'A B' \"C D\"",
        "'' \"\"",
        "'A''B' \"C\"\"D\"",
        "'A\nB' C",
        "'A\r\nB' C",
        "'A'\n'B'",
        "'A'x B",
        "'A'\"B\"",
        "'A' / ignored",
        "3*'ABCD'",
        "2*ABC",
        "2*3*4",
        "2*",
        "2* ABC",
        "2*'A''B'",
        "2*'A\nB'",
        "A'B C\"D",
        "A/B",
        "A!B C#D",
        "A;B C",
        "A\0B C",
        "'A\0B' C",
        "'A\xffB' C",
        "'\0\xff' Z",
        "AB\xffCD Z",
        "'A",
        "'A' junk 'bad",
        "2*'A'x",
        "0*ABC",
        "+2*ABC B",
    ]
    for source in ("external", "scalar"):
        for index, text in enumerate(character_texts):
            add(
                f"character_{source}_{index:02}",
                "characters",
                text + "\nNEXT\n",
                source=source,
            )
    for source in ("external", "scalar"):
        for index, text in enumerate(
            ["3*'ABCD'", "'ABCD' 'EF' X", "3*", "/", "3*ABCDEFGHI"]
        ):
            add(
                f"lengths_{source}_{index}",
                "charsizes",
                text + "\nNEXT\n",
                source=source,
            )
        for index, text in enumerate(
            ["'ABC'", "ABC", "'A\nB'", "'ABC'x", "2*'ABC'", "", "/"]
        ):
            add(
                f"zero_length_{source}_{index}",
                "char0",
                text + "\nNEXT\n",
                source=source,
                count=1,
            )
    for index, text in enumerate(["1,5;2,5", "1,5;;", ";2,5", "2*1,5", "1.5;2.5"]):
        add(f"decimal_comma_{index}", "doubles", text + "\nNEXT\n", decimal="COMMA")
    for index, text in enumerate(["'A,B';'C;D'", "A,B;C,D", "A;B"]):
        add(
            f"character_comma_{index}", "characters", text + "\nNEXT\n", decimal="COMMA"
        )
    for index, records in enumerate(
        [("1 ", "2 "), ("1,", ",2"), ("  ", "1 ", "2 "), ("", ""), ()]
    ):
        add(f"array_integer_{index}", "integers", records, source="array")
    for index, records in enumerate(
        [("'A ", "B' ", "C  "), ("'A'", "'B'"), ("'A'", "'B ", "C' "), ("'A'", "   ")]
    ):
        add(f"array_character_{index}", "characters", records, source="array")
    for index, text in enumerate(
        [
            "3 10 20 30",
            ", 10 20",
            "0 junk",
            "-1 junk",
            "2 10\n20",
            "2 10",
            "/",
            "1/",
            "1,",
            "3*2",
            "2*",
            "2*/",
        ]
    ):
        add(f"dependent_{index}", "dependent", text + "\nNEXT\n")
    for index, text in enumerate(
        [
            "2 2 10 11 1 20",
            "2 0 1 20",
            "0 ignored",
            "2 1 10 0",
            "2 2 10 /",
            "2 1 10",
            "/",
            "1/",
            "2,,10 11,,20 21",
        ]
    ):
        add(f"nested_{index}", "nested", text + "\nNEXT\n")
    for index, text in enumerate(["bad\nNEXT\n", "1\n", "1 2\nNEXT\n"]):
        add(f"recover_{index}", "integers", text, post="rewind")
    for count in (200000000, 200000001):
        add(f"repeat_limit_{count}", "integers", f"{count}*1\nNEXT\n")
    for rounding in (
        "UP",
        "DOWN",
        "ZERO",
        "NEAREST",
        "COMPATIBLE",
        "PROCESSOR_DEFINED",
    ):
        add(f"round_{rounding}", "singles", "0.1 -0.1\nNEXT\n", rounding=rounding)
    for blank in ("NULL", "ZERO"):
        for pad in ("YES", "NO"):
            add(
                f"modes_{blank}_{pad}",
                "integers",
                "1 \n 2\nNEXT\n",
                blank=blank,
                pad=pad,
            )
            add(
                f"quote_pad_{blank}_{pad}",
                "characters",
                "'A\nB' C\nNEXT\n",
                blank=blank,
                pad=pad,
            )
    for index, text in enumerate(
        ["'A\xff' Z", "'A\xff' 'Z'", "'A\xffBC' Z", "AB\xff'CD' Z"]
    ):
        add(f"internal_ff_{index}", "characters", text + "\nNEXT\n", source="scalar")
    for index, text in enumerate(
        ["/", "/ ", "/x", "1/", "1/ ", "1 2/", "2*", "2*,", "2*/", "2*/x", ",", ",,"]
    ):
        add(f"final_separator_{index}", "integers", text)
    for count in (1, 2):
        for index, text in enumerate(["1,/", "1, /", ",/", ", /\nNEXT\n"]):
            add(f"comma_before_slash_{count}_{index}", "integers", text, count=count)
    for operation, texts in (
        ("integers", ["bad/", "1x/", "2147483648/", "bad /"]),
        ("doubles", ["bad/", "1e+/", "1e9999999999/"]),
        ("logicals", ["bad/", "T/"]),
    ):
        for source in ("external", "scalar"):
            for index, text in enumerate(texts):
                add(
                    f"conversion_before_slash_{operation}_{source}_{index}",
                    operation,
                    text,
                    source=source,
                    count=1,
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
    )


def python_observation(case, transport="binary", *, profile=None):
    from io import BytesIO, TextIOWrapper

    from fortranread import (
        Character,
        DoublePrecision,
        Field,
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
    standard = {
        "integers": Integer(),
        "singles": Real(),
        "doubles": DoublePrecision(),
        "logicals": Logical(),
        "characters": Character(6),
    }
    initials = {"integer": 99, "real": 99.0, "logical": True, "character": "INIT  "}
    mixed = {
        "i_r": (Integer(), DoublePrecision()),
        "r_i": (DoublePrecision(), Integer()),
        "r4_r8": (Real(), Real(8)),
        "r8_r4": (Real(8), Real()),
        "i_c": (Integer(), Character(6)),
        "c_i": (Character(6), Integer()),
        "logical_kinds": (Logical(1), Logical(4)),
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
                ("INIT  "[: t.length] if t.length <= 6 else " " * t.length)
                if isinstance(t, Character)
                else initials[t.resolve(reader.profile).family]
            )
            for t in types
        )
        result = reader.read_result(
            *types,
            initial=initial,
            decimal=case["decimal"],
            blank=case["blank"],
            pad=case["pad"],
            rounding=case["rounding"],
        )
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
        plan = ReadPlan(Field("n", Integer(), 2), repeat)
        result = reader.execute(
            plan,
            decimal=case["decimal"],
            blank=case["blank"],
            pad=case["pad"],
            rounding=case["rounding"],
        )
        pairs = [(1, result.items[0])]
        if result.condition is IOCondition.OK and result.items[1].items is not None:
            if operation == "dependent":
                pairs.extend(enumerate(result.items[1].items, 2))
            else:
                for k, group in enumerate(result.items[1].items, 1):
                    pairs.append((10 * k, group.items[0]))
                    if group.items[1].items is not None:
                        pairs.extend(
                            (10 * k + j, value)
                            for j, value in enumerate(group.items[1].items, 1)
                        )
    observed = {"first_condition": result.condition.value}
    if result.condition is IOCondition.OK:
        for index, item in pairs:
            # An unresolved dependent extent is deliberately not evaluated.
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
        following = reader.read_result(
            Character(6), initial=("NEXT  ",), decimal=case["decimal"]
        )
        observed["next_condition"] = following.condition.value
        if following.condition is IOCondition.OK:
            observed["next_hex"] = (
                "hex:" + following.values[0].encode("latin-1").hex().upper()
            )
    reader.close()
    return observed
