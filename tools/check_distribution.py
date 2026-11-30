"""Check built distributions and examples in an isolated compiler-free install."""

from __future__ import annotations

import argparse
import ast
import base64
import csv
import hashlib
import io
import json
import os
import platform
import re
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import venv
import zipfile
from email import policy
from email.parser import BytesParser
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
PUBLIC_DOCS = (
    "README.md",
    "docs/reader.md",
    "docs/formats.md",
    "docs/binary.md",
    "docs/shared-contracts.md",
    "docs/conversion.md",
    "docs/sources.md",
    "docs/integration.md",
    "docs/api.md",
    "docs/extensions.md",
    "docs/complex.md",
    "docs/linux-profile.md",
    "docs/design.md",
    "docs/release-policy.md",
    "docs/migration.md",
    "docs/releasing.md",
)


def artifacts(directory):
    wheels = sorted(directory.glob("*.whl"))
    archives = sorted(directory.glob("*.tar.gz"))
    if len(wheels) != 1 or len(archives) != 1:
        raise ValueError(
            "distribution directory must contain one wheel and one source archive"
        )
    return wheels[0], archives[0]


def project_metadata():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
        "project"
    ]
    tree = ast.parse((ROOT / "src/fortranread/__init__.py").read_text(encoding="utf-8"))
    version = next(
        ast.literal_eval(node.value)
        for node in tree.body
        if isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Name) and target.id == "__version__"
            for target in node.targets
        )
    )
    return project, version


def metadata(raw):
    project, version = project_metadata()
    message = BytesParser(policy=policy.default).parsebytes(raw)
    expected = {
        "Name": project["name"],
        "Version": version,
        "Requires-Python": project["requires-python"],
        "License-Expression": project["license"],
    }
    for field, value in expected.items():
        if message.get_all(field) != [value]:
            raise ValueError(f"distribution metadata {field} must be {value!r}")
    classifiers = message.get_all("Classifier", [])
    if sorted(classifiers) != sorted(project["classifiers"]):
        raise ValueError("distribution classifiers differ from the project")
    urls = message.get_all("Project-URL", [])
    expected_urls = [label + ", " + url for label, url in project["urls"].items()]
    if sorted(urls) != sorted(expected_urls):
        raise ValueError("distribution project URLs differ from the project")
    if message.get_all("License-File", []) != project["license-files"]:
        raise ValueError(
            "distribution license-file declarations differ from the project"
        )
    extras = set(project.get("optional-dependencies", {}))
    if set(message.get_all("Provides-Extra", [])) != extras:
        raise ValueError("distribution extras differ from the project")
    requirements = message.get_all("Requires-Dist", [])
    for requirement in requirements:
        _, separator, marker = requirement.partition(";")
        match = re.fullmatch(r"\s*extra\s*==\s*(['\"])([A-Za-z0-9_.-]+)\1\s*", marker)
        if not separator or not match or match.group(2) not in extras:
            raise ValueError(f"unexpected runtime dependency: {requirement}")
    if project.get("dependencies", []):
        raise ValueError("the project promises no third-party runtime dependencies")
    return dict(
        name=message["Name"],
        version=message["Version"],
        requires_python=message["Requires-Python"],
        license_expression=message["License-Expression"],
        license_files=project["license-files"],
        classifiers=classifiers,
        project_urls=project["urls"],
        optional_requirements=requirements,
        runtime_dependencies=[],
    )


def runtime_files():
    return {
        path.relative_to(ROOT / "src").as_posix(): path.read_bytes()
        for path in sorted((ROOT / "src/fortranread").rglob("*"))
        if path.is_file()
        and "__pycache__" not in path.parts
        and (path.suffix in (".py", ".json") or path.name == "py.typed")
    }


def validate_paths(names):
    if len(names) != len(set(names)):
        raise ValueError("duplicate archive member")
    for name in names:
        path = PurePosixPath(name)
        if path.is_absolute() or ".." in path.parts or "\\" in name or not path.parts:
            raise ValueError(f"invalid archive member path: {name}")


def wheel_files(path):
    with zipfile.ZipFile(path) as package:
        entries = [item for item in package.infolist() if not item.is_dir()]
        validate_paths([item.filename for item in entries])
        return {item.filename: package.read(item) for item in entries}


def inspect_wheel(path):
    files = wheel_files(path)
    roots = {
        name.split("/")[0]
        for name in files
        if name.split("/")[0].endswith(".dist-info")
    }
    if len(roots) != 1:
        raise ValueError("wheel needs exactly one dist-info directory")
    (info,) = roots
    for name in ("METADATA", "WHEEL", "RECORD"):
        if info + "/" + name not in files:
            raise ValueError(f"wheel resource missing: {name}")
    details = metadata(files[info + "/METADATA"])
    expected_info = (
        details["name"].replace("-", "_") + "-" + details["version"] + ".dist-info"
    )
    if info != expected_info:
        raise ValueError("wheel dist-info directory disagrees with its metadata")
    wheel = BytesParser(policy=policy.default).parsebytes(files[info + "/WHEEL"])
    if wheel["Root-Is-Purelib"] != "true" or wheel.get_all("Tag") != ["py3-none-any"]:
        raise ValueError("the reader must remain a pure Python wheel")
    expected = runtime_files()
    for name, content in expected.items():
        if name not in files:
            raise ValueError(f"wheel resource missing: {name}")
        if files[name] != content:
            raise ValueError(f"wheel resource content differs from source: {name}")
    extra = (
        set(files)
        - set(expected)
        - {name for name in files if name.startswith(info + "/")}
    )
    if extra:
        raise ValueError(f"unexpected wheel files: {sorted(extra)}")
    licenses = {}
    for name in details["license_files"]:
        member = info + "/licenses/" + name
        if files.get(member) != (ROOT / name).read_bytes():
            raise ValueError(f"wheel license missing or changed: {name}")
        licenses[name] = hashlib.sha256(files[member]).hexdigest()
    record = info + "/RECORD"
    rows = list(csv.reader(io.StringIO(files[record].decode("utf-8"))))
    if any(len(row) != 3 for row in rows) or len({row[0] for row in rows}) != len(rows):
        raise ValueError("invalid wheel RECORD entries")
    if {row[0] for row in rows} != set(files):
        raise ValueError("wheel RECORD does not cover every member")
    for name, digest, size in rows:
        if name == record:
            if digest or size:
                raise ValueError("wheel RECORD must not hash itself")
            continue
        actual = "sha256=" + base64.urlsafe_b64encode(
            hashlib.sha256(files[name]).digest()
        ).decode().rstrip("=")
        if digest != actual or size != str(len(files[name])):
            raise ValueError(f"wheel RECORD hash or size mismatch: {name}")
    return dict(
        metadata=details,
        runtime_resources=len(expected),
        record_entries=len(rows),
        licenses=licenses,
        members_sha256={
            name: hashlib.sha256(content).hexdigest() for name, content in files.items()
        },
    )


def required_source_files():
    required = list(PUBLIC_DOCS) + [
        "LICENSE",
        "CHANGELOG.md",
        "CONTRIBUTING.md",
        "PKG-INFO",
        "PLANNING.md",
        "pyproject.toml",
        "MANIFEST.in",
        "docs/coverage/phase1-operations.json",
        "docs/coverage/phase1-features.json",
        "tests/fixtures/reference/phase1.json",
        "tests/reference/phase1_cases.py",
        "tests/reference/programs/integration.f90",
        "tests/reference/programs/binary.f90",
        "tools/probe_phase1.py",
        "tools/check_distribution.py",
        "examples/integrated_reads.py",
        "tests/fixtures/reference/extended-formats.json",
        "tests/reference/extended_formats_cases.py",
        "tests/reference/programs/extended_formats.f90",
        "tools/probe_extended_formats.py",
        "examples/format_families.py",
        "examples/typed_api.py",
        "tools/check_typing.py",
        "tools/check_api.py",
        "tests/unit/test_api_compatibility.py",
        "tests/fixtures/api/public-api.json",
        "tools/check_release.py",
        "tests/unit/test_release.py",
        "tools/check_publishing.py",
        "tests/unit/test_publishing.py",
        ".github/workflows/publish.yml",
        "tests/typing/contracts.py",
        "tests/typing/invalid.py",
        "examples/complex_reads.py",
        "tests/unit/test_distribution.py",
        "tests/fixtures/reference/complex.json",
        "tests/reference/complex_cases.py",
        "tests/reference/programs/complex.f90",
        "tools/probe_complex.py",
        "docs/portability.md",
        "tools/qualify_runtime.py",
        "tools/probe_portability.py",
        ".github/workflows/runtime.yml",
        ".github/workflows/native-reference.yml",
        ".github/workflows/formatting.yml",
        ".pre-commit-config.yaml",
        "tools/check_native_profile.py",
        "tests/sequence/test_linux_evidence.py",
        "examples/processor_profiles.py",
        "docs/reliability.md",
        "tests/generated/cases.py",
        "tests/generated/oracle.py",
        "tests/generated/replay.py",
        "tests/generated/reduce.py",
        "tests/generated/reviews.json",
        "tests/generated/corpus.py",
        "tests/generated/programs/corpus.f90",
        "tests/generated/test_evidence.py",
        "tools/probe_generated.py",
        "tools/probe_corpus.py",
        "tools/measure_workloads.py",
        "tests/fixtures/reference/m13/windows/generated.json",
        "tests/fixtures/reference/m13/windows/corpus.json",
        "tests/fixtures/corpus/lapack/manifest.json",
        "tests/fixtures/corpus/lapack/LICENSE",
        "tests/fixtures/corpus/lapack/dtest.in",
        "tests/fixtures/corpus/lapack/ztest.in",
        "tests/fixtures/corpus/lapack/zgg.in",
        "tests/generated/expanded_cases.py",
        "tests/generated/expanded_oracle.py",
        "tests/generated/expanded_replay.py",
        "tests/generated/test_expanded.py",
        "tests/generated/test_reduction.py",
        "tools/probe_generated_expanded.py",
        "tests/fixtures/reference/m13/windows/generated-expanded.json",
        "docs/verification/m13-workload-sweep-windows.json",
        "tools/check_m13_capture.py",
        "tests/generated/test_linux.py",
        "tests/generated/test_reviewed_workloads.py",
        "docs/verification/m13-ci-0a5046a.json",
        "tests/fixtures/reference/m13/linux/manifest.json",
    ]
    required.extend(
        str(path.relative_to(ROOT)).replace("\\", "/")
        for path in (ROOT / "tests/fixtures/reference/m13/linux").glob("*.json")
    )
    required.extend(
        str(path.relative_to(ROOT)).replace("\\", "/")
        for path in (ROOT / "docs/verification/m13-ci-0a5046a").glob("*.json")
    )
    required.extend(
        str(path.relative_to(ROOT)).replace("\\", "/")
        for path in (ROOT / "tests/fixtures/reference/gnu-linux-15.1.0").glob("*.json")
    )
    return sorted(set(required) | {"src/" + name for name in runtime_files()})


def inspect_source(path):
    with tarfile.open(path) as package:
        entries = package.getmembers()
        validate_paths([item.name for item in entries])
        if any(not (item.isfile() or item.isdir()) for item in entries):
            raise ValueError("source archive contains a link or special member")
        roots = {item.name.split("/")[0] for item in entries}
        if len(roots) != 1:
            raise ValueError("source archive needs exactly one root directory")
        prefix = next(iter(roots)) + "/"
        files = {
            item.name[len(prefix) :]: package.extractfile(item).read()
            for item in entries
            if item.isfile()
        }
    for name in required_source_files():
        if name not in files:
            raise ValueError(f"source archive resource missing: {name}")
    for name in files:
        if any(
            part in ("__pycache__", ".venv", ".git", "build", "dist")
            for part in PurePosixPath(name).parts
        ) or name.endswith(".pyc"):
            raise ValueError("source archive includes local environment or cache files")
    for name, content in runtime_files().items():
        if files["src/" + name] != content:
            raise ValueError(f"source runtime resource differs from source: {name}")
    for name in ("pyproject.toml", "MANIFEST.in"):
        if files[name] != (ROOT / name).read_bytes():
            raise ValueError(f"source build configuration differs: {name}")
    licenses = {}
    for name in ("LICENSE", "tests/fixtures/corpus/lapack/LICENSE"):
        if files[name] != (ROOT / name).read_bytes():
            raise ValueError(f"source license missing or changed: {name}")
        licenses[name] = hashlib.sha256(files[name]).hexdigest()
    for name in required_source_files():
        if name != "PKG-INFO" and files[name] != (ROOT / name).read_bytes():
            raise ValueError(f"source archive resource content differs: {name}")
    details = metadata(files["PKG-INFO"])
    if prefix != details["name"] + "-" + details["version"] + "/":
        raise ValueError("source archive root disagrees with its metadata")
    return dict(
        metadata=details, required_files=len(required_source_files()), licenses=licenses
    )


def inspect_distribution(directory):
    wheel, archive = artifacts(directory)
    return dict(
        wheel=wheel.name,
        sdist=archive.name,
        wheel_sha256=hashlib.sha256(wheel.read_bytes()).hexdigest(),
        sdist_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
        wheel_inspection=inspect_wheel(wheel),
        source_inspection=inspect_source(archive),
        runtime_checked=False,
        runtime_dependencies=[],
    )


def compare_distributions(original, rebuilt):
    left, _ = artifacts(original)
    right, _ = artifacts(rebuilt)
    before, after = wheel_files(left), wheel_files(right)
    missing = sorted(before.keys() - after.keys())
    extra = sorted(after.keys() - before.keys())
    changed = sorted(
        name for name in before.keys() & after.keys() if before[name] != after[name]
    )
    if missing or extra or changed:
        raise ValueError(
            f"rebuilt wheel differs: missing={missing}, extra={extra}, changed={changed}"
        )
    return dict(
        status="passed",
        identical_members=len(before),
        original_sha256=hashlib.sha256(left.read_bytes()).hexdigest(),
        rebuilt_sha256=hashlib.sha256(right.read_bytes()).hexdigest(),
    )


def documentation_code(document):
    """Turn Python and named input-file fences into one executable example."""
    parts, blocks = [], 0
    pattern = r"^```(?:python|text file=(?P<file>[A-Za-z0-9_.-]+))[ \t]*\n(?P<body>.*?)^```[ \t]*$"
    for match in re.finditer(pattern, document, re.M | re.S):
        filename, body = match.group("file"), match.group("body")
        if filename is not None:
            if filename in (".", ".."):
                raise ValueError("documentation input needs a filename")
            parts.append(
                f"__import__('pathlib').Path({filename!r}).write_bytes({body.encode('latin-1')!r})"
            )
        else:
            parts.append(body)
            blocks += 1
    return "\n\n".join(parts), blocks


def check(directory, *, inspect_only=False):
    result = inspect_distribution(directory)
    if inspect_only:
        return result
    wheel, archive = artifacts(directory)
    environment = os.environ.copy()
    environment.pop("PYTHONPATH", None)
    environment["PATH"] = ""
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    examples = sorted((ROOT / "examples").glob("*.py"))
    blocks = 0
    with tempfile.TemporaryDirectory(prefix="fortranread-installed-") as temporary:
        work = Path(temporary)
        venv.EnvBuilder(with_pip=True).create(work / "environment")
        python = (
            work
            / "environment"
            / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        )
        subprocess.run(
            [
                str(python),
                "-I",
                "-m",
                "pip",
                "install",
                "--no-index",
                "--no-deps",
                str(wheel.resolve()),
            ],
            cwd=work,
            env=environment,
            check=True,
        )
        subprocess.run(
            [
                str(python),
                "-I",
                "-c",
                """
import importlib.util, importlib.metadata, pathlib, shutil, sys, fortranread
assert shutil.which('gfortran') is None
for module in ('pytest', 'jsonschema', 'fortranformat', 'mypy', 'twine'):
    assert importlib.util.find_spec(module) is None, module
assert pathlib.Path(fortranread.__file__).is_relative_to(pathlib.Path(sys.prefix))
assert fortranread.ProcessorProfile.load().supported_operations == frozenset({
    'list-directed', 'explicit-formatted', 'sequential-unformatted'})
assert all('extra ==' in requirement for requirement in (importlib.metadata.requires('fortranread') or []))
""",
            ],
            cwd=work,
            env=environment,
            check=True,
        )
        for path in examples:
            subprocess.run(
                [str(python), "-I", str(path)], cwd=work, env=environment, check=True
            )
        for name in PUBLIC_DOCS:
            code, count = documentation_code((ROOT / name).read_text(encoding="utf-8"))
            subprocess.run(
                [str(python), "-I", "-c", code], cwd=work, env=environment, check=True
            )
            blocks += count
    result.update(
        python=platform.python_version(),
        platform=platform.platform(),
        examples=len(examples),
        documented_python_blocks=blocks,
        compiler_available=False,
        runtime_checked=True,
    )
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist-dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--report", type=Path)
    parser.add_argument(
        "--compare-dir",
        type=Path,
        help="also check a rebuilt distribution and compare every wheel member",
    )
    parser.add_argument(
        "--inspect-only",
        action="store_true",
        help="inspect archives without installing or running examples",
    )
    args = parser.parse_args(argv)
    result = dict(schema_version=1, status="failed")
    try:
        original = check(args.dist_dir, inspect_only=args.inspect_only)
        result.update(original)
        if args.compare_dir is not None:
            result["original"] = original
            result["rebuilt"] = check(args.compare_dir, inspect_only=args.inspect_only)
            result["comparison"] = compare_distributions(
                args.dist_dir, args.compare_dir
            )
        result["status"] = "passed"
    except Exception as error:
        result["error"] = f"{type(error).__name__}: {error}"
    if args.report is not None:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
