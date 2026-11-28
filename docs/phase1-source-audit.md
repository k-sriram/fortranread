# Phase one source audit

Audited on 2026-11-27. This is a static source baseline, not a compatibility result.

## Source versions

| Source | SHA-256 | List-directed | Explicit format | Unformatted | Total |
| --- | --- | ---: | ---: | ---: | ---: |
| TLUSTY `tlusty205.f` | `331c665361df1d2c0c189852c755e1174e7ec4c69bf165ab1e808582bbe3a3f9` | 208 | 24 | 15 | 247 |
| SYNSPEC `synspec51.f` | `1e52ffe5537bf7a467b88ee95592441e92408cad52011be007aedc550ce56a3e` | 144 | 39 | 0 | 183 |

The machine-readable [inventory](audit/phase1-read-inventory.json) records absolute
source paths, checksums for every included declaration file, read statement IDs,
routines, controls, input expressions, resolved format text and positioning sites.
Original scientific source files remain outside this repository.

## Method and limits

The scan treats the supplied `.f` files as fixed form with code in columns 7-72.
It joins continuations, omits comment records and inline comments, and locates
READ controls outside quoted text. Labeled formats are resolved within each
program unit. Conditional branches are included; execution paths are not inferred.
The 13 local include files were checked and contain no additional READ statements
or nested INCLUDE statements.

Every read has a baseline identifier formed from filename and physical starting
line, for example `synspec51.f:1824`. IDs must be rebaselined after source edits;
use the hashes to detect drift. A physical starting line is not a stable identity
across modified source versions.

The frozen inventory retains its original pending statuses. The subsequent
[operation catalogue](coverage/README.md) resolves destination types and
character lengths for all 430 sites using the compiler and now links each to
an executable Python operation and native regression witness. Neither development
audit is a production Fortran-source parser.

## Requirements established by the sources

- Empty input lists occur in both programs and affect records consumed.
- Explicit formats use A, I, F, E, X, repeats, nested groups and slash transitions.
- Internal formatted reads occur on TLUSTY KUR and SYNSPEC STR character buffers.
- Some array bounds depend on earlier values in the same READ statement.
- TLUSTY uses sequential unformatted reads, including partial-record reads.
- Both programs reposition files using REWIND and BACKSPACE.
- TLUSTY implicit declarations include eight-byte reals and one-byte logicals.
- END and ERR specifiers occur; no IOSTAT or EOR read specifiers were found.
- No namelist, nonadvancing, direct-access or stream-access operations were found.

The unformatted opacity-table branches' connection assumptions are resolved in
the completed catalogue. GNU's implicit unformatted READ opens `fort.53` as
UNFORMATTED when unit 53 is unopened; an existing formatted connection is
incompatible. This establishes the read's connection requirements without
claiming the enclosing scientific execution path is valid or reachable.

## Explicit formats

These are distinct input formats after normalizing case and whitespace. Sites
are physical starting lines, not runtime repetitions.

| Source | Format | Sites |
| --- | --- | --- |
| tlusty205.f | `(A1)` | 966, 1021, 1143 |
| tlusty205.f | `(A)` | 1591, 1606, 30674 |
| tlusty205.f | `(A15,6X,F8.5)` | 2920 |
| tlusty205.f | `(4X,F8.0)` | 2921 |
| tlusty205.f | `(A15)` | 2940, 2984 |
| tlusty205.f | `(10X,I3)` | 2942 |
| tlusty205.f | `(3I4,2X,4(I4,1X,E9.3))` | 25535 |
| tlusty205.f | `(14X,4(I4,1X,E9.3))` | 25543 |
| tlusty205.f | `(1X)` | 28670, 47149, 47179 |
| tlusty205.f | `(I7,13X,I6,12X,I6)` | 35937 |
| tlusty205.f | `(8X,F4.1,4X,F13.3,18X,3E9.2)` | 35945, 36003 |
| tlusty205.f | `(F11.4,F7.3,2I4,I1)` | 36199 |
| tlusty205.f | `(10F8.5)` | 44562, 44572 |
| tlusty205.f | `(A8,E11.5,4E12.5,I1,(I2,I3),3(I2,I2))` | 45047 |
| tlusty205.f | `(40X,F17.14)` | 47295 |
| synspec51.f | `(A1)` | 626, 699, 792 |
| synspec51.f | `(A)` | 924, 939, 11209, 19911 |
| synspec51.f | `(1X)` | 6068, 6082, 6095, 6203, 6709, 6719, 19759, 19789 |
| synspec51.f | `(12X,I1,9X,I1)` | 6075 |
| synspec51.f | `(/9X,I2,7X,F10.3,13X,I2,6X,E8.1,7X,I3/)` | 6406, 6421 |
| synspec51.f | `(5E10.2)` | 6410 |
| synspec51.f | `(//14X,I2,9X,I2/)` | 6699 |
| synspec51.f | `(2X,I4,F10.3,5F12.3)` | 6707 |
| synspec51.f | `(2X,I4,F10.2,5F12.2/4X,5F12.2)` | 6708 |
| synspec51.f | `(10F8.3)` | 6720 |
| synspec51.f | `(F10.4)` | 7817, 16346 |
| synspec51.f | `(F10.4,F6.2,F7.3,F12.3,F4.1,F12.3,F4.1,3F7.2,I2)` | 7835 |
| synspec51.f | `(F10.4,2F6.2,F11.3,F4.1,F12.3,F4.1,E10.3,3I3)` | 7840 |
| synspec51.f | `(F10.4,F7.3,F6.2,F11.3,F5.1,A11,F11.3,F5.1)` | 7845 |
| synspec51.f | `(4X,F8.0,9X,F8.5)` | 9529 |
| synspec51.f | `(/////////////////////10X,I3/)` | 9530 |
| synspec51.f | `(3I4,2X,4(I4,1X,E9.3))` | 15969 |
| synspec51.f | `(14X,4(I4,1X,E9.3))` | 15977 |
| synspec51.f | `(A4,I6,F10.3,2I5,F10.5,F10.6)` | 17088 |
| synspec51.f | `(A8,E11.5,4E12.5,I1,(I2,I3),3(I2,I2))` | 17138 |
| synspec51.f | `(I4,I3,E8.1,E8.1)` | 19912 |
| synspec51.f | `(9E8.1)` | 19923 |
| synspec51.f | `(9F8.3)` | 19939 |
| synspec51.f | `(9F8.2)` | 19941 |
| synspec51.f | `(6E12.5)` | 19950 |

## Updating the baseline

Re-audit the named sources with their includes after a source or build-setting
change. Preserve the method, source hashes and new per-site classification.
Review count changes and formats before replacing the baseline.
`tools/catalogue_operations.py` validates the frozen source/include hashes and
regenerates compiler-resolved requirements. Refreshing the original static
inventory and completing the runtime coverage mapping are separate activities.

All 430 sites now map to supported operations and regression witnesses,
including four GNU A-to-real storage extensions. The feature matrix supplies
generic tests beyond those bounded examples; the original audit remains frozen.
