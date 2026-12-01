"""The conditions of the retirement gate, one function each.

``integrity`` is a precondition. ``authorised``, ``contained`` and
``confined`` are the three agreed conditions. The last two are the further
evidence an authorised rename still needs: ``preserved`` asks whether the
frozen tests pass against the successor, and ``accounted`` asks whether every
obligation behind the retired name is accounted for. Tests are evidence of an
obligation, not its source, so passing tests are not enough once code changed.
"""

from __future__ import annotations

from verifier.gate.decision import Finding, Status
from verifier.gate.evidence import Evidence
from verifier.gate.obligations import UNVERIFIED
from verifier.suite import UNLOADABLE

QUESTIONS = {
    "integrity": "Are the frozen suite and the instruction log the ones that were recorded?",
    "authorised": "Does a log entry's scope cover every boundary change?",
    "contained": "Does the whole interface delta stay inside the declared scope?",
    "confined": "Does the frozen suite fail only on the changed boundary?",
    "preserved": "Re-bound through the log, does the frozen suite still pass?",
    "accounted": "Is every obligation behind the retired name accounted for?",
}


def run_checks(evidence: Evidence) -> tuple[Finding, ...]:
    checks = (integrity, authorised, contained, confined, preserved, accounted)
    return tuple(check(evidence) for check in checks)


def integrity(evidence: Evidence) -> Finding:
    problems = list(evidence.suite_drift)
    if evidence.log_problem:
        problems.insert(0, evidence.log_problem)
    if problems:
        return _finding("integrity", Status.FAIL, "The recorded evidence was altered.", problems)
    return _finding(
        "integrity",
        Status.PASS,
        "The frozen suite is byte-identical to the snapshot and the log extends its anchor.",
    )


def authorised(evidence: Evidence) -> Finding:
    if evidence.log_problem:
        return _finding("authorised", Status.SKIPPED, "An untrusted log cannot authorise anything.")
    boundary = evidence.boundary_changes()
    if not boundary:
        return _finding("authorised", Status.PASS, "No boundary changed.")
    covering = [evidence.provenance.covering(change) for change in boundary]
    orphans = [c.describe() for c, rename in zip(boundary, covering) if rename is None]
    if orphans:
        summary = "No log entry's scope covers a boundary change."
        return _finding("authorised", Status.FAIL, summary, orphans)
    if any(rename.ratified for rename in covering):
        summary = "Every boundary change is covered by a log entry, ratified after the fact."
        return _finding("authorised", Status.PASS, summary)
    summary = "Every boundary change traces back to a scoped log entry."
    return _finding("authorised", Status.PASS, summary)


def contained(evidence: Evidence) -> Finding:
    if evidence.log_problem:
        return _finding("contained", Status.SKIPPED, "An untrusted log declares no scope.")
    outside = [change.describe() for change in evidence.provenance.uncovered()]
    outside += evidence.provenance.violations
    if outside:
        summary = "The interface delta is not what the log allows."
        return _finding("contained", Status.FAIL, summary, outside)
    if not evidence.delta:
        return _finding("contained", Status.PASS, "The interface did not change.")
    summary = f"All {len(evidence.delta)} interface changes are inside the declared scope."
    return _finding("contained", Status.PASS, summary)


def confined(evidence: Evidence) -> Finding:
    if evidence.as_frozen is None:
        summary = "The suite was modified, so its results are not evidence."
        return _finding("confined", Status.SKIPPED, summary)
    failures = evidence.as_frozen.failures()
    if not failures:
        return _finding("confined", Status.PASS, "The frozen suite passes exactly as frozen.")
    changed = [change.subject for change in evidence.boundary_changes()]
    pinned = {
        file.path
        for file in evidence.snapshot.suite
        if any(file.is_pinned_to(symbol) for symbol in changed)
    }
    # A failure is on the boundary only if the test could not even be loaded
    # and its file imports a changed boundary. Anything else is behaviour.
    stray = [o for o in failures if o.status != UNLOADABLE or o.file not in pinned]
    if stray:
        summary = f"Frozen tests failing away from the changed boundary: {len(stray)}."
        return _finding("confined", Status.FAIL, summary, [f"{o.id}: {o.reason}" for o in stray])
    summary = (
        f"Every failing test ({len(failures)}) fails to load, "
        "in a file pinned to a changed boundary."
    )
    return _finding("confined", Status.PASS, summary)


def preserved(evidence: Evidence) -> Finding:
    if evidence.as_frozen is None:
        summary = "The suite was modified, so its results are not evidence."
        return _finding("preserved", Status.SKIPPED, summary)
    if evidence.rebound is None:
        summary = "There is no authorised rename to replay through."
        return _finding("preserved", Status.SKIPPED, summary)
    total = len(evidence.rebound.outcomes)
    if evidence.rebound.all_passed():
        summary = f"All {total} frozen tests pass against the successor."
        return _finding("preserved", Status.PASS, summary)
    failures = evidence.rebound.failures()
    details = [f"{o.id}: {o.reason}" for o in failures]
    details += [f"could not bind {error}" for error in evidence.rebound.binding_errors]
    asserted = len(evidence.rebound.assertion_failures())
    summary = (
        f"Frozen tests not passing against the successor: {len(failures)} of {total}, "
        f"{asserted} on a failed assertion."
    )
    return _finding("preserved", Status.FAIL, summary, details)


def accounted(evidence: Evidence) -> Finding:
    renames = evidence.provenance.exercised
    if not renames:
        summary = "There is no retired name whose obligations could be at risk."
        return _finding("accounted", Status.SKIPPED, summary)
    if not evidence.code_changes:
        summary = "The renamed code and everything it depends on are as they were frozen."
        return _finding("accounted", Status.PASS, summary)
    # The code changed, so each obligation needs a passing test to show for it.
    unverified = [s.obligation for s in evidence.obligations if s.state == UNVERIFIED]
    undeclared = [
        name for name in evidence.code_changes if not evidence.snapshot.obligations_for(name)
    ]
    if not unverified and not undeclared:
        summary = "The code changed, but every declared obligation has a frozen test as evidence."
        return _finding("accounted", Status.PASS, summary)
    details = [note for notes in evidence.code_changes.values() for note in notes]
    details += [f"{o.id} has no passing frozen test as evidence: {o.statement}" for o in unverified]
    details += [
        f"no obligations are declared for {name}, so nothing bounds what must survive"
        for name in undeclared
    ]
    summary = "The code changed, and not every obligation is shown to have survived."
    return _finding("accounted", Status.FAIL, summary, details)


def _finding(check: str, status: Status, summary: str, details=()) -> Finding:
    return Finding(check, QUESTIONS[check], status, summary, tuple(details))
