# Generated, corpus and workload evidence

M13 extends the fixed semantic catalogues with reproducible generated recipes,
public application inputs and measured reader workloads. This first increment
has native Windows evidence. Generated coverage, dependency-aware reduction and
local workload sweeps are implemented. Native GNU/Linux review and fresh
cross-platform CI evidence remain prerequisites for completing M13.

## Generated comparisons

Generator version 1 uses SHA-256 counter draws and the seeds `20261129` and
`8675309`, with 256 recipes per seed. Full recipes accompany the seeds;
reproduction does not depend on Python's random-number implementation. The
[Windows artifact](../tests/fixtures/reference/m13/windows/generated.json)
records the catalogue hash, compiler/runtime/environment identity, source and
harness hashes, flags, commands, native diagnostics and observations.

The 512 recipes cover list-directed, explicit formatted, complex and sequential
binary input. They combine external, scalar internal and array internal sources;
integer/logical kinds 1/2/4/8/16 in explicit reads; real and complex components of
kind 4/8; decimal, blank, padding and rounding modes; nulls/repeats/slash;
dependent/nested integer plans; format reversion; empty lists; malformed fields;
truncated binary records; and explicit REWIND recovery. This is a bounded
selection, not every cross-product. This original catalogue remains unchanged.

The separate [version 2 artifact](../tests/fixtures/reference/m13/windows/generated-expanded.json)
adds 564 native Windows recipes, using the same two seeds. Its fixed coverage
matrix varies values without leaving case selection to chance. Binary reads
cover integer/logical kinds 1/2/4/8/16, real 4/8, characters and mixed-family
records. Both complex kinds have mixed and dependent plans across list-directed,
explicit formatted and binary input. Complete records use ordinary framing or
3/8-byte subrecords that split individual values and complex components.

The matrix includes zero extents, retained null counts, whole/partial slash
termination, malformed imaginary components, short typed payloads, format
reversion, EOF, BACKSPACE after successful reads and REWIND recovery. Binary
error cases retain valid record markers so a short typed payload is independent
of malformed framing. The earlier catalogues retain their damaged-frame cases.
Every required matrix cell has a native observation and an explicit coverage
assertion. The two catalogues together contain 1,076 recipes, with 1,075 matching
and the single reviewed version 1 boundary described below.

Native capture imports no reader implementation unless `--compare-python` is
explicitly selected. Probes derive from the frozen independent Fortran programs.
List and explicit-format probes prepare internal array substrings directly from
a stream and write them back to a separate file. Capture is rejected unless
those bytes exactly match the recipe. Template and derived-source hashes are
retained. Bounds checking protects declared probe buffers; it is not a claim
about the internals of a compiler runtime.

Only successful native reads expose destination values. Comparisons use
conditions, defined values, exact real/complex component bits and subsequent
legal reads. Raw IOSTAT/IOMSG are retained, but are not portable equality
targets. Compiler failures/timeouts are capture failures, never invented input
conditions. Python exceptions are reported separately. Replay audits undefined
destinations and discarded component metadata after errors/EOF, including errors
after a partial complex transfer.

Unexpected comparisons cause a nonzero capture exit and retain the original
recipe, observations, seed/index and a reduced recipe with both observations.
Chunk deletion is deterministic and limited to 100 attempts, preserving the
direction of condition differences and exception classes. Each native run has
a five-second timeout. Structured reductions delete complete groups and update
their extents; nested integer rows update inner and outer counts together.
Version 2 binary reductions rebuild complete subrecord markers. Scalar
simplification preserves types and storage widths, and malformed scenarios
retain their specified defect. Native rechecks exercise the resulting reduced
integer and complex plans with bounds checking and result-state audits.

The reducer recognizes the bounded version 1 integer-plan grammar and version 2
structured recipes. Unknown dependent grammars and unstructured binary bytes
are retained with an explicit safety-guard reason. It does not delete arbitrary
bytes from a dependent count or record marker. This is bounded delta debugging,
not a guarantee of the smallest possible input.

```powershell
python tools/probe_generated.py --compiler gfortran --compare-python --output-dir build/generated-reference
python tools/probe_generated.py --compiler gfortran --seed 20261129 --count 256 --output-dir build/generated-native
python tools/probe_generated_expanded.py --compiler gfortran --compare-python --output-dir build/generated-expanded
python -m pytest tests/generated -q
python -m pytest tests/generated -m reference --run-reference --fortran-compiler gfortran
```

The first campaign found 18 differences. Fixes to internal character-literal
completion and lone-CR formatted completion/reversion resolve 17. One measured
GNU behavior is outside the typed logical-field contract: a G-edited internal
logical sequence succeeds even when a field begins beyond the current record
without format reversion. The library reports `ERROR` for that empty logical
field. The [review record](../tests/generated/reviews.json) identifies the exact
recipe, profile, native observation and library response by hashes. A different
input, observation, response or processor does not inherit that review. The
runtime mechanism and memory safety have not been established; the library
does not search outside a logical field to reproduce this behavior.

The original Windows campaign has 511 matching recipes and this one explicit
boundary; all 564 expanded recipes match. There are no unexplained differences
in either campaign. The GNU/Linux workflow collects both catalogues and the
corpus recipes after verifying the existing native
profile. Its M13 captures are independent, with `python_compared: false`; they
need review and compiler-free replay before establishing Linux agreement.
Collection success alone does not qualify these new cases. The existing Python
runtime matrix replays the Windows M13 evidence on each selected host/version.

## Public input corpus

The corpus contains unmodified LAPACK `dtest.in`, `ztest.in` and `zgg.in` sample
decks from upstream commit `27372733d9df060f80eb12cf7a3fe3876bca6269`. They
exercise numerical-software control files containing dimension counts/arrays,
real thresholds, logical switches and fixed-width path records with trailing
explanatory text. They contain no complex numeric input values, despite
selecting complex numerical routines in two decks.

The [manifest](../tests/fixtures/corpus/lapack/manifest.json) records pinned URLs,
byte lengths, SHA-256/Git blob hashes, driver links/hashes and connection
assumptions. Redistribution is permitted under the unmodified upstream
[LAPACK license](../tests/fixtures/corpus/lapack/LICENSE), included with the files
in the source archive. That license applies to the fixtures; it does not select
a license for this project.

[Composed recipes](../tests/generated/corpus.py) follow the drivers' input
statements through the entire deck and EOF. Counts control later array extents;
the native probe obtains those counts independently from its own reads. The
linear-equation decks begin with an empty list-directed READ and end with A72
records. The eigenvalue deck begins/ends with A80 records and has six arrays
controlled by the parameter count. Path-string processing and numerical solver
execution are outside these tests.

Connections use sequential advancing formatted input, the ASCII subset of
Latin-1, DECIMAL=POINT, BLANK=NULL, PAD=YES and nearest rounding. Native defined
values and final EOF are frozen in the [corpus artifact](../tests/fixtures/reference/m13/windows/corpus.json).
All three sequences replay from byte streams, explicit Latin-1 text streams
and forward-only streams without a compiler or network access.

```powershell
python tools/probe_corpus.py --compiler gfortran --output-dir build/corpus-reference
```

## Measured workloads

`tools/measure_workloads.py` runs each scenario in a fresh Python process with
a 60-second timeout. It validates results while measuring execution, result
disposal and reader close. Input/profile/plan preparation precedes timing.
Tracemalloc is active during timing, so times include its overhead. Traced peak
allocation covers the measured region; process peak RSS includes interpreter
startup and preparation. These figures describe different scopes and should
not be subtracted to infer reader overhead.

The historical [first report](verification/m13-workloads-windows.json) records CPython
3.11.0 on Windows 10 x64, a 12-logical-CPU AMD Family 25 Model 80 machine, the
Windows profile, input hashes and implementation/harness hashes. There is one
sample per scenario, with no statistical throughput claim.

| Workload | Size | Seconds, tracing enabled | Traced peak MiB | Process peak MiB |
| --- | --- | ---: | ---: | ---: |
| Character record | 262,144 characters | 4.046 | 2.46 | 25.51 |
| Integer array | 8,192 values | 2.764 | 2.72 | 26.97 |
| Reused plan | 1,024 one-value reads | 0.849 | 0.18 | 21.36 |
| Dependent plan | count plus 8,192 values | 2.697 | 2.72 | 26.91 |
| Forward-only binary | 8,192 values in 32 chained subrecords | 1.640 | 2.73 | 26.62 |
| Forward-only formatted | 1,024 one-value reads | 0.938 | 0.18 | 21.26 |

All initial sizes completed and validated. They establish working sizes in
this environment, not maximum supported record or array sizes. The subsequent
size sweep and cross-host collection are described below. Small correctness
tests run each workload without timing limits.

```powershell
python tools/measure_workloads.py --scale sweep --repeats 3 --output build/workloads.json
python tools/measure_workloads.py --case large-record:2097152 --repeats 3 --output build/large-record.json
python tools/measure_workloads.py --scale smoke --repeats 1 --output build/workloads-smoke.json
```

Tools use the installed package or the package selected by `PYTHONPATH`. Use
`PYTHONPATH=src` for an uninstalled checkout; measurements record the actual
imported implementation path and source hashes.

The repeated sweep uses 64/256/1,024 KiB character records; 2,048/8,192/32,768
array/dependent/binary values; and 256/1,024/4,096 repeated or forward-only
formatted reads. Each of the 18 cases runs three times in fresh processes.
Schema 2 reports preserve every sample, median/minimum/maximum elapsed times
and the largest traced/process peak observed among successful samples.
Partial failures are marked `INCOMPLETE`, retain stdout/stderr, and cause a
nonzero exit. Completed samples are written before starting the next child.
The current validation checks all integer values and the complete character
content; timing includes that validation and tracemalloc overhead.

The [Windows sweep](verification/m13-workload-sweep-windows.json) records the
local measurements: all 54 samples completed and validated. The largest tested
sizes produced the following medians and maximum observed peaks, with tracing
and full value validation enabled:

| Workload | Largest tested size | Median seconds | Traced peak MiB | Process peak MiB |
| --- | --- | ---: | ---: | ---: |
| Character record | 1 MiB | 15.922 | 9.06 | 38.18 |
| Integer array | 32,768 values | 11.179 | 10.98 | 46.34 |
| Reused plan | 4,096 reads | 3.566 | 0.18 | 22.58 |
| Dependent plan | count plus 32,768 values | 11.226 | 10.98 | 46.38 |
| Forward-only binary | 32,768 values | 7.121 | 10.99 | 46.61 |
| Forward-only formatted | 4,096 reads | 4.075 | 0.18 | 22.61 |

These are measured working sizes, with no failure at the selected sizes or need
for a corrective performance change. They establish neither maxima nor
uninstrumented throughput. The runtime workflow has four workload jobs on CPython
3.11: Linux x86-64, Windows x86-64, Intel macOS and ARM macOS. They install the
built wheel and collect the same three-size, three-repeat sweep. These jobs
measure the Python implementation using the explicitly selected Windows
profile; they do not establish native compiler behavior on their hosts.
Their reports are uploaded as `workloads-<host>-py3.11`. No timing threshold is
used, and results on those hosts remain pending until CI runs and is reviewed.
