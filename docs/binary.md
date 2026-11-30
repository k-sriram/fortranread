# Sequential unformatted input

`FortranReader` reads the verified processor's unformatted sequential records
using explicit destination declarations. The same plans, conditions,
destination states, exceptions and recovery rules apply to formatted input.
No compiler or third-party package is needed at runtime.

## Connection and statement forms

Open a path with `FortranReader(path, form="unformatted")`, or attach a binary
stream with `FortranReader.from_stream(stream, form="unformatted")`. Explicitly
select `format=None` for each unformatted read, array read or plan execution.
The default `format="*"` continues to mean list-directed input and is rejected
on an unformatted connection. A formatted connection likewise rejects `None`.
No extension, content inspection or omitted argument guesses the file form.

```python
from io import BytesIO
from fortranread import FortranReader, Integer, IOCondition

data = bytes.fromhex("0c0000000100000002000000030000000c00000004000000f9ffffff04000000")
with FortranReader.from_stream(BytesIO(data), form="unformatted") as reader:
    assert reader.read(Integer(), format=None) == (1,)
    assert reader.position.record == 2
    assert reader.read(Integer(), format=None) == (-7,)
    assert reader.read_result(Integer(), format=None).condition is IOCondition.EOF
    reader.rewind()
    assert reader.read_array(Integer(), count=3, format=None) == (1, 2, 3)
```

Paths are owned by the reader. Attached streams are borrowed unless
`owned=True`; their attachment checkpoint is the connected view's origin.
Forward-only streams support reads, including short byte chunks, but cannot
provide REWIND, BACKSPACE or resynchronization. Decoded text and text policies
are unavailable for unformatted input. Formatted connection modes and
statement controls such as PAD or ROUND are also rejected before consumption.
The connection's `form` is `"unformatted"` and `modes` is `None`.

Internal files remain formatted character records. Direct access, Fortran
stream access and nonadvancing input are outside the initial scope.

## Primitive values

The profile supports integer/logical kinds 1/2/4/8/16, real/complex kinds 4/8
and character kind 1. Kinds 10/16 for real/complex and kind 4 for character remain
unavailable because their exact value contracts are not implemented.
`profile.binary_kinds(family)` reports the implemented binary kinds.

Destinations determine the byte count and interpretation. Payloads contain no
library type tags and no implicit alignment is inserted between destinations.
Integer values use the measured signed representation; character values
preserve every byte, including NUL, CR, LF and 0xff, as Latin-1 units. Logical
input recognizes exactly the profile's canonical false/true representations.
Other logical bytes produce an `ERROR` diagnostic; they are never converted
by Python truth testing or treated as an unimplemented storage-association mode.

Binary input transfers stored representations without decimal conversion,
rounding, character padding or truncation. A character destination requesting
more bytes than its logical record supplies gets an error. A shorter request
is a partial read, after which the rest of that record is discarded.

`BinaryConverter(destination, *, profile=None)` performs standalone conversion of
one complete primitive. It accepts immutable `bytes` of exactly
`converter.byte_count`; wrong API types or lengths raise before conversion.
Its `ConversionResult` is the same scalar outcome used by the text converter.
Primitive representation failures are `ERROR` outcomes with bounded hex context.

## Exact real representations and NaNs

Finite values, signed zero, subnormals and infinities use lossless Python float
carriers. All binary NaNs use immutable `RealNaN` values so their sign,
signaling state and payload survive, including binary32 signaling NaNs that
would change during promotion to a Python float. This does not add a new
destination descriptor: use `Real()` or `Real(8)` as before.

```python
from fortranread import BinaryConverter, Real, RealNaN

result = BinaryConverter(Real()).convert(bytes.fromhex("0100807f"))
assert result.value == RealNaN("7F800001")
assert result.value.signaling and result.value.payload == 1
assert not result.value.negative
assert result.real.bits == "7F800001"
assert result.real.rounding is None
```

`RealNaN(bits)` accepts 8 or 16 hexadecimal digits describing a binary32 or
binary64 NaN, normalizes their case and rejects non-NaN representations.
`storage_bits`, `negative`, `signaling` and `payload` expose its representation.
Equality compares bits, not IEEE arithmetic equality. `as_float()` explicitly
converts to a Python float and can quiet a signaling NaN; retain the original
carrier when representation matters.

These values can supply exact initial state and appear in dependent-plan
contexts. Their storage width must match the declared real model. Text input
continues to return its existing Python float NaNs; a null or slash can retain
an explicitly supplied `RealNaN` unchanged.

Assigned binary real destinations have `RealInfo.rounding=None` and no
inexact, overflow, underflow or text-conversion deviation flags. This describes
a stored representation rather than a rounding computation. The bits and
classification are still available. Formatted/text metadata is unchanged.
EOF and input error remove real metadata together with invalid destination
values, including NaN carriers assigned earlier in that statement.

## Records, subrecords and completion

The named representation uses little-endian data and four-byte signed record
markers. A leading marker gives the subrecord payload length by its absolute
value; a negative leading value indicates another subrecord in the same
logical record. A negative trailing value indicates a preceding subrecord.
The [GNU runtime documentation](https://gcc.gnu.org/onlinedocs/gcc-15.1.0/gfortran.pdf)
describes this representation; the frozen compiler fixtures establish the
actual settings used here.

Subrecords are not independent read statements. A destination can span them,
including a split within a primitive value. Completion and BACKSPACE operate
on the entire logical record. Repetitions, mixed fields and nested plans
consume bytes in declared transfer order, with no automatic shape inference
or row-major reshape.

An empty effective input list, including a zero-size array, still consumes one
logical record. A zero-length character is an effective destination that
transfers zero bytes and still participates in that statement. Oversized
requests do not continue into the next logical record: they produce `ERROR`.
EOF and error make all effective destinations `UNDEFINED` and leave unentered
dependent groups unexpanded under the shared result contract.

Only one logical record is active at a time. The engine does not buffer an
entire record just to discard its unused suffix. Scalar reads buffer their
requested bytes; forward-only discard uses bounded blocks.

## Native framing behavior and damaged input

The profile follows measured GNU behavior rather than adding a strict framing
validator. Forward reads use leading lengths and skip trailing markers without
checking their values. Seekable completion can skip an absent or damaged
unused suffix and return success, even with a physical position beyond EOF.
The next read then encounters EOF. Missing requested payload and partial
leading markers instead produce errors. An error makes resulting position
indeterminate and requires recovery.

BACKSPACE uses trailing lengths and continuation signs. Damage that forward
input ignored can therefore prevent backward positioning. Failed positioning
leaves an indeterminate position and requires REWIND or a new connection.
The native [transfer implementation](https://github.com/gcc-mirror/gcc/blob/releases/gcc-15.1.0/libgfortran/io/transfer.c)
and the captured malformed-file observations support this distinction.

Forward-only streams must physically discard bytes and cannot seek over
missing input. EOF during discard returns `ERROR`; it does not repeat empty
reads indefinitely. An absent continuation header likewise terminates with
the encountered condition. These bounded failure paths are explicit safety
limits on damaged streams, not claims that every malformed native operation
has defined language behavior.

`profile.binary_policy` exposes the framing, skip and representation choices.
Byte order and marker width come from the verified profile; they are not
auto-detected. Big-endian and eight-byte-marker variants are not advertised.

## Positioning and source protocol

`FilePosition.record` numbers logical records from the connected origin.
Binary positions have `column=None`; a seekable stream exposes its physical
`byte_offset`, which includes markers. Forward-only connections retain known
logical positions and endfile state without inventing an absolute offset.
EOF, BACKSPACE before endfile, subsequent BACKSPACE across data, REWIND and
Python-abort recovery reuse the shared lifecycle rules.

`UnformattedSource.open()` and `from_stream()` supply the engine service.
Call `begin()`, `next_record()`, and `take(count)`; its `UnformattedEvent`
contains a condition, position, optional byte data and diagnostic. A successful
byte transfer also records its `start`, after any intervening framing bytes.
`finish_record()` performs the remaining logical-record effects and can
return an I/O condition. Only then does `complete()` publish an ordinary
successful statement boundary. `abort()` handles Python plan failures without
rollback. Owned/borrowed lifetime and exclusive stream-access rules match
the [formatted source service](sources.md).

## Evidence and reproduction

The [compiler program](../tests/reference/programs/binary.f90) writes 15
fixtures for each of three configurations: the baseline flags, and those flags
plus `-fmax-subrecord-length=8` or `-fmax-subrecord-length=3`. Both small limits
change payload subrecord sizes while retaining four-byte markers. Every file
is frozen as bytes/hex with a hash, compiler identity and generation flags.

The [79-case catalogue](../tests/reference/binary_cases.py) produces 175 native
sequences, including corrupted variants only under the baseline configuration.
Tests compare whole statements, subsequent reads and positioning, then repeat
valid prefixes on forward-only streams returning at most three bytes at a
time. Integer/logical kinds, exact real bits, all 256 character units, empty
and partial records, nested array order, dynamic counts, EOF and recovery are
covered. The original M1 default/chained bytes are reproduced exactly, and
earlier evidence remains unchanged.

```powershell
python tools/probe_binary.py --compiler gfortran --output-dir build/binary-reference
python -m pytest tests --run-reference --fortran-compiler gfortran
python examples/sequential_binary.py
```

Capture writes a candidate artifact and never replaces reviewed evidence.
Only successful native reads expose values; TRANSFER reports real/logical
storage bits without evaluating NaNs or noncanonical logical truth. There is
no public binary writer.

## Complex storage

Complex kinds 4/8 use the approved supplement's component kinds, widths and
real-then-imaginary order. Each component decodes through the same exact real
storage service, including independent NaN sign/signaling/payload bits and
signed zeros. One `ComplexValue` and paired `.complex` metadata are published
atomically; `.real` remains None. A requested component can cross chained
subrecords. Failure halfway through a value invalidates the whole destination
and earlier effective assignments; `Diagnostic.component` identifies its part.

The [complex corpus](../tests/fixtures/reference/complex.json) includes eighteen
native binary files across default/eight-/three-byte payload limits, mixed and
dependent plans, partial records and positioning/recovery. Five truncated
chained-record cases hang in the native runtime and are captured with a
three-second limit. The Python reader reports bounded requested-data failure;
no native condition or defined value is fabricated for a timeout. This extends
the existing distinction between valid framing and damaged-input limitations.
