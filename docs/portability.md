# Runtime and native-processor verification

Portability has two independent gates. The runtime gate verifies an installed
Python distribution on a named host while replaying the reviewed Windows
processor's semantics. The native gate measures a particular Fortran build
and compares its observations with evidence recorded for that build.
Passing one gate does not establish the other.

## Selected runtime matrix

The CI target is ordinary, 64-bit CPython 3.11, 3.12, 3.13, 3.14 and 3.15 on
each host below: twenty combinations. Python 3.11 remains the package minimum.

| Host | Architecture | GitHub runner | Qualification |
| --- | --- | --- | --- |
| Windows | x86-64 | `windows-2025` | Both wheels passed at `8cc8239` |
| Linux | x86-64 | `ubuntu-24.04` | Both wheels passed at `8cc8239` |
| macOS | Intel x86-64 | `macos-15-intel` | Both wheels passed at `8cc8239` |
| macOS | Apple Silicon arm64 | `macos-15` | Both wheels passed at `8cc8239` |

All twenty runtime jobs passed both original and source-rebuilt qualification
steps for commit `8cc8239` in
[runtime run 46414981590](https://github.com/k-sriram/fortranread/actions/runs/46414981590).
The distribution/build gate and four workload jobs also passed. The
[CI receipt](verification/m14-ci-8cc8239.json) preserves public run/job/required-step
results and all 27 artifact identities. Exact host details, resolved Python
patch versions and per-wheel reports remain in those artifacts; their contents
have not been downloaded for independent local review. Other architectures,
interpreters, prereleases and free-threaded Python are outside this matrix.
The earlier [M12 completion record](verification/m12-ci-6e4a74b.json) remains
historical evidence for the first full matrix qualification.

The package is still a development snapshot. The [release policy](release-policy.md)
distinguishes the tested matrix from the open-ended Python installation minimum
and requires the final versioned artifacts to pass the same gates.

The [runtime workflow](../.github/workflows/runtime.yml) builds one wheel and
source archive, rebuilds a wheel from the source archive, and checks strict
consumer typing. An archive gate inspects both distributions and requires
identical uncompressed wheel members, including modules, profiles,
supplements, typing markers, metadata, license files and RECORD. ZIP timestamps
and compression need not match. The two wheels and their common source archive
are uploaded as separate original/rebuilt distribution artifacts; the archive
inspection report is retained separately, including failures.
Strict Twine validation also checks package metadata. Once the runtime and
workload jobs pass, a final job binds their reports and artifact checksums to
the source version/commit and any release tag. Its `release-record` artifact
adds one output to the earlier artifact layout; the historical 27-artifact
receipt above retains its original scope. See [releasing](releasing.md) for
prepared/qualified status and publication of the exact tested files.
Actions are pinned to commits. Runner image revisions and Python patch releases
can change; reports retain their actual identities instead of treating a runner
label or Python minor version as an immutable environment.

Each of the twenty runtime jobs downloads both distributions and performs the
following qualification separately for each wheel:

1. Verifies the actual Python implementation, minor version, architecture and OS.
2. Inspects wheel/source contents and runs every public example and Python
   documentation block in a fresh isolated install with an empty executable
   PATH and no development packages. Runtime dependencies remain standard library only.
   Archive checks cover every required runtime/source resource, valid wheel
   RECORD hashes and sizes, version/Python/license metadata, the MIT project
   license and the separately preserved LAPACK source-corpus notice.
3. Creates a separate test environment, installs the wheel and pinned test tools,
   and verifies installed package bytes against the wheel. The checkout supplies
   test fixtures and development helpers; its `src` directory is never added
   to the test interpreter's import path.
4. Runs the entire compiler-independent suite, including byte transport,
   external/internal records, cookies/positioning, ownership, failure/recovery,
   exact values and all three input engines. A deliberately missing compiler
   name demonstrates that native execution was not requested. Every failure,
   collection error or skip outside the explicitly excluded native checks fails
   qualification.
5. Uploads `runtime.json`, `distribution.json`, `installation.json`, JUnit XML
   and subprocess logs. Reports record artifact SHA-256, Python/OS/architecture,
   runner image details, installed package location, resolved test-tool versions,
   pass counts and all excluded native checks. A failed command leaves a failed
   report; absent reports or skipped jobs are missing evidence.

Original reports are under `build/qualification/original/`; rebuilt reports
are under `build/qualification/rebuilt/`. Both trees are retained in the same
host/Python artifact. The rebuilt qualification also runs after an original
failure if its download succeeded and the job has not been cancelled. Thus a
passing original wheel cannot stand in for missing rebuilt-wheel evidence.
The four workload jobs continue to measure the original wheel only. The release
record verifies their 54 samples per host, input/source/harness identities and
summary calculations, as well as the 40 runtime/JUnit reports. Reports from
another commit, run or set of archive hashes are rejected.

To reproduce one job, build distributions and run from the checkout:

```console
python -m build
python tools/qualify_runtime.py --expected-python 3.11 --expected-system Windows --expected-machine x86_64
```

For the rebuilt path, copy the current source archive into `build/sdist-wheel/`
before rebuilding. This also replaces any source archive left by an earlier
run. Compare the wheel contents and qualify the rebuilt wheel's own install:

```console
python -c "import pathlib,shutil; target=pathlib.Path('build/sdist-wheel'); target.mkdir(parents=True,exist_ok=True); archive,=pathlib.Path('dist').glob('*.tar.gz'); shutil.copyfile(archive,target/archive.name)"
python -m pip wheel --no-deps --wheel-dir build/sdist-wheel dist/*.tar.gz
python tools/check_distribution.py --dist-dir dist --compare-dir build/sdist-wheel --inspect-only --report build/distribution-integrity.json
python tools/qualify_runtime.py --dist-dir build/sdist-wheel --report-dir build/qualification/rebuilt --expected-python 3.11 --expected-system Windows --expected-machine x86_64
```

Use the expected values for the actual target host. Logs and reports go under
`build/qualification/`; `--dist-dir` and `--report-dir` select other locations.
The test environment needs access to the Python package index to install its
test tools. The installed reader and clean-install examples do not need a
compiler, package-index access or development dependencies at runtime.

## Native Windows baseline

The reviewed profile remains GNU Fortran 15.1.0 targeting
`x86_64-w64-mingw32`, bound to `gnu-15.1.0-mingw32-v1`. Its original profile,
programs and raw observations remain frozen. Capture identity checks compare
compiler version/target/hash, the recorded runtime hash or absence of a runtime
record, and the relevant environment. `GFORTRAN_*` overrides are rejected.
A null historical runtime record does not prove static linking.

Run its existing native gates with the recorded compiler build:

```console
python -m pytest tests/reference -q --run-reference --fortran-compiler gfortran
```

Normal pytest collection never probes a compiler. Explicitly requested native
execution fails when its compiler is absent or mismatched. The workflow does
not download an arbitrary Windows gfortran build and relabel it as this baseline.

## GNU/Linux capture and review

The [native capture workflow](../.github/workflows/native-reference.yml) runs on pushes that change its capture inputs, and can also be
manually dispatched separately from runtime CI. It uses the official GCC
15.1.0 Linux/amd64 container pinned by image digest:

```text
gcc:15.1.0@sha256:a8821110531e545aaa57a6bc27d9819db1fb09307c115513361e2633eaeb4961
```

Its selected target is `x86_64-linux-gnu`, with locale `C.UTF-8` and the same
explicit probe flags as the original reference. The manifest records compiler
and libgfortran hashes, frontend identity, linked libraries and hashes, image,
Python/host details, locale/GFORTRAN settings, source/input hashes, commands and
component evidence hashes. Capture-time Python/jsonschema are development tools;
their host details do not become runtime library dependencies.

Native capture does not require the Python reader to be installed. Shared probe
inputs and generators load independently; Python replay helpers import the
reader only when replay is requested. A regression prepares all nine native
components in an isolated interpreter that rejects every `fortranread` import,
so an editable development installation cannot hide this dependency boundary.

`tools/probe_portability.py` captures nine components: original kinds/models,
connection defaults and character/record/binary probes; source sequences;
scalar conversion; list-directed statements; explicit formats; sequential
binary; operation witnesses/integration; extended formats; and complex input.
Each capture checks the explicitly selected compiler identity. Candidate mode
records observations even when they differ from Windows expectations. Ordinary
Windows capture commands retain their strict existing expectations.

Profile and observation validation bind the schema's profile ID, compiler version
and target to the explicitly selected capture identity. Their structural,
provenance and unimplemented-status constraints remain enforced. The frozen
Windows schema files are preserved and still enforce the original identity
when no alternate selection is supplied.

Run in that container after installing `python3` and `python3-jsonschema`:

```console
python3 tools/probe_portability.py --expected-version 15.1.0 --expected-target x86_64-linux-gnu --output-dir build/native-candidate
```

Set `LANG`, `LC_ALL` and `LC_NUMERIC` to `C.UTF-8` and leave GFORTRAN overrides
unset. Pass `--image` with the digest when capturing in a container. The output
directory must be empty. Interrupted/failed captures retain a failed manifest
and available partial evidence; native process timeouts remain timeouts.

[Linux capture run 46231285643](https://github.com/k-sriram/fortranread/actions/runs/46231285643)
passed for the same `317e543` commit and uploaded `gnu-linux-candidate`
(artifact ID `15298062078`). Its published ZIP SHA-256 is
`b877d4c78d34955a6e30a78a09f1dc6f82b871c0cf0ffa9ecc452b99eb04abf7`.
The ZIP was supplied locally and verified against that digest. All component,
profile and original input hashes were checked. Its differences now have a
[complete review](../tests/fixtures/reference/gnu-linux-15.1.0/review.json).

The raw capture remains measured data. The derived [Linux profile](linux-profile.md)
has a separately reviewed runtime policy binding.
Per-component difference reports retain changed values, conditions, model/layout
facts and raw diagnostics. Diagnostic changes are separated for review, rather
than discarded or interpreted as universal error codes. Probe classification
prose from the Windows baseline is not copied into Linux conclusions.

The reviewed Linux policy selects directed rounding and omits the Windows
subnormal-promotion exceptions. Shared behavior is backed by Linux corpus
replays. Its compiler, libgfortran, frontend and linked dependency identities
are explicit; the raw capture stays unchanged. The native workflow now also
runs `tools/check_native_profile.py` against that reviewed Linux baseline.
Verification failure retains a report in the uploaded capture directory.

The expanded runtime matrix and fresh Linux capture/verification passed at
`6e4a74b`. [Native run 46235554657](https://github.com/k-sriram/fortranread/actions/runs/46235554657)
completed the reviewed-profile verification step successfully. The public job
and required-step results are retained in the completion record, along with
artifact identities. M12 is complete for these selected runtime targets and
recorded native builds. GNU/macOS and other compiler vendors require separate
measurements.

M13 commit `0a5046a` passed all 20 runtime combinations and four installed-wheel
workload jobs. Its independent Linux captures have now been reviewed against
1,076 generated reads and three public decks. The [review receipt](verification/m13-ci-0a5046a.json)
records the source/run identities and raw reports. New compiler-free Linux
replays and `tools/check_m13_capture.py` extend regression coverage. Their fresh
CI run passed at `0b8f9ee`: all twenty runtime jobs, four workload jobs and the
distribution job, together with the separate native capture and M12/M13 gates.
The [M13 completion record](verification/m13-ci-0b8f9ee.json) retains the verified
required steps and artifacts. See the
[reliability evidence](reliability.md) for the exact boundary and measurements.

Runner availability and action behavior follow the official
[GitHub runner documentation](https://docs.github.com/en/actions/reference/runners/github-hosted-runners),
[Python setup action](https://github.com/actions/setup-python) and
[artifact action](https://github.com/actions/upload-artifact). Changing a matrix
target or a pinned toolchain requires updating this specification and retaining
new qualification evidence.
