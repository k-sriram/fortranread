# M14 functional correctness qualification

Functional correctness passed for implementation commit
`d1cec457eaee129edb7805c2d7b173e8a3205c42` on 2026-11-30.
The [machine-readable receipt](m14-functional-d1cec45.json) records commands,
compiler identity, case counts, boundary hashes and evidence identities.

## Complete regression suite

The full suite passed **26,423 tests with no failures or skips**, including all
16 live native Windows checks. Compiler-independent tests exercised both named
profiles, generated cases, complete public input decks, result-state audits,
following reads and recovery. The run used the recorded Windows compiler and
locale/environment, with compiler identity checked before execution:

```console
python -m pytest tests -c pyproject.toml -q -p no:cacheprovider --run-reference --fortran-compiler gfortran
```

## Fresh native evidence

| Named processor build | Verification |
| --- | --- |
| `gfortran-15.1.0-x86_64-w64-mingw32` | All nine original native components were captured again and compared with their reviewed observations. Separate independent captures also matched all 512 original generated recipes, 564 expanded recipes and three public input decks. |
| `gfortran-15.1.0-x86_64-linux-gnu` | [Fresh native run 46397526354](https://github.com/k-sriram/fortranread/actions/runs/46397526354) passed on the qualified commit, including the reviewed compiler/runtime/dependency identity, nine-component verification, all three M13 captures and the final M13 comparison gate. |

The Windows capture producer imported no reader implementation. Its raw JSON
observations, compiler command logs, difference reports and verification summary
are retained with the test log and JUnit report. Linux artifact
`gnu-linux-candidate`, ID `15368331733`, was uploaded successfully; its digest is
recorded in the receipt alongside the verified job and required-step metadata.

## Compatibility boundaries

There are no unexpected native semantic differences. Each profile still has
one exact reviewed logical-field boundary, case `s8675309-00249-formatted`:
GNU accepts the exhausted internal logical field, while the typed reader
returns `ERROR`. Recipe and native-observation hashes and the exact Python
result were checked without broadening either review entry.

Profile-specific rounding/subnormal rules, typed editing/storage restrictions,
unsupported kinds and malformed-record/timeout classifications retain their
existing contracts and regressions. All 76 recorded runtime/profile/fixture
files, including the boundary review, remained byte-for-byte unchanged. No
runtime code, policy binding, frozen observation or expected result was edited
to obtain a pass.

## Retained evidence and remaining scope

The local raw bundle is `build/verification/m14-functional-d1cec45.zip`.
Its SHA-256 and size are recorded in the receipt. It contains the complete test
log/JUnit, native temporary fixtures, independent Windows captures, verification
scripts, compiler/environment and input hashes, exact boundary audit and fresh
Linux run metadata. The initial command-line discovery error is also retained;
the explicit configuration/test-path invocation above ran the complete suite.
The bundle is a local build artifact and is not committed to Git.

This closes the functional correctness check for the two named processor
builds. Other M14 release checks and the current commit's full cross-host/Python
runtime matrix remain separate acceptance items. No additional compiler or
native platform support is claimed.
