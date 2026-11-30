"""Require authored documentation at the supported public API boundary."""

import ast
import doctest
import inspect
from pathlib import Path

import fortranread as fr
from tests.unit.test_api_annotations import public_functions


def test_public_classes_have_authored_docstrings():
    """Dataclass-generated signatures must not substitute for class documentation."""
    missing = []
    for name in fr.__all__:
        value = getattr(fr, name)
        if inspect.isclass(value):
            module = inspect.getmodule(value)
            tree = ast.parse(inspect.getsource(module))
            node = next(
                node
                for node in tree.body
                if isinstance(node, ast.ClassDef) and node.name == value.__name__
            )
            if not ast.get_docstring(node):
                missing.append(name)
    assert not missing, f"Public classes without authored docstrings: {missing}"


def test_public_functions_and_members_have_own_docstrings():
    """Include factories, properties and explicit protocol methods, not generated methods."""
    missing = [
        name
        for name, function in public_functions()
        if not function.__doc__ or not function.__doc__.strip()
    ]
    assert not missing, f"Public functions or members without docstrings: {missing}"


def test_package_definitions_include_helpers_and_magic_methods():
    """Cover authored definitions beyond exports and selected protocol methods."""
    missing = []
    source = Path(fr.__file__).resolve().parent
    for path in sorted(source.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        scopes = [("", tree.body, False)]
        while scopes:
            prefix, nodes, in_class = scopes.pop()
            for node in nodes:
                if not isinstance(
                    node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
                ):
                    continue
                magic = (
                    in_class and node.name.startswith("__") and node.name.endswith("__")
                )
                if node.name.startswith("_") and not magic:
                    continue
                name = prefix + node.name
                if not ast.get_docstring(node):
                    missing.append(f"{path.relative_to(source)}:{node.lineno}: {name}")
                if isinstance(node, ast.ClassDef):
                    scopes.append((name + ".", node.body, True))
    assert not missing, "Definitions without authored docstrings:\n" + "\n".join(
        missing
    )


def test_public_module_docstring_examples():
    """Run examples in each module that supplies a public class or function."""
    modules = {
        inspect.getmodule(getattr(fr, name))
        for name in fr.__all__
        if inspect.isclass(getattr(fr, name)) or inspect.isfunction(getattr(fr, name))
    }
    failures = []
    for module in sorted(modules, key=lambda module: module.__name__):
        result = doctest.testmod(module, optionflags=doctest.ELLIPSIS)
        if result.failed:
            failures.append((Path(module.__file__).name, result.failed))
    assert not failures, f"Docstring examples failed: {failures}"
