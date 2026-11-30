"""Freeze the reviewed API and demonstrate that accidental contract changes fail."""

import copy
import inspect
import json
from enum import Enum
from pathlib import Path, PurePath
from typing import Literal

import pytest

import fortranread as fr
from tools.check_api import BASELINE, api_diff, capture_api, main


def test_public_api_matches_reviewed_baseline():
    expected = json.loads(BASELINE.read_text(encoding="utf-8"))
    changes = api_diff(expected, capture_api())
    assert not changes, "Public API compatibility baseline changed:\n" + changes


@pytest.mark.parametrize("operation", ["add", "remove"])
def test_export_changes_require_review(monkeypatch, operation):
    before = capture_api()
    if operation == "add":
        monkeypatch.setattr(fr, "NewReader", fr.FortranReader, raising=False)
        monkeypatch.setattr(fr, "__all__", [*fr.__all__, "NewReader"])
    else:
        monkeypatch.setattr(
            fr, "__all__", [name for name in fr.__all__ if name != "Real"]
        )
    after = capture_api()
    assert before["exports"] != after["exports"]
    assert api_diff(before, after)


@pytest.mark.parametrize(
    "target,parameter,updates",
    [
        (fr.FortranReader.read, "format", {"default": "(I3)"}),
        (
            fr.PlanExecution.assign,
            "real",
            {"kind": inspect.Parameter.POSITIONAL_OR_KEYWORD},
        ),
        (fr.FortranReader.read, "types", {"annotation": int}),
    ],
)
def test_signature_and_default_changes_require_review(
    monkeypatch, target, parameter, updates
):
    before = capture_api()
    signature = inspect.signature(target)
    changed = [
        item.replace(**updates) if item.name == parameter else item
        for item in signature.parameters.values()
    ]
    monkeypatch.setattr(
        target, "__signature__", signature.replace(parameters=changed), raising=False
    )
    assert api_diff(before, capture_api())


def test_return_annotation_changes_require_review(monkeypatch):
    before = capture_api()
    target = fr.FortranReader.read
    monkeypatch.setattr(
        target,
        "__signature__",
        inspect.signature(target).replace(return_annotation=str),
        raising=False,
    )
    assert api_diff(before, capture_api())


def test_enum_member_values_require_review(monkeypatch):
    before = capture_api()
    changed = Enum(
        "IOCondition",
        {
            name: "SUCCESS" if name == "OK" else member.value
            for name, member in fr.IOCondition.__members__.items()
        },
        type=str,
    )
    monkeypatch.setattr(fr, "IOCondition", changed)
    after = capture_api()
    assert before["objects"]["IOCondition"] != after["objects"]["IOCondition"]
    assert api_diff(before, after)


def test_dataclass_field_order_requires_review(monkeypatch):
    before = capture_api()
    fields = dict(reversed(list(fr.Diagnostic.__dataclass_fields__.items())))
    monkeypatch.setattr(fr.Diagnostic, "__dataclass_fields__", fields)
    after = capture_api()
    assert (
        before["objects"]["Diagnostic"]["dataclass"]
        != after["objects"]["Diagnostic"]["dataclass"]
    )
    assert api_diff(before, after)


def test_dataclass_default_changes_require_review(monkeypatch):
    before = capture_api()
    fields = dict(fr.ConnectionModes.__dataclass_fields__)
    fields["pad"] = copy.copy(fields["pad"])
    fields["pad"].default = "NO"
    monkeypatch.setattr(fr.ConnectionModes, "__dataclass_fields__", fields)
    assert api_diff(before, capture_api())


def test_exception_inheritance_requires_review(monkeypatch):
    before = capture_api()
    changed = type("InputError", (ValueError,), {"__module__": "fortranread.errors"})
    monkeypatch.setattr(fr, "InputError", changed)
    after = capture_api()
    assert (
        before["objects"]["InputError"]["exception_mro"]
        != after["objects"]["InputError"]["exception_mro"]
    )
    assert api_diff(before, after)


def test_public_constant_changes_require_review(monkeypatch):
    before = capture_api()
    monkeypatch.setattr(fr, "DEFAULT_PROFILE", "another-profile")
    assert api_diff(before, capture_api())


def test_alias_definitions_require_review(monkeypatch):
    before = capture_api()
    monkeypatch.setattr(fr, "StreamCookie", int | str)
    assert api_diff(before, capture_api())


def test_read_only_properties_require_review(monkeypatch):
    before = capture_api()
    original = fr.FortranReader.identity

    def set_identity(self, value: str) -> None:
        pass

    monkeypatch.setattr(
        fr.FortranReader, "identity", property(original.fget, set_identity)
    )
    assert api_diff(before, capture_api())


def test_read_context_construction_and_private_fields_are_outside_contract(monkeypatch):
    before = capture_api()
    monkeypatch.setattr(
        fr.ReadContext, "__signature__", inspect.Signature(), raising=False
    )
    fields = dict(fr.Format.__dataclass_fields__)
    del fields["_items"]
    monkeypatch.setattr(fr.Format, "__dataclass_fields__", fields)
    assert capture_api() == before
    assert "constructor" not in before["objects"]["ReadContext"]
    assert "dataclass" not in before["objects"]["ReadContext"]


def test_version_number_and_export_order_can_change_without_rebaselining(monkeypatch):
    before = capture_api()
    monkeypatch.setattr(fr, "__version__", "1.0.0")
    monkeypatch.setattr(fr, "__all__", list(reversed(fr.__all__)))
    assert capture_api() == before


def test_evaluated_and_string_annotations_have_the_same_baseline(monkeypatch):
    before = capture_api()
    target = fr.FortranReader.read
    monkeypatch.setattr(
        target, "__annotations__", inspect.get_annotations(target, eval_str=True)
    )
    assert capture_api() == before


@pytest.mark.parametrize("module", ["pathlib", "pathlib._local"])
def test_public_path_name_is_independent_of_stdlib_storage(monkeypatch, module):
    # Python 3.13 exposes Path from a private module; both spellings name
    # exactly the same public type accepted by our API.
    monkeypatch.setattr(Path, "__module__", module)
    expected = json.loads(BASELINE.read_text(encoding="utf-8"))
    assert not api_diff(expected, capture_api())


def test_public_path_normalization_still_detects_a_different_type(monkeypatch):
    before = capture_api()
    target = fr.FortranReader.__init__
    signature = inspect.signature(target)
    changed = [
        item.replace(annotation=str | PurePath) if item.name == "path" else item
        for item in signature.parameters.values()
    ]
    monkeypatch.setattr(
        target, "__signature__", signature.replace(parameters=changed), raising=False
    )
    assert api_diff(before, capture_api())


def test_literal_order_does_not_change_the_contract(monkeypatch):
    before = capture_api()
    target = fr.Diagnostic.__init__
    annotations = {
        **target.__annotations__,
        "component": Literal["imag", "real"] | None,
    }
    monkeypatch.setattr(target, "__annotations__", annotations)
    assert capture_api() == before


def test_json_scalar_type_changes_are_not_equal():
    assert api_diff({"default": False}, {"default": 0})


def test_unknown_defaults_fail_instead_of_freezing_object_repr(monkeypatch):
    target = fr.FortranReader.read
    signature = inspect.signature(target)
    changed = [
        item.replace(default=object()) if item.name == "format" else item
        for item in signature.parameters.values()
    ]
    monkeypatch.setattr(
        target, "__signature__", signature.replace(parameters=changed), raising=False
    )
    with pytest.raises(TypeError, match="stable encoding"):
        capture_api()


def test_check_and_candidate_commands_preserve_reviewed_baseline(
    tmp_path, monkeypatch, capsys
):
    baseline = tmp_path / "baseline.json"
    baseline.write_text(json.dumps(capture_api(), indent=2), encoding="utf-8")
    original = baseline.read_bytes()
    assert main(["--baseline", str(baseline)]) == 0
    capsys.readouterr()

    monkeypatch.setattr(fr, "DEFAULT_PROFILE", "another-profile")
    assert main(["--baseline", str(baseline)]) == 1
    assert "DEFAULT_PROFILE" in capsys.readouterr().err
    assert baseline.read_bytes() == original

    candidate = tmp_path / "candidates/api.json"
    assert main(["--baseline", str(baseline), "--candidate", str(candidate)]) == 0
    assert json.loads(candidate.read_text(encoding="utf-8")) == capture_api()
    assert baseline.read_bytes() == original

    with pytest.raises(SystemExit) as error:
        main(["--baseline", str(baseline), "--candidate", str(baseline)])
    assert error.value.code == 2
    assert baseline.read_bytes() == original
