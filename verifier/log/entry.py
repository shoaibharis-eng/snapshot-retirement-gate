"""One record of the instruction log, sealed into a hash chain."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Any

from verifier.hashing import digest
from verifier.log.scope import Scope

GENESIS = "0" * 64
"""The ``prev_hash`` of the first entry, and the head of an empty log."""

INSTRUCTION = "instruction"
OBSERVATION = "observation"
GATE = "gate"
"""Who an observation is issued by."""


@dataclass(frozen=True)
class LogHead:
    """A position in the log: how many entries exist and the hash of the last."""

    seq: int
    entry_hash: str

    def to_json(self) -> dict[str, Any]:
        return {"seq": self.seq, "entry_hash": self.entry_hash}

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> LogHead:
        return cls(seq=data["seq"], entry_hash=data["entry_hash"])


@dataclass(frozen=True)
class LogEntry:
    """A repair instruction with its scope, or an observation by the gate.

    An observation is the gate writing down the interface changes it saw that
    no scope covered. It authorises nothing. Its place in the chain is what
    later tells a ratification, a sign-off after the fact, from an
    authorisation given in advance.
    """

    seq: int
    kind: str
    issued_by: str
    instruction: str
    scope: Scope
    observed: tuple[str, ...]
    prev_hash: str
    entry_hash: str

    @classmethod
    def seal(
        cls,
        seq: int,
        prev_hash: str,
        *,
        issued_by: str,
        instruction: str,
        scope: Scope | None = None,
        kind: str = INSTRUCTION,
        observed: Sequence[str] = (),
    ) -> LogEntry:
        """Build an entry whose hash commits to its content and its predecessor."""
        scope = scope or Scope()
        unsealed = cls(seq, kind, issued_by, instruction, scope, tuple(observed), prev_hash, "")
        return replace(unsealed, entry_hash=digest(unsealed._body()))

    def is_sealed(self) -> bool:
        return self.entry_hash == digest(self._body())

    def to_json(self) -> dict[str, Any]:
        return {**self._body(), "entry_hash": self.entry_hash}

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> LogEntry:
        if data["kind"] not in (INSTRUCTION, OBSERVATION):
            raise ValueError(f"unknown kind of entry: {data['kind']!r}")
        return cls(
            seq=data["seq"],
            kind=data["kind"],
            issued_by=data["issued_by"],
            instruction=data["instruction"],
            scope=Scope.from_json(data["scope"]),
            observed=tuple(data["observed"]),
            prev_hash=data["prev_hash"],
            entry_hash=data["entry_hash"],
        )

    def _body(self) -> dict[str, Any]:
        return {
            "seq": self.seq,
            "kind": self.kind,
            "issued_by": self.issued_by,
            "instruction": self.instruction,
            "scope": self.scope.to_json(),
            "observed": list(self.observed),
            "prev_hash": self.prev_hash,
        }
