"""Capture and optionally compare the version 2 generated coverage matrix."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))

from tests.generated.cases import DEFAULT_SEEDS, digest
from tests.generated.expanded_cases import GENERATOR_VERSION, coverage, generate
from tests.generated.expanded_oracle import NativeOracle
from tests.reference.runner import ReferenceError, capture_profile, identify_compiler, sha256


def capture(compiler_name,seeds,*,compare=False,reference_profile=None):
    compiler = identify_compiler(compiler_name)
    profile = capture_profile(compiler,reference_profile)
    cases = [case for seed in seeds for case in generate(seed)]
    if len({case["id"] for case in cases}) != len(cases):raise ValueError("Seeds must be distinct")
    evidence = dict(schema_version=1,generator_version=GENERATOR_VERSION,
        captured_utc=datetime.now(timezone.utc).isoformat(),profile_id=profile["id"],compiler=compiler.as_dict(),
        seeds=list(seeds),catalogue_sha256=digest(cases),cases=cases,coverage=coverage(cases),
        observations={},mismatches=[],capture_failures=[],python_compared=compare)
    names = ("tests/generated/cases.py","tests/generated/expanded_cases.py","tests/generated/expanded_oracle.py",
             "tests/generated/oracle.py","tools/probe_generated_expanded.py")
    evidence["harness_sha256"] = {name:sha256(ROOT/name) for name in names}
    if compare:
        from tests.generated.expanded_replay import differences, python_observation
        from tests.generated.reduce import minimize, signature
        def observe_python(case):
            try:return python_observation(case,profile["id"])
            except Exception as error:
                return dict(python_exception=type(error).__name__,exception_text=str(error))
    with tempfile.TemporaryDirectory(prefix="fortranread-expanded-") as temporary:
        oracle = NativeOracle(compiler,Path(temporary))
        evidence.update(sources=oracle.sources,flags=[*oracle.runner.flags,"-fcheck=bounds"])
        for case in cases:
            try:native = oracle.observe(case)
            except (ReferenceError,ValueError) as error:
                evidence["capture_failures"].append(dict(case_id=case["id"],error=str(error)))
                continue
            evidence["observations"][case["id"]] = native
            if not compare:continue
            actual = observe_python(case)
            delta = differences(case,native,actual)
            if not delta:continue
            original_signature = signature(delta)
            def retains(candidate):
                try:return signature(differences(candidate,oracle.observe(candidate),observe_python(candidate))) == original_signature
                except (ReferenceError,ValueError):return False
            reduced,report = minimize(case,retains)
            evidence["mismatches"].append(dict(case_id=case["id"],differences=delta,
                classification="unreviewed",reduced_case=reduced,reduction=report,
                reduced_native=oracle.observe(reduced),reduced_python=observe_python(reduced)))
        evidence["commands"] = oracle.runner.records
    return evidence


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler",default="gfortran")
    parser.add_argument("--seed",action="append",type=int)
    parser.add_argument("--profile",type=Path)
    parser.add_argument("--compare-python",action="store_true")
    parser.add_argument("--output-dir",type=Path,default=Path("build/generated-expanded"))
    args = parser.parse_args()
    profile = json.loads(args.profile.read_text(encoding="utf-8")) if args.profile else None
    try:evidence = capture(args.compiler,args.seed or DEFAULT_SEEDS,compare=args.compare_python,reference_profile=profile)
    except (ReferenceError,ValueError) as error:parser.exit(1,f"Expanded capture failed: {error}\n")
    args.output_dir.mkdir(parents=True,exist_ok=True)
    path = args.output_dir/"generated-expanded.json"
    path.write_text(json.dumps(evidence,indent=2,sort_keys=True)+"\n",encoding="utf-8",newline="\n")
    print(path)
    if evidence["mismatches"] or evidence["capture_failures"]:
        parser.exit(1,f"{len(evidence['mismatches'])} unexplained differences, "
                      f"{len(evidence['capture_failures'])} capture failures; evidence retained\n")


if __name__ == "__main__":main()
