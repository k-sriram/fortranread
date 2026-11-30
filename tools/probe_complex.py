"""Capture complex models and three-engine sequences on the named reference build."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.reference.complex_cases import (
    PROGRAM,
    arguments,
    binary_data,
    cases,
    stored_values,
)
from tests.reference.runner import (
    CommandFailed,
    CompilerRunner,
    ReferenceError,
    capture_profile,
    identify_compiler,
    parse_protocol,
    run_command,
    sha256,
)
from tools.probe_conversion import catalogue_hash


def capture(compiler_name, *, reference_profile=None):
    compiler = identify_compiler(compiler_name)
    baseline = capture_profile(compiler, reference_profile)
    items = cases()
    observations, files, commands = {}, {}, []
    with tempfile.TemporaryDirectory(prefix="fortranread-complex-") as temporary:
        directory = Path(temporary)
        runners = {}
        for framing, extra in [
            ("baseline", ()),
            ("chained8", ("-fmax-subrecord-length=8",)),
            ("chained3", ("-fmax-subrecord-length=3",)),
        ]:
            runner = CompilerRunner(compiler)
            executable = runner.compile(PROGRAM, directory / framing, extra_flags=extra)
            runners[framing] = runner, executable
            if framing == "baseline":
                measurements = parse_protocol(
                    runner.run(executable, directory, "measure")
                )
            for kind in [4, 8]:
                path = directory / f"{framing}_{kind}.hex"
                path.write_text(
                    "\n".join(bit for pair in stored_values(kind) for bit in pair)
                    + "\n"
                )
                recipe = dict(
                    engine="write",
                    kind=kind,
                    source="external",
                    layout="array",
                    count=6,
                    format="*",
                    decimal="POINT",
                    blank="NULL",
                    pad="YES",
                    rounding="PROCESSOR_DEFINED",
                    post="none",
                    records=None,
                )
                for layout in ["array", "mixed", "dependent"]:
                    recipe["layout"] = layout
                    runner.run(executable, directory, *arguments(recipe, path))
                    raw = Path(str(path) + ".bin").read_bytes()
                    key = f"{framing}_{kind}" + (
                        "" if layout == "array" else "_" + layout
                    )
                    files[key] = dict(
                        hex=raw.hex().upper(),
                        sha256=hashlib.sha256(raw).hexdigest(),
                        kind=kind,
                        extra_flags=list(extra),
                        layout=layout,
                        recipe_values=[list(pair) for pair in stored_values(kind)],
                    )
        path = directory / "input.dat"
        for case in items:
            path.write_bytes(
                binary_data(case, files)
                if case["engine"] == "binary"
                else case["data"].encode("latin-1")
            )
            runner, executable = runners["baseline"]
            if case["engine"] == "binary" and case["mutation"] != "normal":
                command = [str(executable.resolve()), *arguments(case, path)]
                try:
                    record = run_command(
                        command, cwd=directory, timeout=3, env=runner._environment()
                    )
                except CommandFailed as error:
                    if not isinstance(error.__cause__, subprocess.TimeoutExpired):
                        raise ReferenceError(f"{case['id']}: {error}") from error
                    runner.records.append(
                        dict(
                            operation="execute-timeout",
                            argv=command,
                            cwd=str(directory),
                            timeout_seconds=3,
                            case_id=case["id"],
                        )
                    )
                    observations[case["id"]] = {"native_timeout_seconds": "3"}
                else:
                    record.update(
                        operation="execute",
                        path_prepend=str(Path(compiler.executable).parent),
                    )
                    runner.records.append(record)
                    observations[case["id"]] = parse_protocol(record["stdout"])
            else:
                observations[case["id"]] = parse_protocol(
                    runner.run(executable, directory, *arguments(case, path))
                )
            if case["source"] == "array":
                prepared = (directory / "prepared-records.bin").read_bytes()
                if prepared != case["data"].encode("latin-1"):
                    raise ReferenceError(
                        f"{case['id']}: internal-array preparation changed the input bytes"
                    )
                observations[case["id"]]["array_preparation_sha256"] = hashlib.sha256(
                    prepared
                ).hexdigest()
        for runner, _ in runners.values():
            commands.extend(runner.records)
    return dict(
        schema_version=1,
        profile_id=baseline["id"],
        policy_id=(
            "gnu-15.1.0-mingw32-v1"
            if reference_profile is None
            else reference_profile.get("policy_id")
        ),
        captured_utc=datetime.now(timezone.utc).isoformat(),
        compiler=compiler.as_dict(),
        flags=list(runners["baseline"][0].flags),
        program_sha256=sha256(PROGRAM),
        catalogue_sha256=catalogue_hash(items),
        measurements=measurements,
        files=files,
        cases=items,
        observations=observations,
        commands=commands,
        classification={
            "language": "One complex destination transfers two real components. Whole-value null/repetition, real edit control and sequential logical records retain shared statement semantics.",
            "representation": "Default/available complex kinds, component kinds and storage sizes are measured. Byte order is recorded for the two supported models. Transfer prints component bits without evaluating NaNs.",
            "processor": "List-pair grammar, special values, modes, short records, EOF/error and following reads are native observations; failed destinations are never printed.",
            "scope": "Complex kinds with binary32/64 components are exact runtime contracts. Wider kinds remain measured only, without a carrier or presumed component order.",
            "typed_edits": "Unchecked GNU A/L component-storage transfers are recorded separately; the library's typed complex contract requires real edits.",
            "damaged_input": "Malformed chained-record probes have a three-second native process limit. Native timeouts are recorded without invented values or conditions; Python requested-data failures remain bounded.",
        },
    )


def measurement_supplement(evidence, evidence_sha256):
    measurements = evidence["measurements"]
    models = {}
    for kind in (4, 8, 10, 16):
        models[str(kind)] = dict(
            component_kind=int(measurements[f"component_{kind}"]),
            storage_bits=int(measurements[f"storage_{kind}"]),
            component_storage_bits=int(measurements[f"component_storage_{kind}"]),
            component_order=["real", "imag"] if kind in (4, 8) else None,
            sample_hex=measurements.get(f"bytes_{kind}"),
        )
    # This policy's sample independently distinguishes component and byte order.
    if (
        models["4"]["sample_hex"] != "0000A03F000020C0"
        or models["8"]["sample_hex"] != "000000000000F43F00000000000004C0"
    ):
        raise ReferenceError(
            "Measured complex component layout differs from the approved policy."
        )
    return dict(
        schema_version=1,
        policy_id=evidence["policy_id"],
        profile_id=evidence["profile_id"],
        catalogue=dict(
            default_complex=int(measurements["default_complex"]),
            complex_kinds=[4, 8, 10, 16],
        ),
        models=models,
        provenance=dict(
            evidence_path="tests/fixtures/reference/complex.json",
            evidence_sha256=evidence_sha256,
            program_sha256=evidence["program_sha256"],
            flags=evidence["flags"],
            captured_utc=evidence["captured_utc"],
            compiler=evidence["compiler"],
        ),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", default="gfortran")
    parser.add_argument(
        "--output-dir", type=Path, default=ROOT / "build/complex-reference"
    )
    args = parser.parse_args()
    try:
        evidence = capture(args.compiler)
    except ReferenceError as error:
        parser.exit(1, f"Complex capture failed: {error}\n")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    path = args.output_dir / "complex.json"
    path.write_text(
        json.dumps(evidence, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    supplement = measurement_supplement(evidence, sha256(path))
    (args.output_dir / "complex-supplement.json").write_text(
        json.dumps(supplement, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(f"Captured {len(evidence['cases'])} complex sequences: {path}")


if __name__ == "__main__":
    main()
