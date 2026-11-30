"""Validate and execute declarative reference cases."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from .runner import CompilerRunner, ReferenceError, parse_protocol, sha256

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests/fixtures/reference"
PROGRAMS = ROOT / "tests/reference/programs"


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def validate_schema(
    value: Any, schema_path: Path, *, processor_identity: dict[str, Any] | None = None
) -> None:
    """Validate capture structure, binding processor constants to an explicit selection.

    Without a selection, the frozen schemas retain their original Windows
    baseline constraints. Only identity constants change for another capture;
    required measurements, provenance and unimplemented status remain enforced.
    """
    schema = load_json(schema_path)
    if processor_identity is not None:
        identifier = {
            "profile-schema.json": "id",
            "observations-schema.json": "profile_id",
        }[schema_path.name]
        properties = schema["properties"]
        properties[identifier]["const"] = processor_identity["id"]
        for key in ("version", "target"):
            properties["compiler"]["properties"][key]["const"] = processor_identity[
                "compiler"
            ][key]
    Draft202012Validator.check_schema(schema)
    errors = sorted(
        Draft202012Validator(schema).iter_errors(value), key=lambda e: str(e.path)
    )
    if errors:
        error = errors[0]
        raise ReferenceError(
            f"{schema_path.name} at {list(error.path)!r}: {error.message}"
        )


def load_manifest(path: Path | None = None) -> dict[str, Any]:
    manifest = load_json(path or FIXTURES / "cases.json")
    validate_schema(manifest, FIXTURES / "case-schema.json")
    identifiers: set[str] = set()
    for case in manifest["cases"]:
        if case["id"] in identifiers:
            raise ReferenceError(f"Duplicate case ID: {case['id']}")
        identifiers.add(case["id"])
        if set(case["observation_classification"]) != set(
            case["expected"]["observations"]
        ):
            raise ReferenceError(f"Missing observable classification in {case['id']}")
        names = [item["name"] for item in case["destinations"]]
        if len(names) != len(set(names)):
            raise ReferenceError(f"Duplicate destination in {case['id']}")
        if not set(case["initial"]).issubset(names):
            raise ReferenceError(f"Unknown initial destination in {case['id']}")
        for operation in case["operations"]:
            for expression in operation["targets"]:
                name = re.match(r"[A-Za-z][A-Za-z0-9_]*", expression)
                if name is None or name.group() not in names:
                    raise ReferenceError(
                        f"Unknown target {expression!r} in {case['id']}"
                    )
        source = case["source"]
        if source["kind"] == "internal":
            expected_bytes = source["record_length"] * source["unit_bits"] // 8
            if any(
                len(bytes.fromhex(item)) != expected_bytes
                for item in source["records_hex"]
            ):
                raise ReferenceError(f"Internal record length mismatch in {case['id']}")
    return manifest


def semantic_observations(observations: dict[str, str]) -> dict[str, str]:
    return {
        key: value for key, value in observations.items() if not key.endswith("_iostat")
    }


def compare_case(case: dict[str, Any], observations: dict[str, str]) -> None:
    actual = semantic_observations(observations)
    expected = case["expected"]["observations"]
    if actual != expected:
        raise ReferenceError(
            f"Case {case['id']} differs:\nexpected {expected!r}\nactual {actual!r}"
        )


def initializer_text(case: dict[str, Any]) -> str:
    """Encode defined initial values in declaration order for the reference driver."""

    def encode(value: Any) -> list[str]:
        if isinstance(value, list):
            return [token for item in value for token in encode(item)]
        if isinstance(value, bool):
            return ["T" if value else "F"]
        if isinstance(value, int):
            return [str(value)]
        if isinstance(value, str):
            return ["'" + value.replace("'", "''") + "'"]
        raise ReferenceError(
            "This driver requires a case-specific initializer for target-bit values."
        )

    tokens = []
    for destination in case["destinations"]:
        initial = case["initial"].get(destination["name"])
        if initial and initial["state"] == "defined":
            tokens.extend(encode(initial["value"]))
    return " ".join(tokens) + "\n"


def run_cases(
    runner: CompilerRunner,
    directory: Path,
    manifest: dict[str, Any] | None = None,
    *,
    verify_expected: bool = True,
) -> list[dict[str, Any]]:
    manifest = manifest or load_manifest()
    compiled: dict[tuple[str, tuple[str, ...]], Path] = {}
    reports = []
    for case in manifest["cases"]:
        key = (case["program"], tuple(case["compile_flags"]))
        if key not in compiled:
            build = directory / f"compile-{len(compiled)}"
            compiled[key] = runner.compile(
                PROGRAMS / case["program"],
                build,
                extra_flags=case["compile_flags"],
            )
        work = directory / case["id"]
        work.mkdir(parents=True, exist_ok=True)
        source = case["source"]
        if source["kind"] == "external_formatted":
            payload = bytes.fromhex(source["bytes_hex"])
        elif source["kind"] == "internal":
            payload = b"".join(bytes.fromhex(item) for item in source["records_hex"])
        else:
            payload = b""
        (work / "input.dat").write_bytes(payload)
        (work / "initial.dat").write_bytes(initializer_text(case).encode("latin-1"))
        observations = parse_protocol(
            runner.run(compiled[key], work, *case["arguments"])
        )
        if verify_expected:
            compare_case(case, observations)
        generated = {}
        binary = work / "records.bin"
        if binary.exists():
            generated["records.bin"] = {
                "hex": binary.read_bytes().hex(),
                "sha256": sha256(binary),
            }
        reports.append(
            {
                "id": case["id"],
                "observations": observations,
                "program_sha256": sha256(PROGRAMS / case["program"]),
                "compile_flags": [*runner.flags, *case["compile_flags"]],
                "generated_files": generated,
            }
        )
    return reports
