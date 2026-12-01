# Migration from development snapshots

Version `1.0.0` establishes the initial stable public API baseline. No migration
steps are required from `1.0rc1`. The notes below help users of earlier
development checkouts adopt the stable interface. Future migrations between
stable releases will be documented here. Consult the [changelog](../CHANGELOG.md)
for user-visible changes and the [release policy](release-policy.md) for
versioning and compatibility.

## Ordinary read calls

Valid existing reader calls retain their accepted controls and behavior.
`decimal`, `blank`, `pad` and `rounding` are explicit keyword-only statement
parameters. Unknown keywords still fail before input is consumed. Use a
library descriptor to declare each Fortran destination; Python classes such as
`float` have never been an alternative spelling for a Fortran real type.

```python
from fortranread import FortranReader, Integer, Real

with FortranReader.internal("2 1.25") as reader:
    values = reader.read(Integer(), Real(8), decimal="POINT")
    assert values == (2, 1.25)
```

`format="*"` selects list-directed input, a parenthesized string or `Format`
selects explicit formatted input, and `format=None` selects an unformatted
statement on a connection opened with `form="unformatted"`. Choosing a format
does not change the connection's form or make unsupported access modes valid.

## Annotations and callback context

Public annotations now use `ScalarValue`, `ReadValue`, `InitialValue`,
`StateMarker`, `StreamCookie`, `BinaryStream` and `TextStream`. `DestinationType`
is a common annotation for supported destination descriptors, not a custom
descriptor extension point. Anonymous stream/internal identities can be None.
Dependent result shapes may need explicit narrowing in a static consumer.

The library constructs `ReadContext` snapshots and passes them to dependent
count callbacks. Type the callback parameter as `ReadContext` and access
defined earlier values with `context[name]`. Do not construct a context as part
of a read workflow; its constructor is outside the supported API. See the
[typed example](../examples/typed_api.py) for a complete dependent plan.

## Custom processor captures

A custom capture whose semantic evidence differs from an approved baseline
does not inherit its input/conversion policy merely by retaining a compiler
fingerprint. Check `profile.policy_id` and the operation/kind capability queries
before requesting input execution. A None policy identifies a data-only
capture; it can still support inspection, exact declarations and mathematical
rounding. Unsupported processor-dependent execution fails explicitly.

Equivalent copies of approved data can retain a binding when only display IDs
or provenance paths move. New measured semantics require independent evidence
and a reviewed binding, as described in the [extension contract](extensions.md#processor-policy-selection).
There is no public runtime policy-registration hook.

## Selecting Linux semantics

The Windows profile remains the default, even when Python runs on Linux or
macOS. Select the Linux profile explicitly when those are the semantics to
reproduce. This also works on a Windows Python host:

```python
from fortranread import FortranReader, Integer, ProcessorProfile

profile = ProcessorProfile.load("gfortran-15.1.0-x86_64-linux-gnu")
assert profile.policy_id == "gnu-15.1.0-linux-gnu-v1"
with FortranReader.internal("17", profile=profile) as reader:
    assert reader.read(Integer()) == (17,)
```

Neither selection invokes a compiler. A different native compiler/runtime
build needs its own evidence; choosing a Python operating system does not
establish that compatibility.

## Complex values and metadata

Complex support is additive. Declare a destination with `Complex(kind)` and
use `ComplexValue(real, imag)` for a defined value or initial state. Python's
`complex` class is not a destination descriptor or the exact public carrier.
Use the explicit `as_complex()` conversion when a Python complex is wanted.
Exact binary NaNs retain `RealNaN` components independently.

Complex conversion and destination results expose paired metadata through
`.complex`; their scalar `.real` metadata is None. Existing scalar real
results retain `.real`. An error in either component invalidates the whole
complex destination. See [complex input](complex.md) for edit pairing, initial
values and representation behavior.

## Qualification reports

Runtime CI now checks the original and source-rebuilt wheels independently.
Downloaded `runtime-<host>-py<version>` artifacts contain `original/` and
`rebuilt/` report trees instead of one flat tree. Consumers of those CI reports
should update their paths; the per-wheel report schema remains version 1.
The distribution job also publishes `rebuilt-distributions` and
`distribution-integrity`. These development-tool report paths are not reader
API changes. Archive checks now require the project license, declared metadata
and complete runtime resources, and reject mismatched rebuilt wheel contents.
