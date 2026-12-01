"""Declared obligations: what the project must do, stated apart from its tests.

A test is evidence that an obligation holds. It is not where the obligation
comes from. Obligations are declared once, recorded in the snapshot at the
freeze, and each names the frozen tests that evidence it. An obligation may
have no test at all, and the gate needs to know that.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from verifier.snapshot.suite import FrozenFile
from verifier.snapshot.topology import Topology


class ObligationError(ValueError):
    """Raised when a declared obligation does not fit the project being frozen."""


@dataclass(frozen=True)
class Obligation:
    id: str
    interface: str
    """The public symbol, by its name at the freeze, that the obligation is about."""
    statement: str
    evidence: tuple[str, ...] = ()
    """Frozen tests that evidence it, as ``path::Class.method``. May be empty."""

    def to_json(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "interface": self.interface,
            "statement": self.statement,
            "evidence": list(self.evidence),
        }

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> Obligation:
        return cls(data["id"], data["interface"], data["statement"], tuple(data["evidence"]))


def load_obligations(path: Path) -> tuple[Obligation, ...]:
    """Read an obligations file: a JSON list of obligations."""
    try:
        return tuple(Obligation.from_json(item) for item in json.loads(path.read_text("utf-8")))
    except (ValueError, KeyError, TypeError) as error:
        raise ObligationError(f"{path} is not an obligations file: {error}") from error


def check_obligations(
    obligations: Sequence[Obligation], topology: Topology, suite: Sequence[FrozenFile]
) -> None:
    """Refuse obligations that name an unknown interface or an unknown test."""
    tests = {f"{file.path}::{test}" for file in suite for test in file.tests}
    seen: set[str] = set()
    for obligation in obligations:
        if obligation.id in seen:
            raise ObligationError(f"obligation {obligation.id} is declared twice")
        seen.add(obligation.id)
        if obligation.interface not in topology.symbols:
            raise ObligationError(
                f"obligation {obligation.id} is about {obligation.interface}, "
                "which is not a public symbol of the project"
            )
        for test in obligation.evidence:
            if test not in tests:
                raise ObligationError(
                    f"obligation {obligation.id} cites {test}, which is not a frozen test"
                )
