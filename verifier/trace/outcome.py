"""The judgement part of a trace: conditions, consequences, open questions."""

from __future__ import annotations

from verifier.gate import Decision
from verifier.suite import Outcome
from verifier.trace.markdown import code_list, table


def conditions(decision: Decision) -> str:
    rows = [(f.check, f.question, f"**{f.status.value}**", f.summary) for f in decision.findings]
    lines = [table(("Condition", "Question", "Result", "Finding"), rows)]
    details = [f"- {f.check}: {detail}" for f in decision.findings for detail in f.details]
    return "\n".join(lines + ([""] + details if details else []))


def consequences(decision: Decision) -> str:
    lines = []
    for boundary in decision.retired:
        basis = "ratified after the fact" if boundary.ratified else "authorised in advance"
        lines.append(
            f"- Retired: `{boundary.old}`. Successor: `{boundary.successor}`, "
            f"{basis} by entry #{boundary.entry_seq}."
        )
    if decision.carried:
        lines.append(
            f"- Carried forward: {len(decision.carried)} frozen tests stay binding, "
            "now against the successor. None is rewritten."
        )
    lines += [_violation(outcome, decision) for outcome in decision.violated]
    if decision.violated:
        lines.append(
            "- Next repair: fix the behaviour under the new name. Do not restore the old name."
        )
    lines += [f"- Unverified: {reason}" for reason in decision.unproven]
    if not decision.verdict.retires:
        lines.append("- Nothing is retired. Every frozen test stays binding against the snapshot.")
    return "\n".join(lines)


def _violation(outcome: Outcome, decision: Decision) -> str:
    """A failed assertion, with the declared obligation it is evidence for, if any."""
    declared = [o for o in decision.evidence.snapshot.obligations if outcome.id in o.evidence]
    evidence = f"`{outcome.id}` ({outcome.reason})"
    if not declared:
        return f"- Violated obligation, asserted by a frozen test but not declared: {evidence}"
    about = "; ".join(f"{o.id}, {o.statement}" for o in declared)
    return f"- Violated obligation: {about} Evidence: {evidence}"


def scope_request(decision: Decision) -> str:
    request = decision.scope_request
    if request is None:
        return ""
    lines = ["**Scope decision needed from a human**", ""]
    if request.boundaries:
        names = code_list(request.boundaries)
        lines += [f"The frozen suite depends on {names}, and no log entry allows changing it.", ""]
    if request.suggested:
        lines.append(
            "If the change is intended, append an entry with this scope to the instruction "
            "log. The draft is inferred from the diff, so it is a question, not evidence:"
        )
        lines += [f"- {rename.describe()}" for rename in request.suggested]
    else:
        lines.append(
            "The scope vocabulary cannot express what is listed under `contained`, "
            "so it needs a manual review."
        )
    lines += [
        "",
        "If the change is not intended, revert the repair. "
        "Until one of the two happens, the snapshot holds.",
    ]
    return "\n".join(lines)
