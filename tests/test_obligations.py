"""Declared obligations: the source, with frozen tests as their evidence."""

from __future__ import annotations

import json

from tests.support import MINI_LAYOUT, FrozenProjectTestCase
from verifier.gate import Verdict
from verifier.gate.obligations import SHOWN, UNCHANGED, UNVERIFIED, VIOLATED
from verifier.snapshot import Obligation, ObligationError, Snapshot, freeze, load_obligations
from verifier.trace import render

DOUBLE = "app.maths.double"
NUMBER_TEST = "tests/test_maths.py::DoubleTests.test_doubles_a_number"
ZERO_TEST = "tests/test_maths.py::DoubleTests.test_doubles_zero"

DOUBLES = Obligation("D-1", DOUBLE, "Any number is doubled.", (NUMBER_TEST,))
ZERO = Obligation("D-2", DOUBLE, "Zero stays zero.", (ZERO_TEST,))
NEGATIVE = Obligation("D-3", DOUBLE, "A negative number stays negative.")


class DeclarationTests(FrozenProjectTestCase):
    def test_obligations_are_read_from_a_file(self):
        path = self.scratch / "obligations.json"
        path.write_text(json.dumps([DOUBLES.to_json(), NEGATIVE.to_json()]))
        self.assertEqual(load_obligations(path), (DOUBLES, NEGATIVE))

    def test_a_file_that_is_not_a_list_of_obligations_is_refused(self):
        path = self.scratch / "obligations.json"
        path.write_text(json.dumps([{"id": "D-1"}]))
        with self.assertRaisesRegex(ObligationError, "is not an obligations file"):
            load_obligations(path)

    def test_the_freeze_fixes_the_obligations_in_the_snapshot(self):
        self.declare(DOUBLES, NEGATIVE)
        self.assertEqual(self.snapshot.obligations, (DOUBLES, NEGATIVE))
        self.assertEqual(self.snapshot.obligations_for(DOUBLE), (DOUBLES, NEGATIVE))
        self.assertNotEqual(self.snapshot.id, freeze(self.project, MINI_LAYOUT, self.log).id)

    def test_obligations_survive_saving_and_loading(self):
        self.declare(DOUBLES, NEGATIVE)
        path = self.scratch / "records" / "snapshot.json"
        self.snapshot.save(path)
        self.assertEqual(Snapshot.load(path), self.snapshot)

    def test_an_obligation_about_an_unknown_interface_is_refused(self):
        with self.assertRaisesRegex(ObligationError, "not a public symbol"):
            self.declare(Obligation("X-1", "app.maths.missing", "Does something."))

    def test_an_obligation_citing_an_unknown_test_is_refused(self):
        with self.assertRaisesRegex(ObligationError, "not a frozen test"):
            self.declare(Obligation("X-1", DOUBLE, "Does something.", ("tests/test_x.py::T.t",)))

    def test_an_obligation_declared_twice_is_refused(self):
        with self.assertRaisesRegex(ObligationError, "declared twice"):
            self.declare(DOUBLES, DOUBLES)


class AccountingTests(FrozenProjectTestCase):
    """What a declared obligation changes once the code behind a name changed."""

    def rename(self, body: str = "return value * 2") -> None:
        self.authorise(DOUBLE, "app.maths.twice")
        self.rename_double_everywhere()
        self.edit("app/maths.py", "return value * 2", body)

    def states(self) -> dict[str, str]:
        decision = self.decide()
        return {status.obligation.id: status.state for status in decision.evidence.obligations}

    def test_unchanged_code_accounts_for_an_obligation_without_a_test(self):
        self.declare(DOUBLES, ZERO, NEGATIVE)
        self.rename()
        self.assertIs(self.decide().verdict, Verdict.RETIRE)
        self.assertEqual(self.states(), {"D-1": SHOWN, "D-2": SHOWN, "D-3": UNCHANGED})

    def test_changed_code_retires_when_every_obligation_has_a_passing_test(self):
        self.declare(DOUBLES, ZERO)
        self.rename("return value + value")
        decision = self.decide()
        self.assertIs(decision.verdict, Verdict.RETIRE)
        self.assertIn("every declared obligation has a frozen test", decision.findings[5].summary)

    def test_changed_code_leaves_an_obligation_without_a_test_unverified(self):
        self.declare(DOUBLES, ZERO, NEGATIVE)
        self.rename("return value + value")
        decision = self.decide()
        self.assertIs(decision.verdict, Verdict.UNPROVEN)
        self.assertEqual(self.states()["D-3"], UNVERIFIED)
        self.assertIn(
            "D-3 has no passing frozen test as evidence: A negative number stays negative.",
            decision.unproven,
        )

    def test_a_failed_assertion_violates_the_obligation_it_evidences(self):
        self.declare(DOUBLES, ZERO)
        self.rename("return value * 2 + (value > 3)")
        decision = self.decide()
        self.assertIs(decision.verdict, Verdict.RETIRE_INTERFACE_ONLY)
        self.assertEqual(self.states(), {"D-1": VIOLATED, "D-2": SHOWN})

    def test_a_failed_assertion_that_no_obligation_cites_is_still_a_regression(self):
        self.declare(ZERO)
        self.rename("return value * 2 + (value > 3)")
        decision = self.decide()
        self.assertIs(decision.verdict, Verdict.RETIRE_INTERFACE_ONLY)
        self.assertEqual(self.states(), {"D-2": SHOWN})
        self.assertIn("asserted by a frozen test but not declared", render(decision))

    def test_obligations_of_an_interface_that_is_not_retired_are_left_out(self):
        self.declare(Obligation("S-1", "app.report.summary", "Mentions the result."))
        self.rename()
        self.assertEqual(self.states(), {})


class WhatTheGateKnewTests(FrozenProjectTestCase):
    def test_a_decision_records_the_log_entry_it_was_made_at(self):
        self.declare(DOUBLES)
        self.authorise(DOUBLE, "app.maths.twice")
        self.rename_double_everywhere()
        head_then = self.log.head()
        decision = self.decide()
        self.log.append("orchestrator", "something later", self.log.entries()[0].scope)
        self.assertEqual(decision.evidence.log_head, head_then)
        self.assertNotEqual(decision.evidence.log_head, self.log.head())
        self.assertEqual(decision.evidence.snapshot.obligations, (DOUBLES,))
