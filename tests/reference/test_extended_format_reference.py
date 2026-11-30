import json

import pytest

from tests.reference.extended_formats_cases import FIXTURE
from tools.probe_extended_formats import capture


@pytest.mark.reference
def test_live_extended_formats_match_reviewed_evidence(reference_compiler):
    expected = json.loads(FIXTURE.read_text(encoding="utf-8"))
    actual = capture(reference_compiler.executable)
    for key in (
        "profile_id",
        "flags",
        "program_sha256",
        "catalogue_sha256",
        "cases",
        "observations",
        "classification",
    ):
        assert actual[key] == expected[key], key
