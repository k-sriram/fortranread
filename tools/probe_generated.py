"""Capture seeded independent native reads; optionally compare and reduce failures."""
from datetime import datetime, timezone
import argparse
import hashlib
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.generated.cases import DEFAULT_SEEDS, GENERATOR_VERSION, digest, generate
from tests.generated.oracle import NativeOracle
from tests.reference.runner import ReferenceError, capture_profile, identify_compiler


def observe_python(case, profile_id):
    from tests.generated.replay import python_observation
    try:
        return python_observation(case, profile_id)
    except Exception as error:
        # An exception is a harness/product finding, never a fabricated I/O
        # condition. Keep its type and text in the reproducible failure report.
        return {"python_exception": type(error).__name__, "exception_text": str(error)}


def capture(compiler_name, seeds, count, *, compare=False, reference_profile=None):
    compiler = identify_compiler(compiler_name)
    profile = capture_profile(compiler, reference_profile)
    cases = [case for seed in seeds for case in generate(seed, count)]
    if len({case["id"] for case in cases}) != len(cases):
        raise ValueError("Seeds must be distinct")
    evidence = dict(schema_version=1, generator_version=GENERATOR_VERSION,
                    captured_utc=datetime.now(timezone.utc).isoformat(), profile_id=profile["id"],
                    compiler=compiler.as_dict(), seeds=list(seeds), cases_per_seed=count,
                    catalogue_sha256=digest(cases), cases=cases, observations={}, mismatches=[],
                    reviewed_boundaries=[], capture_failures=[], python_compared=compare)
    evidence["harness_sha256"] = {str(path.relative_to(ROOT)).replace("\\", "/"):
        hashlib.sha256(path.read_bytes()).hexdigest() for path in
        (ROOT / "tests/generated/cases.py", ROOT / "tests/generated/oracle.py", Path(__file__))}
    with tempfile.TemporaryDirectory(prefix="fortranread-generated-") as temporary:
        oracle = NativeOracle(compiler, Path(temporary))
        evidence.update(sources=oracle.sources, flags=[*oracle.runner.flags, "-fcheck=bounds"])
        if compare:
            from tests.generated.replay import differences, reviewed_boundary
            from tests.generated.reduce import minimize, signature
        for case in cases:
            try:
                native = oracle.observe(case)
            except (ReferenceError, ValueError) as error:
                evidence["capture_failures"].append(dict(case_id=case["id"], error=str(error)))
                continue
            evidence["observations"][case["id"]] = native
            if compare:
                actual = observe_python(case, profile["id"])
                delta = differences(case, native, actual)
                if delta and reviewed_boundary(case, native, actual, profile["id"]):
                    evidence["reviewed_boundaries"].append(case["id"])
                    continue
                if delta:
                    original_signature = signature(delta)
                    def retains(candidate):
                        try:
                            raw = oracle.observe(candidate)
                            result = observe_python(candidate, profile["id"])
                        except (ReferenceError, ValueError):
                            return False
                        return signature(differences(candidate, raw, result)) == original_signature
                    reduced, reduction = minimize(case, retains)
                    evidence["mismatches"].append(dict(case_id=case["id"], differences=delta,
                        classification="unreviewed", reduced_case=reduced, reduction=reduction,
                        reduced_native=oracle.observe(reduced),
                        reduced_python=observe_python(reduced, profile["id"])))
        evidence["commands"] = oracle.runner.records
    return evidence


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", default="gfortran")
    parser.add_argument("--seed", type=int, action="append")
    parser.add_argument("--count", type=int, default=256, help="recipes per seed")
    parser.add_argument("--profile", type=Path, help="explicit reviewed capture identity JSON")
    parser.add_argument("--compare-python", action="store_true")
    parser.add_argument("--output-dir", type=Path, default=Path("build/generated-reference"))
    args = parser.parse_args()
    profile = json.loads(args.profile.read_text(encoding="utf-8")) if args.profile else None
    try:
        evidence = capture(args.compiler, args.seed or DEFAULT_SEEDS, args.count,
                           compare=args.compare_python, reference_profile=profile)
    except (ReferenceError, ValueError) as error:
        parser.exit(1, f"Generated capture failed: {error}\n")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    path = args.output_dir / "generated.json"
    path.write_text(json.dumps(evidence, indent=2, sort_keys=True)+"\n", encoding="utf-8", newline="\n")
    print(path)
    if evidence["mismatches"] or evidence["capture_failures"]:
        parser.exit(1, f"{len(evidence['mismatches'])} unexplained differences, "
                       f"{len(evidence['capture_failures'])} capture failures; evidence retained\n")


if __name__ == "__main__":
    main()
