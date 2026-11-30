# Formatted sources and record positioning

This page describes formatted record sources. [Unformatted sources](binary.md)
share the ownership, lifecycle and recovery contracts, with byte transfer and
logical-record framing in place of character records.

The source layer provides sequential advancing formatted records to input
engines. It preserves character units, record boundaries, logical positions
and connection ownership. It does not interpret list-directed tokens, format
descriptors, destination values or padding.

The [public reader](reader.md) uses this service for complete list-directed
statements and [explicit formats](formats.md). `record_count` reports the
immutable internal snapshot size; it is `None` for an external source whose
record count is unknown. `internal_scalar` preserves scalar/array internal
form; `record_length` reports its fixed length (zero for an empty array).
Both are `None` externally.

## Construction and lifetime

`FormattedSource.open(path, *, profile=None, modes=None)` opens a binary file
owned by the connection. Its context manager closes that file.
`FormattedSource.from_stream(stream, *, profile=None, text_policy=None,
owned=False, modes=None, identity=None)` attaches an existing external stream
and leaves it open by default. Supplying `owned=True` transfers close
responsibility after successful construction.
`FormattedSource.internal(records, *, profile=None, modes=None, identity=None)`
snapshots a scalar string or a sequence of equal-length strings as an internal
file.

Omitting the profile selects the packaged reference. An explicitly selected
profile must provide the implemented byte-preserving character model and
recognized external record conventions. Custom profiles with unverified
BACKSPACE representations do not acquire that capability simply by providing
a seekable stream.

An attached stream's current checkpoint defines the initial point of the
connected view. Record numbering starts at one there. REWIND returns to that
checkpoint, which need not be physical byte zero. Paths start at byte zero.
For a forward-only attachment, physical byte offsets are unavailable.

Internal scalar CR and LF characters are data. They do not split records.
Array records must already have equal lengths in Latin-1 units; no constructor
padding or truncation is performed. Empty scalar records, zero-length array
elements and empty arrays are distinct.

Connections expose immutable `profile`, `modes`, `identity` and
`capabilities` properties, together with the shared `ReaderState` snapshot.
The source form is formatted, access is sequential and transfer is advancing.
`ConnectionModes` holds decimal, blank, pad, rounding and encoding metadata.
The record layer stores these modes; input engines determine their application
and conversion support.

## External units and decoded text

Paths and binary streams preserve bytes. Latin-1 supplies a reversible string
view of each byte. UTF-8 byte sequences therefore remain multiple units.
LF, CRLF and lone CR terminate external records; an unterminated final record
is retained. A terminator at the end of the file does not create an extra
empty record.

Decoded text streams require an explicit `TextStreamPolicy()`. This certifies
a Latin-1 view and untranslated newlines. Known stream encodings are checked.
For an existing `TextIOWrapper`, Python's public API does not expose its
configured newline argument, so the policy is a caller assertion. Construct
the stream with `encoding="latin-1", newline=""`. StringIO also requires
the explicit policy. An unspecified mapping, a different codec or declared
newline translation is rejected before reading the attached stream.

Python documents both newline translation and the opaque nature of text
positions in its [I/O API](https://docs.python.org/3.11/library/io.html).
Source positioning saves exact tell results and passes them unchanged to seek.
It never increments, decrements or interprets a text cookie as a byte offset.

Custom external streams must provide blocking `read(size)` returning bytes,
or strings when a text policy is supplied. Nonblocking `None`, an invalid
unit type or an unrepresentable decoded character produces a source error.
No implicit Unicode re-encoding changes the input.

## Engine protocol

```python
from io import BytesIO
from fortranread import FormattedSource, IOCondition

with FormattedSource.from_stream(BytesIO(b"ABC\r\nDEF")) as source:
    source.begin()
    event = source.next_record()
    assert event.condition is IOCondition.OK
    assert event.record.text == "ABC"
    assert event.record.terminator == "\r\n"
    assert source.take(1) == "A"
    assert source.position.column == 2
    source.complete()  # Discards the remaining BC.
    source.begin()
    assert source.next_record().record.text == "DEF"
    source.complete()
```

`begin()` establishes a statement boundary and enters execution.
`next_record()` obtains one complete record, replacing any current record
and unused suffix. `take(count)` consumes at most that many available units
from the current record. It neither crosses a record nor invents padding.
Explicit-format field widths and virtual padding belong to the formatted engine.

`skip(count)` moves forward within the logical record.
`position_column(column)` selects a positive one-based logical column,
including an earlier buffered column or a virtual column beyond the suffix.
Neither changes the underlying stream position or performs arithmetic on a
text cookie. Both require an executing source with no pending condition.
They return no padding and cross no record. Virtual columns have no byte
offset or cookie. On internal files either can
position a boundary before acquisition; explicitly acquiring the actual
record with `next_record()` starts at column one. The engine reapplies any
desired position. External column positioning requires an acquired record.

`finish_internal_record(count=1)` ends that many logical internal records
without fetching the following record or checking its existence. No record
objects are fabricated. Scalar format controls use this operation; array
transitions instead acquire the next actual record and check their bounds.
`internal_endfile()` records a data-engine-detected internal EOF without
fetching other records. The named build's zero-length PAD=NO fields need this
distinction. Both operations require an executing internal source without a
pending condition, and remain unavailable on external connections.

A `SourceRecord` contains its index, text, terminator and start/after position
snapshots. `RecordEvent` describes a single acquisition using the shared
`IOCondition`, `FilePosition` and `Diagnostic` contracts. It contains a
record only on success. The input engine combines these events with the read
plan to produce the final `ReadResult`; an event is not a typed-read result.

`complete(condition=None)` returns the resulting position and leaves
execution. Omission acknowledges the most recent source condition. A later
engine can supply ERROR for a conversion failure. Completion cannot hide an
encountered EOF/error or invent an EOF that was never encountered.
Ordinary success discards the current record suffix. The explicit-format
engine can preserve a buffered suffix for the named processor's measured
end-of-record/backtab behavior; this does not read the underlying stream again. Completion without
record acquisition does not fetch a record: an engine must explicitly perform
the record effects of an empty input list or a control-only format.

After an acquisition condition, no more records can be requested in that
statement. EOR is rejected here because nonadvancing execution is deferred.
Underlying read/decoding failures become ERROR events with indeterminate
resulting positions and bounded diagnostic context.

## Positions and endfile

Logical record and column numbers are one-based. A known binary offset
identifies the backing byte corresponding to the logical cursor. Text cookies
are present only at recorded checkpoints; a mid-record text cursor can have
known logical coordinates with no seek cookie.

The attached stream may be physically ahead of this cursor: the source holds
the current record and at most one unit of CR lookahead. It does not retain
an unbounded record history. GNU's explicit-format padding/backtab behavior
can preserve that one record for the next read. The reported logical record
and column then identify the retained suffix; a binary offset is known when
its backing position is known, and a text cookie exists only at a saved
checkpoint. The next acquisition serves the buffered record at that column.
REWIND, resynchronization and close discard it; BACKSPACE respects its logical
position and still uses exact checkpoints. Reading the raw stream while attached bypasses
that state and is outside the connection contract. Closing a borrowed stream
connection leaves the stream open at its underlying read position, which can
include lookahead.

On external EOF the connection is after the endfile record. BACKSPACE first
moves before that endfile record, represented by `EndfileState.AT`; a read
there encounters EOF again. A second BACKSPACE reaches the preceding data
record under the selected representation. REWIND restores the initial point.
These endfile transitions follow the
[Fortran working draft](https://j3-fortran.org/doc/year/23/23-007r1.pdf),
sections 12.3.4.4 and 12.8.

A new read after endfile is not given a permanent synthetic EOF response.
The named processor diagnoses that prohibited operation as ERROR; the source
does so before another underlying read. Recovery then requires positioning.

The GNU reference accepts lone CR during forward input, but its formatted
BACKSPACE uses LF boundaries. Consequently a lone-CR extension file can return
to an earlier logical record than a caller would expect from forward traversal.
The adapter reproduces this measured behavior; it is not a portable language
rule. LF, CRLF and unterminated final records have separate trace cases in
the [source evidence](../tests/fixtures/reference/source-sequences.json).

BACKSPACE uses a forward rescan from the connection's origin with constant
checkpoint history. Its time grows with distance from that origin; it does not
build a record-offset index. Seekable binary and decoded text adapters use the
same policy with exact checkpoints.

## Recovery and external modification

An ordinary internal statement restarts at record one every time it begins,
including after an internal EOF or input error. It does not require an
external REWIND. A Python read-plan failure instead calls `abort()`, records
indeterminate position and requires explicit recovery even for an internal
source. No consumed input is rolled back.

`rewind()` is available on seekable external sources.
`backspace()` additionally requires a verified representation and a usable
known connection state. Internal sources provide neither Fortran positioning
statement. `resynchronize()` is an explicit library recovery operation: it
discards buffers and restores the connected view's initial point, or resets
an internal file. A nonseekable external source cannot do this; close it and
establish a new connection when the application has a valid starting state.

Capabilities are checked before an unavailable positioning operation consumes
or discards anything. A failed underlying seek leaves indeterminate position,
requires recovery and propagates its Python I/O exception. Positioning and
explicit close are forbidden during execution; context exit aborts active
execution before closing.

External reads, seeks and writes require a new connection or explicit
resynchronization. Seekable-stream movement is detected by comparing exact
cookies. Same-position writes to arbitrary streams cannot be detected
reliably; the caller must honor the exclusive-access contract and resynchronize
after modification. Resynchronization rereads from the initial point and
retains no old record data.

## Verification and scope

The [reference program](../tests/reference/programs/source_sequences.f90)
records seven LF/CRLF/CR variants, BACKSPACE and REWIND sequences, endfile
transitions, prohibited past-endfile input and internal restart after EOF and
error. It never evaluates undefined destinations to print an expected value.
Its A8 observations are used only for reference comparison, not as a library
conversion implementation.

Reproduce candidate evidence with:

```powershell
python tools/probe_sources.py --compiler gfortran --output-dir build/source-reference
python -m pytest tests --run-reference --fortran-compiler gfortran
```

The checked-in fixture retains compiler identity, flags, source hash, input
bytes, classifications and captured commands. The tool writes a candidate
artifact without replacing reviewed evidence. M1's original profile and
observations remain unchanged.

The [format-family sequences](../tests/fixtures/reference/extended-formats.json)
add forward-only and decoded-text left tabbing, padding/backtab suffix reuse,
following reads and BACKSPACE. Opaque-cookie regression tests prohibit cookie
arithmetic and ensure column positioning itself does not seek.

The [runnable example](../examples/record_sources.py) exercises the delivered
source API. [Target conversion](conversion.md) is implemented separately.
The [reader facade](reader.md), [format interpretation](formats.md) and
[binary record decoding](binary.md) build on these source contracts.

M11 adds native complex sequences and distinguishes GNU advancing discard
from record acquisition at a lone CR. When transfer has not already detected
EOR, completing a READ can discard through the next LF, including later
CR-delimited data. The shared engines apply this measured rule using buffered
units, without seeking or arithmetic on text cookies. Physical EOF encountered
only during that discard does not manufacture an EOF condition for the current
successful statement; the following acquisition detects it. Direct record
service acquisition/completion retains its documented logical-record protocol.
