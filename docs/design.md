# Fortran input reader design

fortranread is a Python library for executing Fortran-compatible input operations.
A read operation combines an input source, destination declarations and the
state of a file connection. Its result includes values, destination state and
the position from which the next operation proceeds.

This document specifies the library's behavioral and interface contract.
The [implementation plan](../PLANNING.md) and [compatibility documentation](compatibility.md)
record delivery status and verified capabilities. The [release policy](release-policy.md)
describes versioning, compatibility and support claims; the [migration guide](migration.md)
records adjustments from development snapshots. This specification describes
the supported 1.0 scope without declaring a final release.

## 1. Motivation

Python wrappers around scientific software often need to inspect input before
running a Fortran executable. They must interpret the input as the executable
does. Splitting lines and applying Python conversions can produce different
values, consume different records or lose the distinction between an assignment
and a variable left unchanged.

TLUSTY and SYNSPEC motivate this project and provide representative input
operations for prioritizing the first implementation. Their
[source inventory](phase1-source-audit.md) is a development planning resource.
The library provides general input operations that can be used by any Python
application.

## 2. Scope

The library interprets input according to a caller-supplied read operation.
It manages records and file position, converts data to declared Fortran types,
and reports the resulting values and I/O conditions.

The supported 1.0 scope covers sequential input:

| Area | Supported capability |
| --- | --- |
| Sources | External files, existing streams and internal character records. |
| List-directed input | Integer, real, complex, logical and character destinations; separators, repetitions, nulls and slash termination. |
| Explicit formats | A/Aw, I, L, F/E/D/ES/EN/G editing; P scaling, X/T/TL/TR positioning, colon, mode controls, finite repeats, nested groups, slash and reversion. |
| Unformatted input | Sequential records in the selected processor representation. |
| Destination lists | Scalars, mixed types, homogeneous arrays, nested repetitions and counts determined earlier in a read. |
| Positioning | Advancing reads, REWIND and BACKSPACE on sources supporting those operations. |
| State and conditions | Initial values, unchanged and undefined destinations, success, EOF and input errors. |
| Types | Explicit descriptors and the exact kinds supported by the selected reviewed processor profile. |

The interfaces also distinguish end-of-record, although nonadvancing input is a
later extension. Further extensions include namelist input,
additional edit descriptors and kinds, direct and stream access, and
nonadvancing operations. An unavailable operation produces an explicit
unsupported-feature error.

The library receives operation descriptions from Python. It does not interpret
Fortran source, execute a program's computations or infer destination
declarations from input text. Its responsibility ends with the read result and
the resulting input state.

## 3. Compatibility model

### 3.1 Observable behavior

For a supported operation, equivalent input, declarations, initial values and
connection state produce equivalent observable results:

- Values assigned to destinations.
- Destinations left unchanged and their resulting definition state.
- Numeric range, precision and rounding.
- Character padding, truncation and field consumption.
- Records consumed and subsequent file position.
- The I/O condition and the validity of resulting destinations.

A read is a state transition, rather than a conversion of an isolated string:

```text
(source state, connection modes, destination state, read description)
    -> (destination results, new source state, I/O condition)
```

Success does not imply that every destination was assigned. Failure does not
imply that the operation was rolled back.

### 3.2 Language rules and processor profiles

The language baseline is Fortran 2023 for the supported intrinsic input
operations. The input and formatting clauses of the public working draft
provide the semantic reference [1]. Feature support is defined by this
document's scope; selecting the baseline does not imply implementation of the
entire language.

A processor profile supplies the details that depend on a compiler and runtime.
It describes:

- Default kinds and the relationship between kind identifiers and types.
- Integer ranges and real representations.
- Character units, external encoding and record conventions.
- Default connection modes that the language leaves to the processor.
- The representation of sequential unformatted records.
- Supported extensions and target-specific condition details.

Kind identifiers are interpreted within a profile. They are not universal byte
counts. A profile explicitly declares its capabilities and extension policy;
unsupported combinations are rejected rather than approximated.

The reviewed profiles target GNU Fortran 15.1.0 on `x86_64-w64-mingw32` and
`x86_64-linux-gnu`. The Windows profile remains the default; the Linux profile
requires explicit selection on any Python host. Each published profile is
backed by recorded compiler probes and reference tests. Profile data are
available at runtime without invoking a compiler. The compiler is required
only for development and native verification. Python runtime portability and
native compiler agreement are separate claims.

`ProcessorProfile.load()` loads the packaged default profile. A profile can also
be loaded with `from_file(path)` or constructed from a mapping with
`from_dict(data)`. Loading validates the version, kind catalogue, models and
connection/representation metadata without invoking a compiler or following
provenance paths. Profile data are immutable; `to_dict()` returns a detached copy.

Measured availability, destination contracts and input-engine support are
separate capabilities. `available_kinds(family)` reports measured kinds;
`declaration_kinds(family)` reports kinds with an exact value carrier.
`conversion_kinds(family)` reports implemented text-conversion policies and
`conversion_policy` exposes the measured conversion choices and exceptions.
`supported_operations` reports implemented input operations. A usable
descriptor alone does not establish that an input engine supports its kind.
`binary_kinds(family)` reports implemented primitive binary decoding, and
`binary_policy` exposes the measured framing and representation choices.

`policy_id` identifies the reviewed library policy bound to the capture, or
is None for data-only profiles. Binding compares recorded build/runtime
identity, environment, flags, measured semantics and adapter representation.
It does not depend on the current Python host, profile display name or
provenance filesystem paths, and loading never invokes a compiler. Scalar
conversion and statement engines share this verification boundary. Further
native profiles require separately reviewed bindings; the
[policy extension contract](extensions.md#processor-policy-selection)
specifies their selection and evidence requirements.

### 3.3 Defined and indeterminate results

The result model preserves what the language guarantees. When an input error
makes destinations undefined, values observed before the error are diagnostic
observations, not valid destination results. When file position becomes
indeterminate, the reader reports that state instead of advertising a recovery
offset. EOF and EOR have their own destination and positioning rules [1,
section 12.11].

Processor observations are used to resolve documented processor choices and
extensions. They do not turn undefined behavior into a portable guarantee.

### 3.4 Public interface and compatibility policy

The [public API contract](api.md) defines the supported root exports and their
documented constructors, fields, methods and properties. Sources, scalar
converters and plan execution are supported composition services for engine
authors; parser nodes, stream adapters and internal execution functions are
not extension hooks. Python type objects do not become Fortran declarations.

Public interfaces carry annotations for their value/state unions, dependent
plans, stream protocols, controls and result metadata. Runtime validation still
enforces kind, exact representation, format, source and lifecycle constraints.
Strict consumer examples and invalid-call checks verify the typed boundary;
they do not replace behavioral or compiler-reference tests.

The [release policy](release-policy.md) preserves valid calls, return/state semantics,
identity markers, ownership and recovery after 1.0. Compatible additions belong
in minor releases; breaking changes are made in major releases. The [migration guide](migration.md) makes
development API adjustments explicit. The
final release qualification separately verifies the public surface and claimed
environments; API documentation alone does not establish runtime compatibility.

## 4. Sources, connections and records

### 4.1 Source construction

The source construction determines how input is interpreted:

| Constructor | Meaning |
| --- | --- |
| `FortranReader(path, *, profile=..., form="formatted")` | Open an external file owned by the reader. |
| `FortranReader.from_stream(stream, *, profile=..., form=...)` | Attach to an existing external stream. |
| `FortranReader.internal(records, *, profile=...)` | Use fixed-length character data as an internal file. |

An external stream in memory retains external-file semantics. It is distinct
from an internal character file.

The source layer implements these lifetimes through `FormattedSource.open()`,
`from_stream()` and `internal()`. An attached stream's current checkpoint
defines the initial point of its connected view; logical records are numbered
from one there. Paths begin at physical byte zero.

An internally opened file is closed when the reader leaves its context or
`close()` is called. An attached stream remains open by default; ownership can
be transferred explicitly. Closing a reader prevents further reads through it.

A connection stores the file form, access method, applicable decimal, blank,
padding and rounding modes, and the source's positioning capabilities.
Statement-level overrides apply to that operation without silently changing
connection defaults. Initially, access is sequential and reads are advancing;
the connection model retains these properties so later access modes fit the
same operation model.

### 4.2 External records

Formatted external input is a sequence of records. Record boundaries are
preserved independently of the parser's current position within a record.
The record layer retains both the logical character position and any source
offset needed for supported positioning operations.

For example, given:

```text
1 2
3 4 5 6
7 8 9
```

one advancing list-directed read of three integers returns `(1, 2, 3)`.
The next read of two integers returns `(7, 8)`: the unused suffix of the second
record was discarded when the first statement completed.

Blank records, records with no final newline, reads spanning records and an
empty input list are represented explicitly. Completion of a statement is
handled by the input executor, including any remaining format-control actions;
it is not implemented as a blanket call to Python's `readline()`.

### 4.3 Internal records

An internal scalar character object is one record. A sequence of character
objects represents an internal array file, with equal record lengths and
Fortran element order. A newline inside a scalar character object does not
automatically create another internal record.

Every internal data-transfer operation starts at the beginning of the internal
file. Reusing an internal reader for another read therefore restarts the
operation; it does not continue an external-style cursor [1, section 12.4].

The constructor validates record lengths and character representation. It does
not silently pad, truncate or split supplied records to make them fit.

### 4.4 Positioning and source capabilities

`rewind()` and `backspace()` operate on Fortran records and endfile state.
They do not expose a byte-seek operation as an equivalent record operation.

Forward reads do not require a seekable source. Repositioning requires the
relevant source capability. The library does not buffer an unbounded history
merely to make a nonseekable stream appear seekable.

Buffered input belongs to the reader while it is attached. External changes to
the underlying stream require a new or explicitly resynchronized connection;
they must not be hidden behind stale buffered records.

The caller grants exclusive access while a stream is attached. Movement of a
seekable stream is detected using exact checkpoint comparison; same-position
modification cannot be detected reliably for arbitrary streams. Explicit
`resynchronize()` discards buffered state and restores the connected view's
initial point. A nonseekable external connection cannot provide this recovery.
Closing a borrowed connection leaves the stream open at its underlying
position, which can include buffered lookahead.

The reference profile's forward input accepts lone CR as a record separator,
while its formatted BACKSPACE searches LF boundaries. That extension therefore
has distinct forward and backward traversal behavior. The profile's measured
positioning convention applies; it is not a universal language guarantee.
LF and CRLF records retain their ordinary record positioning behavior.

### 4.5 Record-source protocol

`FormattedSource` is an input-engine service, separate from the reader facade.
An engine calls `begin()`, obtains `RecordEvent` objects with
`next_record()`, consumes actual character units with `take(count)` and
ends the statement with `complete(condition)`. Records preserve text,
terminators and exact start/after checkpoints. Events reuse the shared
condition, diagnostic and position types. They contain no destination values.
The engine combines them with the read plan to construct the final result.
`record_count` exposes an internal file's immutable snapshot size; external
sources report `None` rather than scanning ahead to count records.
The source also retains scalar versus array internal form and the fixed
record length; format controls can depend on that distinction.

Record acquisition replaces any current record suffix. Completion discards
the remaining suffix but fetches no additional record on its own. A profile
may require one buffered suffix to survive an explicit-format padded backtab;
its logical position is then retained for the next acquisition, without a
seek or an unbounded record history. An empty
input list or a format-control action must request its record effects
explicitly. Unit consumption neither pads nor crosses a record.

Internal `begin()` establishes the mandated initial position after ordinary
completion, EOF or input error. A Python plan abort calls `abort()` instead
and requires explicit recovery, including for internal files. External
EOF leaves the connection after endfile; BACKSPACE moves before endfile
before another BACKSPACE can cross a data record.

Repositioning is checked against `SourceCapabilities` before consuming
input. BACKSPACE uses bounded checkpoint history and may rescan from the
initial point. Text cookies are passed back unchanged, and no arithmetic
interprets them as byte offsets. An unsupported positioning request consumes
nothing; a failing underlying seek makes position indeterminate.

## 5. Destination types and values

### 5.1 Type descriptors

Callers declare destinations using immutable library-defined descriptors:

| Descriptor | Meaning |
| --- | --- |
| `Integer()` | The profile's default integer kind. |
| `Integer(kind=k)` | Integer kind `k` in the selected profile. |
| `Real()` | The profile's default real kind. |
| `Real(kind=k)` | Real kind `k` in the selected profile. |
| `DoublePrecision()` | The profile's double-precision real type. |
| `Complex(kind=k)` | Complex kind `k`, with measured real component kind/layout; omission selects the measured default. |
| `Logical(kind=k)` | Logical kind `k`; omission selects the default. |
| `Character(length=n, kind=k)` | A fixed-length character destination; omission of kind selects the default. |

Python type objects are not accepted as destination declarations. Invalid
descriptor objects, lengths and unsupported kinds are detected before input is
consumed.

A character destination's length is independent of the input field width.
A real destination's kind is independent of the exponent letter appearing in
its input. Declarations, rather than inferred token types, determine conversion.

### 5.2 Returned values

The public value carriers are Python integers, booleans and strings, and Python
floats where they represent the converted target real value without loss.
Integer range checks and real rounding occur before selecting the returned
carrier. A Python float carrying a binary32 value does not change that
destination into binary64.

Binary NaNs use the immutable `RealNaN` carrier, preserving their sign,
signaling state and payload without floating-point evaluation. It is a value
carrier; destinations continue to be declared with `Real`. Explicit conversion
to a Python float may quiet a signaling NaN and is therefore caller-controlled.

A kind is supported only when its range, representation and conversion can be
preserved by the implementation. Wider kinds require a suitable exact value
carrier and conversion backend before the profile advertises support.

Character lengths are measured in the profile's Fortran character units.
A source adapter must preserve those units; Python Unicode length or a text
stream's newline translation cannot be assumed equivalent. The profile defines
the mapping between stored characters and returned strings.

### 5.3 Initial and resulting state

Initial values are optional. For a simple read they are supplied in destination
order:

```python
from fortranread import FortranReader, Integer, ProcessorProfile

profile = ProcessorProfile.load()
with FortranReader.internal("1,,3", profile=profile) as reader:
    values = reader.read(
        Integer(), Integer(), Integer(),
        initial=(0, 20, 0),
    )
assert values == (1, 20, 3)
```

Initial values are checked against their destination declarations. The library
does not provide implicit zero, false or blank initialization.

An initial value represents an already stored Fortran value. Validation does
not apply assignment conversion: an integer must fit its declared range, a
logical must be a Python boolean and a character string must have exactly the
declared length in the supported character mapping. A real must be exactly
representable in the target model. For example, Python's binary64 `0.1` is not
an exact binary32 initial value; an explicitly supplied binary32 value expanded
losslessly into a Python float is valid. Input conversion, including rounding,
padding and truncation, belongs to the selected input operation.

The result distinguishes three definition states:

| Definition state | Meaning | Public value |
| --- | --- | --- |
| Defined | A usable value was assigned or retained. | The converted or retained value. |
| Unspecified initial state | No assignment occurred and the caller supplied no prior state. | `UNCHANGED`. |
| Undefined | The initial state was explicitly undefined or the I/O rules made it undefined. | `UNDEFINED`. |

Assignment is tracked separately from definition state. A retained known value
and a newly assigned equal value are distinguishable. A null or slash does not
make an initially undefined destination defined.

### 5.4 Complex contract

The [complex specification](extensions.md#complex-declaration-and-value-contract)
defines the complex destination family. `Complex(kind=None)` resolves
an explicitly measured component-kind/layout relationship. Its defined carrier
is immutable `ComplexValue(real, imag)`, with float or exact `RealNaN`
components, and representation metadata is a pair of `RealInfo` objects.
Signed zeros and NaN representations survive independently. The whole complex
value has one destination path and atomic public assignment; no partial value
is published if either component fails.

The extension adds optional complex metadata without changing existing scalar
real metadata or positional fields. Explicit input composes two real edits,
list-directed input consumes one parenthesized pair, and binary input follows
the verified component storage order. The extension document specifies initial
values, converter boundaries, colon/reversion between components and evidence
requirements. The [complex guide](complex.md) records the implemented boundary
and its measured processor behavior.

## 6. Read operations and public results

### 6.1 Simple reads

Each call represents one complete read statement:

```python
from pathlib import Path
from tempfile import TemporaryDirectory
from fortranread import Character, FortranReader, Integer, Logical, Real

with TemporaryDirectory() as directory:
    path = Path(directory) / "input.dat"
    path.write_bytes(b"7 1.25\nT\nExample model\n")
    with FortranReader(path) as reader:
        identifier, scale = reader.read(Integer(), Real(kind=8))
        enabled, = reader.read(Logical())
        title, = reader.read(Character(length=80), format="(A)")
assert (identifier, scale, enabled, title) == (7, 1.25, True, "Example model".ljust(80))
```

The `format` argument selects interpretation:

| Value | Interpretation |
| --- | --- |
| `"*"`, the default | List-directed input. |
| A format string such as `"(I4,F12.5)"` | Explicitly formatted input. |
| An immutable `Format("(I4,F12.5)")` | A parsed format reusable across statements and readers. |
| `None` | Unformatted input on a suitable external connection. |

The optional `initial` sequence supplies prior destination values. The
`decimal`, `blank`, `pad` and `rounding` keywords override applicable modes for
the statement; omission inherits the connection's mode. The input engine
applies each mode according to the chosen input style. Invalid controls and
unsupported modes are detected before transfer.

`reader.read()` has an empty input list. It still executes the corresponding
statement and its record effects. It is not a Python no-op.

`read_array(type, count=n, ...)` is a convenience operation for one read of a
homogeneous scalar sequence. It returns a flat tuple in transfer order. Shape
interpretation remains explicit: a caller reading a multidimensional Fortran
array uses Fortran element order, rather than an implicit row-major reshape.
NumPy adapters can be added without becoming a core dependency.

### 6.2 Detailed results and exceptions

`read_result()` accepts the same simple-read arguments and returns a
`ReadResult`. `read()` uses the same engine and returns its values on success;
on an I/O condition it raises an exception carrying that result.

| Result field | Meaning |
| --- | --- |
| `condition` | `OK`, `EOF`, `EOR` or `ERROR`. |
| `values` | Ordered values with `UNCHANGED` or `UNDEFINED` where applicable. |
| `destinations` | Per-scalar definition and assignment states, identified by destination path. |
| `position` | Resulting logical position and whether it is known or indeterminate. |
| `diagnostic` | Condition details and bounded source context, when present. |

The simple value tuple follows destination order. A repeated group contributes
a tuple of its iterations, preserving the shape of the read plan; destination
paths identify the individual scalar transfers within that structure.

`IOCondition`, `DefinitionState` and `AssignmentState` are separate enums.
Assignment is `ASSIGNED`, `UNCHANGED` or `INDETERMINATE`; the last state
expresses that a condition prevents a valid assignment conclusion.
`ReadResult.items` is an immutable tree of `DestinationResult` and
`GroupResult` objects. Its `values` and depth-first `destinations` properties
are derived from that tree. `raise_for_condition()` raises the corresponding
I/O exception with the same result.

An assigned real destination can carry `DestinationResult.real`, containing
the exact representation, classification, effective rounding, conversion
flags and measured deviations. It must agree with the stored target value.
Retained or undefined destinations do not carry conversion metadata.

A group whose extent was not established before I/O terminated is represented
by its applicable state marker. Its dependency is not evaluated after the
condition, and the result does not invent individual scalar destinations for
an unknown extent. Assignment history after a condition is diagnostic; the
definition state determines whether a destination value is usable.

`EndOfFileError`, `EndOfRecordError` and `InputError` derive from
`FortranReadError`, whose `result` attribute contains the detailed outcome.
A caller reproducing condition-based control flow uses `read_result()` and
examines `condition`.

The detailed interface returns Fortran I/O conditions without raising them.
Incorrect Python API use and unsupported features still raise library errors.
Numeric IOSTAT codes and exact runtime message text are not portable result
fields; target-specific details belong to the selected profile's diagnostics.

### 6.3 Dependent input lists

The destination sequence can depend on a value read earlier in the same
statement:

```fortran
READ(unit,*) N, (X(I), I=1,N)
```

The equivalent operation must retain one statement boundary. The library
represents it as a read plan:

```python
from typing import cast
from fortranread import Field, FortranReader, Integer, ReadPlan, Real, Repeat

plan = ReadPlan(
    Field("count", Integer()),
    Repeat(
        "samples",
        Real(kind=8),
        count=lambda values: max(0, cast(int, values["count"])),
    ),
)
with FortranReader.internal("2 1.25 2.5") as reader:
    result = reader.execute(plan)
assert result.values == (2, (1.25, 2.5))
```

`execute(plan, format="*")` returns a `ReadResult`. Its successful `values` are
`(count, samples)`, with `samples` a tuple. The nonnegative count in this
example models the zero-trip case when the upper bound is less than one.

A plan consists of fields and repeated types or groups. Nested repeats express
nested input lists and mixed-type groups. Counts are fixed integers or Python
functions evaluated against defined earlier field values. Each repeat expands
in transfer order. No Fortran expression evaluation is required.

Named fields can supply initial values. A count retained by a null input can
therefore remain usable. A dependency cannot read an unspecified or undefined
value. Such an access raises `ReadPlanError`; it does not invent a count
or convert that error into a Fortran EOF or ERR condition.

The static structure and supported types are checked before the operation.
A dependency failure after transfer begins leaves an aborted operation, with
progress available for diagnosis. The reader requires explicit recovery before
another operation; it does not roll back consumed input.

`Field(name, type, initial=UNCHANGED)` declares one named scalar.
`Repeat(name, body, count, initial=...)` accepts a destination descriptor or
another `ReadPlan` as its body. Names are unique Python identifiers within
each plan. Scalar paths append the field name; repeats append the group name
and a zero-based iteration index. A mixed group appends its member names.
For example, `("rows", 1, "samples", 0)` identifies the first sample in the
second row. `ReadPlan.from_types(*types, initial=None)` normalizes a flat list
with generated names `_0`, `_1`, and so on.

A repeated body's field defaults apply unless the repeat supplies overriding
initial state. A repeat accepts a state marker or a sequence of iteration
values; a mixed iteration supplies values in member order, recursively.
Sequences are frozen and all supplied values are checked before transfer.
A sequence provides capacity for the effective repeat count; unused capacity
is excluded from the result. An insufficient fixed capacity is a static error.
An insufficient dependent capacity raises `ReadPlanError` when the count is
established.

Count callbacks receive an immutable `ReadContext` snapshot. It exposes only
defined earlier names in the nearest enclosing scope. Local names shadow outer
names even before becoming available. A completed earlier group is available
as a tuple only if all its values are defined. Counts must be nonnegative
Python integers, excluding booleans. Callback exceptions become
`ReadPlanError` with diagnostic progress; each entered callback is evaluated
once. Validation and result construction never invoke callbacks.

### 6.4 Transfer protocol

`plan.validate(profile)` performs static validation.
`plan.start(profile)` returns a single-use `PlanExecution` for input engines.
It consumes no source data. Each call to `next_destination()` returns a
`PendingDestination` with a resolved type, path and initial state, or `None`
after expansion is exhausted. The engine calls `assign(value)` with an already
converted target value, or `retain()` for a null, before requesting another
destination. A count callback cannot re-enter its execution.

`finish(condition=IOCondition.OK, *, position=None, diagnostic=None,
terminated=False)` constructs the result
without further expansion. Ordinary success requires exhaustion.
`finish(terminated=True)` represents early successful termination, retaining
initial state for the remaining known destinations. EOF and input errors
make all effective destinations undefined, including earlier transfers.
Statically known or already established extents retain their result shape.
Unentered dependent groups use aggregate markers and contribute no invented
scalar paths. The `progress` snapshot preserves observations and established
extents for diagnosis only. A failed dependency aborts the execution; it cannot
be continued or finalized as an I/O result.

The EOR condition and exception are part of the result vocabulary. Automatic
EOR finalization requires the deferred nonadvancing semantics and is rejected
by this advancing transfer protocol.

## 7. Input interpretation

### 7.1 List-directed input

The parser consumes input with knowledge of the next destination. Its state
includes separators, repeat counts, character delimiters and statement
termination. A reusable scanner supplies lexical primitives without assigning
a universal Python type to every token.

Supported syntax includes applicable whitespace and comma separators,
repetitions such as `5*1.0`, repeated nulls such as `3*`, adjacent separators,
slash termination, numeric exponents, logical forms and character values.
Character parsing handles quoted values, permitted unquoted values, doubled
delimiters, embedded separators and continuation across records.

A repetition is retained only within its statement. Nulls preserve destination
state. Slash terminates assignment to the remaining list while the statement
still performs its required record completion. Decimal and separator modes
come from the connection and statement controls.

The parser does not apply conventions from other text formats, such as
treating arbitrary comment prefixes or escape sequences as valid input.
Extensions are accepted only through the profile's declared policy.

The named processor's list-directed policy specifies a repeat-count limit
and requires a non-null repeated value to keep the same destination type
and kind. Character lengths may differ and null repetitions may span types.
Scanner-specific character and EOF behavior is measured separately from
the record adapter's preservation of character units.

### 7.2 Explicitly formatted input

A format parser produces a reusable representation of data and control edit
descriptors. The formatted executor combines that representation with the
destination sequence and record state.

The executor owns repetition, nested groups, field widths, positioning, record
transitions and format reversion. Reversion resumes the appropriate format
group when destinations remain; it cannot be replaced by repeatedly parsing
the first record.

Data editing delegates numeric and character conversion to the same target
conversion layer used by other input engines. Control editing updates the
operation's modes and cursor. I requires integer destinations, L requires
logical destinations, and F/E/D/ES/EN require real destinations. G dispatches
to integer, real, logical or character conversion from the declared type;
complex destinations consume two real component edits. Digits and scale
affect only real G components. P scales exact real input only
when no explicit exponent appears, before target rounding. T/TL/TR move
within a buffered record without seeking, and colon terminates format control
once the effective input list is exhausted. Trailing controls that remain effective after the
last destination are executed before statement completion.

The named GNU profile includes legacy A input into supported real storage.
Field sizing uses the real's storage byte count in place of character length,
then primitive decoding preserves the resulting bits without numeric parsing
or rounding. `RealNaN` preserves exact NaN representations. Other noncharacter
A destinations and general storage association remain outside this contract.

For a six-character destination and input beginning `ABCDEFGHIJKLM`:

| Operation | Result |
| --- | --- |
| List-directed character input | `"ABCDEF"` |
| `(A)` | `"ABCDEF"` |
| `(A13)` | `"HIJKLM"` |
| `(A3)` | `"ABC   "` |

The result illustrates why destination length, field width and record
consumption are separate properties. A field wider than its destination is
still consumed at its full width [1, sections 13.7.4 and 13.10.3].

The format-parser boundary permits use of an existing parsing component, but
record state, destination conversion and result semantics remain owned by the
library.

`Format(specification)` validates a parenthesized input specification and
retains finite repeats and nested groups without expanding them. Invalid
syntax and unsupported families fail before source consumption. Scale, blank,
decimal and round controls apply to that statement and persist across
reversion. A type/edit mismatch is a formatted I/O error. A complex destination keeps
one pending path while its two real component edits, intervening controls and
reversion execute; it becomes assigned only when both components succeed. A editing supports
character destinations and the named GNU profile's real-storage extension
described above; other noncharacter A destinations remain outside the contract.

The source service provides forward/backward logical column positioning
without fabricating bytes or seeking the underlying stream, internal record completion without acquiring a following record, and
engine-detected internal EOF. The format engine distinguishes virtual fields
from actual source records and applies the selected profile's scalar/array
exhaustion and short-field policies.

### 7.3 Sequential unformatted input

The unformatted engine decodes logical records using the processor profile's
record framing, byte order and primitive type representations. It operates on
typed fields and arrays supplied by the caller.

The connection explicitly selects `form="unformatted"`; each statement selects
`format=None`. Formatted connection modes and statement controls do not apply.
The engine uses `UnformattedSource` for byte transfer, logical-record completion
and positioning, and `BinaryConverter` for primitive decoding. It shares the
destination plan, statement lifecycle and result model with formatted input.

Reading fewer values than a record contains consumes the record as required
by the operation; unread payload does not become input to the next statement.
A request exceeding a record's available data follows the applicable input
error rules.

The engine distinguishes logical records from physical subrecords. A logical
record split across several subrecords is still one record for read completion
and BACKSPACE. GNU's framing is documented separately from the language's
abstract record model [2].

Framing checks follow the selected processor's observable behavior. In the
verified GNU profile, forward reads skip trailing markers without validating
them, and seekable completion can skip a missing unused suffix. Requested
payload and partial leading markers still produce the applicable error.
BACKSPACE instead uses trailing markers. Forward-only skips use bounded
reads and terminate on missing bytes rather than retrying empty reads forever.
The binary API documents these damaged-input limits and their evidence.

Binary decoding does not infer destination types from the payload and does not
require emulation of general Fortran storage association or memory layout.

## 8. Conversion

Conversion is performed for the declared target type before exposing a Python
value. The conversion layer is independent of record management.

Integer conversion parses the accepted input form and checks the profile's
representable range. Real conversion interprets the significand and exponent
without first rounding to an unrelated intermediate real type. Text input
targeting a binary floating-point model rounds its exact decimal representation
using the active input policy. Unformatted input decodes stored bits directly
and performs no decimal conversion or rounding.

This order avoids relying on a Python float conversion followed by narrowing
as the definition of target rounding. The conversion backend supplies target
classification and representation information for verification.

Overflow, underflow, signed zero and special real values follow the supported
language rules and declared processor behavior. A Python exception from a
conversion primitive is translated into the applicable I/O condition; it is
not itself the public condition model.

Logical conversion follows accepted Fortran input forms rather than Python
truth testing. Character conversion preserves spaces and applies the selected
input operation's padding and truncation rules. It does not normalize strings
or strip their delimiters' contents.

### 8.1 Scalar conversion context and outcomes

`TextConverter(destination, *, profile=None, context=None)` prepares a resolved
destination and validates static conversion controls. Its `convert(text)`
method converts one isolated input value. `convert_text()` is the equivalent
prepare-and-convert convenience function. Destinations are library descriptor
instances or already resolved types, never Python type objects.

`ConversionContext` identifies LIST, I, L, F, E, D, ES, EN, G or A input and
the applicable width, implied decimal digits, signed scale factor, decimal
symbol, blank and rounding controls.
Numeric/logical list input is one complete lexeme. Character list input is
already decoded content. A formatted input is one complete field of its
declared width. Record padding and source exhaustion require engine context
and are resolved before this scalar conversion.

`ConversionResult` uses the shared OK/ERROR conditions and diagnostics.
Success has a defined target value; failure has `UNDEFINED` and no usable
representation. It is a scalar outcome, not a completed read statement.
The engine combines it with the plan's destination and assignment state to
construct a `ReadResult`. A scalar diagnostic supplies no invented source
position.

Real conversion records exact bits, classification, effective rounding,
inexact/overflow/underflow information and any applied processor deviation.
These describe the computation, not the host's floating-exception flags.
For unformatted real input and legacy A-to-real storage transfer, `rounding`
is `None` and computation flags are absent: the bits and classification
describe the stored representation.

### 8.2 Mathematical rounding and measured input policy

`round_decimal(significand, exponent, destination, *,
rounding=RoundingMode.NEAREST, negative_zero=False, profile=None)` is a pure
mathematical service for the exact value `significand * 10**exponent`.
It implements nearest-even, compatible ties away from zero, upward, downward
and toward-zero rounding for the supported real representations. It does not
apply processor input-parser defects or accept an unresolved
PROCESSOR_DEFINED mode.

Text input resolves its requested rounding through the selected profile.
The reference build's measured input paths use nearest-even for every tested
ROUND request, accept finite overflow as signed infinity and have enumerated
subnormal midpoint exceptions. The runtime policy keeps those observations
separate from the mathematical service. A text result applying a midpoint
exception identifies it in its deviation metadata. Equivalent input spellings
and nearby non-ties constrain the measured exception policy.

The original processor evidence remains a frozen capture. Current conversion
capabilities and policy are supplied by the implementation and backed by
separate reference artifacts. Validation of custom data does not establish a
new verified processor policy.

## 9. Execution architecture

The facade normalizes a read request into an input-list plan, selects an input
engine and returns the engine's result. Source state and conversion are shared
services, so different input styles cannot acquire inconsistent file or type
semantics.

```mermaid
flowchart LR
    S["Input source"] --> R["Records and position"]
    R --> E["Read executor"]
    D["Destination plan"] --> E
    P["Processor profile"] --> E
    E --> C["Target conversion"]
    P --> C
    C --> O["Read result"]
    E --> O
```

| Component | Responsibility |
| --- | --- |
| Reader facade | Public construction, lifecycle, request normalization and convenience exceptions. |
| Source and record layer | Record access, character units, source capabilities and physical offsets. |
| Position state | Logical cursor, endfile state, repositioning and position validity. |
| Destination plan | Declarations, initial state, ordered expansion and dependencies. |
| Input engines | List-directed parsing, format execution or unformatted record decoding. |
| Conversion layer | Kind-specific conversion, range, rounding and character rules. |
| Result model | Values, definition state, conditions and diagnostics. |
| Processor profile | Declared processor-dependent behavior and capabilities. |

These components define ownership boundaries; they do not require a separate
public class or extensibility framework for every responsibility.

An operation proceeds through five stages:

1. Validate the static request, resolve descriptors and parse any format.
2. Establish the statement's starting state, including internal-file restart.
3. Expand destinations in order, obtain input and perform target conversion.
4. Execute the required statement-completion actions or condition handling.
5. Publish destination state, resulting position and the I/O condition.

All public read interfaces use this path. A detailed result and an exception
are two presentations of the same completed operation, not separate parsers.

## 10. Failure, recovery and diagnostics

Static Python API errors are reported before consuming input. A supported
Fortran operation that encounters an input or connection error produces an I/O
result. An unsupported operation is identified as a library capability error
rather than simulated with different semantics.

An invalid descriptor argument raises `TypeError` or `ValueError`.
`UnsupportedFeatureError` identifies an unavailable operation, kind, mode or
source capability. `ReaderStateError` identifies an operation forbidden by the
reader lifecycle. `ReadPlanError` identifies an invalid plan or a dependency
that cannot be evaluated; its `progress` attribute holds diagnostic transfer
information when execution had already begun.

Once transfer has started, input consumption and destination progress are not
transactional. On an I/O condition, the executor applies the definition and
position rules for that condition before producing the result. It does not
expose earlier observed assignments as defined values when those rules
invalidate them.

A reader's lifecycle distinguishes ready, executing, recovery-required and
closed states. A ready reader may also be positioned at or after endfile;
endfile position is not equivalent to closing the reader. A legal explicit
positioning operation can restore a usable position. Recovery is unavailable
when the source lacks the required capability.

EOF is not converted into a permanent synthetic response for all subsequent
reads. Each request is evaluated from the resulting endfile and connection
state, subject to the selected language and processor rules.

Diagnostics contain the source identity, logical record and character position
when known, expected destination, a bounded input excerpt and a reason category.
The library does not read additional records merely to construct a message.
A diagnostic coordinate records where a problem was detected; it is not a
promise that execution may resume from that coordinate.

`FilePosition` records `PositionKnowledge.KNOWN`, `INDETERMINATE` or
`UNAVAILABLE`. Logical records and columns are one-based; a physical byte
offset is zero-based and an attached text stream's cookie remains opaque.
An unknown position exposes no coordinates or known endfile state.
`EndfileState` distinguishes `BEFORE`, `AT`, `AFTER` and `UNKNOWN`.
An input error's resulting position is indeterminate even if the diagnostic
retains a detection coordinate.

`ReaderState` is an immutable transition model. `begin()` enters execution,
`complete(position)` returns to ready unless position is indeterminate, and
`abort()` requires recovery. `recover(position)` must establish a known
position; the source layer determines whether that recovery is available.
`close()` prevents subsequent operations. These state transitions do not
themselves read or reposition a source.

## 11. Validation

The verification suite combines language-based expectations with small Fortran
reference programs. Reference observations are classified as standard behavior,
processor choice or extension before they become expectations.

Every fixture specifies input bytes or internal records, destination
declarations, initial state, connection modes and the complete sequence of
operations. A compiler observation also records compiler version, target,
flags and relevant runtime settings.

Verification compares values and destination state together with conditions
and subsequent position. Real-value checks use exact representations where
available. Character checks preserve spaces and lengths. Sequences include
the next read or positioning operation, rather than stopping after a matching
first result.

Coverage includes:

- Record crossing, blank records, unused suffixes and empty input lists.
- Nulls, repetitions, slash termination and initial-state retention.
- Character fields, delimiters, continuation, padding and truncation.
- Numeric boundaries, rounding and every advertised kind.
- Formats, nested repetition, trailing controls and reversion.
- Internal-file restarts and exhaustion.
- Dependent counts and nested destination groups.
- Complete and partial binary records, subrecords and BACKSPACE.
- EOF, EOR, errors, destination validity and recovery.

Behavioral coverage applies to advertised capabilities. Deferred operations
have explicit unsupported-operation checks until their implementation is added.

Feature tests establish the generic contract. Source-derived regression cases
provide additional examples; a finite collection of application files cannot
by itself establish a grammar or a compatibility guarantee.

A feature is supported only when its semantics, profile requirements, tests and
limitations are documented together. A release profile must pass its reference
suite. Python-only tests and normal package use remain independent of a Fortran
installation.

## 12. Implementation sequence

The implementation stages follow dependencies in the execution model:

1. **Foundation:** destination descriptors, result states, the first processor
   profile, record sources and reference-test infrastructure.
2. **Sequential text input:** target conversion, list-directed execution,
   initial values, empty lists and dependent destination plans.
3. **Formatted and internal input:** format parsing and execution, internal
   records, character fields, reversion and sequential positioning.
4. **Sequential binary input:** processor record framing, primitive decoding,
   partial-record behavior and binary positioning.
5. **Integration:** cross-engine sequence tests, profile verification,
   capability documentation and installation checks.

These are architectural stages, with delivered status and evidence recorded in
the implementation plan. The supported scope also includes the common format
families and complex destinations described above, plus both reviewed processor
profiles. Later access modes and input styles extend the same destination,
record, conversion and result model; they are not implicit 1.0 capabilities.

## References

1. [J3/23-007r1, Fortran 2023 working draft](https://j3-fortran.org/doc/year/23/23-007r1.pdf),
   clauses 12 and 13.
2. [GNU Fortran sequential unformatted file representation](https://gcc.gnu.org/onlinedocs/gfortran/File-format-of-unformatted-sequential-files.html).
3. [GNU Fortran kind parameters](https://gcc.gnu.org/onlinedocs/gfortran/KIND-Type-Parameters.html).

The GNU references describe compiler characteristics; versioned profile tests
establish which of those characteristics apply to a supported runtime.
