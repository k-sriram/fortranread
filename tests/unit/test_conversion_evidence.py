import hashlib
import json

import pytest

from fortranread import (
    UNDEFINED,
    Character,
    ConversionContext,
    Integer,
    IOCondition,
    Logical,
    ProcessorProfile,
    Real,
    RealClass,
    convert_text,
)
from tests.reference.conversion_cases import FIXTURE, PROGRAM
from tests.reference.conversion_catalogue import cases
from tests.reference.runner import DEFAULT_FLAGS
from tools.probe_conversion import catalogue_hash

ITEMS = cases()
SCALARS = [item for item in ITEMS if item.get("scope", "scalar") == "scalar"]


@pytest.fixture(scope="module")
def frozen():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def descriptor(item):
    if item["family"] == "integer":
        return Integer(item["kind"])
    if item["family"] == "real":
        return Real(item["kind"])
    if item["family"] == "logical":
        return Logical(item["kind"])
    return Character(item["length"], item["kind"])


def context(item):
    return ConversionContext(
        item["edit"],
        width=item["width"],
        digits=item["digits"],
        decimal=item["decimal"],
        blank=item["blank"],
        rounding=item["rounding"],
    )


@pytest.mark.parametrize("item", SCALARS, ids=lambda item: item["id"])
def test_scalar_conversion_matches_language_and_processor_evidence(
    item, frozen, profile
):
    assert frozen["observations"][item["id"]] == item["expected"]
    result = convert_text(
        item["text"], descriptor(item), profile=profile, context=context(item)
    )
    if result.condition is IOCondition.ERROR:
        assert (
            result.value is UNDEFINED
            and result.real is None
            and result.diagnostic is not None
        )
        actual = "ERROR"
    elif result.real is not None:
        actual = "OK:" + result.real.bits
    elif item["family"] == "logical":
        actual = "OK:T" if result.value else "OK:F"
    elif item["family"] == "character":
        actual = "OK:" + result.value.encode("latin-1").hex().upper()
    else:
        actual = "OK:" + str(result.value)
    assert actual == item["expected"]


def test_conversion_evidence_provenance_and_scope(frozen, profile):
    assert frozen["cases"] == ITEMS
    assert frozen["flags"] == list(DEFAULT_FLAGS)
    assert frozen["program_sha256"] == hashlib.sha256(PROGRAM.read_bytes()).hexdigest()
    assert frozen["catalogue_sha256"] == catalogue_hash(ITEMS)
    assert frozen["compiler"]["sha256"] == profile.data["compiler"]["sha256"]
    assert frozen["profile_id"] == profile.id
    deferred = [item for item in ITEMS if item.get("scope", "scalar") != "scalar"]
    assert {item["scope"] for item in deferred} == {"record-padding", "list-lexing"}
    assert all(item["classification"].startswith("processor-") for item in deferred)
    for family in ("integer", "real", "logical", "character"):
        assert set(profile.conversion_kinds(family)) == {
            item["kind"] for item in SCALARS if item["family"] == family
        }
    assert profile.supported_operations == frozenset(
        {"list-directed", "explicit-formatted", "sequential-unformatted"}
    )


def test_real_status_is_mathematical_not_a_host_floating_exception_flag(profile):
    exact_tiny = next(
        item for item in SCALARS if item["id"] == "r4_LIST_min_subnormal_0"
    )
    result = convert_text(exact_tiny["text"], Real(), profile=profile)
    assert result.real.classification is RealClass.SUBNORMAL
    assert not result.real.inexact and not result.real.underflow
    halfway = next(item for item in SCALARS if item["id"] == "r4_LIST_half_subnormal_1")
    result = convert_text(halfway["text"], Real(), profile=profile)
    assert (
        result.real.bits == "80000000" and result.real.underflow and result.real.inexact
    )
    normal_transition = next(
        item for item in SCALARS if item["id"] == "r8_LIST_normal_transition_0"
    )
    result = convert_text(normal_transition["text"], Real(8), profile=profile)
    assert (
        result.real.classification is RealClass.NORMAL
        and result.real.inexact
        and not result.real.underflow
    )


@pytest.mark.parametrize("kind,promoted", [(4, "00800000"), (8, "0010000000000000")])
def test_profile_deviation_is_explicit_and_does_not_change_the_exact_backend(
    kind, promoted
):
    from fortranread import round_decimal

    item = next(
        item for item in SCALARS if item["id"] == f"r{kind}_LIST_subnormal_midpoint_0"
    )
    whole, fractional = item["text"].split(".")
    mathematical = round_decimal(int(whole + fractional), -len(fractional), Real(kind))
    assert mathematical.real.bits == ("00000002" if kind == 4 else "0000000000000002")
    assert mathematical.real.classification is RealClass.SUBNORMAL
    assert mathematical.real.deviation is None
    compatible = convert_text(item["text"], Real(kind))
    assert compatible.real.bits == promoted
    assert compatible.real.classification is RealClass.NORMAL
    assert compatible.real.deviation == "subnormal-midpoint-promotion"


def test_runtime_conversion_policy_is_immutable_and_matches_the_captured_boundaries(
    profile,
):
    from tests.reference.conversion_catalogue import PROMOTED_POWERS

    policy = profile.conversion_policy
    assert policy["subnormal_midpoint_promotions"]["32"] == PROMOTED_POWERS[4]
    assert policy["subnormal_midpoint_promotions"]["64"] == PROMOTED_POWERS[8]
    with pytest.raises(TypeError):
        policy["rounding"]["UP"] = "UP"
    assert profile.conversion_kinds("real") == (4, 8)
