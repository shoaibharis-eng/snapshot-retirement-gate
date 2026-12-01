"""Authorised in advance, or ratified after the gate had already held."""

from __future__ import annotations

from tests.support import FrozenProjectTestCase
from verifier.gate import Verdict
from verifier.log import GATE, OBSERVATION

RENAMED = ("app.maths.double", "app.maths.twice")


class RatificationTests(FrozenProjectTestCase):
    def notes(self):
        return [entry for entry in self.log.entries() if entry.kind == OBSERVATION]

    def test_a_scope_logged_before_the_change_is_an_authorisation(self):
        self.authorise(*RENAMED)
        self.rename_double_everywhere()
        decision = self.decide()
        self.assertIs(decision.verdict, Verdict.RETIRE)
        self.assertFalse(decision.retired[0].ratified)
        self.assertEqual(self.notes(), [])

    def test_the_gate_notes_a_change_it_sees_without_a_scope(self):
        self.rename_double_everywhere()
        self.assertIs(self.decide().verdict, Verdict.HOLD)
        (note,) = self.notes()
        self.assertEqual((note.issued_by, note.observed), (GATE, RENAMED))

    def test_a_scope_logged_after_that_note_is_a_ratification(self):
        self.rename_double_everywhere()
        self.decide()
        self.authorise(*RENAMED)
        decision = self.decide()
        self.assertIs(decision.verdict, Verdict.RETIRE)
        self.assertTrue(decision.retired[0].ratified)
        self.assertEqual(decision.retired[0].entry_seq, 2)
        self.assertIn("ratified after the fact", decision.findings[1].summary)

    def test_asking_twice_notes_the_same_thing_once(self):
        self.rename_double_everywhere()
        self.decide()
        self.decide()
        self.assertEqual(len(self.notes()), 1)

    def test_a_change_that_was_undone_and_then_authorised_is_not_a_ratification(self):
        originals = {path: path.read_text() for path in (self.project / "app").glob("*.py")}
        self.rename_double_everywhere()
        self.decide()
        for path, text in originals.items():
            path.write_text(text)
        self.decide()
        self.assertEqual([note.observed for note in self.notes()], [RENAMED, ()])

        self.authorise(*RENAMED)
        self.rename_double_everywhere()
        decision = self.decide()
        self.assertIs(decision.verdict, Verdict.RETIRE)
        self.assertFalse(decision.retired[0].ratified)

    def test_a_note_by_the_gate_authorises_nothing(self):
        self.rename_double_everywhere()
        self.decide()
        self.assertIs(self.decide().verdict, Verdict.HOLD)
