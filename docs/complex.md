# Complex destinations

`Complex(kind=None)` declares one complex destination. Its kind is resolved
through the selected processor profile, including the measured real component
kind, total storage and component order. Kinds are identifiers, not byte counts.
The named GNU profile supports complex kinds 4 and 8, with binary32 and binary64
components respectively. Kinds 10 and 16 are measured but have no exact
implemented carrier/conversion contract and are rejected before input.

Complex input uses the existing reader, plans, result states, source ownership,
positioning and recovery contracts. No compiler or third-party runtime package
is needed to use the library.

## Values and initial state

A defined value is immutable `ComplexValue(real, imag)`. Both components are
required and must be Python floats or exact `RealNaN` carriers. Integers,
booleans, strings, tuples and Python complex objects are not implicit component
or initial-value conversions. The descriptor validates both initial components
against the resolved real model without rounding. For example, a binary64
float representing 0.1 does not fit a binary32 component exactly.

`ComplexValue.as_complex()` explicitly permits conversion to Python's complex
carrier, including possible NaN quieting or payload loss. It does not mutate
the stored components. Signed zeros survive independently. `RealNaN` preserves
each binary component's sign, signaling bit and payload without floating-point
evaluation. Ordinary finite binary32 components expand exactly into Python's
binary64 float carrier.

One complex value has one destination path and assignment/definition state.
`read_array(Complex(...), count=n)` reads n complex values. A repeated plan group
counts complex destinations, with complete `ComplexValue` objects available to
later dependent counts. Components are not child plan fields.

```python
from fortranread import Complex, ComplexValue, FortranReader

with FortranReader.internal("2*(1.25,-2.5)") as reader:
    assert reader.read_array(Complex(8), count=2) == (ComplexValue(1.25, -2.5),) * 2

initial = ComplexValue(1.25, -0.0)
with FortranReader.internal("/") as reader:
    result = reader.read_result(Complex(), initial=(initial,))
    assert result.values == (initial,)
    assert result.destinations[0].complex is None
```

Whole-value nulls and slash retain initial state, including UNCHANGED or
UNDEFINED markers. There is no independently retained real or imaginary part.
The [typed example](../examples/complex_reads.py) also demonstrates dependent
plans and exact storage metadata.

## List-directed input

A value is a parenthesized pair of real input fields. DECIMAL=POINT uses comma
between parts; DECIMAL=COMMA uses semicolon, with commas as decimal symbols.
Spaces and record boundaries may surround the components and their separator.
Embedded blanks do not join numeric tokens. A null may represent an entire
complex destination but cannot replace either component inside parentheses.

List repetitions apply to the whole pair. A repeated nonnull pair requires
the same destination family and kind; repeated nulls retain their usual broader
applicability. Real lexical forms, exact target rounding, infinities, signed
zeros and canonical text NaNs use the profile's real conversion policy for
each component. A NaN payload spelling does not promise preservation of its
contents as payload bits; binary storage uses exact `RealNaN` instead.

GNU diagnoses a completed malformed component before fetching another record.
This error therefore takes precedence over a later EOF. A valid incomplete pair
can reach EOF while seeking its remaining separator/component/closing parenthesis.
The engine observes those source effects; source-independent
`TextConverter(Complex(...))` accepts one complete isolated pair and returns
ERROR for an incomplete string without inventing a source EOF.

The measured internal-file scanner treats byte 0xff as an EOF sentinel inside
a pair. Immediately after a complete pair it consumes that sentinel as a pair
boundary and can continue to another destination. The original character
snapshot is preserved for subsequent internal reads. External 0xff is ordinary
input data and does not acquire that internal-file rule.

`profile.list_directed_policy` exposes this through `internal_ff_complex`;
its `lone_cr_completion` and the formatted policy's
`lone_cr_completion_without_eor` describe the advancing discard rule below.

## Explicit component editing

Each complex destination consumes two real data edits in order. F, E, D, ES,
EN and G can be combined independently. Controls, slash and reversion can
occur between components; each component uses the scale/modes active at its
own edit. A single edit can transfer the first component and revert to another
record for the second. Colon sees a pending imaginary component, so it cannot
terminate halfway through a complex destination.

```python
from io import BytesIO
from fortranread import Character, Format

layout = Format("(1P,F4.1,0P,EN4.1,:,/)")
with FortranReader.from_stream(BytesIO(b"1.252.50\nNEXT\n")) as reader:
    assert reader.read(Complex(8), format=layout) == (ComplexValue(0.125, 2.5),)
    assert reader.read(Character(4), format="(A)") == ("NEXT",)
```

G remains destination-specific: for a complex destination it transfers one real
component per edit, not a parenthesized list value. `TextConverter` rejects a
single real edit context for a whole complex destination; the formatted executor
composes two real conversions. `round_decimal()` remains real-only.

The typed contract excludes A, L and I component editing. GNU accepts some
unchecked A/L storage transfers into complex components; these are captured
and classified separately from supported typed behavior. The existing A-to-real
storage extension does not imply complex A storage association. Unsupported
component/edit combinations yield a formatted ERROR and invalidate destinations.

GNU advancing completion after a lone CR can discard through the next LF when
field transfer has not already encountered EOR. This can skip additional
physical CR-delimited data before the next READ. The shared formatted/list
engines reproduce this measured behavior; acquiring records through
`FormattedSource` alone remains a separate record-service operation.

## Binary storage and metadata

The verified complex model specifies real-then-imaginary storage and the
component kind/width. `BinaryConverter(Complex(...))` decodes one complete
primitive; unformatted READs can transfer components across supported
subrecord boundaries. The reader retains one complex destination and publishes
it only after both components succeed. Primitive storage and four-byte signed
record framing remain separate profile choices.

```python
import struct
from fortranread import RealNaN

# One complex(kind=4) under the named little-endian, four-byte-marker profile.
payload = bytes.fromhex("4523A17F00000080")
marker = struct.pack("<i", len(payload))
with FortranReader.from_stream(BytesIO(marker + payload + marker), form="unformatted") as reader:
    result = reader.read_result(Complex(), format=None)
stored = result.values[0]
assert isinstance(stored, ComplexValue) and isinstance(stored.real, RealNaN)
assert stored.real.bits == "7FA12345" and stored.real.signaling
assert result.destinations[0].complex.imag.bits == "80000000"
```

`ComplexInfo(real, imag)` contains two `RealInfo` objects with independent bits,
classification, rounding, flags and deviations. `DestinationResult.complex`
and `ConversionResult.complex` carry it; their scalar `real` field remains None.
Metadata must agree with both values and the resolved component width. Binary
metadata has rounding None; text metadata reports effective processor rounding.
Retained initial values acquire no new conversion metadata.

No half-complex value or metadata is published. ERROR/EOF applies the existing
all-effective-destinations rule, including earlier complete assignments, and
clears both metadata fields. `Diagnostic.component` optionally identifies
`"real"` or `"imag"`; the path and expected type still identify the whole
complex destination. Python dependency failures preserve diagnostic progress
and require explicit recovery, with the same behavior as other destinations.

## Measurements and reproducibility

The [1,698-sequence catalogue](../tests/reference/complex_cases.py) and
[reviewed artifact](../tests/fixtures/reference/complex.json) cover both exact
models, external/scalar/array sources, all three engines, modes, grammar,
repetition/nulls, dependent/mixed plans, colon/reversion, positioning, partial
components, recovery and following reads. Ordinary tests execute 2,888
transport variants, including decoded text, reusable formats and forward-only
streams. Internal-array preparation is independently checked byte-for-byte.
Native values are printed only after successful input, using TRANSFER bits
without evaluating NaNs. Raw IOSTAT and hex-encoded IOMSG retain exact evidence.

Eighteen native binary files cover ordinary records and eight-/three-byte
subrecord payload limits with four-byte markers. Five deliberately truncated
chained-record cases time out in the GNU runtime under a three-second process
limit; their observations claim no native values or synthetic I/O condition.
The Python reader detects bounded requested-data failure on those inputs.
These damaged-input limits and the twelve unchecked-storage cases are explicit
classifications, not silently passing native comparisons.

The separately packaged
[measurement supplement](../src/fortranread/data/supplements/gnu-15.1.0-mingw32-v1-complex.json)
is bound to the reviewed `policy_id`. It measures available/default complex
kinds, component kinds, sizes and supported storage order. Effective profile
queries include it; `ProcessorProfile.data` retains the original schema-1
capture unchanged. An unverified capture has no complex supplement or implied
default. The supplement is not a standalone processor profile.

```powershell
python tools/probe_complex.py --compiler gfortran --output-dir build/complex-reference
python -m pytest tests --run-reference --fortran-compiler gfortran
python tools/check_typing.py
python examples/complex_reads.py
```

Capture produces both `complex.json` and `complex-supplement.json` candidates
with compiler/runtime/environment identity, flags, commands and content hashes.
It never replaces reviewed fixtures or runtime resources automatically.
M1-M10 programs, evidence, the original profile and source audit remain frozen.
