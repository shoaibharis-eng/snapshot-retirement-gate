"""The retirement gate: evidence in, verdict out."""

from verifier.gate.decision import (
    Decision,
    Finding,
    RetiredBoundary,
    ScopeRequest,
    Status,
    Verdict,
)
from verifier.gate.delta import Change, ChangeKind, interface_delta
from verifier.gate.dependencies import code_changes
from verifier.gate.evidence import Evidence, collect
from verifier.gate.gate import evaluate, judge
from verifier.gate.obligations import ObligationStatus
from verifier.gate.provenance import (
    Attribution,
    LoggedRename,
    Provenance,
    net_renames,
    trace_provenance,
)

__all__ = [
    "Attribution",
    "Change",
    "ChangeKind",
    "Decision",
    "Evidence",
    "Finding",
    "LoggedRename",
    "ObligationStatus",
    "Provenance",
    "RetiredBoundary",
    "ScopeRequest",
    "Status",
    "Verdict",
    "code_changes",
    "collect",
    "evaluate",
    "interface_delta",
    "judge",
    "net_renames",
    "trace_provenance",
]
