import pytest

from fortranread import (
    BinaryConverter,
    FortranReader,
    Integer,
    ProcessorProfile,
    Real,
    TextConverter,
    UnsupportedFeatureError,
    round_decimal,
)


@pytest.mark.parametrize(
    "change",
    [
        "compiler",
        "runtime",
        "environment",
        "flags",
        "default-kind",
        "integer-model",
        "adapter",
    ],
)
def test_changed_evidence_cannot_inherit_baseline_conversion_or_engines(change):
    data = ProcessorProfile.load().to_dict()
    if change == "compiler":
        data["compiler"]["sha256"] = "0" * 64
    elif change == "runtime":
        data["compiler"]["runtime"] = {"path": "other-runtime.dll", "sha256": "0" * 64}
    elif change == "environment":
        data["compiler"]["environment"]["GFORTRAN_CONVERT_UNIT"] = "big_endian"
    elif change == "flags":
        data["provenance"]["flags"].append("-fdefault-integer-8")
    elif change == "default-kind":
        data["measured"]["catalogue"]["default_real"] = 8
    elif change == "integer-model":
        data["measured"]["models"]["integer"]["4"]["minimum"] = "-2147483647"
    else:
        data["adapter_policy"]["allowed_codepoints"] = [0, 127]
    profile = ProcessorProfile.from_dict(data)
    assert profile.policy_id is None
    assert profile.supported_operations == frozenset()
    assert profile.conversion_kinds("real") == ()
    assert profile.binary_kinds("integer") == ()
    for request in [
        lambda: profile.conversion_policy,
        lambda: profile.binary_policy,
        lambda: profile.formatted_policy,
        lambda: profile.list_directed_policy,
        lambda: TextConverter(Real(), profile=profile),
        lambda: BinaryConverter(Integer(), profile=profile),
    ]:
        with pytest.raises(UnsupportedFeatureError):
            request()
    # Exact mathematical conversion remains available for declared real models.
    assert round_decimal(1, 0, Real(8), profile=profile).value == 1.0
    if change != "adapter":
        with FortranReader.internal("1", profile=profile) as reader:
            with pytest.raises(UnsupportedFeatureError):
                reader.read(Integer())


def test_verified_policy_uses_evidence_content_without_following_provenance_paths():
    baseline = ProcessorProfile.load()
    data = baseline.to_dict()
    data["id"] = "local-copy"
    data["compiler"]["executable"] = "/unavailable/gfortran"
    data["provenance"]["observations_path"] = "/unavailable/observations.json"
    copied = ProcessorProfile.from_dict(data)
    assert copied.policy_id == baseline.policy_id == "gnu-15.1.0-mingw32-v1"
    assert copied.supported_operations == baseline.supported_operations
    assert TextConverter(Real(8), profile=copied).convert("1D0").value == 1.0
