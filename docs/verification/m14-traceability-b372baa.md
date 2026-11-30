# M14 release traceability preflight

This is a historical local experiment using **1.0.0rc1** and a temporary
**v1.0.0rc1** tag. That candidate selection was withdrawn: the project remains
at **0.1.0.dev0**, with release version/tag selection deferred until review is
complete. The preflight results and archive hashes below identify only the
original tested snapshot, recorded in the [JSON receipt](m14-traceability-b372baa.json).

## Implemented checks

`tools/check_release.py` checks committed clean source, the committed
`__version__`, archive metadata/filenames, matching peeled tag, required
resources, original/rebuilt content equality and exact SHA-256 checksums.
Twine 7.0.0 validates metadata with `--strict`. The runtime workflow now
collects the 40 installed-wheel reports/JUnit files and four workload reports
into a release record, rejecting different commits/runs/artifacts, unexpected
skips, failed or missing samples and incorrect summaries. It retains
`release.json`, `SHA256SUMS` and `metadata.log` as `release-record`.

Records without a tag or requested CI evidence are `prepared`. A matching tag and
complete passing runtime/workload evidence are required for `qualified`.
The record's scope is explicit; native compiler verification remains separate.
The [release procedure](../releasing.md) documents committing/tagging,
qualification, retaining exact files and manual TestPyPI/PyPI publication.
Breaking changes remain reserved for major releases.

## Local results and their scope

- Both original and source-rebuilt wheels passed **26,487 tests each**, with
  only the 16 deliberately excluded native checks skipped.
- All 11 examples and 30 Python documentation blocks passed independently for
  each installed wheel, without a compiler, development packages or third-party
  runtime dependencies.
- All 33 focused traceability tests passed. Their cross-host evidence inputs
  are synthetic rejection/acceptance fixtures, not fresh host measurements.
- Strict typing passed three consumers and rejected all 24 invalid calls.
- Twine strict validation passed both wheel/source sets, all 34 uncompressed
  wheel members matched, and the documentation audit passed all
  318 local links/anchors. Workflow syntax passed actionlint.

The source/tag check was exercised with an annotated tag in a **temporary Git
repository**, commit `762ab715fda5659c7816cbbbafcaefb93e571094`. The preflight record
correctly remained `prepared` without the new cross-host CI evidence. That
temporary identity is not the future project release commit/tag. Core reader
behavior, profile resources and the public API baseline are unchanged; the
temporary snapshot used the 1.0.0rc1 version literal. The project version
was subsequently restored to 0.1.0.dev0. These results retain their original
version and commit identities; they do not qualify current development artifacts.

The JSON records exact archive hashes and sizes, tested installed versions,
test outcomes, metadata validation and changed input hashes. Raw distributions,
per-wheel JUnit/logs/reports, the temporary preflight record/checksums, focused
test/typing/build logs and audit scripts are retained in
`build/verification/m14-traceability-b372baa.zip`; its size/hash are in the JSON. This local
bundle is not committed and must not be mistaken for final release evidence.

## Remaining release actions

Continue development and documentation review before selecting a release
version. Its source commit/tag and fresh CI run will then be needed.
That run produces the record bound to the actual project commit and the exact
candidate artifacts. Check the separate native gates, retain the resulting
reports and publish the original qualified wheel/source files manually.
No tag, push or package publication was performed in the project repository.
M14 and final 1.0.0 qualification remain open.
