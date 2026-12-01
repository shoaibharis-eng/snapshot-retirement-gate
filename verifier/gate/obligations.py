"""Where each declared obligation behind a retired name stands.

An obligation is the source. A frozen test is evidence for it. So the gate
asks of every obligation: is there evidence that it survived the rename?
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from verifier.gate.provenance import LoggedRename
from verifier.snapshot import Obligation, Snapshot
from verifier.suite import FAIL, PASS, SuiteRun

SHOWN = "shown"
"""Every frozen test that evidences it passes against the successor."""
VIOLATED = "violated"
"""A frozen test that evidences it fails its assertion."""
UNCHANGED = "unchanged"
"""No passing test shows it, but the code behind it is the code that was frozen."""
UNVERIFIED = "unverified"
"""No passing test shows it, and the code behind it changed."""


@dataclass(frozen=True)
class ObligationStatus:
    obligation: Obligation
    state: str


def assess_obligations(
    snapshot: Snapshot,
    renames: Sequence[LoggedRename],
    rebound: SuiteRun | None,
    code_changes: Mapping[str, Sequence[str]],
) -> tuple[ObligationStatus, ...]:
    """The state of every obligation declared for a retired interface."""
    results = {outcome.id: outcome.status for outcome in rebound.outcomes} if rebound else {}
    statuses = []
    for rename in renames:
        without_evidence = UNVERIFIED if rename.old in code_changes else UNCHANGED
        for obligation in snapshot.obligations_for(rename.old):
            evidence = [results.get(test) for test in obligation.evidence]
            if FAIL in evidence:
                state = VIOLATED
            elif evidence and all(result == PASS for result in evidence):
                state = SHOWN
            else:
                state = without_evidence
            statuses.append(ObligationStatus(obligation, state))
    return tuple(statuses)
