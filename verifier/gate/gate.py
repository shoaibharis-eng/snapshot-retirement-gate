"""The retirement gate: turn evidence into a verdict.

Rules, in order:

1. If integrity or any of the three agreed conditions does not pass, the
   snapshot holds (``HOLD``).
2. If they pass but no logged rename was carried out, there is nothing to
   retire and the snapshot holds.
3. Otherwise the frozen tests are replayed against the successor.
   - A test fails its own assertion: a proven regression. The old name is
     retired, its tests still bind, and the implementation is what is wrong
     (``RETIRE_INTERFACE_ONLY``).
   - Every test passes, and every obligation behind the name is accounted
     for: the code is as frozen, or each declared obligation has a passing
     test as evidence. The retirement is clean (``RETIRE``).
   - Anything else: nothing shows a regression, and nothing shows that the
     behaviour survived. The snapshot holds (``UNPROVEN``).

The gate never creates or rewrites a test. It only decides which name a
frozen test is bound to.
"""

from __future__ import annotations

from pathlib import Path

from verifier.gate.checks import run_checks
from verifier.gate.decision import Decision, RetiredBoundary, Verdict
from verifier.gate.evidence import Evidence, SuiteRunner, collect
from verifier.gate.scope_request import build_scope_request
from verifier.log import OBSERVATION, InstructionLog
from verifier.snapshot import Snapshot
from verifier.suite import run_frozen_suite


def evaluate(
    project: Path,
    snapshot: Snapshot,
    log: InstructionLog,
    run_suite: SuiteRunner = run_frozen_suite,
) -> Decision:
    """Observe the project, note what has no scope, and decide."""
    evidence = collect(project, snapshot, log, run_suite)
    _note_unscoped_changes(log, evidence)
    return judge(evidence)


def judge(evidence: Evidence) -> Decision:
    findings = run_checks(evidence)
    *conditions, preserved, accounted = findings
    blockers = [finding for finding in conditions if not finding.passed]
    renames = evidence.provenance.exercised
    violated = evidence.rebound.assertion_failures() if evidence.rebound else ()
    unproven: tuple[str, ...] = ()

    if blockers:
        verdict, headline = Verdict.HOLD, f"Snapshot holds. {blockers[0].summary}"
    elif not renames:
        verdict, headline = Verdict.HOLD, "Snapshot holds. No boundary change is pending."
    elif violated:
        verdict = Verdict.RETIRE_INTERFACE_ONLY
        headline = (
            "Old interface retired, behavioural obligation preserved. "
            "A frozen test fails its assertion under the new name, so the "
            "implementation is wrong, not the suite."
        )
    elif preserved.passed and accounted.passed:
        verdict = Verdict.RETIRE
        headline = "Old interface retired. Every frozen test passes against its successor."
    else:
        verdict = Verdict.UNPROVEN
        headline = (
            "Snapshot holds. No frozen test shows a regression, "
            "but the behaviour was not shown to survive either."
        )
        unproven = tuple(
            reason
            for finding in (preserved, accounted)
            if not finding.passed
            for reason in finding.details or (finding.summary,)
        )

    retired = tuple(RetiredBoundary(r.old, r.new, r.entry_seq, r.ratified) for r in renames)
    return Decision(
        verdict=verdict,
        headline=headline,
        findings=findings,
        retired=retired if verdict.retires else (),
        carried=_carried_tests(evidence) if verdict.retires else (),
        violated=violated if verdict is Verdict.RETIRE_INTERFACE_ONLY else (),
        unproven=unproven,
        scope_request=build_scope_request(evidence) if verdict is Verdict.HOLD else None,
        evidence=evidence,
    )


def _note_unscoped_changes(log: InstructionLog, evidence: Evidence) -> None:
    """Keep the log's record of what the gate saw without a scope current.

    This is the gate's only memory, and it lives in the log. A scope that is
    appended after such a note is a ratification, not an authorisation.
    """
    if evidence.log_problem:
        return
    notes = [entry for entry in evidence.entries if entry.kind == OBSERVATION]
    unscoped = evidence.unscoped_symbols()
    if unscoped != (notes[-1].observed if notes else ()):
        log.observe(unscoped)


def _carried_tests(evidence: Evidence) -> tuple[str, ...]:
    """Frozen tests in files pinned to a retired name."""
    retired = [rename.old for rename in evidence.provenance.exercised]
    return tuple(
        f"{file.path}::{test}"
        for file in evidence.snapshot.suite
        if any(file.is_pinned_to(name) for name in retired)
        for test in file.tests
    )
