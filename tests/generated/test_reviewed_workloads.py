"""Offline integrity and comparability checks for the reviewed CI measurements."""

import hashlib
import json
from pathlib import Path

import pytest

from tools.measure_workloads import selected_cases, summarize

ROOT = Path(__file__).resolve().parents[2]
DIRECTORY = ROOT / "docs/verification"
RECEIPT = json.loads((DIRECTORY / "m13-ci-0a5046a.json").read_text(encoding="utf-8"))
REPORTS = {
    name: json.loads((DIRECTORY / record["path"]).read_text(encoding="utf-8"))
    for name, record in RECEIPT["workloads"].items()
}


@pytest.mark.parametrize("name", sorted(REPORTS))
def test_reviewed_measurements_cover_all_sizes_and_repeats(name):
    report, record = REPORTS[name], RECEIPT["workloads"][name]
    assert (
        hashlib.sha256((DIRECTORY / record["path"]).read_bytes()).hexdigest()
        == record["sha256"]
    )
    assert (
        report["source_revision"] == RECEIPT["reviewed_commit"]
        and report["workflow_run_id"] == "46302224139"
    )
    assert report["installed_required"] and report["samples_per_case"] == 3
    assert len(report["results"]) == 54 and report["summaries"] == summarize(
        report["results"]
    )
    assert all(item["status"] == "OK" for item in report["results"])
    assert all(
        item["elapsed_seconds"] > 0
        and item["traced_peak_bytes"] > 0
        and item["process_peak_rss_bytes"] > 0
        for item in report["results"]
    )
    assert {(item["scenario"], item["size"]) for item in report["results"]} == set(
        selected_cases("sweep")
    )
    for scenario, size in selected_cases("sweep"):
        samples = [
            item
            for item in report["results"]
            if (item["scenario"], item["size"]) == (scenario, size)
        ]
        assert {item["repetition"] for item in samples} == {1, 2, 3}
        assert len({item["input_sha256"] for item in samples}) == 1


def test_four_hosts_measured_the_same_code_profile_and_inputs():
    reference = next(iter(REPORTS.values()))
    expected_inputs = {
        (item["scenario"], item["size"]): item["input_sha256"]
        for item in reference["results"]
    }
    assert set(REPORTS) == {
        "workloads-linux-x86_64-py3.11",
        "workloads-windows-x86_64-py3.11",
        "workloads-macos-x86_64-py3.11",
        "workloads-macos-arm64-py3.11",
    }
    for report in REPORTS.values():
        assert (
            report["source_sha256"] == reference["source_sha256"]
            and report["harness_sha256"] == reference["harness_sha256"]
        )
        assert all(
            item["profile_id"] == "gfortran-15.1.0-x86_64-w64-mingw32"
            for item in report["results"]
        )
        assert {
            (item["scenario"], item["size"]): item["input_sha256"]
            for item in report["results"]
        } == expected_inputs


def test_qualified_commit_has_all_runtime_and_workload_jobs():
    run = next(run for run in RECEIPT["runs"] if run["id"] == 46302224139)
    assert (
        run["head_sha"] == RECEIPT["reviewed_commit"] and run["conclusion"] == "success"
    )
    assert len([job for job in run["jobs"] if job["name"].startswith("CPython ")]) == 20
    assert (
        len([job for job in run["jobs"] if job["name"].startswith("Workloads / ")]) == 4
    )
    assert len(run["jobs"]) == 25 and all(
        job["conclusion"] == "success" for job in run["jobs"]
    )
