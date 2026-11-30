# Release and compatibility

## Versioning

The current version is `0.1.0.dev0`, a development snapshot. No release
candidate has been selected. The Beta classifier describes the development
stage. The
[release procedure](releasing.md) records tagging, checksums and publication.

Stable releases use `MAJOR.MINOR.PATCH`:

- Patch releases fix bugs while preserving compatible usage.
- Minor releases add backward-compatible functionality.
- Breaking changes are made in major releases.

The [changelog](../CHANGELOG.md) records user-visible changes. The
[migration guide](migration.md) explains adjustments needed when updating.
Version strings follow [Python's version syntax](https://packaging.python.org/en/latest/specifications/version-specifiers/).

## Public interface

The [API contract](api.md) defines the supported interfaces and behavior.
`python tools/check_api.py` compares exports, signatures, defaults, annotations,
enum values, public fields and exception inheritance with the reviewed baseline.
Behavioral tests check values, result state, ownership, recovery and positioning.
Private implementation details and unsupported constructors are outside the
compatibility contract.

## Processor profiles and behavior corrections

Profile and policy identifiers preserve their documented meanings. An
implementation bug is corrected against the existing contract; different
processor behavior needs a separately reviewed policy and evidence. The
Windows profile remains the default on every Python host, and Linux semantics
require explicit selection. The [extension contract](extensions.md) describes
profile binding; the [compatibility baseline](compatibility.md) records the
supported operations and exclusions.

## Runtime support and qualification

The tested matrix is ordinary, 64-bit CPython 3.11-3.15 on Windows x86-64,
Linux x86-64, Intel macOS x86-64 and Apple Silicon macOS arm64: 20 combinations.
Other interpreters, architectures and free-threaded builds are unqualified.
`requires-python = ">=3.11"` is the installation minimum, not a claim that every
future Python version is tested. See [portability](portability.md) for evidence.

Native compatibility is separate: the reviewed GNU Fortran 15.1.0 builds target
`x86_64-w64-mingw32` and `x86_64-linux-gnu`. Running the Python reader on macOS
does not establish native macOS Fortran compatibility. Normal use requires
neither a compiler nor third-party runtime packages; source builds need Python
build tools. [Workload measurements](reliability.md#measured-workloads) establish
tested working sizes, not maximum capacities or throughput guarantees.

Final versioned release artifacts must pass the release gates. Qualification
of an earlier development build does not qualify a later build automatically.

## Licensing and notices

Project code uses the [MIT License](../LICENSE), declared as `license = "MIT"`
in package metadata. The source archive also includes LAPACK test inputs with
their separate [upstream notice](../tests/fixtures/corpus/lapack/LICENSE).
Those fixtures are not installed by the runtime wheel.
