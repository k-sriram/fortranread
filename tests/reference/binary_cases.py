"""Compiler-written binary fixtures and logical-record operation sequences."""

import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROGRAM = ROOT / "tests/reference/programs/binary.f90"
FIXTURE = ROOT / "tests/fixtures/reference/binary.json"
VARIANTS = {
    "default": (),
    "chain8": ("-fmax-subrecord-length=8",),
    "chain3": ("-fmax-subrecord-length=3",),
}
FILES = (
    "sequence",
    "mixed",
    "empty",
    "nothing",
    "integers",
    "logicals",
    "real4",
    "real8",
    "characters",
    "dependent",
    "nested",
    "matrix",
    "zero",
    "short_dependent",
    "large",
)


def step(label, operation, count=1, length=0):
    return dict(label=label, operation=operation, count=count, length=length)


def cases():
    result = []

    def add(identifier, file, *steps, raw=None):
        item = dict(id=identifier, file=file, steps=list(steps))
        if raw is not None:
            item["raw_hex"] = raw.hex()
        result.append(item)

    for count in range(6):
        reads = [step("first", "integers", count)]
        if count > 3:
            reads.append(step("reset", "rewind"))
        reads += [
            step("next", "integers"),
            step("again", "rewind"),
            step("all", "integers", 3),
        ]
        add(f"partial_{count}", "sequence", *reads)
    add(
        "positioning",
        "sequence",
        step("bof", "backspace"),
        step("first", "integers"),
        step("second", "integers"),
        step("back1", "backspace"),
        step("back2", "backspace"),
        step("all", "integers", 3),
        step("back3", "backspace"),
        step("partial", "integers", 2),
        step("last", "integers"),
        step("eof", "integers"),
        step("end_back", "backspace"),
        step("eof_again", "integers"),
        step("end_back2", "backspace"),
        step("data_back", "backspace"),
        step("last_again", "integers"),
        step("eof_last", "integers"),
        step("past", "integers"),
        step("recover", "rewind"),
        step("start", "integers"),
    )
    for operation in ("empty", "integers", "characters"):
        add(
            f"nothing_{operation}",
            "nothing",
            step("first", operation, 0),
            step("back", "backspace"),
            step("again", operation, 0),
        )
    add(
        "empty_records",
        "empty",
        step("first", "empty"),
        step("zero", "characters", 1, 0),
        step("last", "integers"),
        step("back1", "backspace"),
        step("back2", "backspace"),
        step("empty_again", "empty"),
        step("last_again", "integers"),
    )
    add(
        "empty_oversized",
        "empty",
        step("bad", "integers"),
        step("reset", "rewind"),
        step("first", "empty"),
        step("bad2", "integers"),
        step("reset2", "rewind"),
        step("skip", "empty"),
    )
    for operation, file in (
        ("integer_kinds", "integers"),
        ("logical_kinds", "logicals"),
    ):
        add(
            operation,
            file,
            step("first", operation),
            step("second", operation),
            step("back", "backspace"),
            step("second_again", operation),
            step("reset", "rewind"),
            step("first_again", operation),
        )
    add(
        "mixed",
        "mixed",
        step("first", "mixed"),
        step("last", "integers"),
        step("reset", "rewind"),
        step("first_again", "mixed"),
    )
    add("mixed_partial", "mixed", step("first", "integers"), step("last", "integers"))
    for operation, file in (("singles", "real4"), ("doubles", "real8")):
        for count in (0, 1, 3, 8, 10, 11, 12, 13, 16):
            add(
                f"{file}_{count}",
                file,
                step("first", operation, count),
                step("eof", "integers"),
                step("reset", "rewind"),
                step("all", operation, 16),
            )
    for count, length in (
        (0, 1),
        (1, 0),
        (1, 1),
        (1, 3),
        (1, 6),
        (1, 256),
        (16, 1),
        (2, 256),
    ):
        reads = [step("first", "characters", count, length)]
        if count * length > 256:
            reads += [step("reset", "rewind"), step("skip", "empty")]
        reads += [step("last", "characters", 1, 3)]
        add(f"characters_{count}_{length}", "characters", *reads)
    for file in ("dependent", "nested"):
        add(
            file,
            file,
            step("first", file),
            step("last", "integers"),
            step("reset", "rewind"),
            step("again", file),
        )
    add(
        "matrix",
        "matrix",
        step("first", "matrix"),
        step("last", "integers"),
        step("reset", "rewind"),
        step("again", "matrix"),
    )
    add("zero_trip", "zero", step("first", "dependent"), step("last", "integers"))
    add(
        "short_dependent",
        "short_dependent",
        step("bad", "dependent"),
        step("reset", "rewind"),
        step("first", "integers"),
        step("last", "integers"),
    )
    add(
        "large_skip",
        "large",
        step("first", "empty"),
        step("last", "integers"),
        step("reset", "rewind"),
        step("prefix", "characters", 1, 6),
        step("last_again", "integers"),
    )
    payload = struct.pack("<3i", 1, 2, 3)
    record = struct.pack("<i", 12) + payload + struct.pack("<i", 12)
    following = struct.pack("<3i", 4, -7, 4)
    for size in (0, 1, 2, 3):
        if size:
            add(
                f"header_truncated_{size}",
                "synthetic",
                step("first", "integers"),
                raw=record[:size],
            )
        add(
            f"trailer_truncated_{size}",
            "synthetic",
            step("first", "integers", 3),
            step("next", "integers"),
            raw=record[: 16 + size],
        )
    for size in (0, 1, 3, 4, 5, 8, 11):
        for count in (1, 3):
            add(
                f"payload_truncated_{size}_{count}",
                "synthetic",
                step("first", "integers", count),
                step("reset", "rewind"),
                raw=record[: 4 + size],
            )
    for trailer in (0, 4, -12, 2147483647):
        add(
            f"trailer_value_{trailer}",
            "synthetic",
            step("first", "integers"),
            step("next", "integers"),
            raw=record[:16] + struct.pack("<i", trailer) + following,
        )
    for length in (0, 1, 4, 8, 16, 2147483647):
        add(
            f"header_value_{length}",
            "synthetic",
            step("first", "integers"),
            raw=struct.pack("<i", length) + record[4:],
        )
    return result


def controls(case):
    return "".join(
        f'{s["label"]} {s["operation"]} {s["count"]} {s["length"]}\n'
        for s in case["steps"]
    )


def python_observation(case, data, *, forward=False, profile=None):
    from io import BytesIO

    from fortranread import (
        Character,
        Field,
        FortranReader,
        Integer,
        IOCondition,
        Logical,
        ReadPlan,
        Real,
        Repeat,
    )

    if forward:

        class Forward:
            def __init__(self):
                self.buffer = BytesIO(data)

            def read(self, n):
                return self.buffer.read(min(n, 3))

            def seekable(self):
                return False

        stream = Forward()
    else:
        stream = BytesIO(data)
    reader = FortranReader.from_stream(stream, profile=profile, form="unformatted")
    observations = {}
    for s in case["steps"]:
        label, operation = s["label"], s["operation"]
        if operation in ("rewind", "backspace"):
            getattr(reader, operation)()
            observations[label + ".condition"] = "OK"
            continue
        count, length = s["count"], s["length"]
        standard = {
            "integers": Integer(),
            "singles": Real(),
            "doubles": Real(8),
            "logicals": Logical(),
            "characters": Character(length),
        }
        if operation in standard:
            result = reader.read_result(*((standard[operation],) * count), format=None)
            pairs = list(enumerate(result.destinations, 1))
        elif operation in ("integer_kinds", "logical_kinds", "mixed", "empty"):
            types = (
                (Integer(1), Integer(2), Integer(), Integer(8), Integer(16))
                if operation == "integer_kinds"
                else (
                    (Logical(1), Logical(2), Logical(), Logical(8), Logical(16))
                    if operation == "logical_kinds"
                    else (
                        (
                            Integer(),
                            Real(),
                            Real(8),
                            Logical(1),
                            Logical(),
                            Character(6),
                        )
                        if operation == "mixed"
                        else ()
                    )
                )
            )
            result = reader.read_result(*types, format=None)
            pairs = list(enumerate(result.destinations, 1))
        elif operation == "matrix":
            plan = ReadPlan(
                Repeat(
                    "columns",
                    ReadPlan(Field("r1", Integer()), Field("r2", Integer())),
                    3,
                )
            )
            result = reader.execute(plan, format=None)
            pairs = list(enumerate(result.destinations, 1))
        else:
            body = (
                Integer()
                if operation == "dependent"
                else ReadPlan(
                    Field("n", Integer()), Repeat("row", Integer(), lambda c: c["n"])
                )
            )
            plan = ReadPlan(
                Field("n", Integer()), Repeat("items", body, lambda c: c["n"])
            )
            result = reader.execute(plan, format=None)
            pairs = [(1, result.items[0])]
            if result.condition is IOCondition.OK:
                if operation == "dependent":
                    pairs.extend(enumerate(result.items[1].items, 2))
                else:
                    for k, group in enumerate(result.items[1].items, 1):
                        pairs.append((10 * k, group.items[0]))
                        pairs.extend(
                            (10 * k + j, item)
                            for j, item in enumerate(group.items[1].items, 1)
                        )
        observations[label + ".condition"] = result.condition.value
        if result.condition is IOCondition.OK:
            for index, destination in pairs:
                family = destination.type.family
                if family == "real":
                    encoded = destination.real.bits
                elif family == "character":
                    encoded = "hex:" + destination.value.encode("latin-1").hex().upper()
                elif family == "logical":
                    raw = destination.type.model[
                        "true_hex" if destination.value else "false_hex"
                    ]
                    encoded = f'{int.from_bytes(bytes.fromhex(raw),"little"):0{destination.type.storage_bits//4}X}'
                else:
                    encoded = str(destination.value)
                observations[f"{label}.value_{index}"] = encoded
    reader.close()
    return observations
