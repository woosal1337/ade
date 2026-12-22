import importlib.util
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("check_verify", TOOLS / "check-verify.py")
check_verify = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(check_verify)


class Verify(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)

    def tearDown(self):
        self.folder.cleanup()

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def skill(self, text):
        self.write(".agents/skills/verify/SKILL.md", text)

    def problems(self):
        return "\n".join(check_verify.problems(self.root))

    def test_project_without_the_skill_fails(self):
        self.assertIn("verify/SKILL.md", self.problems())

    def test_new_project_passes_with_open_parts(self):
        self.skill("## Start\n\n{fill in: the start command}\n")
        self.assertEqual(self.problems(), "")

    def test_capability_without_a_flow_fails(self):
        self.write("openspec/specs/sign-in/spec.md", "# sign-in\n")
        self.write("openspec/specs/search/spec.md", "# search\n")
        self.skill("## Flows\n\n### sign-in\n\nOpen the page.\n")
        self.assertIn("search", self.problems())
        self.assertNotIn("sign-in", self.problems())

    def test_open_part_fails_after_the_first_capability(self):
        self.write("openspec/specs/sign-in/spec.md", "# sign-in\n")
        self.skill("{fill in: the start command}\n\n### sign-in\n\nOpen the page.\n")
        self.assertIn("{fill in", self.problems())

    def test_flow_without_a_spec_passes(self):
        self.skill("### old-page\n\nOpen the page.\n")
        self.assertEqual(self.problems(), "")

    def test_this_repository_passes(self):
        self.assertEqual(check_verify.problems(TOOLS.parent), [])


if __name__ == "__main__":
    unittest.main()
