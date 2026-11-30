"""Compiler-independent loading of measured processor models.

The frozen evidence's implementation section describes its M1 capture. Current
contract capabilities are derived here, separately from input-engine support.
"""

import json
import math
import re
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from importlib.resources import files
from pathlib import Path
from types import MappingProxyType
from typing import Any, cast

from .errors import UnsupportedFeatureError

DEFAULT_PROFILE = "gfortran-15.1.0-x86_64-w64-mingw32"
FAMILIES = ("integer", "real", "logical", "character")


def _freeze(value: Any) -> Any:
    if isinstance(value, Mapping):
        if any(type(key) is not str for key in value):
            raise ValueError("profile object keys must be strings")
        return MappingProxyType({key: _freeze(item) for key, item in value.items()})
    if isinstance(value, (tuple, list)):
        return tuple(_freeze(item) for item in value)
    if type(value) is float and not math.isfinite(value):
        raise ValueError("profile numbers must be finite")
    if value is None or type(value) in (str, int, float, bool):
        return value
    raise ValueError("profile data must contain JSON-compatible values")


def _thaw(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: _thaw(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_thaw(item) for item in value]
    return value


# Captured independently by the conversion probe. Keys identify storage models,
# not compiler kind numbers. The finite subnormal boundary exceptions are
# processor deviations, not IEEE rounding rules.
_CONVERSION_POLICY = _freeze(
    {
        "rounding": {
            name: "NEAREST"
            for name in (
                "PROCESSOR_DEFINED",
                "NEAREST",
                "COMPATIBLE",
                "UP",
                "DOWN",
                "ZERO",
            )
        },
        "finite_overflow": "INFINITY",
        "formatted_exponent_maximum": 9999,
        "nan": "CANONICAL_SIGNED_QUIET",
        "subnormal_midpoint_promotions": {
            "32": tuple(range(1, 23)),
            "64": (*range(1, 28), 36, 37, 38, 46, 47, 48, 50),
        },
    }
)


# Each entry has its own captured build, dependency closure and measured I/O
# boundary. Resource names are explicit registration, never inferred from IDs.
_REVIEWED_PROFILES = {
    DEFAULT_PROFILE: "gnu-15.1.0-mingw32-v1",
    "gfortran-15.1.0-x86_64-linux-gnu": "gnu-15.1.0-linux-gnu-v1",
}
_CONVERSION_POLICIES = MappingProxyType(
    {
        "gnu-15.1.0-mingw32-v1": _CONVERSION_POLICY,
        "gnu-15.1.0-linux-gnu-v1": _freeze(
            {
                "rounding": {
                    "PROCESSOR_DEFINED": "NEAREST",
                    "NEAREST": "NEAREST",
                    "COMPATIBLE": "NEAREST",
                    "UP": "UP",
                    "DOWN": "DOWN",
                    "ZERO": "ZERO",
                },
                "finite_overflow": "BY_EFFECTIVE_ROUNDING",
                "formatted_exponent_maximum": 9999,
                "nan": "CANONICAL_SIGNED_QUIET",
                "subnormal_midpoint_promotions": {"32": (), "64": ()},
            }
        ),
    }
)


def _integer(value: Any, path: str, *, minimum: int = 1) -> int:
    if type(value) is not int or value < minimum:
        raise ValueError(f"{path}: expected an integer >= {minimum}")
    return value


def _mapping(value: Any, path: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(type(key) is not str for key in value):
        raise ValueError(f"{path}: expected an object with string keys")
    return value


def _strings(value: Any, path: str) -> None:
    if not isinstance(value, (tuple, list)) or any(
        type(item) is not str for item in value
    ):
        raise ValueError(f"{path}: expected a list of strings")


def _hash(value: Any, path: str) -> None:
    if not isinstance(value, str) or not re.fullmatch("[0-9a-fA-F]{64}", value):
        raise ValueError(f"{path}: expected a SHA-256 hex digest")


def _metadata(data: Mapping[str, Any]) -> None:
    if data["status"] != "measured-reference-not-runtime-support":
        raise ValueError("status: expected measured-reference-not-runtime-support")
    compiler = _mapping(data["compiler"], "compiler")
    for key in ("executable", "version", "target", "banner"):
        if not isinstance(compiler[key], str) or not compiler[key]:
            raise ValueError(f"compiler.{key}: expected a nonempty string")
    _hash(compiler["sha256"], "compiler.sha256")
    environment = _mapping(compiler["environment"], "compiler.environment")
    if any(
        value is not None and type(value) is not str for value in environment.values()
    ):
        raise ValueError("compiler.environment: expected strings or null")
    runtime = compiler["runtime"]
    if runtime is not None:
        runtime = _mapping(runtime, "compiler.runtime")
        if not isinstance(runtime["path"], str):
            raise ValueError("compiler.runtime.path: expected a string")
        _hash(runtime["sha256"], "compiler.runtime.sha256")
    provenance = _mapping(data["provenance"], "provenance")
    if not isinstance(provenance["observations_path"], str):
        raise ValueError("provenance.observations_path: expected a string")
    _hash(provenance["observations_sha256"], "provenance.observations_sha256")
    hashes = _mapping(provenance["program_sha256"], "provenance.program_sha256")
    for key, value in hashes.items():
        _hash(value, f"provenance.program_sha256.{key}")
    _strings(provenance["flags"], "provenance.flags")
    implementation = _mapping(data["implementation"], "implementation")
    if (
        implementation["state"] != "unimplemented"
        or implementation["supported_operations"] != []
    ):
        raise ValueError(
            "implementation: schema 1 records an unimplemented reference capture"
        )
    kinds = _mapping(
        implementation["supported_kinds"], "implementation.supported_kinds"
    )
    if set(kinds) != set(FAMILIES) or any(value != [] for value in kinds.values()):
        raise ValueError(
            "implementation.supported_kinds: reference capture kinds must be empty"
        )


def _validate(data: Mapping[str, Any]) -> None:
    try:
        if type(data["schema_version"]) is not int or data["schema_version"] != 1:
            raise ValueError("schema_version: only version 1 is supported")
        if not isinstance(data["id"], str) or not re.fullmatch(
            r"[A-Za-z0-9_.-]+", data["id"]
        ):
            raise ValueError("id: expected a profile identifier")
        _metadata(data)
        measured = _mapping(data["measured"], "measured")
        catalogue = _mapping(measured["catalogue"], "measured.catalogue")
        models = _mapping(measured["models"], "measured.models")
        for family in FAMILIES:
            path = f"measured.catalogue.{family}_kinds"
            kinds = catalogue[f"{family}_kinds"]
            if not isinstance(kinds, (list, tuple)) or not kinds:
                raise ValueError(f"{path}: expected a nonempty kind list")
            for kind in kinds:
                _integer(kind, path)
            if len(set(kinds)) != len(kinds):
                raise ValueError(f"{path}: duplicate kinds")
            if (
                catalogue[f"default_{family}"] not in kinds
                or type(catalogue[f"default_{family}"]) is not int
            ):
                raise ValueError(f"default_{family}: must be an available kind")
            family_models = _mapping(models[family], f"models.{family}")
            if set(family_models) != {str(kind) for kind in kinds}:
                raise ValueError(f"models.{family}: models must match catalogue kinds")
            for kind in kinds:
                model = _mapping(family_models[str(kind)], f"models.{family}.{kind}")
                bits = _integer(
                    model["unit_bits" if family == "character" else "storage_bits"],
                    f"{family}.{kind}.bits",
                )
                if bits % 8:
                    raise ValueError(
                        f"{family}.{kind}: storage must contain whole bytes"
                    )
                if family == "integer":
                    bounds = []
                    for key in ("minimum", "maximum"):
                        if not isinstance(model[key], str) or not re.fullmatch(
                            r"-?[0-9]+", model[key]
                        ):
                            raise ValueError(
                                f"integer.{kind}.{key}: expected a decimal integer "
                                "string"
                            )
                        bounds.append(int(model[key]))
                    if (
                        not -(1 << (bits - 1))
                        <= bounds[0]
                        < 0
                        < bounds[1]
                        < (1 << (bits - 1))
                    ):
                        raise ValueError(f"integer.{kind}: invalid signed range")
                elif family == "real":
                    for key in (
                        "radix",
                        "digits",
                        "max_exponent",
                        "decimal_precision",
                        "decimal_range",
                    ):
                        _integer(model[key], f"real.{kind}.{key}")
                    if (
                        model["radix"] < 2
                        or type(model["min_exponent"]) is not int
                        or model["min_exponent"] >= model["max_exponent"]
                    ):
                        raise ValueError(
                            f"real.{kind}: invalid model exponents or radix"
                        )
                    if model["digits"] > bits:
                        raise ValueError(f"real.{kind}: precision exceeds storage")
                    if "one_bits" in model:
                        _hex(model["one_bits"], bits, f"real.{kind}.one_bits")
                elif family == "logical":
                    for key in ("true_hex", "false_hex"):
                        _hex(model[key], bits, f"logical.{kind}.{key}")
                    if model["true_hex"].lower() == model["false_hex"].lower():
                        raise ValueError(
                            f"logical.{kind}: true and false encodings coincide"
                        )
                else:
                    _integer(model["A_code"], f"character.{kind}.A_code", minimum=0)
                    if model["A_code"] >= 1 << bits:
                        raise ValueError(
                            f"character.{kind}: character code exceeds unit"
                        )
        if (
            type(catalogue["double_precision"]) is not int
            or catalogue["double_precision"] not in catalogue["real_kinds"]
        ):
            raise ValueError("double_precision: must be an available real kind")
        for key in (
            "file_storage_size",
            "numeric_storage_size",
            "character_storage_size",
        ):
            _integer(catalogue[key], f"catalogue.{key}")
        policy = _mapping(data["adapter_policy"], "adapter_policy")
        if not isinstance(policy["lossless_codec"], str):
            raise ValueError("adapter_policy.lossless_codec: expected a codec name")
        codes = policy["allowed_codepoints"]
        if not isinstance(codes, (list, tuple)) or len(codes) != 2:
            raise ValueError(
                "adapter_policy.allowed_codepoints: expected inclusive bounds"
            )
        for code in codes:
            _integer(code, "adapter_policy.allowed_codepoints", minimum=0)
        if codes[0] > codes[1]:
            raise ValueError("adapter_policy.allowed_codepoints: reversed bounds")
        modes = _mapping(measured["connection_modes"], "measured.connection_modes")
        for key, allowed in (
            ("decimal", ("POINT", "COMMA")),
            ("blank", ("NULL", "ZERO")),
            ("pad", ("YES", "NO")),
            (
                "round",
                ("UP", "DOWN", "ZERO", "NEAREST", "COMPATIBLE", "PROCESSOR_DEFINED"),
            ),
        ):
            if modes[key] not in allowed:
                raise ValueError(f"connection_modes.{key}: invalid mode")
        if not isinstance(modes["encoding"], str):
            raise ValueError("connection_modes.encoding: expected a string")
        characters = _mapping(measured["characters"], "measured.characters")
        if (
            type(characters["default_kind"]) is not int
            or characters["default_kind"] != catalogue["default_character"]
        ):
            raise ValueError("characters.default_kind disagrees with catalogue")
        if (
            characters["unit_bits"]
            != models["character"][str(catalogue["default_character"])]["unit_bits"]
        ):
            raise ValueError("characters.unit_bits disagrees with default model")
        for key in (
            "all_internal_codes_preserved",
            "all_external_data_codes_preserved",
        ):
            if type(characters[key]) is not bool:
                raise ValueError(f"characters.{key}: expected a boolean")
        _mapping(measured["external_records"], "measured.external_records")
        binary = _mapping(measured["binary_sequential"], "measured.binary_sequential")
        if binary["byte_order"] not in ("little", "big"):
            raise ValueError("binary_sequential.byte_order: expected little or big")
        if type(binary["record_marker_bytes"]) is not int or binary[
            "record_marker_bytes"
        ] not in (4, 8):
            raise ValueError("binary_sequential.record_marker_bytes: expected 4 or 8")
        for key in ("default_hex", "chained_hex"):
            value = binary[key]
            if (
                not isinstance(value, str)
                or not value
                or len(value) % 2
                or not re.fullmatch("[0-9a-fA-F]+", value)
            ):
                raise ValueError(f"binary_sequential.{key}: expected hex bytes")
        _strings(
            binary["chained_fixture_flags"], "binary_sequential.chained_fixture_flags"
        )
    except KeyError as error:
        raise ValueError(f"profile is missing {error.args[0]!r}") from error


def _hex(value: Any, bits: int, path: str) -> None:
    if (
        not isinstance(value, str)
        or len(value) != bits // 4
        or not re.fullmatch("[0-9a-fA-F]+", value)
    ):
        raise ValueError(f"{path}: expected {bits // 4} hex digits")


def real_layout(model: Mapping[str, Any]) -> str | None:
    """Recognize exact carriers from measured models, never kind numbers."""
    signature = tuple(
        model[key]
        for key in ("storage_bits", "radix", "digits", "min_exponent", "max_exponent")
    )
    if (
        signature == (32, 2, 24, -125, 128)
        and model.get("one_bits", "").upper() == "3F800000"
    ):
        return "binary32"
    if (
        signature == (64, 2, 53, -1021, 1024)
        and model.get("one_bits", "").upper() == "3FF0000000000000"
    ):
        return "binary64"
    return None


@dataclass(frozen=True, init=False)
class ProcessorProfile:
    """Measured Fortran processor models and the library's supported policies.

    A valid profile describes declarations; it grants conversion capabilities only
    when its evidence matches a reviewed policy. Loading a document does not run a
    compiler or inspect the machine that produced its provenance paths. The default
    profile is the same on every host; it is not selected from the host operating
    system.

    Parameters
    ----------
    data : Mapping[str, Any]
        Profile document, including its schema, measured models and provenance.
        The constructor validates and takes an immutable snapshot of this data.

    Raises
    ------
    ValueError
        The document fails profile validation or cannot be represented as supported
        profile data.

    Attributes
    ----------
    data : Mapping[str, Any]
        Validated, recursively immutable profile document.
    """

    data: Mapping[str, Any]

    def __init__(self, data: Mapping[str, Any]) -> None:
        """Validate and snapshot a processor profile document.

        Parameters
        ----------
        data : Mapping[str, Any]
            Profile document, including its schema, measured models and provenance.
            The constructor validates and takes an immutable snapshot of this data.

        Raises
        ------
        ValueError
            The document fails profile validation or cannot be represented as supported
            profile data.
        """
        try:
            copied = _thaw(_freeze(_mapping(data, "profile")))
        except RecursionError as error:
            raise ValueError("profile data is cyclic or too deeply nested") from error
        _validate(copied)
        object.__setattr__(self, "data", _freeze(copied))

    def __repr__(self) -> str:
        """Return a concise representation containing the profile identifier."""
        return f"ProcessorProfile(id={self.id!r})"

    @classmethod
    def load(cls, profile_id: str = DEFAULT_PROFILE) -> "ProcessorProfile":
        """Load a named profile bundled with the installed package.

        Parameters
        ----------
        profile_id : str, optional
            Packaged profile identifier; defaults to DEFAULT_PROFILE. Identifiers may
            contain letters, digits, underscores, dots and hyphens.

        Returns
        -------
        ProcessorProfile
            Validated immutable profile.

        Raises
        ------
        ValueError
            The identifier or profile document is invalid.
        UnsupportedFeatureError
            No packaged profile has this identifier.
        """
        if not isinstance(profile_id, str) or not re.fullmatch(
            r"[A-Za-z0-9_.-]+", profile_id
        ):
            raise ValueError("invalid packaged profile identifier")
        resource = files("fortranread.data.profiles").joinpath(profile_id + ".json")
        try:
            return cls(json.loads(resource.read_text(encoding="utf-8")))
        except FileNotFoundError as error:
            raise UnsupportedFeatureError(
                f"unknown packaged profile {profile_id!r}"
            ) from error

    @classmethod
    def from_file(cls, path: str | Path) -> "ProcessorProfile":
        """Load and validate a UTF-8 JSON profile from a file.

        Parameters
        ----------
        path : str or pathlib.Path
            Profile document to open.

        Returns
        -------
        ProcessorProfile
            Validated immutable profile; loading alone does not grant I/O support.

        Raises
        ------
        OSError
            The file cannot be read.
        ValueError
            JSON decoding or profile validation fails.
        """
        return cls(json.loads(Path(path).read_text(encoding="utf-8")))

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ProcessorProfile":
        """Validate and snapshot an in-memory profile document.

        Parameters
        ----------
        data : Mapping[str, Any]
            Profile document, including its schema, measured models and provenance.
            The constructor validates and takes an immutable snapshot of this data.

        Raises
        ------
        ValueError
            The document fails profile validation or cannot be represented as supported
            profile data.

        Returns
        -------
        ProcessorProfile
            Profile independent of subsequent changes to data.
        """
        return cls(data)

    def to_dict(self) -> dict[str, Any]:
        """Return a detached, mutable dictionary suitable for JSON serialization."""
        return cast(dict[str, Any], _thaw(self.data))

    @property
    def id(self) -> str:
        """The identifier declared by the profile document."""
        return cast(str, self.data["id"])

    @property
    def catalogue(self) -> Mapping[str, Any]:
        """Immutable measured kind catalogue, including a reviewed complex supplement.

        Presence in this catalogue alone does not imply conversion support.
        """
        base = self.data["measured"]["catalogue"]
        if self.policy_id is None:
            return cast(Mapping[str, Any], base)
        return MappingProxyType(
            {**base, **_complex_supplement(self.policy_id)["catalogue"]}
        )

    def available_kinds(self, family: str) -> tuple[int, ...]:
        """List measured kind numbers for one intrinsic family.

        Parameters
        ----------
        family : str
            One of "integer", "real", "logical", "character" or "complex".

        Returns
        -------
        tuple[int, ...]
            Measured kinds, which may include models without an exact Python carrier.

        Raises
        ------
        ValueError
            family is not a supported family name.
        """
        self._family(family)
        return cast(tuple[int, ...], self.catalogue.get(f"{family}_kinds", ()))

    def declaration_kinds(self, family: str) -> tuple[int, ...]:
        """List measured kinds with exact carriers supported by the library.

        Parameters
        ----------
        family : str
            One of "integer", "real", "logical", "character" or "complex".

        Returns
        -------
        tuple[int, ...]
            Kinds usable in declarations; this does not promise a reviewed I/O policy.

        Raises
        ------
        ValueError
            family is not a supported family name.
        """
        kinds = self.available_kinds(family)
        if family == "complex":
            real_kinds = self.declaration_kinds("real")
            return tuple(
                kind
                for kind in kinds
                if self.model(family, kind)["component_kind"] in real_kinds
                and self.model(family, kind)["component_order"] == ("real", "imag")
                and self.model(family, kind)["component_storage_bits"]
                == self.model("real", self.model(family, kind)["component_kind"])[
                    "storage_bits"
                ]
            )
        if family == "real":
            if (
                sys.float_info.radix,
                sys.float_info.mant_dig,
                sys.float_info.max_exp,
            ) != (2, 53, 1024):
                return ()
            return tuple(
                kind
                for kind in kinds
                if real_layout(self.model(family, kind)) is not None
            )
        if family == "character":
            policy = self.data["adapter_policy"]
            if policy["lossless_codec"] != "latin-1" or policy[
                "allowed_codepoints"
            ] != (0, 255):
                return ()
            return tuple(
                kind
                for kind in kinds
                if self.model(family, kind)["unit_bits"] == 8
                and self.model(family, kind)["A_code"] == 65
            )
        return kinds

    def conversion_kinds(self, family: str) -> tuple[int, ...]:
        """List kinds supported by the reviewed text conversion policy.

        Parameters
        ----------
        family : str
            One of "integer", "real", "logical", "character" or "complex".

        Returns
        -------
        tuple[int, ...]
            Supported kinds, or an empty tuple when no reviewed policy is bound.

        Raises
        ------
        ValueError
            family is not a supported family name.
        """
        kinds = self.declaration_kinds(family)
        return kinds if self.policy_id is not None else ()

    @property
    def policy_id(self) -> str | None:
        """Reviewed conversion-policy identifier, or None for a data-only profile."""
        key = _policy_key(self.data)
        for resource, policy in _REVIEWED_PROFILES.items():
            if key == _reference_policy_key(resource):
                return policy
        return None

    @property
    def conversion_policy(self) -> Mapping[str, Any]:
        """Immutable reviewed conversion policy bound to this profile.

        Raises
        ------
        UnsupportedFeatureError
            The profile has no reviewed policy binding.
        """
        if self.policy_id is None:
            raise UnsupportedFeatureError(
                "this processor build has no verified conversion policy"
            )
        return cast(Mapping[str, Any], _CONVERSION_POLICIES[self.policy_id])

    @property
    def supported_operations(self) -> frozenset[str]:
        """Supported operation names as a frozenset of strings.

        Reviewed profiles support "list-directed", "explicit-formatted" and
        "sequential-unformatted". A data-only profile returns an empty set.
        """
        return (
            frozenset({"list-directed", "explicit-formatted", "sequential-unformatted"})
            if self.policy_id is not None
            else frozenset()
        )

    def binary_kinds(self, family: str) -> tuple[int, ...]:
        """List kinds supported by the reviewed binary conversion policy.

        Parameters
        ----------
        family : str
            One of "integer", "real", "logical", "character" or "complex".

        Returns
        -------
        tuple[int, ...]
            Supported kinds, or an empty tuple when no reviewed policy is bound.

        Raises
        ------
        ValueError
            family is not a supported family name.
        """
        self._family(family)
        return (
            self.declaration_kinds(family)
            if "sequential-unformatted" in self.supported_operations
            else ()
        )

    @property
    def binary_policy(self) -> Mapping[str, Any]:
        """Binary byte order, record framing and primitive representation policy.

        Returns
        -------
        Mapping[str, Any]
            Immutable policy data.

        Raises
        ------
        UnsupportedFeatureError
            The profile has no reviewed policy for this operation.
        """
        if "sequential-unformatted" not in self.supported_operations:
            raise UnsupportedFeatureError(
                "this processor build has no verified binary policy"
            )
        measured = self.data["measured"]["binary_sequential"]
        return MappingProxyType(
            {
                "byte_order": measured["byte_order"],
                "record_marker_bytes": measured["record_marker_bytes"],
                "forward_trailing_markers": "skip",
                "seekable_unused_payload": "seek",
                "forward_only_truncated_skip": "ERROR",
                "logical_representation": "canonical",
                "nan_carrier": "RealNaN",
            }
        )

    @property
    def list_directed_policy(self) -> Mapping[str, Any]:
        """Reviewed list-directed token and statement behavior.

        Returns
        -------
        Mapping[str, Any]
            Immutable policy data.

        Raises
        ------
        UnsupportedFeatureError
            The profile has no reviewed policy for this operation.
        """
        if "list-directed" not in self.supported_operations:
            raise UnsupportedFeatureError(
                "this processor build has no verified list-directed policy"
            )
        return MappingProxyType(
            {
                "max_repeat": 200000000,
                "repeat_requires_same_type_and_kind": True,
                "internal_ff_terminates_character": True,
                "final_unterminated_slash_requires_lookahead": True,
                "complex_pair": "PARENTHESIZED_REAL_PAIR",
                "internal_ff_complex": "EOF_INSIDE_PAIR_BOUNDARY_AFTER_PAIR",
                "lone_cr_completion": "DISCARD_TO_LF",
            }
        )

    @property
    def formatted_policy(self) -> Mapping[str, Any]:
        """Reviewed explicit-format input and record-control behavior.

        Returns
        -------
        Mapping[str, Any]
            Immutable policy data.

        Raises
        ------
        UnsupportedFeatureError
            The profile has no reviewed policy for this operation.
        """
        if "explicit-formatted" not in self.supported_operations:
            raise UnsupportedFeatureError(
                "this processor build has no verified explicit-format policy"
            )
        return MappingProxyType(
            {
                "external_point_comma_terminates_numeric_field": True,
                "integer_virtual_blanks": True,
                "real_and_character_use_available_field": True,
                "internal_nonempty_record_ignores_pad_no": True,
                "internal_zero_length_pad_no_is_eof": True,
                "scalar_internal_slash_checks_on_transfer": True,
                "array_internal_slash_checks_immediately": True,
                "zero_extent_internal_pad_yes_virtual_fields": True,
                "advancing_pad_no_eor_condition": "ERROR",
                "pad_no_x_reaches_unterminated_end_is_eof": True,
                "bare_x_count": 1,
                "a_real_storage_kinds": (4, 8),
                "data_edits": ("A", "I", "L", "F", "E", "D", "EN", "ES", "G"),
                "positions": ("X", "T", "TL", "TR"),
                "scale_factor": True,
                "colon": True,
                "logical_leading_spaces": "ASCII_SPACE_ONLY",
                "empty_logical_field": "ERROR",
                "padded_backtab": "BUFFERED_RECORD_REPLAY",
                "complex_component_edits": ("F", "E", "D", "ES", "EN", "G"),
                "lone_cr_completion_without_eor": "DISCARD_TO_LF",
            }
        )

    def model(self, family: str, kind: int) -> Mapping[str, Any]:
        """Return the measured model for one intrinsic kind.

        Parameters
        ----------
        family : str
            One of "integer", "real", "logical", "character" or "complex".
        kind : int
            Measured kind number, excluding bool. Kind numbers are processor-specific;
            they are not assumed to be byte counts.

        Returns
        -------
        Mapping[str, Any]
            Immutable model, including a reviewed supplement for complex kinds.

        Raises
        ------
        ValueError
            family is not a supported family name.
        UnsupportedFeatureError
            kind is not available for this family in the profile.
        """
        if type(kind) is not int or kind not in self.available_kinds(family):
            raise UnsupportedFeatureError(
                f"{self.id}: unavailable {family} kind {kind!r}"
            )
        if family == "complex":
            return cast(
                Mapping[str, Any],
                _complex_supplement(self.policy_id)["models"][str(kind)],
            )
        return cast(
            Mapping[str, Any], self.data["measured"]["models"][family][str(kind)]
        )

    @staticmethod
    def _family(family: str) -> None:
        if family not in (*FAMILIES, "complex"):
            raise ValueError(f"unknown type family {family!r}")


def _policy_key(data: Mapping[str, Any]) -> tuple[Any, ...]:
    compiler = data["compiler"]
    runtime = compiler["runtime"]
    adapter = data["adapter_policy"]
    return (
        compiler["version"],
        compiler["target"],
        compiler["sha256"],
        runtime["sha256"] if runtime is not None else None,
        compiler["environment"],
        data["provenance"]["flags"],
        data["measured"],
        adapter["lossless_codec"],
        adapter["allowed_codepoints"],
        data["provenance"].get("runtime_dependencies"),
        data["provenance"].get("capture_manifest_sha256"),
    )


@lru_cache(maxsize=None)
def _reference_policy_key(resource: str = DEFAULT_PROFILE) -> tuple[Any, ...]:
    return _policy_key(ProcessorProfile.load(resource).data)


@lru_cache(maxsize=None)
def _complex_supplement(policy_id: str = "gnu-15.1.0-mingw32-v1") -> Mapping[str, Any]:
    data = json.loads(
        files("fortranread.data.supplements")
        .joinpath(policy_id + "-complex.json")
        .read_text(encoding="utf-8")
    )
    if (
        data["schema_version"] != 1
        or data["policy_id"] != policy_id
        or policy_id not in _REVIEWED_PROFILES.values()
    ):
        raise ValueError("complex supplement has no approved policy binding")
    catalogue = data["catalogue"]
    kinds = catalogue["complex_kinds"]
    if catalogue["default_complex"] not in kinds or set(data["models"]) != {
        str(k) for k in kinds
    }:
        raise ValueError("complex supplement models disagree with the kind catalogue")
    for kind in kinds:
        _integer(kind, "complex kind")
        model = data["models"][str(kind)]
        _integer(model["component_kind"], "complex component kind")
        bits = _integer(model["component_storage_bits"], "complex component storage")
        if model["storage_bits"] != 2 * bits or model["component_order"] not in (
            None,
            ["real", "imag"],
        ):
            raise ValueError("invalid measured complex component layout")
    return cast(Mapping[str, Any], _freeze(data))
