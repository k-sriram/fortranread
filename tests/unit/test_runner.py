import os
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from tests.reference.runner import (
    CommandFailed,
    Compiler,
    CompilerMismatch,
    CompilerRunner,
    CompilerUnavailable,
    ReferenceError,
    identify_compiler,
    parse_protocol,
    run_command,
)

ROOT = Path(__file__).resolve().parents[2]


def compiler():
    return Compiler(
        "unused", "15.1.0", "x86_64-w64-mingw32", "GNU Fortran", "0" * 64, None, {}
    )


def test_required_identity_and_runtime_environment():
    compiler().require_reference()
    with pytest.raises(CompilerMismatch, match="Required GNU"):
        replace(compiler(), version="14.1.0").require_reference()
    with pytest.raises(CompilerMismatch, match="Required GNU"):
        replace(compiler(), target="x86_64-linux-gnu").require_reference()
    with pytest.raises(CompilerMismatch, match="overrides"):
        replace(
            compiler(), environment={"GFORTRAN_CONVERT_UNIT": "big_endian"}
        ).require_reference()


def test_missing_compiler_does_not_launch_another_program():
    with pytest.raises(CompilerUnavailable, match="unavailable"):
        identify_compiler("fortranread-deliberately-missing-compiler")


def test_command_preserves_arguments_cwd_and_output(tmp_path):
    work = tmp_path / "directory with spaces"
    work.mkdir()
    argument = 'a value; with "quotes" and $characters'
    record = run_command(
        [
            sys.executable,
            "-c",
            "import os,sys; print(os.getcwd()); print(sys.argv[1])",
            argument,
        ],
        cwd=work,
    )
    lines = record["stdout"].splitlines()
    assert Path(lines[0]).resolve() == work.resolve()
    assert lines[1] == argument
    assert record["argv"][-1] == argument


def test_process_error_and_timeout_are_explicit(tmp_path):
    with pytest.raises(CommandFailed, match="expected stderr"):
        run_command(
            [
                sys.executable,
                "-c",
                "import sys; sys.stderr.write('expected stderr'); sys.exit(7)",
            ],
            cwd=tmp_path,
        )
    with pytest.raises(CommandFailed, match="could not finish"):
        run_command(
            [sys.executable, "-c", "import time; time.sleep(2)"],
            cwd=tmp_path,
            timeout=0.1,
        )


def test_protocol_keeps_character_hex_and_rejects_duplicates():
    assert parse_protocol("value 612020\r\ncondition OK\r\n") == {
        "value": "612020",
        "condition": "OK",
    }
    with pytest.raises(ReferenceError, match="duplicate"):
        parse_protocol("key first\nkey second\n")


def test_selected_compiler_directory_controls_child_runtime_lookup(
    tmp_path, monkeypatch
):
    import tests.reference.runner as module

    selected = replace(
        compiler(), executable=str(tmp_path / "selected gcc" / "gfortran.exe")
    )
    seen = []

    def fake_command(command, *, cwd, env):
        seen.append(env["PATH"].split(os.pathsep)[0])
        return {
            "argv": command,
            "cwd": str(cwd),
            "returncode": 0,
            "stdout": "",
            "stderr": "",
        }

    monkeypatch.setattr(module, "run_command", fake_command)
    source = tmp_path / "source.f90"
    source.write_text("program p\nend program\n")
    runner = CompilerRunner(selected)
    executable = runner.compile(source, tmp_path)
    runner.run(executable, tmp_path)
    assert seen == [str(tmp_path / "selected gcc")] * 2
    assert all(record["path_prepend"] == seen[0] for record in runner.records)


@pytest.mark.parametrize("requested", [False, True])
def test_pytest_compiler_is_required_only_when_requested(requested):
    command = [
        sys.executable,
        "-m",
        "pytest",
        "tests/reference",
        "--collect-only",
        "-q",
        "--fortran-compiler",
        "fortranread-deliberately-missing-compiler",
    ]
    if requested:
        command.append("--run-reference")
    process = subprocess.run(
        command, cwd=ROOT, capture_output=True, text=True, timeout=30
    )
    if requested:
        assert process.returncode != 0
        assert "compiler unavailable" in process.stderr.lower()
    else:
        assert process.returncode == 0, process.stdout + process.stderr
