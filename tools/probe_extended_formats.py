"""Capture M10 format-family, scale, tab and colon evidence on the named build."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.reference.extended_formats_cases import PROGRAM, arguments, cases
from tests.reference.runner import CompilerRunner, ReferenceError, identify_compiler, parse_protocol, sha256
from tools.probe_conversion import catalogue_hash


def capture(compiler_name):
    compiler = identify_compiler(compiler_name)
    compiler.require_reference()
    baseline = json.loads((ROOT / 'src/fortranread/data/profiles/'
                           'gfortran-15.1.0-x86_64-w64-mingw32.json').read_text(encoding='utf-8'))
    if compiler.sha256 != baseline['compiler']['sha256']:
        raise ReferenceError('Compiler executable differs from the recorded baseline build.')
    runtime = baseline['compiler']['runtime']
    if runtime and (compiler.runtime is None or runtime['sha256'] != compiler.runtime['sha256']):
        raise ReferenceError('Fortran runtime differs from the recorded baseline build.')
    items = cases()
    observations = {}
    runner = CompilerRunner(compiler)
    with tempfile.TemporaryDirectory(prefix='fortranread-extended-formats-') as temporary:
        directory = Path(temporary)
        executable = runner.compile(PROGRAM, directory)
        path = directory / 'input.dat'
        for case in items:
            path.write_bytes(case['data'].encode('latin-1'))
            observations[case['id']] = parse_protocol(runner.run(executable, directory, *arguments(case, path)))
    return dict(schema_version=1, profile_id=baseline['id'], captured_utc=datetime.now(timezone.utc).isoformat(),
        compiler=compiler.as_dict(), flags=list(runner.flags), program_sha256=sha256(PROGRAM),
        catalogue_sha256=catalogue_hash(items), cases=items, observations=observations, commands=runner.records,
        classification={
            'language': 'L/D/ES/EN/G input, signed scale factors, T/TL/TR positions and colon control with finite groups and reversion; values and a following A6 read are recorded.',
            'representation': 'Integer/logical kinds 1/2/4/8/16, real 4/8 and character 1 are explicit declarations. Real results use TRANSFER bits. Failed reads expose no destination values.',
            'logical': 'Formatted logical fields accept leading ASCII spaces, an optional period and T/F, ignoring the remaining field content. Blank interpretation does not turn a blank field into false.',
            'scope': 'The typed L contract requires logical destinations. Unchecked GNU L transfers to other storage and other edit families remain outside this contract. Complex input follows separately.',
            'processor': 'Short fields, external comma termination, tabbing around end-of-record and unterminated input follow measured GNU behavior. Raw advancing EOR is normalized as ERROR; IOSTAT/IOMSG retain native evidence.',
        })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compiler', default='gfortran')
    parser.add_argument('--output-dir', type=Path, default=Path('build/extended-formats-reference'))
    args = parser.parse_args()
    try:
        evidence = capture(args.compiler)
    except ReferenceError as error:
        parser.exit(1, f'Extended-format capture failed: {error}\n')
    args.output_dir.mkdir(parents=True, exist_ok=True)
    path = args.output_dir / 'extended-formats.json'
    path.write_text(json.dumps(evidence, indent=2, sort_keys=True) + '\n', encoding='utf-8', newline='\n')
    print(path)


if __name__ == '__main__':
    main()
