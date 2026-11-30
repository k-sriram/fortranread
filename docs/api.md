# Public API contract

The public interface consists of the names exported by `fortranread.__all__`,
their documented constructors, fields, properties and methods, and the package
version `__version__`. Importing the same object from its defining public
module is also supported. These contracts cover callers and authors composing
their own input engines. The reader remains the entry point for ordinary use.

The package is a development release preparing for 1.0 qualification.
The [complex extension](complex.md) and reviewed GNU Fortran 15.1.0 profiles
for Windows/x86-64 and [Linux/x86-64](linux-profile.md) are delivered. The
Windows profile remains the default; selecting the Linux profile is explicit
on every Python host. Other native processor builds require independent
evidence and a reviewed [policy binding](extensions.md#processor-policy-selection).
The [compatibility matrix](compatibility.md) states the verified operations,
kinds and environments independently of the API's availability.

## Supported interfaces

| Interface | Public names | Contract and usage |
| --- | --- | --- |
| Reader and reusable syntax | `FortranReader`, `Format` | [Reader](reader.md), [formats](formats.md), [typed example](../examples/typed_api.py). |
| Destination declarations | `Integer`, `Real`, `DoublePrecision`, `Logical`, `Character`, `Complex`, `DestinationType`, `ResolvedType` | Explicit library declarations and profile resolution; [shared contracts](shared-contracts.md). |
| Profiles | `ProcessorProfile`, `DEFAULT_PROFILE` | Immutable measured data and separately verified policies; [binding rules](extensions.md#processor-policy-selection). |
| Values and stream annotations | `ScalarValue`, `ReadValue`, `InitialValue`, `StateMarker`, `StreamCookie`, `BinaryStream`, `TextStream` | Python carriers and blocking stream protocols, described below. They are not destination declarations. |
| Input lists | `Field`, `Repeat`, `ReadPlan`, `ReadContext` | Immutable plans and defined earlier values for dependent counts; [plans](shared-contracts.md#plans-and-transfer-order). |
| Plan execution service | `PlanExecution`, `PendingDestination`, `PlanProgress` | Supported extension interface for transferring already converted values; creates no input statement or source. |
| Results | `ReadResult`, `DestinationResult`, `GroupResult`, `DestinationPath`, `Diagnostic` | Immutable result trees, paths, diagnostics and representation metadata; [results](shared-contracts.md#results-paths-and-termination). |
| Conditions and destination state | `IOCondition`, `DefinitionState`, `AssignmentState`, `UNCHANGED`, `UNDEFINED` | Independent condition, definition and assignment axes; identity-stable markers. |
| Connection state | `FilePosition`, `PositionKnowledge`, `EndfileState`, `ReaderState`, `ReaderLifecycle` | Position snapshots and pure lifecycle transitions; [state](shared-contracts.md#positions-lifecycle-and-errors). |
| Formatted record service | `FormattedSource`, `SourceRecord`, `RecordEvent`, `SourceCapabilities`, `TextStreamPolicy`, `ConnectionModes` | Supported extension service with ownership, record and recovery semantics; [sources](sources.md). |
| Conversion | `TextConverter`, `BinaryConverter`, `ConversionContext`, `ConversionResult`, `convert_text`, `round_decimal` | Source-independent scalar conversion; [text](conversion.md) and [binary](binary.md). |
| Representation | `RealInfo`, `RealClass`, `RealNaN`, `RoundingMode`, `ComplexValue`, `ComplexInfo` | Exact bits, classifications, requested/effective rounding and exact NaN storage. |
| Unformatted record service | `UnformattedSource`, `UnformattedEvent` | Supported extension service for primitive byte transfers and logical records; [binary sources](binary.md). |
| I/O exceptions | `FortranReadError`, `EndOfFileError`, `EndOfRecordError`, `InputError` | Carry the same completed `ReadResult` as the detailed API. |
| API/dependency exceptions | `UnsupportedFeatureError`, `ReaderStateError`, `ReadPlanError` | Capability, lifecycle and dependency failures; distinct from Fortran conditions. |

Underscore-prefixed names, internal marker classes and inheritance defaults,
stream adapters, parser nodes, compiled plan nodes and engine functions are
implementation details. Modules such as `formatted` and `list_directed` are
internal even though their filenames have no leading underscore. A public
class's internal storage and generated dataclass/Enum implementation methods
are not extension hooks. Custom descriptor subclasses and reader/source/engine
injection are not supported. Authors can compose the documented source,
conversion and plan services without using the private statement executor.

## Reading and connection lifetime

`FortranReader(path, *, profile=None, modes=None, form="formatted",
access="sequential", advancing=True)` opens and owns an external binary file.
`from_stream(stream, *, profile=None, text_policy=None, owned=False, modes=None,
identity=None, form="formatted", access="sequential", advancing=True)` attaches
to a caller's stream. `internal(records, *, profile=None, modes=None,
identity=None)` snapshots a scalar string or equal-length sequence of strings.
An omitted profile selects `DEFAULT_PROFILE`; modes come from that profile
unless explicitly supplied. Supported access is sequential and advancing.

The connection exposes read-only `profile`, `modes`, `form`, `state`, `position`,
`capabilities` and `identity`. Unformatted connections have `modes=None`.
Anonymous stream/internal connections can have `identity=None`.

| Operation | Result |
| --- | --- |
| `read(*descriptors, initial=None, format="*", decimal=None, blank=None, pad=None, rounding=None)` | `tuple[ReadValue, ...]`, or an I/O exception. |
| `read_result(*descriptors, initial=None, format="*", decimal=None, blank=None, pad=None, rounding=None)` | A `ReadResult`, including ordinary EOF and input error. |
| `read_array(descriptor, *, count, initial=None, format="*", decimal=None, blank=None, pad=None, rounding=None)` | One flat `tuple[ScalarValue, ...]` from one statement, including count zero. |
| `execute(plan, *, format="*", decimal=None, blank=None, pad=None, rounding=None)` | A `ReadResult` whose values preserve the plan's nested shape. |

Destination arguments are descriptor instances, including for empty arrays;
Python classes such as `float` have no destination meaning. Initial values are
in destination order and must already fit the declared storage exactly.
`format="*"` selects list-directed input, a string or `Format` selects explicit
editing, and `format=None` requires an unformatted connection. Formatted
statement controls are keyword-only overrides, accept case-insensitive strings,
and do not mutate the connection or a reusable format. Their choices are
DECIMAL POINT/COMMA, BLANK NULL/ZERO, PAD YES/NO, and ROUND UP/DOWN/ZERO/NEAREST/
COMPATIBLE/PROCESSOR_DEFINED. Format controls can subsequently change the
active statement modes. Unformatted input rejects these overrides and text
policies instead of silently ignoring them.

`rewind()`, `backspace()` and `resynchronize()` return a `FilePosition` and
require the advertised capabilities. `close()` returns `None`. Context entry
returns the connection; exit closes it and aborts active extension execution.
Streams are borrowed by default; successful attachment with `owned=True`
transfers close responsibility. A failed constructor retains the caller's
stream ownership. Raw stream movement/modification requires a new connection
or explicit resynchronization. The connected view's origin is its attachment
checkpoint, not necessarily physical byte zero. See the source documentation
for buffering and opaque cookies.

```python
from fortranread import FortranReader, Integer, ReadResult, ReadValue, Real

with FortranReader.internal("1 1.25") as reader:
    values: tuple[ReadValue, ...] = reader.read(Integer(), Real(8))
    result: ReadResult = reader.read_result(Integer(), Real(8))
    assert values == result.values == (1, 1.25)
```

## Values, plans and results

| Annotation | Meaning |
| --- | --- |
| `ScalarValue` | `int`, `float`, `bool`, `str`, `RealNaN`, `ComplexValue`, or a `StateMarker` for one destination. |
| `StateMarker` | The literal identities `UNCHANGED` and `UNDEFINED`; neither has a truth value. |
| `ReadValue` | A scalar value or recursively nested immutable tuple of read values. |
| `InitialValue` | A scalar value or recursively nested list/tuple of initial values; plans snapshot lists to tuples. |
| `DestinationPath` | A tuple of field names and nonnegative repeat indices. |
| `StreamCookie` | An opaque integer, string or bytes checkpoint; arithmetic is invalid. |

Descriptor constructors are `Integer(kind=None)`, `Real(kind=None)`,
`Logical(kind=None)`, `DoublePrecision()`, `Character(length, kind=None)` and
`Complex(kind=None)`.
`DestinationType` is their common annotation base, not a user-defined-type
extension point. Each descriptor's `resolve(profile)` returns a `ResolvedType`
with `declaration`, `profile`, `family`, `kind`, optional character `length`,
read-only `model` and `storage_bits`. `validate_initial(value)` returns a valid
stored carrier or raises; it does not parse, round, pad or truncate data.
Kinds are profile identifiers, not byte counts. A valid descriptor does not
itself establish conversion or input-engine support.

`Field(name, type, initial=UNCHANGED)` describes one destination.
`Repeat(name, body, count, initial=...)` repeats a descriptor or nested plan.
Omitting its initial state inherits the enclosing initial capacity; the
internal default marker is not a caller API. A count is an integer or a
`Callable[[ReadContext], int]`. `ReadContext` is a read-only mapping containing
defined earlier values in scope; indexing an unavailable name raises
`ReadPlanError`. The library creates these snapshots for callbacks; direct
construction is outside the supported API. Dynamic field names and dependent
result shapes require explicit narrowing in statically typed code, as in the
[typed example](../examples/typed_api.py). Python's bool/int subtype relation
does not replace runtime rejection of bool counts and kind identifiers.

`ReadPlan(*items)` exposes its immutable `items` tuple. `from_types()` constructs
a flat plan with `_0`, `_1`, ... names. `validate(profile)` checks static
structure without input or callback execution; `start(profile)` creates a
single-use `PlanExecution`. Request a `PendingDestination(path, type, initial)`
with `next_destination()`, then `assign(value, *, real=None, complex=None)` or
`retain()` it before requesting another. Assignment requires a defined, already converted
carrier and matching optional real or complex metadata. `progress` is a `PlanProgress`
snapshot of `destinations`, pending path, established `extents` and `aborted`.
`finish(condition=IOCondition.OK, *, position=None, diagnostic=None, terminated=False)`
publishes the result; ordinary success requires exhaustion, while
`terminated=True` retains unconsumed initial state without evaluating unentered
callbacks. EOR finalization awaits nonadvancing support.

```python
from fortranread import Field, Integer, IOCondition, ProcessorProfile, ReadPlan, ReadResult

execution = ReadPlan(Field("n", Integer())).start(ProcessorProfile.load())
assert execution.next_destination() is not None
execution.assign(2)
assert execution.next_destination() is None
completed: ReadResult = execution.finish(IOCondition.OK)
assert completed.values == (2,)
```

`DestinationResult(path, type, value=UNCHANGED, assignment=UNCHANGED, real=None, complex=None)`
adds derived `definition`. Its assignment default is the `AssignmentState`
member, not the value marker. `GroupResult(path, items=None, marker=UNCHANGED)`
has either known child `items` or one aggregate marker; its `value` reflects
that distinction. `ReadResult(condition, items=(), position=FilePosition(),
diagnostic=None)` exposes `values`, flattened `destinations`, unknown-shape
`unexpanded_groups` and `raise_for_condition()`. Results and metadata are
immutable snapshots. A plan group is not an extra input statement.

EOF and ERROR invalidate all effective destinations, including earlier
assignments, and discard their conversion metadata. Successful nulls/slash
termination preserve initial state. `DefinitionState` and `AssignmentState`
describe separate axes; `UNCHANGED` is not an implicit zero. Unknown dependent
groups retain one aggregate marker rather than invented extents or paths.

`Diagnostic(message, path=None, expected=None, position=None, source=None,
excerpt=None, category=None, component=None)` describes detection context. Its excerpt is
bounded to 256 units. Wording and excerpts are descriptive, not a parsing
protocol. Paths, expected type and available coordinates are structured data. Complex failures can identify the optional
component `"real"` or `"imag"` while retaining the whole destination's path/type.

## Source, conversion and state services

`FormattedSource.open()`, `from_stream()` and `internal()` have the corresponding
reader factory controls without form/access/advancing selectors. Construction
through `FormattedSource()` is invalid. Besides connection properties, it
exposes `record_count`, `internal_scalar`, `record_length`, `current_record`
and `owned`. `begin()` starts extension execution; `next_record()` returns a
`RecordEvent(condition, position, record=None, diagnostic=None)`. A successful
`SourceRecord(index, text, terminator, start, after)` preserves the record's
actual units and boundary snapshots. `take(count)` returns actual text,
`skip(count)`/`position_column(column)` return logical positions without seeking,
and `complete(condition=None)` acknowledges the condition and ends execution.
`finish_internal_record(count=1)` and `internal_endfile()` are internal-file
engine controls. `abort()` requires recovery and rolls nothing back.

`UnformattedSource.open(path, *, profile=None)` and
`from_stream(stream, *, profile=None, owned=False, identity=None)` provide the
binary counterpart, with connection properties, `owned`, the same lifecycle,
positioning and close operations, and no direct public constructor.
`next_record()`, `take(count)` and `finish_record()` return an
`UnformattedEvent(condition, position, data=None, diagnostic=None, start=None)`.
Framing, short transfers and suffix discard follow [the binary contract](binary.md).

`BinaryStream` and `TextStream` describe only blocking `read(size)` returning
bytes or text respectively. They admit forward-only custom streams without
requiring seek/tell/close methods that will not be used. If `seekable()` returns
true, the stream must provide valid seek/tell; ownership requires close.
Known `closed`, `readable()` and encoding attributes are also checked at
runtime. Text attachment requires `TextStreamPolicy(codec="latin-1",
newline_translation=False)` and untranslated newlines. The protocols are
annotations, not wrappers or runtime capability certifications.

`SourceCapabilities(internal, seekable, rewind, backspace, resynchronize)`
describes connection operations, not generic Python stream attributes.
`ConnectionModes(decimal="POINT", blank="NULL", pad="YES",
rounding="PROCESSOR_DEFINED", encoding="UNKNOWN")` stores defaults;
`from_profile(profile)` derives them from recorded processor choices.

`TextConverter(destination, *, profile=None, context=None)` and
`BinaryConverter(destination, *, profile=None)` prepare static conversion checks
and expose resolved `type`. Text also exposes `context`/`effective_rounding`;
binary exposes `byte_count`. `TextConverter.convert(text, *, path=None)` and
`BinaryConverter.convert(data, *, path=None)` return
`ConversionResult(condition, type, value=UNDEFINED, real=None,
diagnostic=None, complex=None)`. Text contexts select edit, width, digits, decimal, blank,
rounding and signed scale; defaults and applicability are in [conversion](conversion.md).
`convert_text(text, destination, *, profile=None, context=None, path=None)`
is prepare-and-convert convenience.
`round_decimal(significand, exponent, destination, *, rounding=RoundingMode.NEAREST,
negative_zero=False, profile=None)` provides exact mathematical real rounding.
These services traverse no records and create no statements.

`RealInfo(bits, classification, rounding, inexact=False, overflow=False,
underflow=False, deviation=None)` describes exact representation and computation.
`RealClass` distinguishes ZERO/SUBNORMAL/NORMAL/INFINITY/NAN. `RoundingMode`
contains NEAREST/COMPATIBLE/UP/DOWN/ZERO/PROCESSOR_DEFINED. `RealNaN(bits)`
preserves a binary32/64 NaN's bits, with `storage_bits`, `signaling`, `negative`
and `payload` properties. `as_float()` explicitly permits the representation
loss that conversion can cause. Binary/storage transfers have `rounding=None`;
text results retain the effective processor rounding policy.

`ComplexValue(real, imag)` stores two float/RealNaN components, with explicit
`as_complex()` conversion. Exact initial validation requires both parts to
fit the measured component model. `ComplexInfo(real, imag)` holds two
`RealInfo` objects. Complex results use `.complex` metadata and `.real=None`;
failure/retention follow the same state rules as other scalar destinations.
See [complex reads](complex.md) for two-edit formatting, isolated LIST
conversion, whole-value nulls and exact binary NaNs.

`FilePosition(knowledge=UNAVAILABLE, record=None, column=None, byte_offset=None,
cookie=None, endfile=UNKNOWN)` separates logical positions, byte offsets and
opaque cookies. `indeterminate()` creates an unusable position after failure.
`PositionKnowledge` is KNOWN/UNAVAILABLE/INDETERMINATE; `EndfileState` is
UNKNOWN/BEFORE/AT/AFTER. `ReaderState(lifecycle=READY, position=FilePosition())`
has pure `begin()`, `complete(position)`, `abort()`, `recover(position)` and
`close()` transitions. `ReaderLifecycle` is READY/EXECUTING/RECOVERY_REQUIRED/
CLOSED. Only a source can establish the positions and capabilities those
transitions require. Internal ordinary reads restart after success, EOF or an
input error; Python dependency aborts require explicit recovery.

## Profiles and failure channels

`ProcessorProfile(data)`/`from_dict(data)` validate and snapshot a mapping;
`from_file(path)` loads JSON; `load(profile_id=DEFAULT_PROFILE)` loads a packaged
resource. `to_dict()` detaches a mutable copy. Properties `data`, `id`,
`catalogue`, `policy_id`, `conversion_policy`, `binary_policy`,
`list_directed_policy` and `formatted_policy` expose immutable views.
`available_kinds(family)`, `declaration_kinds(family)`,
`conversion_kinds(family)`, `binary_kinds(family)`, `model(family, kind)` and
`supported_operations` separate measurements, exact carriers and executable
support. Effective catalogue/models include approved measurement supplements;
`data` remains the original capture. Complex availability includes measured
wide kinds whose exact carriers are unimplemented. Unknown families are invalid arguments; unverified policies cannot
grant conversion/engine capabilities. Serialized profile mappings deliberately
use `Mapping[str, Any]`: their content is governed by schema validation, not
an untyped destination/value interface.

| Failure | Public behavior |
| --- | --- |
| Invalid static argument, descriptor or initial state | `TypeError` or `ValueError`, before consumption. |
| Unavailable operation, kind, format or policy | `UnsupportedFeatureError`, a `ValueError` subclass, before consumption when statically decidable. |
| Invalid lifecycle or re-entry | `ReaderStateError`, a `RuntimeError` subclass. |
| Dependent count failure | `ReadPlanError(message, *, progress=None)`, a `ValueError` subclass; diagnostic `progress`, recovery required, no rollback. |
| Ordinary Fortran EOF/EOR/ERROR | Detailed result, or `EndOfFileError`/`EndOfRecordError`/`InputError` from `read()`/`read_array()`/`raise_for_condition()`. |
| Failed Python positioning operation | Underlying I/O exception, indeterminate state and recovery required. |

`FortranReadError(result)` and its three I/O subclasses expose that exact
`result`. No API/dependency failure is converted into a Fortran condition.
An edit/type mismatch encountered during formatted execution is an input
ERROR, rather than a new static destination-type interpretation. EOR is
representable in the result model; nonadvancing execution remains unavailable.

## Typing and compatibility policy

The wheel includes `py.typed`. Public source annotations cover methods,
factories, context managers, properties, result fields and the extension
services. Fixed and dependent result values use the explicit carrier unions;
the type checker does not infer a heterogeneous tuple shape from a runtime
descriptor list. Semantic checks still enforce exact kinds, field syntax,
storage lengths, range, bool exclusion and capability combinations.

`python tools/check_typing.py` checks the runnable typed and complex examples and
[extension consumer examples](../tests/typing/contracts.py) in strict mypy
mode, then requires all 24 intentionally invalid calls to produce their
expected diagnostic codes. Imported implementation modules retain their
annotations with `follow_imports="silent"`; their internal bodies are not an
all-package strict-typing claim. The distinction from replacing imports with
Any is described in the [mypy import documentation](https://mypy.readthedocs.io/en/stable/running_mypy.html).
Annotation audits guard the exported boundary. The checker is a development
dependency; installation and execution of the library need neither mypy nor a
Fortran compiler.

The reviewed [API baseline](../tests/fixtures/api/public-api.json) records
top-level exports, constructor and method signatures, parameter defaults,
annotations and type aliases, properties, enum members and values, public
dataclass field order/defaults and exception inheritance. Run
`python tools/check_api.py` or the normal pytest suite to compare the current
implementation with this snapshot. Changes produce a focused diff and fail
the check; tests never rewrite the baseline. The existing installed-wheel
runtime matrix also runs this test against the installed package.

The snapshot excludes private fields, generated implementation methods,
unsupported constructors (including `ReadContext` construction), and
interpreter-provided Enum/Protocol/built-in exception constructors. Export
ordering and the version number can change; the version attribute's presence
and string type remain checked. This baseline records the development API
being reviewed for 1.0; it does not declare the release complete. Intentional
updates follow the review procedure in [the contributing guide](../CONTRIBUTING.md#public-api-and-typing)
and the compatibility policy below. Behavioral contracts still require the
existing semantic tests and typing checks.

Before 1.0, reviewed API changes can occur with explicit migration notes;
undocumented internals have no compatibility guarantee. The final public
surface is requalified in M14. From 1.0:

- Patch releases correct behavior against the documented language/processor
  contract and can strengthen diagnostics without changing valid API usage.
- Minor releases add optional, backward-compatible capabilities. Removal,
  incompatible parameter/return changes, or a change to established defaults
  requires a major release. New kinds or processor policies remain opt-in.
- Deprecations name a replacement, warn with `DeprecationWarning` at the caller,
  and remain available through at least two minor releases and twelve months
  before removal in a major release. No current interface is deprecated.
- Exact result/definition/assignment semantics, destination carriers, enum
  values, identity markers, ownership, recovery and source positioning are
  compatibility commitments. Descriptive exception messages and private
  implementation layout are not. Dataclass field additions must preserve
  existing positional arguments and defaults.
- Published profile/policy identifiers preserve their documented meanings.
  A newly measured incompatible processor behavior gets a new policy revision
  and migration notes; existing evidence is not silently rewritten. Correcting
  an implementation defect against an existing policy remains a bug fix.

M9 migrations: valid read calls retain their signatures' accepted controls and
behavior. The four controls are now explicit named keywords; unknown keywords
still fail before input. Anonymous `identity` is correctly annotated as
optional. Value/stream annotations and `DestinationType` are newly exported.
Custom profiles that change semantic evidence no longer inherit scalar
conversion merely by retaining the baseline compiler hash. They remain usable
for inspection, declarations and supported mathematical conversion until a
reviewed policy is bound to them.
