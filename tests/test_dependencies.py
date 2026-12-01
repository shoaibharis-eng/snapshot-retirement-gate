"""Is the code behind a retired name still the code that was frozen?"""

from __future__ import annotations

import textwrap

from tests.support import ScratchTestCase, write_files
from verifier.gate import LoggedRename, code_changes
from verifier.snapshot import Topology, extract_topology

FROZEN = textwrap.dedent("""
    RATE = 2


    def _scale(value):
        return value * RATE


    def spare(value):
        return value * RATE


    def old(value):
        return _scale(value) + 1
""")

RENAME = LoggedRename("pkg.a.old", "pkg.a.new", entry_seq=1)


class UnverifiedChangesTests(ScratchTestCase):
    def topology(self, name: str, source: str) -> Topology:
        root = write_files(self.scratch / name, {"pkg/__init__.py": "", "pkg/a.py": source})
        return extract_topology(root, ("pkg",))

    def changes(self, *edits: tuple[str, str]) -> tuple[str, ...]:
        """Rename ``old`` to ``new``, apply ``edits``, and compare with the freeze."""
        repaired = FROZEN.replace("def old(", "def new(")
        for before, after in edits:
            self.assertIn(before, repaired)
            repaired = repaired.replace(before, after)
        frozen, now = self.topology("frozen", FROZEN), self.topology("now", repaired)
        return code_changes(frozen, now, [RENAME]).get(RENAME.old, ())

    def test_a_pure_rename_changes_nothing(self):
        self.assertEqual(self.changes(), ())

    def test_comments_and_layout_change_nothing(self):
        self.assertEqual(
            self.changes(("return _scale(value) + 1", "return (_scale(value)  # x\n        + 1)")),
            (),
        )

    def test_the_renamed_code_itself_changed(self):
        self.assertEqual(
            self.changes(("_scale(value) + 1", "_scale(value) + 2")),
            ("the code of pkg.a.new is not the code pkg.a.old had at the freeze",),
        )

    def test_a_private_helper_it_calls_changed(self):
        self.assertEqual(
            self.changes(
                ("return value * RATE\n\n\ndef spare", "return value + value\n\n\ndef spare")
            ),
            ("pkg.a.new depends on pkg.a._scale, which changed since the freeze",),
        )

    def test_a_constant_two_steps_away_changed(self):
        self.assertEqual(
            self.changes(("RATE = 2", "RATE = 3")),
            ("pkg.a.new depends on pkg.a.RATE, which changed since the freeze",),
        )

    def test_calling_a_different_function_of_the_same_shape_is_a_change(self):
        self.assertEqual(
            self.changes(("return _scale(value) + 1", "return spare(value) + 1")),
            ("the code of pkg.a.new is not the code pkg.a.old had at the freeze",),
        )

    def test_a_dependency_that_is_gone_is_reported(self):
        notes = self.changes(
            ("def _scale(value):\n    return value * RATE\n", ""),
            ("return _scale(value) + 1", "return value * RATE + 1"),
        )
        self.assertIn("pkg.a.new depends on pkg.a._scale, which no longer exists", notes)

    def test_code_the_renamed_symbol_does_not_use_is_ignored(self):
        self.assertEqual(
            self.changes(
                ("def spare(value):\n    return value * RATE", "def spare(value):\n    return 0")
            ),
            (),
        )
