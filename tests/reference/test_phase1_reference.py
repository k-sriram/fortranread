import json

import pytest

from tests.reference.phase1_cases import FIXTURE
from tools.probe_phase1 import capture


@pytest.mark.reference
def test_live_phase1_witnesses_and_integration_match_reviewed_evidence(
    reference_compiler,
):
    frozen = json.loads(FIXTURE.read_text(encoding="utf-8"))
    observed = capture(reference_compiler.executable)
    for key in (
        "flags",
        "inventory_sha256",
        "program_sha256",
        "operations_sha256",
        "cases",
        "fixtures",
        "observations",
        "classification",
        "integration",
        "integration_program_sha256",
        "legacy_cases",
        "legacy_observations",
        "legacy_program_sha256",
    ):
        assert observed[key] == frozen[key], key
