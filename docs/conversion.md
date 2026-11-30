# Target conversion

The target conversion layer provides source-independent conversion for integer, real, logical and
fixed-length character destinations. It accepts one isolated numeric/logical
token, decoded character content, or a complete explicitly formatted field.
It does not traverse records, scan value separators, interpret repetitions,
decode quoting or execute a read statement.

## Preparing and converting values

```python
from fortranread import (
    Character, ConversionContext, Integer, IOCondition, Logical,
    ProcessorProfile, Real, TextConverter, convert_text,
)

profile = ProcessorProfile.load()
assert convert_text("127", Integer(kind=1), profile=profile).value == 127
assert convert_text("128", Integer(kind=1), profile=profile).condition is IOCondition.ERROR
assert convert_text("1.25D+2", Real(kind=8), profile=profile).value == 125.0
assert convert_text(".FALSE.", Logical(kind=1), profile=profile).value is False

converter = TextConverter(Real(kind=8), profile=profile,
                          context=ConversionContext("F", width=4, digits=2))
assert converter.convert("1234").value == 12.34
```

`TextConverter(destination, *, profile=None, context=None)` performs static type,
profile and context validation before an input engine consumes anything.
Its `convert(text, *, path=None)` method performs one conversion. The convenience
`convert_text(text, destination, *, profile=None, context=None, path=None)`
prepares and converts in one call.
Both accept library descriptor instances or a `ResolvedType`. Python type
objects are rejected. Omitted profiles select the packaged reference.

`ConversionContext` is immutable:

| Field | Meaning |
| --- | --- |
| `edit` | `LIST`, `I`, `L`, `F`, `E`, `D`, `ES`, `EN`, `G` or `A`. |
| `width` | Explicit positive field width; LIST has none. |
| `digits` | Implied fractional digits for real F/E/D/ES/EN/G input without a decimal symbol; ignored for I and nonreal G. |
| `scale` | Signed P factor, initially zero; real input without an explicit exponent is multiplied by `10**(-scale)`. Nonreal G ignores it. |
| `decimal` | POINT or COMMA. |
| `blank` | NULL or ZERO for numeric fields; list-directed values never use blanks as zeros. |
| `rounding` | The requested I/O rounding mode, resolved by the selected processor policy. |

With no width, noncharacter fields use the supplied field's length and
character A/G uses the destination length. A complete formatted field must have exactly that width;
its construction and any virtual record padding belong to the executor.
The [formatted executor](formats.md) applies PAD according to the source and connection. The converter
cannot decide record exhaustion from a string fragment.

Character LIST inputs are already decoded content. Literal quotes in that
content remain literal quotes. The list-directed scanner supplies decoded content
after handling delimiters and continuations.

## Results and errors

`ConversionResult` describes one scalar conversion, using the shared
`IOCondition` and `Diagnostic` types. It is distinct from the completed
statement's `ReadResult`, which the input engine constructs through the read
plan.

On OK, `value` is a defined target carrier and `type` is its resolved
declaration. Real results also contain immutable `RealInfo`:

| Property | Meaning |
| --- | --- |
| `bits` | Exact uppercase binary32/binary64 representation. |
| `classification` | ZERO, SUBNORMAL, NORMAL, INFINITY or NAN. |
| `rounding` | Effective rounding policy. |
| `inexact` | The finite mathematical input differs from the returned value. |
| `overflow` | Target overflow during finite conversion. |
| `underflow` | An inexact zero/subnormal result; exact subnormals do not set it. |
| `deviation` | A measured processor exception, when one applies. |

These flags describe the conversion computation; they neither read nor change
host IEEE exception flags. Literal infinities and NaNs are classified without
claiming an inexact finite conversion. Signed zero is retained.

Malformed or out-of-range input produces ERROR, `UNDEFINED` and a bounded
diagnostic. No failed scalar value is usable. Diagnostics identify the expected
type, an optional destination path and a reason category. They invent no
source coordinate. The statement engine adds source context and invalidates the
effective read destinations according to the statement's condition.

Invalid Python arguments, incompatible descriptors and unverified profile
capabilities still raise API or unsupported-feature errors. They are not
reclassified as input data errors.

## Integer and logical conversion

Integer input is a signed ASCII digit string with destination-range checking.
Formatted I or integer G input applies the selected blank mode; an all-blank field assigns
zero. A list-directed null never reaches this layer and therefore remains
distinct from that assignment.

The implementation compares magnitudes against the profile bounds before
constructing an integer. Leading zeros and long invalid magnitudes do not
depend on Python's process-wide integer-string limit.

Logical input explicitly recognizes T or F, optionally preceded by a dot.
Formatted L/G skips leading ASCII spaces and ignores everything after that
initial T/F. It accepts `"T bad"` as true, but rejects a leading tab, `". T"`
and all-blank fields. List-directed conversion instead requires one complete
accepted token; it rejects `"T bad"`. Numeric strings, Python truth testing
and arbitrary Python values do not define logical input.

G dispatches according to the explicit destination family: integer as I,
logical as L, real as F/E and character as A. Digits and scale affect only
real G input. L requires a logical destination; D/ES/EN require real storage.

## Exact real conversion

Mantissa digits and the decimal exponent remain exact integers until target
rounding. E and D exponent letters do not select a destination kind; the
measured Q extension also retains the declared kind. Signed exponents without
an exponent letter are accepted. F/E/D/ES/EN and real G input apply implied
decimal digits only when the field has no decimal symbol. P scaling applies
only without an explicit exponent. Both adjustments occur exactly before
target rounding. DECIMAL=COMMA requires a comma;
it does not silently accept a period.

The backend forms an exact integer ratio, finds the target binary exponent
and rounds directly to its significand. It handles subnormals, exponent
carries and finite overflow before constructing a Python float from the final
bits. Binary32 values expand exactly into Python's binary64 carrier.

```python
token = "1.0000000596046447753906250000000000000000001"
result = convert_text(token, Real())
assert result.real.bits == "3F800001"
```

Rounding this token through a Python binary64 intermediate would produce the
other binary32 value. That intermediate is not used here.

The mathematical service `round_decimal(significand, exponent, destination, *,
rounding=RoundingMode.NEAREST, negative_zero=False, profile=None)` rounds the
exact value `significand * 10**exponent`. It implements NEAREST with ties to even,
COMPATIBLE with ties away from zero, UP, DOWN and ZERO for both supported real
models. PROCESSOR_DEFINED must be resolved before calling this backend.
The [Fortran rounding rules](https://j3-fortran.org/doc/year/23/23-007.pdf),
section 13.7.2.3.8, define these mode meanings.

## Measured GNU conversion policy

Measurements apply to the named GNU Fortran 15.1.0 Windows build under the
recorded flags and default floating environment. They do not establish
behavior for every compiler, CRT or floating-environment override.

The runtime exposes an immutable `ProcessorProfile.conversion_policy`.
It records the following observed behavior:

- All six requested I/O rounding modes use nearest-even on the tested input
  paths. Explicit directed/compatible modes are a measured deviation from
  their language semantics. `TextConverter.effective_rounding` and real
  result metadata report NEAREST; the requested context remains available.
- Large finite input can yield successful signed infinity. Tiny values can
  become signed zero without an ERROR condition.
- Signed infinities and canonical quiet NaNs are accepted. Payload syntax
  differs between list-directed and formatted input; payload contents are
  not preserved as NaN payload bits.
- The effective formatted decimal exponent has a magnitude limit of 9999,
  checked after scale and implied-digit adjustments, before accounting for
  digits following a decimal symbol. Thus `1E10000` with `.2` is accepted as
  overflow, whereas `1E-9999` with `.1` is an error. List-directed input permits
  much larger exponent strings.
- BZ removes leading/sign-adjacent spaces and turns remaining spaces into
  zeros before recognizing real special values. Padded `Inf ` or `NaN ` fields
  therefore fail with BZ, although they succeed with BN.
- Certain exact subnormal midpoints promote to the smallest normal value.
  All affected power-of-two boundaries are enumerated by storage model in
  the policy and independently checked by the reference catalogue.

The subnormal case is isolated from mathematical rounding. A text result
that applies it has `real.deviation == "subnormal-midpoint-promotion"`.
`round_decimal()` still returns the mathematically rounded subnormal.
Equivalent decimal spellings and nearby non-ties are tested, including
boundaries that do not promote. The finite table records measured processor
behavior; it is not an IEEE rule or a claim that all possible runtime defects
have been characterized.

Real kinds 4/8, integer/logical kinds 1/2/4/8/16 and character kind 1 have
implemented text conversion. `conversion_kinds(family)` reports this support,
separately from measured availability and declaration carriers. An unverified
processor build does not acquire these text policies by copying the kind
catalogue. `supported_operations` continues to describe complete typed read
engines and advertises list-directed, explicit-format and sequential unformatted input.

## Character conversion and engine boundaries

List-directed conversion retains the leftmost destination-length units and
pads the right side with spaces. A editing retains the rightmost destination
units when the field is wider; a narrower complete field is padded on the
right to the destination length. Character G has the same rules. Zero-length
destinations are supported.
No content normalization changes Latin-1 units, including NUL, CR, LF and FF.

The reference artifact also preserves observations belonging to input
engines: quoted FF-byte scanning and short internal-record PAD handling.
Those cases are classified as `list-lexing` and `record-padding`, rather
than scalar conversion. M5 replays the three list-lexing cases through its
scanner; M6 executes the six record-padding observations. They do not change conversion of
already decoded content or complete fields.

## Evidence and reproduction

The [case catalogue](../tests/reference/conversion_catalogue.py) states exact
model expectations and independently recorded processor exceptions.
The [frozen evidence](../tests/fixtures/reference/conversion.json) includes
inputs, contexts, scopes, classifications, expected and observed values,
compiler identity, flags, source/catalogue hashes and captured commands.

The probe uses fixed buffers under the named compilation flags. An A-editing
case verifies transport of all 256 character units. Values are printed only
after successful input, never by evaluating undefined destinations.

```powershell
python tools/probe_conversion.py --compiler gfortran --output-dir build/conversion-reference
python -m pytest tests --run-reference --fortran-compiler gfortran
```

The additional [format-family evidence](../tests/fixtures/reference/extended-formats.json)
checks L/D/ES/EN/G, exact scale factors, modes and effective exponent limits
through complete statements and following reads. Reproduce it with
`python tools/probe_extended_formats.py --compiler gfortran`.

The capture writes a candidate without replacing reviewed evidence. Ordinary
tests replay the frozen scalar cases with no compiler. The
[runnable example](../examples/target_conversion.py) demonstrates the public
functions. [Typed list-directed execution](reader.md) and
[explicit formats](formats.md) use these text policies. [Binary input](binary.md)
uses `BinaryConverter` and the same `ConversionResult` contract, decoding stored
bits without text rounding. Its `RealInfo.rounding` is `None`; binary NaNs use
`RealNaN` so their complete representation survives.
The GNU A-to-real extension composes character field sizing with this primitive
decoder; its metadata likewise describes storage without rounding.

The [policy binding contract](extensions.md#processor-policy-selection) applies
the same recorded-evidence checks to scalar text conversion and whole-statement
engines. `profile.policy_id` is None for an unverified capture. Editing semantic
measurements, runtime identity, environment, flags or adapter representation
cannot retain conversion support merely by preserving the compiler hash.
Exact mathematical real conversion remains available for supported declared
models without a processor text policy.

## Complex conversion

`TextConverter(Complex(...))` and `convert_text()` accept one complete isolated
list-directed pair. They compose two real conversions under the active decimal
and rounding policy and publish one `ComplexValue` only after both succeed.
Real edit contexts for a whole complex value are rejected; the formatted
executor applies its two edits separately. `round_decimal()` remains real-only.

`ConversionResult.complex` is optional `ComplexInfo(real, imag)`; scalar `.real`
remains None for a complex destination. Each component has independent exact
bits, rounding and flags. Errors publish UNDEFINED with neither metadata field;
`Diagnostic.component` can identify real/imag while its expected type/path
identify the complete destination. `BinaryConverter` decodes a complete complex
primitive using measured component layout, retaining exact `RealNaN` values.
See [the complex guide](complex.md) and [typed example](../examples/complex_reads.py).
