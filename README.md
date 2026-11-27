# fortranread

A Python library being designed to reproduce Fortran input operations for Python
wrappers around scientific programs.

Each reader call will represent one Fortran `READ` statement, including its
destination types, record consumption, file position and status. Callers will
specify destinations using the library's explicit Fortran type descriptors.
Python type objects will not be accepted as destination descriptors.

## Current state

This repository contains the design and an installable Python package scaffold.
The reader and type APIs are not implemented. API examples in the design are
proposals, not runnable package features.

Phase one targets every read operation in the supplied TLUSTY and SYNSPEC source
versions: 430 statement locations in the initial static inventory. That includes
list-directed, explicitly formatted, internal-file and sequential unformatted
input, together with the required file positioning. This is a coverage target;
runtime compatibility has not been demonstrated.

- [Design](docs/design.md)
- [Source audit and scope](docs/phase1-source-audit.md)
- [Machine-readable inventory](docs/audit/phase1-read-inventory.json)
- [Development workflow](CONTRIBUTING.md)
- [Test plan](tests/README.md)

## Development setup

Python 3.11 or later is required. The package has no runtime dependencies.

On Windows, using PowerShell from the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -c "import fortranread; print(fortranread.__version__)"
```

On other platforms, use the corresponding virtual environment Python executable.

To build a wheel and source distribution:

```powershell
.\.venv\Scripts\python.exe -m build
```

The development extra includes pytest for future implementation tests. The
scaffold does not yet contain reader tests or a compiler-oracle harness.

GNU Fortran 15.1.0 on the user's Windows toolchain is the first reference
implementation. A Fortran compiler will be a development/test dependency, not a
requirement for importing the Python library.

## License

A project license has not been selected. Select one before public distribution.
