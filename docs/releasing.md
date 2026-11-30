# Preparing and publishing a release

The package is still in development at **0.1.0.dev0**. No release version or
tag has been selected. Follow these steps when development and documentation
review are complete. Commands below use **1.0.0** only as an example; they do
not select or announce that release. Publication is manual.

## Prepare the source and tag

1. Set `__version__` in `src/fortranread/__init__.py`. Setuptools takes the
   distribution version from that declaration; there is no second version to edit.
   Update the changelog and current-version documentation. Use Beta metadata for
   a prerelease and Production/Stable for a final release.
2. Commit the prepared source. The release checker rejects dirty or uncommitted
   files, mismatched versions and tags pointing to another commit.
3. Create an annotated tag on that commit and push the commit/tag:

```console
git tag -a v1.0.0 -m "fortranread 1.0.0"
git push origin main
git push origin v1.0.0
```

Use `git tag -s` instead of `-a` if a signed tag is wanted. Do not move an
already published release tag. Correct a failed candidate with a new version
and tag. Creating a tag does not publish a package or announce that tests passed.

## Qualify and retain the exact artifacts

The tagged runtime workflow builds the original wheel and source archive,
rebuilds a wheel from that source archive, runs strict typing and
`twine check --strict`, qualifies both wheels on all 20 runtime combinations,
and runs the four repeated workload sweeps. Check the separate native GNU/Linux
workflow and retain its passing verification results as well; it is independent
of the runtime record. The Windows native qualification remains a separate
named-build check described in [portability](portability.md).

The final `release-record` job downloads the results from its own workflow run
and writes `release.json`, `SHA256SUMS` and `metadata.log`. The JSON records:

- The source commit/tree, declared version and matching tag's peeled commit.
- Original and rebuilt archive names, sizes/contents and SHA-256 checksums.
- Strict package-metadata validation, runtime/JUnit outcomes and workload
  samples/summaries, with report hashes and the workflow run ID.

Each report must identify the same source commit, artifact hashes and run.
Missing reports, unexpected skips, failed samples or incorrect summaries fail
the record. Native compiler verification is separate and is not inferred from
runtime success. A branch run can produce a `prepared` record without a tag;
`qualified` means the tag and all runtime/workload evidence passed these checks.
This status does not replace the other release checks.

Download the original/rebuilt distribution artifacts, all `runtime-*` and
`workloads-*` artifacts, and `release-record` from the successful tagged run.
Keep them together; the record is an output of qualification, not a file to add
to the already tagged source commit. It does not create a self-referential
commit/hash requirement. To recheck the downloaded files from that clean tag:

```console
python tools/check_release.py --dist-dir build/evidence/distributions --rebuilt-dir build/evidence/rebuilt-distributions --evidence-dir build/evidence --output-dir build/release --require-qualified
```

Extract each artifact into its own named directory under `build/evidence/`.
`SHA256SUMS` uses `original/` and `rebuilt/` labels for the corresponding archive
sets. The JSON stores the same hashes alongside the actual archive names.

## Publish the qualified files

Upload the original wheel and source archive from that run. The rebuilt wheel
is a qualification cross-check, not a second upload of the same package filename.
Rebuilding after qualification creates different files; qualify those files
before using them instead. Twine authenticates through its normal token or
credential handling; credentials do not belong in source or command examples.

```console
python -m twine check --strict build/evidence/distributions/*
python -m twine upload --repository testpypi build/evidence/distributions/*
python -m twine upload build/evidence/distributions/*
```

The TestPyPI upload is optional. If used, keep the same original files for the
PyPI upload. Check PyPI's reported file hashes against `release.json`, and attach
the record/checksums and qualification run links to the GitHub release notes.
For a prerelease, mark the GitHub release accordingly. A later final version,
tag and build need their own qualification; renaming prerelease files does
not produce a final release.

References: [Python packaging publication guide](https://packaging.python.org/en/latest/guides/publishing-package-distribution-releases-using-github-actions-ci-cd-workflows/),
[Twine commands](https://twine.readthedocs.io/en/stable/),
and [Git tag documentation](https://git-scm.com/docs/git-tag).
