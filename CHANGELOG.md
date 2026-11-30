# Changelog

Changes are recorded for users of the library. Version numbers and compatibility
decisions follow the [release policy](docs/release-policy.md).

## 1.0rc1 (unreleased)

This is the first 1.0 release candidate, prepared for qualification and
publication. See the [migration guide](docs/migration.md) when updating an
earlier development checkout.

### Added

- Sequential list-directed, explicitly formatted and unformatted input, with
  external files, attached streams and internal character records.
- Explicit Fortran destination descriptors, initial values, homogeneous arrays,
  and nested read plans whose counts can depend on earlier values.
- Detailed immutable results with assignment/definition state, I/O conditions,
  diagnostics, position, recovery and exact numeric representation metadata.
- A/I/L/F/E/D/ES/EN/G editing, signed P scaling, X/T/TL/TR positioning, colon,
  nested finite repeats, slash transitions, reversion and statement modes.
- Complex kinds 4/8 across all three input engines, using `ComplexValue` and
  independent component metadata. Binary NaNs retain their exact representations.
- Reviewed GNU Fortran 15.1.0 Windows and Linux processor profiles, including
  separate complex supplements and explicit processor-policy binding.
- Public inline typing, `py.typed`, strict library and consumer checks, invalid-call
  checks and an explicit public API compatibility baseline.
- Compiler-backed operation coverage, generated differential cases, public
  LAPACK input decks and repeated workload measurements on four runtime hosts.
- Installed-wheel qualification on 20 CPython/host combinations, separately for
  the original wheel and the wheel rebuilt from the source archive. Archive
  checks cover resources, licenses, metadata and wheel RECORD integrity.
- A release record linking the version, source commit, matching Git tag, archive
  checksums, strict metadata checks and passing runtime/workload results.
- A manual GitHub Actions workflow for PyPI and TestPyPI trusted publishing,
  uploading the exact qualified files without a stored PyPI API token.
- MIT project license metadata, package URLs, tested-version/platform
  classifiers, a release policy and development migration guidance.

### Changed

- Reader statement controls are explicit keyword parameters; valid existing
  calls retain their behavior and unknown keywords fail before input.
- Value and blocking-stream annotations expose the supported carrier contract.
  Destination declarations continue to require library descriptor instances.
- Semantic changes to custom profile data no longer inherit a verified policy
  merely by preserving a compiler fingerprint. Unbound captures remain useful
  for inspection, supported declarations and mathematical rounding.
- Development metadata now describes Beta qualification and the tested
  CPython 3.11-3.15 Windows/Linux/macOS matrix.

### Fixed

- Native capture helpers no longer require the Python reader to be installed.
- Public API snapshots use the public `pathlib.Path` identity across Python
  versions, avoiding a false compatibility failure on Python 3.13.
- CI qualifies the source-rebuilt wheel's installed behavior as well as the
  original wheel, retaining separate reports and failures.

### Compatibility and remaining limits

The Windows processor profile remains the default on every Python host; Linux
semantics require explicit selection. No native macOS or other compiler-vendor
compatibility is claimed. Unsupported kinds, edit families and access modes,
and the exact reviewed internal logical-field boundary, remain documented in
the [compatibility baseline](docs/compatibility.md). Workload measurements
establish working sizes rather than maximum capacities or throughput promises.

The [release procedure](docs/releasing.md) records how to choose a version, tag,
qualify and publish release files when development and review are complete.
