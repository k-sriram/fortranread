"""Capture explicit-format statement and positioning evidence for M6."""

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

from tests.reference.formatted_cases import PROGRAM, arguments, cases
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
    with tempfile.TemporaryDirectory(prefix="fortranread-formatted-probe-") as temporary:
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
            "language": "A/I/F/E editing, finite repeats, nested reversion, position and slash controls, dependent lists, empty lists, and internal per-statement restart.",
            "padding": "Integer editing interprets virtual blanks. Real and A editing use the available field. Nonempty internal records ignore PAD=NO, while zero-length internal data reads with PAD=NO detect EOF.",
            "external": "In decimal POINT mode a comma terminates an external numeric field early; COMMA mode does not give semicolon that role. PAD=NO detects raw -2 at a short terminated record (normalized ERROR for advancing input), or EOF on a short unterminated record. X crossing a terminated boundary enables virtual blanks; PAD=NO X reaching an unterminated boundary detects EOF.",
            "internal": "Scalar internal slash/reversion defers exhaustion until transfer; array internal transitions check immediately. Zero-length scalar and empty-array initial PAD=YES fields are virtual blanks; array transitions still check their record bounds.",
            "modes": "BN/BZ, DC/DP and ROUND controls are scoped to a statement and retained during reversion; the measured real-conversion policy remains applicable.",
            "validity": "All backing destinations have defined initial values. Only successful input exposes them. A following A6 read checks completion and internal restart. IOSTAT and IOMSG are retained as processor evidence, not portable API messages.",
            "boundary": "GNU A editing into noncharacter storage is outside the typed editing contract; storage reinterpretation is deferred.",
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", default="gfortran")
    parser.add_argument("--output-dir", type=Path, default=Path("build/formatted-reference"))
    args = parser.parse_args()
    try:
        result = capture(args.compiler)
    except ReferenceError as error:
        parser.exit(1, f"Formatted capture failed: {error}\n")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    output = args.output_dir / "formatted.json"
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print(output)


if __name__ == "__main__":
    main()
