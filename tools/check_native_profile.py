"""Verify a fresh native Linux capture against the reviewed build and evidence."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.reference.runner import Compiler, ReferenceError, capture_profile, sha256
from tools.probe_portability import compare_evidence

BASELINE = ROOT / "tests/fixtures/reference/gnu-linux-15.1.0"
PROVENANCE_FIELDS = (
    "flags",
    "program_sha256",
    "catalogue_sha256",
    "case_manifest_sha256",
    "generated_model_source_sha256",
    "inventory_sha256",
    "operations_sha256",
    "integration_program_sha256",
    "legacy_program_sha256",
)


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def dependencies(manifest):
    libraries = manifest["linkage"]["libraries"]
    result = {Path(path).name: digest for path, digest in libraries.items()}
    if len(result) != len(libraries):
        raise ReferenceError("runtime dependency names are ambiguous")
    result["f951"] = manifest["linkage"]["frontend"]["sha256"]
    return result


def verify(directory, *, baseline=BASELINE):
    expected_manifest, actual_manifest = load(baseline / "manifest.json"), load(
        directory / "manifest.json"
    )
    if actual_manifest["status"] != "captured":
        raise ReferenceError("the native capture did not finish")
    expected_profile = load(baseline / expected_manifest["profile"]["path"])
    if actual_manifest["reference"]["id"] != expected_profile["id"]:
        raise ReferenceError("selected native profile identity changed")
    capture_profile(
        Compiler(**actual_manifest["reference"]["compiler"]), expected_profile
    )
    if dependencies(actual_manifest) != dependencies(expected_manifest):
        raise ReferenceError(
            "linked libraries or Fortran frontend differ from the reviewed build"
        )
    if actual_manifest["flags"] != expected_manifest["flags"]:
        raise ReferenceError("native flags differ from the reviewed capture")
    if set(actual_manifest["components"]) != set(expected_manifest["components"]):
        raise ReferenceError("native component set is incomplete or changed")
    # Replay-only Python helpers can evolve. Actual Fortran sources, generated
    # recipes and input catalogues must still reproduce the recorded probes.
    for path, digest in expected_manifest["inputs"].items():
        if (
            path.endswith((".f90", ".json"))
            and actual_manifest["inputs"].get(path) != digest
        ):
            raise ReferenceError(f"native source/input changed: {path}")
    if actual_manifest["profile"]["path"] != expected_manifest["profile"]["path"]:
        raise ReferenceError("captured profile filename changed")
    profile_path = directory / actual_manifest["profile"]["path"]
    if sha256(profile_path) != actual_manifest["profile"]["sha256"]:
        raise ReferenceError("captured profile digest mismatch")
    actual_profile = load(profile_path)
    capture_profile(Compiler(**actual_profile["compiler"]), expected_profile)
    if (
        actual_profile["id"] != expected_profile["id"]
        or actual_profile["measured"] != expected_profile["measured"]
    ):
        raise ReferenceError("captured processor measurements changed")
    if (
        actual_profile["provenance"]["observations_sha256"]
        != actual_manifest["components"]["processor"]["sha256"]
    ):
        raise ReferenceError(
            "profile and processor observations are not linked by their digest"
        )
    components = {}
    for name, reference in expected_manifest["components"].items():
        selected = actual_manifest["components"][name]
        if selected["path"] != reference["path"]:
            raise ReferenceError(f"{name}: captured evidence filename changed")
        path = directory / selected["path"]
        if sha256(path) != selected["sha256"]:
            raise ReferenceError(f"{name}: captured evidence digest mismatch")
        before, after = load(baseline / reference["path"]), load(path)
        capture_profile(Compiler(**after["compiler"]), expected_profile)
        if "profile_id" in before and after.get("profile_id") != expected_profile["id"]:
            raise ReferenceError(f"{name}: recorded profile identity changed")
        for field in PROVENANCE_FIELDS:
            if field in before and after.get(field) != before[field]:
                raise ReferenceError(f"{name}: native provenance changed: {field}")
        changes = compare_evidence(before, after)
        if changes:
            raise ReferenceError(
                f"{name}: native observations changed: {json.dumps(changes)}"
            )
        components[name] = dict(
            status="passed",
            capture_sha256=selected["sha256"],
            reviewed_sha256=reference["sha256"],
        )
    return dict(
        status="passed", policy_id="gnu-15.1.0-linux-gnu-v1", components=components
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--capture-dir", type=Path, default=ROOT / "build/native-candidate"
    )
    args = parser.parse_args()
    report = dict(status="failed")
    try:
        report = verify(args.capture_dir)
    except Exception as error:
        report["error"] = f"{type(error).__name__}: {error}"
        raise
    finally:
        (args.capture_dir / "native-verification.json").write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8"
        )
    print("All nine native Linux components match the reviewed build and observations.")


if __name__ == "__main__":
    main()
