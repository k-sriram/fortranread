"""Record a source/tag identity, distribution hashes and qualification results."""

from __future__ import annotations

import argparse
import ast
import hashlib
import importlib.metadata
import json
import math
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import check_distribution as distribution
from tools.measure_workloads import selected_cases, summarize
from tools.qualify_runtime import inspect_junit

HOSTS = {
    "windows-x86_64": ("Windows", "x86_64"),
    "linux-x86_64": ("Linux", "x86_64"),
    "macos-x86_64": ("Darwin", "x86_64"),
    "macos-arm64": ("Darwin", "arm64"),
}
PYTHONS = ("3.11", "3.12", "3.13", "3.14", "3.15")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(*arguments, optional=False):
    result = subprocess.run(
        ["git", "-C", str(ROOT), *arguments], capture_output=True, text=True
    )
    if result.returncode and not optional:
        raise ValueError(result.stderr.strip() or "Git command failed")
    return result.stdout.strip() if result.returncode == 0 else None


def source_identity(version, *, require_tag=False):
    require(
        not git("status", "--porcelain", "--untracked-files=normal"),
        "release source must be committed and clean",
    )
    commit = git("rev-parse", "HEAD")
    require(
        not os.environ.get("GITHUB_SHA") or os.environ["GITHUB_SHA"] == commit,
        "GitHub source commit differs from checkout HEAD",
    )
    tree = ast.parse(git("show", "HEAD:src/fortranread/__init__.py"))
    committed_version = next(
        ast.literal_eval(node.value)
        for node in tree.body
        if isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Name) and target.id == "__version__"
            for target in node.targets
        )
    )
    require(
        committed_version == version,
        "committed package version differs from distribution version",
    )
    tag = "v" + version
    target = git(
        "rev-parse", "--verify", "refs/tags/" + tag + "^{commit}", optional=True
    )
    require(
        target is None or target == commit,
        "release tag points to a different source commit",
    )
    ref = os.environ.get("GITHUB_REF", "")
    if ref.startswith("refs/tags/"):
        require(ref == "refs/tags/" + tag, "pushed tag differs from package version")
        require_tag = True
    require(
        not require_tag or target == commit, "expected release tag is missing: " + tag
    )
    return dict(
        commit=commit,
        tree=git("rev-parse", "HEAD^{tree}"),
        version=version,
        expected_tag=tag,
        tag_commit=target,
        tag_verified=target == commit,
    )


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def qualifications(directory, inspections, source, *, qualification_run_id=None):
    """Bind every installed-wheel and workload report to these exact inputs."""
    commit, version = source["commit"], source["version"]
    run_ids, runtime = set(), []
    expected_paths = set()
    for host, (system, machine) in HOSTS.items():
        for python in PYTHONS:
            for variant in ("original", "rebuilt"):
                path = (
                    directory / f"runtime-{host}-py{python}" / variant / "runtime.json"
                )
                expected_paths.add(path)
                report = read_json(path)
                require(
                    report["status"] == "passed",
                    f"failed runtime qualification: {path}",
                )
                identity = report["host"]
                require(
                    identity["implementation"] == "CPython"
                    and identity["pointer_bits"] == 64
                    and identity["system"] == system
                    and identity["machine"] == machine
                    and ".".join(identity["python"].split(".")[:2]) == python,
                    f"runtime host identity differs: {path}",
                )
                runner = identity["runner"]
                require(
                    runner["GITHUB_SHA"] == commit,
                    f"runtime report is for a different commit: {path}",
                )
                require(
                    bool(runner["GITHUB_RUN_ID"]),
                    f"runtime report lacks its CI run: {path}",
                )
                run_ids.add(str(runner["GITHUB_RUN_ID"]))
                inspection = inspections[variant]
                expected = {
                    inspection["wheel"]: inspection["wheel_sha256"],
                    inspection["sdist"]: inspection["sdist_sha256"],
                }
                require(
                    report["artifacts"] == expected,
                    f"runtime artifact checksums differ: {path}",
                )
                details = report["distribution"]
                require(
                    details["status"] == "passed"
                    and details["runtime_checked"] is True
                    and details["compiler_available"] is False
                    and details["runtime_dependencies"] == []
                    and details["wheel_sha256"] == inspection["wheel_sha256"]
                    and details["sdist_sha256"] == inspection["sdist_sha256"],
                    f"runtime distribution check differs: {path}",
                )
                require(
                    report["installation"]["version"] == version,
                    f"installed version differs: {path}",
                )
                tests = inspect_junit(path.parent / "pytest.xml")
                require(
                    tests == report["tests"],
                    f"JUnit results differ from runtime report: {path}",
                )
                commands = report["commands"]
                require(
                    {item["log"] for item in commands}
                    == {
                        "distribution.log",
                        "install-test-tools.log",
                        "install-wheel.log",
                        "pytest.log",
                    }
                    and all(
                        item["returncode"] == 0
                        and (path.parent / item["log"]).is_file()
                        for item in commands
                    ),
                    f"missing or failed runtime commands/logs: {path}",
                )
                runtime.append(
                    dict(
                        host=host,
                        python=identity["python"],
                        variant=variant,
                        report=path.relative_to(directory).as_posix(),
                        report_sha256=sha256(path),
                        junit_sha256=sha256(path.parent / "pytest.xml"),
                        **tests,
                    )
                )
    require(
        set(directory.glob("runtime-*/*/runtime.json")) == expected_paths,
        "unexpected runtime report set",
    )
    require(len(run_ids) == 1, "qualification reports mix different CI runs")
    (run_id,) = run_ids
    expected_run_id = (
        os.environ.get("GITHUB_RUN_ID") or None
        if qualification_run_id is None
        else qualification_run_id
    )
    require(
        expected_run_id is None or expected_run_id == run_id,
        "qualification reports are from a different workflow run",
    )
    expected_source = {
        name.removeprefix("fortranread/"): hashlib.sha256(content).hexdigest()
        for name, content in distribution.runtime_files().items()
        if name.endswith((".py", ".json"))
    }
    harness = sha256(ROOT / "tools/measure_workloads.py")
    baseline = read_json(
        ROOT / "docs/verification/m13-ci-0a5046a/workloads-linux-x86_64-py3.11.json"
    )
    expected_inputs = {
        (item["scenario"], item["size"]): item["input_sha256"]
        for item in baseline["results"]
    }
    workloads = []
    for host, (system, machine) in HOSTS.items():
        path = directory / f"workloads-{host}-py3.11" / "report.json"
        report = read_json(path)
        require(
            report["source_revision"] == commit
            and str(report["workflow_run_id"]) == run_id,
            f"workload report is for a different source or run: {path}",
        )
        actual_machine = {"amd64": "x86_64", "aarch64": "arm64"}.get(
            report["machine"].lower(), report["machine"].lower()
        )
        platform_matches = (
            report["platform"].startswith(("macOS-", "Darwin-"))
            if system == "Darwin"
            else report["platform"].startswith(system + "-")
        )
        require(
            report["python"].startswith("3.11.")
            and actual_machine == machine
            and platform_matches,
            f"workload host identity differs: {path}",
        )
        require(
            report["installed_required"] is True
            and report["source_sha256"] == expected_source
            and report["harness_sha256"] == harness,
            f"workload source/harness differs: {path}",
        )
        samples = report["results"]
        require(
            report["scale"] == "sweep"
            and report["samples_per_case"] == 3
            and len(samples) == 54
            and {(item["scenario"], item["size"]) for item in samples}
            == set(selected_cases("sweep")),
            f"workload cases or repeat counts differ: {path}",
        )
        for scenario, size in selected_cases("sweep"):
            case = [
                item
                for item in samples
                if (item["scenario"], item["size"]) == (scenario, size)
            ]
            require(
                len(case) == 3 and {item["repetition"] for item in case} == {1, 2, 3},
                f"workload repeats differ: {path}",
            )
        require(
            all(
                item["status"] == "OK"
                and item["input_sha256"]
                == expected_inputs[item["scenario"], item["size"]]
                and item["profile_id"] == "gfortran-15.1.0-x86_64-w64-mingw32"
                and math.isfinite(item["elapsed_seconds"])
                and item["elapsed_seconds"] > 0
                and item["traced_peak_bytes"] > 0
                and item["process_peak_rss_bytes"] > 0
                for item in samples
            ),
            f"failed or invalid workload sample: {path}",
        )
        require(
            report["summaries"] == summarize(samples),
            f"workload summaries differ: {path}",
        )
        workloads.append(
            dict(
                host=host,
                samples=len(samples),
                report=path.relative_to(directory).as_posix(),
                report_sha256=sha256(path),
                summaries=report["summaries"],
            )
        )
    require(
        len(list(directory.glob("workloads-*/report.json"))) == 4,
        "unexpected workload report set",
    )
    return dict(
        status="passed",
        workflow_run_id=run_id,
        runtime=runtime,
        workloads=workloads,
        scope="40 installed-wheel qualifications and four workload sweeps; native compiler verification is separate",
    )


def check(
    dist_dir,
    rebuilt_dir,
    output_dir,
    *,
    evidence_dir=None,
    require_tag=False,
    require_qualified=False,
    qualification_run_id=None,
):
    output_dir.mkdir(parents=True, exist_ok=True)
    report = dict(
        schema_version=1,
        status="failed",
        captured_utc=datetime.now(timezone.utc).isoformat(),
    )
    try:
        project, version = distribution.project_metadata()
        report["source"] = source_identity(
            version, require_tag=require_tag or require_qualified
        )
        inspections = {
            "original": distribution.inspect_distribution(dist_dir),
            "rebuilt": distribution.inspect_distribution(rebuilt_dir),
        }
        wheel_name = (
            project["name"].replace("-", "_") + "-" + version + "-py3-none-any.whl"
        )
        source_name = project["name"] + "-" + version + ".tar.gz"
        for inspection in inspections.values():
            require(
                inspection["wheel"] == wheel_name
                and inspection["sdist"] == source_name,
                "distribution filenames disagree with the package version",
            )
        require(
            inspections["original"]["sdist_sha256"]
            == inspections["rebuilt"]["sdist_sha256"],
            "rebuilt wheel does not accompany the same source archive",
        )
        report["distributions"] = inspections
        report["comparison"] = distribution.compare_distributions(dist_dir, rebuilt_dir)
        files = [
            path
            for directory in (dist_dir, rebuilt_dir)
            for path in distribution.artifacts(directory)
        ]
        command = [
            sys.executable,
            "-I",
            "-m",
            "twine",
            "check",
            "--strict",
            *map(str, files),
        ]
        with (output_dir / "metadata.log").open("w", encoding="utf-8") as log:
            result = subprocess.run(
                command, stdout=log, stderr=subprocess.STDOUT, check=False
            )
        require(
            result.returncode == 0,
            "package metadata validation failed; see metadata.log",
        )
        report["metadata_validation"] = dict(
            status="passed",
            tool="twine",
            version=importlib.metadata.version("twine"),
            command=command,
            log_sha256=sha256(output_dir / "metadata.log"),
        )
        checksums = {}
        for variant, directory in (("original", dist_dir), ("rebuilt", rebuilt_dir)):
            checksums.update(
                {
                    variant + "/" + path.name: sha256(path)
                    for path in distribution.artifacts(directory)
                }
            )
        report["sha256"] = checksums
        report["sizes_bytes"] = {
            variant + "/" + path.name: path.stat().st_size
            for variant, directory in (("original", dist_dir), ("rebuilt", rebuilt_dir))
            for path in distribution.artifacts(directory)
        }
        report["qualification"] = (
            qualifications(
                evidence_dir,
                inspections,
                report["source"],
                qualification_run_id=qualification_run_id,
            )
            if evidence_dir is not None
            else dict(status="not_requested")
        )
        qualified = (
            report["source"]["tag_verified"]
            and report["qualification"]["status"] == "passed"
        )
        require(
            not require_qualified or qualified,
            "full runtime/workload evidence and the matching tag are required",
        )
        report["status"] = "qualified" if qualified else "prepared"
        report["publication_performed"] = False
    except Exception as error:
        report["error"] = f"{type(error).__name__}: {error}"
    finally:
        (output_dir / "release.json").write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8"
        )
        sums = output_dir / "SHA256SUMS"
        if report["status"] != "failed":
            sums.write_text(
                "".join(
                    digest + "  " + name + "\n"
                    for name, digest in sorted(report["sha256"].items())
                ),
                encoding="utf-8",
            )
        else:
            sums.unlink(missing_ok=True)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist-dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--rebuilt-dir", type=Path, default=ROOT / "build/sdist-wheel")
    parser.add_argument("--evidence-dir", type=Path)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "build/release")
    parser.add_argument("--require-tag", action="store_true")
    parser.add_argument("--require-qualified", action="store_true")
    parser.add_argument(
        "--qualification-run-id",
        help="expected source run when rechecking evidence in a separate publishing run",
    )
    args = parser.parse_args(argv)
    report = check(
        args.dist_dir.resolve(),
        args.rebuilt_dir.resolve(),
        args.output_dir.resolve(),
        evidence_dir=args.evidence_dir.resolve() if args.evidence_dir else None,
        require_tag=args.require_tag,
        require_qualified=args.require_qualified,
        qualification_run_id=args.qualification_run_id,
    )
    print(json.dumps(report, indent=2))
    return 1 if report["status"] == "failed" else 0


if __name__ == "__main__":
    raise SystemExit(main())
