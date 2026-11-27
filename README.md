# fortranread

A Python library for reproducing Fortran input operations.

Each read combines an input source, explicit Fortran destination types and the
state of a file connection. The library preserves the resulting values,
destination state, record consumption and I/O conditions.

## Project status

The repository contains a proposed design, an installable Python package
scaffold and an inventory of motivating input operations. Reader functionality
is not implemented. The design's API examples describe intended interfaces.

The initial scope covers sequential list-directed, explicitly formatted,
internal-file and unformatted binary input, together with the destination
types, dependent input lists and positioning needed to support those operations.

- [Design specification](docs/design.md)
- [Phase 1 implementation plan](PLANNING.md)
- [Development workflow](CONTRIBUTING.md)
- [Test plan](tests/README.md)
- [Implementation planning inventory](docs/phase1-source-audit.md)
- [Machine-readable inventory](docs/audit/phase1-read-inventory.json)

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
scaffold does not yet contain reader tests or a compiler reference-test runner.

GNU Fortran 15.1.0 is the first verification reference. A Fortran compiler is a
development dependency for reference tests, not a package runtime requirement.

## License

A project license has not been selected.
