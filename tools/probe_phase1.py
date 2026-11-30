"""Reproduce executable mappings for every audited Phase 1 read operation."""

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

from tests.reference.formatted_cases import PROGRAM as FORMATTED
from tests.reference.formatted_cases import arguments
from tests.reference.integration_cases import PROGRAM as INTEGRATION
from tests.reference.integration_cases import legacy_cases
from tests.reference.phase1_cases import (
    CATALOGUE,
    native_program,
    operation,
    witness_rows,
)
from tests.reference.runner import (
    CompilerRunner,
    ReferenceError,
    capture_profile,
    identify_compiler,
    parse_protocol,
)
from tools.probe_conversion import catalogue_hash


def capture(compiler_name, *, reference_profile=None):
    compiler = identify_compiler(compiler_name)
    capture_profile(compiler, reference_profile)
    catalogue = json.loads(CATALOGUE.read_text(encoding="utf-8"))
    if reference_profile is None and compiler.sha256 != catalogue["compiler"]["sha256"]:
        raise ReferenceError(
            "Compiler executable differs from the reviewed source catalogue."
        )
    rows = catalogue["operations"]
    witnesses = witness_rows(rows)
    program = native_program(witnesses)
    runner = CompilerRunner(compiler)
    fixtures = {}
    observations = {}
    legacy_observations = {}
    with tempfile.TemporaryDirectory(prefix="fortranread-phase1-") as temporary:
        directory = Path(temporary)
        path = directory / "phase1.f90"
        path.write_text(program, encoding="utf-8", newline="\n")
        executable = runner.compile(path, directory)
        observed = parse_protocol(runner.run(executable, directory, str(directory)))
        for index, row in enumerate(witnesses):
            data = (directory / f"case_{index}.dat").read_bytes()
            fixtures[row["id"]] = dict(
                hex=data.hex().upper(), sha256=hashlib.sha256(data).hexdigest()
            )
            prefix = row["id"] + "."
            observations[row["id"]] = {
                key[len(prefix) :]: value
                for key, value in observed.items()
                if key.startswith(prefix)
            }
        executable = runner.compile(INTEGRATION, directory, name="integration")
        integration = parse_protocol(runner.run(executable, directory))
        executable = runner.compile(FORMATTED, directory, name="legacy_a")
        path = directory / "legacy.dat"
        for case in legacy_cases():
            path.write_bytes(case["data"].encode("latin-1"))
            legacy_observations[case["id"]] = parse_protocol(
                runner.run(executable, directory, *arguments(case, path))
            )
    specs = [{"id": row["id"], "operation": operation(row)} for row in rows]
    cases = [
        {
            "id": row["id"],
            "operation": operation(row),
            "initial_integer_state": row.get("witness_initial", {}),
        }
        for row in witnesses
    ]
    return dict(
        schema_version=1,
        captured_utc=datetime.now(timezone.utc).isoformat(),
        compiler=compiler.as_dict(),
        flags=list(runner.flags),
        inventory_sha256=catalogue["inventory_sha256"],
        program_sha256=hashlib.sha256(program.encode()).hexdigest(),
        operations_sha256=catalogue_hash(specs),
        cases=cases,
        fixtures=fixtures,
        observations=observations,
        integration=integration,
        integration_program_sha256=hashlib.sha256(INTEGRATION.read_bytes()).hexdigest(),
        legacy_cases=legacy_cases(),
        legacy_observations=legacy_observations,
        legacy_program_sha256=hashlib.sha256(FORMATTED.read_bytes()).hexdigest(),
        commands=runner.records,
        classification={
            "witnesses": "Original input-list expressions and compiler-resolved destination types, with small arrays and explicit external integer state equal to two; scientific computations are not executed.",
            "validity": "Only successful native reads expose destinations; real outputs use TRANSFER bits and character outputs preserve all byte units.",
            "extensions": "GNU A editing into real storage at four source locations is tested as a processor extension, not numeric conversion.",
            "connections": "Binary witnesses establish sequential unformatted connections. A separate native probe confirms implicit unformatted READ connects unit 53 to fort.53 as UNFORMATTED; an explicitly formatted connection instead produces ERROR.",
            "limits": "These bounded witnesses complement generic grammar, boundary, dependency and failure tests; they do not establish correctness or reachability of complete scientific programs.",
        },
    )


def completed_catalogue(catalogue, evidence):
    for row in catalogue["operations"]:
        row["api_mapping_status"] = "implemented"
        row["regression_status"] = "verified"
        row["api_operation"] = operation(row)
        row["regression"] = dict(
            fixture="tests/fixtures/reference/phase1.json",
            case_id=row["id"],
            test="tests/sequence/test_phase1_coverage.py::test_source_operation_matches_native_witness",
        )
        if "dependent-input-list" in row["features"]:
            row["regression"]["dependent_cases"] = [
                row["id"] + suffix for suffix in ("::zero", "::one")
            ]
        legacy = row["id"] in (
            "tlusty205.f:45047",
            "synspec51.f:17138",
            "synspec51.f:17088",
            "synspec51.f:7845",
        )
        row["classification"] = (
            "gnu-A-real-storage-extension" if legacy else "supported-typed-operation"
        )
        row["connection_resolution"] = dict(
            status="resolved",
            form=row["api_operation"]["form"],
            access="sequential",
            assumption=(
                "The local formatted OPEN is not executed. GNU implicitly connects an unopened numeric unit for unformatted READ to fort.53 with FORM=UNFORMATTED, or the caller may prepare that connection. A previously formatted connection is incompatible. The Python caller explicitly supplies the binary path/stream."
                if row["connection_questions"]
                else (
                    "Internal fixed-length character record."
                    if row["source_kind"] == "internal-file"
                    else "Caller supplies the matching sequential connection; indices and bounds are application state."
                )
            ),
            evidence=(
                "tests/fixtures/reference/phase1.json::integration"
                if row["connection_questions"]
                else "tests/fixtures/reference/phase1.json::" + row["id"]
            ),
        )
    catalogue["status"] = "reader-validated"
    catalogue["runtime_mapping"] = dict(
        milestone="M8",
        statement_count=len(catalogue["operations"]),
        witness_operations_sha256=evidence["operations_sha256"],
        boundary="All audited read operations are mapped. Scientific computations, array storage association and application path reachability are outside the reader contract.",
    )
    return catalogue


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", default="gfortran")
    parser.add_argument(
        "--output-dir", type=Path, default=Path("build/phase1-reference")
    )
    args = parser.parse_args()
    try:
        evidence = capture(args.compiler)
    except ReferenceError as error:
        parser.exit(1, f"Phase 1 capture failed: {error}\n")
    catalogue = completed_catalogue(
        json.loads(CATALOGUE.read_text(encoding="utf-8")), evidence
    )
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for name, data in (
        ("phase1.json", evidence),
        ("phase1-operations.json", catalogue),
    ):
        output = args.output_dir / name
        output.write_text(
            json.dumps(data, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        print(output)


if __name__ == "__main__":
    main()
