"""Is the code behind a retired name still the code that was frozen?

Frozen tests that pass against a successor prove the behaviour they assert.
They prove nothing about behaviour that no test asserts. If the code they run
is the code that was frozen, that gap does not matter. If the code changed,
in the renamed symbol or in anything it depends on, it does.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from verifier.gate.provenance import LoggedRename
from verifier.snapshot import Body, Topology


def code_changes(
    before: Topology, after: Topology, renames: Sequence[LoggedRename]
) -> dict[str, tuple[str, ...]]:
    """For each retired name whose code changed, how it differs from the freeze.

    Names are compared through the logged renames, so a caller that only
    switched to a new name does not count as changed.
    """
    current = {rename.old: rename.new for rename in renames}
    changes = {}
    for rename in renames:
        notes = []
        for name in _reachable(rename.old, before):
            now = after.bodies.get(current.get(name, name))
            if now is None:
                notes.append(f"{rename.new} depends on {name}, which no longer exists")
            elif not _same_code(before.bodies[name], now, current):
                notes.append(_changed(rename, name))
        if notes:
            changes[rename.old] = tuple(notes)
    return changes


def _reachable(start: str, topology: Topology) -> list[str]:
    """``start`` and every project definition its code uses, directly or not."""
    reached: list[str] = []
    pending = [start]
    while pending:
        name = pending.pop(0)
        if name not in reached and name in topology.bodies:
            reached.append(name)
            pending += sorted(set(topology.bodies[name].uses))
    return reached


def _same_code(frozen: Body, now: Body, current: Mapping[str, str]) -> bool:
    """Same code, and the same definitions used once renames are followed."""
    uses_now = tuple(current.get(name, name) for name in frozen.uses)
    return frozen.fingerprint == now.fingerprint and uses_now == now.uses


def _changed(rename: LoggedRename, name: str) -> str:
    if name == rename.old:
        return f"the code of {rename.new} is not the code {name} had at the freeze"
    return f"{rename.new} depends on {name}, which changed since the freeze"
