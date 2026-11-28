# Explicit formats and internal input

`FortranReader` executes explicit formats using the same destination plans,
source connection, conversion and result handling as list-directed input.
A format controls editing and record traversal; destination descriptors still
determine types and kinds. Python type objects remain invalid declarations.

## Public API

Pass a format string to any read operation, or construct an immutable `Format`
once and reuse it. Construction parses and validates the whole specification,
including portions a particular input list will not reach. It consumes no
source data and performs no processor lookup.

```python
from fortranread import Character, Format, FortranReader, Integer

layout = Format("(I1,2(1X,I1))")
with FortranReader.internal(("1 2 3", " 4 5 ")) as reader:
    assert reader.read_array(Integer(), count=5, format=layout) == (1, 2, 3, 4, 5)
    assert reader.read(Character(3), format="(A)") == ("1 2",)
```

The same `format` argument is accepted by `read()`, `read_result()`,
`read_array()` and `execute()`. `"*"` still selects list-directed input.
`None` selects [unformatted input](binary.md) on an unformatted connection;
it is rejected on a formatted connection.

The format is a parenthesized specification such as `"(I4,F10.3)"`.
It is not a Fortran FORMAT statement, statement label or quoted source literal.
Letters are case insensitive and whitespace outside the supported descriptors
is insignificant. `Format.text` preserves the supplied spelling.

## Supported editing

| Form | Input behavior |
| --- | --- |
| `A` | Consume the character destination's length, including zero. |
| `Aw` | Consume the specified field width; retain its rightmost destination-length units when wider, or pad the destination on the right when narrower. |
| `Iw`, `Iw.m` | Convert an integer field; minimum digits `m` do not change input values. |
| `Fw.d` | Convert a real field; when there is no decimal symbol, use `d` implied fractional digits. |
| `Ew.d`, `Ew.dEe` | Real input as for F; the optional exponent-width parameter has no input effect. |
| `nX` | Move forward `n` columns without crossing a record. |
| `/`, `r/` | Advance one or `r` records. |
| `r` before a data edit or parenthesized group | Repeat that edit or group without expanding it into a large intermediate array. |
| `BN`, `BZ` | Select null/zero interpretation of blanks in numeric fields. |
| `DC`, `DP` | Select comma/point decimal interpretation. |
| `RU`, `RD`, `RZ`, `RN`, `RC`, `RP` | Select up, down, zero, nearest, compatible or processor-defined input rounding. |

Integer editing requires an integer destination and F/E require a real
destination. A ordinarily transfers character values. The verified GNU profile
also supports A input into `Real(4)` and `Real(8)` as a legacy storage extension.
A bare A uses the real's storage byte count; Aw resizes the available character
units by the same rightmost-unit/padding rules as character A input, then decodes
those bytes without numeric conversion. Exact bits and NaN representations
survive, with `RealInfo.rounding=None`. `profile.formatted_policy` advertises
this through `a_real_storage_kinds`.

Other mismatches, including A into integer or logical storage, produce an
`ERROR` result with an indeterminate resulting position. General storage
association is outside the scope. Logical values are supported by list-directed
and unformatted input; L editing is deferred.

Widths, repeat counts and X positions are positive; fractional/minimum-digit
counts may be zero. Integer minimum digits cannot exceed the field width.
Zero-width numeric or explicit A fields are invalid for input; a bare A can
derive zero from `Character(0)`. The verified GNU extension `X` means `1X`.

Commas separate items, except that they can be omitted before a bare slash
or after a slash. Finite nested groups are supported. Other families,
including G/D/L, B/O/Z, scale factors, T/TL/TR, colon, unlimited groups and
character-string editing, raise `UnsupportedFeatureError` before consumption.
Malformed specifications raise `ValueError`; incorrect argument types raise
`TypeError`. Parameters above 2,147,483,647 and nesting deeper than 100 groups
are explicit implementation limits and raise `UnsupportedFeatureError`.

## Reversion and statement completion

After the final destination, effective controls still run until another data
edit or the end of the format. A slash can therefore consume another record
after the last value. A data edit with no remaining destination stops format
control without transferring a value. An empty input list still executes
these rules and normally skips its current record.

If destinations remain at the outer closing parenthesis, reversion advances
one record and resumes at the last group closed before that parenthesis,
including its repeat count and any following items. With no nested group it
resumes at the format's beginning. The reused portion must contain a data
edit. Active modes persist across reversion. This follows the format-control
rules in [Fortran 2023 draft, section 13.4](https://j3-fortran.org/doc/year/23/23-007.pdf).

For example, `(I1,2(1X,I1))` transfers three values on its first pass and two
on each reverted pass. The leading I1 is not reapplied after reversion.
Plan groups and format groups are independent: a zero-trip plan group does
not advance the format iterator.

```python
from fortranread import Field, FortranReader, Integer, ReadPlan, Real, Repeat

plan = ReadPlan(Field("n", Integer()), Repeat("x", Real(8), lambda values: values["n"]))
with FortranReader.internal("21.02.0") as reader:
    result = reader.execute(plan, format="(I1,2F3.1)")
assert result.values == (2, (1.0, 2.0))
```

`format="*"` can execute that same plan using list-directed text.
Dependent counts are evaluated only when expansion reaches them. Python
dependency failures abort without rollback and require explicit recovery.
Normal conditions use the same undefined-destination and real-metadata rules
as [list-directed reads](reader.md).

## Record padding and measured processor behavior

The connection's `ConnectionModes` and statement overrides supply PAD, BLANK,
DECIMAL and ROUND. Format mode controls update only the current statement.
They never mutate connection defaults or a reusable `Format`.

The named build has these measured behaviors:

- A short integer field uses virtual blanks up to its specified width. BZ can
  therefore change internal `"1"` under I4 into 1000.
- Real and character editing use the available field. Under F4.1 with BZ,
  internal `"1"` gives 0.1 while `"1 "` gives 1.0. A10 into a six-character
  destination from `"AB"` gives `"AB    "`. Complete wide fields still retain
  their rightmost destination-length units.
- In external numeric fields with DECIMAL=POINT, comma ends the field early
  and the next field starts after it. Internal fields retain the comma as
  data. In DECIMAL=COMMA, semicolon does not act as a formatted separator.
  This differs from list-directed separator rules.
- External PAD=NO on a short terminated record returns raw IOSTAT -2. For
  these advancing reads the public condition is `ERROR`, not a nonadvancing
  EOR event. A short unterminated external record instead detects EOF. X
  positioning beyond a terminated record enables subsequent virtual blanks;
  X reaching an unterminated record's end with PAD=NO detects EOF, even when trailing.
- A nonempty internal record permits padding even with PAD=NO. A zero-length
  internal data read with PAD=NO detects EOF. With PAD=YES, zero-length scalar
  files and the initial position of an empty record array supply virtual blanks.
- Scalar internal slash controls defer exhaustion until a transfer needs a
  record. Array internal slash/reversion checks record bounds immediately.
  Zero-length scalar padding can continue through reversion; array reversion
  still checks its extent.
- An empty explicit input list with no positioning/data edit can detect EOF
  while discarding an unterminated external record. This differs from an
  empty list-directed statement on the same nonempty record.

The immutable `profile.formatted_policy` describes these choices; supported
operations include `"explicit-formatted"` and `"list-directed"` for the verified
build and measured model. Historical profile JSON remains unchanged.

## Source and result boundaries

An internal scalar and a one-element record array remain distinct source
forms. Internal CR, LF, NUL and byte 0xff are preserved by A editing. Each
ordinary internal statement restarts, including after EOF or input error;
Python aborts require explicit resynchronization.

The source layer exposes `internal_scalar` and fixed `record_length` alongside
`record_count`. `skip()` moves a logical cursor beyond the physical suffix
without inventing bytes or crossing a record. Such virtual positions have no
byte offset or text cookie. `finish_internal_record()` positions internal
format controls without fabricating source records, and `internal_endfile()`
records an engine-detected internal EOF. Data acquisition still returns only
actual records. The formatted engine supplies the measured virtual fields.

On EOF or error, every effective destination becomes `UNDEFINED`, including
earlier assignments, and invalid values carry no real-conversion metadata.
Ordinary input errors give an indeterminate resulting position. A diagnostic
can retain the offending field's start and up to 256 units of excerpt.
Simple and detailed APIs publish the same result and subsequent state.

## Parser decision and dependencies

M6 evaluated the parser in the published
[fortranformat 2.0.3 source distribution](https://pypi.org/project/fortranformat/2.0.3/).
The archive SHA-256 is
`1e765c01a66208d54d75cae140ba9f1adda0548aaad8538cba8da39e69ac178c`.
Source inspection covered descriptor parsing, nested parentheses and reversion.
Its parser returns full and reversion edit lists; `_expand_parens` recursively
materializes repeated groups. Adapting it would require changing that
representation to retain compact counts and attaching our own validation,
source traversal and conversion services.

The selected implementation is a small owned parser preserving immutable
groups and counts, plus a lazy format cursor. It covers the required A/I/F/E/X
families and controls directly. This keeps parser memory proportional to the
specification and adds no runtime or build dependency. The public package
remains standard-library-only, and no third-party parser code is vendored.
The third-party reader's documented processor target also differs from our
[verified GNU build](compatibility.md).

## Verification and reproduction

The [684-case catalogue](../tests/reference/formatted_cases.py) and
[frozen observations](../tests/fixtures/reference/formatted.json) include
whole statements and following A6 reads. They cover nested reversion,
initial/trailing controls, blank/decimal/round modes, short records, empty and
zero-length internal files, dependent plans and recovery. Ordinary tests run
the cases through binary/string-format and decoded-text/reusable-format paths.

Another 535 M4 formatted observations now run through this executor, including
all six formerly deferred `record-padding` cases and the all-256-unit internal
character transport case. Original M1/M3/M4/M5 evidence remains unchanged.
M8 adds 100 A-to-real storage cases and complete source-operation witnesses in
the [integration evidence](../tests/fixtures/reference/phase1.json).

```powershell
python tools/probe_formatted.py --compiler gfortran --output-dir build/formatted-reference
python -m pytest tests --run-reference --fortran-compiler gfortran
python examples/explicit_formats.py
```

Capture writes a candidate artifact, without replacing reviewed evidence.
Source/catalogue hashes, compiler identity, flags, commands and raw conditions
accompany it. Only successful oracle reads expose destination values.
