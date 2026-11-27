# fortranread

A Python library for reproducing Fortran input operations.

Each read combines an input source, explicit Fortran destination types and the
state of a file connection. The library preserves the resulting values,
destination state, record consumption and I/O conditions.

## Project status

M1-M4 are complete: the package provides destination descriptors, validated
processor profiles, result and position states, dependent read plans and
sequential formatted record sources, positioning and target conversion. Normal use
requires no compiler or runtime dependencies.
Complete typed reader operations follow in M5-M7.
The design's reader examples describe the intended interfaces.

The initial scope covers sequential list-directed, explicitly formatted,
internal-file and unformatted binary input, together with the destination
types, dependent input lists and positioning needed to support those operations.

- [Design specification](docs/design.md)
- [Phase 1 implementation plan](PLANNING.md)
- [Implemented shared contracts and examples](docs/shared-contracts.md)
- [Record sources, positioning and recovery](docs/sources.md)
- [Target conversion and processor policy](docs/conversion.md)
- [Compatibility baseline](docs/compatibility.md)
- [Reference cases and data schemas](docs/reference-cases.md)
- [Resolved operation catalogue](docs/coverage/README.md)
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

Run the compiler-independent checks with:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Run the named compiler reference suite explicitly with:

```powershell
.\.venv\Scripts\python.exe -m pytest -q --run-reference --fortran-compiler gfortran
```

The reference run checks compiler identity and the recorded build. A missing
or mismatched compiler is an error when reference execution is requested.

GNU Fortran 15.1.0 is the first verification reference. A Fortran compiler is a
development dependency for reference tests, not a package runtime requirement.

## Available contracts

```python
from fortranread import Integer, Real, Character, ProcessorProfile

profile = ProcessorProfile.load()
assert Integer().resolve(profile).kind == 4
assert Real(kind=8).resolve(profile).storage_bits == 64
assert Character(length=80).resolve(profile).length == 80
assert profile.supported_operations == frozenset()
```

Only library descriptor instances declare destinations; Python type objects
such as `float` are rejected. Python scalar values remain the carriers for
initial values and results. Initial values must already fit their target
representation exactly.

The [shared-contract example](examples/shared_contracts.py) demonstrates plan
expansion and result states using already converted values. It performs no
input parsing. Run it with `python examples/shared_contracts.py`.

`FormattedSource` supplies the implemented record layer for paths, attached
streams and internal files. The [record-source example](examples/record_sources.py)
demonstrates traversal, BACKSPACE, REWIND and internal restart. It performs no
typed input conversion. Run it with `python examples/record_sources.py`.

`convert_text()` and `TextConverter` convert isolated values and complete
fields using explicit descriptors. The exact `round_decimal()` backend also
provides mathematical rounding modes. The named processor's measured I/O
deviations are recorded separately and exposed in conversion metadata.
Run `python examples/target_conversion.py` for an example.

## License

A project license has not been selected.
