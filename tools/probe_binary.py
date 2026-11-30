"""Capture compiler-generated unformatted files and binary read sequences."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.reference.binary_cases import FILES, PROGRAM, VARIANTS, cases, controls
from tests.reference.runner import (
    CompilerRunner,
    ReferenceError,
    capture_profile,
    identify_compiler,
    parse_protocol,
    sha256,
)
from tools.probe_conversion import catalogue_hash


def capture(compiler_name, *, reference_profile=None):
    compiler = identify_compiler(compiler_name)
    profile = capture_profile(compiler, reference_profile)
    items = cases()
    runner = CompilerRunner(compiler)
    fixtures = {}
    observations = {}
    with tempfile.TemporaryDirectory(prefix="fortranread-binary-probe-") as temporary:
        root = Path(temporary)
        for variant, flags in VARIANTS.items():
            directory = root / variant
            directory.mkdir()
            exe = runner.compile(PROGRAM, directory, extra_flags=flags)
            runner.run(exe, directory, "generate", str(directory))
            fixtures[variant] = {}
            for name in FILES:
                data = (directory / (name + ".bin")).read_bytes()
                fixtures[variant][name] = {
                    "hex": data.hex(),
                    "sha256": hashlib.sha256(data).hexdigest(),
                    "bytes": len(data),
                }
            observed = {}
            control_path = directory / "control.txt"
            for case in items:
                if "raw_hex" in case:
                    if variant != "default":
                        continue
                    path = directory / "corrupt.bin"
                    path.write_bytes(bytes.fromhex(case["raw_hex"]))
                else:
                    path = directory / (case["file"] + ".bin")
                control_path.write_text(controls(case), encoding="ascii", newline="\n")
                observed[case["id"]] = parse_protocol(
                    runner.run(exe, directory, "read", str(path), str(control_path))
                )
            observations[variant] = observed
    return {
        "schema_version": 1,
        "profile_id": profile["id"],
        "captured_utc": datetime.now(timezone.utc).isoformat(),
        "compiler": compiler.as_dict(),
        "flags": list(runner.flags),
        "program_sha256": sha256(PROGRAM),
        "catalogue_sha256": catalogue_hash(items),
        "variants": {
            name: {
                "flags": list(flags),
                "byte_order": "little",
                "record_marker_bytes": 4,
            }
            for name, flags in VARIANTS.items()
        },
        "cases": items,
        "fixtures": fixtures,
        "observations": observations,
        "commands": runner.records,
        "classification": {
            "records": "Compiler-written default and 8/3-byte maximum payload subrecords; logical records remain independent of those boundaries.",
            "values": "Declared signed integer kinds, canonical logical kinds, byte character units, binary32/binary64 including signaling and payload NaNs; binary transfer performs no rounding.",
            "completion": "Short and empty reads skip the remainder of their logical record; forward reads use leading lengths and skip trailing markers without checking their values.",
            "malformed": "Raw mutations retain native observations. Seekable completion may skip absent suffixes; requested missing payload and incomplete leading markers diagnose errors. Forward-only EOF during discard is detected rather than repeating an empty read indefinitely.",
            "position": "BACKSPACE follows trailing markers, including chained records; EOF/backspace/rewind sequences use the shared lifecycle model.",
            "validity": "Only successful reads expose values. All backing destinations are initialized; real/logical observations use TRANSFER bits without evaluating NaNs or noncanonical logical truth.",
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", default="gfortran")
    parser.add_argument(
        "--output-dir", type=Path, default=Path("build/binary-reference")
    )
    args = parser.parse_args()
    try:
        result = capture(args.compiler)
    except ReferenceError as error:
        parser.exit(1, f"Binary capture failed: {error}\n")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    output = args.output_dir / "binary.json"
    output.write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(output)


if __name__ == "__main__":
    main()
