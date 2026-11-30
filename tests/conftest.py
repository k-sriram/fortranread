"""Reference execution is explicit; normal test collection never probes a compiler."""

from __future__ import annotations

import pytest

from tests.reference.runner import ReferenceError, capture_profile, identify_compiler


def pytest_addoption(parser):
    group = parser.getgroup("fortran-reference")
    group.addoption(
        "--run-reference",
        action="store_true",
        default=False,
        help="Run compiler reference tests; require the named baseline toolchain.",
    )
    group.addoption(
        "--fortran-compiler",
        default="gfortran",
        metavar="PATH",
        help="GNU Fortran executable for an explicitly requested reference run.",
    )


def pytest_configure(config):
    config.addinivalue_line(
        "markers", "reference: requires the named GNU Fortran baseline"
    )
    config._fortran_reference_compiler = None
    if not config.getoption("--run-reference"):
        return
    try:
        compiler = identify_compiler(config.getoption("--fortran-compiler"))
        capture_profile(compiler)
        config._fortran_reference_compiler = compiler
    except ReferenceError as exc:
        raise pytest.UsageError(f"Reference compiler check failed: {exc}") from exc


def pytest_collection_modifyitems(config, items):
    if config.getoption("--run-reference"):
        return
    skip = pytest.mark.skip(
        reason="Use --run-reference to execute the Fortran compiler."
    )
    for item in items:
        if item.get_closest_marker("reference"):
            item.add_marker(skip)


@pytest.fixture(scope="session")
def reference_compiler(pytestconfig):
    compiler = pytestconfig._fortran_reference_compiler
    if compiler is None:
        pytest.skip("Compiler reference execution was not requested.")
    return compiler
