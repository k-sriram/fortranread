import json

import pytest

from fortranread import FormattedSource
from tests.reference.runner import CompilerRunner, parse_protocol, sha256
from tests.reference.source_sequences import (
    FIXTURE,
    INPUTS,
    PROGRAM,
    expected_for,
    trace,
)


@pytest.mark.reference
def test_source_sequences_match_compiler(reference_compiler, tmp_path):
    frozen = json.loads(FIXTURE.read_text(encoding="utf-8"))
    runner = CompilerRunner(reference_compiler)
    executable = runner.compile(PROGRAM, tmp_path)
    assert sha256(PROGRAM) == frozen["program_sha256"]
    for name, data in INPUTS.items():
        source_path = tmp_path / f"{name}.dat"
        source_path.write_bytes(data)
        output = parse_protocol(runner.run(executable, tmp_path, str(source_path)))
        assert output == frozen["cases"][name]["observations"] == expected_for(name)
        with FormattedSource.open(source_path) as source:
            observations = trace(source)
        assert observations == {
            key: value
            for key, value in output.items()
            if not key.startswith("internal_")
        }
