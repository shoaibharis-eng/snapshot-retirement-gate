"""The scenario catalogue: three required cases, four controls, one follow-up."""

from __future__ import annotations

from reproduction.scenarios.controls import CONTROLS
from reproduction.scenarios.followup import FOLLOW_UP
from reproduction.scenarios.model import ApplyRepair, Evaluate, Instruct, Scenario, Step
from reproduction.scenarios.required import REQUIRED

SCENARIOS = REQUIRED + CONTROLS + FOLLOW_UP


def find(key: str) -> Scenario:
    """Look a scenario up by number or name."""
    for scenario in SCENARIOS:
        if key in (str(scenario.number), scenario.slug):
            return scenario
    raise KeyError(key)


__all__ = ["SCENARIOS", "ApplyRepair", "Evaluate", "Instruct", "Scenario", "Step", "find"]
