"""The code behind each name: its fingerprint and the definitions it uses."""

from __future__ import annotations

from tests.support import ScratchTestCase, write_files
from verifier.snapshot import Body, extract_topology

HELPER = "def scale(value):\n    return value * 2\n"
CALLER = "def api(value):\n    return scale(value)\n"


class BodyTestCase(ScratchTestCase):
    def bodies(self, files) -> dict[str, Body]:
        """The bodies of a throwaway project made of ``files``."""
        root = self.scratch / f"project-{len(list(self.scratch.iterdir()))}"
        topology = extract_topology(write_files(root, {"pkg/__init__.py": "", **files}), ("pkg",))
        return dict(topology.bodies)

    def fingerprint(self, source: str, name: str) -> str:
        return self.bodies({"pkg/a.py": source})[f"pkg.a.{name}"].fingerprint


class FingerprintTests(BodyTestCase):
    def test_a_pure_rename_keeps_the_fingerprint(self):
        before = self.fingerprint("def old(x):\n    return x + 1\n", "old")
        after = self.fingerprint("def new(x):\n    return x + 1\n", "new")
        self.assertEqual(before, after)

    def test_comments_layout_and_docstrings_do_not_matter(self):
        plain = self.fingerprint("def f(x):\n    return x + 1\n", "f")
        dressed = self.fingerprint(
            'def f(x):\n    """Add one."""\n    # explain\n    return (x +\n        1)\n', "f"
        )
        self.assertEqual(plain, dressed)

    def test_a_changed_body_changes_the_fingerprint(self):
        before = self.fingerprint("def f(x):\n    return x >= 10\n", "f")
        after = self.fingerprint("def f(x):\n    return x > 10\n", "f")
        self.assertNotEqual(before, after)

    def test_changed_parameters_change_the_fingerprint(self):
        before = self.fingerprint("def _helper(x): return x", "_helper")
        after = self.fingerprint("def _helper(x, y=2): return x", "_helper")
        self.assertNotEqual(before, after)

    def test_a_changed_class_decorator_changes_the_fingerprint(self):
        source = "def loud(c): return c\ndef quiet(c): return c\n\n@loud\nclass Thing:\n    pass\n"
        before = self.bodies({"pkg/a.py": source})["pkg.a.Thing"]
        after = self.bodies({"pkg/a.py": source.replace("@loud", "@quiet")})["pkg.a.Thing"]
        self.assertNotEqual(before, after)

    def test_a_caller_keeps_its_fingerprint_when_a_dependency_is_renamed(self):
        before = self.bodies({"pkg/a.py": "def old(): return 1\ndef caller(): return old() + 1"})
        after = self.bodies({"pkg/a.py": "def new(): return 1\ndef caller(): return new() + 1"})
        self.assertEqual(before["pkg.a.caller"].fingerprint, after["pkg.a.caller"].fingerprint)
        self.assertEqual(before["pkg.a.caller"].uses, ("pkg.a.old",))
        self.assertEqual(after["pkg.a.caller"].uses, ("pkg.a.new",))


class DefinitionTests(BodyTestCase):
    def test_private_helpers_have_code_but_no_interface(self):
        files = {
            "pkg/__init__.py": "",
            "pkg/a.py": "def _helper(): return 1\ndef api(): return _helper()",
        }
        topology = extract_topology(write_files(self.scratch, files), ("pkg",))
        self.assertEqual(set(topology.symbols), {"pkg.a.api"})
        self.assertEqual(set(topology.bodies), {"pkg.a._helper", "pkg.a.api"})

    def test_names_assigned_together_each_have_code(self):
        bodies = self.bodies(
            {"pkg/a.py": "LOW, HIGH = 2, 9\ndef api(v): return LOW if v < HIGH else 0"}
        )
        self.assertEqual(sorted(set(bodies["pkg.a.api"].uses)), ["pkg.a.HIGH", "pkg.a.LOW"])

    def test_definitions_inside_if_and_try_blocks_are_found(self):
        source = """
            try:
                import fastlib
            except ImportError:
                def scale(value):
                    return value * 2

            if True:
                LIMIT = 3
            else:
                LIMIT = 4
        """
        bodies = self.bodies({"pkg/a.py": source})
        self.assertEqual(set(bodies), {"pkg.a.scale", "pkg.a.LIMIT"})
        other_branch = self.bodies({"pkg/a.py": source.replace("LIMIT = 4", "LIMIT = 5")})
        self.assertNotEqual(bodies["pkg.a.LIMIT"], other_branch["pkg.a.LIMIT"])


class UsesTests(BodyTestCase):
    """Whatever the import style, a use resolves to where the code is defined."""

    def uses_of_api(self, files) -> list[str]:
        return sorted(set(self.bodies(files)["pkg.a.api"].uses))

    def test_same_module_and_imported_definitions(self):
        source = """
            import pkg.c
            from pkg import b
            from pkg.b import rate

            LIMIT = 10

            def api(amount):
                return min(amount, LIMIT) * rate() + b.fee() + pkg.c.TAX + len("x")
        """
        files = {
            "pkg/a.py": source,
            "pkg/b.py": "def rate(): return 2\ndef fee(): return 1",
            "pkg/c.py": "TAX = 3",
        }
        self.assertEqual(
            self.uses_of_api(files), ["pkg.a.LIMIT", "pkg.b.fee", "pkg.b.rate", "pkg.c.TAX"]
        )

    def test_a_relative_import(self):
        files = {"pkg/a.py": "from .b import scale\n" + CALLER, "pkg/b.py": HELPER}
        self.assertEqual(self.uses_of_api(files), ["pkg.b.scale"])

    def test_a_star_import(self):
        files = {"pkg/a.py": "from pkg.b import *\n" + CALLER, "pkg/b.py": HELPER}
        self.assertEqual(self.uses_of_api(files), ["pkg.b.scale"])

    def test_a_re_export_is_followed_to_the_definition(self):
        files = {
            "pkg/a.py": "from pkg.lib import grow\ndef api(value):\n    return grow(value)\n",
            "pkg/lib/__init__.py": "from .b import scale as grow\n",
            "pkg/lib/b.py": HELPER,
        }
        self.assertEqual(self.uses_of_api(files), ["pkg.lib.b.scale"])

    def test_a_re_export_that_points_at_itself_does_not_loop(self):
        files = {
            "pkg/a.py": "from pkg.b import scale\n" + CALLER,
            "pkg/b.py": "from pkg.a import scale\n",
        }
        self.assertEqual(self.uses_of_api(files), [])

    def test_names_from_outside_the_project_are_not_uses(self):
        files = {
            "pkg/a.py": "import math\ndef api(value):\n    return math.floor(value) + len('x')\n"
        }
        self.assertEqual(self.uses_of_api(files), [])
