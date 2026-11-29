"""Capture independent native reads of the pinned public sample-input corpus."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.generated.corpus import DIRECTORY, PROGRAM, controls, recipes
from tests.reference.runner import CompilerRunner, ReferenceError, capture_profile, identify_compiler, parse_protocol, sha256


def capture(compiler_name, reference_profile=None):
    compiler = identify_compiler(compiler_name)
    profile = capture_profile(compiler, reference_profile)
    cases = recipes()
    observations = {}
    runner = CompilerRunner(compiler)
    with tempfile.TemporaryDirectory(prefix="fortranread-corpus-") as temporary:
        directory = Path(temporary)
        executable = runner.compile(PROGRAM, directory, extra_flags=("-fcheck=bounds",))
        for recipe in cases:
            control = directory / "controls.txt"
            control.write_text(controls(recipe), encoding="ascii", newline="\n")
            observations[recipe["id"]] = parse_protocol(runner.run(executable, directory,
                str(DIRECTORY / recipe["id"]), str(control)))
    return dict(schema_version=1, captured_utc=datetime.now(timezone.utc).isoformat(),
                profile_id=profile["id"], compiler=compiler.as_dict(),
                flags=[*runner.flags, "-fcheck=bounds"], program_sha256=sha256(PROGRAM),
                files={case["id"]:sha256(DIRECTORY / case["id"]) for case in cases},
                cases=cases, observations=observations, commands=runner.records,
                harness_sha256={str(path.relative_to(ROOT)).replace("\\", "/"):sha256(path)
                    for path in (ROOT / "tests/generated/corpus.py", Path(__file__))})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", default="gfortran")
    parser.add_argument("--profile", type=Path)
    parser.add_argument("--output-dir", type=Path, default=Path("build/corpus-reference"))
    args = parser.parse_args()
    profile = json.loads(args.profile.read_text(encoding="utf-8")) if args.profile else None
    try:
        evidence = capture(args.compiler, profile)
    except ReferenceError as error:
        parser.exit(1, f"Corpus capture failed: {error}\n")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    path = args.output_dir / "corpus.json"
    path.write_text(json.dumps(evidence, indent=2, sort_keys=True)+"\n", encoding="utf-8", newline="\n")
    print(path)


if __name__ == "__main__":
    main()
