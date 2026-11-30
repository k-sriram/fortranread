"""M10 input-family, scale, tab and colon sequences, followed by an A6 read."""

from io import BytesIO, TextIOWrapper
from pathlib import Path

from tests.reference.formatted_cases import arguments

ROOT = Path(__file__).resolve().parents[2]
PROGRAM = ROOT / "tests/reference/programs/extended_formats.f90"
FIXTURE = ROOT / "tests/fixtures/reference/extended-formats.json"


def cases():
    result = []

    def add(name, operation, format, text, *, source="external", count=1, **controls):
        records = list(text) if isinstance(text, tuple) else None
        data = "".join(records) if records is not None else text
        result.append(
            dict(
                id=name,
                operation=operation,
                format=format,
                data=data,
                records=records,
                source=source,
                count=count,
                pad=controls.get("pad", "YES"),
                blank=controls.get("blank", "NULL"),
                decimal=controls.get("decimal", "POINT"),
                rounding=controls.get("rounding", "PROCESSOR_DEFINED"),
                post=controls.get("post", "none"),
            )
        )

    for source in ["external", "scalar"]:
        for operation in ["singles", "doubles"]:
            for edit in ["F", "E", "D", "EN", "ES", "G"]:
                for scale in [-3, 0, 2]:
                    for index, token in enumerate(
                        ["1234", "12.5", "1D+2", "1-02", "-0", "Inf", "NaN", "1E0"]
                    ):
                        text = token.ljust(12)
                        fmt = (
                            f"({scale}P{edit}12.2"
                            + (
                                "E0"
                                if edit in ["E", "EN", "ES", "G"] and index % 2
                                else ""
                            )
                            + ")"
                        )
                        add(
                            f"real_{source}_{operation}_{edit}_{scale}_{index}",
                            operation,
                            fmt,
                            text + "\nNEXT\n" if source == "external" else text,
                            source=source,
                        )
        for kind in [1, 2, 4, 8, 16]:
            for index, token in enumerate(
                [
                    "T",
                    " F",
                    ".TRUE.",
                    "fFALSE",
                    "T bad",
                    "T,F",
                    "T/F",
                    "T;F",
                    ". T",
                    "\tT",
                    "\rT",
                    "\nT",
                    "    ",
                    "1",
                    "TRUEFALSE",
                    ".",
                ]
            ):
                for edit in ["L", "G"]:
                    fmt = f"({edit}8" + (".3" if edit == "G" else "") + ")"
                    add(
                        f"logical_{source}_{kind}_{edit}_{index}",
                        f"logical_{kind}",
                        fmt,
                        token + "\nNEXT\n" if source == "external" else token,
                        source=source,
                    )
        for kind in [1, 2, 4, 8, 16]:
            for index, value in enumerate(
                [-(2 ** (kind * 8 - 1)), 2 ** (kind * 8 - 1) - 1, 2 ** (kind * 8 - 1)]
            ):
                text = str(value).rjust(42)
                add(
                    f"G_integer_{source}_{kind}_{index}",
                    f"integer_{kind}",
                    "(2P,G42.7E0)",
                    text + "\nNEXT\n" if source == "external" else text,
                    source=source,
                )
        for index, text in enumerate(["", "1", "1 ", "1,2", "1;2", "-0", "+ 1", "x"]):
            for pad in ["YES", "NO"]:
                for blank in ["NULL", "ZERO"]:
                    for edit, operation in [
                        ("D", "doubles"),
                        ("ES", "singles"),
                        ("EN", "doubles"),
                        ("G", "integers"),
                        ("L", "logicals"),
                    ]:
                        fmt = (
                            f"({edit}4"
                            + (".1" if edit in ["D", "ES", "EN", "G"] else "")
                            + ")"
                        )
                        add(
                            f"short_{source}_{index}_{pad}_{blank}_{edit}",
                            operation,
                            fmt,
                            text + "\nNEXT\n" if source == "external" else text,
                            source=source,
                            pad=pad,
                            blank=blank,
                        )
        for index, text in enumerate(["T,F", "T badF", "T;F", "T\t  F"]):
            for decimal in ["POINT", "COMMA"]:
                add(
                    f"logical_separator_{source}_{index}_{decimal}",
                    "logicals",
                    "(L4,L4)",
                    text + "\nNEXT\n" if source == "external" else text,
                    source=source,
                    count=2,
                    decimal=decimal,
                )
        for width in [1, 3, 6, 10]:
            for text_index, text in enumerate(["ABCDEFGHIJKL", "AB", "A,;B", ""]):
                add(
                    f"G_character_{source}_{width}_{text_index}",
                    "characters",
                    f"(2P,G{width}.2E0)",
                    text + "\nNEXT\n" if source == "external" else text,
                    source=source,
                )
            add(
                f"G_char0_{source}_{width}",
                "char0",
                f"(G{width}.0)",
                "ABC\nNEXT\n" if source == "external" else "ABC",
                source=source,
            )
        for index, (format, text) in enumerate(
            [
                ("(4G8.2)", "      12    1.25TignoredABCDEF12"),
                ("(BZ,1P,4G8.2)", "      12    1.25FignoredABCDEF12"),
                ("(DC,4G8.2)", "      12    1,25TignoredAB,DEF12"),
            ]
        ):
            add(
                f"G_mixed_{source}_{index}",
                "all_types",
                format,
                text + "\nNEXT\n" if source == "external" else text,
                source=source,
            )
    positions = [
        ("(T1,I1)", 1),
        ("(T3,I1)", 1),
        ("(TR2,I1)", 1),
        ("(TL9,I1)", 1),
        ("(I2,TL2,I2)", 2),
        ("(I2,T1,I2)", 2),
        ("(I1,TR2,TL2,I1)", 2),
        ("(I1,TR9,TL9,I1)", 2),
        ("(I4,TL4,I1)", 2),
        ("(I2,T3,I1)", 2),
        ("(I2,T8,T1,I1)", 2),
        ("(I1,/,T2,I1)", 2),
        ("(I1,(TL1,I1))", 4),
        ("(I1,2(TR1,I1),T1,I1)", 4),
        ("(I1,T9)", 1),
        ("(T9)", 0),
        ("(TL9)", 0),
        ("(TR9)", 0),
        ("(:)", 0),
        ("(:/)", 0),
        ("(I1:/)", 1),
        ("(I1:TR9/)", 1),
        ("(I1,:,I1)", 2),
        ("(I1,(T1,I1:),/)", 3),
        ("(I1,2(:,TL1,I1),/)", 1),
        ("(I1,2(:,TL1,I1),/)", 3),
        ("(I1,TR2,TL2,I1)", 1),
        ("(I1,T1,I1)", 2),
    ]
    for source in ["external", "scalar", "array"]:
        for pad in ["YES", "NO"]:
            for index, (fmt, count) in enumerate(positions):
                for short in [False, True]:
                    records = (
                        ("1", "2", "3", "N")
                        if short
                        else ("1234", "5678", "9012", "NEXT")
                    )
                    text = (
                        "".join(record + "\n" for record in records)
                        if source == "external"
                        else records[0] if source == "scalar" else records
                    )
                    add(
                        f"position_{source}_{pad}_{index}_{short}",
                        "integers",
                        fmt,
                        text,
                        source=source,
                        count=count,
                        pad=pad,
                    )
    for pad in ["YES", "NO"]:
        for source, text in [
            ("external", ""),
            ("external", "1"),
            ("scalar", ""),
            ("array", ()),
            ("array", ("", "")),
        ]:
            for index, (fmt, count) in enumerate(
                [
                    ("(T9)", 0),
                    ("(TL1)", 0),
                    ("(:/)", 0),
                    ("(TR9,TL9,I1)", 1),
                    ("(T1,L1)", 1),
                ]
            ):
                add(
                    f"zero_{source}_{len(text)}_{pad}_{index}_{len(result)}",
                    "logicals" if "L1)" in fmt else "integers",
                    fmt,
                    text,
                    source=source,
                    count=count,
                    pad=pad,
                )
    for edit in ["F", "D", "E", "ES", "EN", "G"]:
        for index, text in enumerate(
            ["12,5", "1,2E+0", "1234", "1 2", "-0", "Inf", "NaN"]
        ):
            for blank in ["NULL", "ZERO"]:
                add(
                    f"comma_scale_{edit}_{index}_{blank}",
                    "doubles",
                    f"(-2P,{edit}8.2)",
                    text.ljust(8) + "\nNEXT\n",
                    decimal="COMMA",
                    blank=blank,
                )
    for operation in ["singles", "doubles"]:
        for scale in [-10000, -308, -2, 1, 308, 10000]:
            add(
                f"scale_limit_{operation}_{scale}",
                operation,
                f"({scale}P,F4.0)",
                "1.00\nNEXT\n",
            )
        for code in ["RU", "RD", "RZ", "RN", "RC", "RP"]:
            add(
                f"round_scale_{operation}_{code}",
                operation,
                f"({code},1P,ES48.0)",
                "1.00000005960464477539062500000000000001".ljust(48) + "\nNEXT\n",
            )
    for index, (fmt, text, count) in enumerate(
        [
            ("(1P,D4.1,(EN4.1),0P)", "1234\n1234\nNEXT\n", 3),
            ("(I1,G2.0)", "210\n20\nNEXT\n", 1),
            ("(G1.0,2G2.0:TR9/)", "21020\nNEXT\n", 1),
        ]
    ):
        add(
            f"dependent_scale_reversion_{index}",
            "doubles" if index == 0 else "dependent",
            fmt,
            text,
            count=count,
        )
    for index, (fmt, text) in enumerate(
        [
            ("(L4)", "bad!\nNEXT\n"),
            ("(D4.1)", "bad!\nNEXT\n"),
            ("(G4.1)", "bad!\nNEXT\n"),
        ]
    ):
        add(
            f"recovery_{index}",
            "logicals" if index == 0 else "doubles",
            fmt,
            text,
            post="rewind",
        )
    for index, (fmt, text) in enumerate(
        [
            ("(I3,T1,I1)", "12,3\nNEXT\n"),
            ("(G3.0,TL2,I1)", "12,3\nNEXT\n"),
            ("(I1,TR9,T1,I1)", "1\r\nNEXT\r\n"),
            ("(I1,TR9,TL9,I1)", "1\rNEXT\r"),
        ]
    ):
        add(f"separator_tab_{index}", "integers", fmt, text, count=2)
    for pad in ["YES", "NO"]:
        for index, (fmt, count) in enumerate(positions):
            for text in ["1", "12", "1234", "12345678"]:
                add(
                    f"unterminated_{pad}_{index}_{len(text)}",
                    "integers",
                    fmt,
                    text,
                    count=count,
                    pad=pad,
                )
    for source in ["external", "scalar", "array"]:
        for index, fmt in enumerate(
            [
                "(I1,TR9,T2,I1)",
                "(I1,TR9,T1,I1,TL1,I1)",
                "(I2,TL9,I2,TR1,I1)",
                "(I1,TR9,T1,/,I1)",
                "(I8,T1,I1)",
                "(I1,TR9,T2,I1,T1,I1)",
            ]
        ):
            text = (
                "1234\n5678\nNEXT\n"
                if source == "external"
                else "1234" if source == "scalar" else ("1234", "5678", "NEXT")
            )
            add(
                f"tab_padding_{source}_{index}",
                "integers",
                fmt,
                text,
                source=source,
                count=3 if index in [1, 2, 5] else 2,
            )
    for source, text in [("scalar", ""), ("array", ("", ""))]:
        for index, fmt in enumerate(
            ["(I4,T1,I1)", "(I1,TR9,TL9,I1)", "(I1,/,TR9,TL9,I1)"]
        ):
            add(
                f"empty_tab_{source}_{index}",
                "integers",
                fmt,
                text,
                source=source,
                count=2,
            )
    for post in ["tab", "backspace"]:
        for target in [1, 2, 3]:
            add(
                f"replay_following_{post}_{target}",
                "integers",
                f"(I1,TR9,T{target},I1)",
                "1234\n5678\nNEXT\n",
                count=2,
                post=post,
            )
    for operation, tokens in [
        (
            "singles",
            [
                "1.1754943508222875E-38",
                "7.00649232162408535461864791644958E-46",
                "-3.4028235677973366E+38",
            ],
        ),
        (
            "doubles",
            [
                "2.2250738585072014E-308",
                "2.4703282292062327E-324",
                "-1.7976931348623159E+308",
            ],
        ),
    ]:
        for edit in ["D", "ES", "EN", "G"]:
            for index, text in enumerate(tokens):
                add(
                    f"boundary_{operation}_{edit}_{index}",
                    operation,
                    f"(3P,{edit}64.0)",
                    text.ljust(64) + "\nNEXT\n",
                )
    for operation, fmt, text in [
        ("integers", "(I1)", "1234"),
        ("doubles", "(F4.1)", "1.25"),
        ("logicals", "(L1)", "T"),
        ("characters", "(A1)", "ABC"),
    ]:
        add(f"completion_unterminated_{operation}", operation, fmt, text, pad="NO")
    add(
        "G_all_character_units",
        "characters",
        "(G256.0)",
        "".join(map(chr, range(256))),
        source="scalar",
    )
    return result


def python_observation(case, transport="binary", reusable=False, *, profile=None):
    from fortranread import (
        Character,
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
            reader = FortranReader.from_stream(
                TextIOWrapper(stream, encoding="latin-1", newline=""),
                profile=profile,
                text_policy=TextStreamPolicy(),
            )
        else:
            reader = FortranReader.from_stream(
                (
                    ForwardBytes(case["data"].encode("latin-1"))
                    if transport == "forward"
                    else stream
                ),
                profile=profile,
            )
    else:
        reader = FortranReader.internal(
            case["records"] if case["records"] is not None else case["data"],
            profile=profile,
        )
    if case["operation"] == "all_types":
        types = (Integer(), Real(8), Logical(), Character(6))
    elif case["operation"].startswith(("integer_", "logical_")):
        family, kind = case["operation"].split("_")
        types = (
            (Integer(int(kind)) if family == "integer" else Logical(int(kind))),
        ) * case["count"]
    else:
        standard = {
            "integers": Integer(),
            "singles": Real(),
            "doubles": Real(8),
            "logicals": Logical(),
            "characters": Character(6),
        }
        types = (
            (Character(0),)
            if case["operation"] == "char0"
            else (standard.get(case["operation"], Integer()),) * case["count"]
        )
    controls = {key: case[key] for key in ["decimal", "blank", "pad", "rounding"]}
    with reader:
        fmt = Format(case["format"]) if reusable else case["format"]
        if case["operation"] == "dependent":
            plan = ReadPlan(
                Field("n", Integer(), 2),
                Repeat(
                    "items", Integer(), lambda c: max(0, c["n"]), initial=(99,) * 16
                ),
            )
            result = reader.execute(plan, format=fmt, **controls)
        else:
            initial = tuple(
                (
                    "INIT  "[: t.length]
                    if isinstance(t, Character)
                    else (
                        True
                        if isinstance(t, Logical)
                        else 99.0 if isinstance(t, Real) else 99
                    )
                )
                for t in types
            )
            result = reader.read_result(*types, initial=initial, format=fmt, **controls)
        observed = {"first_condition": result.condition.value}
        if result.condition is IOCondition.OK:
            for index, item in enumerate(result.destinations, 1):
                family = item.type.family
                observed[f"value_{index}"] = (
                    item.real.bits
                    if family == "real"
                    else (
                        "hex:" + item.value.encode("latin-1").hex().upper()
                        if family == "character"
                        else (
                            str(int(item.value))
                            if family == "logical"
                            else str(item.value)
                        )
                    )
                )
        if case["post"] in ("rewind", "backspace") and not reader.capabilities.rewind:
            return observed
        recovery = case["post"] == "rewind" and reader.capabilities.rewind
        if recovery:
            reader.rewind()
        if case["post"] == "backspace" and reader.capabilities.backspace:
            reader.backspace()
        if result.condition is IOCondition.OK or recovery:
            after = reader.read_result(
                Character(6), format="(T1,A6)" if case["post"] == "tab" else "(A6)"
            )
            observed["next_condition"] = after.condition.value
            if after.condition is IOCondition.OK:
                observed["next_hex"] = (
                    "hex:" + after.values[0].encode("latin-1").hex().upper()
                )
        return observed


class ForwardBytes:
    def __init__(self, data):
        self._stream = BytesIO(data)

    def read(self, count):
        return self._stream.read(count)

    def seekable(self):
        return False
