"""Capture the M1 compiler baseline. Run with python tools/probe_processor.py."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.reference.fixtures import (
    FIXTURES,
    PROGRAMS,
    load_manifest,
    run_cases,
    validate_schema,
)
from tests.reference.probes import collect_models
from tests.reference.runner import (
    DEFAULT_FLAGS,
    CompilerRunner,
    ReferenceError,
    capture_profile,
    identify_compiler,
    sha256,
)


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def capture(
    compiler_name: str, output: Path, *, reference_profile=None, verify_expected=True
) -> tuple[dict, dict]:
    compiler = identify_compiler(compiler_name)
    selected = capture_profile(compiler, reference_profile)
    profile_id = selected["id"]
    runner = CompilerRunner(compiler)
    manifest = load_manifest()
    with tempfile.TemporaryDirectory(prefix="fortranread-probe-") as temporary:
        work = Path(temporary)
        catalogue, models = collect_models(runner, work)
        reports = run_cases(
            runner, work / "cases", manifest, verify_expected=verify_expected
        )
        observations = {
            "schema_version": 1,
            "profile_id": profile_id,
            "captured_utc": datetime.now(timezone.utc).isoformat(),
            "compiler": compiler.as_dict(),
            "catalogue": catalogue,
            "models": models,
            "cases": reports,
            "commands": runner.records,
            "case_manifest_sha256": sha256(FIXTURES / "cases.json"),
            "generated_model_source_sha256": sha256(work / "models.f90"),
        }
    by_id = {case["id"]: case for case in reports}

    def observation(identifier: str) -> dict:
        return by_id[identifier]["observations"]

    default_binary = by_id["binary-records"]["generated_files"]["records.bin"]["hex"]
    chained_binary = by_id["binary-chained-records"]["generated_files"]["records.bin"][
        "hex"
    ]
    # A known int32 payload distinguishes byte order, independently of native Python storage.
    payload = bytes.fromhex(default_binary)
    if payload[4:8] == bytes.fromhex("01000000"):
        byte_order = "little"
    elif payload[4:8] == bytes.fromhex("00000001"):
        byte_order = "big"
    else:
        raise ReferenceError(
            "The default framing is not the expected measured four-byte marker layout."
        )
    marker = int.from_bytes(payload[:4], byte_order, signed=True)
    if marker != 12 or len(payload) != 32:
        raise ReferenceError(
            "Unexpected default binary record framing; inspect the observation."
        )
    implementation = {
        "state": "unimplemented",
        "supported_operations": [],
        "supported_kinds": {
            name: [] for name in ("integer", "real", "logical", "character")
        },
    }
    observations_path = output / "observations.json"
    validate_schema(
        observations,
        FIXTURES / "observations-schema.json",
        processor_identity=reference_profile,
    )
    write_json(observations_path, observations)
    adapter_policy = {
        "status": "initial-policy-not-implemented",
        "path_and_binary_streams": "Preserve bytes; interpret record delimiters before decoding.",
        "decoded_text_streams": "Require an explicit lossless one-byte mapping and no newline translation.",
        "lossless_codec": "latin-1",
        "allowed_codepoints": [0, 255],
        "seek_positions": "Opaque text cookies must not be used in offset arithmetic.",
        "basis_cases": [
            "all-internal-character-codes",
            "all-external-data-codes",
            "external-multibyte-data",
        ],
    }
    profile = {
        "schema_version": 1,
        "id": profile_id,
        "status": "measured-reference-not-runtime-support",
        "compiler": compiler.as_dict(),
        "measured": {
            "catalogue": catalogue,
            "models": models,
            "connection_modes": observation("default-connection-modes"),
            "characters": {
                "default_kind": catalogue["default_character"],
                "unit_bits": models["character"][str(catalogue["default_character"])][
                    "unit_bits"
                ],
                "all_internal_codes_preserved": observation(
                    "all-internal-character-codes"
                )["character_hex"]
                == bytes(range(256)).hex().upper(),
                "all_external_data_codes_preserved": observation(
                    "all-external-data-codes"
                )["character_hex"]
                == bytes(i for i in range(256) if i not in (10, 13)).hex().upper(),
            },
            "external_records": {
                "lf": observation("records-lf"),
                "crlf": observation("records-crlf"),
                "cr": observation("records-cr"),
                "incomplete_final_record": observation("incomplete-final-record"),
                "embedded_cr": observation("embedded-cr-separator"),
            },
            "binary_sequential": {
                "byte_order": byte_order,
                "record_marker_bytes": 4,
                "default_hex": default_binary,
                "chained_hex": chained_binary,
                "chained_fixture_flags": ["-fmax-subrecord-length=8"],
            },
        },
        "adapter_policy": adapter_policy,
        "implementation": implementation,
        "provenance": {
            "observations_path": "tests/fixtures/reference/observations.json",
            "observations_sha256": sha256(observations_path),
            "program_sha256": {
                p.name: sha256(p) for p in sorted(PROGRAMS.glob("*.f90"))
            },
            "flags": list(DEFAULT_FLAGS),
        },
    }
    validate_schema(
        profile, FIXTURES / "profile-schema.json", processor_identity=reference_profile
    )
    write_json(output / (profile_id + ".json"), profile)
    return profile, observations


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", default="gfortran")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "build/reference")
    args = parser.parse_args(argv)
    try:
        profile, observations = capture(args.compiler, args.output_dir.resolve())
    except ReferenceError as exc:
        parser.exit(1, f"Reference capture failed: {exc}\n")
    print(
        f"Captured {len(observations['cases'])} cases for {profile['id']} in {args.output_dir}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
