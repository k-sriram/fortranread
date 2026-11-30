import json

import pytest

from tests.reference.complex_cases import FIXTURE
from tools.probe_complex import capture


@pytest.mark.reference
def test_live_complex_models_storage_and_sequences_match_reviewed_evidence(
    reference_compiler,
):
    expected = json.loads(FIXTURE.read_text(encoding="utf-8"))
    actual = capture(reference_compiler.executable)
    for key in (
        "profile_id",
        "policy_id",
        "flags",
        "program_sha256",
        "catalogue_sha256",
        "measurements",
        "files",
        "cases",
        "observations",
        "classification",
    ):
        assert actual[key] == expected[key], key
