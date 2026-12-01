"""Scenarios the client asked for after reviewing the first version."""

from __future__ import annotations

from reproduction import drift
from reproduction.scenarios.instructions import RENAME_QUOTE_PRICE
from reproduction.scenarios.model import ApplyRepair, Evaluate, Scenario
from verifier.gate import Verdict

FOLLOW_UP = (
    Scenario(
        number=8,
        slug="untested-dependency-change",
        title="Untested behaviour changes through a dependency",
        setup=(
            "The authorised rename, and re-bound every frozen test passes. The repair also "
            "changed unit_price, which the renamed function calls: an unknown product is now "
            "free instead of an error. No frozen test asks for an unknown product."
        ),
        expected="Flagged as unverified, not passed: the snapshot holds as UNPROVEN.",
        steps=(
            RENAME_QUOTE_PRICE,
            ApplyRepair(drift.RENAME_WITH_UNTESTED_DEPENDENCY_CHANGE),
            Evaluate(Verdict.UNPROVEN),
        ),
    ),
)
