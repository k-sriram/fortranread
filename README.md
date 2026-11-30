# fortranread

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Built with ChatGPT-6.1](built-with-gpt-6.1.svg)](https://chatgpt.com/)
![Python Version from PEP 621 TOML](https://img.shields.io/python/required-version-toml?tomlFilePath=https%3A%2F%2Fraw.githubusercontent.com%2Fk-sriram%2Ffortranread%2Frefs%2Fheads%2Fmain%2Fpyproject.toml)
[![Tests](https://img.shields.io/github/check-suites/k-sriram/fortranread/main?label=tests)](https://github.com/k-sriram/fortranread/actions)


A Python library for reproducing Fortran input operations.

Each read combines an input source, explicit Fortran destination types and the
state of a file connection. The library preserves the resulting values,
destination state, record consumption and I/O conditions.

## Project status

The project is in Beta qualification for 1.0; the current development version
is `0.1.0.dev0`. A final 1.0 release has not been published by this work.
The [changelog](CHANGELOG.md), [release policy](docs/release-policy.md) and
[migration guide](docs/migration.md) describe delivered changes, compatibility
commitments and adjustments from earlier development checkouts.

The package provides sequential list-directed, explicitly formatted,
internal-file and unformatted binary reads. These share explicit destination
descriptors, dependent plans, detailed result states, positioning and recovery.
Integer, logical, character, real and complex destinations are supported within
the [documented kind and input boundary](docs/compatibility.md#input-kind-and-mode-matrix).
The format engine includes A/I/L/F/E/D/ES/EN/G editing, P scaling, X/T/TL/TR
positioning, colon and mode controls. Normal use needs only Python's standard
library; no compiler or third-party runtime packages are required.

## Supported environments

The tested runtime matrix is ordinary, 64-bit CPython 3.11-3.15 on Windows and
Linux x86-64, Intel macOS x86-64 and Apple Silicon macOS arm64: 20 combinations.
Other interpreters, architectures and free-threaded builds are unqualified.
The installation minimum is Python 3.11; future versions are not implicitly
tested by the open-ended minimum in package metadata.

Native compatibility is separately verified for the recorded GNU Fortran
15.1.0 Windows and Linux builds. The Windows profile is the default on every
Python host; Linux semantics require explicit profile selection. A macOS
runtime job does not establish native macOS Fortran compatibility. See the
[portability specification](docs/portability.md) for qualification details.

- [Public API and compatibility policy](docs/api.md)
- [Release and compatibility](docs/release-policy.md)
- [Development migration guide](docs/migration.md)
- [Changelog](CHANGELOG.md)
- [Complex and processor extension contracts](docs/extensions.md)
- [Design specification](docs/design.md)
- [Implementation plan and version 1.0 roadmap](PLANNING.md)
- [List-directed reader and examples](docs/reader.md)
- [Explicit formats and internal input](docs/formats.md)
- [Complex destinations and component metadata](docs/complex.md)
- [Sequential unformatted input](docs/binary.md)
- [Composing reads and recovering from errors](docs/integration.md)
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

## Installation and development

From a source checkout, `python -m pip install .` builds and installs the
package using Python build tools. A built wheel installs without a compiler or
third-party runtime dependencies. This documentation does not assume that a
final release is already available from PyPI.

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

## Reading values

```python
from fortranread import FortranReader, Integer, Real

with FortranReader.internal("2 1D0 2D0") as reader:
    assert reader.read(Integer(), Real(8), Real(8)) == (2, 1.0, 2.0)
```

`FortranReader(path)` opens a file; `from_stream()` attaches an existing stream.
`read_result()` returns detailed conditions and destination states, while
`execute()` reads a dependent `ReadPlan` in one statement. `read_array()` returns
a flat homogeneous tuple. See the [reader API](docs/reader.md) and run
`python examples/list_directed.py` for complete examples.

## Available contracts

```python
from fortranread import Integer, Real, Character, ProcessorProfile

profile = ProcessorProfile.load()
assert Integer().resolve(profile).kind == 4
assert Real(kind=8).resolve(profile).storage_bits == 64
assert Character(length=80).resolve(profile).length == 80
assert profile.supported_operations == frozenset({
    "list-directed", "explicit-formatted", "sequential-unformatted",
})
```

Only library descriptor instances declare destinations; Python type objects
such as `float` are rejected. Python scalar values remain the carriers for
initial values and results. Initial values must already fit their target
representation exactly. Binary NaNs use the exact `RealNaN` value carrier;
destination declarations still use `Real`.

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

`Format` parses reusable A/I/L/F/E/D/ES/EN/G formats, nested groups, slash
transitions, signed P scale factors, X/T/TL/TR positions, colon and mode controls. Explicit reads share the same result and recovery protocol
as list-directed input. Run `python examples/explicit_formats.py` or see the
[format API and parser decision](docs/formats.md). The additional
`python examples/format_families.py` example composes the new families and controls.

Unformatted reads require `form="unformatted"` on the connection and
`format=None` on each statement. They decode the profile's primitive storage
and logical records, including chained subrecords and partial-record reads.
Run `python examples/sequential_binary.py` or see the [binary API](docs/binary.md).

Run `python examples/integrated_reads.py` to alternate input styles on one
connection, parse an external character value with a separate internal READ,
and recover from an input error. The named GNU profile also supports legacy
A editing into real storage, preserving bytes rather than parsing a number.

Run `python examples/complex_reads.py` for complex destinations across all
three engines, exact component metadata and dependent plans.

Select the separate [GNU/Linux processor profile](docs/linux-profile.md) explicitly
when reproducing its measured rounding and subnormal behavior.
`python examples/processor_profiles.py` compares both profiles on any Python host.

Run `python examples/typed_api.py` for annotated reader/plan/result usage.
With the development extra installed, `python tools/check_typing.py` checks
strict consumer examples and rejects intentionally invalid calls. The
[API contract](docs/api.md) distinguishes supported extension services from
implementation details and records the 1.0 compatibility policy.

After building distributions, run `python tools/check_distribution.py` to
check their contents and execute every example and public Python documentation
snippet in a fresh environment with no compiler or development dependencies.
The check validates all runtime modules/resources, wheel RECORD hashes,
metadata and project/third-party license notices. To check a rebuilt wheel too,
place it and the same source archive in a separate directory and pass
`--compare-dir` with that directory. CI qualifies both wheels independently.

## Qualification and limits

[Runtime run 46414981590](https://github.com/k-sriram/fortranread/actions/runs/46414981590)
qualified the original and source-rebuilt wheels for commit `8cc8239` on all
20 runtime combinations and passed all four repeated workload jobs. The
[CI receipt](docs/verification/m14-ci-8cc8239.json) records required-step results
and artifact identities. Final versioned release artifacts must pass these
gates again; a passing development build does not announce a 1.0 release.

The [reliability evidence](docs/reliability.md) describes generated cases and
public input decks verified against both native profiles, reviewed cross-host
timing/memory measurements and exact compatibility boundaries. All 430 audited
source read locations have executable mappings and compiler-backed coverage.
Measured working sizes establish neither maximum capacity nor a throughput
guarantee. The [roadmap](PLANNING.md#version-10-roadmap) tracks remaining release
work, and the [compatibility baseline](docs/compatibility.md) is the authority
for delivered scope and exclusions.

## License

This project is licensed under the [MIT License](LICENSE).
Third-party LAPACK test inputs retain their [upstream license](tests/fixtures/corpus/lapack/LICENSE).
