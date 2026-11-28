"""Capture whole list-directed statements and their following read."""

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

from tests.reference.list_cases import PROGRAM, arguments, cases
from tests.reference.runner import CompilerRunner, ReferenceError, identify_compiler, parse_protocol, sha256
from tools.probe_conversion import catalogue_hash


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
    observations = {}
    with tempfile.TemporaryDirectory(prefix="fortranread-list-probe-") as temporary:
        directory = Path(temporary)
        executable = runner.compile(PROGRAM, directory)
        path = directory / "input.dat"
        for item in items:
            path.write_bytes(item["data"].encode("latin-1"))
            observations[item["id"]] = parse_protocol(runner.run(executable, directory, *arguments(item, path)))
    return {
        "schema_version": 1, "profile_id": baseline["id"],
        "captured_utc": datetime.now(timezone.utc).isoformat(),
        "compiler": compiler.as_dict(), "flags": list(runner.flags),
        "program_sha256": sha256(PROGRAM), "catalogue_sha256": catalogue_hash(items),
        "cases": items, "observations": observations, "commands": runner.records,
        "classification": {
            "language": "Separators, nulls, slash, character lengths and continuations, dependent input lists and statement boundaries.",
            "processor": "Non-null repeats require equal type and kind, but permit different character lengths; repeat counts are limited to 200000000. A final slash on an unterminated external record can request EOF lookahead.",
            "internal": "The internal scanner treats LF/CR as whitespace outside quotes and omits them inside quotes; internal 0xff terminates character input and changes unterminated-quote handling for the remainder of that statement.",
            "termination": "The Python result leaves unentered dependent extents unexpanded; it does not evaluate callbacks merely to reproduce initialized oracle arrays.",
            "validity": "Only successful reads expose values. All oracle destinations have defined initial states, including the following character read.",
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", default="gfortran")
    parser.add_argument("--output-dir", type=Path, default=Path("build/list-reference"))
    args = parser.parse_args()
    try:
        result = capture(args.compiler)
    except ReferenceError as error:
        parser.exit(1, f"List-directed capture failed: {error}\n")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    output = args.output_dir / "list-directed.json"
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print(output)


if __name__ == "__main__":
    main()
