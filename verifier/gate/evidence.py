"""Evidence: everything the gate observes before it judges anything.

Collecting is kept apart from judging. ``collect`` does all the reading and
running; ``verifier.gate.judge`` is then a pure function of what was seen.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from verifier.gate.delta import IMPORT_KINDS, Change, ChangeKind, interface_delta
from verifier.gate.dependencies import code_changes
from verifier.gate.obligations import ObligationStatus, assess_obligations
from verifier.gate.provenance import Provenance, trace_provenance
from verifier.log import InstructionLog, LogEntry, LogHead, LogIntegrityError
from verifier.snapshot import Snapshot, Topology, extract_topology, suite_drift
from verifier.suite import SuiteRun, run_frozen_suite

SuiteRunner = Callable[..., SuiteRun]


@dataclass(frozen=True)
class Evidence:
    snapshot: Snapshot
    observed: Topology
    """The project's shape right now."""
    log_problem: str
    """Why the log cannot be trusted, or empty when it is intact."""
    entries: tuple[LogEntry, ...]
    """Entries appended since the freeze. Only these can retire anything."""
    log_head: LogHead | None
    """The last log entry the gate had seen when it decided. None if untrusted."""
    suite_drift: tuple[str, ...]
    delta: tuple[Change, ...]
    provenance: Provenance
    as_frozen: SuiteRun | None
    """The frozen suite run untouched. None if the suite was tampered with."""
    rebound: SuiteRun | None
    """The same suite with retired names bound to their logged successors."""
    code_changes: Mapping[str, tuple[str, ...]]
    """Per retired name, how the code behind it differs from the freeze."""
    obligations: tuple[ObligationStatus, ...]
    """Where each obligation declared for a retired interface stands."""

    def boundary_changes(self) -> tuple[Change, ...]:
        """Changes that take away or alter an interface the frozen suite uses."""
        breaking = (ChangeKind.SYMBOL_REMOVED, ChangeKind.SIGNATURE_CHANGED)
        return tuple(
            change
            for change in self.delta
            if change.kind in breaking and self.snapshot.is_boundary(change.subject)
        )

    def unscoped_symbols(self) -> tuple[str, ...]:
        """Symbols that changed without any scope covering the change."""
        uncovered = self.provenance.uncovered()
        return tuple(sorted({c.subject for c in uncovered if c.kind not in IMPORT_KINDS}))


def collect(
    project: Path,
    snapshot: Snapshot,
    log: InstructionLog,
    run_suite: SuiteRunner = run_frozen_suite,
) -> Evidence:
    try:
        entries, log_head, log_problem = log.entries_after(snapshot.log_anchor), log.head(), ""
    except LogIntegrityError as error:
        entries, log_head, log_problem = (), None, str(error)

    observed = extract_topology(project, snapshot.layout.packages)
    delta = interface_delta(snapshot.topology, observed)
    provenance = trace_provenance(delta, entries, snapshot.topology, observed)
    drift = suite_drift(project, snapshot.layout.tests_dir, snapshot.suite)

    as_frozen = rebound = None
    if not drift:
        as_frozen = run_suite(project, snapshot.suite)
        if provenance.exercised:
            rebound = run_suite(project, snapshot.suite, provenance.bindings())

    changes = code_changes(snapshot.topology, observed, provenance.exercised)
    return Evidence(
        snapshot=snapshot,
        observed=observed,
        log_problem=log_problem,
        entries=entries,
        log_head=log_head,
        suite_drift=drift,
        delta=delta,
        provenance=provenance,
        as_frozen=as_frozen,
        rebound=rebound,
        code_changes=changes,
        obligations=assess_obligations(snapshot, provenance.exercised, rebound, changes),
    )
