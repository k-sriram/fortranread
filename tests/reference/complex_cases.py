"""Independent complex input sequences for all three engines and both exact models."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROGRAM = ROOT / "tests/reference/programs/complex.f90"
FIXTURE = ROOT / "tests/fixtures/reference/complex.json"


def cases():
    items = []

    def add(
        name,
        kind,
        source,
        engine,
        text="",
        *,
        records=None,
        layout="array",
        count=1,
        format="*",
        decimal="POINT",
        blank="NULL",
        pad="YES",
        rounding="PROCESSOR_DEFINED",
        post="none",
        binary=None,
        mutation="normal",
        scope="supported",
    ):
        if source == "array" and records is None:
            records = (text,)
        if records is not None:
            length = max(map(len, records), default=0)
            records = [record.ljust(length) for record in records]
            text = "".join(records)
        items.append(
            dict(
                id=name,
                kind=kind,
                source=source,
                engine=engine,
                data=text,
                records=records,
                layout=layout,
                count=count,
                format=format,
                decimal=decimal,
                blank=blank,
                pad=pad,
                rounding=rounding,
                post=post,
                binary=binary,
                mutation=mutation,
                scope=scope,
            )
        )

    valid = [
        "(1.25,-2.5)",
        "(+1D2,3-2)",
        "(0,-0)",
        "(Inf,-Inf)",
        "(NaN,NaN)",
        "(1E10000,1E-10000)",
        "( 1 , -2 )",
        "(.5,+.25)",
        "(1Q2,3D-2)",
        "(1.0000000596046447753906250000000000000000001,-1.000000059604644775390625)",
        "(2.4703282292062327E-324,1.1754943508222875E-38)",
    ]
    invalid = [
        "1,2",
        "(1)",
        "(,2)",
        "(1,)",
        "(,)",
        "()",
        "(1,2,3)",
        "(1;2)",
        "(bad,2)",
        "(1,bad)",
        "(1 2,3)",
        "(1,+)",
        "(1,2)x",
        "(1,2)(3,4)",
        "(NaN(payload),2)",
        "(1,NaN(payload))",
        "(1,2",
        "(1,",
        "(",
        "",
        "(1/2)",
    ]
    repeated = [
        ("2*(1,2)", 2),
        ("2*(1,2),3*(3,4)", 5),
        ("2*", 2),
        (",(1,2)", 2),
        ("/", 2),
        ("3*(1,2) /", 4),
        ("2*(0,-0),", 3),
        ("0*(1,2)", 1),
        ("2* (1,2)", 3),
        ("1*(1,2), (3,4)", 2),
    ]
    for kind in [4, 8]:
        for source in ["external", "scalar", "array"]:
            for index, token in enumerate(valid + invalid):
                data = token + "\nNEXT\n" if source == "external" else token
                add(f"list_{kind}_{source}_{index}", kind, source, "list", data)
            for index, (token, count) in enumerate(repeated):
                data = token + "\nNEXT\n" if source == "external" else token
                add(
                    f"repeat_{kind}_{source}_{index}",
                    kind,
                    source,
                    "list",
                    data,
                    count=count,
                )
            for index, token in enumerate(
                [
                    "(1,25;-2,5)",
                    "(1;2)",
                    "(1.25;2.5)",
                    "(1,2)",
                    "2*(1,25;2,5)",
                    "( ; )",
                    "(Inf;-NaN)",
                ]
            ):
                add(
                    f"decimal_{kind}_{source}_{index}",
                    kind,
                    source,
                    "list",
                    token + "\nNEXT\n" if source == "external" else token,
                    decimal="COMMA",
                    count=2 if token.startswith("2*") else 1,
                )
            for index, token in enumerate(
                [
                    "1 (1.25,2.5) 3.5 ABCDEF (-0,4)",
                    "1 2*(1,2) 3 ABCDEF (4,5)",
                    "1 /",
                    "1 (1,2) /",
                    "1 (1,2) 3 ABCDEF (bad,5)",
                ]
            ):
                add(
                    f"mixed_list_{kind}_{source}_{index}",
                    kind,
                    source,
                    "list",
                    token + "\nNEXT\n" if source == "external" else token,
                    layout="mixed",
                )
            for index, token in enumerate(
                ["0", "1 (1,2)", "2 (1,2) (3,4)", "2 /", "2 (1,2) (bad,3)"]
            ):
                add(
                    f"dependent_list_{kind}_{source}_{index}",
                    kind,
                    source,
                    "list",
                    token + "\nNEXT\n" if source == "external" else token,
                    layout="dependent",
                )
            for rounding in [
                "UP",
                "DOWN",
                "ZERO",
                "NEAREST",
                "COMPATIBLE",
                "PROCESSOR_DEFINED",
            ]:
                token = valid[9]
                add(
                    f"round_list_{kind}_{source}_{rounding}",
                    kind,
                    source,
                    "list",
                    token + "\nNEXT\n" if source == "external" else token,
                    rounding=rounding,
                )

            for edit in ["F", "E", "D", "ES", "EN", "G"]:
                for scale in [-2, 0, 3]:
                    for index, pair in enumerate(
                        [
                            ("1234", "5678"),
                            ("1.25", "2D0"),
                            ("-0", "+0"),
                            ("Inf", "NaN"),
                            ("bad", "2"),
                            ("1", "bad"),
                        ]
                    ):
                        text = "".join(token.rjust(12) for token in pair)
                        add(
                            f"format_{kind}_{source}_{edit}_{scale}_{index}",
                            kind,
                            source,
                            "formatted",
                            text + "\nNEXT\n" if source == "external" else text,
                            format=f"({scale}P,{edit}12.2,0P,{edit}12.1)",
                        )
            for index, text in enumerate(["", "1", "1 ", "12", "1,2", "1;2", "-0"]):
                for blank in ["NULL", "ZERO"]:
                    for pad in ["YES", "NO"]:
                        add(
                            f"short_{kind}_{source}_{index}_{blank}_{pad}",
                            kind,
                            source,
                            "formatted",
                            text + "\nNEXT\n" if source == "external" else text,
                            format="(2G4.1)",
                            blank=blank,
                            pad=pad,
                        )
            for index, (format, text, count) in enumerate(
                [
                    ("(2F4.1)", "1.252.50", 1),
                    ("(F4.1,:,F4.1,:,/)", "1.252.50", 1),
                    ("(F4.1,TR2,F4.1)", "1.25xx2.50", 1),
                    ("(T5,F4.1,TL8,F4.1)", "1.252.50", 1),
                    ("(F1.0,TR9,T1,F1.0)", "1234", 1),
                    ("(F4.1,BZ,1P,F4.1)", "1.2512  ", 1),
                    ("(I1,F4.1)", "11.25", 1),
                    ("(F4.1,A4)", "1.25ABCD", 1),
                    ("(G4.1,L4)", "1.25T   ", 1),
                    ("(4G4.1)", "1.252.503.754.00", 2),
                    ("(1P,2(F4.1,0P,F4.1))", "1.252.503.754.00", 2),
                ]
            ):
                add(
                    f"controls_{kind}_{source}_{index}",
                    kind,
                    source,
                    "formatted",
                    text + "\nNEXT\n" if source == "external" else text,
                    format=format,
                    count=count,
                    scope=(
                        "unchecked-component-storage"
                        if index in (7, 8)
                        else "supported"
                    ),
                )
            for index, (layout, format, text) in enumerate(
                [
                    (
                        "mixed",
                        "(I1,2F4.1,F4.1,A6,2F4.1)",
                        "11.252.503.50ABCDEF0.004.00",
                    ),
                    (
                        "mixed",
                        "(I1,6G8.2)",
                        "1"
                        + "".join(
                            t.rjust(8)
                            for t in ["1.25", "2.50", "3.50", "ABCDEF", "0.0", "4.0"]
                        ),
                    ),
                    ("dependent", "(I1,2(2F4.1))", "21.252.503.754.00"),
                    ("dependent", "(I1,:,/2F4.1)", "0"),
                ]
            ):
                add(
                    f"plans_{kind}_{source}_{index}",
                    kind,
                    source,
                    "formatted",
                    text + "\nNEXT\n" if source == "external" else text,
                    format=format,
                    layout=layout,
                )

        for index, records in enumerate(
            [
                ("(1,", "2)"),
                ("(", "1,", "2", ")"),
                ("(1", ",2)"),
                ("(1,2", ")"),
                ("(bad,", "2)"),
                ("(1,", "bad)"),
                ("(1", "2,3)"),
                ("(1,",),
            ]
        ):
            add(
                f"continue_external_{kind}_{index}",
                kind,
                "external",
                "list",
                "\n".join(records) + "\nNEXT\n",
            )
            add(
                f"continue_array_{kind}_{index}", kind, "array", "list", records=records
            )
        for index, (format, records, count) in enumerate(
            [
                ("(F4.1)", ("1.25", "2.50", "NEXT"), 1),
                ("(F4.1,:,/F4.1)", ("1.25", "2.50", "NEXT"), 1),
                ("((F4.1):)", ("1.25", "2.50", "3.75", "4.00", "NEXT"), 2),
                ("(F4.1,/,2(EN4.1))", ("1.25", "2.50", "3.75", "4.00", "NEXT"), 2),
            ]
        ):
            add(
                f"reversion_external_{kind}_{index}",
                kind,
                "external",
                "formatted",
                "\n".join(records) + "\n",
                format=format,
                count=count,
            )
            add(
                f"reversion_array_{kind}_{index}",
                kind,
                "array",
                "formatted",
                records=records,
                format=format,
                count=count,
            )
        for engine, token, format in [
            ("list", "(1,2)", "*"),
            ("list", "(1,", "*"),
            ("formatted", "1.252.50", "(2F4.1)"),
            ("formatted", "1.25", "(2F4.1)"),
        ]:
            for pad in ["YES", "NO"]:
                add(
                    f"unterminated_{kind}_{engine}_{len(token)}_{pad}",
                    kind,
                    "external",
                    engine,
                    token,
                    format=format,
                    pad=pad,
                )
        for source in ["external", "scalar", "array"]:
            for engine in ["list", "formatted"]:
                add(
                    f"empty_list_{kind}_{source}_{engine}",
                    kind,
                    source,
                    engine,
                    "(1,2)\nNEXT\n" if source == "external" else "(1,2)",
                    count=0,
                    format="(:)",
                )
        for engine, token, format in [
            ("list", "(bad,2)\nNEXT\n", "*"),
            ("formatted", "1.25bad!\nNEXT\n", "(2F4.1)"),
        ]:
            add(
                f"recovery_{kind}_{engine}",
                kind,
                "external",
                engine,
                token,
                format=format,
                post="rewind",
            )
        add(
            f"backspace_{kind}",
            kind,
            "external",
            "list",
            "(1,2)\nNEXT\n",
            post="backspace",
        )
        for source in ["scalar", "array"]:
            for engine in ["list", "formatted"]:
                for pad in ["YES", "NO"]:
                    add(
                        f"zero_length_{kind}_{source}_{engine}_{pad}",
                        kind,
                        source,
                        engine,
                        records=[] if source == "array" else None,
                        format="(2F4.1)",
                        pad=pad,
                    )

        for framing in ["baseline", "chained8", "chained3"]:
            for count in [0, 1, 2, 5, 6, 7]:
                add(
                    f"binary_{kind}_{framing}_{count}",
                    kind,
                    "external",
                    "binary",
                    count=count,
                    binary=f"{framing}_{kind}",
                )
            for mutation in [
                "empty",
                "leading_short",
                "real_short",
                "imag_short",
                "missing_tail",
            ]:
                add(
                    f"binary_damaged_{kind}_{framing}_{mutation}",
                    kind,
                    "external",
                    "binary",
                    binary=f"{framing}_{kind}",
                    mutation=mutation,
                )
            for layout in ["mixed", "dependent"]:
                add(
                    f"binary_plan_{kind}_{framing}_{layout}",
                    kind,
                    "external",
                    "binary",
                    layout=layout,
                    binary=f"{framing}_{kind}_{layout}",
                )
            for post in ["rewind", "backspace"]:
                add(
                    f"binary_position_{kind}_{framing}_{post}",
                    kind,
                    "external",
                    "binary",
                    count=2,
                    binary=f"{framing}_{kind}",
                    post=post,
                )
            add(
                f"binary_error_rewind_{kind}_{framing}",
                kind,
                "external",
                "binary",
                count=7,
                binary=f"{framing}_{kind}",
                post="rewind",
            )

        for source in ["external", "scalar", "array"]:
            grammar = [
                "(bad",
                "(1,bad",
                "(1,/",
                "(,",
                "(1 2",
                "(1,2)garbage",
                "(NaN(x y),2)",
                "(NaN(),-NaN(foo))",
                "(1\t,\t2)",
                "(1\r,2)",
                "(1\n,2)",
                "(1,\x00)",
                "(1,\xff)",
                "(\xff,2)",
                "(1,2)\xff",
                "(bad\xff,2)",
                "(1,2\xff)",
                "(1\xff,2)",
            ]
            for index, text in enumerate(grammar):
                add(
                    f"grammar_{kind}_{source}_{index}",
                    kind,
                    source,
                    "list",
                    text + "\nNEXT\n" if source == "external" else text,
                )
            for index, text in enumerate(
                ["1.252.50", "1.252D00", "1D002-02", "-0  +0  "]
            ):
                add(
                    f"scale_pair_{kind}_{source}_{index}",
                    kind,
                    source,
                    "formatted",
                    text + "\nNEXT\n" if source == "external" else text,
                    format="(2P,2G4.1)",
                )
            boundary = (
                "1.0000000596046447753906250000000000000000001"
                if kind == 4
                else "1.00000000000000011102230246251565404236316680908203125"
            )
            for mode in ["RU", "RD", "RZ", "RN", "RC", "RP"]:
                text = boundary.rjust(80) + ("-" + boundary).rjust(80)
                add(
                    f"formatted_round_{kind}_{source}_{mode}",
                    kind,
                    source,
                    "formatted",
                    text + "\nNEXT\n" if source == "external" else text,
                    format=f"({mode},G80.0,0P,G80.0)",
                )
            for index, text in enumerate(["1,25-2,5", "12345678"]):
                add(
                    f"formatted_decimal_{kind}_{source}_{index}",
                    kind,
                    source,
                    "formatted",
                    text + "\nNEXT\n" if source == "external" else text,
                    format="(2G4.1)",
                    decimal="COMMA",
                )
        for terminator in ["\r\n", "\r"]:
            for engine, text, format in [
                ("list", "(1,2)", "*"),
                ("formatted", "1.252.50", "(2F4.1)"),
            ]:
                add(
                    f"terminator_{kind}_{engine}_{len(terminator)}",
                    kind,
                    "external",
                    engine,
                    text + terminator + "NEXT" + terminator,
                    format=format,
                )
        for index, suffix in enumerate(
            ["\rNEXT\nAFTER\n", "\rNEXT\rTAIL\nAFTER\n", "\rNEXTAA\rTAIL\nAFTER\n"]
        ):
            for engine, text, format in [
                ("list", "(1,2)", "*"),
                ("formatted", "1.252.50", "(2F4.1)"),
            ]:
                add(
                    f"lone_cr_discard_{kind}_{engine}_{index}",
                    kind,
                    "external",
                    engine,
                    text + suffix,
                    format=format,
                )
        for source in ["scalar", "array"]:
            for count in [1, 2]:
                add(
                    f"internal_ff_between_{kind}_{source}_{count}",
                    kind,
                    source,
                    "list",
                    "(1,2)\xff(3,4)",
                    count=count,
                )
    assert len(items) == len({item["id"] for item in items})
    return items


def arguments(case, path):
    records = case["records"]
    return [
        case["engine"],
        str(case["kind"]),
        case["source"],
        case["layout"],
        str(case["count"]),
        case["format"],
        case["decimal"],
        case["blank"],
        case["pad"],
        case["rounding"],
        case["post"],
        str(path),
        str(len(records[0]) if records else 0),
        str(len(records or [])),
    ]


def stored_values(kind):
    return (
        [
            ("00000000", "80000000"),
            ("3FA00000", "C0200000"),
            ("7F800000", "FF800000"),
            ("7FA12345", "FFC12345"),
            ("00000001", "80000001"),
            ("7F7FFFFF", "00800000"),
        ]
        if kind == 4
        else [
            ("0000000000000000", "8000000000000000"),
            ("3FF4000000000000", "C004000000000000"),
            ("7FF0000000000000", "FFF0000000000000"),
            ("7FF0123456789ABC", "FFF8123456789ABC"),
            ("0000000000000001", "8000000000000001"),
            ("7FEFFFFFFFFFFFFF", "0010000000000000"),
        ]
    )


def binary_data(case, files):
    raw = bytes.fromhex(files[case["binary"]]["hex"])
    mutation = case["mutation"]
    if mutation == "empty":
        return b""
    if mutation == "leading_short":
        return raw[:2]
    if mutation == "real_short":
        return raw[: 4 + case["kind"] - 1]
    if mutation == "imag_short":
        return raw[: 4 + case["kind"] + 1]
    if mutation == "missing_tail":
        return raw[:-14]
    return raw


class ForwardBytes:
    def __init__(self, data):
        from io import BytesIO

        self.stream = BytesIO(data)

    def read(self, size):
        return self.stream.read(size)

    def seekable(self):
        return False


def expected_observation(case, observation):
    expected = {
        key: value
        for key, value in observation.items()
        if key
        not in (
            "first_iostat",
            "first_message",
            "next_iostat",
            "next_message",
            "array_preparation_sha256",
        )
    }
    if case["scope"] == "unchecked-component-storage":
        return {
            "first_condition": "ERROR",
            **(
                {
                    key: value
                    for key, value in expected.items()
                    if key.startswith("next_")
                }
                if case["source"] != "external"
                else {}
            ),
        }
    # Native printers can inspect the backing array even when slash prevents
    # entering its implied-do. The public lazy plan retains an unknown extent.
    if case["layout"] == "dependent" and case["data"].strip().startswith("2 /"):
        expected = {
            key: value
            for key, value in expected.items()
            if not key.startswith("value_") or key == "value_1"
        }
    return expected


def python_observation(
    case, files, transport="binary", reusable=False, *, profile=None
):
    from io import BytesIO, TextIOWrapper

    from fortranread import (
        UNCHANGED,
        Character,
        Complex,
        ComplexValue,
        ConnectionModes,
        Field,
        Format,
        FortranReader,
        Integer,
        IOCondition,
        ReadPlan,
        Real,
        Repeat,
        TextStreamPolicy,
    )
    from fortranread._real import representation_bits

    controls = {key: case[key] for key in ["decimal", "blank", "pad", "rounding"]}
    if case["source"] != "external":
        reader = FortranReader.internal(
            case["records"] if case["records"] is not None else case["data"],
            profile=profile,
        )
    else:
        payload = (
            binary_data(case, files)
            if case["engine"] == "binary"
            else case["data"].encode("latin-1")
        )
        stream = ForwardBytes(payload) if transport == "forward" else BytesIO(payload)
        if case["engine"] == "binary":
            reader = FortranReader.from_stream(
                stream, profile=profile, form="unformatted"
            )
        elif transport == "text":
            reader = FortranReader.from_stream(
                TextIOWrapper(stream, encoding="latin-1", newline=""),
                profile=profile,
                text_policy=TextStreamPolicy(),
                modes=ConnectionModes(**controls),
            )
        else:
            reader = FortranReader.from_stream(
                stream, profile=profile, modes=ConnectionModes(**controls)
            )
    complex_type = Complex(case["kind"])
    initial = ComplexValue(99.0, -99.0)
    if case["layout"] == "array":
        types = [complex_type] * case["count"]
        plan = ReadPlan.from_types(*types, initial=(initial,) * case["count"])
    elif case["layout"] == "mixed":
        plan = ReadPlan.from_types(
            Integer(),
            complex_type,
            Real(8),
            Character(6),
            complex_type,
            initial=(9, initial, 98.0, "INIT  ", initial),
        )
    else:
        plan = ReadPlan(
            Field("n", Integer(), 2),
            Repeat(
                "z",
                complex_type,
                lambda context: max(0, context["n"]),
                initial=(initial,) * 16,
            ),
        )
    format = (
        None
        if case["engine"] == "binary"
        else "*" if case["engine"] == "list" else case["format"]
    )
    if reusable and format not in (None, "*"):
        format = Format(format)
    with reader:
        result = reader.execute(
            plan, format=format, **({} if case["engine"] == "binary" else controls)
        )
        if case["layout"] == "dependent" and case["data"].strip().startswith("2 /"):
            assert result.unexpanded_groups[0].marker is UNCHANGED
        observed = {"first_condition": result.condition.value}
        if result.condition is IOCondition.OK:
            for index, item in enumerate(result.destinations, 1):
                if item.type.family == "complex":
                    width = item.type.model["component_storage_bits"]
                    value = (
                        representation_bits(item.value.real, width)
                        + ":"
                        + representation_bits(item.value.imag, width)
                    )
                elif item.type.family == "real":
                    value = representation_bits(item.value, item.type.storage_bits)
                elif item.type.family == "character":
                    value = "hex:" + item.value.encode("latin-1").hex().upper()
                else:
                    value = str(item.value)
                observed[f"value_{index}"] = value
        if transport == "forward" and case["post"] in ("rewind", "backspace"):
            return observed
        recovery = case["post"] == "rewind"
        if recovery:
            reader.rewind()
        elif case["post"] == "backspace":
            reader.backspace()
        if (
            result.condition is IOCondition.OK
            or recovery
            or case["source"] != "external"
        ):
            if case["engine"] == "binary":
                following = reader.read_result(Integer(), format=None)
                if following.condition is IOCondition.OK:
                    observed["next_integer"] = str(following.values[0])
            else:
                following = reader.read_result(Character(6), format="(A6)")
                if following.condition is IOCondition.OK:
                    observed["next_hex"] = (
                        "hex:" + following.values[0].encode("latin-1").hex().upper()
                    )
            observed["next_condition"] = following.condition.value
        return observed
