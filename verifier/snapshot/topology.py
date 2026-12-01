"""The data model for a project's shape.

A topology is three maps. ``symbols`` holds the interface of every public
symbol under its qualified name. ``imports`` holds, for every module, the
project-internal names it imports; modules are its keys. ``bodies`` holds the
code behind every top-level name, public or private, and what that code uses.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Symbol:
    """The interface of one public symbol."""

    kind: str
    signature: str

    def to_json(self) -> dict[str, str]:
        return {"kind": self.kind, "signature": self.signature}

    @classmethod
    def from_json(cls, data: dict[str, str]) -> Symbol:
        return cls(data["kind"], data["signature"])


@dataclass(frozen=True)
class Body:
    """The code behind one top-level name.

    ``fingerprint`` hashes the code with two things left out: the name being
    defined, and the names of the project definitions it refers to. Those are
    listed in ``uses``, in order. A pure rename therefore changes neither the
    fingerprint of the renamed code nor that of its callers, only ``uses``.
    """

    fingerprint: str
    uses: tuple[str, ...]

    def to_json(self) -> dict[str, Any]:
        return {"fingerprint": self.fingerprint, "uses": list(self.uses)}

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> Body:
        return cls(data["fingerprint"], tuple(data["uses"]))


@dataclass(frozen=True)
class Topology:
    symbols: Mapping[str, Symbol]
    imports: Mapping[str, tuple[str, ...]]
    bodies: Mapping[str, Body]

    @property
    def modules(self) -> tuple[str, ...]:
        return tuple(sorted(self.imports))

    def to_json(self) -> dict[str, Any]:
        return {
            "symbols": {name: symbol.to_json() for name, symbol in self.symbols.items()},
            "imports": {module: list(targets) for module, targets in self.imports.items()},
            "bodies": {name: body.to_json() for name, body in self.bodies.items()},
        }

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> Topology:
        return cls(
            symbols={name: Symbol.from_json(item) for name, item in data["symbols"].items()},
            imports={module: tuple(targets) for module, targets in data["imports"].items()},
            bodies={name: Body.from_json(item) for name, item in data["bodies"].items()},
        )


def module_of(qualified_name: str) -> str:
    """``shop.pricing.quote_price`` lives in ``shop.pricing``."""
    return qualified_name.rpartition(".")[0]
