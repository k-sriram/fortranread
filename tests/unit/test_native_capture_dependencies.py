"""Native evidence preparation must work without the Python reader installed."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_all_native_capture_modules_and_inputs_work_without_fortranread():
    # A separate interpreter prevents imports made by pytest or an editable
    # development installation from hiding the native job's missing dependency.
    script = r"""
import importlib
import importlib.abc
import json
from pathlib import Path
import sys

class NoReader(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname == 'fortranread' or fullname.startswith('fortranread.'):
            raise ModuleNotFoundError('native capture imported the Python reader', name=fullname)

assert 'fortranread' not in sys.modules
sys.meta_path.insert(0, NoReader())
sys.path.insert(0, sys.argv[1])
from tools.probe_portability import COMPONENTS
import tools.check_native_profile
for _, module_name in COMPONENTS.values():
    importlib.import_module(module_name)

from tests.reference import (binary_cases, complex_cases, conversion_catalogue,
    extended_formats_cases, formatted_cases, integration_cases, list_cases,
    phase1_cases, source_sequences)
from tests.reference.fixtures import load_manifest
from tests.reference.probes import model_program

for module in (binary_cases, complex_cases, conversion_catalogue,
               extended_formats_cases, formatted_cases, list_cases):
    assert module.cases(), module.__name__
for name in source_sequences.INPUTS:
    assert source_sequences.expected_for(name)
assert integration_cases.legacy_cases()
assert load_manifest()['cases']
rows = json.loads(phase1_cases.CATALOGUE.read_text(encoding='utf-8'))['operations']
assert all(phase1_cases.operation(row) for row in rows)
assert phase1_cases.native_program(phase1_cases.witness_rows(rows))
profile = Path(sys.argv[1]) / 'src/fortranread/data/profiles/gfortran-15.1.0-x86_64-w64-mingw32.json'
assert model_program(json.loads(profile.read_text(encoding='utf-8'))['measured']['catalogue'])
assert 'fortranread' not in sys.modules
print('All nine native capture components prepared without importing fortranread')
"""
    process = subprocess.run(
        [sys.executable, "-I", "-c", script, str(ROOT)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert process.returncode == 0, process.stdout + process.stderr
    assert "All nine native capture components prepared" in process.stdout
