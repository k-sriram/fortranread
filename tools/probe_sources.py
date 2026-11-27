"""Capture M3 record/position traces without replacing checked-in evidence."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.reference.runner import CompilerRunner, ReferenceError, identify_compiler, parse_protocol, sha256
from tests.reference.source_sequences import INPUTS, PROGRAM, expected_for


def capture(compiler_name: str) -> dict:
    compiler = identify_compiler(compiler_name)
    compiler.require_reference()
    baseline = json.loads((ROOT / "src/fortranread/data/profiles/"
                           "gfortran-15.1.0-x86_64-w64-mingw32.json").read_text(encoding="utf-8"))
    if compiler.sha256 != baseline["compiler"]["sha256"]:
        raise ReferenceError("Compiler executable differs from the recorded baseline build.")
    runtime = baseline["compiler"]["runtime"]
    if runtime is not None and (compiler.runtime is None or runtime["sha256"] != compiler.runtime["sha256"]):
        raise ReferenceError("Fortran runtime differs from the recorded baseline build.")
    runner = CompilerRunner(compiler)
    cases = {}
    with tempfile.TemporaryDirectory(prefix="fortranread-source-probe-") as temporary:
        directory = Path(temporary)
        executable = runner.compile(PROGRAM, directory)
        for name, data in INPUTS.items():
            path = directory / f"{name}.dat"
            path.write_bytes(data)
            observations = parse_protocol(runner.run(executable, directory, str(path)))
            if observations != expected_for(name):
                raise ReferenceError(f"Unexpected source trace for {name}: {observations}")
            cases[name] = {"input_hex": data.hex(), "observations": observations}
    return {
        "schema_version": 1, "profile_id": baseline["id"],
        "captured_utc": datetime.now(timezone.utc).isoformat(),
        "compiler": compiler.as_dict(), "flags": list(runner.flags),
        "program_sha256": sha256(PROGRAM), "cases": cases, "commands": runner.records,
        "classification": {
            "record_units": "Processor convention: LF, CRLF and CR delimit records; final terminators are optional.",
            "positioning": "Fortran 2023 working draft 12.3.4.4 and 12.8.2-12.8.4 for LF/CRLF records.",
            "lone_cr_backspace": "Measured GNU extension: BACKSPACE uses LF boundaries even when forward input accepts lone CR.",
            "internal_restart": "Language rule: Fortran 2023 working draft 12.4.",
            "past_endfile": "Processor diagnosis of prohibited input after endfile; not a portable valid read.",
            "values": "Explicit A8 probe observations; padding in this comparison is not M3 target conversion.",
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", default="gfortran")
    parser.add_argument("--output-dir", type=Path, default=Path("build/source-reference"))
    args = parser.parse_args()
    try:
        result = capture(args.compiler)
    except ReferenceError as error:
        parser.exit(1, f"Source reference capture failed: {error}\n")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    output = args.output_dir / "source-sequences.json"
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print(output)


if __name__ == "__main__":
    main()
