# Development workflow

[The design specification](docs/design.md) defines the library's behavior,
interfaces and component responsibilities.

## Local development

Create a virtual environment and install the editable package with its
development extra. On Windows, use PowerShell from the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pre_commit install
.\.venv\Scripts\python.exe -c "import fortranread; print(fortranread.__version__)"
```

On Linux and macOS, use `.venv/bin/python` in place of
`.\.venv\Scripts\python.exe`. Build distributions and run checks with the
environment's interpreter:

```powershell
.\.venv\Scripts\python.exe -m build
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe tools/check_typing.py
.\.venv\Scripts\python.exe -m pre_commit run --all-files
```

Annotate every library function, including private helpers and nested functions.
The typing command checks the implementation and strict consumers with mypy,
then verifies that the invalid-call fixtures produce their expected errors.
CI runs this command before building distributions. Runtime validation tests
and development scripts are outside the library annotation requirement.

Black formats Python code with an 88-column target and Python 3.11 syntax.
isort sorts imports using its Black-compatible profile. The pre-commit hooks
run isort before Black on staged Python files, fixing formatting automatically.
If a hook changes a file, review and stage those changes, then commit again.
The Formatting workflow runs the same hooks against all tracked files.

To format directly, run `python -m isort .` followed by `python -m black .`
inside the development environment. Tool versions are pinned in the development
extra and hook configuration; update matching pins together.

Eight capture-harness files are excluded from both formatters because the
recorded native evidence binds their exact bytes. Their paths are listed in
`pyproject.toml` and matched by the hook configuration. Preserve these files
when making formatting changes; changing a capture harness requires reviewing
and refreshing its evidence as part of that change.

Run the named compiler-reference checks explicitly:

```powershell
.\.venv\Scripts\python.exe -m pytest -q --run-reference --fortran-compiler gfortran
```

The reference run checks compiler identity and the recorded build. A missing
or mismatched compiler is an error when reference execution is requested. The
installed reader and compiler-independent tests need no Fortran compiler.
Implementation tests belong under `tests/`.

Document public classes, functions and explicitly defined methods and properties
with docstrings. Use NumPy-style sections for parameters, returns and exceptions
when they need explanation; describe Fortran behavior and ownership where they
affect callers. Keep private construction details out of the public contract.
The API docstring checks require authored documentation and execute its examples.
Coverage includes module helpers and explicit magic methods such as
`__post_init__`.

The suite verifies reference infrastructure, frozen evidence, shared contracts,
source/position sequences, exact target conversion and all three input engines.
Mixed-engine and source-derived regressions accompany the generic feature tests.

## Semantic changes

A change to input behavior needs a stated language rule or a documented
processor choice, together with appropriate verification. Compiler observations
must record compiler identity, target, flags and relevant runtime settings.

Tests cover complete operation sequences: values, destination state,
conditions and subsequent position. Real-value checks use the target
representation where possible; character checks preserve lengths and spaces.

Update the design when an interface or behavior changes. Keep implementation
status in the README and release documentation, rather than mixing progress
notes into the design.

## Implementation planning

[PLANNING.md](PLANNING.md) records the completed Phase 1 milestones and the
version 1.0 roadmap, with dependencies and acceptance criteria. Follow its
dependency order and update progress only after the relevant checks pass.

The [source inventory](docs/phase1-source-audit.md) provides representative cases
and a coverage checklist for prioritizing implementation. Its statement IDs can
link regression fixtures to their origin. Language rules define the general
behavior beyond those examples.

Source auditing is a development activity. The runtime library receives
operation descriptions from Python and does not parse Fortran source.

## Fixtures

Prefer small synthetic fixtures that isolate a semantic rule. Record provenance
for imported source excerpts and data. Keep generated compiler products in
`build/` or temporary directories.

Unsupported kinds, formats and source capabilities must remain explicit.
A fallback that changes values or positioning is not a compatible
implementation of the requested operation.

The completed [coverage catalogue](docs/coverage/README.md) separates frozen
source requirements, executable mappings and native observations. Source
auditing writes candidate requirements under `build/`; `tools/probe_phase1.py`
reproduces mapping/evidence candidates without replacing reviewed artifacts.
Review changed kinds, bounds, connection assumptions and observed behavior
before updating coverage. Preserve earlier milestone evidence.

For distribution gates, run `python -m build` followed by
`python tools/check_distribution.py`. The check inspects both archives and
installs the wheel into a temporary isolated environment, then runs all examples
and public API documentation blocks with an empty PATH and no development
dependencies. Keep tested Python/OS claims in the compatibility document tied
to actual runs.

The gate checks every runtime module/resource against the checkout, validates
wheel RECORD hashes/sizes and metadata, preserves the MIT project license and
the LAPACK corpus notice, and rejects third-party runtime requirements.
`python tools/check_distribution.py --compare-dir build/sdist-wheel` additionally
checks a directory containing the rebuilt wheel and the same source archive,
then compares every uncompressed wheel member. Add `--inspect-only` for archive
inspection without installation, and `--report PATH` to retain a JSON result,
including failures. ZIP timestamps and compression can differ; member bytes
must agree.

The runtime workflow uploads `distributions`, `rebuilt-distributions` and a
`distribution-integrity` report. Each of the twenty host/Python jobs runs
`tools/qualify_runtime.py` separately for the two distributions. Its uploaded
evidence has `original/` and `rebuilt/` subdirectories, each with full install,
example/documentation, regression and JUnit reports. A failed original check
does not skip the rebuilt check while the job remains uncancelled and its
download succeeded. Workload measurements continue to use the original wheel.

## Public API and typing

An executable documentation example can declare its input with a
`text file=input.dat` fence. The distribution check creates that file from the
displayed contents in its isolated working directory before running the Python
example, so file examples exercise the data shown to the reader.

The [API contract](docs/api.md) lists supported caller and extension interfaces,
versioning rules and development-API migrations. The
[extension specification](docs/extensions.md) defines the complex value and
per-component metadata contract for M11, and reviewed policy binding for M12.
Keep future interfaces clearly separate from current exports and capabilities.
The [release policy](docs/release-policy.md) describes versioning,
compatibility and runtime support. Add user-visible entries to
[CHANGELOG.md](CHANGELOG.md) and explain caller adjustments in the
[migration guide](docs/migration.md). Keep the README, design, API, compatibility
matrix, classifiers and package URLs consistent before qualifying artifacts.
Breaking changes are made in major releases. The [release procedure](docs/releasing.md)
describes the version/tag checks, checksum record and manual package upload.
`python tools/check_release.py` requires committed clean source and validates
both archive sets with Twine. Add `--evidence-dir` for the downloaded matrix
and workload reports and `--require-qualified` to require the matching tag too.
Twine is a development/release dependency, not a reader runtime requirement.

CI pins mypy 2.4.1 for reproducible qualification. The development extra accepts
`mypy>=2.4.1,<3`. Qualify checker upgrades against the library, strict consumers
and exact invalid-call diagnostics before updating the CI pin and development
requirement together.

After installing `.[dev]`, run `python tools/check_typing.py`. It checks
`src/fortranread`, `examples/typed_api.py`, `examples/complex_reads.py` and
`tests/typing/contracts.py` in strict mode,
then verifies the exact diagnostic codes for all marked negative examples in
`tests/typing/invalid.py`. Do not suppress consumer errors or replace imported
interfaces with Any. The gate checks implementation bodies as well as consumer
calls; normal runtime tests remain required. Annotation coverage for every
library function also runs under pytest without mypy. The checker is a development-only
dependency and must not enter the runtime wheel requirements.

Run `python tools/check_api.py` to compare the current public API with
`tests/fixtures/api/public-api.json`. The normal pytest suite runs the same
comparison, including during installed-wheel runtime qualification. The
snapshot records exports, signatures and defaults, annotations/type aliases,
properties, enum names and values, public dataclass field order/defaults and
exception inheritance. Private storage, unsupported constructors, interpreter
machinery, export ordering and version-number changes are excluded as described
in the API contract.

For an intentional API change, generate a separate candidate:

```console
python tools/check_api.py --candidate build/api-candidate.json
git diff --no-index -- tests/fixtures/api/public-api.json build/api-candidate.json
```

Review the diff against the compatibility policy, update the API documentation
and any migration notes, and add behavior/typing checks appropriate to the
change. Then copy the reviewed candidate to `tests/fixtures/api/public-api.json`
and rerun the check and affected tests. Additive changes also require review;
an exact baseline match is not a substitute for deciding whether a change is
compatible. Candidate generation never writes the reviewed baseline directly.

Profile changes must preserve the distinction between measured availability,
exact declarations, mathematical conversion and processor-verified execution.
A new recorded build needs its own reviewed policy binding and evidence;
copying a compiler name, kind catalogue or hash must not grant that policy.
Keep original captured profile/fixture bytes frozen and put new measurements
in separately reviewed artifacts.

Complex measurements are separate from the original schema-1 profile capture.
`python tools/probe_complex.py --compiler gfortran` writes candidate evidence
and a derived supplement. Review its native models, array transport checks,
binary files, explicit scope/timeout classifications and provenance before
updating the fixture or packaged supplement. Valid native observations never
evaluate failed destinations. Damaged chained-record probes use a bounded
subprocess timeout; do not turn a timeout into a synthetic native condition.

## Portability qualification

The [portability specification](docs/portability.md) defines the installed-wheel
matrix, qualification reports and native capture workflow. Run
`python tools/qualify_runtime.py` after building distributions to reproduce one
runtime job. Runtime CI never installs the editable checkout as the package
under test. Native candidate bundles retain differences and remain unreviewed
until a policy binding and its native regression gates are delivered. Both named
GNU profiles and the selected runtime matrix are qualified; new native builds
retain their own evidence requirements. Historical receipts keep their original
commit/environment identities. Final versioned artifacts require a fresh pass
of the release gates even when a preceding development build passed.

## Design, coverage and qualification records

- [Behavior and architecture](docs/design.md)
- [Implementation milestones and release progress](PLANNING.md)
- [Public extension and processor-policy contracts](docs/extensions.md)
- [Reference cases and data schemas](docs/reference-cases.md)
- [Resolved source-operation catalogue](docs/coverage/README.md)
- [Source audit and planning inventory](docs/phase1-source-audit.md)
- [Machine-readable source inventory](docs/audit/phase1-read-inventory.json)
- [Test coverage and historical milestone results](tests/README.md)
- [Runtime and native verification](docs/portability.md)
- [Generated, public-corpus and workload evidence](docs/reliability.md)
- [Tagging, checksums and package publication](docs/releasing.md)

The linked qualification records identify their source commits and artifact
hashes. Development evidence does not qualify a later rebuilt release artifact;
follow the release procedure for the candidate being published.
