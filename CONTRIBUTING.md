# Development workflow

Read [the design](docs/design.md) and [the source audit](docs/phase1-source-audit.md)
before implementing reader behavior.

## Local work

Create the virtual environment and install the development extra using the
commands in the README. Build distributions with `python -m build` from that
environment.

Implementation tests will live under `tests/`. Once tests exist, run them with
`python -m pytest`. An empty test directory is not evidence of compatibility.

## Changes to semantics

Tie each behavior to a language reference and, where applicable, a small Fortran
reference program. Preserve the source statement identifiers in the phase-one
inventory when linking tests to the source coverage matrix.

Test complete read sequences. Check the next read as well as the values from
the current operation. For real input, compare the target representation rather
than only rounded decimal output.

Record compiler version, target triple, flags and relevant runtime settings
alongside compiler observations. Distinguish standard guarantees from target
extensions and from undefined or indeterminate states.

A confirmed user decision takes precedence over a proposal in the design.
Revise the design when a discussion changes scope or an API choice is settled.

## Project boundaries

Keep TLUSTY and SYNSPEC parameter handling, defaults and scientific calculations
in their calling applications. Source auditing is a development activity; the
library does not parse or execute Fortran source.

Keep unsupported operations explicit. Do not silently approximate a kind,
format, character operation or file access mode.

## Fixtures and source material

The original scientific sources and data files remain outside this repository.
The audit records their paths, hashes and read statements. Use small synthetic
fixtures for public tests where possible. Record provenance and redistribution
permission before copying application data or larger source extracts into tests.

Keep generated compiler products in `build/` or temporary directories.
