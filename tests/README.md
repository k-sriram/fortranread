# Test suite

M1 tests cover compiler-reference infrastructure, data schemas, frozen
observations and the operation catalogue. Runtime reader tests will accompany
later milestones.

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

- `tests/unit/` validates development contracts and frozen data without a
  Fortran installation.
- `tests/reference/` contains the compiler runner, programs and opt-in live
  checks.
- `tests/sequence/` will contain reader record, positioning and recovery tests
  when those operations are implemented.

Generated compiler products stay in temporary directories or `build/`.
