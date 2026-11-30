"""Test built distributions on one Python host; retain a qualification report."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import struct
import subprocess
import sys
import tempfile
import venv
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEST_REQUIREMENTS = ("pytest==9.2.0", "jsonschema==4.26.0")
REFERENCE_SKIP = "Use --run-reference to execute the Fortran compiler."


def host_identity():
    machine = platform.machine().lower()
    machine = {"amd64": "x86_64", "aarch64": "arm64"}.get(machine, machine)
    return dict(
        implementation=platform.python_implementation(),
        python=platform.python_version(),
        executable=sys.executable,
        system=platform.system(),
        release=platform.release(),
        platform=platform.platform(),
        machine=machine,
        pointer_bits=8 * struct.calcsize("P"),
        byte_order=sys.byteorder,
        runner={
            key: os.environ.get(key)
            for key in (
                "RUNNER_OS",
                "RUNNER_ARCH",
                "ImageOS",
                "ImageVersion",
                "GITHUB_SHA",
                "GITHUB_RUN_ID",
                "GITHUB_RUN_ATTEMPT",
            )
        },
    )


def inspect_junit(path):
    """A passing runtime job may skip only explicitly excluded native checks."""
    root = ET.parse(path).getroot()
    cases = list(root.iter("testcase"))
    if not cases:
        raise ValueError("pytest did not report any tests")
    skipped = []
    for case in cases:
        if case.find("failure") is not None or case.find("error") is not None:
            raise ValueError("pytest reported a failure or error")
        skip = case.find("skipped")
        if skip is not None:
            if skip.get("message") != REFERENCE_SKIP:
                raise ValueError(
                    f"unexpected skip: {case.get('classname')}::{case.get('name')}: {skip.attrib}"
                )
            skipped.append(f"{case.get('classname')}::{case.get('name')}")
    if any(suite.get("errors", "0") != "0" for suite in root.iter("testsuite")):
        raise ValueError("pytest reported a collection or session error")
    if len(cases) == len(skipped):
        raise ValueError("pytest did not execute any runtime tests")
    return dict(passed=len(cases) - len(skipped), native_checks_excluded=skipped)


def qualify(
    directory,
    report_dir,
    *,
    expected_python=None,
    expected_system=None,
    expected_machine=None,
):
    directory, report_dir = directory.resolve(), report_dir.resolve()
    report_dir.mkdir(parents=True, exist_ok=True)
    report = dict(
        schema_version=1,
        status="failed",
        captured_utc=datetime.now(timezone.utc).isoformat(),
        host=host_identity(),
        native_fortran_qualification="not_requested",
        commands=[],
    )
    environment = os.environ.copy()
    environment.pop("PYTHONPATH", None)
    environment.pop("PYTEST_ADDOPTS", None)
    environment.update(PYTHONDONTWRITEBYTECODE="1", PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")

    def run(arguments, name, *, cwd=ROOT):
        with (report_dir / (name + ".log")).open("w", encoding="utf-8") as log:
            process = subprocess.run(
                [str(arg) for arg in arguments],
                cwd=cwd,
                env=environment,
                stdout=log,
                stderr=subprocess.STDOUT,
                check=False,
            )
        report["commands"].append(
            dict(
                argv=[str(arg) for arg in arguments],
                cwd=str(cwd),
                log=name + ".log",
                returncode=process.returncode,
            )
        )
        if process.returncode:
            raise RuntimeError(
                f"{name} failed ({process.returncode}); see {report_dir / (name + '.log')}"
            )

    try:
        host = report["host"]
        for actual, expected, label in (
            (".".join(host["python"].split(".")[:2]), expected_python, "Python"),
            (host["system"], expected_system, "OS"),
            (host["machine"], expected_machine, "architecture"),
        ):
            if expected is not None and actual != expected:
                raise ValueError(f"expected {label} {expected}, found {actual}")
        if host["implementation"] != "CPython" or host["pointer_bits"] != 64:
            raise ValueError("the selected runtime matrix requires 64-bit CPython")
        artifacts = sorted(directory.iterdir())
        report["artifacts"] = {
            path.name: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in artifacts
            if path.is_file()
        }
        # Run this in a subprocess so failures retain the complete install/example log.
        run(
            [
                sys.executable,
                "-I",
                ROOT / "tools/check_distribution.py",
                "--dist-dir",
                directory,
                "--report",
                report_dir / "distribution.json",
            ],
            "distribution",
        )
        report["distribution"] = json.loads(
            (report_dir / "distribution.json").read_text(encoding="utf-8")
        )
        (wheel,) = directory.glob("*.whl")
        with tempfile.TemporaryDirectory(prefix="fortranread-runtime-") as temporary:
            work = Path(temporary)
            venv.EnvBuilder(with_pip=True).create(work / "environment")
            python = (
                work
                / "environment"
                / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
            )
            run(
                [python, "-I", "-m", "pip", "install", *TEST_REQUIREMENTS],
                "install-test-tools",
                cwd=work,
            )
            run(
                [
                    python,
                    "-I",
                    "-m",
                    "pip",
                    "install",
                    "--no-index",
                    "--no-deps",
                    wheel,
                ],
                "install-wheel",
                cwd=work,
            )
            # Verify all installed package bytes against this wheel, before adding
            # the checkout root for development-only test helpers. src is never added.
            bootstrap = """
import importlib.metadata, json, pathlib, sys, zipfile
import fortranread
package = pathlib.Path(fortranread.__file__).resolve().parent
assert package.is_relative_to(pathlib.Path(sys.prefix).resolve()), package
with zipfile.ZipFile(sys.argv[1]) as wheel:
    for name in wheel.namelist():
        if name.startswith('fortranread/') and not name.endswith('/'):
            assert wheel.read(name) == package.joinpath(*name.split('/')[1:]).read_bytes(), name
pathlib.Path(sys.argv[3]).write_text(json.dumps(dict(package=str(package),
    version=importlib.metadata.version('fortranread'),
    test_tools={name:importlib.metadata.version(name) for name in ('pytest','jsonschema')}), indent=2), encoding='utf-8')
sys.path.insert(0, sys.argv[2])
import pytest
raise SystemExit(pytest.main(['tests', '-q', '-p', 'no:cacheprovider', '-c', 'pyproject.toml',
    '--fortran-compiler', 'fortranread-deliberately-missing-compiler', '--junitxml', sys.argv[4]]))
"""
            run(
                [
                    python,
                    "-I",
                    "-c",
                    bootstrap,
                    wheel,
                    ROOT,
                    report_dir / "installation.json",
                    report_dir / "pytest.xml",
                ],
                "pytest",
            )
        report["installation"] = json.loads(
            (report_dir / "installation.json").read_text(encoding="utf-8")
        )
        report["tests"] = inspect_junit(report_dir / "pytest.xml")
        report["status"] = "passed"
        return report
    except Exception as error:
        report["error"] = f"{type(error).__name__}: {error}"
        raise
    finally:
        (report_dir / "runtime.json").write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8"
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist-dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--report-dir", type=Path, default=ROOT / "build/qualification")
    parser.add_argument("--expected-python")
    parser.add_argument("--expected-system")
    parser.add_argument("--expected-machine")
    args = parser.parse_args()
    report = qualify(
        args.dist_dir,
        args.report_dir,
        expected_python=args.expected_python,
        expected_system=args.expected_system,
        expected_machine=args.expected_machine,
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
