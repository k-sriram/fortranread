"""Comparable record traces; padding here is the probe's explicit A8 format."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROGRAM = ROOT / "tests/reference/programs/source_sequences.f90"
FIXTURE = ROOT / "tests/fixtures/reference/source-sequences.json"
INPUT = b"A\n\nB"


# These expectations are stated independently of captured compiler output.
def padded(text):
    return "OK " + text.ljust(8).encode("latin-1").hex().upper()


EXPECTED = {
    "first": padded("A"),
    "blank": padded(""),
    "blank_again": padded(""),
    "last": padded("B"),
    "endfile": "EOF",
    "endfile_again": "EOF",
    "last_again": padded("B"),
    "rewound": padded("A"),
    "blank_after_rewind": padded(""),
    "last_after_rewind": padded("B"),
    "endfile_after_rewind": "EOF",
    "past_endfile": "ERROR",
    "recovered": padded("A"),
    "internal_eof": "EOF",
    "internal_after_eof": padded("17  "),
    "internal_error": "ERROR",
    "internal_after_error": padded("oops"),
}

INPUTS = {
    "lf": b"A\n\nB\n",
    "lf_unterminated": b"A\n\nB",
    "crlf": b"A\r\n\r\nB\r\n",
    "crlf_unterminated": b"A\r\n\r\nB",
    "mixed_cr": b"A\r\n\rB",
    "cr": b"A\r\rB\r",
    "cr_unterminated": b"A\r\rB",
}


def expected_for(name):
    result = dict(EXPECTED)
    if name == "mixed_cr":
        result["last_again"] = padded("")
    elif name in ("cr", "cr_unterminated"):
        result.update(
            {
                "blank_again": padded("A"),
                "last": padded(""),
                "endfile": padded("B"),
                "endfile_again": padded("A"),
                "last_again": padded("A"),
            }
        )
    return result


def trace(source):
    from fortranread import IOCondition

    observations = {}

    def record(name):
        source.begin()
        event = source.next_record()
        source.complete()
        observations[name] = (
            padded(event.record.text)
            if event.condition is IOCondition.OK
            else event.condition.value
        )

    source.backspace()
    record("first")
    record("blank")
    source.backspace()
    record("blank_again")
    record("last")
    record("endfile")
    source.backspace()
    record("endfile_again")
    source.backspace()
    source.backspace()
    record("last_again")
    source.rewind()
    record("rewound")
    record("blank_after_rewind")
    record("last_after_rewind")
    record("endfile_after_rewind")
    record("past_endfile")
    source.rewind()
    record("recovered")
    return observations
