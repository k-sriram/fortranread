# fortranread

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Built with ChatGPT-6.1][built-with-image]](https://chatgpt.com/)
[![PyPI version][pypi-version-badge]][pypi-project]
[![Python versions][python-versions-badge]][compatibility-guide]
[![Tests][runtime-badge]][runtime-workflow]

Read Fortran-style input from Python. Supply destination types and an optional
format; fortranread handles conversion, record boundaries and the resulting
values and I/O conditions.

It supports separated text values, fixed-width fields and sequential Fortran
binary records, with integer, real, logical, character and complex destinations.

## Installation

Python 3.11 or later is required. The reader needs no Fortran compiler or
third-party runtime packages.

Install from [PyPI][pypi-project]:

```console
python -m pip install fortranread
```

To install a local [source checkout](https://github.com/k-sriram/fortranread),
run this command from the directory containing `pyproject.toml`:

```console
python -m pip install .
```

If you have a built wheel, pass its filename to `python -m pip install` instead.

## Your first read

For space- or comma-separated values, pass a series of destination descriptors
to `read()` as separate positional arguments, in input order. Each descriptor
declares the Fortran type of one value to read:

```python
from fortranread import FortranReader, Integer, Real

with FortranReader.internal("2 1D0 2D0") as reader:
    values = reader.read(Integer(), Real(), Real())

assert values == (2, 1.0, 2.0)
```

This executes one Fortran-style READ: one integer followed by two real values.
The `D` exponent is interpreted using Fortran input rules. `read()` returns the
values in a Python tuple, in the same order as the destinations.

`internal()` reads an in-memory string as a Fortran internal file. Each new
internal read starts again at the beginning. Use a file or stream for a sequence
of reads that advances through the input.

## Files and streams

For a file named `input.dat` containing:

```text file=input.dat
7 1.25
0008  2.5000
```

Suppose we want to use list-directed input for the first record and a Fortran
format for the second:

```python
from fortranread import FortranReader, Integer, Real

with FortranReader("input.dat") as reader:
    first = reader.read(Integer(), Real(), format="*")
    second = reader.read(Integer(), Real(), format="(I4,F8.4)")

assert first == (7, 1.25)
assert second == (8, 2.5)
```

`format="*"` reads separated values. In the second call, `I4` reads an integer
from the first four columns and `F8.4` reads a real from the next eight. Each
call consumes one record. The context manager closes the file when finished.

To attach an existing byte stream, use `FortranReader.from_stream(stream)`.
Closing the reader leaves a borrowed stream open. See the
[reader guide][reader-guide] for connection options and
[record sources][record-sources] for ownership, positioning and decoded-text
streams.

## Destination types

Common declarations and the values they produce on assignment are:

| Declaration | Returned value |
| --- | --- |
| `Integer()` | Python `int`. |
| `Real()` | Python `float` for ordinary values; exact binary NaNs use `RealNaN`. |
| `Logical()` | Python `bool`. |
| `Character(20)` | Fixed-length Python `str`. |
| `Complex()` | `ComplexValue` containing the real and imaginary components. |

### Kinds

A kind selects the representation of a Fortran type. For real numbers, it
controls precision and range. Each processor profile defines the supported
kinds and their identifiers.

`Real()` uses the profile's default real kind, matching a Fortran `REAL`
declaration with no explicit kind. `Complex()` likewise uses the default complex
kind. Use `Real(8)` when matching a declaration such as `REAL(KIND=8)`.

For the bundled GNU Fortran profiles, the default real kind is 4 (32-bit), while
kind 8 is 64-bit. These identifiers have their meaning within the selected
processor profile.

The [API reference][api-reference] describes declarations, initial values and
results; [complex input][complex-input] explains component values and metadata.

## Reusable formats

Create a `Format` once when you want to reuse the same layout:

```python
from fortranread import Format, FortranReader, Integer, Real

layout = Format("(I4,F8.4)")
with FortranReader.internal("0042  1.2500") as reader:
    values = reader.read(Integer(), Real(), format=layout)

assert values == (42, 1.25)
```

A format string and a `Format` object describe the same input operation.
Omitting `format`, or passing `format="*"`, selects separated-value
(list-directed) input. See the [format guide][format-guide] for supported
editing controls and record traversal.

## Arrays and dependent input

Read a known number of values of one type with `read_array()`:

```python
from fortranread import FortranReader, Integer

with FortranReader.internal("4*17") as reader:
    values = reader.read_array(Integer(), count=4)

assert values == (17, 17, 17, 17)
```

The input uses Fortran repetition syntax. The call executes one READ and
returns a flat tuple. For mixed or nested input lists, including counts read
earlier in the same statement, use `Field`, `Repeat` and `ReadPlan`; see
[dependent read plans][plans-and-transfer-order].

## Handling input errors

`read()` raises `EndOfFileError` at end of input and `InputError` for an input
error. Use `read_result()` when you want to inspect the I/O condition directly:

```python
from fortranread import FortranReader, Integer, IOCondition

with FortranReader.internal("not-an-integer") as reader:
    result = reader.read_result(Integer())

assert result.condition is IOCondition.ERROR
```

A detailed result includes destination state, diagnostics and the resulting
file position. Check its condition before using its values: an input failure
can make destinations undefined. See [composing reads and recovering from
errors][integration-guide] for complete workflows.

## Compatibility

The tested Python environments are ordinary, 64-bit CPython 3.11-3.15 on
Windows/Linux x86-64 and macOS Intel/Apple Silicon.

Input behavior follows a selected processor profile. The default reproduces
the reviewed GNU Fortran 15.1.0 Windows build on every Python host. To reproduce
the reviewed Linux build, select the [Linux profile][linux-profile]
explicitly. The [compatibility guide][compatibility-guide] lists supported
kinds, formats, character encoding and limitations.

## More documentation

- [Reader operations and connection options][reader-guide]
- [Explicit formats and internal files][format-guide]
- [Sequential unformatted binary input][binary-input]
- [Complex values][complex-input]
- [Read plans, initial values and result state][read-plans]
- [Combining reads and recovering from errors][integration-guide]
- [Public API reference][api-reference]

For updates, see the [changelog][changelog], [migration guide][migration-guide]
and [versioning rules][release-policy].

## Motivation

The project grew out of a need to read TLUSTY and SYNSPEC input files from
Python while preserving the behavior of Fortran `READ` statements.

## Feedback

Please use [GitHub Issues][issue-tracker] for bug reports and feature requests.

For a bug report, include a small example that reproduces the problem, the
expected and actual results, your Python version, operating system and selected
processor profile. For a feature request, describe what you want to read and how
it fits your workflow.

## Development

See [CONTRIBUTING.md][contributing] for development setup, tests, reference
measurements and documentation. The [design][design],
[implementation plan][implementation-plan] and [release procedure][release-procedure]
cover architecture, development progress and publication.

## License

fortranread is licensed under the [MIT License][license]. The LAPACK test inputs
in the source distribution retain their [upstream notice][lapack-license].

[built-with-image]:
  https://raw.githubusercontent.com/k-sriram/fortranread/main/built-with-gpt-6.1.svg
[pypi-project]:
  https://pypi.org/project/fortranread/
[pypi-version-badge]:
  https://img.shields.io/pypi/v/fortranread
[python-versions-badge]:
  https://img.shields.io/pypi/pyversions/fortranread
[runtime-badge]:
  https://img.shields.io/github/actions/workflow/status/k-sriram/fortranread/runtime.yml?branch=main&label=tests
[runtime-workflow]:
  https://github.com/k-sriram/fortranread/actions/workflows/runtime.yml
[issue-tracker]:
  https://github.com/k-sriram/fortranread/issues
[reader-guide]:
  https://github.com/k-sriram/fortranread/blob/main/docs/reader.md
[record-sources]:
  https://github.com/k-sriram/fortranread/blob/main/docs/sources.md
[api-reference]:
  https://github.com/k-sriram/fortranread/blob/main/docs/api.md
[binary-input]:
  https://github.com/k-sriram/fortranread/blob/main/docs/binary.md
[complex-input]:
  https://github.com/k-sriram/fortranread/blob/main/docs/complex.md
[format-guide]:
  https://github.com/k-sriram/fortranread/blob/main/docs/formats.md
[plans-and-transfer-order]:
  https://github.com/k-sriram/fortranread/blob/main/docs/shared-contracts.md#plans-and-transfer-order
[read-plans]:
  https://github.com/k-sriram/fortranread/blob/main/docs/shared-contracts.md
[integration-guide]:
  https://github.com/k-sriram/fortranread/blob/main/docs/integration.md
[linux-profile]:
  https://github.com/k-sriram/fortranread/blob/main/docs/linux-profile.md
[compatibility-guide]:
  https://github.com/k-sriram/fortranread/blob/main/docs/compatibility.md
[changelog]:
  https://github.com/k-sriram/fortranread/blob/main/CHANGELOG.md
[migration-guide]:
  https://github.com/k-sriram/fortranread/blob/main/docs/migration.md
[release-policy]:
  https://github.com/k-sriram/fortranread/blob/main/docs/release-policy.md
[contributing]:
  https://github.com/k-sriram/fortranread/blob/main/CONTRIBUTING.md
[design]:
  https://github.com/k-sriram/fortranread/blob/main/docs/design.md
[implementation-plan]:
  https://github.com/k-sriram/fortranread/blob/main/PLANNING.md
[release-procedure]:
  https://github.com/k-sriram/fortranread/blob/main/docs/releasing.md
[license]:
  https://github.com/k-sriram/fortranread/blob/main/LICENSE
[lapack-license]:
  https://github.com/k-sriram/fortranread/blob/main/tests/fixtures/corpus/lapack/LICENSE
