# M14 typing and executable examples qualification

This check passed for base commit `4f0b911`, with the qualification input
changes recorded in the [machine-readable receipt](m14-typing-examples-4f0b911.json).
The local host used CPython 3.11.0 on Windows and mypy 2.4.1, matching the
project's minimum Python target and pinned checker.

## Installed-package results

| Check | Built wheel | Wheel rebuilt from source archive |
| --- | --- | --- |
| Strict consumer files | 3 passed | 3 passed |
| Invalid calls | All 24 rejected with exact expected diagnostic codes | All 24 rejected with exact expected diagnostic codes |
| Runnable examples | All 11 passed | All 11 passed |
| Executable documentation | All 28 Python blocks across 13 documents passed | All 28 Python blocks across 13 documents passed |

Each artifact used its own newly created typing environment. The unchanged
consumer-checking tool and four input files were copied into a consumer
workspace without a `src` directory. The project configuration retained its
strictness, target version and import policy; only `mypy_path` was cleared so
the checker resolved the installed package. Verbose import logs verified that
`fortranread` came from that environment's site-packages, and every installed
package file was compared with its wheel member. The wheel's `py.typed` marker
was present. Imported implementation bodies retain the documented
`follow_imports="silent"` policy; this is not a claim that every internal module
passes strict checking.

Runtime examples and documentation ran in separate clean installations with
an empty PATH, no Fortran compiler, no development dependencies and no runtime
dependencies beyond Python's standard library. Documentation blocks run in
their document order, preserving within-document context. All Python fences in
tracked Markdown files are now covered. Both wheels contained identical member
names and bytes after the offline source-archive rebuild.

## Coverage corrections

The three design-document examples now include their imports, input data and
assertions and are part of the persistent distribution check. This raises its
documentation coverage from 25 to 28 blocks. The static consumer accepts a
library-provided `ReadContext` parameter rather than constructing one, preserving
the agreed boundary around its unsupported constructor. No library runtime,
public signature, baseline or negative diagnostic expectation changed.

## Evidence and remaining scope

The receipt records per-artifact results, package/source hashes, commands and
the complete example/document inventory. Raw logs, consumer configurations,
type-checker import traces, qualification scripts and tested distributions are
retained in `build/verification/m14-typing-examples-4f0b911.zip`; its hash and
size are recorded in the receipt. This local build artifact is not committed.

The source consumer gate and runtime distribution gate remain reproducible:

```console
python tools/check_typing.py
python -m build
python tools/check_distribution.py
```

This completes the local typing/examples check for both distribution paths.
The next full CI run and the remaining M14 release checks retain their own
acceptance requirements; this record does not declare 1.0 released.
