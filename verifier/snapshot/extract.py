"""Read a project's topology from its source, without importing or running it."""

from __future__ import annotations

import ast
from collections.abc import Iterator, Sequence
from pathlib import Path

from verifier.snapshot.bodies import extract_bodies
from verifier.snapshot.imports import internal_imports
from verifier.snapshot.topology import Symbol, Topology


def extract_topology(root: Path, packages: Sequence[str]) -> Topology:
    """Describe the interfaces, the internal imports and the code of ``packages``."""
    modules = {
        module_name(root, path): (_parse(path), path.name == "__init__.py")
        for package in packages
        for path in sorted((root / package).rglob("*.py"))
    }
    symbols: dict[str, Symbol] = {}
    imports: dict[str, tuple[str, ...]] = {}
    for module, (tree, is_package) in modules.items():
        imports[module] = internal_imports(tree, module, is_package, packages)
        for name, symbol in _public_symbols(tree):
            symbols[f"{module}.{name}"] = symbol
    return Topology(symbols, imports, extract_bodies(modules))


def module_name(root: Path, path: Path) -> str:
    parts = path.relative_to(root).with_suffix("").parts
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def _parse(path: Path) -> ast.Module:
    try:
        return ast.parse(path.read_text(encoding="utf-8"))
    except SyntaxError:
        # A module that cannot be parsed exposes nothing. Everything it used to
        # export then shows up as removed, which makes the gate hold.
        return ast.Module(body=[], type_ignores=[])


def _public_symbols(tree: ast.Module) -> Iterator[tuple[str, Symbol]]:
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if _is_public(node.name):
                yield node.name, Symbol("function", _signature(node))
        elif isinstance(node, ast.ClassDef):
            if _is_public(node.name):
                yield node.name, Symbol("class", _class_signature(node))
        elif isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None:
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if isinstance(target, ast.Name) and _is_public(target.id):
                    yield target.id, Symbol("constant", "")


def _is_public(name: str) -> bool:
    return not name.startswith("_")


def _class_signature(node: ast.ClassDef) -> str:
    """The signatures of a class's public methods and its constructor."""
    methods = [
        member
        for member in node.body
        if isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef))
        and (_is_public(member.name) or member.name == "__init__")
    ]
    return "; ".join(f"{method.name}{_signature(method)}" for method in methods)


def _signature(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    text = f"({ast.unparse(node.args)})"
    if node.returns is not None:
        text += f" -> {ast.unparse(node.returns)}"
    return text
