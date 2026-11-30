"""Check the typed library, strict consumers and invalid-call rejection."""

from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(*paths: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "mypy",
            "--config-file",
            str(ROOT / "pyproject.toml"),
            "--no-incremental",
            "--no-error-summary",
            "--no-pretty",
            *paths,
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )


def main() -> None:
    if importlib.util.find_spec("mypy") is None:
        raise SystemExit(
            "Install the development extra to run typing checks: pip install -e '.[dev]'"
        )
    positive = run(
        "src/fortranread",
        "examples/typed_api.py",
        "examples/complex_reads.py",
        "tests/typing/contracts.py",
    )
    if positive.returncode:
        raise SystemExit(positive.stdout + positive.stderr)
    path = ROOT / "tests/typing/invalid.py"
    expected = {
        (number, code)
        for number, line in enumerate(path.read_text().splitlines(), 1)
        for code in re.findall(r"# E: ([a-z-]+)", line)
    }
    negative = run("tests/typing/invalid.py")
    actual = {
        (int(line), code)
        for line, code in re.findall(
            r"invalid\.py:(\d+): error: .*\[([a-z-]+)\]", negative.stdout
        )
    }
    errors = [line for line in negative.stdout.splitlines() if ": error:" in line]
    if (
        negative.returncode != 1
        or actual != expected
        or len(errors) != len(expected)
        or negative.stderr
    ):
        raise SystemExit(
            f"Static rejection mismatch: expected {sorted(expected)}, got {sorted(actual)}\n"
            + negative.stdout
            + negative.stderr
        )
    print(
        "Strict library and consumer checks passed; "
        f"all {len(expected)} invalid calls were rejected."
    )


if __name__ == "__main__":
    main()
