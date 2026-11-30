# M14 distribution integrity qualification

This local check passed for base commit `2bc5ba2`, with the qualification
changes identified in the [machine-readable receipt](m14-distribution-2bc5ba2.json).
Both artifacts used CPython 3.11.0 on Windows and the production installed-wheel
qualification entry point. The updated remote CI matrix has not yet run.

## Archive results

The original and source-rebuilt wheels contain the same 34 uncompressed
members. The audit checks all 29 runtime resources against checkout bytes:
every module, both named processor profiles, both complex supplements and
`py.typed`. It checks pure-Python wheel tags, metadata and every wheel RECORD
entry's coverage, SHA-256 and size. ZIP timestamps and compression may differ.

The source archive contains 254 files and passes 144 required-file checks,
including runtime files, build configuration, test helpers, fixtures and
documentation. Required files match the checkout, and local environments and
cache files are excluded. The existing MIT license is now explicitly declared
in package metadata and included unchanged in both distributions. The LAPACK
corpus notice is preserved in the source archive alongside its inputs; those
third-party test inputs are not installed by the runtime wheel.

Package metadata declares no third-party runtime requirements. The build
backend minimum is now setuptools 77.0.3 to support the SPDX license expression
and license-file metadata. Python build tools are needed to build from source;
a Fortran compiler is not needed to build or install the reader.

## Independent installed results

| Check | Original wheel | Wheel rebuilt from source archive |
| --- | --- | --- |
| Compiler-independent regression suite | 26,445 passed | 26,445 passed |
| Explicitly excluded native checks | 16 | 16 |
| Examples | All 11 passed | All 11 passed |
| Executable documentation | All 28 Python blocks passed | All 28 Python blocks passed |
| Runtime dependencies | Standard library only | Standard library only |

Each artifact gets its own fresh example/documentation environment and a
separate regression environment. Examples run with an empty executable PATH
and no development packages. Regression environments install only the wheel
and pinned pytest/jsonschema test tools; installed package bytes are checked
against that wheel before test helpers are loaded. The checkout's `src`
directory is never added to the test interpreter path. Only the explicitly
excluded native checks may skip. Native execution belongs to the separately
recorded [functional correctness check](m14-functional-d1cec45.md).

The suite includes 35 new archive regressions covering missing or changed
resources/licenses, invalid metadata/runtime requirements, damaged RECORD
entries, unexpected installed files, source drift, duplicate members and
rebuilt-content differences. A failed inspection also retains a failed JSON
report. Library implementation files and the public API baseline are unchanged.

## Persistent CI gates and evidence

The distribution job now inspects and compares both wheels, then uploads
`distributions`, `rebuilt-distributions` and `distribution-integrity` artifacts.
Each of the 20 selected host/Python jobs independently installs and qualifies
both wheels. Its evidence has `original/` and `rebuilt/` trees with separate
runtime reports, distribution reports, installation receipts, JUnit results
and subprocess logs. The rebuilt check runs after an original failure when
its download succeeded and the job was not cancelled. Workflow syntax passes
actionlint. Workload measurements continue to use the original wheel.

Raw inspection/build logs, both tested wheels and the common source archive,
per-artifact qualification logs/reports, test-tool wheels and exact changed
qualification inputs are preserved in
`build/verification/m14-distribution-2bc5ba2.zip`. Its size and hash are in the receipt.
This local build artifact is not committed. The receipt records all archive
hashes, member hashes, license hashes, commands and excluded native checks.

This completes the local distribution-integrity check and closes the missing
rebuilt-wheel qualification path in CI. The next full remote CI run and the
remaining M14 release gates still require acceptance; this does not qualify
a final 1.0 release artifact or publish a package.
