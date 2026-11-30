"""Replay only defined native observables, retaining diagnostics as raw evidence."""

import json
from pathlib import Path

from tests.generated.cases import digest
from tests.reference import (
    binary_cases,
    complex_cases,
    extended_formats_cases,
    list_cases,
)

REVIEWS = Path(__file__).with_name("reviews.json")


def reviewed_boundary(case, native, actual, profile_id):
    """Match an exact reviewed recipe and observation, never a broad waiver."""
    for review in json.loads(REVIEWS.read_text(encoding="utf-8"))["boundaries"]:
        if (
            review["case_sha256"] == digest(case)
            and review["profile_id"] == profile_id
            and review["native_sha256"] == digest(native)
            and review["python"] == actual
        ):
            return True
    return False


def python_observation(case, profile, *, transport="binary"):
    from fortranread import ProcessorProfile

    if isinstance(profile, str):
        profile = ProcessorProfile.load(profile)
    engine = case["generator_engine"]
    if engine == "binary":
        return binary_cases.python_observation(
            case, bytes.fromhex(case["raw_hex"]), profile=profile
        )
    if engine == "complex":
        return complex_cases.python_observation(
            case, {}, transport, reusable=True, profile=profile
        )
    module = list_cases if engine == "list" else extended_formats_cases
    return module.python_observation(case, profile=profile, transport=transport)


def expected_observation(case, native):
    if case["generator_engine"] == "complex":
        return {
            key: value
            for key, value in complex_cases.expected_observation(case, native).items()
            if key != "array_preparation_sha256"
        }
    return {
        key: value
        for key, value in native.items()
        if not key.endswith(("_iostat", "_message", ".iostat", ".message"))
        and key != "array_preparation_sha256"
    }


def differences(case, native, actual):
    expected = expected_observation(case, native)
    return {
        key: dict(native=expected.get(key), python=actual.get(key))
        for key in sorted(expected.keys() | actual.keys())
        if expected.get(key) != actual.get(key)
    }
