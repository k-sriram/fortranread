# Test suite

The current suite covers all three input engines, complex destinations, both
reviewed native profiles, generated/public corpus replays, the public API
baseline, and distribution integrity. Runtime CI qualifies both wheels across
the 20 selected CPython/host combinations. See the
[portability guide](../docs/portability.md), [release policy](../docs/release-policy.md)
and [development workflow](../CONTRIBUTING.md) for current gates and typing
commands. Milestone counts below are historical results for their named builds.

`tests/unit/test_release.py` checks source/version/tag identity in temporary Git
repositories and rejects stale, failed, missing or inconsistent matrix/workload
reports. Those evidence fixtures are synthetic unit inputs, not measurements
of the named hosts. `tools/check_release.py` validates real metadata with Twine
and writes a checksum/qualification record; [releasing](../docs/releasing.md)
documents its use.

M1 tests cover compiler-reference infrastructure, data schemas, frozen
observations and the operation catalogue. M2 tests cover the shared runtime
contracts. M3 adds source/position sequences and compiler comparisons.
M4 adds exact target conversion and classified processor deviations. M5 adds
whole list-directed statements, the public reader and following-read checks.
M6 adds explicit formats, nested reversion, internal-file edge cases and a
shared statement-completion path for both formatted engines. M7 adds sequential
unformatted records, primitive storage decoding and chained-record positioning.
M8 completes source-operation coverage, mixed-engine integration and the GNU
A-to-real storage extension.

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

Native capture inputs and generators must remain usable without the Python
reader installed. `test_native_capture_dependencies.py` prepares all nine native
components in a separate interpreter that rejects `fortranread` imports. Python
replay helpers may import the reader when called; preparing native evidence
must not depend on an editable installation in the development environment.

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

M4's conversion catalogue contains 1,287 cases. Of these, 1,278 exercise the
scalar converter; nine retain scanner/PAD observations for M5/M6. Model-based
boundary expectations are independent of the implementation, and measured
deviations have explicit classifications. The live capture compares all cases
with the named compiler and validates input transport using all 256 character
units.

The mathematical backend is also tested independently for all five explicit
rounding modes in both real representations. Those tests retain correct IEEE
rounding even when the text profile reproduces a processor deviation.
Reproduce candidate conversion evidence with
`python tools/probe_conversion.py --output-dir build/conversion-reference`.

## Whole list-directed statements

M5 adds 346 compiler cases, each recording a complete statement and a following
READ where the source state permits it. The catalogue covers numeric/logical
lexemes, character quoting and continuation, mixed and repeated destinations,
nulls, slash, empty/excess input lists, record boundaries, mode controls,
dependent/nested lists, internal restart and external recovery. All oracle
destinations have defined initial values; EOF/error paths expose no values.

`tests/sequence/test_list_evidence.py` replays the frozen sequences through
binary and explicitly decoded text streams. The three M4 `list-lexing`
observations are also executed there; the six `record-padding` observations
now execute through M6. Integration tests cover callback aborts, immutable result
metadata, unsupported/static-error preflight, ownership and positioning.

Reproduce a candidate with
`python tools/probe_list_directed.py --compiler gfortran --output-dir build/list-reference`.
The reference-marked live test verifies source/catalogue hashes, compiler
identity and all semantic observations against the reviewed artifact.

## Explicit formats and internal files

M6 adds 684 compiler cases, recording the first statement's normalized
condition, raw IOSTAT/IOMSG evidence, defined values and a following A6 read.
They cover supported editing families, nested reversion, initial/trailing
controls, empty lists, connection/format modes, short fields, scalar versus
array internal files, zero-length/empty files, dependent lists and recovery.
`tests/sequence/test_formatted_evidence.py` replays them through binary streams
with string formats and lossless text streams with reusable `Format` objects.

All 535 M4 formatted observations also execute through the public reader.
This integrates the six `record-padding` cases while retaining the original
evidence unchanged. Parser tests check syntax and unsupported features before
consumption; integration tests cover virtual cursor positions, lazy counts,
mode persistence, large compact repetitions, metadata and shared error state.

Reproduce a candidate with
`python tools/probe_formatted.py --compiler gfortran --output-dir build/formatted-reference`.
The live reference test compares the reviewed compiler build, source/catalogue
hashes and semantic observations. Compiler-free suite: 4,344 passed and eight
live checks skipped; full named-compiler suite: 4,352 passed at M6 completion.

## Sequential unformatted input

M7's `binary.f90` generates 15 files for each of three configurations: baseline,
`-fmax-subrecord-length=8` and `-fmax-subrecord-length=3`. The limits split payloads
without changing the four-byte marker width. The 79-case catalogue records 175
native statement/position sequences in `fixtures/reference/binary.json`, with
exact generated bytes, SHA-256 hashes, compiler identity, flags and observable
classifications. Malformed-file variants run under the baseline configuration.

`tests/sequence/test_binary_evidence.py` compares public execution with frozen
conditions and defined values, then replays valid prefixes on forward-only
streams yielding at most three bytes per read. Unit and sequence tests cover
all supported kinds, exact NaN storage, all character byte units, primitive
splits, mixed/dependent/nested lists, column-major transfer order, empty and
partial records, error invalidation, ownership, positioning and recovery.
Native skipped-trailer/unused-suffix behavior is preserved; forward-only
truncation and missing continuation headers have terminating failure paths.

Reproduce a candidate with
`python tools/probe_binary.py --compiler gfortran --output-dir build/binary-reference`.
The live test compares source/catalogue hashes, file bytes, provenance and
normalized observations. The original M1 default/chained bytes are reproduced
without changing earlier evidence. At M7 completion the compiler-independent
suite passes 4,723 tests with nine live checks skipped; the full named-compiler
suite passes 4,732 tests.

## Phase 1 integration and coverage closure

`tests/sequence/test_phase1_coverage.py` executes 448 native source witnesses:
all 430 original locations and zero/one-count variants for nine dependent lists.
Each retains the original input-list expressions, kinds, format and internal
length, with bounded arrays and explicit external integer state. First values
and the following read/internal restart are compared through public plans.
The completed catalogue has no pending operation mappings. Its capability
matrix links all inventory features and generic capabilities to real tests and
reviewed evidence; provenance tests check source IDs, declarations, program hashes,
fixture bytes and all regression links.

`tests/sequence/test_integration.py` checks alternating list/explicit statements,
character-to-internal numeric reads, text/binary error recovery and endfile
BACKSPACE against `programs/integration.f90`. It also checks shared Python-abort
recovery across the three engines and 100 A-to-real storage cases, including
widths, short/empty input and signaling NaN payloads. The implicit unit-53 probe
establishes GNU's UNFORMATTED `fort.53` connection and formatted-mismatch error.

Reproduce mapping/evidence candidates with
`python tools/probe_phase1.py --compiler gfortran --output-dir build/phase1-reference`.
The full live test compares all native source, integration and legacy cases.
Compiler-independent suite: 5,280 passed, ten live checks skipped. Full
named-compiler suite: 5,290 passed on CPython 3.11.0, Windows x86-64.

`python -m build` and `python tools/check_distribution.py` check wheel/source
contents and run all seven examples and 16 public Python snippets in a fresh
compiler-free environment with no runtime dependencies. Earlier reference
artifacts and the original source inventory remain unchanged.

## Common format families and controls

`tests/reference/extended_formats_cases.py` defines 2,095 native sequences for
L/D/ES/EN/G, signed P, T/TL/TR and colon. The owned
`tests/reference/programs/extended_formats.f90` prints defined destinations
only after successful input, exact real bits, raw conditions and a following
A6 read. Integer/logical kinds 1/2/4/8/16, real 4/8 and character 1 are explicit.
The catalogue varies decimal/blank/pad/round modes, scale and implied/explicit
exponents, short/empty records, nested reversion, dependent counts and column
movement. It includes GNU padding/backtab suffix reuse, LF/CRLF/CR boundaries,
following T1 reads, BACKSPACE and error recovery.

`tests/sequence/test_extended_format_evidence.py` checks catalogue/program
provenance and replays the reviewed `extended-formats.json` artifact 4,431
times across binary, decoded-text and forward-only streams. The latter two
use reusable `Format` instances. Unit and generic sequence tests additionally
check typed G dispatch, exact scaling, logical rules, context/parser preflight,
effective colon termination, scale lifetime, known buffered positions and
opaque-cookie positioning. All earlier native fixtures and programs are unchanged.

Capture a candidate with
`python tools/probe_extended_formats.py --compiler gfortran --output-dir build/extended-formats-reference`.
The live reference test checks every observation and the compiler/runtime,
program, catalogue and policy provenance. The capture tool does not replace
reviewed evidence automatically. Compiler-free suite: 9,780 passed, eleven
live checks skipped. Full named-compiler suite: 9,791 passed on CPython 3.11.0,
Windows x86-64. Distribution checks run all eight examples and 18 documented
Python blocks in an isolated install with no compiler or runtime dependencies.

## API and typed consumer contracts

`tests/unit/test_api_annotations.py` requires annotations for every library
function, including private and nested helpers. It also checks public calls,
properties and data fields, explicit reader controls and documentation of all
root exports. `tests/unit/test_policy_binding.py` verifies that changed build,
runtime, environment, flags, models/defaults or adapter evidence cannot inherit
baseline conversion/engine support. Equivalent renamed captures keep their
binding without loading a compiler or following provenance paths.

`python tools/check_typing.py` runs strict mypy checks on the library under
`src/fortranread`, the runnable `examples/typed_api.py`, `examples/complex_reads.py` and
`tests/typing/contracts.py`, then requires each of the 24 marked invalid calls
to fail with its expected diagnostic code. CI pins mypy 2.4.1. The
gate checks implementation bodies and uses source annotations for consumers.
Mypy is a development extra;
ordinary annotation and behavior tests need no static checker.

M9 validation on CPython 3.11.0 Windows x86-64: 9,791 compiler-independent
tests pass with eleven live checks skipped; 9,802 pass with the named compiler.
The static consumer checks pass with mypy 1.20.2. Clean-install distribution
checks run nine examples and 21 public Python blocks without a compiler or
development dependencies. Existing reference bytes remain unchanged.

## Complex models and three-engine sequences

`tests/reference/complex_cases.py` defines 1,698 native cases for both supported
component models. The owned `programs/complex.f90` separately measures default/
available complex kinds, component kinds and storage, uses TRANSFER to print
successful component bits without evaluating NaNs, and verifies internal-array
transport by writing its prepared records back for byte comparison. Following
reads/recovery are part of every applicable sequence. The capture includes
eighteen native binary files under default/eight-/three-byte payload limits.

`tests/sequence/test_complex_evidence.py` verifies catalogue/program/resource
provenance and replays 2,888 binary, decoded-text and forward-only executions.
Twelve native unchecked component-storage extensions are explicitly outside the
typed contract; five truncated chained-record cases have bounded native-timeout
observations and require bounded Python failure. An unentered dependent group
after slash keeps the public lazy plan's unknown extent; native backing-array
inspection is not used to fabricate scalar paths.

`tests/unit/test_complex.py` and `tests/sequence/test_complex.py` add 52 generic
checks for kind/layout resolution, exact initial values, independent NaNs and
zeros, metadata validation, whole-value states, atomic assignment, dependencies,
pending-imaginary colon, reversion, modes, positioning and recovery. The live
reference test reproduces models, files, cases and classifications. Capture
candidates and a derived runtime supplement with
`python tools/probe_complex.py --compiler gfortran --output-dir build/complex-reference`.

M11 gates on CPython 3.11.0 Windows x86-64: 12,732 compiler-independent tests,
twelve live checks skipped; 12,744 full named-compiler tests. Static checks cover
three consumer files and 24 invalid calls. Distribution gates run ten examples
and 24 public Python blocks in a clean install without a compiler, checker or
runtime dependencies. Earlier native evidence and the original profile/audit
remain unchanged.
