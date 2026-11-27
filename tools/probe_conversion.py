"""Capture M4 scalar conversion evidence without replacing reviewed fixtures."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.reference.conversion_cases import PROGRAM, write_inputs
from tests.reference.conversion_catalogue import cases
from tests.reference.runner import CompilerRunner, ReferenceError, identify_compiler, parse_protocol, sha256


def catalogue_hash(items):
    data = json.dumps(items, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def capture(compiler_name):
    compiler = identify_compiler(compiler_name)
    compiler.require_reference()
    baseline = json.loads((ROOT / "src/fortranread/data/profiles/"
                           "gfortran-15.1.0-x86_64-w64-mingw32.json").read_text(encoding="utf-8"))
    if compiler.sha256 != baseline["compiler"]["sha256"]:
        raise ReferenceError("Compiler executable differs from the recorded baseline build.")
    runtime = baseline["compiler"]["runtime"]
    if runtime is not None and (compiler.runtime is None or compiler.runtime["sha256"] != runtime["sha256"]):
        raise ReferenceError("Fortran runtime differs from the recorded baseline build.")
    items = cases()
    runner = CompilerRunner(compiler)
    with tempfile.TemporaryDirectory(prefix="fortranread-conversion-probe-") as temporary:
        directory = Path(temporary)
        path = directory / "conversion.dat"
        write_inputs(items, path)
        executable = runner.compile(PROGRAM, directory)
        observations = parse_protocol(runner.run(executable, directory, str(path)))
        expected = {item["id"]: item["expected"] for item in items}
        if observations != expected:
            differences = {key: (value, observations.get(key)) for key, value in expected.items()
                           if observations.get(key) != value}
            raise ReferenceError(f"Unexpected conversion observations: {differences}")
    return {
        "schema_version": 1, "profile_id": baseline["id"],
        "captured_utc": datetime.now(timezone.utc).isoformat(),
        "compiler": compiler.as_dict(), "flags": list(runner.flags),
        "program_sha256": sha256(PROGRAM), "catalogue_sha256": catalogue_hash(items),
        "cases": items, "observations": observations, "commands": runner.records,
        "classification": {
            "models": "Language-based exact values and measured binary32/binary64 representations.",
            "rounding": "This build's text input uses nearest-even for all six requested I/O modes; explicit directed/compatible requests are a measured deviation.",
            "range": "Finite overflow yields successful infinity and tiny inexact values can yield signed zero on this build.",
            "special": "Signed infinity and canonical quiet NaNs; accepted payload syntax depends on input style.",
            "exponents": "Q is an extension; formatted exponent magnitude is limited to 9999, unlike list-directed input.",
            "subnormals": "Measured deviation at enumerated exact subnormal midpoint carries; equivalent spellings and nearby non-ties are tested.",
            "scopes": "Scalar cases validate M4; list-lexing and record-padding observations are reserved for M5/M6.",
            "transport": "Fixed character buffers preserve inputs under the named -fno-automatic flags; A editing checks all 256 units.",
            "validity": "Every value observation is guarded by successful input; undefined destinations are never evaluated.",
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", default="gfortran")
    parser.add_argument("--output-dir", type=Path, default=Path("build/conversion-reference"))
    args = parser.parse_args()
    try:
        result = capture(args.compiler)
    except ReferenceError as error:
        parser.exit(1, f"Conversion reference capture failed: {error}\n")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    output = args.output_dir / "conversion.json"
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print(output)


if __name__ == "__main__":
    main()
