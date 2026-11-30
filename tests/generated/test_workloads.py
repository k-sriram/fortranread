"""Small correctness checks for each measured workload; no timing assertions."""

import subprocess
import sys

import pytest

from tools.measure_workloads import (
    SCENARIOS,
    measure,
    run_sample,
    selected_cases,
    summarize,
)


@pytest.mark.parametrize("scenario", SCENARIOS)
def test_workload_checks_real_results_and_reports_memory(scenario):
    result = measure(scenario, 16, "gfortran-15.1.0-x86_64-w64-mingw32")
    assert result["status"] == "OK"
    assert result["elapsed_seconds"] > 0
    assert result["traced_peak_bytes"] > 0 and result["process_peak_rss_bytes"] > 0
    assert len(result["input_sha256"]) == 64


def test_size_selection_and_repeat_summary_keep_failures_visible():
    cases = selected_cases("sweep")
    assert len(cases) == 18 and len(set(cases)) == 18
    assert selected_cases("smoke", ["large-record:2097152"]) == [
        ("large-record", 2097152)
    ]
    for invalid in ("unknown:1", "large-record:0", "large-record:bad"):
        with pytest.raises(ValueError):
            selected_cases("sweep", [invalid])
    rows = [
        dict(
            scenario="large-record",
            size=1024,
            status="OK",
            elapsed_seconds=seconds,
            traced_peak_bytes=memory,
            process_peak_rss_bytes=4096,
        )
        for seconds, memory in ((3, 2048), (1, 1024), (2, 3072))
    ]
    (summary,) = summarize(rows)
    assert summary["median_seconds"] == 2 and summary["traced_peak_bytes"] == 3072
    rows.append(dict(scenario="large-record", size=1024, status="TIMEOUT"))
    (summary,) = summarize(rows)
    assert summary["status"] == "INCOMPLETE" and summary["successful_samples"] == 3


def test_child_failures_timeouts_and_unreadable_output_are_retained(monkeypatch):
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(
            args[0], 1, output=b"partial output", stderr=b"failure context"
        )

    monkeypatch.setattr(subprocess, "run", timeout)
    result = run_sample([sys.executable], 1)
    assert (
        result["status"] == "TIMEOUT"
        and result["stdout"] == "partial output"
        and result["stderr"] == "failure context"
    )
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args[0], 1, "partial", "error"
        ),
    )
    assert run_sample([sys.executable], 1)["returncode"] == 1
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args[0], 0, "not json", "details"
        ),
    )
    assert run_sample([sys.executable], 1)["status"] == "HARNESS_ERROR"
