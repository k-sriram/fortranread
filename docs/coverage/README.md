# Phase 1 operation catalogue

[phase1-operations.json](phase1-operations.json) resolves the types required by
the frozen [source inventory](../audit/phase1-read-inventory.json) and maps every
location to a supported Python operation and compiler-backed regression.

The catalogue contains all 430 read locations. Destination declarations were
resolved using GNU Fortran 15.1.0's semantic dump, including local includes.
Counts, read forms, first destinations and explicit formats are checked against
the inventory before a mapping is accepted.

## Resolved requirements

| Requirement | Result |
| --- | --- |
| Integer kinds | 4 |
| Real kinds | 8 |
| Logical kinds | 1 and 4 |
| Character kinds | 1 |
| Character lengths | 1, 4, 10, 15, 20, 40, 80, 100 |
| List-directed locations | 352 |
| Explicit-format locations | 63 |
| Sequential unformatted locations | 15 |
| Internal-file locations | 3 |
| Empty input lists | 46 |
| Same-statement dependent lists | 9 |
| Completed API and regression mappings | 430 |
| Native source witnesses, including zero/one-count variants | 448 |
| GNU A-to-real storage extension locations | 4 |
| Resolved unit-53 connection assumptions | 10 |

Default real kind 4 is additionally needed by the generic default descriptor.
Feature groups overlap; their counts are not intended to sum to 430.

## Mapping fields

Each entry retains the inventory ID, source hash, routine, input-list
expressions, format and unit. Compiler-resolved destinations include type,
kind, character length, declared rank and the transfer expression. Implied-DO
control expressions and references to earlier destinations identify dependent
lists without attempting to execute the expressions.

`requirements_status` is `compiler-resolved`, `api_mapping_status` is
`implemented` and `regression_status` is `verified`. `api_operation` specifies
the source form, internal length, format and ordered destination plan. Each
field retains its transfer expression and exact declaration; each implied-DO
retains its index, lower/upper bounds and step. Runtime counts use defined
earlier destinations, with external application state explicitly supplied.

`regression` links each location to its case in
[phase1.json](../../tests/fixtures/reference/phase1.json). The development tool
generates native witnesses from the original input-list expressions and kinds,
using small arrays and external integer state equal to two. Nine dependent
lists additionally have zero- and one-count witnesses. The tests execute the
corresponding public `ReadPlan` and compare exact values and the following read
or internal restart. The four A-to-real locations are supported GNU extensions,
with another 100 generic native cases covering that storage behavior.

The [feature matrix](phase1-features.json) links the general capabilities to
generic tests and reviewed evidence. Tests check that every inventory feature
has coverage, every test link exists, every source ID is mapped and the generated
program and fixtures reproduce their recorded hashes. Source witnesses complement
the generic tests rather than replacing their boundary and grammar checks.

Ten unformatted locations retain their original audit questions for provenance,
with a separate `connection_resolution` marking each resolved. The local OPEN
belongs to the formatted branch. A native probe confirms GNU's unformatted
READ implicitly opens an unopened unit 53 as UNFORMATTED on `fort.53`; an existing
formatted connection instead fails. These reads therefore require that implicit
binary file or an externally prepared binary connection. Python explicitly
receives the desired path or stream and does not emulate unit-number discovery.

## Reproduction and limits

```powershell
python tools/catalogue_operations.py --compiler gfortran --output build/operation-requirements.json
python tools/probe_phase1.py --compiler gfortran --output-dir build/phase1-reference
```

The command verifies the frozen source and include hashes before and after
compilation and writes a candidate requirements catalogue. Inputs remain outside
this repository; `--source FILENAME=PATH`
can locate identical inputs elsewhere. A changed source requires a reviewed
inventory update rather than silent rebaselining.

The audit is syntax-only; the second command executes the bounded native
witnesses and writes candidate evidence plus a completed mapping. Neither tool
replaces reviewed files by default. M8 reran the source audit against the original
sources and includes: all 430 resolved requirements match the original catalogue.
The original inventory and M1-M7 reference evidence remain unchanged.

These tools do not execute the scientific programs or validate their computations.
Connection requirements, array capacities and external bounds remain caller
responsibilities. A successful bounded witness is not a claim that every
application execution path is valid or reachable.

The dump format is an internal GNU compiler interface, so the tool requires the
recorded compiler version and target and validates the mapping. It is a
development tool, not a production Fortran-source parser.
