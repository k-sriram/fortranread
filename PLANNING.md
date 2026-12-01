# Implementation plan

Phase 1 (M1-M8) is complete on the recorded configuration. The next work is
the [version 1.0 roadmap](#version-10-roadmap), delivered through M9-M14.
The Phase 1 sections below preserve its scope, acceptance criteria and evidence.
M9 public API review, M10 common formats/controls, M11 complex input, M12
portability and M13 reliability/workload qualification are complete. M14 remains
pending its release acceptance gates.

## Phase 1 goal and starting point

Implement the sequential-input scope defined in the
[design specification](docs/design.md): typed list-directed and explicitly
formatted reads, internal files, sequential unformatted records, dependent
input lists, positioning, and the resulting values and I/O state.

The repository has the measured processor baseline, reference-test harness,
compiler-resolved requirement catalogue, shared runtime contracts, formatted
record sources, target conversion and typed formatted/unformatted execution.
M1-M8 are complete. The integrated API, source-operation coverage and
distribution gates pass on the named compiler and tested Python environment.

The design defines behavior. This plan defines the work, its dependencies and
the evidence required to complete it. Milestone completion is recorded in the progress checklist below.
A milestone is checked off only after its acceptance criteria pass.

## Phase 1 scope and completion target

| Included in Phase 1 | Deferred from Phase 1 |
| --- | --- |
| Integer, real, logical and fixed-length character destinations using library descriptors. | Complex input and additional kinds without exact value support. |
| Sequential advancing list-directed input. | Namelist and nonadvancing input. |
| A, Aw, I, F, E and X formats; repetitions, nested groups, slash transitions and reversion. | Additional edit-descriptor families. |
| External paths, attached streams and internal character records. | Direct and Fortran stream access. |
| Initial values, nulls, slash termination and dependent destination lists. | Fortran source interpretation and a public writer. |
| Sequential binary records, including partial reads and required record positioning. | General storage-association or memory-layout emulation. |
| One verified processor profile and compiler-independent normal use. | Additional processor profiles and optional NumPy integration. |

The initial reference is GNU Fortran 15.1.0 for
`x86_64-w64-mingw32`. Profile claims must be tied to measurements on that
configuration. A different compiler can supply exploratory observations, but
cannot establish compatibility for the named profile.

The [source inventory](docs/phase1-source-audit.md) supplies implementation
priorities and a regression cross-check. Its 430 statement locations must be
reviewed for required capabilities, destination kinds and equivalent operation
descriptions. Several locations may share one semantic test. Generic feature
tests must also cover behavior beyond those examples.

Phase 1 is complete when all included capabilities pass their semantic and
reference checks, the inventory has no unexplained required-operation gaps,
and the installed package works without a Fortran compiler. Completing only
list-directed input is an intermediate milestone.

## Phase 1 delivery order

| Milestone | Deliverable | Depends on |
| --- | --- | --- |
| M1 | Reference harness, processor evidence and requirement catalogue. | Existing scaffold and design. |
| M2 | Destination, result, state and read-plan contracts. | M1. |
| M3 | Source adapters, records and sequential positioning. | M2. |
| M4 | Target numeric, logical and character conversion. | M2. |
| M5 | List-directed execution and public reader facade. | M3 and M4. |
| M6 | Explicit formats and complete internal-file execution. | M5. |
| M7 | Sequential unformatted execution. | M5. |
| M8 | Integration, coverage reconciliation and distribution verification. | M6 and M7. |

M3 and M4 share stable contracts but have no ordering dependency on each other.
M6 and M7 use the same completed read executor and result model. Keep shared
contract changes explicit rather than creating separate result or position
models inside each engine.

Each milestone should be delivered as a reviewable change or a short sequence
of coherent changes. Implementation, relevant tests and capability documentation
belong together. Update progress here; changes to behavior or public interfaces
also update the design.

## Phase 1 file ownership

Paths below identify the initial implementation locations. They do not require
empty modules to be created in advance. Split a module only when its actual
responsibilities justify it.

| Files or directory | Responsibility | Introduced in |
| --- | --- | --- |
| `tools/probe_processor.py` | Reproduce processor observations and profile data. | M1. |
| `tests/reference/` | Compiler runner, reference programs and comparisons. | M1. |
| `tests/fixtures/` | Frozen, provenance-bearing inputs and observations. | M1. |
| `tests/conftest.py` | Test options and explicit reference-run policy. | M1. |
| `docs/compatibility.md` | Verified profile, feature matrix and limitations. | M1, completed in M8. |
| `docs/coverage/phase1-operations.json` | Operation-to-feature and fixture mapping. | M1, completed in M8. |
| `src/fortranread/data/profiles/` | Validated profile data shipped with the package. | M1-M2. |
| `src/fortranread/profiles.py` | Profile loading, validation and capability resolution. | M2. |
| `src/fortranread/types.py` | Explicit destination declarations. | M2. |
| `src/fortranread/results.py` and `errors.py` | Sentinels, destination results, conditions and exceptions. | M2. |
| `src/fortranread/state.py` | Position snapshots and reader lifecycle. | M2-M3. |
| `src/fortranread/plans.py` | Input-list validation, expansion and dependencies. | M2, integrated in M5. |
| `src/fortranread/sources.py` | External and internal records, ownership and capabilities. | M3. |
| `src/fortranread/conversion.py` | Target range, rounding, logical and character conversion. | M4. |
| `src/fortranread/reader.py` and `list_directed.py` | Common execution path, facade and list-directed engine. | M5. |
| `src/fortranread/formats.py` and `formatted.py` | Format representation and execution. | M6. |
| `src/fortranread/unformatted.py` | Sequential binary framing and typed decoding. | M7. |
| `tests/unit/` and `tests/sequence/` | Compiler-independent feature and operation-sequence tests. | M2 onward. |
| `pyproject.toml` and `MANIFEST.in` | Test configuration, profile resources and any justified dependency changes. | As required by each milestone. |
| `src/fortranread/__init__.py` | Exports for implemented public contracts and operations. | M2 and M5. |

## M1 — Establish the reference baseline

**Outcome:** implementation decisions can be checked against a reproducible
processor configuration and a catalogue of required semantics.

**Read first:** design sections 3 and 11, and the implementation planning
inventory.

### Work

- [x] Define the reference-case schema: source bytes or internal records,
  destination declarations, initial state, connection controls, operation
  sequence, expected condition, valid observables and provenance.
- [x] Implement a reusable compiler runner and small reference programs.
  Capture compiler version, target, exact flags and relevant runtime settings.
  Use temporary working directories and check compilation and execution errors.
- [x] Add processor probes for available and default kinds, integer ranges,
  real radix/precision/exponent range, character units, record conventions and
  sequential binary framing.
- [x] Establish how paths, binary streams and decoded text streams preserve
  character units. Measure line endings and incomplete final records rather
  than relying on Python text defaults.
- [x] Group the inventory into capability families and resolve the destination
  kinds and character lengths needed by Phase 1. Record each location's mapping
  status; identify dependencies and connection-state questions.
- [x] Define the profile data schema and the distinction between measured
  processor capabilities and capabilities actually implemented by the library.
- [x] Add pytest's explicit reference-run option and compiler selection.
  Ordinary tests run without a compiler; an explicitly requested reference run
  fails clearly when the compiler is absent or does not match the required
  profile.

### Acceptance

The runner can reproduce a small successful read, an EOF condition and an input
error. Observations preserve character units and real representations, rather
than relying only on rounded output. Profile probes identify the minimum kinds
and modes required by later milestones.

Reference programs must not evaluate undefined read destinations merely to
print an expected result. Destination validity comes from the language rules.
An indeterminate file position is not recorded as a portable exact offset.
Processor-specific observations are classified separately.

The profile evidence, fixture schema and initial requirement mapping are
reviewable before production parsing begins.

### Completion evidence

- Captured 22 reference cases and models for every kind reported by the named
  compiler; runtime support remains explicitly unimplemented.
- Resolved all 430 read locations, including nine dependent input lists and
  ten connection assumptions retained for later regression work.
- Compiler-independent run with a deliberately missing compiler: 40 passed,
  four live-reference tests skipped as intended.
- Explicit GNU Fortran reference run: 44 passed.
- Source distribution and wheel built without warnings. The wheel imported and
  exposed its profile resource in a clean environment without a compiler or
  development dependencies.

The [compatibility baseline](docs/compatibility.md),
[reference data specification](docs/reference-cases.md) and
[operation catalogue](docs/coverage/README.md) contain the reviewed artifacts.

## M2 — Implement the shared contracts

**Outcome:** every input engine can use the same destination declarations,
read plans, result states and errors.

**Read first:** design sections 5, 6 and 10.

### Work

- [x] Implement `Integer`, `Real`, `DoublePrecision`, `Logical` and
  `Character`, including profile-based default and explicit-kind resolution.
- [x] Implement profile loading and validation without invoking the compiler.
  Package the measured data and advertise only supported kinds and operations.
- [x] Implement `UNCHANGED`, `UNDEFINED`, definition and assignment state,
  `ReadResult`, normalized conditions, position snapshots and diagnostics.
- [x] Implement the documented read-error hierarchy and the distinct API,
  unsupported-feature, reader-state and read-plan errors.
- [x] Implement `ReadPlan`, `Field` and `Repeat`: static validation,
  deterministic expansion, initial state, named earlier values and nested
  groups. Runtime count functions receive defined values only.
- [x] Define result shapes and scalar destination paths for nested groups,
  including groups whose extent is unknown when I/O terminates.
- [x] Export the supported contracts from `fortranread.__init__` as they become
  usable; preserve a clear distinction between available contracts and
  unimplemented reader operations.

### Acceptance

Tests distinguish newly assigned values, retained known values, unspecified
initial state and undefined state. They cover invalid descriptors and kinds,
initial-value validation, repeated groups, zero iterations and failed
dependencies.

Python type objects are rejected as destination declarations. No branch inserts
implicit initial values. Error and EOF state are representable without pretending
that the read was atomic.

M3-M7 can use these contracts without defining competing sentinels, exceptions
or position structures.

### Completion evidence

- Immutable declarations resolve profile defaults and explicit kinds without
  interpreting kind numbers as byte counts. Initial values are validated as
  existing target values without rounding, padding or implicit defaults.
- Runtime profiles load and validate using the standard library. Measured
  availability and exact declaration contracts are separate from input-engine
  support; advertised read operations remain empty.
- The lazy transfer cursor handles fixed, zero-trip, dependent and nested
  groups, earlier-value scope, retained counts and initial capacities. Failure
  progress is diagnostic, and termination never invokes an unentered callback.
- Result trees retain paths and known shapes. EOF/errors invalidate earlier
  transfers, unknown extents use aggregate markers and input errors expose no
  resumable result position.
- Compiler-independent suite with a deliberately missing compiler: 172 passed,
  four live-reference tests skipped as intended. Full named-compiler run:
  176 passed, with M1 evidence unchanged.
- Wheel and source distribution built without warnings. A clean wheel
  installation ran the documented contract examples with an empty PATH and
  without development dependencies.

The [shared-contract documentation](docs/shared-contracts.md) and
[runnable example](examples/shared_contracts.py) describe the delivered API.

## M3 — Implement sources, records and positioning

**Outcome:** the input engines can obtain records and perform supported
positioning without owning stream-specific behavior.

**Read first:** design sections 4, 9 and 10.

### Work

- [x] Implement path-backed sources, attached stream adapters and internal
  character records with explicit ownership and close behavior.
- [x] Preserve the profile's record delimiters, character units and source
  offsets. Keep logical positions distinct from physical byte offsets or
  opaque text-stream position cookies.
- [x] Implement external sequential record traversal, blank records, final
  records without a newline and nonseekable forward input.
- [x] Implement internal-file validation and restart at the beginning of each
  statement. Distinguish an internal file from an external stream in memory.
- [x] Implement formatted-source REWIND and BACKSPACE, including endfile
  transitions and supported recovery. Check capabilities before repositioning.
- [x] Implement ready, executing, recovery-required and closed lifecycle
  transitions, with an explicit boundary between ordinary internal-file
  restart and recovery from an aborted Python read plan.
- [x] Specify how buffered readers handle underlying stream modification:
  require a new or explicitly resynchronized connection.

### Acceptance

Sequence tests cover successive records, internal restarts, seekable and
nonseekable sources, context-manager ownership, use after close, ordinary
backspacing and backspacing around endfile.

Tests verify that seeking does not perform arithmetic on opaque text cookies.
An unavailable positioning operation does not consume input. Ordinary internal
EOF or input conditions do not incorrectly require an external REWIND before a
new internal statement can establish its mandated starting position.

The record layer contains no list-directed token interpretation.

### Completion evidence

- Path, binary-stream, explicitly mapped text-stream and internal sources
  preserve byte units, line delimiters, blank/unterminated records and fixed
  internal record lengths. Owned and borrowed lifetimes are tested.
- The record cursor uses the M2 state and diagnostic contracts, with logical
  positions separate from byte offsets and exact text cookies. Positioning
  uses constant checkpoint history and supports forward-only input without
  seeking or unbounded buffering.
- REWIND, BACKSPACE, endfile transitions, explicit resynchronization and
  recovery sequences pass. Ordinary internal conditions restart on the next
  statement; Python plan aborts require explicit recovery without rollback.
- Seven compiler traces cover LF, CRLF, lone CR and final terminators. The GNU
  lone-CR BACKSPACE extension is captured and reproduced. Prohibited input
  after endfile is classified separately from portable valid reads.
- Compiler-independent suite: 228 passed, five live-reference tests skipped.
  Full GNU Fortran reference suite: 233 passed. Original M1 evidence is
  unchanged.
- Wheel and source distribution build without warnings; clean-install source
  and contract examples run with no compiler or development dependencies.

The [record-source API](docs/sources.md), [runnable example](examples/record_sources.py)
and [source evidence](tests/fixtures/reference/source-sequences.json) describe
the delivered behavior. Typed read operations remain for subsequent milestones.

## M4 — Implement target conversion

**Outcome:** text and binary engines have a tested way to produce values for
each advertised destination kind.

**Read first:** design sections 5 and 8.

### Work

- [x] Implement integer input conversion with destination-range enforcement.
- [x] Implement exact significand/exponent handling and direct rounding to the
  supported real formats. Keep accepted lexical forms and format-specific
  interpretation explicit in the conversion context.
- [x] Implement active rounding modes and classify overflow, underflow,
  signed zero and special real values under the profile's declared behavior.
- [x] Implement logical conversion from accepted input forms.
- [x] Implement character conversion policies for list-directed and A editing,
  preserving the distinction between field width and destination length.
- [x] Add exact-boundary fixtures and comparisons against the reference
  processor for every advertised kind.

### Acceptance

Integer minimum/maximum and out-of-range cases behave correctly. Real checks
include exact values, adjacent representable values, rounding boundaries,
subnormal boundaries and signed zero for each supported format. Include a
case that would expose conversion through an incorrectly rounded intermediate
real type.

Logical tests cannot pass through Python truth testing. Character conversion
tests check padding and both truncation directions independently of field
traversal; consumed field widths are checked with the executor in M6. An
unsupported kind remains explicitly unsupported.

No conversion implementation depends on record traversal or advances a source.

### Completion evidence

- Text conversion covers integer/logical kinds 1/2/4/8/16, real kinds 4/8
  and character kind 1, using explicit descriptors and normalized scalar
  conversion outcomes. Unsupported kinds and unverified policies are rejected.
- Exact integer significand/exponent arithmetic rounds directly to binary32
  or binary64. The mathematical backend implements all five explicit modes,
  exponent carries, normal/subnormal boundaries, signed zero and overflow,
  with no Python float intermediate.
- The named build's input rounding, infinity/NaN forms, exponent limits and
  enumerated subnormal midpoint deviations are measured separately from the
  mathematical backend. Processor exceptions are explicit policy and metadata.
- Character conversion retains the leftmost list-directed units or the
  rightmost units of a wide A field, with destination padding. Engines supply decoded content
  and complete fields; scanning and record PAD decisions stay with M5/M6.
- The compiler catalogue has 1,287 classified cases: 1,278 scalar comparisons
  and nine observations reserved for scanner/record integration. It includes
  an input exposing binary32 double rounding through binary64, every
  subnormal power-of-two carry, equivalent spellings and nearby non-ties.
- Compiler-independent suite: 1,571 passed, six live-reference tests skipped.
  Full named-compiler suite: 1,577 passed. Original M1/M3 evidence is unchanged.
- Wheel and source distribution build without warnings, and clean-install
  examples run with no compiler or development dependencies.

The [conversion API](docs/conversion.md),
[runnable example](examples/target_conversion.py) and
[reference evidence](tests/fixtures/reference/conversion.json) describe the
implemented contracts, measured deviations and support boundary.

## M5 — Implement list-directed reads and the reader facade

**Outcome:** the public API executes complete advancing list-directed
statements through one shared execution path.

**Read first:** design sections 6, 7.1, 9 and 10.

### Work

- [x] Implement destination-aware scanning and list-directed state for
  separators, repeat counts, nulls, delimiters and slash termination.
- [x] Support the applicable integer, real, logical and character forms,
  including E/D exponents, quoted and permitted unquoted characters, doubled
  delimiters and character continuation across records.
- [x] Implement `FortranReader`, `from_stream()`, `internal()`, `read()`,
  `read_result()`, `read_array()` and `execute()` using the same executor.
- [x] Integrate initial values, lazy dependent counts, nested destination
  groups and Fortran transfer ordering. Preserve one statement boundary.
- [x] Implement statement completion, unused-record suffix handling, empty
  input lists, EOF, errors and recovery-required state.
- [x] Apply connection modes and statement overrides without leaking
  operation-local settings into later statements.
- [x] Add bounded diagnostics and demonstrate that static API or unsupported
  feature errors occur before source consumption.

### Acceptance

Sequence tests include reads spanning records, blank records, empty lists,
excess values and repeats, and the next read after completion. Data after the
completed input list are not gratuitously parsed and rejected.

Null and slash tests use known, unspecified and undefined initial states.
A separator at a record boundary must not accidentally introduce an extra
null. Repeated character input is converted for each destination's length.

Dependent-count cases include retained initial counts, zero-trip groups,
nested groups, unknown extents after I/O termination and dependency failures
after transfer begins. A count and its values are never implemented as two
advancing reads.

The convenience and detailed interfaces agree on values, state, conditions
and subsequent position. Unsupported formatted or binary operations remain
explicit until their engines are available.

Integrate the M4 catalogue's `list-lexing` observations when establishing
quoted-character byte behavior.

### Completion evidence

- `FortranReader` executes paths, attached binary/lossless text streams and
  internal records. `read()`, `read_result()`, `read_array()` and `execute()`
  use one list-directed engine and the existing source/plan/result contracts.
- Destination-aware scanning implements numeric/logical lexemes, quoted and
  unquoted characters, doubled quotes, record continuation, repeats, nulls,
  slash and decimal modes. Excess input is discarded at statement completion.
- Lazy nested groups preserve one statement and retained counts. Unentered
  dependencies remain unexpanded after termination; Python dependency errors
  retain diagnostic progress and require explicit recovery without rollback.
- Profile policy records measured repeat/type/kind restrictions, the count
  limit, internal 0xff scanning and final unterminated-slash lookahead.
  Runtime capabilities advertise list-directed reads; explicit formats and
  binary operations reject before consumption. Historical profile JSON stays
  frozen. Every static declaration is checked, including zero-trip groups.
- Successful real destinations preserve exact bits, classification and
  conversion flags through `DestinationResult.real`. EOF/error invalidation
  removes this metadata together with destination values. Zero-valued exponent
  spellings such as `1D0` now pass through the shared converter correctly.
- The 346-case compiler catalogue checks first and following statements across
  external/scalar/array sources. Both binary and decoded text adapters replay
  it. M4's three deferred list-lexing observations now run through the scanner.
- Compiler-independent suite: 2,324 passed, seven live checks skipped.
  Named-compiler suite: 2,331 passed. Original M1/M3/M4 evidence is unchanged.
- Wheel and source distribution build without warnings. Clean-install
  examples and documented Python blocks run with an empty PATH and no compiler,
  pytest or jsonschema available.

The [reader API](docs/reader.md), [runnable example](examples/list_directed.py)
and [reference artifact](tests/fixtures/reference/list-directed.json) describe
the delivered behavior and processor-specific observations.

## M6 — Implement explicit formats and internal reads

**Outcome:** formatted execution uses the same destinations, conversion,
records and result handling as list-directed execution.

**Read first:** design sections 4.3, 6 and 7.2.

### Work

- [x] Evaluate an existing format parser against the required descriptors,
  nested groups and reversion. Select either a suitable component behind an
  adapter or a small owned parser; record the dependency and packaging impact.
- [x] Implement a reusable format representation for A/Aw, I, F, E, X, repeat
  counts, nested groups and slash transitions.
- [x] Execute field widths, positioning, implied decimal interpretation,
  applicable blank/decimal/padding controls, record transitions and reversion.
- [x] Execute effective trailing control descriptors and empty-list formats
  before completing the statement.
- [x] Complete internal scalar and equal-length record-array execution,
  including repeated statements, exhaustion and failures.
- [x] Validate format syntax and reject unsupported edit descriptors before
  consuming source data.

### Acceptance

Tests exercise both fixed and destination-derived widths, numeric fields with
and without decimal symbols or exponents, short records under the supported
padding modes, and initial and trailing slash controls.

Array reads require reversion through nested groups, rather than only repeated
flat formats. Character tests distinguish `(A)`, `(A3)` and a field wider than
the destination, checking both result and source position.

One dependent plan runs under both list-directed and explicit formatting.
Internal-read tests establish per-statement restart and the same result/error
semantics as the public contract.

The implementation supports descriptor families, not a hard-coded collection
of observed format strings.

Integrate the M4 catalogue's `record-padding` observations when establishing
internal and external PAD behavior.

### Completion evidence

- Evaluated the published fortranformat 2.0.3 parser's descriptor handling,
  repeated parentheses and separate reversion edit list. Its eager group
  expansion would require a representation adapter. Selected an owned compact
  parser; no dependency or vendored third-party code was added. The
  [parser decision](docs/formats.md#parser-decision-and-dependencies) records
  the source distribution hash and tradeoff.
- Immutable `Format` objects and strings execute A/Aw, I/Iw.m, F/E including
  optional exponent width, X, finite nested repeats, slash transitions,
  BN/BZ, DC/DP and ROUND controls. Reversion retains the last applicable
  group's count and trailing items. Effective controls run after the final
  destination and for empty input lists.
- Both formatted engines now share statement preflight, condition handling,
  result publication and Python-abort recovery in `_execution.py`. Plans,
  converters and result types remain shared; one dependent plan is tested
  under both styles, including nested and zero-trip cases.
- Source state preserves scalar versus array internal form and fixed length.
  Logical positioning supports virtual columns without inventing physical
  offsets or records. Internal controls, zero-length fields, empty arrays,
  ordinary restart, exhaustion and explicit abort recovery match the profile.
- Processor policy records edit-specific short fields, external comma
  termination, PAD=NO raw -2 versus EOF, X positioning, and scalar/array
  internal exhaustion. Unsupported syntax/features fail before consumption;
  type/edit mismatches use the typed formatted I/O error contract.
- The 684-case compiler catalogue compares complete statements and a following
  A6 read through binary/string-format and decoded-text/reusable-format paths.
  All 535 M4 formatted observations now execute through the reader, including
  all six `record-padding` observations and 256-unit character transport.
- Compiler-independent suite: 4,344 passed, eight live checks skipped.
  Named-compiler suite: 4,352 passed. Original M1/M3/M4/M5 evidence is unchanged.
- Wheel and source distribution build without warnings; clean-install
  examples and documented Python blocks run without a compiler or development
  dependencies.

The [format API](docs/formats.md), [runnable example](examples/explicit_formats.py)
and [reference artifact](tests/fixtures/reference/formatted.json) describe the
delivered boundary. Sequential unformatted execution is covered by M7 below.

## M7 — Implement sequential unformatted input

**Outcome:** the binary engine reads the selected processor representation
through the existing public execution and result model.

**Read first:** design sections 6 and 7.3.

### Work

- [x] Implement record-marker decoding, byte order, logical records and
  chained subrecords from the verified profile.
- [x] Decode supported primitive destinations and ordered mixed or array
  input lists without inferring types from payload bytes.
- [x] Integrate complete-record reads, partial-record reads, empty input
  lists, endfile and record-length or malformed-framing conditions.
- [x] Implement binary REWIND and BACKSPACE over logical records.
- [x] Generate fixtures with the reference compiler, including small chained
  subrecords using a documented fixture-generation configuration.
- [x] Exercise the public `format=None` path and enforce connection/form
  rules without falling back to a text parser.

### Acceptance

A short read consumes its logical record; the next read starts on the next
record. Nested array traversal preserves the declared transfer order.
Oversized requests and malformed or truncated records produce the applicable
condition and destination state.

BACKSPACE around a chained record behaves as one logical-record operation.
Generated fixtures record their byte order, marker settings, kinds and
compiler configuration. Any advertised representation variants have their
own tests.

Binary input reuses the existing result and error model. No public writer or
application computation is needed to validate it.

### Completion evidence

- `UnformattedSource` decodes the verified little-endian, four-byte signed
  record markers and chained subrecords, including primitives split across
  subrecord boundaries. Completion discards the remaining logical record;
  REWIND and BACKSPACE preserve logical-record and endfile semantics.
- `BinaryConverter` implements integer/logical kinds 1/2/4/8/16, real 4/8 and
  character 1. Mixed, array and dependent plans use the shared executor and
  result contracts. Stored real bits undergo no rounding; immutable `RealNaN`
  carriers preserve NaN payloads, signs and signaling states exactly.
- `FortranReader` requires an unformatted connection and explicit `format=None`.
  Form mismatches, text policies and formatted controls fail before input
  consumption. Empty lists consume a record, oversized reads fail without
  crossing into the next record, and errors invalidate all effective values.
- Native forward framing behavior is measured: trailing markers are skipped,
  and seekable unused suffixes need not exist. Requested-data errors and partial
  markers preserve native conditions. Forward-only discard uses bounded reads
  and fails on missing bytes; missing continuation headers terminate. These
  damaged-input limits are explicit in the profile and documentation.
- The 79-case compiler catalogue captures 175 sequences and 15 generated files
  for each of baseline, eight-byte and three-byte subrecord payload limits.
  Exact bytes, hashes, flags and classifications are frozen. All valid prefixes
  are replayed on short-chunk forward-only streams. Original M1 default/chained
  bytes match exactly, and earlier evidence remains unchanged.
- Compiler-independent suite: 4,723 passed, nine live checks skipped.
  Named-compiler suite: 4,732 passed. Builds, clean-install examples and
  documented Python blocks work without a compiler or development dependencies.

The [binary API](docs/binary.md), [runnable example](examples/sequential_binary.py)
and [reference artifact](tests/fixtures/reference/binary.json) describe the
delivered boundary. M8 below completes integration and Phase 1 coverage closure.

## M8 — Integrate and close Phase 1

**Outcome:** the complete initial scope is usable, documented and supported
by reproducible compatibility evidence.

**Read first:** design sections 2, 11 and 12, plus all milestone acceptance
criteria.

### Work

- [x] Add integration sequences: interleaved list-directed and explicit reads
  on one formatted connection, a character read followed by a separate internal
  numeric read, and text and binary failures followed by their legal recovery.
- [x] Reconcile every included capability with its generic feature tests and
  reference cases. Reject or explicitly classify unsupported requests.
- [x] Complete the operation mapping for all inventory entries. Resolve
  destination declarations, kinds, formats, dependencies and connection
  assumptions; link equivalent operation descriptions to regression fixtures.
- [x] Distinguish valid supported operations from invalid or nonconforming
  source paths using evidence. Leave no required operation silently deferred.
- [x] Finish the compatibility matrix with supported kinds, modes, input
  forms, processor extensions, source capabilities and tested environments.
- [x] Update the README and runnable examples to describe implemented
  capabilities. Keep the design aligned with the actual public API.
- [x] Build and inspect the source distribution and wheel, including profile
  resources. Install in a clean environment and run public-API examples with
  no compiler available.
- [x] Run the full reference suite on the named compiler configuration and
  the compiler-independent suite on the Python environments claimed in the
  compatibility documentation.

### Acceptance

All Phase 1 features and milestone gates pass. Source-derived coverage has no
unexplained gaps, and generic tests cover behavior not present in the source
examples. No supported real kind is silently narrowed, no unsupported operation
is approximated and no input error exposes undefined values as successful
results.

Profile observations are reproducible and tied to the named runtime.
Compiler absence does not affect package import, installation or ordinary
input operations. Skipped reference tests do not count as a verified profile.

### Completion evidence

- Mixed-engine native sequences compare list/explicit reads on one connection,
  an external character value followed by a separate internal numeric read,
  text/binary failure recovery and BACKSPACE around EOF. Python dependency
  aborts use the same recovery contract across all three engines.
- All 430 operation locations have complete API plans, declaration/kind and
  format mappings, connection resolutions and regression links. Fresh compiler
  resolution of the original sources/includes matches the M1 requirements.
  The frozen original inventory and all M1-M7 reference artifacts are unchanged.
- The source catalogue has 448 native witnesses: one per location plus zero/one
  count cases for nine dependent lists. Original input-list expressions and
  target declarations are retained, with bounded arrays and explicit external
  integer state. First values and following reads/internal restarts match.
- Four required locations use GNU A editing into real storage. This explicit
  profile extension now reuses character field sizing and exact binary decoding,
  preserving NaN bits without numeric conversion. Another 100 native cases
  exercise both real kinds, widths, short/empty fields and NaN payloads.
- Ten binary connection questions are resolved: an unopened unit 53 is implicitly
  connected by GNU's unformatted READ to UNFORMATTED `fort.53`; a pre-existing
  formatted connection fails. Python supplies the binary source explicitly.
  No required operation is excluded or left pending; scientific computations
  and arbitrary application-path reachability are outside the reader contract.
- The capability matrix connects every inventory feature and the generic
  contracts to existing tests and reviewed evidence. Compatibility tables cover
  kinds, modes, source capabilities, extensions and explicit unsupported requests.
- On CPython 3.11.0, Windows x86-64: 5,280 compiler-independent tests pass with
  ten live checks skipped; all 5,290 named-compiler tests pass. No other Python
  or OS environment is claimed as verified.
- Wheel and source distributions build and pass resource/content checks. A clean
  isolated wheel installation runs seven examples and 16 public Python blocks
  with an empty PATH, no compiler and no development dependencies. The reusable
  `tools/check_distribution.py` reproduces this distribution gate.

The [integration guide](docs/integration.md), completed
[operation catalogue](docs/coverage/README.md), [capability matrix](docs/coverage/phase1-features.json)
and [compatibility document](docs/compatibility.md) record the final boundary.

## Validation workflow

The reference-run options and baseline checks are implemented. Use the
development environment for these commands:

```powershell
python -m pytest -q
python -m pytest tests/reference --run-reference --fortran-compiler gfortran
python -m build
python tools/check_distribution.py
```

The M1 runner implements the compiler option and enforces the profile match. Compiler-independent
tests also replay frozen observations where useful. Changes to fixtures require
review of both their provenance and the language/processor classification;
regenerating expected output is not itself proof that behavior is correct.

For each implementation change, run the relevant tests first. Run the wider
sequence or reference suite when a shared state, conversion or profile change
can affect several engines. Finish milestones with the full applicable gates.

## Phase 1 progress checklist

- [x] M1: Reference baseline and requirement catalogue verified.
- [x] M2: Shared contracts implemented and verified.
- [x] M3: Records, sources and positioning verified.
- [x] M4: Target conversion verified.
- [x] M5: List-directed public API verified.
- [x] M6: Explicit formats and internal input verified.
- [x] M7: Sequential unformatted input verified.
- [x] M8: Integration, coverage and distribution gates passed.

Phase 1 is complete on the recorded configuration. Version 1.0 extends this
baseline as specified below; its planned capabilities are not current support
claims.

## Version 1.0 roadmap

### Goal and release boundary

Deliver a stable, portable sequential-input library with broader everyday
format support, complex destinations, verified processor policies and a
documented public API. Version 1.0 is the point at which callers can rely on
the published compatibility contract and backward-compatibility policy.

The existing explicit destination descriptors, shared plans and results,
definition state, positioning and recovery model remain the foundation.
Python type objects do not become destination declarations. Normal installation
and use remain compiler-independent and require no third-party runtime packages.
Scientific-program computation and Fortran-source interpretation remain outside
the library's responsibility.

| Included in 1.0 | Subsequent 1.x candidates |
| --- | --- |
| Public API review, complete public typing and a compatibility policy. | Namelist input. |
| L, D, G, ES and EN editing, P scale factors, T/TL/TR positioning and colon editing. | Additional binary byte orders and record-marker widths. |
| Explicit complex descriptors using supported real component models. | Nonadvancing input and direct/Fortran stream access. |
| Runtime verification on Windows, Linux and macOS, plus a measured GNU/Linux profile. | Extended real/character kinds with exact value contracts. |
| Generated differential tests, representative real inputs and large-workload measurements. | Optional NumPy integration. |
| License, release metadata, changelog, consistent documentation and automated distribution gates. | Further compiler/runtime profiles. |

These additions extend the supported sequential-input contract. A feature is
advertised only after its semantics, exact value representation, source effects
and processor evidence pass together. Existing Phase 1 evidence remains frozen;
new measurements and regressions have their own provenance.

### Delivery order

| Milestone | Deliverable | Depends on |
| --- | --- | --- |
| M9 | Define the release API contract and extension decisions. | M8. |
| M10 | Complete the common format families and controls. | M8 API; final API review in M9. |
| M11 | Add complex destinations across the three input engines. | M9 and M10. |
| M12 | Verify runtime portability and add the GNU/Linux profile. | M9-M11. |
| M13 | Broaden reliability and practical-workload evidence. | M10-M12. |
| M14 | Finalize and qualify the 1.0 release. | M9-M13. |

M10 was implemented first, extending the delivered Phase 1 API. M9 now
reviews that surface and settles the complex/profile extension contracts.
Final stabilization occurs in M14. A milestone completes only against
delivered features and claimed environments. The next implementation
milestone is M12.

### M9 — Define the release API contract

**Outcome:** the public surface and rules for extending it are explicit before
the remaining features establish new user-facing contracts.

#### Work

- [x] Review constructors, methods, keyword controls, result shapes, exceptions,
  sentinels, source ownership and recovery behavior as one public API.
- [x] Review exports and distinguish supported user/extension interfaces from
  implementation details, including lower-level source and plan-execution APIs.
- [x] Define the complex descriptor, its kind/component interpretation, initial
  values, returned carriers and per-component representation metadata. Resolve
  exact NaN and signed-zero handling before implementing those interfaces.
- [x] Define how additional measured profiles select verified policies without
  assuming that a different compiler build inherits the Windows baseline.
- [x] Complete annotations for the supported public interfaces and add static
  checking of representative public-API examples, retaining meaningful format
  and semantic validation.
- [x] Document versioning, backward compatibility and any migration
  needed from the development API. Record these decisions in the design and
  API documentation, with implementation status kept separate.

#### Acceptance

Every supported public interface has a clear contract and typed usage example.
Ordinary callers can use the high-level reader without understanding its internal
transfer protocol. Existing supported operations retain their value, definition,
position and error semantics unless a reviewed development-API change explicitly
documents a migration.

Complex values and profile extensions have concrete designs that preserve exact
representations and fit the shared execution model. No unimplemented capability
is advertised. The compatibility policy is ready for the final 1.0
API review.

#### Completion evidence

- The [public API contract](docs/api.md) inventories all 65 exports and reviews
  constructors, explicit keyword controls, properties, result/data shapes,
  exceptions, ownership and recovery. Reader, source, conversion and plan
  services remain supported; private nodes, adapters and engine functions are
  excluded. Existing valid calls and native behavior are preserved.
- Public callable/data annotations cover destination carriers, nested values,
  dependencies, stream protocols, result metadata and context managers.
  Anonymous source identity is optional. Read convenience methods expose the
  four supported controls explicitly rather than accepting untyped kwargs.
- The [complex contract](docs/extensions.md) fixes the descriptor/component-kind
  relationship, immutable exact carrier, initial-value rules, atomic assignment,
  per-component metadata and integration with all three engines. Complex names
  remain unimplemented and unexported until M11.
- Recorded profile evidence selects an opaque reviewed `policy_id`; scalar
  text conversion and statement engines share that boundary. Changed runtime,
  environment, flags, models or adapter semantics cannot inherit the Windows
  policy through a copied compiler hash. The extension contract defines
  independently reviewed bindings/supplements for M11-M12 without altering
  frozen captures or granting capabilities from profile names.
- Versioning, 1.0 compatibility commitments and development-API
  migrations are explicit. Final API qualification remains in M14.
- CPython 3.11.0, Windows x86-64: 9,791 compiler-independent tests pass with
  eleven live checks skipped; 9,802 pass with the named GNU compiler. Mypy
  1.20.2 checks two strict consumer files and rejects all 16 negative examples.
  Public annotation audits and policy-binding tests pass under pytest.
  Wheel/source checks run nine examples and 21 public Python blocks in a
  compiler-free clean install with no development/runtime dependencies.
  M1-M10 native programs, fixtures, profile bytes and the original audit remain
  unchanged.

### M10 — Complete common formats and controls

**Outcome:** common explicit input layouts work through the existing reusable
format representation and shared reader execution.

#### Work

- [x] Add L editing for supported logical kinds and D, ES and EN editing for
  supported real models.
- [x] Add G input with destination-specific interpretation for the supported
  intrinsic families; extend its complex handling with M11.
- [x] Add signed P scale factors and their applicable input rules, including
  interaction with decimal symbols, explicit exponents and active modes.
- [x] Add T, TL and TR positioning, with logical record boundaries kept distinct
  from physical offsets and opaque text-stream cookies.
- [x] Add colon editing, including termination with empty or exhausted effective
  input lists, nested repeats, reversion and trailing controls.
- [x] Measure family-specific conversion, type compatibility, short-record and
  control behavior on the named processor. Record extensions or deviations as
  explicit profile policy rather than silently aliasing descriptor families.
- [x] Extend parser, generic execution and native sequence coverage; update the
  supported-format documentation and examples together.

#### Acceptance

Each new descriptor family and control has tests beyond individual observed
format strings. Native comparisons check values, destination validity, conditions
and the next read across external and internal sources. They cover relevant
widths, modes, scale/exponent combinations, forward/backward column movement,
record limits, nested repetition and reversion.

Unsupported syntax and static errors still fail before source consumption.
Existing source, conversion and result semantics are shared by all supported
editing families. Phase 1 regressions continue to pass unchanged.

#### Completion evidence

- L supports logical kinds 1/2/4/8/16; D/ES/EN support real kinds 4/8.
  G selects integer, real, logical or character conversion from the declared
  destination; M11 extends its component transfer to complex values.
- Signed P factors, T/TL/TR and colon compose with nested/reverted formats,
  shared plans, statement modes and source recovery. Scaling remains exact
  until target rounding and resets between statements. Column movement reuses
  buffered units without seeking or doing arithmetic on text cookies.
- The measured GNU policy covers family-specific padding, logical suffixes,
  comma termination, effective exponent limits and padded-backtab record reuse.
  The next read retains the native logical position, including on forward-only
  streams. Unterminated PAD=NO completion and all-destination invalidation have
  regression evidence.
- The [2,095-sequence native catalogue](tests/reference/extended_formats_cases.py)
  and [separate frozen artifact](tests/fixtures/reference/extended-formats.json)
  record defined values, exact real bits, first/following conditions and full
  capture provenance. Ordinary tests replay 4,431 transport sequences alongside
  independent parser, conversion and public-reader tests. M1-M8 reference bytes,
  programs, original profile and audit remain unchanged.
- CPython 3.11.0, Windows x86-64: 9,780 compiler-independent tests pass with
  eleven live checks skipped; 9,791 pass with the named GNU compiler. Wheel and
  source-archive checks run all eight examples and 18 public Python blocks in a
  clean install without a compiler or runtime dependencies.

The [format guide](docs/formats.md), [conversion contract](docs/conversion.md),
[source protocol](docs/sources.md), [compatibility matrix](docs/compatibility.md)
and [runnable family example](examples/format_families.py) describe the delivered
behavior. M9, M11, M12 and M13 completion are recorded separately; M14 remains pending.

### M11 — Add complex destinations

**Outcome:** callers declare complex values explicitly and read them through
list-directed, formatted and sequential unformatted input.

#### Work

- [x] Implement the M9 complex descriptor and exact value/metadata contract,
  initially for the supported binary32 and binary64 real component models.
  Resolve kinds and storage through measured profile data.
- [x] Add declaration, initial-state, plan/context and result support, including
  retained, unchanged and undefined complex destinations.
- [x] Implement list-directed complex input, including applicable delimiters,
  decimal modes, repetition, nulls, slash and record continuation.
- [x] Implement formatted component transfer through the appropriate real edits
  and G handling while preserving one effective complex destination's semantics.
- [x] Implement unformatted component storage decoding, including values split
  across subrecords, without narrowing either component.
- [x] Add compiler measurements and exact-bit fixtures, preserving earlier
  captures and advertising complex support only where verified.
- [x] Exercise mixed, repeated and dependent plans and update public typing,
  examples and compatibility documentation.

#### Acceptance

Both component models pass native comparisons under all three input engines.
Tests preserve finite precision, signed zeros, infinities and NaN representations
per component. Defined initial values already fit their target models exactly;
Python type objects remain invalid destination declarations.

Conditions partway through component transfer apply the shared definition and
position rules to the effective destinations. Detailed and convenience interfaces
agree, and record completion, subsequent reads, subrecords and recovery remain
correct for mixed real/complex lists.

#### Completion evidence

- `Complex` resolves measured component kind/layout and exact binary32/64
  carriers; `ComplexValue` preserves independent floats/`RealNaN` values.
  Defined initial components fit exactly, with no implicit Python complex,
  tuple or numeric coercion. Wider measured complex kinds remain unsupported.
- List pairs, decimal modes, repetitions, nulls/slash and record continuation
  share the scanner/source services. Explicit input holds one pending complex
  destination through two real/G edits, controls, reversion and colon. Binary
  input preserves components across chained subrecords. No half-value reaches
  public results or dependent counts.
- `ComplexInfo`, optional appended result metadata and diagnostic component
  tags preserve existing scalar fields and positional arguments. Failure
  invalidates the complete destination and earlier effective assignments;
  ordinary internal restart and Python-abort recovery retain shared semantics.
- A separately packaged [measurement supplement](src/fortranread/data/supplements/gnu-15.1.0-mingw32-v1-complex.json)
  is bound to the approved policy. Original profile data remain frozen while
  effective catalogue/model/kind queries expose verified complex measurements.
- The [1,698-case corpus](tests/fixtures/reference/complex.json) captures eighteen
  native binary files, byte-verified internal arrays, exact bits, raw conditions,
  following reads and full provenance. Ordinary tests replay 2,888 transport
  variants. Twelve unchecked GNU component-storage cases are explicit typed
  exclusions; five damaged chained-record native timeouts have bounded Python
  failure checks. Internal 0xff and lone-CR completion policies are documented.
- Fifty-two generic tests cover the declaration/value/metadata/state and engine
  contracts. On CPython 3.11.0 Windows x86-64, 12,732 compiler-independent tests
  pass with twelve live checks skipped; 12,744 pass with the named GNU compiler.
  Mypy 1.20.2 checks three consumer files and all 24 negative examples. Wheel/
  source gates run ten examples and 24 public Python blocks in a clean install
  without a compiler, development tools or runtime dependencies.

The [complex guide](docs/complex.md), [public API](docs/api.md) and
[runnable example](examples/complex_reads.py) describe delivered behavior.
M1-M10 programs, fixtures, original profile and source audit remain unchanged.
M12 portability/profile verification is recorded below.

### M12 — Verify portability and add GNU/Linux

**Outcome:** runtime support claims have automated environment coverage, and
GNU/Linux compatibility is backed by its own native evidence.

#### Work

- [x] Define a finite supported CPython-version and architecture matrix, retaining
  or explicitly revising the declared minimum version. Record exact tested
  environments rather than inferring verification from package metadata.
- [x] Add automated compiler-independent tests and clean-install distribution
  checks on Windows, Linux and macOS across the selected Python versions.
- [x] Make live reference selection profile-aware, preserve the existing GNU
  Windows baseline and add a pinned, reproducible GNU/Linux configuration.
- [x] Capture Linux kinds, connection modes, conversion policies, character and
  record behavior, binary representation and the new format/complex features.
- [x] Implement verified profile-policy selection and classify observed
  differences. Validate profile loading and normal reads without a compiler.
- [x] Update the compatibility matrix, profile documentation and reproduction
  instructions with supported combinations and measured limitations.

#### Completion and verification

M12 is complete for commit `6e4a74b`. All twenty installed-wheel runtime jobs
and the distribution/build job passed in
[run 46235554757](https://github.com/k-sriram/fortranread/actions/runs/46235554757).
The matrix covers ordinary 64-bit CPython 3.11-3.15 on Windows/Linux x86-64
and macOS Intel/Apple Silicon. Its tests exercise both reviewed processor
policies on each Python host, without a Fortran compiler.

[Native Linux run 46235554657](https://github.com/k-sriram/fortranread/actions/runs/46235554657)
passed both fresh capture and **Verify the reviewed native Linux profile**.
That gate checks the recorded compiler, libgfortran, frontend and linked
libraries, environment/flags, native sources and all nine observation
components against the reviewed Linux baseline. The preserved initial capture
matches GitHub's ZIP digest; all 1,265 Windows/Linux difference entries are
classified, with no unexplained changes.

The original Windows profile and evidence remain unchanged. Its twelve local
native reference checks passed during implementation validation. Local
installed-wheel checks passed 22,709 tests, eleven examples and 25 public
Python blocks; three strict consumer files and 24 rejected invalid calls passed
with mypy 1.20.2. Both workflow files passed actionlint, and rebuilding the source
archive reproduced every wheel member. The remote runtime matrix now confirms
the expanded implementation across all selected combinations.

The [completion record](docs/verification/m12-ci-6e4a74b.json) preserves run,
job, required-step and artifact identities. Exact Python patch versions and host
details remain in each runtime report artifact. The
[Linux profile guide](docs/linux-profile.md) records explicit profile selection,
dependency binding, observed rounding/subnormal differences and shared behavior.
Native macOS profiles and other compiler vendors remain outside M12's scope.
M13 is the next milestone.

#### Acceptance

All selected runtime CI jobs pass tests and clean-install examples, including
byte transport, internal records, positioning, ownership and recovery. The named
Windows and Linux processor profiles each pass their own live reference gates.

Running a frozen processor profile on another Python host is explicitly distinct
from matching that host's native Fortran runtime. macOS runtime coverage does
not advertise an unmeasured GNU/macOS profile. Compiler observations retain build
identity, flags, runtime settings and provenance; missing environments or skipped
native jobs do not count as verification.

### M13 — Broaden reliability and workload evidence

**Outcome:** release confidence includes generated semantic coverage and
practical input workloads beyond the bounded source witnesses.

#### Work

- [x] Generate valid and malformed input/operation sequences for supported
  families, kinds, formats, modes, dependencies and source forms; compare native
  results only where the observables are valid and meaningful.
- [x] Preserve reproducible seeds and reduce unexpected differences to small
  fixtures. Review whether each difference is a library bug, processor choice,
  extension or invalid/nonconforming operation before accepting an expectation.
- [x] Add representative real input files and composed read sequences with
  recorded provenance, expected operations, connection assumptions and rights
  to distribute any checked-in corpus data.
- [x] Cover combinations involving EOF/errors, definition-state invalidation,
  retained values, complex components, positioning and legal recovery.
- [x] Measure time and peak memory for representative large records, arrays,
  repeated/dependent plans and binary subrecords, including forward-only streams.
- [x] Document measured practical limits and address failures or bottlenecks
  that prevent the agreed release workloads; retain reproducible commands and
  environment details for those measurements.

#### Acceptance

Generated comparisons and the real-input corpus have no unexplained differences
within the advertised contract. Reproduction information is sufficient to rerun
and investigate failures. Native diagnostics never evaluate undefined values,
and invalid positions are not compared as portable exact coordinates.

Large-workload results state actual sizes, environment, elapsed time, peak memory
and any limits. Release claims follow measurements; no unmeasured throughput
target or broad performance guarantee is implied. Regression and corpus checks
remain usable without a compiler by replaying reviewed evidence.

#### Implementation and qualification evidence

M13 is complete at qualified implementation commit `0b8f9ee`. The first
increment delivers 512 seeded native Windows
recipes with compiler-free replay, bounded mismatch reduction and result-state
audits; three complete public LAPACK sample decks with pinned provenance and
redistribution notices; and six measured Windows workloads. Seventeen generated
differences were fixed. One exact GNU acceptance of an exhausted internal
logical field is recorded as a reviewed boundary of the typed contract.

See [reliability evidence](docs/reliability.md) for scope, commands, measurements
and the explicit review. Earlier native programs, profiles and fixture bundles
remain frozen. The additional Linux observations are now independently reviewed
and replayed, with one exact logical-field boundary recorded for each build.

The expanded implementation completes the local coverage and reduction work: 564
additional native recipes cover mixed kinds and dependent complex plans, while
count-aware reduction updates dependent extents and binary framing together.
The original 512 recipes and their native observations remain unchanged.

The workload harness now supports explicit sizes, three-size sweeps and repeat
samples, with medians, peak-memory summaries and retained partial failures.
The local Windows sweep records 54 samples; four installed-wheel CI workload
jobs collected the same sweep on the selected host architectures. All 216 CI
samples completed, with matching code/input hashes and checked summaries.

Commit `0a5046a` passed all 20 runtime combinations, all four workload jobs and
the distribution job. The [review receipt](docs/verification/m13-ci-0a5046a.json)
links the verified runs and raw reports. The subsequent implementation commit
`0b8f9ee` passed all 20 runtime combinations with both Windows and Linux M13
replays, all four workload jobs, the distribution job, and fresh native M12/M13
verification. The [completion record](docs/verification/m13-ci-0b8f9ee.json)
retains the required-step results and all 26 artifact identities. No required
M13 gate remains pending. Measured working sizes do not establish maxima or a
throughput promise; the exact logical-field boundary remains documented.

#### Ordered closeout steps

- [x] Expand generated mixed-kind binary and dependent-complex coverage.
- [x] Implement bounded reduction that preserves dependent counts and defects.
- [x] Measure repeated local size sweeps and prepare cross-host collection.
- [x] Review native Linux and cross-host workload artifacts from the new CI run.
- [x] Add reviewed Linux regression gates and pass the final runtime matrix.

### M14 — Finalize the 1.0 release

**Outcome:** the implemented scope, public compatibility promise and release
artifacts agree and pass reproducible release gates.

#### Work

- [x] Complete package metadata, including project/documentation links and the
  recorded support range. The MIT license, Production/Stable status, tested
  Python/platform classifiers, typed-package marker and URLs are covered by
  distribution checks.
- [x] Add a changelog, versioning policy and development-API migration
  notes. Finalize the M9 public surface after exercising the new features.
- [x] Review the design, API documentation, README, compatibility matrix and
  examples for consistency, clearly separating delivered capabilities from
  future work and processor-specific behavior.
- [x] Set up automated build/distribution checks, including installed profile
  resources, public typing, examples and documentation snippets in clean
  compiler-free environments.
- [ ] Run all supported runtime, native-profile, generated-regression and corpus
  gates. Resolve release-blocking differences and retain the test/matrix results.
- [x] Produce and inspect the 1.0 release candidate's wheel and source archive;
  document version/tagging and package-publication procedures.

#### Functional correctness qualification

The [functional correctness receipt](docs/verification/m14-functional-d1cec45.md)
qualifies implementation commit `d1cec45`: 26,423 tests passed without skips,
including all 16 live Windows checks, both profiles' generated/corpus replays,
retained fresh Windows observations and fresh Linux native verification. All
documented compatibility boundaries remain unchanged. This check is complete;
the remaining M14 release acceptance items above remain pending.

#### Typing and executable examples qualification

The [typing/examples receipt](docs/verification/m14-typing-examples-4f0b911.md)
records mypy 2.4.1 qualification of both the built wheel and the wheel rebuilt
from the source archive in clean installations: three strict consumers, all
24 exact invalid-call diagnostics, all 11 examples and all 28 documentation
blocks pass for each artifact. Import traces verify installed-package typing
without the checkout's `src` directory. The design examples are now included
in the persistent documentation gate. This check is complete; the remaining
M14 release acceptance items above remain pending.

#### Distribution integrity qualification

The [distribution receipt](docs/verification/m14-distribution-2bc5ba2.md)
records archive inspections and independent installed qualification of the
original wheel and the wheel rebuilt from the source archive. Required
modules/resources, typing markers, project/third-party notices, metadata and
wheel RECORD hashes are checked, with no compiler or third-party runtime
dependencies required. CI now downloads and qualifies both wheels in every
host/Python job and retains separate original/rebuilt reports. Local evidence
closes this implementation check. The updated full CI run subsequently passed
at `8cc8239`; final versioned release artifacts retain their own acceptance gate.

#### Runtime and workload qualification

The [CI receipt](docs/verification/m14-ci-8cc8239.json) records successful
original and source-rebuilt qualification steps in all 20 CPython/host jobs,
the distribution inspection/comparison gate, and all four repeated workload
jobs. Installed bytes and unexpected skips are checked by each runtime gate.
The workload jobs validate values and retain timing/memory reports; previously
reviewed measurements match the reader and harness hashes of that commit.
This receipt verifies public job/step and artifact metadata, not a new local
review of every raw report. Measured working sizes retain their documented
scope and limits.

#### Release documentation and metadata qualification

The [release documentation receipt](docs/verification/m14-release-docs-8cc8239.md)
records the metadata, source-archive, installed examples and documentation checks.
The existing MIT license and separate LAPACK notice are retained. The changelog,
release and compatibility guide and migration guide agree with the README,
design, API and compatibility boundary. That historical check used the
`0.1.0.dev0` development version with Beta metadata. The package is now prepared
as `1.0.0` with Production/Stable metadata.
Breaking changes are made in major releases. The [release procedure](docs/releasing.md)
describes tagging and publication steps. Final versioned artifact qualification
and publication remain pending.

#### Release traceability

The prepared release is `1.0.0`, sourced from `__version__`, with matching
tag name `v1.0.0`. Local archive inspection does not replace its fresh
tagged CI qualification. The [release procedure](docs/releasing.md) documents
committing/tagging, retaining the exact tested files and manual trusted publishing
to PyPI or TestPyPI.
`tools/check_release.py` verifies clean source/version/tag identity, archive
contents/checksums, strict Twine metadata checks, all 40 installed-wheel/JUnit
reports and all four workload reports. CI preserves this as `release-record`.
An untagged candidate is `prepared`; a matching tag and complete passing
runtime/workload evidence are required for `qualified`. Native verification
remains a separate gate. The actual release tag and its fresh CI run are still
required before this release is qualified or published.

#### Acceptance

M9-M13 pass, and every capability in the 1.0 scope has documented behavior and
appropriate generic and native evidence. Public signatures, result contracts,
value carriers and exceptions match the stable API promise. Remaining limits are
explicit and consistent across documentation and metadata.

Release artifacts build and install on the claimed matrix, contain the required
license and resources, and run public examples without a compiler or third-party
runtime packages. Release checks are repeatable for subsequent versions. A
pre-release version or checked-off Phase 1 baseline alone does not establish
1.0 readiness.

### Version 1.0 progress checklist

- [x] M9: Release API contract and extension decisions reviewed.
- [x] M10: Common formats and controls implemented and verified.
- [x] M11: Complex destinations verified across all input engines.
- [x] M12: Runtime matrix and GNU/Linux profile verified.
- [x] M13: Generated, real-input and large-workload evidence complete.
- [ ] M14: Stable API and 1.0 release gates passed.

Scope additions should be reviewed against this release boundary and assigned
their own evidence. Subsequent 1.x candidates do not become implicit prerequisites
for completing the agreed 1.0 plan.
