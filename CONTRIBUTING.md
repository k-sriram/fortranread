# Development workflow

[The design specification](docs/design.md) defines the library's behavior,
interfaces and component responsibilities.

## Local development

Create a virtual environment and install the development extra using the README
instructions. Build distributions with `python -m build` from that environment.
Implementation tests belong under `tests/` and run with `python -m pytest`.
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
