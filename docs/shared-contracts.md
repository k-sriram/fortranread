# Shared contracts

M2 implements destination declarations, processor loading, read-plan expansion,
results, errors and state transitions. These APIs require Python 3.11 or later
and the standard library. They do not open files, parse tokens, round input
numbers or execute a Fortran READ. Source adapters and input engines build on
these contracts. The [public reader](reader.md) now uses them to execute
complete list-directed statements.

## Profiles and destinations

```python
from fortranread import Character, DoublePrecision, Integer, Logical, ProcessorProfile, Real

profile = ProcessorProfile.load()
assert Integer().resolve(profile).kind == 4
assert Real().resolve(profile).kind == 4
assert DoublePrecision().resolve(profile).kind == 8
assert Logical(kind=1).resolve(profile).storage_bits == 8
assert Character(length=3).resolve(profile).storage_bits == 24
```

Descriptors are immutable library objects. Python type objects are rejected
where a descriptor is required. Defaults are resolved against the selected
profile; a kind identifier does not imply a byte count.

| Family | Measured available kinds | Implemented declaration kinds |
| --- | --- | --- |
| Integer | 1, 2, 4, 8, 16 | 1, 2, 4, 8, 16 |
| Real | 4, 8, 10, 16 | 4, 8 |
| Complex | 4, 8, 10, 16 (approved supplement) | 4, 8 |
| Logical | 1, 2, 4, 8, 16 | 1, 2, 4, 8, 16 |
| Character | 1, 4 | 1 |

The ordinary real carrier is an IEEE binary64 float, including a losslessly
expanded binary32 target value. Binary NaNs use immutable `RealNaN` values to
preserve sign, signaling state and payload exactly. Real 10/16 and character 4 remain
unsupported contracts. Character 1 uses a reversible Latin-1 view of its byte
units, including embedded NUL, CR and LF. Character length may be zero.

`available_kinds(family)` exposes measurements.
`declaration_kinds(family)` exposes current exact value contracts.
`supported_operations` advertises `"list-directed"`, `"explicit-formatted"` and
`"sequential-unformatted"` for the verified build and measured model.
`binary_kinds(family)` reports implemented primitive binary decoding.
[Reader execution](reader.md), [explicit formats](formats.md) and
[unformatted input](binary.md) use these contracts. Binary `RealInfo.rounding`
is `None` because stored bits undergo no rounding computation. The GNU legacy
A-to-real extension uses the same exact storage contract in formatted input.
The frozen profile's M1 implementation metadata is historical evidence and
is preserved unchanged; it is not the current contract capability list.

`ProcessorProfile.load(profile_id)` reads package resources.
`from_file(path)` reads JSON and `from_dict(mapping)` accepts detached data.
All validate the profile version, catalogue/default consistency, range and
representation models, character mapping policy and connection metadata.
No compiler, development schema package or provenance file is consulted.
Custom data do not acquire a verified compatibility claim merely by validating.
The `data`, `catalogue` and `model(family, kind)` mappings are deeply immutable;
`to_dict()` supplies an editable copy.

## Existing destination values

An initial value represents an existing target value. Validation never supplies
zeros, blanks or false values and never changes a value by rounding, padding
or truncation.

| Destination | Accepted defined initial state |
| --- | --- |
| Integer | A Python integer in the target range, excluding booleans. |
| Real | A Python float or integer exactly representable in the target model, or a `RealNaN` with the matching storage width. Integers are returned as exact floats. |
| Complex | A `ComplexValue` whose two float/`RealNaN` components already fit the measured component model exactly. |
| Logical | A Python boolean. |
| Character | A string of exactly the declared length, with code points 0-255. |

Both public state markers are valid initial state for any descriptor:
`UNCHANGED` means the caller supplied no prior value, and `UNDEFINED` means
the caller explicitly supplied undefined state. They cannot be truth tested.
A retained known value, an assigned value and an undefined value remain
distinguishable in the detailed result.

## Plans and transfer order

A `ReadPlan` contains ordered `Field` and `Repeat` objects.
`Field(name, type, initial=UNCHANGED)` declares a scalar. A repeat has a name,
a scalar descriptor or nested plan as its body, and a nonnegative fixed count
or callback. Names must be identifiers and must be unique within their scope.

```python
from fortranread import Field, ReadPlan, Repeat

plan = ReadPlan(
    Field("count", Integer(), initial=2),
    Repeat("samples", Real(kind=8), count=lambda values: values["count"]),
)
plan.validate(profile)  # Resolves every declaration; invokes no callbacks.
```

Callbacks see an immutable snapshot of defined earlier names. A retained known
count is usable; unspecified and undefined counts are absent. Local names shadow
outer names, including before they are available. A completed earlier group is
available as a tuple only when its contents are all defined. A missing
dependency, an invalid count or a callback exception raises `ReadPlanError`.
Booleans are not counts.

Repeated scalar initial state can be a sequence, such as `initial=(3, 4)`.
A nested-plan iteration takes a tuple in member order, recursively. Omitted
repeat initial state inherits body defaults; a supplied state marker overrides
them. Initial sequences are immutable snapshots and provide capacity: at least
the effective count is required, and unused entries do not become destinations.
All supplied values, including unused capacity, are validated before transfer.

The engine-facing `PlanExecution` protocol accepts already converted values:

```python
execution = plan.start(profile)
assert execution.next_destination().path == ("count",)
execution.retain()  # A null retains count=2.
assert execution.next_destination().path == ("samples", 0)
execution.assign(1.5)
assert execution.next_destination().path == ("samples", 1)
execution.assign(2.5)
assert execution.next_destination() is None
result = execution.finish()
assert result.values == (2, (1.5, 2.5))
```

Every pending destination must be assigned or retained before expansion
continues. Callbacks execute once when their group is entered. Validation,
termination and result construction never evaluate an unentered callback.
This cursor is a shared transfer mechanism; it creates no input statement by
itself. See the [runnable example](../examples/shared_contracts.py).

## Results, paths and termination

`ReadResult.items` is an immutable tree. Its derived `values` preserve plan
shape, and `destinations` lists scalar results in transfer order. A scalar
result has `path`, resolved `type`, `value`, `definition` and `assignment`.

| State axis | Values |
| --- | --- |
| `IOCondition` | `OK`, `EOF`, `EOR`, `ERROR` |
| `DefinitionState` | `DEFINED`, `UNSPECIFIED`, `UNDEFINED` |
| `AssignmentState` | `ASSIGNED`, `UNCHANGED`, `INDETERMINATE` |

A repeated scalar has path `("samples", 0)`. A mixed repeated group has paths
such as `("rows", 1, "label")`; nested repeats add further names and indices.
`ReadPlan.from_types(*descriptors, initial=None)` creates flat plans with
generated field names `_0`, `_1`, and so on. Empty plans and zero-trip
groups produce empty tuples, with no implicit destinations.

Successful normal completion requires the cursor to be exhausted.
`finish(terminated=True)` represents successful early termination and retains
remaining initial state. Fixed or already established extents retain their
shape. An unentered dependent group is a `GroupResult` with `items=None` and
an aggregate `UNCHANGED` or `UNDEFINED` marker. Its size remains unknown,
even if an earlier count would now permit evaluation. It contributes no
invented scalar paths; `unexpanded_groups` locates these groups.

`finish(IOCondition.EOF)` and `finish(IOCondition.ERROR)` make all effective
scalar destinations undefined, including earlier transfers. Unexpanded groups
also become undefined. An input error always yields an indeterminate resulting
file position. `execution.progress` records earlier transfer observations,
the pending path and established extents for diagnosis only.

A dependency failure aborts the cursor. Its `ReadPlanError.progress` describes
the observations before failure; no Fortran condition or rollback is invented.
An aborted or finished cursor cannot be reused. EOR is representable in a
`ReadResult`, but cursor EOR finalization is unsupported until nonadvancing
semantics are implemented.

## Positions, lifecycle and errors

`FilePosition` separates logical records/columns, physical byte offsets, opaque
stream cookies and endfile state. Records and columns are one-based; byte
offsets are zero-based. Unknown and indeterminate snapshots expose no resumable
coordinates. `Diagnostic.position` may preserve the detection location while
the result's position is indeterminate. Diagnostics include a message, optional
category, path, expected type, source identity and a source excerpt bounded to
256 characters.

`ReaderState` describes immutable lifecycle transitions:
`begin()`, `complete(position)`, `abort()`, `recover(position)` and
`close()`. Recovery must establish a known position; only the source
layer can decide whether a positioning operation is available. These methods
perform no I/O.

| Error | Meaning |
| --- | --- |
| `TypeError` / `ValueError` | Invalid static Python API arguments or initial state. |
| `UnsupportedFeatureError` | A kind, representation or operation is not implemented. |
| `ReaderStateError` | A cursor or reader lifecycle operation is invalid. |
| `ReadPlanError` | A dynamic dependency failed, with diagnostic progress. |
| `EndOfFileError`, `EndOfRecordError`, `InputError` | Normalized I/O exceptions derived from `FortranReadError`. |

`ReadResult.raise_for_condition()` raises the corresponding I/O exception,
whose `result` attribute refers to that same result. Success raises nothing.
Static API errors and dependency failures are never reclassified as I/O
conditions.

## Public typing and extension boundary

The [reviewed API](api.md) retains these plan/result/state services as supported
composition interfaces. `DestinationType` is the common annotation base for
library-owned descriptors. `ScalarValue` includes the defined carriers and
identity markers; `ReadValue` adds nested immutable tuples; `InitialValue`
describes nested lists/tuples that plans snapshot. `StateMarker` describes only
UNCHANGED/UNDEFINED, not the private repeat-inheritance default.

Dependent counts accept a `ReadContext` mapping to typed `ReadValue` objects.
Dynamic field names require explicit narrowing in static consumers; they do not
change runtime definition checks. See the compiler-free
[typed example](../examples/typed_api.py) and
[extension consumer contracts](../tests/typing/contracts.py). The separately
implemented [complex extension](complex.md) retains one scalar plan destination
and adds per-component metadata.

M11 implements `Complex`, immutable `ComplexValue` and paired `ComplexInfo`.
Complex values join the existing carrier unions and retain one scalar path,
definition and assignment state. `PlanExecution.assign(..., complex=...)`
accepts optional paired metadata; `DestinationResult.complex` and
`ConversionResult.complex` expose it. Existing positional fields remain in
their original order. `Diagnostic.component` adds an optional real/imag tag.
Exact initial validation and complete-value dependency visibility preserve the
same lazy-plan and failure contracts. See [complex destinations](complex.md).
