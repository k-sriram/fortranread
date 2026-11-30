# Preparing and publishing a release

The selected release candidate is **1.0rc1**, with matching tag **v1.0rc1**.
The candidate must pass qualification before publication; selecting its version
does not establish that the release gates have passed. Publication is a manual
GitHub Actions operation. Pushing a commit or tag never uploads a package.

## Configure publishing once

Create the `pypi` and `testpypi` environments in
[the repository settings](https://github.com/k-sriram/fortranread/settings/environments).
Allow release tags matching `v*` in each environment's deployment rules.

Sign in to [PyPI](https://pypi.org/) and, for rehearsal uploads,
[TestPyPI](https://test.pypi.org/). They have separate accounts and publisher
settings. Add a GitHub trusted publisher using these values:

| Publisher field | PyPI | TestPyPI |
| --- | --- | --- |
| Project name | `fortranread` | `fortranread` |
| Owner | `k-sriram` | `k-sriram` |
| Repository name | `fortranread` | `fortranread` |
| Workflow filename | `publish.yml` | `publish.yml` |
| Environment name | `pypi` | `testpypi` |

For a new project, use the pending-publisher form under your account's
**Publishing** page:
[PyPI](https://pypi.org/manage/account/publishing/) or
[TestPyPI](https://test.pypi.org/manage/account/publishing/).
The first upload creates the project; registering a pending publisher does not
reserve its name. If you already own the project, add the publisher under that
project's **Publishing** settings instead. See
[PyPI's pending-publisher instructions](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/).

The workflow authenticates with short-lived credentials supplied through
trusted publishing. No PyPI password, API token or repository secret is needed.
The publishing action also creates distribution attestations. Its
upload job has the identity permission; the preceding verification job only
reads repository contents and Actions artifacts. See the
[publishing action's documentation](https://github.com/pypa/gh-action-pypi-publish#trusted-publishing).

Commit and push the workflow to the default branch before creating a release
tag that includes it. GitHub displays manually run workflows from the default
branch, and the selected tag must contain the workflow and release tools.

## Prepare the source and tag

1. Set `__version__` in `src/fortranread/__init__.py`. Setuptools takes the
   distribution version from that declaration; there is no second version to edit.
   Update the changelog and current-version documentation. Use Beta metadata for
   a prerelease and Production/Stable for a final release.
2. Commit the prepared source. The release checker rejects dirty or uncommitted
   files, mismatched versions and tags pointing to another commit.
3. Create an annotated tag on that commit and push the commit/tag:

```console
git tag -a v1.0rc1 -m "fortranread 1.0rc1"
git push origin main
git push origin v1.0rc1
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

## Publish with a manual click

1. Open the successful **Runtime portability** run for the release commit. Copy
   its numeric run ID from the end of its URL, such as `123456789` in
   `https://github.com/k-sriram/fortranread/actions/runs/123456789`.
2. Open **Actions → Publish to PyPI → Run workflow**. Select the release tag
   in the ref selector, enter that qualification run ID and choose `testpypi`
   or `pypi`. TestPyPI is the default; it is a separate index used for rehearsal.
3. Click **Run workflow**. If your environment has an approval rule, approve
   the upload job when GitHub requests it.

The verification job checks that the tag, declared version and qualification
commit agree. It queries GitHub to require a completed, successful run of this
repository's runtime workflow, outside a pull request. It downloads that run's
original and rebuilt archives and all runtime/workload evidence, then reruns
`tools/check_release.py --require-qualified` against those exact bytes.
The explicit `--qualification-run-id` binds the evidence to the selected source
run, since the publishing run has a different ID.

Only after verification succeeds does the upload job receive the original wheel
and source archive. It uses trusted publishing for the chosen index. It never
rebuilds them or uploads the rebuilt wheel. The workflow retains a
`publication-record` artifact with the source-run check, rechecked `release.json`,
`SHA256SUMS` and metadata-validation log. Failures before upload retain their
available diagnostics there too.

For a rehearsal, first choose `testpypi`. To publish the same files to PyPI,
run **Publish to PyPI** again with the same tag and qualification run ID and
choose `pypi`. Both runs use the same qualified files. TestPyPI is optional;
publishing to PyPI does not depend on a TestPyPI upload. Retain the source run's
artifacts until both uploads are complete: expired or deleted artifacts must
be qualified again, and a new build is not assumed to have the old checksums.

Duplicate files cause an upload failure; the workflow does not silently skip
them. For a partial upload, inspect which files the index accepted before
deciding how to recover. Check PyPI's reported file hashes against `release.json`,
and attach the record/checksums and qualification run links to the GitHub release notes.
For a prerelease, mark the GitHub release accordingly. A later final version,
tag and build need their own qualification; renaming prerelease files does
not produce a final release.

References: [Python packaging publication guide](https://packaging.python.org/en/latest/guides/publishing-package-distribution-releases-using-github-actions-ci-cd-workflows/),
[PyPI trusted publishing](https://docs.pypi.org/trusted-publishers/),
and [Git tag documentation](https://git-scm.com/docs/git-tag).
