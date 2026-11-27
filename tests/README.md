# Test plan

The package scaffold is checked through distribution builds and installed
imports. An executable reader test suite will accompany implementation.

## Test layers

- Unit tests cover destination descriptors, input scanning, conversion and
  result state.
- Sequence tests cover records, conditions, positioning and recovery.
- Compiler reference tests establish behavior for a named processor profile.
- Source-derived regression cases exercise representative combinations of
  types, formats and destination plans.

Tests compare initial and resulting destination state as well as assigned
values. They distinguish a retained initial value, an unspecified value left
unchanged and an undefined destination. Parser progress after failure is not
treated as a valid result without the relevant semantic guarantee.

Positioning tests include subsequent reads. Real-value comparisons preserve
the target precision and representation; character comparisons include padding
and truncation.

## Compiler independence

Python-only tests run without a Fortran compiler. The reference suite records
the compiler version, target, flags and runtime settings used for each
observation. An explicitly requested reference run reports an unavailable
compiler clearly; a skipped run cannot establish profile compatibility.

The initial reference is GNU Fortran 15.1.0. The reference runner, fixture
format and feature-coverage checks will be implemented with the reader.
