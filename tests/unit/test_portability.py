"""Qualification must reject unexpected skips, wrong identities and failed captures."""

import json
from dataclasses import replace

import pytest

from tests.reference.runner import (
    Compiler,
    CompilerMismatch,
    CompilerUnavailable,
    capture_profile,
)
from tools.probe_portability import compare_evidence
from tools.qualify_runtime import REFERENCE_SKIP, inspect_junit, qualify


def test_explicit_native_identity_cannot_relabel_a_different_build():
    selected = Compiler(
        "/opt/gcc/bin/gfortran",
        "15.1.0",
        "x86_64-linux-gnu",
        "GNU Fortran",
        "a" * 64,
        {"path": "/opt/gcc/lib/libgfortran.so.5", "sha256": "b" * 64},
        {"LC_ALL": "C.UTF-8"},
    )
    record = dict(id="candidate", compiler=selected.as_dict())
    assert capture_profile(selected, record) == record
    for changed in (
        replace(selected, version="15.2.0"),
        replace(selected, target="aarch64-linux-gnu"),
        replace(selected, sha256="c" * 64),
        replace(selected, runtime=None),
        replace(selected, runtime={"path": "elsewhere", "sha256": "d" * 64}),
        replace(selected, environment={"LC_ALL": "C"}),
        replace(
            selected, environment={"LC_ALL": "C.UTF-8", "GFORTRAN_CONVERT_UNIT": "swap"}
        ),
    ):
        with pytest.raises(CompilerMismatch):
            capture_profile(changed, record)
    # Paths are incidental; the actual binary, runtime and settings are bound.
    assert (
        capture_profile(
            replace(
                selected,
                executable="/another/gfortran",
                runtime={"path": "/another/libgfortran.so.5", "sha256": "b" * 64},
            ),
            record,
        )
        == record
    )


def test_native_comparison_retains_conditions_values_bytes_and_diagnostics():
    expected = dict(
        observations={
            "case": {
                "first_condition": "OK",
                "first_iostat": "0",
                "value_1": "3F800000",
                "first_message": "hex:",
            }
        },
        fixtures={"data": {"hex": "0100"}},
        captured_utc="earlier",
        compiler={"path": "old"},
    )
    actual = dict(
        observations={
            "case": {
                "first_condition": "ERROR",
                "first_iostat": "5010",
                "first_message": "hex:41",
            }
        },
        fixtures={"data": {"hex": "0001"}},
        captured_utc="later",
        compiler={"path": "new"},
    )
    changes = compare_evidence(expected, actual)
    assert len(changes) == 5
    assert sum(change["category"] == "diagnostic" for change in changes) == 2
    assert sum(change["category"] == "missing-observable" for change in changes) == 1
    assert (
        compare_evidence(
            expected, {**expected, "captured_utc": "later", "compiler": {}}
        )
        == []
    )


@pytest.mark.parametrize(
    "detail",
    [
        '<skipped message="unexpected missing environment"/>',
        '<failure message="a runtime failure"/>',
        '<error message="a setup failure"/>',
        '<skipped type="pytest.xfail" message="not implemented"/>',
    ],
)
def test_runtime_gate_rejects_missing_or_failed_runtime_checks(tmp_path, detail):
    path = tmp_path / "pytest.xml"
    path.write_text(
        f'<testsuites><testsuite errors="0"><testcase name="runtime">{detail}</testcase></testsuite></testsuites>'
    )
    with pytest.raises(ValueError):
        inspect_junit(path)


def test_runtime_gate_accepts_only_deliberately_excluded_native_checks(tmp_path):
    path = tmp_path / "pytest.xml"
    path.write_text(
        f'<testsuites><testsuite errors="0"><testcase name="runtime"/>'
        f'<testcase classname="tests.reference" name="native"><skipped message="{REFERENCE_SKIP}"/>'
        "</testcase></testsuite></testsuites>"
    )
    report = inspect_junit(path)
    assert report == dict(passed=1, native_checks_excluded=["tests.reference::native"])
    path.write_text('<testsuites><testsuite tests="0" errors="0"/></testsuites>')
    with pytest.raises(ValueError, match="any tests"):
        inspect_junit(path)
    path.write_text(
        '<testsuites><testsuite errors="1"><testcase name="runtime"/></testsuite></testsuites>'
    )
    with pytest.raises(ValueError, match="session error"):
        inspect_junit(path)


def test_host_mismatch_retains_a_failed_report_before_running_installs(tmp_path):
    with pytest.raises(ValueError, match="expected OS"):
        qualify(
            tmp_path / "not-built",
            tmp_path / "reports",
            expected_system="a deliberately wrong OS",
        )
    report = json.loads((tmp_path / "reports/runtime.json").read_text())
    assert report["status"] == "failed" and report["commands"] == []
    assert report["native_fortran_qualification"] == "not_requested"


def test_failed_native_capture_is_never_a_successful_qualification(
    tmp_path, monkeypatch
):
    import tools.probe_portability as module

    def unavailable(_):
        raise CompilerUnavailable("deliberately absent")

    monkeypatch.setattr(module, "identify_compiler", unavailable)
    output = tmp_path / "capture"
    with pytest.raises(CompilerUnavailable):
        module.capture(
            "unavailable",
            output,
            expected_version="15.1.0",
            expected_target="x86_64-linux-gnu",
        )
    manifest = json.loads((output / "manifest.json").read_text())
    assert manifest["status"] == "failed"
    assert (
        manifest["review_status"] == "unreviewed" and manifest["runtime_policy"] is None
    )
    with pytest.raises(ValueError, match="empty directory"):
        module.capture(
            "unavailable",
            output,
            expected_version="15.1.0",
            expected_target="x86_64-linux-gnu",
        )
