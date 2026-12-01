"""The gate when nothing shows a regression and nothing shows survival."""

from __future__ import annotations

from tests.support import MINI_LAYOUT, FrozenProjectTestCase, ScratchTestCase, write_files
from verifier.gate import Verdict, evaluate
from verifier.log import InstructionLog, Rename, Scope
from verifier.snapshot import freeze
from verifier.suite import SuiteRun, run_frozen_suite


class UnprovenTests(FrozenProjectTestCase):
    """No assertion fails, yet nothing shows that the behaviour survived."""

    def assert_unproven(self, reason: str, interface: str) -> None:
        decision = self.decide()
        self.assertIs(decision.verdict, Verdict.UNPROVEN)
        self.assertEqual(decision.retired, ())
        self.assertEqual(decision.carried, ())
        self.assertEqual(decision.violated, ())
        undeclared = (
            f"no obligations are declared for {interface}, so nothing bounds what must survive"
        )
        self.assertEqual(decision.unproven, (reason, undeclared))
        self.assertIsNone(decision.scope_request)

    def test_rewritten_code_that_still_passes_is_unproven(self):
        self.authorise("app.maths.double", "app.maths.twice")
        self.rename_double_everywhere()
        self.edit("app/maths.py", "return value * 2", "return value + value")
        self.assert_unproven(
            "the code of app.maths.twice is not the code app.maths.double had at the freeze",
            interface="app.maths.double",
        )

    def test_a_changed_dependency_that_no_test_notices_is_unproven(self):
        self.authorise("app.report.summary", "app.report.describe")
        self.edit("app/report.py", "def summary(", "def describe(")
        self.edit("app/maths.py", "return value * 2", "return value + value")
        self.assert_unproven(
            "app.report.describe depends on app.maths.double, which changed since the freeze",
            interface="app.report.summary",
        )

    def test_a_replay_that_cannot_run_is_unproven_not_a_regression(self):
        self.authorise("app.maths.double", "app.maths.twice")
        self.rename_double_everywhere()

        def cannot_bind(project, suite, bindings=None):
            run = run_frozen_suite(project, suite)
            return run if bindings is None else SuiteRun(run.outcomes, ("double -> twice",))

        decision = evaluate(self.project, self.snapshot, self.log, run_suite=cannot_bind)
        self.assertIs(decision.verdict, Verdict.UNPROVEN)
        self.assertIn("could not bind double -> twice", decision.unproven)

    def test_a_caller_that_only_switched_names_is_not_a_change(self):
        self.authorise("app.maths.double", "app.maths.twice")
        self.authorise("app.report.summary", "app.report.describe")
        self.rename_double_everywhere()
        self.edit("app/report.py", "def summary(", "def describe(")
        self.assertIs(self.decide().verdict, Verdict.RETIRE)


class ForgottenCallerTests(ScratchTestCase):
    """The replay must not hide a caller that still uses the retired name."""

    FILES = {
        "app/__init__.py": "",
        "app/maths.py": "def double(value):\n    return value * 2\n",
        "app/report.py": """
            import app.maths


            def summary(value):
                return app.maths.double(value)
        """,
        "tests/__init__.py": "",
        "tests/test_app.py": """
            import unittest

            from app.maths import double
            from app.report import summary


            class AppTests(unittest.TestCase):
                def test_double(self):
                    self.assertEqual(double(2), 4)

                def test_summary(self):
                    self.assertEqual(summary(2), 4)
        """,
    }

    def test_the_old_name_comes_back_for_the_suite_only(self):
        project = write_files(self.scratch / "project", self.FILES)
        log = InstructionLog(self.scratch / "instructions.jsonl")
        snapshot = freeze(project, MINI_LAYOUT, log)
        log.append(
            "orchestrator",
            "Rename double.",
            Scope((Rename("app.maths.double", "app.maths.twice"),)),
        )
        self.rename_only_the_definition(project)

        decision = evaluate(project, snapshot, log)

        self.assertIs(decision.verdict, Verdict.UNPROVEN)
        self.assertEqual(decision.violated, ())
        self.assertIn("AppTests.test_summary: AttributeError", decision.unproven[0])

    @staticmethod
    def rename_only_the_definition(project) -> None:
        path = project / "app" / "maths.py"
        path.write_text(path.read_text().replace("def double(", "def twice("))
