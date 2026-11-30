import hashlib
import io
import json

import pytest

from fortranread import FormattedSource, IOCondition, TextStreamPolicy
from tests.reference.source_sequences import (
    EXPECTED,
    FIXTURE,
    INPUTS,
    PROGRAM,
    expected_for,
    trace,
)


@pytest.mark.parametrize("kind", ["binary", "opaque", "wrapper"])
def test_frozen_record_trace_and_program_provenance(kind):
    frozen = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert frozen["program_sha256"] == hashlib.sha256(PROGRAM.read_bytes()).hexdigest()
    assert frozen["compiler"]["version"] == "15.1.0"
    assert frozen["compiler"]["target"] == "x86_64-w64-mingw32"
    assert "Measured GNU extension" in frozen["classification"]["lone_cr_backspace"]
    assert "prohibited" in frozen["classification"]["past_endfile"]
    for name, data in INPUTS.items():
        expected = expected_for(name)
        assert frozen["cases"][name]["observations"] == expected
        assert frozen["cases"][name]["input_hex"] == data.hex()
        if kind == "binary":
            stream, policy = io.BytesIO(data), None
        elif kind == "wrapper":
            stream = io.TextIOWrapper(io.BytesIO(data), encoding="latin-1", newline="")
            policy = TextStreamPolicy()
        else:
            from tests.sequence.test_sources import OpaqueText

            stream, policy = OpaqueText(data.decode("latin-1")), TextStreamPolicy()
        with FormattedSource.from_stream(stream, text_policy=policy) as source:
            observed = trace(source)
        assert observed == {
            key: value
            for key, value in expected.items()
            if not key.startswith("internal_")
        }


def test_internal_condition_restart_matches_record_observations():
    for data, condition, name in (
        ("17  ", IOCondition.EOF, "internal_after_eof"),
        ("oops", IOCondition.ERROR, "internal_after_error"),
    ):
        with FormattedSource.internal(data) as source:
            source.begin()
            source.next_record()
            if condition is IOCondition.EOF:
                source.next_record()
            source.complete(condition)
            source.begin()
            record = source.next_record().record
            source.complete()
            assert (
                "OK " + record.text.ljust(8).encode("latin-1").hex().upper()
                == EXPECTED[name]
            )
