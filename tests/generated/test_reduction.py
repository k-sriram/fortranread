"""Count-aware reduction must preserve structure, failure direction and bounds."""

from copy import deepcopy

import pytest

from tests.generated.cases import generate as original_cases
from tests.generated.expanded_cases import generate, render
from tests.generated.reduce import _counted_text, minimize
from tests.generated.test_evidence import audit_states


def test_dependent_integer_count_and_values_shrink_together():
    case = dict(
        source="external",
        records=None,
        data="4 17 23 bad 99\nNEXT\n",
        operation="dependent",
        format="*",
    )
    seen = []

    def retains(candidate):
        parsed = _counted_text(candidate)
        assert int(candidate["data"].split()[0]) == len(parsed["groups"]) <= 16
        seen.append(candidate)
        return any("bad" in group for group in parsed["groups"])

    reduced, report = minimize(case, retains)
    assert reduced["data"] == "1 bad\nNEXT\n"
    assert report["attempts"] == len(seen) and report["method"] == "count-aware"
    assert case["data"].startswith("4 ")


def test_nested_extents_shrink_with_rows_and_keep_the_bad_value():
    case = dict(
        source="array",
        records=["2 2 17 23 3 99 bad 42"],
        data="2 2 17 23 3 99 bad 42",
        operation="nested",
    )

    def retains(candidate):
        parsed = _counted_text(candidate)
        assert len(parsed["groups"]) <= 8 and all(
            len(row) <= 8 for row in parsed["groups"]
        )
        return any("bad" in group for group in parsed["groups"])

    reduced, report = minimize(case, retains)
    assert reduced["records"] == ["1 1 bad"]
    assert report["attempts"] > 0


@pytest.mark.parametrize("engine", ("list", "formatted", "binary"))
def test_dependent_complex_structure_is_always_rendered_with_matching_counts(engine):
    scenario = "short-imaginary" if engine == "binary" else "bad-imaginary"
    case = next(
        case
        for case in generate(20261129)
        if case.get("engine") == engine
        and case.get("layout") == "dependent"
        and case["scenario"] == scenario
    )

    def retains(candidate):
        assert candidate == render(candidate)
        assert candidate["count"] == len(candidate["structure"]["pairs"])
        assert 1 <= len(candidate["structure"]["pairs"]) <= 4
        return True

    reduced, report = minimize(case, retains)
    assert len(reduced["structure"]["pairs"]) == 1
    assert report["method"] == "count-aware"
    assert minimize(case, retains) == (reduced, report)


def test_budget_and_unknown_counts_cannot_escape_safety_guards():
    case = next(
        case
        for case in generate(20261129)
        if case.get("layout") == "dependent" and case["scenario"] == "success"
    )
    seen = []
    _, report = minimize(case, lambda c: seen.append(c) or False, max_attempts=2)
    assert len(seen) == report["attempts"] == 2
    for case in (
        dict(source="scalar", operation="dependent", data="99999 bad"),
        dict(source="scalar", operation="nested", data="2 99999 bad"),
        dict(raw_hex="FFFFFFFF"),
    ):
        original = deepcopy(case)
        reduced, report = minimize(
            case, lambda c: pytest.fail("unbounded native input")
        )
        assert report["attempts"] == 0 and reduced == original


@pytest.mark.reference
def test_reduced_dependent_cases_remain_valid_native_probes(
    reference_compiler, tmp_path, audit_states
):
    from tests.generated.expanded_oracle import NativeOracle
    from tests.generated.expanded_replay import differences, python_observation
    from tests.generated.replay import differences as original_differences
    from tests.generated.replay import python_observation as original_python

    oracle = NativeOracle(reference_compiler, tmp_path)
    original = original_cases(20261129)
    cases = [
        dict(
            next(case for case in original if case.get("operation") == operation),
            source="external",
            post="none",
            records=None,
            data=data,
            decimal="POINT",
        )
        for operation, data in (
            ("dependent", "4 17 bad 19 23\nNEXT\n"),
            ("nested", "2 2 17 23 3 99 bad 42\nNEXT\n"),
        )
    ]
    cases += [
        next(
            case
            for case in generate(20261129)
            if case.get("engine") == engine
            and case.get("layout") == "dependent"
            and case["scenario"] == scenario
        )
        for engine, scenario in (
            ("list", "bad-imaginary"),
            ("formatted", "bad-imaginary"),
            ("binary", "short-imaginary"),
        )
    ]
    for case in cases:
        expanded = case["generator_version"] == 2

        def retains(candidate):
            native = oracle.observe(candidate)
            actual = (python_observation if expanded else original_python)(
                candidate, "gfortran-15.1.0-x86_64-w64-mingw32"
            )
            assert not (differences if expanded else original_differences)(
                candidate, native, actual
            )
            return native["first_condition"] == "ERROR"

        reduced, report = minimize(case, retains, max_attempts=25)
        assert report["attempts"] > 0 and retains(reduced)
