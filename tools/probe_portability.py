"""Capture a separately identified native processor bundle for portability review."""

from __future__ import annotations

import argparse
import importlib
import importlib.metadata
import json
import os
import platform
import re
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.reference.runner import (
    DEFAULT_FLAGS,
    CompilerRunner,
    ReferenceError,
    identify_compiler,
    run_command,
    sha256,
)
from tools.probe_processor import capture as capture_processor
from tools.probe_processor import write_json

COMPONENTS = {
    "sources": ("source-sequences.json", "tools.probe_sources"),
    "conversion": ("conversion.json", "tools.probe_conversion"),
    "list-directed": ("list-directed.json", "tools.probe_list_directed"),
    "formatted": ("formatted.json", "tools.probe_formatted"),
    "binary": ("binary.json", "tools.probe_binary"),
    "phase1": ("phase1.json", "tools.probe_phase1"),
    "extended-formats": ("extended-formats.json", "tools.probe_extended_formats"),
    "complex": ("complex.json", "tools.probe_complex"),
}
# These fields are observations or reproduce the exact probe inputs. Incidental
# paths, timestamps, command stdout formatting and historical classifications
# are retained in raw evidence, rather than compared as portable semantics.
SEMANTIC_FIELDS = (
    "catalogue",
    "models",
    "cases",
    "observations",
    "fixtures",
    "files",
    "measurements",
    "variants",
    "integration",
    "legacy_cases",
    "legacy_observations",
)
DIAGNOSTIC = re.compile(r"(?:^|[_.])(iostat|iomsg|message)$")


def differences(expected, actual, path=()):
    """Retain every changed observable; distinguish diagnostics without discarding them."""
    if isinstance(expected, dict) and isinstance(actual, dict):
        for key in sorted(expected.keys() | actual.keys()):
            if key not in expected or key not in actual:
                yield dict(
                    path=list((*path, key)),
                    category="missing-observable",
                    expected=expected.get(key),
                    actual=actual.get(key),
                )
            else:
                yield from differences(expected[key], actual[key], (*path, key))
    elif (
        isinstance(expected, list)
        and isinstance(actual, list)
        and len(expected) == len(actual)
    ):
        for index, (left, right) in enumerate(zip(expected, actual)):
            yield from differences(left, right, (*path, index))
    elif expected != actual:
        category = (
            "diagnostic"
            if path and DIAGNOSTIC.search(str(path[-1]))
            else "unreviewed-semantic"
        )
        yield dict(path=list(path), category=category, expected=expected, actual=actual)


def compare_evidence(expected, actual):
    fields = (set(expected) | set(actual)) & set(SEMANTIC_FIELDS)
    return list(
        differences(
            {key: expected[key] for key in sorted(fields) if key in expected},
            {key: actual[key] for key in sorted(fields) if key in actual},
        )
    )


def linux_linkage(compiler):
    """Record the actual linked shared libraries as well as the driver/runtime."""
    if "linux" not in compiler.target:
        return None
    runner = CompilerRunner(compiler)
    with tempfile.TemporaryDirectory(prefix="fortranread-linkage-") as temporary:
        work = Path(temporary)
        source = work / "linkage.f90"
        source.write_text(
            "program linkage\nprint *, 'runtime linkage'\nend program\n",
            encoding="ascii",
            newline="\n",
        )
        executable = runner.compile(source, work)
        record = run_command(
            ["ldd", str(executable)], cwd=work, env=runner._environment()
        )
        libraries = {}
        for name in re.findall(r"(/[^\s]+)\s+\(", record["stdout"]):
            path = Path(name).resolve()
            libraries[str(path)] = sha256(path)
        if not libraries or compiler.runtime["sha256"] not in libraries.values():
            raise ReferenceError(
                "ldd did not confirm the selected libgfortran in the probe executable"
            )
        frontend = run_command(
            [compiler.executable, "-print-prog-name=f951"], cwd=work
        )["stdout"].strip()
        frontend_path = Path(frontend).resolve()
        if not frontend_path.is_file():
            raise ReferenceError("cannot identify the Fortran frontend executable")
        return dict(
            libraries=libraries,
            ldd=record,
            compile=runner.records,
            frontend=dict(path=str(frontend_path), sha256=sha256(frontend_path)),
        )


def capture(compiler_name, output, *, expected_version, expected_target, image=None):
    output = output.resolve()
    if output.exists() and any(output.iterdir()):
        raise ValueError(
            "capture output must be an empty directory; preserve earlier evidence"
        )
    output.mkdir(parents=True, exist_ok=True)
    manifest = dict(
        schema_version=1,
        status="failed",
        review_status="unreviewed",
        runtime_policy=None,
        captured_utc=datetime.now(timezone.utc).isoformat(),
        components={},
        host=dict(
            python=platform.python_version(),
            platform=platform.platform(),
            machine=platform.machine(),
            libc=platform.libc_ver(),
            image=image,
            commit=os.environ.get("GITHUB_SHA"),
        ),
    )
    try:
        compiler = identify_compiler(compiler_name)
        compiler.require_reference(version=expected_version, target=expected_target)
        identity = dict(
            id=f"gfortran-{compiler.version}-{compiler.target}",
            compiler=compiler.as_dict(),
            policy_id=None,
        )
        manifest.update(
            reference=identity,
            flags=list(DEFAULT_FLAGS),
            linkage=linux_linkage(compiler),
            capture_tools={"jsonschema": importlib.metadata.version("jsonschema")},
            case_expectations_origin="Windows baseline catalogue; candidate observations are independent",
        )
        manifest["inputs"] = {
            str(path.relative_to(ROOT)).replace("\\", "/"): sha256(path)
            for pattern in (
                "tests/reference/*.py",
                "tests/reference/programs/*.f90",
                "tools/probe_*.py",
                "tests/fixtures/reference/cases.json",
                "docs/coverage/phase1-operations.json",
            )
            for path in sorted(ROOT.glob(pattern))
        }
        profile, processor = capture_processor(
            compiler.executable,
            output,
            reference_profile=identity,
            verify_expected=False,
        )
        # A fresh schema-1 profile remains measured data only. No Linux policy is
        # inferred by relabeling Windows semantics or copied classification prose.
        profile["provenance"]["observations_path"] = "observations.json"
        write_json(output / (identity["id"] + ".json"), profile)
        manifest["profile"] = dict(
            path=identity["id"] + ".json",
            sha256=sha256(output / (identity["id"] + ".json")),
        )

        def retain(name, filename, evidence):
            evidence.pop("classification", None)
            evidence["review_status"] = "unreviewed"
            write_json(output / filename, evidence)
            baseline = json.loads(
                (ROOT / "tests/fixtures/reference" / filename).read_text(
                    encoding="utf-8"
                )
            )
            changes = compare_evidence(baseline, evidence)
            write_json(
                output / (name + "-differences.json"),
                dict(
                    compared_to="gfortran-15.1.0-x86_64-w64-mingw32",
                    differences=changes,
                    semantic_difference_count=sum(
                        item["category"] != "diagnostic" for item in changes
                    ),
                    diagnostic_difference_count=sum(
                        item["category"] == "diagnostic" for item in changes
                    ),
                ),
            )
            manifest["components"][name] = dict(
                path=filename,
                sha256=sha256(output / filename),
                differences=name + "-differences.json",
                change_count=len(changes),
            )

        # observations.json participates in the original profile's provenance;
        # do not rewrite it with extra review metadata after hashing the profile.
        baseline = json.loads(
            (ROOT / "tests/fixtures/reference/observations.json").read_text(
                encoding="utf-8"
            )
        )
        changes = compare_evidence(baseline, processor)
        write_json(output / "processor-differences.json", dict(differences=changes))
        manifest["components"]["processor"] = dict(
            path="observations.json",
            sha256=sha256(output / "observations.json"),
            differences="processor-differences.json",
            change_count=len(changes),
        )
        for name, (filename, module_name) in COMPONENTS.items():
            print(f"Capturing {name}", flush=True)
            kwargs = dict(reference_profile=identity)
            if name in ("conversion", "sources"):
                kwargs["verify_expected"] = False
            evidence = importlib.import_module(module_name).capture(
                compiler.executable, **kwargs
            )
            retain(name, filename, evidence)
        manifest["status"] = "captured"
        return manifest
    except Exception as error:
        manifest["error"] = f"{type(error).__name__}: {error}"
        raise
    finally:
        write_json(output / "manifest.json", manifest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", default="gfortran")
    parser.add_argument("--expected-version", default="15.1.0")
    parser.add_argument("--expected-target", default="x86_64-linux-gnu")
    parser.add_argument(
        "--image", help="Pinned container digest, when run in a container."
    )
    parser.add_argument(
        "--output-dir", type=Path, default=ROOT / "build/native-candidate"
    )
    args = parser.parse_args()
    report = capture(
        args.compiler,
        args.output_dir,
        expected_version=args.expected_version,
        expected_target=args.expected_target,
        image=args.image,
    )
    print(
        f"Captured {len(report['components'])} components; native policy review remains pending."
    )


if __name__ == "__main__":
    main()
