"""Compare the public API with its reviewed, interpreter-independent baseline."""

from __future__ import annotations

import argparse
import dataclasses
import inspect
import json
import sys
import types
import typing
from enum import Enum
from pathlib import Path

import fortranread

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "tests/fixtures/api/public-api.json"
# These public interfaces are received from the library or used through factories.
# Enum/Protocol and inherited built-in exception constructors are also excluded.
NO_CONSTRUCTOR = frozenset(
    {
        "ReadContext",
        "DestinationType",
        "FormattedSource",
        "UnformattedSource",
        "BinaryStream",
        "TextStream",
    }
)
PUBLIC_DUNDERS = frozenset(
    {
        "__enter__",
        "__exit__",
        "__getitem__",
        "__iter__",
        "__len__",
        "__contains__",
    }
)


class _Recorder:
    def __init__(self, module):
        self.module = module
        self.exports = sorted(module.__all__)
        # Path is a public stdlib type even when Python 3.13 stores its class
        # in pathlib._local. Record the public identity, not that private path.
        self.names = {id(Path): "pathlib.Path"}
        self.aliases = {}
        for name in self.exports:
            value = getattr(module, name)
            if inspect.isclass(value) or inspect.isfunction(value):
                self.names.setdefault(id(value), f"{module.__name__}.{name}")
            elif typing.get_origin(value) is not None:
                self.aliases[name] = value

    def name(self, value):
        return self.names.get(id(value), f"{value.__module__}.{value.__qualname__}")

    def value(self, value):
        """Preserve types and exact values without repr(), addresses or paths."""
        if value is inspect.Parameter.empty or value is dataclasses.MISSING:
            return {"required": True}
        if isinstance(value, Enum):
            if type(value) is type(self.module.UNCHANGED):
                return {"marker": value.name, "value": self.value(value.value)}
            return {
                "enum": self.name(type(value)),
                "member": value.name,
                "value": self.value(value.value),
            }
        if value is None:
            return {"type": "none"}
        if type(value) in (bool, int, str):
            return {"type": type(value).__name__, "value": value}
        if type(value) is float:
            return {"type": "float", "hex": value.hex()}
        if type(value) is bytes:
            return {"type": "bytes", "hex": value.hex()}
        if type(value) in (tuple, list):
            return {
                "type": type(value).__name__,
                "items": [self.value(item) for item in value],
            }
        if dataclasses.is_dataclass(value) and not inspect.isclass(value):
            return {
                "type": self.name(type(value)),
                "fields": {
                    field.name: self.value(getattr(value, field.name))
                    for field in dataclasses.fields(value)
                    if not field.name.startswith("_")
                },
            }
        raise TypeError(f"API default needs an explicit stable encoding: {type(value)}")

    def annotation(self, value, namespace=None, *, expand=None):
        if value is inspect.Signature.empty:
            return {"unspecified": True}
        if isinstance(value, str) and namespace is None:
            return {"forward": value}
        while isinstance(value, str):
            value = eval(value, namespace)
        if isinstance(value, typing.ForwardRef):
            return {"forward": value.__forward_arg__}
        for name, alias in self.aliases.items():
            if name != expand and value == alias:
                return {"alias": name}
        if value is None:
            value = type(None)
        if value is Ellipsis:
            return {"ellipsis": True}
        if isinstance(value, list):
            return {"parameters": [self.annotation(item) for item in value]}
        origin = typing.get_origin(value)
        arguments = typing.get_args(value)
        if origin in (types.UnionType, typing.Union):
            return {
                "union": sorted(
                    (self.annotation(item) for item in arguments),
                    key=lambda item: json.dumps(item, sort_keys=True),
                )
            }
        if origin is typing.Literal:
            return {
                "literal": sorted(
                    (self.value(item) for item in arguments),
                    key=lambda item: json.dumps(item, sort_keys=True),
                )
            }
        if origin is not None:
            return {
                "origin": self.name(origin),
                "arguments": [self.annotation(item) for item in arguments],
            }
        return {"type": self.name(value)}

    def signature(self, target, *, bound=False):
        function = target.__init__ if inspect.isclass(target) else target
        namespace = {**vars(self.module), **getattr(function, "__globals__", {})}
        signature = inspect.signature(target)
        parameters = list(signature.parameters.values())
        if bound:
            parameters = parameters[1:]
        return {
            "parameters": [
                {
                    "name": parameter.name,
                    "kind": parameter.kind.name,
                    "annotation": self.annotation(parameter.annotation, namespace),
                    "default": self.value(parameter.default),
                }
                for parameter in parameters
            ],
            "returns": self.annotation(signature.return_annotation, namespace),
        }

    def members(self, cls):
        members = {}
        # Include inherited library methods, but not generated dataclass methods
        # or interpreter-provided Mapping/Protocol/Enum/exception machinery.
        for base in reversed(cls.__mro__):
            if base.__module__.startswith(self.module.__name__ + "."):
                members.update(vars(base))
        result = {}
        for name, member in sorted(members.items()):
            if name.startswith("_") and name not in PUBLIC_DUNDERS:
                continue
            if isinstance(member, property):
                result[name] = {
                    "kind": "property",
                    "get": self.signature(member.fget, bound=True),
                    "set": (
                        self.signature(member.fset, bound=True) if member.fset else None
                    ),
                    "delete": (
                        self.signature(member.fdel, bound=True) if member.fdel else None
                    ),
                }
            elif isinstance(member, (classmethod, staticmethod)):
                result[name] = {
                    "kind": type(member).__name__,
                    "signature": self.signature(getattr(cls, name)),
                }
            elif inspect.isfunction(member):
                result[name] = {
                    "kind": "method",
                    "signature": self.signature(member, bound=True),
                }
        return result

    def class_record(self, name, cls):
        if issubclass(cls, Enum):
            return {
                "kind": "enum",
                "string": issubclass(cls, str),
                "members": [
                    {
                        "name": key,
                        "canonical_name": member.name,
                        "value": self.value(member.value),
                    }
                    for key, member in cls.__members__.items()
                ],
            }
        record = {"kind": "class", "members": self.members(cls)}
        if name not in NO_CONSTRUCTOR and inspect.isfunction(cls.__init__):
            record["constructor"] = self.signature(cls)
        if dataclasses.is_dataclass(cls) and name != "ReadContext":
            namespace = {**vars(self.module), **vars(sys.modules[cls.__module__])}
            record["dataclass"] = {
                "frozen": cls.__dataclass_params__.frozen,
                "fields": [
                    {
                        "name": field.name,
                        "annotation": self.annotation(field.type, namespace),
                        "init": field.init,
                        "keyword_only": field.kw_only,
                        "default": (
                            self.value(field.default)
                            if field.default_factory is dataclasses.MISSING
                            else {"factory": self.name(field.default_factory)}
                        ),
                    }
                    for field in dataclasses.fields(cls)
                    if not field.name.startswith("_")
                ],
            }
        if issubclass(cls, BaseException):
            record["exception_bases"] = [self.name(base) for base in cls.__bases__]
            record["exception_mro"] = [self.name(base) for base in cls.__mro__[1:]]
        return record

    def snapshot(self):
        objects = {}
        for name in self.exports:
            value = getattr(self.module, name)
            if inspect.isclass(value):
                record = self.class_record(name, value)
            elif inspect.isfunction(value):
                record = {"kind": "function", "signature": self.signature(value)}
            elif name in self.aliases:
                record = {
                    "kind": "type_alias",
                    "definition": self.annotation(value, expand=name),
                }
            else:
                record = {"kind": "constant", "value": self.value(value)}
            objects[name] = record
        return {
            "schema_version": 1,
            "exports": self.exports,
            "objects": objects,
            "version_attribute": {
                "name": "__version__",
                "type": self.name(type(self.module.__version__)),
            },
        }


def capture_api(module=fortranread):
    """Capture caller-visible structure; do not freeze private storage or version numbers."""
    return _Recorder(module).snapshot()


def api_diff(expected, actual):
    """Name each changed contract, preserving JSON distinctions such as false versus zero."""
    changes = []

    def compare(path, before, after):
        if type(before) is type(after) and isinstance(before, dict):
            for key in sorted(before.keys() | after.keys()):
                child = f"{path}.{key}"
                if key not in before:
                    changes.append(f"{child}: added")
                elif key not in after:
                    changes.append(f"{child}: removed")
                else:
                    compare(child, before[key], after[key])
        elif type(before) is type(after) and isinstance(before, list):
            for index in range(max(len(before), len(after))):
                child = f"{path}[{index}]"
                if index >= len(before):
                    changes.append(
                        f"{child}: added {json.dumps(after[index], sort_keys=True)}"
                    )
                elif index >= len(after):
                    changes.append(
                        f"{child}: removed {json.dumps(before[index], sort_keys=True)}"
                    )
                else:
                    compare(child, before[index], after[index])
        elif type(before) is not type(after) or before != after:
            changes.append(
                f"{path}: expected {json.dumps(before, sort_keys=True)}, "
                f"got {json.dumps(after, sort_keys=True)}"
            )

    compare("api", expected, actual)
    return "".join(change + "\n" for change in changes)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, default=BASELINE)
    parser.add_argument(
        "--candidate",
        type=Path,
        help="write a candidate for review instead of checking; never replaces the baseline",
    )
    args = parser.parse_args(argv)
    if (
        args.candidate is not None
        and args.candidate.resolve() == args.baseline.resolve()
    ):
        parser.error("the candidate must be separate from the reviewed baseline")
    actual = capture_api()
    if args.candidate is not None:
        args.candidate.parent.mkdir(parents=True, exist_ok=True)
        args.candidate.write_text(
            json.dumps(actual, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        print(f"Wrote API candidate: {args.candidate}")
        return 0
    expected = json.loads(args.baseline.read_text(encoding="utf-8"))
    changes = api_diff(expected, actual)
    if changes:
        print(changes, file=sys.stderr)
        print(
            "Public API changed; review compatibility and migration notes before updating the baseline.",
            file=sys.stderr,
        )
        return 1
    print(
        f"Public API matches the reviewed baseline ({len(actual['exports'])} exports)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
