"""The first parts of a trace: what the gate knew, and what it saw."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence

from verifier.gate import Attribution, ChangeKind, Evidence, ObligationStatus
from verifier.gate.obligations import SHOWN, UNCHANGED, UNVERIFIED, VIOLATED
from verifier.hashing import short
from verifier.log import OBSERVATION, LogEntry
from verifier.suite import ERROR, FAIL, PASS, UNLOADABLE, Outcome
from verifier.trace.markdown import code_list, table

_STATES = {
    SHOWN: "shown by a passing test",
    VIOLATED: "**violated**",
    UNCHANGED: "no passing test, code unchanged",
    UNVERIFIED: "**unverified**",
}


def known(evidence: Evidence) -> str:
    """The three records the decision rests on, each pinned by its hash."""
    frozen = evidence.snapshot
    files = [file for file in frozen.suite if file.tests]
    rows = [
        (
            "Snapshot",
            f"`{short(frozen.id)}`: {len(files)} frozen test files, {frozen.test_count()} tests, "
            f"pinned to {code_list(frozen.boundaries())}",
        ),
        ("Instruction log", _log_position(evidence)),
        ("Obligations", _declared(evidence)),
    ]
    return table(("Record", "State when the gate decided"), rows)


def obligations(evidence: Evidence) -> str:
    if not evidence.obligations:
        return ""
    rows = [
        (
            status.obligation.id,
            f"`{status.obligation.interface}`",
            status.obligation.statement,
            _evidence(status),
            _STATES[status.state],
        )
        for status in evidence.obligations
    ]
    listing = table(("Obligation", "About", "Statement", "Evidence", "State"), rows)
    return f"**Obligations declared for what was retired**\n\n{listing}"


def log(evidence: Evidence) -> str:
    if evidence.log_problem:
        return f"**Instruction log**: not trusted. {evidence.log_problem}."
    lines = ["**Instruction log since the freeze**", ""]
    for entry in evidence.entries:
        lines += _entry(entry)
    if not evidence.entries:
        lines.append("- no entries")
    return "\n".join(lines)


def delta(evidence: Evidence) -> str:
    if not evidence.delta:
        return "**Interface delta**: none. The project has the shape it had at the freeze."
    rows = [
        (attribution.change.kind.value, _where(attribution, evidence), _cover(attribution))
        for attribution in evidence.provenance.attributions
    ]
    listing = table(("Change", "Where", "Covered by"), rows)
    return f"**Interface delta** (snapshot to repaired project)\n\n{listing}"


def suite(evidence: Evidence) -> str:
    if evidence.as_frozen is None:
        return "**Frozen suite**: not run, because it is no longer the frozen suite."
    rows = []
    for file in evidence.snapshot.suite:
        if not file.tests:
            continue
        as_frozen = _tally(evidence.as_frozen.for_file(file.path))
        rebound = _tally(evidence.rebound.for_file(file.path)) if evidence.rebound else "not run"
        rows.append((f"`{file.path}`", code_list(file.pins), as_frozen, rebound))
    headers = ("Frozen file", "Pinned to", "Exactly as frozen", "Re-bound through the log")
    lines = ["**Frozen suite** (the files are never modified)", "", table(headers, rows)]
    if evidence.rebound is not None:
        lines.append("")
        lines += [
            f"- Re-binding: `{rename.old}` resolves to `{rename.new}` (entry #{rename.entry_seq})."
            for rename in evidence.provenance.exercised
        ]
    return "\n".join(lines)


def _log_position(evidence: Evidence) -> str:
    if evidence.log_head is None:
        return "not trusted"
    head, anchor = evidence.log_head, evidence.snapshot.log_anchor
    if head.seq == 0:
        return "empty"
    return (
        f"entry #{head.seq} is the latest (`{short(head.entry_hash)}`), "
        f"{len(evidence.entries)} since the freeze at entry #{anchor.seq}"
    )


def _declared(evidence: Evidence) -> str:
    declared = evidence.snapshot.obligations
    if not declared:
        return "none declared"
    evidenced = sum(1 for obligation in declared if obligation.evidence)
    return (
        f"{len(declared)} declared (`{short(evidence.snapshot.obligations_id)}`), "
        f"{evidenced} with a frozen test as evidence"
    )


def _evidence(status: ObligationStatus) -> str:
    count = len(status.obligation.evidence)
    return "none" if not count else f"{count} frozen test{'s' if count > 1 else ''}"


def _entry(entry: LogEntry) -> list[str]:
    if entry.kind == OBSERVATION:
        return [f"- entry #{entry.seq}, noted by the gate: {entry.instruction}"]
    return [
        f'- entry #{entry.seq}, issued by `{entry.issued_by}`: "{entry.instruction}"',
        f"  - scope: {entry.scope.describe()}",
    ]


def _where(attribution: Attribution, evidence: Evidence) -> str:
    change = attribution.change
    if change.kind in (ChangeKind.IMPORT_REMOVED, ChangeKind.IMPORT_ADDED):
        return f"`{change.subject}` imports `{change.detail}`"
    where = f"`{change.subject}`"
    if change.kind is ChangeKind.SIGNATURE_CHANGED:
        where += f": `{change.detail}`"
    if change.kind is not ChangeKind.SYMBOL_ADDED and evidence.snapshot.is_boundary(change.subject):
        where += " (boundary)"
    return where


def _cover(attribution: Attribution) -> str:
    rename = attribution.rename
    if rename is None:
        return "**no entry**"
    return f"entry #{rename.entry_seq}, {rename.basis}"


def _tally(outcomes: Sequence[Outcome]) -> str:
    """For example ``4 pass, 1 fail`` or ``5 cannot load (ImportError)``."""
    counts = Counter(outcome.status for outcome in outcomes)
    parts = []
    if counts[PASS]:
        parts.append(f"{counts[PASS]} pass")
    if counts[FAIL]:
        parts.append(f"{counts[FAIL]} fail")
    if counts[ERROR]:
        parts.append(f"{counts[ERROR]} did not finish")
    if counts[UNLOADABLE]:
        reason = next(o.reason for o in outcomes if o.status == UNLOADABLE)
        parts.append(f"{counts[UNLOADABLE]} cannot load ({reason})")
    return ", ".join(parts)
