# Fortran input reader design

Status: working design, 2026-11-27.

The project will provide a generic Python library for reproducing Fortran input
operations. Its first phase is defined by the read operations in the supplied
TLUSTY and SYNSPEC source versions. The current repository contains the design,
the static source inventory and packaging scaffolding. Reader behavior has not
been implemented or validated.

## 1. Confirmed decisions

| Decision | Basis |
| --- | --- |
| Behavioral compatibility is the primary objective. | Project brief and discussion. |
| The library remains independent of TLUSTY and SYNSPEC. | Project brief and discussion. |
| Callers supply explicit Fortran type descriptors. | User decision; Python built-in type objects are excluded from read arguments. |
| Phase one covers all read operations in the two supplied source versions. | User decision; optional and scratch-file branches are included. |
| GNU Fortran 15.1.0 is the first validation reference. | User-supplied version, also checked locally. |
| Source parsing and application control flow are outside the runtime library. | Project brief and discussion. |

API names and signatures below remain proposals unless identified as confirmed.
Scaffold choices such as Python 3.11+, the package name and setuptools are
initial implementation choices, not a completed compatibility specification.

## 2. Compatibility contract

Given equivalent input, destination types, initial destination state, connection
modes, file state and read operations, reproduce the observable Fortran behavior
where it is defined. This includes assignments, unchanged destinations,
conversion, fixed character lengths, records consumed, subsequent position and
I/O conditions.

Choose and document a language-standard baseline before implementing semantic
rules. The publicly available Fortran 2023 working draft is a research reference,
not an assertion that the library implements all of Fortran 2023.

Keep three categories separate:

1. Standard-defined requirements.
2. Processor-dependent behavior resolved by a documented target profile.
3. Explicitly supported compiler extensions.

Some behavior cannot be represented as a portable value or position. The
working draft specifies undefined input destinations following an input error
and an indeterminate file position following an I/O error. Observed assignments
before failure do not establish that those destinations remain usable.
End-of-file and end-of-record have their own rules and must be handled
separately. See reference [1], section 12.11.

A profile does not authorize arbitrary emulation of undefined application
behavior. The invalid substring storage in the motivating TLUSTY example is
outside the reader's contract.

## 3. First reference configuration

The supplied TLUSTY build command is:

```text
gfortran -fno-automatic -fno-align-commons -ffixed-form -fcheck=mem -O3 -Wall -o tlusty.exe tlusty205.f
```

The compiler reports GNU Fortran (GCC) 15.1.0. The locally checked target triple
is `x86_64-w64-mingw32`. The actual SYNSPEC build command has not been supplied;
do not label the TLUSTY command as a verified SYNSPEC build configuration.

The command has no default-kind promotion flags. Nevertheless, source
declarations determine each destination. TLUSTY's `IMPLIC.FOR` starts with
`IMPLICIT REAL*8 (A-H,O-Z), LOGICAL*1 (L)`; SYNSPEC's `PARAMS.FOR` establishes
eight-byte implicit reals, and individual routines also declare logical types.

A small compiler probe must establish supported kinds, storage sizes, integer
ranges, real radix/precision/range and character properties. Record relevant
runtime settings, external-file encoding and newline conventions. The profile
must not assume that a kind number universally equals a byte count.

Preserve the supplied flags in source-derived reference builds. Smaller oracle
programs may use documented test-specific flags, including free source form,
provided that the relevant types and runtime configuration are equivalent.

## 4. Phase one scope

The initial fixed-form static audit found:

| Source | List-directed | Explicit format | Unformatted | Total |
| --- | ---: | ---: | ---: | ---: |
| TLUSTY | 208 | 24 | 15 | 247 |
| SYNSPEC | 144 | 39 | 0 | 183 |
| Total | 352 | 63 | 15 | 430 |

Counts refer to statement locations, including conditional branches. Their
presence is not proof of reachability, a valid connection at runtime or correct
behavior. The audit preserves the destination expressions but has not resolved
every destination's type and kind.

Required behavior includes:

- External advancing sequential list-directed input.
- Internal character-file input, including formatted extraction from buffers.
- The explicit formats used in these sources, including A, I, F, E, X,
  repetitions, nested groups, record transitions and format reversion.
- Empty input lists and their record effects.
- Scalars, mixed lists, arrays and nested implied-DO destination sequences.
- Destination counts that depend on earlier values in the same statement.
- Sequential unformatted input in the GNU reference representation.
- REWIND and BACKSPACE where required, including unformatted records.
- The required intrinsic destination kinds and fixed character lengths.
- END and ERR conditions, null values, slash termination, EOF state and
  the relevant recovery and position effects.

Namelist, nonadvancing input, direct access and stream access were not found in
the audited sources and includes. They remain later-phase features unless the
source audit changes. Complex kinds or character kinds absent from the resolved
read destinations need not be implemented merely to complete a type hierarchy.

All 430 sites must be accounted for. If a site operates on invalid state or a
nonconforming input path, record the evidence and its applicable condition or
undefined state. Do not silently drop it from coverage or invent a successful
result.

## 5. Application boundary

The library owns input interpretation and state transitions. The caller owns:

- Parameter names, default parameter values and scientific constraints.
- GETWRD and other application-specific string processing.
- Computations and application branches following a read.
- The loop bounds and destination descriptions supplied to the reader.
- Producing or supplying data written to an application's scratch files.

Reading TLUSTY's binary scratch records is in phase one. Recreating its solver
to produce those records is not necessary. Tests can use synthetic records
written by a small Fortran reference program.

A public Fortran writer is not part of the current scope. Reference programs
may write test fixtures. File state supplied after external writes must be
explicit, and source buffering must not hide newly supplied data.

## 6. Public API direction

### 6.1 Explicit destinations

Only library-defined destination descriptors are accepted. Tentative names are:

```python
Integer()
Integer(kind=4)
Real()
Real(kind=8)
DoublePrecision()
Logical(kind=1)
Character(length=80)
```

Default descriptors resolve through the chosen target profile. An explicit kind
resolves through that profile's mapping. Character length and input field width
are independent. Unsupported kinds must be reported rather than approximated.

Python integer, float, boolean or string type objects are not aliases for these
descriptors. The representation of returned values is a separate decision:
Python scalar values may carry an appropriately checked and rounded Fortran
value without becoming destination declarations.

### 6.2 One call per statement

A proposed convenience surface is:

```python
with FortranReader("input.dat", profile=profile) as reader:
    teff, grav = reader.read(Real(kind=8), Real(kind=8))
    lte, ltgrey = reader.read(Logical(kind=1), Logical(kind=1))
    text, = reader.read(Character(length=80), format="(A)")
```

The default operation is list-directed. A supplied format selects formatted
execution. Each call preserves the complete statement boundary and its record
effects. An empty destination list is valid where the equivalent Fortran read
is valid.

The exact constructors and status interface remain open. A tuple-returning
convenience method and a detailed result method should use the same engine.
Neither interface may expose invalid partial results as successful values.

### 6.3 Dependent destination lists

SYNSPEC contains:

```fortran
read(55,*,err=8,end=8) nmlist,(iunitm(ilist),ilist=1,nmlist)
```

A static destination sequence fully expanded before the operation starts is
insufficient. The input-list execution mechanism must be able to resolve a
subsequent count using the value already assigned earlier in that statement.
Formatted examples in the source have this dependency too.

Investigate a small declarative read plan or a controlled callback/generator
interface. Callers provide the dependence in Python; the library does not
interpret Fortran expressions. Do not split the operation into two advancing
reads. Define behavior when the count is null, initially unspecified, invalid
or made undefined by a failed operation before freezing this API.

### 6.4 Arrays

Array requests must resolve to an ordered sequence of scalar destinations.
Preserve Fortran element order and the explicitly requested implied-DO order.
A multidimensional Python shape must not silently impose row-major ordering.

NumPy integration is optional and undecided. The core must not require NumPy
solely to describe a destination or return a small scalar result.

## 7. Architecture

Start with a small number of cooperating components:

| Responsibility | Required state or behavior |
| --- | --- |
| Source and connection | External or internal source, access/form modes, capabilities, encoding and ownership. |
| Record position | Record boundaries, cursor, EOF/endfile state and supported repositioning. |
| Destination description | Type, kind, length, initial state and ordered or dependent input list. |
| Read execution | Per-statement format state, repetition, destination progress and completion. |
| Interpretation and conversion | Destination-aware list parsing or format execution, followed by target conversion. |
| Result reporting | Values, definition state, normalized condition, position knowledge and diagnostics. |
| Target profile | Processor-dependent mappings, supported extensions and reference configuration. |

These are responsibilities, not a requirement for seven frameworks or classes.
Introduce modules as implementation needs become concrete.

A source/record layer must be shared by the text input executors. Unformatted
input uses its own record decoding path while preserving the same statement and
result model where applicable.

List-directed parsing must be destination-aware. Repetition state, complex
syntax, character delimiters, nulls and mode-dependent separators rule out a
design in which every token is first interpreted without knowing its
destination. A low-level scanner may still supply lexical primitives.

Do not flatten the file into one global token stream. Statement completion
must perform the appropriate record transition and discard any unused suffix
where required.

## 8. Source and position model

Use distinct construction paths for external text streams, external binary
streams and internal character files. An in-memory external stream is not
automatically an internal Fortran file.

For internal files, model a scalar character object as one fixed-length record,
or an array of character objects as fixed-length records with a common element
length. Do not silently split a scalar string into records at newline
characters. Each internal data-transfer statement starts at the beginning of
the internal file; it is not an ordinary persistent external-file cursor.
Confirm these details against reference [1], section 12.4, and the oracle cases.

Sequential forward input should work with nonseekable sources. REWIND and
BACKSPACE require a capability check; do not require every source to seek or
buffer an unbounded history. Backspacing across EOF/endfile needs separate
tests from backspacing an ordinary record.

Track record/column diagnostics separately from physical byte positions.
External encoding and newline translation must not change Fortran character
widths accidentally. Decide text decoding and default-character representation
through target probes before claiming compatibility for that repertoire.

A file position may be known, indeterminate or unavailable as a physical byte
offset. Diagnostic coordinates must not be advertised as a portable recovery
position after an error. Define which explicit repositioning operations can
restore usable state.

## 9. Values and destination state

A successful read can leave destinations unchanged. Provide an unambiguous
UNCHANGED marker when initial values were not supplied, and investigate a
separate interface accepting initial values.

Keep these concepts distinct:

- Assignment occurred and produced a defined value.
- No assignment occurred; known initial value and state are retained.
- No assignment occurred; the caller did not specify the initial value/state.
- The applicable Fortran semantics make the destination undefined.

Lack of a supplied initial value is not automatically evidence of Fortran
undefinition. A single UNCHANGED or None value must not erase these distinctions
in the detailed result.

Python input values supplied as initial state must be validated against their
destination descriptors. No implicit zero, false or blank initialization is
allowed.

Partial parser progress can be recorded for diagnostics, but only values
guaranteed usable by the relevant semantics belong in the ordinary result.
State changes and record consumption must not be rolled back merely because
the Python implementation raises an exception.

## 10. Numeric and character conversion

List-directed syntax must cover the applicable separators, repetitions, nulls,
slash termination, E and D exponents, logical values, quoted and permitted
unquoted character values, doubled delimiters and character data continued
across records. Establish decimal, blank, padding and rounding defaults from
the selected connection semantics and profile. Compiler-specific spellings,
including accepted special real values, need separately identified tests.

Integer conversion must enforce the target destination range. Real conversion
must honor the target representation and applicable input rounding mode.
Do not treat converting through Python float and then narrowing as a fidelity
guarantee. Establish a tested conversion strategy before implementing it.

Retain signed zero where required; characterize underflow, overflow and special
values. Unsupported extended real formats must fail explicitly. Separate
standard requirements from GNU-specific accepted spellings and diagnostics.

For character input, apply the rules of the input operation, not generic string
assignment. In particular, A editing can select the rightmost characters of a
field wider than the destination, while list-directed character input retains
the leftmost characters when truncation applies. See reference [1], sections
13.7.4 and 13.10.3.

Validate field consumption, padding, short records and destination length
independently. Do not strip strings or normalize embedded separators.

## 11. Sequential unformatted input

Characterize the GNU reference format with generated files: record markers,
endianness, chained subrecords, primitive representations and record-length
failures. Reference [3] describes GNU's layout; observations must still be tied
to the selected toolchain and runtime settings.

TLUSTY reads both complete matrices and a single element from larger records.
A successful short read must position the source as the equivalent Fortran
statement does. BACKSPACE must operate on logical records, including a logical
record split into subrecords.

This is typed decoding of a selected binary I/O representation, not general
Fortran memory-layout emulation. Do not infer a binary file's type layout from
its contents without destination descriptions.

## 12. Conditions and diagnostics

Normalize success, end-of-file, end-of-record and I/O errors. Distinguish syntax,
conversion and range details when justified by the selected semantics and
target behavior.

Invalid Python API use, an unsupported feature and invalid reader state are
separate library errors. They must not masquerade as a Fortran END or ERR
condition.

The supplied sources use END and ERR specifiers; the audit found no IOSTAT or
EOR specifiers. Preserve distinct normalized EOF and error conditions even
where an application branches to the same label for both.

Do not promise universal numeric IOSTAT values or exact compiler message text.
Any raw target-specific status codes exposed later need explicit profile and
test coverage.

Diagnostics should identify the source, routine or statement ID where provided,
record, column, expected destination, relevant input span and failure reason.
Offer bounded source excerpts; consuming the rest of a stream merely to build
an error message is unacceptable.

## 13. Existing libraries

Evaluate existing components before selecting a dependency:

- fortranformat provides explicit-format record reading and compiler-generated
  tests, but documents an Intel compiler compatibility target [4].
- f90nml reads and writes namelist data and documents ambiguities when type and
  bounds information are absent [5].

Neither has been adopted. Evaluation must test destination kinds, character
lengths, record transitions, format reversion, positioning and conditions
against this project's contract. A component may be useful for format parsing
without owning the library's read state or conversion policy.

## 14. Validation and acceptance

Use small Fortran reference programs as executable observations, with the
language reference determining whether an observation is a requirement, a
processor choice, an extension or behavior outside the contract. A compiler
observation alone does not redefine the standard.

Each oracle fixture should record input bytes or internal records, destination
declarations, initial states, connection/read operations, compiler identity,
flags, runtime settings, expected condition and the valid observable results.
Record floating-point bit representations or an equivalent exact encoding
where feasible, not merely formatted decimal output.

Test read sequences and subsequent positioning, including:

- Reads spanning records and unused record suffixes.
- Empty lists, blank records, repetitions, nulls and slash termination.
- Character padding, truncation, delimiters and continued character data.
- Numeric boundaries and conversion modes for every required kind.
- Explicit formats, nested repetition, reversion and record transitions.
- Internal-file statement restarts and internal EOF.
- Defined failure state, EOF/endfile transitions and recovery operations.
- Binary complete and partial record reads, subrecords and backspacing.
- Input-list counts resolved earlier in the same operation.

Maintain a coverage mapping for every inventory statement ID, containing its
resolved destinations, source state requirements, equivalent Python operation,
fixture references and support status. Group equivalent statement patterns in
tests, but do not omit sites with distinct kinds, formats or dependencies.

Phase one is complete only when all 430 sites are accounted for, required
semantics are implemented, the source coverage mapping has no unexplained
gaps, reference tests pass on the recorded toolchain, and installation works
without a Fortran compiler.

A list-directed-only milestone is intermediate work, not phase-one completion.

## 15. Delivery sequence

1. Design, source baseline and package scaffold. This repository starts here.
2. Resolve destination declarations and target properties; implement the oracle
   harness and coverage mapping.
3. Implement shared record/read state, explicit types, conversion and
   list-directed operations, including dependent input lists.
4. Implement the required explicit formats, internal files and positioning.
5. Implement sequential binary input and complete source-site validation.

Each stage remains reviewable. Do not create application-specific parsing or
premature performance infrastructure to complete a reader milestone.

## 16. Open decisions

- The language-standard baseline and precise GNU extension policy.
- The profile construction and persistence interface.
- Tuple results, detailed status results, exceptions and initial-value syntax.
- The dependent-destination API.
- Returned scalar representations and optional NumPy integration.
- The real conversion backend and supported character repertoire.
- The format-parser implementation or dependency choice.
- Public distribution name availability and a project license.

## 17. References

1. [J3/23-007r1, Fortran 2023 working draft](https://j3-fortran.org/doc/year/23/23-007r1.pdf),
   especially sections 12 and 13.
2. [GNU Fortran 15.1 dialect options](https://gcc.gnu.org/onlinedocs/gcc-15.1.0/gfortran/Fortran-Dialect-Options.html),
   [kind parameters](https://gcc.gnu.org/onlinedocs/gfortran/KIND-Type-Parameters.html)
   and [code-generation options](https://gcc.gnu.org/onlinedocs/gfortran/Code-Gen-Options.html).
3. [GNU sequential unformatted file layout](https://gcc.gnu.org/onlinedocs/gfortran/File-format-of-unformatted-sequential-files.html).
4. [fortranformat project](https://github.com/brendanarnold/py-fortranformat).
5. [f90nml type and indexing notes](https://f90nml.readthedocs.io/en/latest/notes.html).

The GNU links without a versioned path are living documentation. Use recorded
15.1.0 probes to establish the actual reference behavior.

The exact local scientific sources, hashes, inventory method and limitations
are recorded in [the phase-one source audit](phase1-source-audit.md).
