# fortranread

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Built with ChatGPT-6.1](built-with-gpt-6.1.svg)](https://chatgpt.com/)
![Python Version from PEP 621 TOML](https://img.shields.io/python/required-version-toml?tomlFilePath=https%3A%2F%2Fraw.githubusercontent.com%2Fk-sriram%2Ffortranread%2Frefs%2Fheads%2Fmain%2Fpyproject.toml)
[![Tests](https://img.shields.io/github/check-suites/k-sriram/fortranread/main?label=tests)](https://github.com/k-sriram/fortranread/actions)

Read Fortran-style input from Python. Supply destination types and an optional
format; fortranread handles conversion, record boundaries and the resulting
values and I/O conditions.

It supports separated text values, fixed-width fields and sequential Fortran
binary records, with integer, real, logical, character and complex destinations.

## Installation

Python 3.11 or later is required. The reader needs no Fortran compiler or
third-party runtime packages.

From the [project source](https://github.com/k-sriram/fortranread) directory
containing `pyproject.toml`, install with:

```console
python -m pip install .
```

If you have a built wheel, pass its filename to `python -m pip install` instead.

## Your first read

For space- or comma-separated values, declare the destinations in input order:

```python
from fortranread import FortranReader, Integer, Real

with FortranReader.internal("2 1D0 2D0") as reader:
    values = reader.read(Integer(), Real(8), Real(8))

assert values == (2, 1.0, 2.0)
```

This executes one Fortran-style READ: one integer followed by two real values.
The `D` exponent is interpreted using Fortran input rules. `read()` returns a
Python tuple; the descriptors specify the Fortran destination types.

`internal()` reads an in-memory string as a Fortran internal file. Each new
internal read starts again at the beginning. Use a file or stream for a sequence
of reads that advances through the input.

## Files and streams

For a file named `input.dat` containing:

```text file=input.dat
0007  1.2500
0008  2.5000
```

Read the fixed-width records with a Fortran format:

```python
from fortranread import FortranReader, Integer, Real

with FortranReader("input.dat") as reader:
    first = reader.read(Integer(), Real(8), format="(I4,F8.4)")
    second = reader.read(Integer(), Real(8), format="(I4,F8.4)")

assert first == (7, 1.25)
assert second == (8, 2.5)
```

`I4` reads an integer from the first four columns; `F8.4` reads a real from the
next eight. Each call consumes one record. The context manager closes the file
when finished.

To attach an existing byte stream, use `FortranReader.from_stream(stream)`.
Closing the reader leaves a borrowed stream open. See the
[reader guide](docs/reader.md) for connection options and
[record sources](docs/sources.md) for ownership, positioning and decoded-text
streams.

## Destination types

Common declarations and the values they produce on assignment are:

| Declaration | Returned value |
| --- | --- |
| `Integer()` | Python `int`. |
| `Real(8)` | Python `float` for ordinary values; exact binary NaNs use `RealNaN`. |
| `Logical()` | Python `bool`. |
| `Character(20)` | Fixed-length Python `str`. |
| `Complex(8)` | `ComplexValue` containing the real and imaginary components. |

Kinds such as `8` are interpreted by the selected processor profile. The
[API reference](docs/api.md) describes declarations, initial values and results;
[complex input](docs/complex.md) explains component values and metadata.

## Reusable formats

Create a `Format` once when you want to reuse the same layout:

```python
from fortranread import Format, FortranReader, Integer, Real

layout = Format("(I4,F8.4)")
with FortranReader.internal("0042  1.2500") as reader:
    values = reader.read(Integer(), Real(8), format=layout)

assert values == (42, 1.25)
```

A format string and a `Format` object describe the same input operation.
Omitting `format`, or passing `format="*"`, selects separated-value
(list-directed) input. See the [format guide](docs/formats.md) for supported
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
[dependent read plans](docs/shared-contracts.md#plans-and-transfer-order).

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
errors](docs/integration.md) for complete workflows.

## Compatibility

The tested Python environments are ordinary, 64-bit CPython 3.11-3.15 on
Windows/Linux x86-64 and macOS Intel/Apple Silicon.

Input behavior follows a selected processor profile. The default reproduces
the reviewed GNU Fortran 15.1.0 Windows build on every Python host. To reproduce
the reviewed Linux build, select the [Linux profile](docs/linux-profile.md)
explicitly. The [compatibility guide](docs/compatibility.md) lists supported
kinds, formats, character encoding and limitations.

## More documentation

- [Reader operations and connection options](docs/reader.md)
- [Explicit formats and internal files](docs/formats.md)
- [Sequential unformatted binary input](docs/binary.md)
- [Complex values](docs/complex.md)
- [Read plans, initial values and result state](docs/shared-contracts.md)
- [Combining reads and recovering from errors](docs/integration.md)
- [Public API reference](docs/api.md)

For updates, see the [changelog](CHANGELOG.md), [migration guide](docs/migration.md)
and [versioning rules](docs/release-policy.md).

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md) for development setup, tests, reference
measurements and documentation. The [design](docs/design.md),
[implementation plan](PLANNING.md) and [release procedure](docs/releasing.md)
cover architecture, development progress and publication.

## License

fortranread is licensed under the [MIT License](LICENSE). The LAPACK test inputs
in the source distribution retain their [upstream notice](tests/fixtures/corpus/lapack/LICENSE).
