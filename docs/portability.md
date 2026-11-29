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
| Windows | x86-64 | `windows-2025` | Remote runs pending |
| Linux | x86-64 | `ubuntu-24.04` | Remote runs pending |
| macOS | Intel x86-64 | `macos-15-intel` | Remote runs pending |
| macOS | Apple Silicon arm64 | `macos-15` | Remote runs pending |

These are selected qualification targets, not completed support claims.
CPython 3.11.0 on Windows x86-64 has local evidence; the complete matrix needs
successful remote jobs for the revision being qualified. Other architectures,
interpreters, prereleases and free-threaded Python are outside this matrix.

The [runtime workflow](../.github/workflows/runtime.yml) builds one wheel and
source archive, rebuilds a wheel from the source archive, and checks strict
consumer typing. Every matrix job downloads the same distribution artifact.
Actions are pinned to commits. Runner image revisions and Python patch releases
can change; reports retain their actual identities instead of treating a runner
label or Python minor version as an immutable environment.

Each runtime job:

1. Verifies the actual Python implementation, minor version, architecture and OS.
2. Inspects wheel/source contents and runs every public example and Python
   documentation block in a fresh isolated install with an empty executable
   PATH and no development packages. Runtime dependencies remain standard library only.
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

To reproduce one job, build distributions and run from the checkout:

```console
python -m build
python tools/qualify_runtime.py --expected-python 3.11 --expected-system Windows --expected-machine x86_64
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

The resulting profile is measured data with **no runtime policy binding**.
Per-component difference reports retain changed values, conditions, model/layout
facts and raw diagnostics. Diagnostic changes are separated for review, rather
than discarded or interpreted as universal error codes. Probe classification
prose from the Windows baseline is not copied into Linux conclusions.

Before GNU/Linux can be advertised, review and freeze its complete capture;
classify each semantic difference as a processor choice, supported extension,
invalid-operation boundary or library defect; implement any required behavior;
and add an explicit reviewed binding with its own native regression gates.
Shared policies need evidence of equivalence for their full supported boundary.
Names, compiler versions, kind catalogues and copied hashes cannot grant a
binding. Profile loading and subsequent reads must still work compiler-free.

The capture job succeeding means evidence was collected. M12 remains incomplete
until the runtime matrix passes and both reviewed native profiles pass their
own gates. GNU/macOS and other compiler vendors require separate future native
measurements; macOS runtime jobs do not imply those profiles are supported.

Runner availability and action behavior follow the official
[GitHub runner documentation](https://docs.github.com/en/actions/reference/runners/github-hosted-runners),
[Python setup action](https://github.com/actions/setup-python) and
[artifact action](https://github.com/actions/upload-artifact). Changing a matrix
target or a pinned toolchain requires updating this specification and retaining
new qualification evidence.
