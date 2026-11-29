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
| `Lw` | Convert a logical field from an optional period followed by T or F, after leading ASCII spaces; ignore the rest of the field. |
| `Ew.d`, `Dw.d`, `ESw.d`, `ENw.d` | Real input with the same decimal interpretation as F. E/ES/EN also accept an `Ee` exponent-width parameter, with no input effect. |
| `Gw.d`, `Gw.dEe` | Dispatch by destination: integer as I, real as F/E, logical as L, character as Aw; complex uses two real component edits. |
| `kP` | Set the signed decimal scale factor; the initial value is zero. |
| `nX`, `TRn` | Move forward `n` columns without crossing a record. |
| `Tn` | Position at column `n`, relative to the current record's left tab limit. |
| `TLn` | Move left by `n` columns, stopping at the left tab limit. |
| `:` | End format control if the effective destination list is exhausted. |
| `/`, `r/` | Advance one or `r` records. |
| `r` before a data edit or parenthesized group | Repeat that edit or group without expanding it into a large intermediate array. |
| `BN`, `BZ` | Select null/zero interpretation of blanks in numeric fields. |
| `DC`, `DP` | Select comma/point decimal interpretation. |
| `RU`, `RD`, `RZ`, `RN`, `RC`, `RP` | Select up, down, zero, nearest, compatible or processor-defined input rounding. |

I requires an integer destination, L requires a logical destination, and
F/E/D/ES/EN require a real destination. G uses the destination's declared
family; its digits, exponent width and scale have no effect for integer,
logical or character destinations. G character fields use A's rightmost-unit
and padding rules. A ordinarily transfers character values. The verified GNU profile
also supports A input into `Real(4)` and `Real(8)` as a legacy storage extension.
A bare A uses the real's storage byte count; Aw resizes the available character
units by the same rightmost-unit/padding rules as character A input, then decodes
those bytes without numeric conversion. Exact bits and NaN representations
survive, with `RealInfo.rounding=None`. `profile.formatted_policy` advertises
this through `a_real_storage_kinds`.

Other mismatches, including A into integer or logical storage, produce an
`ERROR` result with an indeterminate resulting position. General storage
association is outside the scope. The typed L contract requires logical
destinations even where GNU permits unchecked transfers into other storage.
A complex destination consumes two successive real edits; F/E/D/ES/EN/G
can be mixed, with controls and reversion between components. Colon cannot
terminate before its imaginary component. A/L/I component storage transfers
remain outside the typed contract; see [complex reads](complex.md).

Widths, repeat counts and X/T/TL/TR positions are positive; fractional,
minimum-digit and E/ES/EN/G exponent-width counts may be zero. A scale factor
requires an explicit integer, which may be signed or zero. Integer minimum digits cannot exceed the field width.
Zero-width numeric or explicit A fields are invalid for input; a bare A can
derive zero from `Character(0)`. The verified GNU extension `X` means `1X`.

G input requires a nonzero field width and a `.d` parameter, including for
nonreal destinations; G0 is an output form and is rejected. D does not accept
an exponent-width suffix. T/TL/TR, P and colon do not accept repeat prefixes;
the integer before P is its scale factor.

Commas separate items, except that they can be omitted before or after a bare
slash or colon, and after P immediately before a real edit (including a repeated
one), as in `(1PE12.3)` or `(-2P2D8.2)`. Finite nested groups are supported.
Other families, including B/O/Z, EX, sign controls, unlimited groups and
character-string editing, raise `UnsupportedFeatureError` before consumption.
Malformed specifications raise `ValueError`; incorrect argument types raise
`TypeError`. Parameters above 2,147,483,647 and nesting deeper than 100 groups
are explicit implementation limits and raise `UnsupportedFeatureError`.

## Scale factors and general editing

For real input without an explicit exponent, `kP` multiplies the interpreted
decimal value by `10**(-k)`. Implied fractional digits still apply when no
decimal symbol appears. An E, D or Q exponent letter, or a signed exponent
without a letter, suppresses scale-factor application. The scale is applied
exactly before target rounding. Special Inf/NaN spellings retain their usual
classification. These are input rules; the output distinctions between
scientific ES and engineering EN editing do not change input conversion.

```python
from fortranread import Character, Format, FortranReader, Integer, Logical, Real

layout = Format("(L1,1PD4.2,0P,ES4.2,EN4.2,G2.0,G6.0)")
with FortranReader.internal("T1.252.003.0012abcdef") as reader:
    assert reader.read(Logical(), Real(8), Real(8), Real(8), Integer(), Character(4),
                       format=layout) == (True, 0.125, 2.0, 3.0, 12, "cdef")
```

Scale and mode controls persist across slash and reversion within one read.
They reset for the next statement. A `Format` stores syntax, with no mutable
execution modes. The language rules are described in the
[Fortran 2023 draft](https://j3-fortran.org/doc/year/23/23-007r1.pdf),
sections 13.7.3, 13.7.5 and 13.8.6; processor deviations are recorded below.

## Column positioning and colon control

T, TL and TR reposition within the buffered record. They neither cross a
record boundary nor seek the underlying stream, so left tabbing also works on
forward-only input. Columns and the left tab limit are logical character-unit
positions, independent of byte offsets and decoded-text seek cookies.
Ordinary advancing input starts with a left tab limit at column one.

Colon checks the remaining *effective* destinations, including dependent and
zero-trip plan groups. When none remain, it stops all subsequent controls in
that statement; otherwise it has no effect. Each dependent count is evaluated
once when plan expansion reaches it.

```python
from io import BytesIO

with FortranReader.from_stream(BytesIO(b"12345\nNEXT\n")) as reader:
    assert reader.read_array(Integer(), count=3, format="(T3,I1,TL3,I1,TR2,I1,:,/)") == (3, 1, 4)
    assert reader.read(Character(4), format="(A)") == ("NEXT",)
```

Without colon the trailing slash advances another record before completion.
An empty effective input list can still execute positioning controls before
reaching colon. Native end-of-record positioning exceptions are described below.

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
- Real, logical and character editing use the available field. Under F4.1 with BZ,
  internal `"1"` gives 0.1 while `"1 "` gives 1.0. A10 into a six-character
  destination from `"AB"` gives `"AB    "`. Complete wide fields still retain
  their rightmost destination-length units.
- In external numeric and logical fields with DECIMAL=POINT, comma ends the field early
  and the next field starts after it. Internal fields retain the comma as
  data. In DECIMAL=COMMA, semicolon does not act as a formatted separator.
  This differs from list-directed separator rules.
- External PAD=NO on a short terminated record returns raw IOSTAT -2. For
  these advancing reads the public condition is `ERROR`, not a nonadvancing
  EOR event. A short unterminated external record instead detects EOF. X
  positioning beyond a terminated record enables subsequent virtual blanks;
  X/TR reaching an unterminated record's end with PAD=NO detects EOF, even
  when trailing. More generally, completion of an advancing explicit read on
  an unterminated external record with PAD=NO reports EOF, even if its fields
  were available; the statement's destinations become undefined.
- A nonempty internal record permits padding even with PAD=NO. A zero-length
  numeric or character data read with PAD=NO detects EOF. An empty logical
  field instead reports ERROR. With PAD=YES, zero-length scalar
  files and the initial position of an empty record array supply virtual blanks.
- Scalar internal slash controls defer exhaustion until a transfer needs a
  record. Array internal slash/reversion checks record bounds immediately.
  Zero-length scalar padding can continue through reversion; array reversion
  still checks its extent.
- An empty explicit input list with no positioning/data edit can detect EOF
  while discarding an unterminated external record. This differs from an
  empty list-directed statement on the same nonempty record.
- Formatted L/G logical input skips ASCII spaces, accepts an optional period
  immediately followed by T/F, and ignores all suffix content. A leading tab,
  a blank field or a space between period and T/F is an error. BLANK=ZERO
  does not turn an empty logical field into false.
- Real editing checks the effective decimal exponent after scale and implied
  digits against the measured magnitude limit 9999. An explicit exponent can
  therefore be outside that limit if implied digits bring it back within it.
  Under BZ, spaces after an Inf/NaN spelling become zeros and invalidate it.
- Tabbing beyond a terminated record and back can leave GNU's end-of-record
  state active even when its physical cursor points inside that record. Fields
  can then receive virtual blanks, while the following READ reuses a suffix of
  the buffered record. The source retains one record and its logical position
  to reproduce this behavior without seeking; that suffix start becomes the
  next statement's left tab limit. This is measured processor behavior, not a
  portable Fortran positioning rule. LF, CRLF, lone CR, following T1 reads and
  BACKSPACE have separate regression sequences.

The immutable `profile.formatted_policy` describes these choices; supported
operations include `"explicit-formatted"` and `"list-directed"` for the verified
build and measured model. Historical profile JSON remains unchanged.

## Source and result boundaries

An internal scalar and a one-element record array remain distinct source
forms. Internal CR, LF, NUL and byte 0xff are preserved by A editing. Each
ordinary internal statement restarts, including after EOF or input error;
Python aborts require explicit resynchronization.

The source layer exposes `internal_scalar` and fixed `record_length` alongside
`record_count`. `skip()` and `position_column()` move a logical cursor within
a record or beyond its physical suffix, without inventing bytes or crossing
a record. Such virtual positions have no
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
groups and counts, plus a lazy format cursor. It now covers the data families
and controls listed above directly. This keeps parser memory proportional to the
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

M10 adds [2,095 native sequences](../tests/reference/extended_formats_cases.py)
and a separate [reviewed artifact](../tests/fixtures/reference/extended-formats.json).
They cover every added family, supported kinds, scale/exponent boundaries,
active modes, zero-length characters, all character units, dependent plans,
positioning, colon, nested reversion and next-read/recovery behavior. Ordinary
tests replay them 4,431 times across binary, decoded-text and forward-only
transports, using both strings and reusable formats. All earlier evidence
remains byte-for-byte unchanged. The
[format-family example](../examples/format_families.py) runs without a compiler.

```powershell
python tools/probe_extended_formats.py --compiler gfortran --output-dir build/extended-formats-reference
python tools/probe_formatted.py --compiler gfortran --output-dir build/formatted-reference
python -m pytest tests --run-reference --fortran-compiler gfortran
python examples/explicit_formats.py
python examples/format_families.py
```

Capture writes a candidate artifact, without replacing reviewed evidence.
Source/catalogue hashes, compiler identity, flags, commands and raw conditions
accompany it. Only successful oracle reads expose destination values.

M11 [complex evidence](../tests/fixtures/reference/complex.json) verifies paired
real edits, G components, per-component modes/scale, pending-imaginary colon,
reversion and shared failure/recovery. It also extends measured lone-CR
completion behavior: without an already detected EOR, advancing completion
discards through the next LF. This may consume later CR-delimited data; the
resulting position and following read reflect that discard. M13 generated
evidence adds the corresponding reversion behavior: the lone-CR remainder is
discarded through LF before reversion acquires another record. Completing an
empty formatted input list or PAD=NO read reports EOF if that discard exhausts
the file. A transferred PAD=YES field can finish successfully and leave EOF for
the following read. The exact reviewed internal logical-field boundary is
recorded in [reliability evidence](reliability.md); the library requires a
logical prefix within the field and rejects an empty logical field.
