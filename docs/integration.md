# Composing read operations

A formatted connection can alternate list-directed and explicit statements.
Each call finishes its own advancing READ. A subsequent internal read is a
separate operation over a character value; it does not consume another record
from the external file.

```python
from io import BytesIO
from fortranread import Character, FortranReader, Integer, Real

with FortranReader.from_stream(BytesIO(b"2 1.25 extra\n0042\n0012  2.50\n")) as reader:
    assert reader.read(Integer(), Real(8)) == (2, 1.25)
    assert reader.read(Integer(), format="(I4)") == (42,)
    text, = reader.read(Character(12), format="(A)")
    with FortranReader.internal(text) as internal:
        assert internal.read(Integer(), Real(8), format="(I4,F6.2)") == (12, 2.5)
```

The [integrated example](../examples/integrated_reads.py) also demonstrates
recovery and the next read. All engines use the same destination plans,
conditions, definition state and lifecycle. A detailed I/O failure invalidates
all effective destinations, including real metadata assigned before the error.
The convenience API raises with that same result.

External input errors and Python dependency aborts require explicit recovery.
REWIND or resynchronization establishes a new known position on a source that
supports it. Forward-only sources cannot recover this way. Ordinary internal
I/O conditions instead permit the next statement's mandated restart; a Python
plan abort still requires explicit recovery. BACKSPACE around external endfile
first moves before endfile, then across the preceding data record.

File form is a connection choice. Use `form="unformatted"` with `format=None`
for binary input; a formatted connection cannot change form from one READ to
the next. The Python API requires a supplied path or stream and does not invent
Fortran unit numbers or filenames.

# Compatibility evidence

The [operation catalogue](coverage/README.md) links every audited operation to
an executable plan and native witness. Its 430 locations have 448 witnesses:
one per location, plus zero- and one-count variants for nine dependent lists.
These preserve the original input-list expressions, destination kinds and
formats, with small arrays and explicit external integer state. They validate
input operations rather than complete scientific-program execution.

Four locations use GNU's legacy A-to-real storage extension. The reader supports
this as an explicit processor policy, preserving bytes through the exact real
carrier. It does not parse those character units as numbers. Another 100 native
cases check widths, short/empty fields, both real kinds, NaN payloads and internal
versus external records.

Ten binary locations rely on connection state outside the local binary branch.
The native probe confirms an unopened numeric unit 53 is implicitly connected
as UNFORMATTED to `fort.53`; an existing formatted connection produces ERROR.
The catalogue records this assumption. Python callers explicitly select their
binary source, so they can reproduce the read without emulating the application's
unit-opening conventions.

The [capability matrix](coverage/phase1-features.json) links the general contract
to generic tests and reviewed evidence. Frozen witnesses run without a compiler;
the live reference test regenerates and compares the same cases on the named
GNU build. New compiler observations are candidates for review, not automatic
changes to expected behavior.
