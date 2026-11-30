"""Version 2 replay with explicit projection of an unentered dependent group."""

from tests.generated.replay import expected_observation as original_expected
from tests.reference import binary_cases, complex_cases


def python_observation(case, profile, *, transport="binary"):
    from fortranread import ProcessorProfile

    if isinstance(profile, str):
        profile = ProcessorProfile.load(profile)
    if case["generator_engine"] == "binary":
        return binary_cases.python_observation(
            case,
            bytes.fromhex(case["raw_hex"]),
            profile=profile,
            forward=transport == "forward",
        )
    files = (
        {"expanded": dict(hex=case["raw_hex"])} if case["engine"] == "binary" else {}
    )
    return complex_cases.python_observation(
        case, files, transport, reusable=True, profile=profile
    )


def expected_observation(case, native, *, transport="binary"):
    expected = original_expected(case, native)
    if case.get("layout") == "dependent" and case["scenario"] == "slash":
        expected = {
            key: value
            for key, value in expected.items()
            if not key.startswith("value_") or key == "value_1"
        }
    if transport == "forward" and case.get("post") in ("rewind", "backspace"):
        expected = {
            key: value for key, value in expected.items() if not key.startswith("next_")
        }
    return expected


def differences(case, native, actual, *, transport="binary"):
    expected = expected_observation(case, native, transport=transport)
    return {
        key: dict(native=expected.get(key), python=actual.get(key))
        for key in sorted(expected.keys() | actual.keys())
        if expected.get(key) != actual.get(key)
    }
