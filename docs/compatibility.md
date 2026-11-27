# Compatibility baseline

M1 establishes the measured reference configuration. M2 adds the shared runtime
contracts: profile loading, destination descriptors, dependent plans, results,
errors and position/lifecycle state. Input engines are not yet implemented;
advertised read operations remain empty.

## Reference configuration

| Property | Recorded configuration |
| --- | --- |
| Compiler | GNU Fortran 15.1.0 |
| Target | `x86_64-w64-mingw32` |
| Reference-program flags | `-ffree-form -std=f2023 -fno-automatic -fno-align-commons -fcheck=mem -O3 -Wall` |
| Runtime | Compiler and located libgfortran DLL paths and SHA-256 hashes are recorded in the evidence. |
| Environment | Relevant locale settings and GFORTRAN variables are recorded. The named baseline rejects GFORTRAN overrides. |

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
TINY describes the normal model boundary; subnormal conversion behavior still
requires the numerical tests in M4.

Real kind 10 occupies 128 storage bits on this build while providing 64
significand bits. Kind 16 also occupies 128 bits and provides 113 significand
bits. These measurements demonstrate why kind identifiers cannot be treated
as universal byte counts. Extended real and character kinds are measured,
not implemented.

M2 supports exact declaration/value contracts for integer and logical kinds
1/2/4/8/16, real kinds 4/8 and character kind 1. Integer and logical carriers
are Python integers and booleans; real carriers require an IEEE binary64 Python
float; character carriers are strings preserving Latin-1 byte units. Initial
values must already fit the declared target exactly. Text conversion and
rounding are deferred to M4.

`ProcessorProfile.available_kinds()` reports measurements and
`declaration_kinds()` reports these M2 contracts.
`supported_operations` remains empty. The frozen JSON's `implementation`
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

M3 adapters therefore have the following requirements:

| Python source | Required interpretation |
| --- | --- |
| Path or binary stream | Preserve bytes and handle record delimiters before converting character units. |
| Decoded text stream | Require an explicit lossless one-byte mapping and no newline translation. |
| Internal character data | Preserve fixed record lengths in Fortran character units. |
| Seekable text stream | Treat position cookies as opaque; do not perform byte arithmetic on them. |

Latin-1 supplies a reversible Python view of the 0-255 character units. It is
not a claim about the human language or original text encoding of a file.
An arbitrary Unicode text stream cannot establish which original bytes or
newline transformations produced its characters. The future adapter must
reject an unsupported or unspecified mapping.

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
not establish a Unicode decoding rule. M4 will verify conversion and rounding
behavior before runtime kinds are advertised.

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
| Runtime profile loader and destination descriptors | Implemented and tested in M2; exact carriers only. |
| Plans, result states, errors and lifecycle contracts | Implemented and tested in M2; no source I/O. |
| Record/source adapters | M3. |
| Target conversion | M4. |
| Public reader and input engines | M5-M7. |
| Complete compatibility claim | Requires M8 integration and release gates. |

The initial probes do not establish the full list-directed grammar, every edit
descriptor or numerical boundary behavior. The [implementation plan](../PLANNING.md)
defines the remaining verification work.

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
