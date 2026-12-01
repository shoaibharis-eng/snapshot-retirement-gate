"""Provenance: which log entry, if any, each interface change traces back to.

The agent's own account of a repair is never consulted. Provenance is worked
out from two things the agent does not control: the scopes in the instruction
log and the observed interface delta.

A covering entry is an *authorisation* when it was in the log before the gate
ever saw the change. It is a *ratification* when the gate had already recorded
the change as having no scope, and a sign-off was appended afterwards.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace

from verifier.gate.delta import IMPORT_KINDS, Change, ChangeKind
from verifier.log import OBSERVATION, LogEntry
from verifier.snapshot import Topology, module_of


@dataclass(frozen=True)
class LoggedRename:
    """A rename the log covers, from a name in the snapshot to a current name."""

    old: str
    new: str
    entry_seq: int
    ratified: bool = False
    """True if the gate had seen the change without a scope before the entry."""

    @property
    def basis(self) -> str:
        return "ratified" if self.ratified else "authorised"


@dataclass(frozen=True)
class Attribution:
    change: Change
    rename: LoggedRename | None
    """The logged rename that covers the change, or None if no scope does."""


@dataclass(frozen=True)
class Provenance:
    attributions: tuple[Attribution, ...]
    exercised: tuple[LoggedRename, ...]
    """Logged renames the repair actually carried out."""
    violations: tuple[str, ...]
    """Ways a carried-out rename is not what its scope describes."""

    def covering(self, change: Change) -> LoggedRename | None:
        return next((a.rename for a in self.attributions if a.change == change), None)

    def uncovered(self) -> tuple[Change, ...]:
        return tuple(a.change for a in self.attributions if a.rename is None)

    def bindings(self) -> dict[str, str]:
        """Retired name to successor, for replaying the frozen suite."""
        return {rename.old: rename.new for rename in self.exercised}


def trace_provenance(
    delta: Sequence[Change], entries: Sequence[LogEntry], before: Topology, after: Topology
) -> Provenance:
    exercised = tuple(
        replace(rename, ratified=_seen_without_scope(rename, entries))
        for rename in net_renames(entries)
        if rename.old in before.symbols and rename.old not in after.symbols
    )
    violations = []
    for rename in exercised:
        successor = after.symbols.get(rename.new)
        if successor is None:
            violations.append(
                f"entry #{rename.entry_seq} renames {rename.old} to {rename.new}, "
                f"but {rename.new} does not exist"
            )
        elif successor != before.symbols[rename.old]:
            violations.append(
                f"{rename.new} does not keep the signature of {rename.old}: "
                f"{before.symbols[rename.old].signature} became {successor.signature}"
            )
        violations += [
            f"{module} still imports {rename.old}, which entry #{rename.entry_seq} renamed away"
            for module, targets in after.imports.items()
            if rename.old in targets
        ]
    attributions = tuple(Attribution(change, _covering(change, exercised)) for change in delta)
    return Provenance(attributions, exercised, tuple(violations))


def net_renames(entries: Sequence[LogEntry]) -> list[LoggedRename]:
    """Fold the log's renames, in order, into net renames from snapshot names.

    ``a -> b`` followed by ``b -> c`` nets out to ``a -> c``, credited to the
    later entry. If two entries rename the same name, the later one wins.
    """
    net: dict[str, LoggedRename] = {}
    for entry in entries:
        for rename in entry.scope.renames:
            origin = next((o for o, r in net.items() if r.new == rename.old), rename.old)
            net[origin] = LoggedRename(origin, rename.new, entry.seq)
    return [rename for rename in net.values() if rename.old != rename.new]


def _seen_without_scope(rename: LoggedRename, entries: Sequence[LogEntry]) -> bool:
    """True if the gate's last observation before the entry lists this change."""
    earlier = [e for e in entries if e.kind == OBSERVATION and e.seq < rename.entry_seq]
    return bool(earlier) and bool({rename.old, rename.new} & set(earlier[-1].observed))


def _covering(change: Change, exercised: Sequence[LoggedRename]) -> LoggedRename | None:
    for rename in exercised:
        if change.kind is ChangeKind.SYMBOL_REMOVED and change.subject == rename.old:
            return rename
        if change.kind is ChangeKind.SYMBOL_ADDED and change.subject == rename.new:
            return rename
        if change.kind in IMPORT_KINDS and _is_rewiring(change, rename):
            return rename
    return None


def _is_rewiring(change: Change, rename: LoggedRename) -> bool:
    """True for the import changes a rename entails.

    That is: any import change inside the two modules the rename touches, and
    any module swapping its import of the old name for the new one.
    """
    old_module, new_module = module_of(rename.old), module_of(rename.new)
    if change.subject in (old_module, new_module):
        return True
    if change.kind is ChangeKind.IMPORT_REMOVED:
        return change.detail in (rename.old, old_module)
    return change.detail in (rename.new, new_module)
