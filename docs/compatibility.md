# Compatibility baseline

This document defines the current input, processor and runtime boundary for
fortranread's 1.0 preparation. The package remains a Beta-stage development
snapshot, `0.1.0.dev0`; the [release policy](release-policy.md) defines the
compatibility promise and the [migration guide](migration.md) covers earlier
development interfaces. A final 1.0 release is not declared here.

Both GNU Fortran 15.1.0 Windows and Linux profiles are delivered. Complex kinds
4/8 and the common format families are supported within the matrices below.
The original measurements and milestone validation records are retained as
historical evidence; their old test counts and initial single-host descriptions
do not limit the current runtime matrix.

## Reference configuration

| Property | Recorded configuration |
| --- | --- |
| Compiler | GNU Fortran 15.1.0 |
| Target | `x86_64-w64-mingw32` |
| Reference-program flags | `-ffree-form -std=f2023 -fno-automatic -fno-align-commons -fcheck=mem -O3 -Wall` |
| Runtime | Compiler and located libgfortran DLL paths and SHA-256 hashes are recorded in the evidence. |
| Environment | Relevant locale settings and GFORTRAN variables are recorded. The named baseline rejects GFORTRAN overrides. |
| Original capture Python/OS | CPython 3.11.0, 64-bit AMD64, Windows 10 build 19045. |
| Runtime dependencies | Python standard library only; no compiler is invoked by the installed reader. |

The [measured profile](../src/fortranread/data/profiles/gfortran-15.1.0-x86_64-w64-mingw32.json)
and [frozen observations](../tests/fixtures/reference/observations.json) identify
the actual binaries. Explicit pytest reference runs require the version, target
and recorded compiler/runtime build. Normal tests do not inspect a compiler.

## Type measurements

| Type | Available kinds | Default | Initial API needs |
| --- | --- | --- | --- |
| Integer | 1, 2, 4, 8, 16 | 4 | 4 |
| Real | 4, 8, 10, 16 | 4 | 4 and 8 |
| Double precision | The selected real type | 8 | 8 |
| Logical | 1, 2, 4, 8, 16 | 4 | 1 and 4 |
| Character | 1 and 4 | 1 | 1 |

The operation catalogue requires integer 4, real 8, logical 1/4 and character 1.
Default `Real()` additionally requires real 4. Required character lengths are
1, 4, 10, 15, 20, 40, 80 and 100.

Each available integer kind has a recorded storage size and exact decimal
minimum/maximum. Real models record radix, digits, exponent bounds, decimal
precision/range and huge/tiny output. Character kinds record their unit size.
Logical models record storage and true/false bytes.
TINY describes the normal model boundary. M4's separate numerical evidence
establishes the implemented conversion behavior at subnormal boundaries.

Real kind 10 occupies 128 storage bits on this build while providing 64
significand bits. Kind 16 also occupies 128 bits and provides 113 significand
bits. These measurements demonstrate why kind identifiers cannot be treated
as universal byte counts. Extended real and character kinds are measured,
not implemented.

M2 supports exact declaration/value contracts for integer and logical kinds
1/2/4/8/16, real kinds 4/8 and character kind 1. Integer and logical carriers
are Python integers and booleans; real carriers require an IEEE binary64 Python
float, with `RealNaN` preserving exact binary NaNs; character carriers are
strings preserving Latin-1 byte units. Initial
values must already fit the declared target exactly. M4 adds text conversion,
exact mathematical rounding and the measured processor's conversion policy.

`ProcessorProfile.available_kinds()` reports measurements and
`declaration_kinds()` reports these M2 contracts.
`supported_operations` advertises `"list-directed"`, `"explicit-formatted"` and
`"sequential-unformatted"` for the verified build and
measured model. The frozen JSON's `implementation`
section records M1's capture state and remains unchanged; runtime contract
capabilities are resolved by the package rather than rewritten into historical
evidence. Validation of custom profile data establishes structural/model
consistency, not verification of a new processor.

## Character units and record boundaries

The default character unit is eight bits. Internal A input preserved all 256
byte values, including CR and LF. External A input preserved all byte values
other than the record-separator bytes in the corresponding fixture.

The external-record probes found:

- LF, CRLF and lone CR each separate formatted records.
- A final record without a line terminator is still read.
- An embedded CR creates a new external record.
- The same CR/LF bytes inside a scalar internal record remain character data.
- UTF-8 bytes are counted as separate default-character units; decoding them
  into Unicode characters changes the input presented to the reader.

The implemented formatted adapters use these rules:

| Python source | Required interpretation |
| --- | --- |
| Path or binary stream | Preserve bytes and handle record delimiters before converting character units. |
| Decoded text stream | Require an explicit lossless one-byte mapping and no newline translation. |
| Internal character data | Preserve fixed record lengths in Fortran character units. |
| Seekable text stream | Treat position cookies as opaque; do not perform byte arithmetic on them. |

Latin-1 supplies a reversible Python view of the 0-255 character units. It is
not a claim about the human language or original text encoding of a file.
An arbitrary Unicode text stream cannot establish which original bytes or
newline transformations produced its characters. The adapter rejects an
unsupported or unspecified mapping.

## Default connection modes

The formatted-file INQUIRE probe returned:

| Mode | Observation |
| --- | --- |
| DECIMAL | POINT |
| BLANK | NULL |
| PAD | YES |
| ROUND | PROCESSOR_DEFINED |
| ENCODING | UNKNOWN |

PROCESSOR_DEFINED is retained as measured; M1 does not infer a complete rounding
policy from a few conversions. UNKNOWN is the runtime's INQUIRE result and does
not establish a Unicode decoding rule. M4's measured conversion policy
resolves input behavior separately from these original INQUIRE results.

## Sequential binary representation

The default fixture used four-byte signed record markers and little-endian
data. A record containing three integer-kind-4 values had a twelve-byte payload.
A partial read discarded its remaining payload; the next read obtained the next
record. BACKSPACE subsequently restored the preceding logical record.

The chained fixture was generated with
`-fmax-subrecord-length=8`. It split the twelve-byte payload into subrecords,
and BACKSPACE still operated on the complete logical record. The exact bytes,
fixture flag and values are retained in the observations and profile.
This is a processor representation, not a universal binary file format.

## Reference cases and validity

The baseline contains 22 cases covering mixed values and exact real bit output,
record consumption, nulls, slash termination, empty lists, EOF, input errors,
character fields, internal restart/record arrays, byte units, default modes
and sequential binary records.

Case expectations are bound to the selected profile. Per-observable
classification distinguishes language behavior from processor-specific
representation or error detection. Destination definition states cite the
language rule separately. Raw IOSTAT values are retained as observations and
are not used as universal condition numbers.

On EOF or an input error, the reference programs print the condition without
evaluating invalid destinations. They do not infer definition status from
whatever happens to remain in memory or report an indeterminate position as an
exact portable offset.

## Reproduction

From an environment installed with `.[dev]`:

```powershell
python tools/probe_processor.py --compiler gfortran --output-dir build/reference
python -m pytest -q
python -m pytest -q --run-reference --fortran-compiler gfortran
python tools/catalogue_operations.py
```

The probe command writes new observations and a candidate measured profile to
the chosen output directory. It does not silently replace checked-in evidence.
The source catalogue checks the original source/include hashes; use
`--source FILENAME=PATH` to supply equivalent files at another location.

Captured argv, flags, source hashes and runtime settings support reproduction.
Temporary working-directory names and timestamps change between runs; tests
compare semantic results and fixture bytes rather than those incidental paths.

## Current support boundary

| Capability | Current state |
| --- | --- |
| Compiler identity, probing and failure reporting | Implemented development tooling. |
| Case/profile/observation schemas | Implemented and tested. |
| Frozen reference observations | Captured on the named configuration. |
| Source requirement catalogue | All 430 read locations resolved for types and character lengths. |
| Executable source coverage | All 430 locations mapped; 448 native witnesses, including dependent zero/one-count cases. |
| Runtime profile loader and destination descriptors | Implemented and tested in M2; exact carriers only. |
| Plans, result states, errors and lifecycle contracts | Implemented and tested in M2; no source I/O. |
| Formatted records, adapters and positioning | Implemented and verified in M3. |
| Target conversion | Implemented and verified in M4; exact backend and explicit processor deviations. |
| Public reader and list-directed engine | Implemented and verified in M5. |
| Explicit formats and internal-file execution | Implemented and verified in M6. |
| Complex input | Kinds 4/8 across all three engines, exact paired metadata and measured component layout in M11. |
| Sequential unformatted engine | Implemented and verified in M7. |
| Mixed-engine and recovery sequences | Implemented and verified in M8. |
| Common format families and controls | L/D/ES/EN/G, P, T/TL/TR and colon implemented and verified in M10. |
| GNU A input into real storage | Real kinds 4/8; exact bits, widths, short/empty fields and NaNs verified in M8. |
| Phase 1 compatibility claim | All milestone gates pass on the named compiler and tested Python/OS configuration. |

The [capability matrix](coverage/phase1-features.json) links the implemented
contract to generic tests and reviewed evidence. Later milestone evidence
extends the initial probes; measured availability alone never advertises a kind
or operation. The tested runtime matrix is ordinary, 64-bit CPython 3.11-3.15
on Windows/Linux x86-64 and Intel/Apple Silicon macOS: 20 combinations.
Other interpreters, architectures and free-threaded builds are unqualified.
Package metadata permits Python 3.11 and later; it does not establish testing
of every future interpreter. Native compiler support remains limited to the
two named GNU builds, independently of the Python host.

### Input, kind and mode matrix

| Area | Implemented boundary |
| --- | --- |
| List-directed | Integer/logical kinds 1/2/4/8/16, real 4/8, complex 4/8, character 1; nulls, repetitions, delimiters and slash. |
| Explicit formats | A/Aw, I/Iw.m, L, F/E/D/ES/EN/G; signed P, X/T/TL/TR, colon, finite repeated/nested groups, slash and reversion. G dispatches by declared family; A includes the GNU real-storage extension. |
| Unformatted | Integer/logical kinds 1/2/4/8/16, real 4/8, complex 4/8 and character 1; little-endian data, four-byte signed markers and chained subrecords. |
| Destinations and plans | Scalars, mixed types, flat arrays and ordered nested/dependent repetitions; caller defines transfer order and supplies external bounds. |
| Decimal/blank | POINT or COMMA; NULL or ZERO; statement controls and DC/DP/BN/BZ format controls as applicable. |
| Padding | YES or NO with the measured external/internal, editing-family and short-record policies. |
| Rounding | All six input ROUND choices accepted; the named GNU build uses its measured nearest-even input policy and documented subnormal deviations. The separate mathematical service implements directed rounding. |
| Encoding | UNKNOWN/DEFAULT with Latin-1 character units; decoded text requires an explicit lossless policy and untranslated newlines. |
| Conditions | OK, EOF and ERROR with destination invalidation and recovery; advancing PAD=NO raw EOR normalizes to ERROR. The result model represents EOR for future nonadvancing support. |
| Extensions and limits | Bare X, lone-CR positioning, the measured real conversion deviations and A-to-real storage transfer are explicit processor policies. Binary logical bytes must be canonical; damaged-stream skip limits are documented separately. |
| Explicitly unsupported | Namelist input, complex kinds 10/16, B/O/Z, EX, sign/string editing, unlimited format groups and additional edit families, nonadvancing/direct/stream access, extended real 10/16, character 4, UTF-8 decoding, other binary byte orders/marker widths and general storage association. |

### Source capabilities

| Source | Forms | Positioning and lifetime |
| --- | --- | --- |
| Path | Formatted or unformatted | Owned; REWIND, BACKSPACE and resynchronization. |
| Seekable byte stream | Formatted or unformatted | Borrowed unless owned; attachment checkpoint is the connected origin; physical byte offsets. |
| Forward-only byte stream | Formatted or unformatted | Reads and bounded discard; no REWIND, BACKSPACE or resynchronization; no invented absolute offsets. |
| Explicitly mapped decoded text | Formatted | Seekable text uses opaque cookies without byte arithmetic; forward-only text has read-only positioning capabilities. |
| Internal scalar or equal-length record array | Formatted | Immutable snapshot, ordinary per-statement restart and explicit resynchronization after Python abort; external REWIND/BACKSPACE unavailable. |

Connection modes and formatted statement controls are rejected on unformatted
connections. Form mismatches and unavailable source operations fail before input
consumption. Logical record/column state remains distinct from byte offsets and
text-stream cookies; I/O errors make resulting position indeterminate.

## Release qualification

Commit `8cc8239` passed all 20 runtime jobs in
[run 46414981590](https://github.com/k-sriram/fortranread/actions/runs/46414981590).
Every job successfully qualified both the original and source-rebuilt wheels:
40 installed-wheel qualifications with package-byte comparison and rejection
of unexpected test skips. The distribution inspection/comparison gate and all
four repeated workload jobs also passed. The
[CI receipt](verification/m14-ci-8cc8239.json) records required steps and artifact
identities. It does not claim independent local review of the latest raw reports.

Fresh named native-profile verification is recorded separately in the
[functional receipt](verification/m14-functional-d1cec45.md). Strict installed
consumer typing and examples have their own
[qualification receipt](verification/m14-typing-examples-4f0b911.md). The
[workload documentation](reliability.md#measured-workloads) preserves measured
working sizes and timing/memory scope. No broader size or speed promise follows
from a passing runtime matrix. Final versioned release artifacts still need
their own gates; these development results do not announce publication.

## Historical qualification records

The following milestone sections preserve their original scope, versions,
environments and results. Current support is defined above; subsequent
milestones extend the earlier records.

## M2 validation

The compiler-independent suite covers descriptor/default resolution, malformed
profiles, immutable state, exact initial values, retained versus assigned
destinations, nested and zero-trip groups, dependency scope, aborted expansion,
unknown extents and result validity after EOF/errors. The complete reference
suite also passes with the original observations unchanged.

Distribution checks use Python 3.11 on Windows. A clean wheel installation
loads the packaged profile and executes the shared-contract example with an
empty PATH and no pytest or jsonschema installed. No additional Python
platform has been validated yet. The implemented
[contracts and examples](shared-contracts.md) describe the API boundary.

## M3 source and positioning support

Path-backed and attached binary sources preserve bytes. Decoded text sources
require an explicit Latin-1 policy and untranslated newlines. Internal scalar
and equal-length array records preserve character units and restart for every
statement. Context management respects owned versus borrowed streams.

Seekable sources support REWIND and explicit resynchronization to their
connected view's initial checkpoint. BACKSPACE additionally requires the
measured GNU representation. The implementation keeps constant checkpoint
history and rescans forward; no performance target or record index is claimed.
Forward-only sources require no seek or tell support and reject positioning
before consuming anything.

The new [source evidence](../tests/fixtures/reference/source-sequences.json)
captures seven LF/CRLF/CR variants, optional final terminators, blank records,
BACKSPACE, REWIND, endfile transitions and internal restart after EOF/error.
GNU's lone-CR extension uses LF boundaries during BACKSPACE, so its backwards
traversal can differ from the logical records recognized on forward input.
That measured behavior is reproduced and classified as processor-specific.
The fixture also records GNU's ERROR diagnosis for prohibited input after
endfile; this does not make that operation a portable valid read.

Input errors and aborted Python plans expose indeterminate positions.
Ordinary internal I/O conditions permit the next mandated restart; a Python
abort requires explicit recovery. Buffered connections require exclusive
stream access and resynchronization after outside modification. Same-position
writes to arbitrary attached streams are not automatically detectable.

The [source API](sources.md) and [example](../examples/record_sources.py)
describe the delivered boundary. `supported_operations` continues to list
complete typed-read engines; M5 now advertises list-directed input. Source
capabilities are exposed separately. M4 supplies numeric/logical/character conversion;
M6 supplies format traversal, and M7 supplies unformatted logical records.

## M4 conversion support

Integer/logical kinds 1/2/4/8/16, real kinds 4/8 and character kind 1 have
implemented text conversion. `conversion_kinds()` identifies that support;
`conversion_policy` exposes the measured build policy. Real 10/16 and
character 4 remain unsupported. Conversion capabilities are separate from
statement-engine support.

The mathematical backend rounds exact integer significand/exponent values to
binary32 or binary64 without a Python float intermediate. All explicit
rounding modes, signed zero, normal/subnormal transitions, finite overflow
and special-value representations have tests. Text conversion applies the
selected processor's policy separately.

The named build uses nearest-even for every tested input ROUND request and
can accept finite overflow as infinity. Some exact subnormal midpoint carries
promote to the smallest normal value; affected boundaries are enumerated by
storage model and reported through `RealInfo.deviation`. These are explicit
processor observations, including deviations from language rounding
semantics, not a claim of conforming IEEE I/O for those cases.

The [conversion evidence](../tests/fixtures/reference/conversion.json) covers
1,287 cases, with 1,278 scalar cases replayed against Python. Equivalent
spellings and nearby values constrain the subnormal exception. Three scanner
observations now execute through M5; M6 executes the six record-padding
observations with their source context.

At M4 completion, full named-compiler validation passed 1,577 tests. The compiler-independent
suite passes 1,571 tests and skips six live tests. Distributions and examples
are verified in a clean Python 3.11 Windows environment without a compiler
or development dependencies. Existing M1/M3 evidence is unchanged.

The [conversion API](conversion.md) and
[runnable example](../examples/target_conversion.py) describe the delivered
boundary and its limitations.

## M5 list-directed support

The [reader facade](reader.md) executes paths, attached streams and internal
files through one advancing list-directed engine. Flat reads, homogeneous
arrays and lazy nested/dependent plans share conversion and completion rules.
Initial states, nulls, slash, empty lists, unused suffixes, errors, EOF and
recovery have sequence tests. Unsupported/static API requests consume no input.

The [346-case reference](../tests/fixtures/reference/list-directed.json)
records complete statements and following reads. Binary and lossless text
adapters replay the same observations without a compiler. The named build's
repeat restrictions, 200,000,000 count limit, unterminated final slash lookahead
and internal byte-0xff scanner behavior are explicit processor policies.
M13 generated Windows evidence also records acceptance of an unterminated
quoted character literal at the end of the last internal record; requesting
another destination still encounters EOF. Its [reliability record](reliability.md)
separates measured compatibility boundaries from successful comparisons.
Character lengths can differ within a repetition. Real conversion metadata
survives successful assignment and is removed with invalid destination values.

M5's compiler-independent suite passes 2,324 tests with seven live checks
skipped; the full named-compiler suite passes 2,331 tests. Original M1, M3
and M4 evidence remains unchanged. Wheel/source builds and clean-install
examples/documentation require no compiler or development dependencies.

## M6 explicit-format and internal-file support

The [format engine](formats.md) supports A/Aw, I/Iw.m, F/E, X, finite repeated
and nested groups, slash, reversion and blank/decimal/round controls. Immutable
`Format` instances are reusable across readers. Syntax and unsupported
features are rejected before input consumption. A type/edit mismatch is an
I/O error; M8 adds the measured GNU A-to-real storage extension separately.

Scalar and array internal files retain their distinct transition behavior.
The profile records short-field and zero-length padding, early external
numeric comma termination, PAD=NO conditions and X positioning. Logical
virtual columns have no fabricated physical offset; the source layer still
returns only actual records. Ordinary internal statements restart after
success, EOF or error; Python aborts require explicit recovery.

The [684-case evidence](../tests/fixtures/reference/formatted.json) checks
complete statements and following A6 reads. The executor also replays all
535 M4 formatted observations, including the six deferred padding cases.
M6 completion validation passes 4,344 compiler-independent tests with eight
live checks skipped, and 4,352 tests with the named compiler. Original
M1/M3/M4/M5 evidence remains unchanged. Builds and clean-install examples
require no runtime dependencies or compiler. Binary execution follows in M7 below.

## M7 sequential unformatted support

The [binary engine](binary.md) supports the verified little-endian, four-byte
signed-marker representation, including arbitrarily split primitive values
and chained logical records. Integer/logical kinds 1/2/4/8/16, real 4/8 and
character 1 reuse the shared plans, results and lifecycle. Partial and empty
reads consume one logical record; BACKSPACE crosses all its subrecords.
Canonical logical bytes decode exactly; other representations return ERROR.
Binary real values carry exact bits without rounding, with `RealNaN` preserving
NaN sign, signaling state and payload. Wider real/character kinds, big-endian
files and eight-byte markers are not advertised.

Forward framing behavior follows native reads, including skipped trailing
markers and seekable unused suffixes. Requested-data errors and partial leading
markers retain their measured conditions. Forward-only short chunks and bounded
discard are supported; missing bytes terminate rather than looping indefinitely.
These limits on damaged input are documented separately from valid language
operations. REWIND, logical-record BACKSPACE, owned/borrowed streams, external
movement detection and recovery share the existing state contracts.

The [79-case catalogue](../tests/reference/binary_cases.py) captures 175 native
sequences across baseline, eight-byte and three-byte subrecord payload limits.
All configurations retain four-byte markers. Fifteen files per configuration
record exact bytes, hashes, compiler flags and provenance; baseline/chained
sequence bytes reproduce the original M1 fixtures. Frozen tests also replay
valid sequences on forward-only streams. Earlier evidence is unchanged.

M7 completion validation passes 4,723 compiler-independent tests with nine live
checks skipped, and 4,732 tests with the named compiler. The wheel and source
distribution, all six runnable examples and documented Python blocks are
checked in a clean install with no compiler or development dependencies.

## M8 closure evidence

All 430 audited locations have complete declarations, formats, plans, connection
assumptions and regression links. Fresh compiler resolution agrees with the M1
requirements. The 448 source witnesses preserve original input-list expressions,
with bounded arrays and explicit external state; 18 additional cases exercise
zero/one counts for nine dependent lists. All first and following reads succeed.
Four locations use the supported GNU A-to-real extension, covered additionally
by 100 native width, short-field and NaN cases. Ten unit-53 questions are resolved
by the implicit-unformatted and formatted-mismatch probe. No required operation
is excluded or left pending. This validates reads, not whole-program scientific
results or arbitrary application reachability.

The [integration sequences](integration.md) compare alternating input styles,
external character to internal numeric input, text/binary failure and legal
recovery, and BACKSPACE around EOF. Python dependency aborts obey the shared
lifecycle across all three engines. Exact stored real metadata is invalidated
with the destination on later failure.

Compiler-independent validation passes 5,280 tests with ten live checks skipped.
The full named-compiler run passes 5,290 tests. All M1-M7 reference artifacts remain
unchanged. Wheel/source builds and `tools/check_distribution.py` verify packaged
resources, all seven examples and 16 documented Python blocks in a clean install
with an empty PATH and no compiler, pytest, jsonschema or format-parser dependency.

## M10 common format families and controls

L input supports logical kinds 1/2/4/8/16; D/ES/EN support real kinds 4/8.
G dispatches by declared integer, real, logical or character destination,
including zero-length character values. The existing A-to-real storage
extension remains specific to A. Complex G input awaits the complex milestone.
Signed P scale factors apply exactly before real rounding when no explicit
exponent appears. T/TL/TR reposition within the buffered record, including on
forward-only streams; colon stops controls when effective destinations run out.
All controls share the existing reversion, plan, result and recovery services.

The named GNU policy records logical prefix/suffix rules, effective formatted
exponent limits, BZ special-value handling and family-specific short fields.
End-of-record/backtab sequences can retain a buffered suffix for the following
READ. Its logical position remains known without treating a decoded-text
cookie as a byte offset. Completion on unterminated external input with PAD=NO
reports EOF even if requested fields were available. These processor behaviors
and their source/result consequences are specified in [the format guide](formats.md).

The [M10 catalogue](../tests/reference/extended_formats_cases.py) contains
2,095 native sequences with first/following conditions, defined values, raw
IOSTAT/IOMSG, exact real bits, compiler identity, flags, commands and hashes.
Its separate [reviewed evidence](../tests/fixtures/reference/extended-formats.json)
is replayed in 4,431 ordinary test executions across binary, decoded-text and
forward-only transports. Dedicated tests cover reusable formats, preflight
validation, scale scope, dependent-count evaluation, opaque cookies and source
positions. M1-M8 fixture bytes, programs and the original profile are unchanged.

On the recorded CPython 3.11.0 Windows x86-64 configuration, the compiler-free
suite passes 9,780 tests with eleven live checks skipped; the full named-compiler
suite passes 9,791 tests. Wheel/source checks and an isolated compiler-free
installation exercise all eight examples and 18 public Python documentation
blocks. This completes M10; it does not establish the remaining 1.0 milestones
or additional platform compatibility.

## M9 API review and extension contracts

At M9 completion, the [public API contract](api.md) inventoried 65 root exports and documented
caller and extension services, keyword controls, result shapes, exceptions,
ownership, recovery, versioning and migrations. Public source annotations now
cover the supported callable/data boundary. `DestinationType`, typed value
unions and minimal blocking-stream protocols are public annotation interfaces;
Python classes remain invalid destination declarations.

The [complex/profile specification](extensions.md) settles the M11 descriptor,
kind/component model, immutable carrier, exact NaN/signed-zero rules, atomic
assignment and per-component metadata. It defines separate measurements and
reviewed bindings for future profiles. At M9 this was a design contract, without
an implemented complex or GNU/Linux claim. M11 and M12 delivered those
capabilities, as recorded below and in the current matrices above.

`ProcessorProfile.policy_id` exposes the current reviewed binding. Scalar text
conversion and statement execution now check recorded build/runtime identity,
environment, flags, measured semantics and adapter representation consistently.
Data-only captures retain inspection, exact declarations and mathematical
rounding. Renaming a matching capture or moving provenance paths does not alter
its binding, and no toolchain or provenance file is consulted at runtime.
This closes the earlier gap where a changed capture could retain scalar text
conversion just by preserving the reference compiler fingerprint.

Validation on CPython 3.11.0 Windows x86-64: 9,791 compiler-independent tests
pass with eleven live checks skipped; the full named-compiler suite passes
9,802. Mypy 1.20.2 checks two strict consumer files and rejects all 16 marked
invalid calls; public annotation audits and profile-binding mutation/recovery
tests run under ordinary pytest. Wheel/source gates execute all nine examples
and 21 public Python blocks in a clean install with no compiler, development
tools or runtime dependencies. M1-M10 native evidence and profile bytes remain
unchanged. This records the M9 gate; subsequent capabilities are described below.

## M11 complex input

Complex kinds 4/8 are implemented across list-directed, explicit and sequential
unformatted input. `ComplexValue` preserves both component carriers, signed
zeros and exact binary `RealNaN` values. `ComplexInfo` exposes independent
representation/rounding metadata through `.complex`; the scalar `.real` field
remains None. Initial components must already fit the measured model exactly.
One complex value has one path and atomic assignment, with no partial metadata
or dependency-visible half-value. Whole-value null/retained/undefined states,
mixed/dependent plans, recovery and convenience/detailed interfaces share the
existing contracts. The [complex guide](complex.md) defines the full boundary.

The approved measurement supplement adds default/available complex kinds,
component kinds, storage sizes and verified real-then-imaginary order without
altering the original profile JSON. Available complex kinds 10/16 remain
unimplemented exact carriers. Data-only captures do not inherit a supplement.
The public API now has 68 root exports, and typed consumer checks cover the
complex carrier, metadata, initial-value and diagnostic interfaces.

The [reviewed corpus](../tests/fixtures/reference/complex.json) contains 1,698
native sequences, eighteen binary files and 2,888 ordinary transport replays.
It records byte-verified internal-array preparation, exact component bits,
raw IOSTAT/hex IOMSG, following reads and compiler/runtime/environment/command
provenance. Twelve unchecked A/L component-storage cases document excluded GNU
extensions; the typed library reports ERROR. Five damaged chained-record cases
time out natively under a three-second limit; Python reports bounded requested-
data failure, without an invented native condition. Internal complex 0xff
sentinels and advancing lone-CR discard have explicit measured policies/tests.

On CPython 3.11.0 Windows x86-64, 12,732 compiler-independent tests pass with
twelve live checks skipped; 12,744 pass with the named compiler. Three strict
consumer files and all 24 invalid-call checks pass with mypy 1.20.2. Wheel/source
gates execute ten examples and 24 public Python blocks in a compiler-free clean
install with no runtime/development dependencies. M1-M10 native programs,
fixtures, original profile and source audit remain unchanged. The package is
still a development release; M12 and M13 qualification results are recorded
below, with M14 release preparation pending.

## M12 portability qualification complete

The selected runtime matrix is CPython 3.11-3.15 on Windows/Linux x86-64 and
macOS Intel/Apple Silicon (twenty combinations). The
[portability specification](portability.md) defines the workflows, exact report
contents and reproduction commands. All twenty runtime jobs and the
build/distribution job passed for `6e4a74b` in
[CI run 46235554757](https://github.com/k-sriram/fortranread/actions/runs/46235554757).
The [completion record](verification/m12-ci-6e4a74b.json) retains job results
and artifact identities; exact environment reports remain in the CI artifacts.

A separate workflow captures GNU/Linux on capture-input changes or manual dispatch using an official GCC
15.1.0 Linux/amd64 image pinned by digest. It records independently identified
compiler/runtime/frontend/linkage, locale and input/program provenance, plus
all nine probe components and differences from Windows. The
[Linux capture run](https://github.com/k-sriram/fortranread/actions/runs/46231285643)
passed at `317e543` and published its candidate artifact. The raw
capture is preserved; the reviewed Linux binding is described below. Its new
native verification step and expanded runtime tests passed at `6e4a74b`.
macOS jobs verify Python execution of reviewed semantics; native GNU/macOS and
other compiler vendors remain outside this milestone's processor scope.

Local M12 infrastructure validation on CPython 3.11.0 Windows x86-64:
12,741 tests pass against an isolated installed wheel, with only twelve native
checks explicitly excluded; all twelve native Windows checks pass separately.
The clean distribution gate runs ten examples and 24 public Python blocks.
Three strict consumer files and 24 invalid-call checks pass with mypy 1.20.2;
both workflow files pass actionlint 1.7.12. These local results do not qualify
the remote matrix or an unmeasured Linux processor policy.

## Reviewed GNU/Linux policy

The supplied `gnu-linux-candidate.zip` matches GitHub's published digest and
all captured profile/component/input hashes. Its 1,265 reported differences are
classified: 57 directed-rounding value fields, 348 subnormal observations and
430 LF/CRLF fixture changes plus their 430 digest changes. Type models, character/
source behavior and binary representations match the Windows corpus. No
observed difference remains unexplained.

The [Linux profile guide](linux-profile.md) describes the delivered explicit
`gfortran-15.1.0-x86_64-linux-gnu` profile, dependency-bound policy selection,
complex supplement, corpus replays and native verification gate. The default
Windows policy and its frozen evidence remain unchanged. Runtime loading and
reads need no compiler. The revised policy's
[native Linux gate](https://github.com/k-sriram/fortranread/actions/runs/46235554657)
and all twenty runtime jobs passed for `6e4a74b`, completing M12.

Local validation of the expanded implementation on CPython 3.11.0 Windows
x86-64 passes 22,709 tests against an isolated installed wheel, with twelve
native checks deliberately excluded. All twelve Windows native checks pass
separately. Eleven examples and 25 public Python blocks run without compiler
or development dependencies; three strict consumer files and 24 invalid calls
pass typing checks. Both workflows pass actionlint, and the source archive
reproduces every wheel member. The expanded remote runtime and native gates passed at `6e4a74b`.

## M13 reliability and workload qualification complete

The [reliability evidence](reliability.md) records 1,076 generated reads and three
public LAPACK decks verified against each named processor build, count-aware
failure reduction and 216 reviewed workload samples across four runtime hosts.
There are no unexplained native differences within the contract; one exact
exhausted internal logical-field boundary is reviewed separately for each build.
The selected workload sizes are measured working sizes, without a maximum-size
or throughput promise.

Implementation commit `0b8f9ee` passed all twenty CPython/host combinations,
four workload jobs and the build/distribution job in
[runtime run 46341377740](https://github.com/k-sriram/fortranread/actions/runs/46341377740).
The independent [native run 46341377855](https://github.com/k-sriram/fortranread/actions/runs/46341377855)
also passed the original nine-component gate and the new M13 gate against the
reviewed Linux observations. The [completion record](verification/m13-ci-0b8f9ee.json)
retains required-step results and artifact identities. M13 is complete; M14
remains before a 1.0 release.
