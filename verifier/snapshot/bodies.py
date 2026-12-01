"""The code behind every module-level name, and the definitions that code uses.

This is what lets the gate ask whether the code a retired name stood for is
still the code that was frozen, including the code it depends on.
"""

from __future__ import annotations

import ast
from collections.abc import Callable, Iterable, Iterator, Mapping
from functools import partial

from verifier.hashing import digest
from verifier.snapshot.imports import absolute_base
from verifier.snapshot.topology import Body

Modules = Mapping[str, tuple[ast.Module, bool]]
"""Module name to its syntax tree and whether it is a package ``__init__``."""

_REFERENCE = "<reference>"
_BLOCKS = (ast.If, ast.Try, ast.With, ast.ExceptHandler)


def extract_bodies(modules: Modules) -> dict[str, Body]:
    code = {module: definitions(tree) for module, (tree, _) in modules.items()}
    names = _Names(modules, code)
    bodies = {}
    for module, defined_here in code.items():
        for name, nodes in defined_here.items():
            uses: list[str] = []
            refers_to = partial(names.definition, module)
            outline = [_outline(node, refers_to, uses) for node in nodes]
            bodies[f"{module}.{name}"] = Body(digest(outline), tuple(uses))
    return bodies


def definitions(tree: ast.Module) -> dict[str, list[ast.AST]]:
    """Each module-level name with the syntax that makes up its code."""
    found: dict[str, list[ast.AST]] = {}
    for node in _module_level(tree.body):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            code = [node.args, *node.decorator_list, *_without_docstring(node.body)]
            found.setdefault(node.name, []).extend(code)
        elif isinstance(node, ast.ClassDef):
            code = [*node.decorator_list, *node.bases, *node.keywords]
            found.setdefault(node.name, []).extend(code + _without_docstring(node.body))
        elif isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None:
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for assigned in _assigned_names(targets):
                found.setdefault(assigned, []).append(node.value)
    return found


def _module_level(statements: Iterable[ast.AST]) -> Iterator[ast.AST]:
    """Statements that run at module level, also inside if, try and with blocks."""
    for node in statements:
        yield node
        if isinstance(node, _BLOCKS):
            for block in ("body", "handlers", "orelse", "finalbody"):
                yield from _module_level(getattr(node, block, []))


def _assigned_names(targets: Iterable[ast.expr]) -> Iterator[str]:
    """The names an assignment binds, including each one of ``a, b = ...``."""
    for target in targets:
        for node in ast.walk(target):
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
                yield node.id


def _without_docstring(body: list[ast.stmt]) -> list[ast.stmt]:
    first = body[0] if body else None
    if (
        isinstance(first, ast.Expr)
        and isinstance(first.value, ast.Constant)
        and isinstance(first.value.value, str)
    ):
        return body[1:]
    return body


class _Names:
    """Works out which project definition a dotted expression stands for."""

    def __init__(self, modules: Modules, code: Mapping[str, Mapping[str, list[ast.AST]]]) -> None:
        self.defined = {f"{module}.{name}" for module, names in code.items() for name in names}
        self.bound = {
            module: _bound_names(tree, module, is_package, code[module])
            for module, (tree, is_package) in modules.items()
        }
        for module, (tree, is_package) in modules.items():
            for source in _star_imports(tree, module, is_package):
                public = {n: t for n, t in self.bound.get(source, {}).items() if n[:1] != "_"}
                self.bound[module] = {**public, **self.bound[module]}

    def definition(self, module: str, node: ast.AST) -> str | None:
        """The definition ``node`` refers to, following re-exports to their source."""
        qualified = _qualified(node, self.bound[module])
        followed: set[str] = set()
        while qualified and qualified not in self.defined and qualified not in followed:
            followed.add(qualified)
            owner, _, name = qualified.rpartition(".")
            qualified = self.bound.get(owner, {}).get(name)
        return qualified if qualified in self.defined else None


def _bound_names(
    tree: ast.Module, module: str, is_package: bool, defined_here: Iterable[str]
) -> dict[str, str]:
    """What each name usable in the module stands for, as a qualified name."""
    bound = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                top_level = alias.name.split(".")[0]
                bound[alias.asname or top_level] = alias.name if alias.asname else top_level
        elif isinstance(node, ast.ImportFrom):
            base = absolute_base(node, module, is_package)
            for alias in node.names:
                if alias.name != "*":
                    bound[alias.asname or alias.name] = f"{base}.{alias.name}"
    for name in defined_here:
        bound[name] = f"{module}.{name}"
    return bound


def _star_imports(tree: ast.Module, module: str, is_package: bool) -> list[str]:
    """The modules this one imports everything from."""
    return [
        absolute_base(node, module, is_package)
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and any(alias.name == "*" for alias in node.names)
    ]


def _outline(node: object, refers_to: Callable[[ast.AST], str | None], uses: list[str]) -> object:
    """A JSON-friendly outline of a syntax tree, noting what it refers to.

    A reference to a project definition is replaced by a placeholder and
    appended to ``uses``. Positions and empty fields are left out, which keeps
    the outline the same across Python versions.
    """
    if isinstance(node, (ast.Name, ast.Attribute)) and isinstance(node.ctx, ast.Load):
        target = refers_to(node)
        if target is not None:
            uses.append(target)
            return _REFERENCE
    if isinstance(node, ast.AST):
        fields = [
            (name, _outline(value, refers_to, uses))
            for name, value in sorted(ast.iter_fields(node), key=lambda field: field[0])
        ]
        return [type(node).__name__, [field for field in fields if field[1] not in (None, [])]]
    if isinstance(node, list):
        return [_outline(item, refers_to, uses) for item in node]
    return None if node is None else repr(node)


def _qualified(node: ast.AST, bound: Mapping[str, str]) -> str | None:
    """The qualified name a dotted expression such as ``catalog.unit_price`` stands for."""
    attributes = []
    while isinstance(node, ast.Attribute):
        attributes.append(node.attr)
        node = node.value
    if not isinstance(node, ast.Name) or node.id not in bound:
        return None
    return ".".join([bound[node.id], *reversed(attributes)])
