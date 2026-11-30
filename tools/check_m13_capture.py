"""Verify independent M13 Linux captures against their reviewed native evidence."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.reference.runner import (
    Compiler,
    ReferenceError,
    capture_profile,
    parse_protocol,
    sha256,
)
from tools.check_native_profile import verify as verify_base
from tools.probe_portability import differences

BASELINE = ROOT / "tests/fixtures/reference/m13/linux"
PROFILE = ROOT / "src/fortranread/data/profiles/gfortran-15.1.0-x86_64-linux-gnu.json"
INPUT_FIELDS = (
    "schema_version",
    "generator_version",
    "profile_id",
    "seeds",
    "cases_per_seed",
    "catalogue_sha256",
    "cases",
    "coverage",
    "sources",
    "flags",
    "program_sha256",
    "files",
    "harness_sha256",
)


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def check_suite(name, expected, actual):
    """Reject changed inputs before comparing observables from the same build."""
    capture_profile(Compiler(**actual["compiler"]), load(PROFILE))
    for field in INPUT_FIELDS:
        if field in expected or field in actual:
            if actual.get(field) != expected.get(field):
                raise ReferenceError(f"{name}: native provenance changed: {field}")
    if name != "corpus":
        if actual.get("python_compared") is not False:
            raise ReferenceError(
                f"{name}: capture was not independent of the Python implementation"
            )
        if actual.get("capture_failures") or actual.get("mismatches"):
            raise ReferenceError(
                f"{name}: capture contains failures or unexplained differences"
            )
        if actual.get("reviewed_boundaries"):
            raise ReferenceError(
                f"{name}: an independent capture cannot apply Python comparison waivers"
            )
    ids = [case["id"] for case in actual["cases"]]
    if len(set(ids)) != len(ids) or set(actual["observations"]) != set(ids):
        raise ReferenceError(f"{name}: missing, duplicate or extra case observations")
    commands = actual["commands"]
    if any(command["returncode"] != 0 for command in commands):
        raise ReferenceError(f"{name}: failed subprocess in capture log")
    compiles = [command for command in commands if command["operation"] == "compile"]
    source_hashes = (
        {record["compiled_sha256"] for record in actual["sources"].values()}
        if name != "corpus"
        else {actual["program_sha256"]}
    )
    if (
        len(compiles) != len(source_hashes)
        or {command["source_sha256"] for command in compiles} != source_hashes
    ):
        raise ReferenceError(
            f"{name}: compile log does not identify every recorded program"
        )
    for command in compiles:
        if (
            command["argv"][0] != actual["compiler"]["executable"]
            or command["argv"][1 : 1 + len(actual["flags"])] != actual["flags"]
        ):
            raise ReferenceError(
                f"{name}: compile argv differs from the recorded compiler or flags"
            )
    executions = [command for command in commands if command["operation"] == "execute"]
    if len(executions) != len(ids):
        raise ReferenceError(f"{name}: incomplete execution log")
    for case, command in zip(actual["cases"], executions):
        if name != "corpus" and command.get("case_id") != case["id"]:
            raise ReferenceError(f"{name}: execution log case order changed")
        observed = {
            key: value
            for key, value in actual["observations"][case["id"]].items()
            if key != "array_preparation_sha256"
        }
        if parse_protocol(command["stdout"]) != observed:
            raise ReferenceError(
                f"{name}/{case['id']}: observations disagree with captured stdout"
            )
    changes = list(differences(expected["observations"], actual["observations"]))
    return dict(
        status="failed" if changes else "passed", cases=len(ids), differences=changes
    )


def verify(directory, *, baseline=BASELINE):
    # This also verifies the compiler/runtime dependency closure and all nine
    # original native components; a reused profile name grants no policy.
    base = verify_base(directory)
    manifest = load(baseline / "manifest.json")
    suites = {}
    for name, record in manifest["files"].items():
        reference = baseline / record["path"]
        if sha256(reference) != record["sha256"]:
            raise ReferenceError(f"{name}: reviewed evidence digest mismatch")
        path = directory / "m13" / record["path"]
        suites[name] = check_suite(name, load(reference), load(path))
        suites[name].update(
            capture_sha256=sha256(path), reviewed_sha256=record["sha256"]
        )
    return dict(
        schema_version=1,
        status=(
            "passed"
            if all(suite["status"] == "passed" for suite in suites.values())
            else "failed"
        ),
        profile_id=manifest["profile_id"],
        base_native_status=base["status"],
        suites=suites,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--capture-dir", type=Path, default=Path("build/native-candidate")
    )
    args = parser.parse_args()
    report = dict(schema_version=1, status="failed")
    try:
        report = verify(args.capture_dir)
    except Exception as error:
        report["error"] = f"{type(error).__name__}: {error}"
    path = args.capture_dir / "m13-native-verification.json"
    path.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    if report["status"] != "passed":
        parser.exit(1, f"M13 native verification failed; details retained in {path}\n")
    print(
        "All 1,076 generated native reads and three corpus decks match the reviewed Linux evidence."
    )


if __name__ == "__main__":
    main()
