"""Check built distributions and examples in an isolated compiler-free install."""
from __future__ import annotations

import argparse
import hashlib
import platform
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile
import venv
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PUBLIC_DOCS = ("README.md", "docs/reader.md", "docs/formats.md", "docs/binary.md",
               "docs/shared-contracts.md", "docs/conversion.md", "docs/sources.md", "docs/integration.md",
               "docs/api.md", "docs/extensions.md", "docs/complex.md", "docs/linux-profile.md",
               "docs/design.md")


def check(directory):
    wheels = sorted(directory.glob("*.whl"))
    archives = sorted(directory.glob("*.tar.gz"))
    if len(wheels) != 1 or len(archives) != 1:
        raise ValueError("distribution directory must contain one wheel and one source archive")
    wheel, archive = wheels[0], archives[0]
    with zipfile.ZipFile(wheel) as package:
        names = package.namelist()
        for name in ("fortranread/reader.py", "fortranread/formatted.py", "fortranread/unformatted.py",
                     "fortranread/binary.py", "fortranread/py.typed",
                     "fortranread/data/profiles/gfortran-15.1.0-x86_64-w64-mingw32.json",
                     "fortranread/data/supplements/gnu-15.1.0-mingw32-v1-complex.json",
                     "fortranread/data/profiles/gfortran-15.1.0-x86_64-linux-gnu.json",
                     "fortranread/data/supplements/gnu-15.1.0-linux-gnu-v1-complex.json"):
            if name not in names:
                raise ValueError(f"wheel resource missing: {name}")
        if any(name.startswith(("tests/", "tools/", "examples/")) for name in names):
            raise ValueError("development files unexpectedly installed as runtime packages")
    with tarfile.open(archive) as package:
        names = package.getnames()
        required = list(PUBLIC_DOCS) + ["PLANNING.md", "pyproject.toml", "MANIFEST.in",
            "docs/coverage/phase1-operations.json", "docs/coverage/phase1-features.json",
            "tests/fixtures/reference/phase1.json", "tests/reference/phase1_cases.py",
            "tests/reference/programs/integration.f90", "tests/reference/programs/binary.f90",
            "tools/probe_phase1.py", "tools/check_distribution.py", "examples/integrated_reads.py",
            "tests/fixtures/reference/extended-formats.json", "tests/reference/extended_formats_cases.py",
            "tests/reference/programs/extended_formats.f90", "tools/probe_extended_formats.py",
            "examples/format_families.py", "examples/typed_api.py", "tools/check_typing.py",
            "tools/check_api.py", "tests/unit/test_api_compatibility.py", "tests/fixtures/api/public-api.json",
            "tests/typing/contracts.py", "tests/typing/invalid.py", "examples/complex_reads.py",
            "tests/fixtures/reference/complex.json", "tests/reference/complex_cases.py",
            "tests/reference/programs/complex.f90", "tools/probe_complex.py",
            "docs/portability.md", "tools/qualify_runtime.py", "tools/probe_portability.py",
            ".github/workflows/runtime.yml", ".github/workflows/native-reference.yml",
            "tools/check_native_profile.py", "tests/sequence/test_linux_evidence.py",
            "examples/processor_profiles.py", "docs/reliability.md",
            "tests/generated/cases.py", "tests/generated/oracle.py", "tests/generated/replay.py",
            "tests/generated/reduce.py", "tests/generated/reviews.json", "tests/generated/corpus.py",
            "tests/generated/programs/corpus.f90", "tests/generated/test_evidence.py",
            "tools/probe_generated.py", "tools/probe_corpus.py", "tools/measure_workloads.py",
            "tests/fixtures/reference/m13/windows/generated.json", "tests/fixtures/reference/m13/windows/corpus.json",
            "tests/fixtures/corpus/lapack/manifest.json", "tests/fixtures/corpus/lapack/LICENSE",
            "tests/fixtures/corpus/lapack/dtest.in", "tests/fixtures/corpus/lapack/ztest.in",
            "tests/fixtures/corpus/lapack/zgg.in", "tests/generated/expanded_cases.py",
            "tests/generated/expanded_oracle.py", "tests/generated/expanded_replay.py",
            "tests/generated/test_expanded.py", "tests/generated/test_reduction.py",
            "tools/probe_generated_expanded.py", "tests/fixtures/reference/m13/windows/generated-expanded.json",
            "docs/verification/m13-workload-sweep-windows.json", "tools/check_m13_capture.py",
            "tests/generated/test_linux.py", "tests/generated/test_reviewed_workloads.py",
            "docs/verification/m13-ci-0a5046a.json", "tests/fixtures/reference/m13/linux/manifest.json"]
        required.extend(str(path.relative_to(ROOT)).replace("\\", "/") for path in
                        (ROOT / "tests/fixtures/reference/m13/linux").glob("*.json"))
        required.extend(str(path.relative_to(ROOT)).replace("\\", "/") for path in
                        (ROOT / "docs/verification/m13-ci-0a5046a").glob("*.json"))
        required.extend(str(path.relative_to(ROOT)).replace("\\", "/") for path in
                        (ROOT / "tests/fixtures/reference/gnu-linux-15.1.0").glob("*.json"))
        for name in required:
            if not any(entry.endswith("/" + name) for entry in names):
                raise ValueError(f"source archive resource missing: {name}")
        if any("/__pycache__/" in name or "/.venv/" in name or "/.git/" in name for name in names):
            raise ValueError("source archive includes local environment or cache files")
    environment = os.environ.copy()
    environment.pop("PYTHONPATH", None)
    environment["PATH"] = ""
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    examples = sorted((ROOT / "examples").glob("*.py"))
    blocks = 0
    with tempfile.TemporaryDirectory(prefix="fortranread-installed-") as temporary:
        work = Path(temporary)
        venv.EnvBuilder(with_pip=True).create(work / "environment")
        python = work / "environment" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        subprocess.run([str(python), "-I", "-m", "pip", "install", "--no-index", "--no-deps", str(wheel.resolve())],
                       cwd=work, env=environment, check=True)
        subprocess.run([str(python), "-I", "-c", """
import importlib.util, importlib.metadata, pathlib, shutil, sys, fortranread
assert shutil.which('gfortran') is None
for module in ('pytest', 'jsonschema', 'fortranformat', 'mypy'):
    assert importlib.util.find_spec(module) is None, module
assert pathlib.Path(fortranread.__file__).is_relative_to(pathlib.Path(sys.prefix))
assert fortranread.ProcessorProfile.load().supported_operations == frozenset({
    'list-directed', 'explicit-formatted', 'sequential-unformatted'})
assert all('extra ==' in requirement for requirement in (importlib.metadata.requires('fortranread') or []))
"""], cwd=work, env=environment, check=True)
        for path in examples:
            subprocess.run([str(python), "-I", str(path)], cwd=work, env=environment, check=True)
        for name in PUBLIC_DOCS:
            code = re.findall(r"^```python\s*\n(.*?)^```\s*$", (ROOT / name).read_text(encoding="utf-8"), re.M | re.S)
            subprocess.run([str(python), "-I", "-c", "\n\n".join(code)], cwd=work, env=environment, check=True)
            blocks += len(code)
    return dict(wheel=wheel.name, sdist=archive.name,
                wheel_sha256=hashlib.sha256(wheel.read_bytes()).hexdigest(),
                sdist_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
                python=platform.python_version(), platform=platform.platform(), examples=len(examples),
                documented_python_blocks=blocks, compiler_available=False, runtime_dependencies=[])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist-dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    result = json.dumps(check(args.dist_dir), indent=2)
    if args.report is not None:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(result + "\n", encoding="utf-8")
    print(result)


if __name__ == "__main__":
    main()
