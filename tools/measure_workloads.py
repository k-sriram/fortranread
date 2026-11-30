"""Measure bounded reader workloads in fresh children; report time and peak memory."""

import argparse
import ctypes
import hashlib
import io
import json
import os
import platform
import statistics
import struct
import subprocess
import sys
import time
import tracemalloc
from datetime import datetime, timezone
from pathlib import Path

SCENARIOS = (
    "large-record",
    "integer-array",
    "repeated-plan",
    "dependent-plan",
    "binary-subrecords",
    "forward-records",
)


def peak_rss():
    if sys.platform == "win32":
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD)] + [
                (name, ctypes.c_size_t)
                for name in (
                    "peak",
                    "working",
                    "pool_peak_paged",
                    "pool_paged",
                    "pool_peak_nonpaged",
                    "pool_nonpaged",
                    "pagefile",
                    "pagefile_peak",
                )
            ]

        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        psapi = ctypes.WinDLL("psapi", use_last_error=True)
        psapi.GetProcessMemoryInfo.argtypes = [
            wintypes.HANDLE,
            ctypes.c_void_p,
            wintypes.DWORD,
        ]
        if not psapi.GetProcessMemoryInfo(
            kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb
        ):
            raise ctypes.WinError(ctypes.get_last_error())
        return counters.peak
    import resource

    value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return value if sys.platform == "darwin" else value * 1024


def measure(scenario, size, profile_id):
    import fortranread
    from fortranread import (
        Character,
        Field,
        FortranReader,
        Integer,
        ProcessorProfile,
        ReadPlan,
        Repeat,
    )
    from tests.reference.extended_formats_cases import ForwardBytes

    profile = ProcessorProfile.load(profile_id)
    if scenario == "large-record":
        raw = b"X" * size + b"\n"
        plan = ReadPlan.from_types(Character(size))
        reader = FortranReader.from_stream(io.BytesIO(raw), profile=profile)
        fmt, iterations, expected = "(A)", 1, size
    elif scenario in ("integer-array", "dependent-plan"):
        raw = (
            ((str(size) + " ") if scenario == "dependent-plan" else "").encode()
            + b"17 " * size
            + b"\n"
        )
        plan = (
            ReadPlan(
                Field("n", Integer()), Repeat("values", Integer(), lambda c: c["n"])
            )
            if scenario == "dependent-plan"
            else ReadPlan(Repeat("values", Integer(), size))
        )
        reader = FortranReader.from_stream(io.BytesIO(raw), profile=profile)
        fmt, iterations, expected = "*", 1, size + (scenario == "dependent-plan")
    elif scenario == "binary-subrecords":
        payload = struct.pack("<i", 17) * size
        pieces = [
            payload[start : start + 1024] for start in range(0, len(payload), 1024)
        ]
        raw = b"".join(
            struct.pack("<i", -len(part) if j + 1 < len(pieces) else len(part))
            + part
            + struct.pack("<i", -len(part) if j else len(part))
            for j, part in enumerate(pieces)
        )
        plan = ReadPlan(Repeat("values", Integer(), size))
        reader = FortranReader.from_stream(
            ForwardBytes(raw), profile=profile, form="unformatted"
        )
        fmt, iterations, expected = None, 1, size
    else:
        raw = b"17\n" * size
        plan = ReadPlan.from_types(Integer())
        reader = FortranReader.from_stream(
            ForwardBytes(raw) if scenario == "forward-records" else io.BytesIO(raw),
            profile=profile,
        )
        fmt, iterations, expected = "*", size, 1
    # Input construction, profile loading and plan construction precede the
    # timed/traced region. Whole-process peak RSS deliberately includes them.
    tracemalloc.start()
    start = time.perf_counter()
    with reader:
        for _ in range(iterations):
            result = reader.execute(plan, format=fmt)
            if result.condition.value != "OK":
                raise RuntimeError(f"workload read failed: {result.condition.value}")
            if scenario == "large-record":
                value = result.values[0]
                if len(value) != expected or value.count("X") != expected:
                    raise RuntimeError(
                        "character workload value disagrees with the input"
                    )
            else:
                destinations = result.destinations
                if len(destinations) != expected or any(
                    item.value
                    != (size if scenario == "dependent-plan" and index == 0 else 17)
                    for index, item in enumerate(destinations)
                ):
                    raise RuntimeError(
                        "integer workload values disagree with the input"
                    )
        del result
    seconds = time.perf_counter() - start
    _, traced_peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return dict(
        scenario=scenario,
        size=size,
        input_bytes=len(raw),
        input_sha256=hashlib.sha256(raw).hexdigest(),
        iterations=iterations,
        elapsed_seconds=seconds,
        traced_peak_bytes=traced_peak,
        process_peak_rss_bytes=peak_rss(),
        status="OK",
        profile_id=profile.id,
        implementation_path=str(Path(fortranread.__file__).resolve()),
    )


def selected_cases(scale, explicit=None):
    if explicit:
        cases = []
        for item in explicit:
            scenario, separator, text = item.partition(":")
            if not separator or scenario not in SCENARIOS:
                raise ValueError("--case must be SCENARIO:POSITIVE_SIZE")
            size = int(text)
            if size < 1:
                raise ValueError("workload sizes must be positive")
            cases.append((scenario, size))
        if len(set(cases)) != len(cases):
            raise ValueError("duplicate workload case")
        return cases
    levels = (
        ((1024, 16, 16, 16, 16, 16),)
        if scale == "smoke"
        else (
            (
                (65536, 2048, 256, 2048, 2048, 256),
                (262144, 8192, 1024, 8192, 8192, 1024),
                (1048576, 32768, 4096, 32768, 32768, 4096),
            )
            if scale == "sweep"
            else ((262144, 8192, 1024, 8192, 8192, 1024),)
        )
    )
    return [
        (scenario, size) for sizes in levels for scenario, size in zip(SCENARIOS, sizes)
    ]


def summarize(results):
    summaries = []
    keys = dict.fromkeys((item["scenario"], item["size"]) for item in results)
    for scenario, size in keys:
        samples = [
            item
            for item in results
            if (item["scenario"], item["size"]) == (scenario, size)
        ]
        good = [item for item in samples if item["status"] == "OK"]
        summary = dict(
            scenario=scenario,
            size=size,
            samples=len(samples),
            successful_samples=len(good),
            status="OK" if len(good) == len(samples) else "INCOMPLETE",
        )
        if good:
            summary.update(
                median_seconds=statistics.median(
                    item["elapsed_seconds"] for item in good
                ),
                minimum_seconds=min(item["elapsed_seconds"] for item in good),
                maximum_seconds=max(item["elapsed_seconds"] for item in good),
                traced_peak_bytes=max(item["traced_peak_bytes"] for item in good),
                process_peak_rss_bytes=max(
                    item["process_peak_rss_bytes"] for item in good
                ),
            )
        summaries.append(summary)
    return summaries


def run_sample(argv, timeout):
    try:
        process = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as error:

        def decoded(value):
            return (
                value.decode("utf-8", errors="replace")
                if isinstance(value, bytes)
                else value
            )

        return dict(
            status="TIMEOUT",
            stdout=decoded(error.stdout),
            stderr=decoded(error.stderr),
            timeout_seconds=timeout,
        )
    if process.returncode:
        return dict(
            status="ERROR",
            returncode=process.returncode,
            stdout=process.stdout,
            stderr=process.stderr,
        )
    try:
        result = json.loads(process.stdout)
        if not isinstance(result, dict) or result.get("status") != "OK":
            raise ValueError("invalid child result")
    except (ValueError, TypeError) as error:
        return dict(
            status="HARNESS_ERROR",
            stdout=process.stdout,
            stderr=process.stderr,
            error=str(error),
        )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("build/workloads.json"))
    parser.add_argument(
        "--scale", choices=("smoke", "standard", "sweep"), default="standard"
    )
    parser.add_argument(
        "--case", action="append", help="SCENARIO:SIZE; repeat to select explicit cases"
    )
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--timeout", type=float, default=60)
    parser.add_argument(
        "--require-installed",
        action="store_true",
        help="reject importing the checkout's src directory",
    )
    parser.add_argument("--profile", default="gfortran-15.1.0-x86_64-w64-mingw32")
    parser.add_argument("--child", choices=SCENARIOS, help=argparse.SUPPRESS)
    parser.add_argument("--size", type=int, help=argparse.SUPPRESS)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    if args.child:
        print(json.dumps(measure(args.child, args.size, args.profile)))
        return
    if args.repeats < 1 or args.timeout <= 0:
        parser.error("repeats and timeout must be positive")
    try:
        cases = selected_cases(args.scale, args.case)
    except ValueError as error:
        parser.error(str(error))
    report = dict(
        schema_version=2,
        captured_utc=datetime.now(timezone.utc).isoformat(),
        python=sys.version,
        executable=sys.executable,
        platform=platform.platform(),
        machine=platform.machine(),
        processor=platform.processor(),
        cpu_count=os.cpu_count(),
        scale=args.scale,
        samples_per_case=args.repeats,
        source_revision=os.environ.get("GITHUB_SHA"),
        workflow_run_id=os.environ.get("GITHUB_RUN_ID"),
        memory_scope="tracemalloc: reader execution and validation; peak RSS: entire fresh child including input setup",
        timing_scope="reader execution, value/count validation, result disposal and reader close; input/profile/plan setup excluded",
        timeout_seconds=args.timeout,
        results=[],
    )
    import fortranread

    package = Path(fortranread.__file__).resolve().parent
    if args.require_installed and package.is_relative_to(root / "src"):
        parser.error("workload qualification requires an installed wheel")
    report["implementation_path"] = str(package)
    report["installed_required"] = args.require_installed
    report["source_sha256"] = {
        path.relative_to(package)
        .as_posix(): hashlib.sha256(path.read_bytes())
        .hexdigest()
        for path in sorted(package.rglob("*"))
        if path.suffix in (".py", ".json")
    }
    report["harness_sha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    for scenario, size in cases:
        for repetition in range(1, args.repeats + 1):
            argv = [
                sys.executable,
                str(Path(__file__).resolve()),
                "--child",
                scenario,
                "--size",
                str(size),
                "--profile",
                args.profile,
            ]
            result = run_sample(argv, args.timeout)
            result.update(
                scenario=scenario, size=size, repetition=repetition, argv=argv
            )
            report["results"].append(result)
            print(
                f"{scenario} size={size} sample={repetition}: {result['status']}",
                flush=True,
            )
            # Retain every completed child before starting the next one, so
            # cancellation or a CI job timeout still leaves useful evidence.
            report["summaries"] = summarize(report["results"])
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(
                json.dumps(report, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
                newline="\n",
            )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    if any(result["status"] != "OK" for result in report["results"]):
        parser.exit(1, "Workload failure details retained in report\n")


if __name__ == "__main__":
    main()
