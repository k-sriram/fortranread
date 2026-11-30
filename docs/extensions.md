# Complex values and processor-policy extensions

This document records the extension contracts settled in M9 and implemented
for complex input in M11. Complex destinations, component metadata and the
approved measurement supplement are delivered; the [complex guide](complex.md)
records their behavior and evidence. M12 also delivered the reviewed
[GNU/Linux profile](linux-profile.md). The Windows profile remains the default;
Linux selection is explicit on every Python host.

## Complex declaration and value contract

M11 provides `Complex(kind=None)` as a library destination descriptor. Its
kind identifies a complex kind in the selected profile. A verified model
explicitly maps that identifier to a real component kind, total storage and
component storage order. The default is the measured default complex kind;
there is no assumption that a kind number is a byte count, or that the total
storage is described by the same numeric kind as a real declaration. Initial
support is limited to binary32 and binary64 components with verified models.
Python's `complex` class does not become a destination declaration.

Every defined result uses immutable `ComplexValue(real, imag)`, where each
component is a Python float or exact `RealNaN`. The constructor requires both
components and does not parse strings or accept integer/bool components.
It validates the carrier forms; declaration resolution separately checks that
both components fit the chosen target model exactly. Binary32 components are
stored as exactly expanded binary64 floats. `ComplexValue.as_complex()` is an
explicit convenience conversion that can lose NaN representation details.
Arithmetic operators and implicit conversion are outside this data-carrier API.
One consistent result type preserves the same access pattern when either
component contains a signaling NaN or payload.

Initial state is a `ComplexValue` or the existing whole-destination markers.
Python complex objects, two-element tuples and strings are not implicit initial
carriers. A caller can construct `ComplexValue(z.real, z.imag)` explicitly from
a Python complex value, subject to exact target validation. Signs of zero are
retained independently. An initial `RealNaN` component must have the correct
target width, preserving sign, signaling state and payload without conversion.

A complex field is one scalar plan destination with one path and one
definition/assignment state. An array contains complex destinations, not twice
as many real plan fields. Repetition counts count complex values. Components
are engine transfer state, not child plan destinations or independent nulls.

## Representation metadata and assignment

The following additive M11 interfaces are implemented:

| Interface | Contract |
| --- | --- |
| `ComplexInfo(real, imag)` | Immutable pair of `RealInfo`, one for each component and its exact target bits. |
| `DestinationResult.complex` | Optional `ComplexInfo`, appended with default None; `real` remains None for complex destinations. |
| `ConversionResult.complex` | The same optional metadata, appended without changing existing positional fields. |
| `Diagnostic.component` | Optional `"real"` or `"imag"`, appended with default None; `path` still identifies the complex destination. |
| `PlanExecution.assign(value, *, real=None, complex=None)` | Accept a complete `ComplexValue` and matching metadata once both components have converted. |

The value aliases include `ComplexValue`. Text input records the
effective rounding and conversion flags separately for each component;
binary input reports storage with rounding None. Metadata must agree with both
component representations and the resolved model. Noncomplex destinations
cannot carry complex metadata, and complex destinations cannot carry scalar
real metadata.

Assignment is atomic at the public destination boundary. No half-complex value
is published or made available to a dependent count. Failure in either
component follows the existing statement rule: ERROR/EOF makes all effective
destinations undefined and removes both components' representation metadata,
including earlier complete assignments. Retained initial complex values have
no new conversion metadata. Diagnostic progress cannot be mistaken for a valid
partially assigned result.

## Engine integration

The language rules distinguish two successive real edits for explicit complex
input from one parenthesized pair in list-directed input. Comma/semicolon pair
separators follow the active decimal mode; an entire pair can be null, but an
individual component cannot. See the [Fortran 2023 draft](https://j3-fortran.org/doc/year/23/23-007r1.pdf),
sections 13.7.2.3.7 and 13.10.3, and the compiler documentation for
[complex editing](https://www.intel.com/content/www/us/en/docs/fortran-compiler/developer-guide-reference/2026-1/complex-editing.html).

| Engine/service | M11 integration decision |
| --- | --- |
| List-directed | Scan one parenthesized value, preserving component boundaries and active decimal mode. Repetitions and whole-value null/slash handling use the existing destination iterator. Reuse scalar real conversion for each component. |
| Explicit formats | Keep one pending complex destination while two real edits execute in order: real, then imaginary. Accept F/E/D/ES/EN/G for each component, with the active scale/modes at that edit. Controls and reversion can occur between components. Colon must see the pending imaginary component even if the plan has no later destination. Typed L/I/character edits remain incompatible. |
| Unformatted | Decode the two component storage regions in the verified order. Preserve each NaN exactly. Primitive bytes can cross supported subrecord boundaries; framing remains the existing source service's responsibility. |
| `TextConverter` | Support a complete isolated list-directed complex value. A single real edit context does not describe an explicit complex pair and is rejected; the executor composes two prepared real converters. No list repetition scanning moves into the scalar converter. |
| `BinaryConverter` | Decode one complete complex primitive using the resolved component layout. |
| `round_decimal` | Remains real-only; callers can round components separately before explicitly constructing a complex carrier. |

No complex A-storage extension is implied by the existing A-to-real policy.
The [native sequence corpus](../tests/fixtures/reference/complex.json) covers
malformed/missing components, record transitions, nulls, special values,
signed zeros, rounding ties, independent NaN payloads/signaling bits,
colon/reversion between components, dependent plans, invalidation and the
following read. Unchecked component-storage extensions and damaged native
timeouts are explicitly classified.

M11 packages a separate complex measurement supplement bound to the
reviewed processor policy. It measures default/available complex kinds,
component-kind relationships, total size and storage order directly. Original schema-1 profile JSON and M1-M10 evidence
remain frozen. `ProcessorProfile.data` continues to expose its original capture;
effective `catalogue`, `model()` and kind capability queries additionally
expose the verified supplement. Loading a bare capture without an approved
supplement does not invent complex availability.

## Processor-policy selection

A profile is validated measured data, not executable code or permission to
reuse any compiler's behavior. `ProcessorProfile.policy_id` identifies a
reviewed library policy binding, or is None for data-only profiles. The current
bindings are `gnu-15.1.0-mingw32-v1` and `gnu-15.1.0-linux-gnu-v1`. Selection compares:

- Recorded compiler version, target and executable SHA-256, and runtime SHA-256
  when present. A null runtime record stays null; it does not establish that
  the executable has no external runtime dependencies.
- Recorded runtime environment and probe compilation flags.
- All measured models, defaults, character/record rules and binary representation.
- Adapter codec and allowed character units used by the implementation.

The comparison uses immutable in-memory data, with the approved baseline loaded
from packaged resources. It does not invoke a compiler, inspect the host's
installation, follow provenance paths or fetch data. Profile IDs, executable
paths, capture timestamps and descriptive provenance do not select a policy.
An exact local copy can retain the binding under another profile ID; a changed
semantic capture cannot inherit it by copying the baseline compiler hash.

```python
from fortranread import ProcessorProfile

baseline = ProcessorProfile.load()
assert baseline.policy_id == "gnu-15.1.0-mingw32-v1"
data = baseline.to_dict()
data["compiler"]["environment"]["GFORTRAN_CONVERT_UNIT"] = "big_endian"
unverified = ProcessorProfile.from_dict(data)
assert unverified.policy_id is None
assert unverified.supported_operations == frozenset()
assert unverified.conversion_kinds("real") == ()
```

The same binding gates scalar text conversion and complete input engines.
Data-only profiles can still expose measurements, resolve exact declarations
and use mathematical real rounding. Policies and binary conversion that need
unverified processor behavior raise `UnsupportedFeatureError`; they do not
silently use the Windows reference. Character record-service capabilities are
checked separately against the actual adapter's documented representation.

M12 adds the [GNU/Linux binding](linux-profile.md) from independently captured
and replayed evidence. Its dependency closure (including libc and the Fortran
frontend) and original capture-manifest digest additionally participate in the
key. Original captures stay frozen; the packaged Linux profile adds those
binding fields to provenance and derives its own complex supplement. Removing
or changing them produces a data-only profile.

The immutable bindings explicitly select their conversion policies and complex
measurements. Shared list/formatted/source/binary behavior has Linux evidence
and compiler-independent replays as well as the original Windows regressions.
The Linux native gate compares fresh captures with the reviewed Linux baseline.
A compiler version or kind catalogue alone is insufficient. There is no public
policy-registration hook, JSON code loading or automatic approval of a new build.

Policy identifiers are opaque revision identifiers, not a compiler-name parser.
They retain their published meaning under the [release policy](release-policy.md#processor-profiles-and-behavior-corrections).
The approved baseline's recorded behavior is independent of the Python host:
running those frozen semantics on Linux is distinct from claiming agreement
with a Linux Fortran compiler. M12's host/runtime matrix and native-profile
measurements must establish those two compatibility claims separately.
