# Phase 1 operation catalogue

[phase1-operations.json](phase1-operations.json) resolves the types required by
the frozen [source inventory](../audit/phase1-read-inventory.json). It is
implementation-planning evidence, not a report of completed reader features.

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

Default real kind 4 is additionally needed by the generic default descriptor.
Feature groups overlap; their counts are not intended to sum to 430.

## Mapping fields

Each entry retains the inventory ID, source hash, routine, input-list
expressions, format and unit. Compiler-resolved destinations include type,
kind, character length, declared rank and the transfer expression. Implied-DO
control expressions and references to earlier destinations identify dependent
lists without attempting to execute the expressions.

`requirements_status` is `compiler-resolved`.
`api_mapping_status` and `regression_status` remain pending for the input-engine
and integration milestones. These statuses must not be conflated.

Ten unformatted locations retain an explicit connection question: the branch
uses an implicit or externally prepared unit while the explicit OPEN in the
routine belongs to the formatted branch. This is a connection/reachability
assumption to resolve for source-path tests, not evidence that the operation
must be excluded or that it succeeds.

## Reproduction and limits

```powershell
python tools/catalogue_operations.py
```

The command verifies the frozen source and include hashes before and after
compilation. Inputs remain outside this repository; `--source FILENAME=PATH`
can locate identical inputs elsewhere. A changed source requires a reviewed
inventory update rather than silent rebaselining.

The audit is syntax-only. It does not execute the scientific programs or
validate their computations. Compiler diagnostics are summarized in the
provenance; successful syntax checks are not a claim that every source path is
valid or reachable.

The dump format is an internal GNU compiler interface, so the tool requires the
recorded compiler version and target and validates the mapping. It is a
development tool, not a production Fortran-source parser.
