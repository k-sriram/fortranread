# Test suite

M1 tests cover compiler-reference infrastructure, data schemas, frozen
observations and the operation catalogue. M2 tests cover the shared runtime
contracts. M3 adds source/position sequences and compiler comparisons. Input
parsing tests accompany the later engines.

## Commands

Use the development environment installed with `.[dev]`:

```powershell
python -m pytest -q
python -m pytest -q --run-reference --fortran-compiler gfortran
```

The default suite does not inspect or invoke a compiler. It validates frozen
observations and metadata, exercises process failure handling with Python,
and checks that explicit compiler requests fail clearly when unavailable.
Reference-marked tests are skipped unless `--run-reference` is supplied.

An explicit reference run requires GNU Fortran 15.1.0 for
`x86_64-w64-mingw32`, the recorded compiler/runtime build and the baseline
GFORTRAN environment. A mismatch is a configuration error, not a silent skip.

## Evidence and validity

[Reference cases and schemas](../docs/reference-cases.md) define source bytes,
declarations, initial state, operations and classified expectations. Live tests
compare fresh observations and generated binary bytes with the checked-in
baseline. Separate live tests exercise compilation errors, execution errors
and initial values supplied by fixture metadata.

Values following an input error or EOF are not printed. Destination validity
is derived from the language rules, independently of the compiler's condition
or any values left in memory. Exact real bits and character hex preserve
precision, padding and byte units.

## Test layers

- `tests/unit/` validates profiles, descriptors, initial values, result and
  position state, dependent plan expansion, development tools and frozen data
  without a Fortran installation.
- `tests/reference/` contains the compiler runner, programs and opt-in live
  checks.
- `tests/sequence/` verifies external/internal records, source ownership,
  positioning, endfile, recovery, exact text cookies and the frozen M3 traces.

Generated compiler products stay in temporary directories or `build/`.

The plan tests feed already converted target values. They verify the shared
transfer protocol rather than simulating text parsing. Failure cases check
both the resulting undefined destinations and the diagnostic observations;
dependency termination tests ensure callbacks are never evaluated to invent
unknown group extents.

M3's source-reference program has seven record-representation variants. It
compares compiled traces with source traversal, including GNU's differing
forward and BACKSPACE treatment of lone CR. The A8 padding in that comparison
belongs to the probe's explicit format; it does not test a Python input
conversion engine. Reproduce candidate evidence with
`python tools/probe_sources.py --output-dir build/source-reference`.
