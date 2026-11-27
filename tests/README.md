# Test plan

The project currently has no reader implementation or executable test suite.
The packaging scaffold is verified by building distributions and importing the
installed wheel.

As implementation begins, organize tests by behavior:

- Unit tests for destination descriptors, scanning, conversion and read state.
- Sequence tests for record consumption, EOF and positioning.
- Compiler-oracle tests for GNU Fortran 15.1.0 and its recorded configuration.
- Coverage mappings from the 430 phase-one statement identifiers to test cases.

Test null and slash handling with both known initial values and unspecified
initial state. Keep standard-guaranteed destination state separate from values
observed in a particular runtime after failure.

Use the compiler only in the oracle suite. Python-only unit tests must remain
runnable without it. An explicitly requested oracle run must report an unavailable
compiler clearly; silently skipping it cannot satisfy a release gate.

The oracle runner, fixture schema and coverage checker are planned work.
