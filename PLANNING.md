# Phase 1 implementation plan

## Goal and starting point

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

## Scope and completion target

| Included in Phase 1 | Deferred |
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

## Delivery order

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

## Planned file ownership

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
```

The M1 runner implements the compiler option and enforces the profile match. Compiler-independent
tests also replay frozen observations where useful. Changes to fixtures require
review of both their provenance and the language/processor classification;
regenerating expected output is not itself proof that behavior is correct.

For each implementation change, run the relevant tests first. Run the wider
sequence or reference suite when a shared state, conversion or profile change
can affect several engines. Finish milestones with the full applicable gates.

## Progress checklist

- [x] M1: Reference baseline and requirement catalogue verified.
- [x] M2: Shared contracts implemented and verified.
- [x] M3: Records, sources and positioning verified.
- [x] M4: Target conversion verified.
- [x] M5: List-directed public API verified.
- [x] M6: Explicit formats and internal input verified.
- [x] M7: Sequential unformatted input verified.
- [x] M8: Integration, coverage and distribution gates passed.

Phase 1 is complete on the recorded configuration. Additional processor
profiles, kinds, edit families, access modes and scientific-program execution
remain separate work with their own compatibility evidence.
