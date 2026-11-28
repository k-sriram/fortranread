# Formatted reader

`FortranReader` executes sequential advancing list-directed and explicitly
formatted READ statements.
It uses the shared destination types, read plans, source positioning,
conversion and result model. Normal use needs only Python 3.11 and its standard
library. [Explicit formats](formats.md) also accept reusable `Format` objects.
[Unformatted input](binary.md) uses the same facade with an explicit connection
form and `format=None`.

## Connections

```python
from fortranread import Character, FortranReader, Integer, Real

with FortranReader.internal("12 1D0 'sample title'") as reader:
    assert reader.read(Integer(), Real(8), Character(12)) == (12, 1.0, "sample title")
```

`FortranReader(path, *, profile=None, modes=None, form="formatted",
access="sequential", advancing=True)` opens an owned file. A path is read as
bytes, preserving the profile's Latin-1 character units and record boundaries.
Unsupported form/access/advancing requests fail before opening the path.

`FortranReader.from_stream(stream, *, profile=None, text_policy=None,
owned=False, modes=None, identity=None, form="formatted", access="sequential",
advancing=True)` attaches a binary stream, including
a nonseekable stream. Decoded text requires an explicit `TextStreamPolicy`
declaring Latin-1 and no newline translation. Ownership and positioning use
the [source-layer contracts](sources.md). Closing a borrowed reader leaves
its stream open; underlying buffering may have read ahead.

```python
from io import BytesIO, TextIOWrapper
from fortranread import FortranReader, Integer, TextStreamPolicy

stream = TextIOWrapper(BytesIO(b"1\r\n2\r\n"), encoding="latin-1", newline="")
with FortranReader.from_stream(stream, text_policy=TextStreamPolicy()) as reader:
    assert reader.read(Integer()) == (1,)
    assert reader.read(Integer()) == (2,)
assert not stream.closed
stream.close()
```

`FortranReader.internal(records, *, profile=None, modes=None, identity=None)`
snapshots a scalar string or an equal-length sequence of strings. Every
ordinary statement restarts at the first internal record, including after
EOF or an input error. Records are not split or silently resized. A Python
dependency abort requires explicit `resynchronize()` before reuse.

Read-only properties expose `profile`, `form`, `modes`, `identity`, `capabilities`,
`state` and `position`. `rewind()`, `backspace()`, `resynchronize()` and
`close()` delegate to the same source service used by other input engines.

## Statements and values

Each of these operations executes one statement:

| Operation | Return value |
| --- | --- |
| `read(*types, initial=None, format="*", decimal=None, blank=None, pad=None, rounding=None)` | Tuple of values; raises on an I/O condition. |
| `read_result(*types, initial=None, format="*", decimal=None, blank=None, pad=None, rounding=None)` | Detailed `ReadResult`, including I/O conditions. |
| `read_array(type, count=n, initial=None, format="*", decimal=None, blank=None, pad=None, rounding=None)` | Flat tuple of `n` homogeneous destinations. |
| `execute(plan, format="*", decimal=None, blank=None, pad=None, rounding=None)` | Detailed `ReadResult` preserving plan groups. |

Only library descriptor instances declare destinations. The supported kinds
are integer/logical 1/2/4/8/16, real/complex 4/8 and character 1. Counts exclude bool
and must be nonnegative. Initial values are already stored target values;
they must fit exactly and are never implicitly rounded or initialized.

The controls are `decimal`, `blank`, `pad` and `rounding`. Omission or `None`
inherits the connection's immutable `ConnectionModes`; a supplied control
applies to that statement alone. Case is normalized. Invalid controls fail
before source consumption. BLANK and PAD do not turn list-directed values into
fixed-width fields. The measured processor's real input policy applies to all
requested rounding modes; see [conversion](conversion.md).
Connection encoding is `UNKNOWN` or `DEFAULT`; UTF-8 character decoding is
not implemented. It is separate from a text stream's declared byte mapping.

`format="*"` selects list-directed input. A supported format string or `Format`
selects explicit formatting on a formatted connection. `format=None` selects
binary input on an unformatted connection. A form mismatch, unsupported edit
family, kind or profile raises `UnsupportedFeatureError` before consumption. Invalid
format syntax raises `ValueError` before consumption. Static declarations and initial capacities are checked throughout
a plan, including zero-trip and unentered groups. A dynamic count is evaluated
only when expansion reaches it.

## Scanning and statement boundaries

Destinations determine how a value is interpreted. Integer, real and logical
lexemes use the [target converter](conversion.md); character input accepts
delimited strings and permitted unquoted strings. Two consecutive matching
quotes inside a delimited value represent one quote. Quoted content continues
across physical records without inserting a newline, retaining any actual
record padding. Doubled quotes do not combine across a record boundary.

Spaces and tabs separate values. The active separator is comma in DECIMAL=POINT
and semicolon in DECIMAL=COMMA; in the latter mode comma is the real decimal
symbol. Inactive numeric separators are not permitted inside unquoted character
input. A separator after a value can appear at the start of the next record
without introducing a null; another separator creates a null.

`r*value` repeats a value, and `r*` repeats nulls. Repetitions stay within the
statement and are stored as a count rather than an expanded input array.
A null preserves a destination's supplied initial state, `UNCHANGED` or
`UNDEFINED`. Slash terminates the remaining input list and preserves its
initial state. Neither operation invents zero, false or blank values.

After completion, unused values and repetitions in the current record are
discarded. The next record is not fetched just to inspect unused input.
`read()` and `read_array(..., count=0)` still skip one record. Even an empty
input list can encounter EOF.

## Dependent input lists

```python
from fortranread import Field, FortranReader, Integer, ReadPlan, Real, Repeat

plan = ReadPlan(
    Field("count", Integer(), initial=2),
    Repeat("samples", Real(8), count=lambda values: max(0, values["count"])),
)
with FortranReader.internal(",1D0 2D0 ignored") as reader:
    result = reader.execute(plan)
assert result.values == (2, (1.0, 2.0))
assert [item.path for item in result.destinations] == [
    ("count",), ("samples", 0), ("samples", 1),
]
```

Nested groups expand in transfer order within that same statement. Known
initial counts retained by nulls remain available to later count callbacks.
Unavailable or undefined dependencies raise `ReadPlanError` with diagnostic
progress. Already consumed input is not rolled back; explicit recovery is
required. Callbacks cannot re-enter, close or reposition their reader.

Once slash or a condition has been encountered, an unentered callback is not
evaluated to construct the result. An unknown extent remains an aggregate
marker. A callback needed to select the next destination can run before the
scanner encounters that next value or slash. For example, a comma ending the
previous value does not establish the meaning of the following input.

## Results and recovery

`read_result()` and `execute()` return `OK`, `EOF` or `ERROR`. `read()` and
`read_array()` raise `EndOfFileError` or `InputError` carrying the identical
detailed outcome. Incorrect API calls, unsupported features and Python plan
failures raise directly. Nonadvancing EOR is deferred.

Each scalar records its destination path, resolved type, value, definition
and assignment state. Assigned real destinations also carry optional
`DestinationResult.real` metadata: exact bits, classification, effective
rounding, range/inexact flags and any measured conversion deviation. Retained
values do not acquire conversion metadata.

On EOF or input error, all effective destinations are `UNDEFINED`, including
those assigned earlier in the statement. No real metadata is published for
those invalid values. ERROR gives an indeterminate resulting position and
external readers require recovery. EOF leaves an external source after endfile;
the existing BACKSPACE/endfile and REWIND rules apply.

Diagnostics identify the destination, expected type and source where available.
The diagnostic position identifies the failure or offending lexeme; it is
distinct from the resulting file position. Excerpts are limited to 256 units.

## Verified processor policy and evidence

`profile.supported_operations` includes `"list-directed"` only for the named
verified build and measured model. `profile.list_directed_policy` records
processor behavior separately from language rules:

- Non-null repetitions require the same type and kind. Character lengths
  may differ; each repeated string is resized for its own destination.
  Null repetitions can span different types and kinds.
- Repeat counts range from 1 through 200,000,000.
- On an external record without a terminator, a final slash can request EOF
  lookahead. A bare final `r*` can likewise require more input.
- Internal LF/CR remain source units, but the list scanner treats them as
  whitespace outside quotes and omits them inside quotes. Internal byte 0xff
  terminates character input; once encountered, it also changes handling of
  a later unterminated quote in that statement. External 0xff remains data.

The [346-case catalogue](../tests/reference/list_cases.py) and
[frozen evidence](../tests/fixtures/reference/list-directed.json) capture both
the first statement and a following READ, using scalar/array internal files
and external files. Ordinary tests replay these through binary and decoded
text streams without a compiler. The three M4 `list-lexing` observations are
now executed by this scanner; the six record-padding observations are executed
by the [explicit-format engine](formats.md).

```powershell
python tools/probe_list_directed.py --compiler gfortran --output-dir build/list-reference
python -m pytest tests --run-reference --fortran-compiler gfortran
```

Capture writes a candidate artifact and never replaces reviewed evidence.
Compiler identity, flags, source/catalogue hashes and command records accompany
the observations. Successful oracle reads alone expose destination values.
The [runnable example](../examples/list_directed.py) exercises the public API.

## Complex destinations

`Complex(kind=None)` declares one value, returned as immutable
`ComplexValue(real, imag)`. List-directed input consumes a parenthesized pair;
explicit input consumes two real edits, including controls/reversion between
parts. Sequential binary input follows the verified component layout. Whole-value
nulls and slash retain initial state. Failure in either component invalidates
the complete destination and clears paired `.complex` metadata, with an optional
`Diagnostic.component` tag. See [complex input](complex.md) and the
[runnable typed example](../examples/complex_reads.py) for all three engines.
