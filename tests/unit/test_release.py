"""Reject wrong source/tag identities and stale or incomplete release evidence."""

import hashlib
import json
import subprocess
from copy import deepcopy
from pathlib import Path

import pytest

from tests.unit.test_distribution import project
from tools import check_distribution as distribution
from tools import check_release as release

REAL_ROOT = Path(__file__).resolve().parents[2]


def git(root, *arguments):
    return subprocess.check_output(
        [
            "git",
            "-C",
            str(root),
            "-c",
            "user.name=Release test",
            "-c",
            "user.email=release@example.invalid",
            "-c",
            "commit.gpgsign=false",
            "-c",
            "tag.gpgsign=false",
            *arguments,
        ],
        text=True,
        stderr=subprocess.STDOUT,
    ).strip()


@pytest.fixture
def repository(project, monkeypatch):
    for name in ("GITHUB_SHA", "GITHUB_REF", "GITHUB_RUN_ID"):
        monkeypatch.delenv(name, raising=False)
    baseline = "docs/verification/m13-ci-0a5046a/workloads-linux-x86_64-py3.11.json"
    (project / baseline).write_bytes((REAL_ROOT / baseline).read_bytes())
    (project / ".gitignore").write_text("build/\n")
    git(project, "init", "--quiet")
    git(project, "add", ".")
    git(project, "commit", "--quiet", "-m", "Synthetic release fixture")
    monkeypatch.setattr(release, "ROOT", project)
    return project


def version():
    return distribution.project_metadata()[1]


def test_untagged_source_is_distinguished_from_verified_tag(repository):
    source = release.source_identity(version())
    assert source["expected_tag"] == "v" + version()
    assert source["tag_commit"] is None and source["tag_verified"] is False


@pytest.mark.parametrize("annotated", [False, True])
def test_matching_release_tag_is_peeled_to_its_source_commit(repository, annotated):
    arguments = ["tag", "v" + version()]
    if annotated:
        arguments += ["-a", "-m", "Synthetic candidate"]
    git(repository, *arguments)
    source = release.source_identity(version(), require_tag=True)
    assert source["tag_verified"] and source["tag_commit"] == git(
        repository, "rev-parse", "HEAD"
    )


def test_tag_on_another_commit_is_rejected(repository):
    git(repository, "tag", "v" + version())
    (repository / "README.md").write_text("Changed source\n")
    git(repository, "add", "README.md")
    git(repository, "commit", "--quiet", "-m", "Different commit")
    with pytest.raises(ValueError, match="different source commit"):
        release.source_identity(version())


@pytest.mark.parametrize("name", ["README.md", "untracked.py"])
def test_dirty_or_untracked_release_source_is_rejected(repository, name):
    (repository / name).write_text("Changed\n")
    with pytest.raises(ValueError, match="committed and clean"):
        release.source_identity(version())


def test_uncommitted_version_cannot_be_claimed_as_committed(repository):
    with pytest.raises(ValueError, match="committed package version"):
        release.source_identity("99.0.0")


def test_missing_required_tag_is_rejected(repository):
    with pytest.raises(ValueError, match="release tag is missing"):
        release.source_identity(version(), require_tag=True)


@pytest.mark.parametrize(
    "variable,value,message",
    [
        ("GITHUB_SHA", "0" * 40, "differs from checkout"),
        ("GITHUB_REF", "refs/tags/v99.0.0", "tag differs from package version"),
    ],
)
def test_github_identity_must_match_checkout(
    repository, monkeypatch, variable, value, message
):
    monkeypatch.setenv(variable, value)
    with pytest.raises(ValueError, match=message):
        release.source_identity(version())


@pytest.fixture
def evidence(repository, tmp_path):
    directory = tmp_path / "evidence"
    source = release.source_identity(version())
    inspections = {
        variant: dict(
            wheel=f"fortranread-{version()}-py3-none-any.whl",
            sdist=f"fortranread-{version()}.tar.gz",
            wheel_sha256=digit * 64,
            sdist_sha256="c" * 64,
        )
        for variant, digit in (("original", "a"), ("rebuilt", "b"))
    }
    for host, (system, machine) in release.HOSTS.items():
        for python in release.PYTHONS:
            for variant, inspection in inspections.items():
                folder = directory / f"runtime-{host}-py{python}" / variant
                folder.mkdir(parents=True)
                (folder / "pytest.xml").write_text(
                    '<testsuites><testsuite errors="0"><testcase name="ran"/>'
                    '<testcase name="native"><skipped message="Use --run-reference to execute the Fortran compiler."/>'
                    "</testcase></testsuite></testsuites>"
                )
                commands = [
                    dict(log=name + ".log", returncode=0)
                    for name in (
                        "distribution",
                        "install-test-tools",
                        "install-wheel",
                        "pytest",
                    )
                ]
                for command in commands:
                    (folder / command["log"]).write_text(
                        "Synthetic successful command\n"
                    )
                report = dict(
                    status="passed",
                    host=dict(
                        implementation="CPython",
                        pointer_bits=64,
                        python=python + ".0",
                        system=system,
                        machine=machine,
                        runner=dict(GITHUB_SHA=source["commit"], GITHUB_RUN_ID="123"),
                    ),
                    artifacts={
                        inspection["wheel"]: inspection["wheel_sha256"],
                        inspection["sdist"]: inspection["sdist_sha256"],
                    },
                    distribution=dict(
                        status="passed",
                        runtime_checked=True,
                        compiler_available=False,
                        runtime_dependencies=[],
                        wheel_sha256=inspection["wheel_sha256"],
                        sdist_sha256=inspection["sdist_sha256"],
                    ),
                    installation=dict(version=version()),
                    tests=release.inspect_junit(folder / "pytest.xml"),
                    commands=commands,
                )
                (folder / "runtime.json").write_text(json.dumps(report))
    baseline = release.read_json(
        repository
        / "docs/verification/m13-ci-0a5046a/workloads-linux-x86_64-py3.11.json"
    )
    for host, (system, machine) in release.HOSTS.items():
        report = deepcopy(baseline)
        report.update(
            source_revision=source["commit"],
            workflow_run_id="123",
            python="3.11.0",
            machine=machine,
            platform=("macOS" if system == "Darwin" else system) + "-fixture",
            harness_sha256=release.sha256(repository / "tools/measure_workloads.py"),
            source_sha256={
                name.removeprefix("fortranread/"): hashlib.sha256(content).hexdigest()
                for name, content in distribution.runtime_files().items()
                if name.endswith((".py", ".json"))
            },
        )
        folder = directory / f"workloads-{host}-py3.11"
        folder.mkdir()
        (folder / "report.json").write_text(json.dumps(report))
    return directory, inspections, source


def test_all_forty_wheel_results_and_four_workload_reports_are_recorded(evidence):
    result = release.qualifications(*evidence)
    assert result["status"] == "passed" and result["workflow_run_id"] == "123"
    assert len(result["runtime"]) == 40 and len(result["workloads"]) == 4
    assert sum(item["samples"] for item in result["workloads"]) == 216


def test_default_qualification_run_must_match_the_current_workflow(
    evidence, monkeypatch
):
    monkeypatch.setenv("GITHUB_RUN_ID", "456")
    with pytest.raises(ValueError, match="different workflow run"):
        release.qualifications(*evidence)


def test_publishing_can_recheck_an_explicit_successful_source_run(
    evidence, monkeypatch
):
    monkeypatch.setenv("GITHUB_RUN_ID", "456")
    report = release.qualifications(*evidence, qualification_run_id="123")
    assert report["status"] == "passed" and report["workflow_run_id"] == "123"


@pytest.mark.parametrize("run_id", ["", "456"])
def test_explicit_source_run_cannot_accept_other_evidence(evidence, run_id):
    with pytest.raises(ValueError, match="different workflow run"):
        release.qualifications(*evidence, qualification_run_id=run_id)


@pytest.mark.parametrize(
    "damage",
    [
        "commit",
        "checksum",
        "version",
        "host",
        "failed",
        "run",
        "junit",
        "skip",
        "command",
        "missing",
    ],
)
def test_stale_failed_missing_or_inconsistent_runtime_evidence_fails(evidence, damage):
    directory, inspections, source = evidence
    path = directory / "runtime-linux-x86_64-py3.11/original/runtime.json"
    report = release.read_json(path)
    if damage == "commit":
        report["host"]["runner"]["GITHUB_SHA"] = "0" * 40
    elif damage == "checksum":
        report["artifacts"][inspections["original"]["wheel"]] = "0" * 64
    elif damage == "version":
        report["installation"]["version"] = "99.0.0"
    elif damage == "host":
        report["host"]["machine"] = "arm64"
    elif damage == "failed":
        report["status"] = "failed"
    elif damage == "run":
        report["host"]["runner"]["GITHUB_RUN_ID"] = "456"
    elif damage == "junit":
        report["tests"]["passed"] = 999
    elif damage == "skip":
        xml = path.parent / "pytest.xml"
        xml.write_text(
            xml.read_text().replace(
                "Use --run-reference to execute the Fortran compiler.",
                "Unexpected skip",
            )
        )
    elif damage == "command":
        report["commands"][0]["returncode"] = 1
    path.write_text(json.dumps(report))
    if damage == "missing":
        path.unlink()
    with pytest.raises((ValueError, FileNotFoundError)):
        release.qualifications(directory, inspections, source)


@pytest.mark.parametrize(
    "damage",
    [
        "source",
        "run",
        "harness",
        "host",
        "input",
        "samples",
        "repeat",
        "failed",
        "nan",
        "memory",
        "summary",
    ],
)
def test_workload_provenance_values_counts_and_summaries_are_checked(evidence, damage):
    directory, inspections, source = evidence
    path = directory / "workloads-linux-x86_64-py3.11/report.json"
    report = release.read_json(path)
    if damage == "source":
        report["source_sha256"] = {}
    elif damage == "run":
        report["workflow_run_id"] = "456"
    elif damage == "harness":
        report["harness_sha256"] = "0" * 64
    elif damage == "host":
        report["machine"] = "arm64"
    elif damage == "input":
        report["results"][0]["input_sha256"] = "0" * 64
    elif damage == "samples":
        report["results"].pop()
    elif damage == "repeat":
        report["results"][0]["repetition"] = 2
    elif damage == "failed":
        report["results"][0]["status"] = "ERROR"
    elif damage == "nan":
        report["results"][0]["elapsed_seconds"] = float("nan")
    elif damage == "memory":
        report["results"][0]["traced_peak_bytes"] = 0
    elif damage == "summary":
        report["summaries"][0]["median_seconds"] = 0
    path.write_text(json.dumps(report))
    with pytest.raises(ValueError):
        release.qualifications(directory, inspections, source)


def test_failed_release_check_retains_failure_and_removes_stale_checksums(
    repository, tmp_path
):
    (repository / "README.md").write_text("Dirty source\n")
    output = tmp_path / "record"
    output.mkdir()
    (output / "SHA256SUMS").write_text("Stale prior success\n")
    report = release.check(tmp_path / "dist", tmp_path / "rebuilt", output)
    assert report["status"] == "failed" and "committed and clean" in report["error"]
    assert release.read_json(output / "release.json")["status"] == "failed"
    assert not (output / "SHA256SUMS").exists()
