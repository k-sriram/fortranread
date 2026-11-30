import json

import pytest

from tests.reference.conversion_cases import FIXTURE
from tools.probe_conversion import capture


@pytest.mark.reference
def test_live_conversion_capture_matches_reviewed_evidence(reference_compiler):
    frozen = json.loads(FIXTURE.read_text(encoding="utf-8"))
    observed = capture(reference_compiler.executable)
    for field in (
        "profile_id",
        "flags",
        "program_sha256",
        "catalogue_sha256",
        "cases",
        "observations",
        "classification",
    ):
        assert observed[field] == frozen[field]
