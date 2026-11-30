"""Run small reference programs without making the compiler a runtime dependency."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Sequence

EXPECTED_VERSION = "15.1.0"
EXPECTED_TARGET = "x86_64-w64-mingw32"
PROFILE_ID = "gfortran-15.1.0-x86_64-w64-mingw32"
DEFAULT_FLAGS = (
    "-ffree-form",
    "-std=f2023",
    "-fno-automatic",
    "-fno-align-commons",
    "-fcheck=mem",
    "-O3",
    "-Wall",
)
ENVIRONMENT_KEYS = (
    "LANG",
    "LC_ALL",
    "LC_NUMERIC",
    "GFORTRAN_CONVERT_UNIT",
    "GFORTRAN_STDIN_UNIT",
    "GFORTRAN_STDOUT_UNIT",
    "GFORTRAN_STDERR_UNIT",
    "GFORTRAN_UNBUFFERED_ALL",
    "GFORTRAN_UNBUFFERED_PRECONNECTED",
    "GFORTRAN_LIST_SEPARATOR",
    "GFORTRAN_OPTIONAL_PLUS",
    "GFORTRAN_DEFAULT_RECL",
    "GFORTRAN_FORMATTED_BUFFER_SIZE",
    "GFORTRAN_UNFORMATTED_BUFFER_SIZE",
)


class ReferenceError(RuntimeError):
    """A compiler observation could not be obtained."""


class CompilerUnavailable(ReferenceError):
    pass


class CompilerMismatch(ReferenceError):
    pass


class CommandFailed(ReferenceError):
    pass


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def relevant_environment() -> dict[str, str | None]:
    keys = set(ENVIRONMENT_KEYS)
    keys.update(key for key in os.environ if key.upper().startswith("GFORTRAN_"))
    return {key: os.environ.get(key) for key in sorted(keys)}


def run_command(
    command: Sequence[str],
    *,
    cwd: Path,
    timeout: float = 60,
    env: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Capture argv and process results; never invoke a shell."""
    argv = [str(item) for item in command]
    try:
        process = subprocess.run(
            argv,
            cwd=cwd,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError as exc:
        raise CompilerUnavailable(f"Executable unavailable: {argv[0]}") from exc
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise CommandFailed(f"Command could not finish: {argv!r}: {exc}") from exc
    record = {
        "argv": argv,
        "cwd": str(cwd.resolve()),
        "returncode": process.returncode,
        "stdout": process.stdout.decode("utf-8", errors="replace"),
        "stderr": process.stderr.decode("utf-8", errors="replace"),
    }
    if process.returncode:
        detail = record["stderr"][-6000:] or record["stdout"][-6000:]
        raise CommandFailed(f"Command exited {process.returncode}: {argv!r}\n{detail}")
    return record


@dataclass(frozen=True)
class Compiler:
    executable: str
    version: str
    target: str
    banner: str
    sha256: str
    runtime: dict[str, str] | None
    environment: dict[str, str | None]

    def require_reference(
        self, *, version: str = EXPECTED_VERSION, target: str = EXPECTED_TARGET
    ) -> None:
        if (self.version, self.target) != (version, target):
            raise CompilerMismatch(
                f"Required GNU Fortran {version} for {target}; "
                f"found {self.version} for {self.target}. "
                "These observations cannot establish the named reference profile."
            )
        overrides = {
            key: value
            for key, value in self.environment.items()
            if value is not None and key.startswith("GFORTRAN_")
        }
        if overrides:
            raise CompilerMismatch(
                f"The baseline requires unset GFORTRAN_* overrides; found {overrides!r}. "
                "Run with the recorded baseline environment."
            )

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def identify_compiler(executable: str = "gfortran") -> Compiler:
    resolved = shutil.which(executable)
    if resolved is None:
        raise CompilerUnavailable(f"Fortran compiler unavailable: {executable}")
    path = Path(resolved).resolve()
    cwd = path.parent
    version = run_command([str(path), "-dumpfullversion"], cwd=cwd)["stdout"].strip()
    target = run_command([str(path), "-dumpmachine"], cwd=cwd)["stdout"].strip()
    banner = run_command([str(path), "--version"], cwd=cwd)["stdout"].strip()
    if "GNU Fortran" not in banner:
        raise CompilerMismatch(f"Expected GNU Fortran, got: {banner.splitlines()[0]}")
    runtime = None
    library = "libgfortran.so.5" if "linux" in target else "libgfortran-5.dll"
    reported = run_command([str(path), "-print-file-name=" + library], cwd=cwd)[
        "stdout"
    ].strip()
    candidates = [Path(reported), cwd / reported, cwd / library]
    for candidate in candidates:
        if candidate.is_file():
            runtime = {"path": str(candidate.resolve()), "sha256": sha256(candidate)}
            break
    if "linux" in target and runtime is None:
        raise ReferenceError(
            "GNU/Linux capture requires an identified libgfortran.so.5"
        )
    return Compiler(
        str(path),
        version,
        target,
        banner,
        sha256(path),
        runtime,
        relevant_environment(),
    )


def capture_profile(compiler: Compiler, profile: dict | None = None) -> dict:
    """Check an explicitly selected capture identity, without granting runtime policy.

    The default is the original Windows baseline. Candidate bundles supply their
    newly identified compiler record; reviewed bundles supply their own record.
    """
    if profile is None:
        path = (
            Path(__file__).resolve().parents[2]
            / "src/fortranread/data/profiles"
            / (PROFILE_ID + ".json")
        )
        profile = json.loads(path.read_text(encoding="utf-8"))
    expected = profile["compiler"]
    compiler.require_reference(version=expected["version"], target=expected["target"])
    if compiler.sha256 != expected["sha256"]:
        raise CompilerMismatch(
            "Compiler executable differs from the recorded baseline build."
        )
    actual_runtime = compiler.runtime["sha256"] if compiler.runtime else None
    expected_runtime = expected["runtime"]["sha256"] if expected["runtime"] else None
    if actual_runtime != expected_runtime:
        raise CompilerMismatch(
            "Fortran runtime differs from the recorded baseline build."
        )
    if compiler.environment != expected["environment"]:
        raise CompilerMismatch("Runtime environment differs from the selected capture.")
    return profile


class CompilerRunner:
    def __init__(self, compiler: Compiler, flags: Sequence[str] = DEFAULT_FLAGS):
        self.compiler = compiler
        self.flags = tuple(flags)
        self.records: list[dict[str, Any]] = []

    def _environment(self) -> dict[str, str]:
        environment = os.environ.copy()
        prefix = str(Path(self.compiler.executable).parent)
        environment["PATH"] = prefix + os.pathsep + environment.get("PATH", "")
        return environment

    def compile(
        self,
        source: Path,
        directory: Path,
        *,
        extra_flags: Sequence[str] = (),
        name: str = "reference",
    ) -> Path:
        directory.mkdir(parents=True, exist_ok=True)
        executable = directory / (name + (".exe" if os.name == "nt" else ""))
        command = [
            self.compiler.executable,
            *self.flags,
            *extra_flags,
            str(source.resolve()),
            "-o",
            str(executable.resolve()),
        ]
        record = run_command(command, cwd=directory, env=self._environment())
        record["path_prepend"] = str(Path(self.compiler.executable).parent)
        record.update({"operation": "compile", "source_sha256": sha256(source)})
        self.records.append(record)
        return executable

    def run(self, executable: Path, directory: Path, *arguments: str) -> str:
        record = run_command(
            [str(executable.resolve()), *arguments],
            cwd=directory,
            env=self._environment(),
        )
        record["path_prepend"] = str(Path(self.compiler.executable).parent)
        record["operation"] = "execute"
        self.records.append(record)
        return record["stdout"]


def parse_protocol(output: str) -> dict[str, str]:
    """Parse key/value observations; character data must be encoded as hex."""
    result: dict[str, str] = {}
    for line in output.splitlines():
        if not line.strip():
            continue
        key, separator, value = line.partition(" ")
        if not separator or key in result:
            raise ReferenceError(f"Invalid or duplicate observation: {line!r}")
        result[key] = value.strip()
    return result
