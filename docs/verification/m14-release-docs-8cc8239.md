# M14 release documentation and metadata qualification

This local check passed for base commit `8cc8239`, with the qualification
changes identified in the [machine-readable receipt](m14-release-docs-8cc8239.json).
The package remains `0.1.0.dev0`, at Beta qualification stage. No version,
library implementation, public API baseline, processor profile or license text
changed, and no tag or publication was performed.

## Delivered documentation and metadata

- The existing MIT project license and separate LAPACK source-fixture notice
  remain unchanged and are checked in distributions.
- [CHANGELOG.md](../../CHANGELOG.md) records delivered user-visible changes
  under Unreleased without inventing historical published releases.
- The [release policy](../release-policy.md) defines stable patch/minor/major
  changes, compatibility commitments, processor revisions and runtime support.
  Breaking changes are made in major releases.
- The [migration guide](../migration.md) covers explicit statement controls,
  annotation/context usage, custom capture binding, Linux profile selection,
  complex values and the separate CI report directories. Its two Python
  examples are part of the installed-documentation gate.
- README, design, API, compatibility, portability, workload and development
  documentation distinguish delivered behavior from historical milestone
  results, runtime portability from native compiler evidence, and working
  measurements from maximum-size/throughput promises.
- Package metadata declares Beta status, CPython 3.11-3.15, the three tested
  operating-system families, intended audiences, library/scientific topics and
  inline typing. Five URLs link the homepage, documentation, repository,
  issues and changelog. The minimum remains Python 3.11.

Distribution validation now checks exact classifier and project-URL metadata
against the project declarations, and requires the changelog, release policy
and migration guide in the source archive. The source-rebuilt wheel preserves
the same 34 uncompressed members as the original wheel, including
all metadata, resources, licenses and RECORD entries. The source archive
passes 147 required-file checks.

## Local verification

The recorded full test runs preceded a later prose-only versioning correction.
That correction leaves runtime code and executable examples unchanged. Its
current documentation hashes and link audit are recorded in the JSON follow-up;
no additional full regression run is claimed.

| Check | Original wheel | Wheel rebuilt from source archive |
| --- | --- | --- |
| Complete compiler-independent regression suite | 26,454 passed | 26,454 passed |
| Deliberately excluded native checks | 16 | 16 |
| Public examples | All 11 passed | All 11 passed |
| Executable Python documentation | All 30 blocks passed | All 30 blocks passed |
| Third-party runtime requirements | None | None |

Each wheel used its own clean example/documentation environment and a separate
installed regression environment. Installed package bytes were compared with
that wheel; the checkout's `src` was never added to the test interpreter path.
Examples/documentation ran with an empty executable PATH and no compiler or
development packages. The focused API/archive run passed 71 checks, including
nine new cases rejecting missing/changed/duplicate classifiers and URLs or
missing release documents. Existing API, profile and corpus boundaries pass.

The documentation audit checks local targets and heading anchors, matches
Python classifiers to the CI version matrix, confirms that all executable
Python fences are covered, and verifies unchanged runtime/API/license bytes.
Its final counts and document inventory are in the JSON receipt. Historical
test counts and compiler evidence retain their original version identities.

## CI evidence and remaining release work

The separate [CI receipt](m14-ci-8cc8239.json) records the previously verified
successful run at `8cc8239`: 20 runtime jobs, both wheel qualification steps in
each, four workload jobs, the distribution inspection/comparison gate, and 27
uploaded artifact identities. Its basis is public job/step and artifact
metadata, not an independent local review of the newest raw reports. Earlier
reviewed workload measurements still match current reader/harness hashes.
This does not claim remote execution of the new documentation/metadata changes.

Raw CI metadata, build/inspection logs, tested original/rebuilt distributions,
per-wheel installed reports/JUnit/logs, audit and qualification scripts and exact
changed inputs are retained in `build/verification/m14-release-docs-8cc8239.zip`.
The receipt records the local bundle's size and SHA-256; the bundle is not
committed. Final version selection, tagging/publication procedures and a fresh
pass on the final versioned artifacts remain pending. M14 is not marked complete.
