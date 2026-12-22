import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

for inherited in [
    name
    for name in os.environ
    if name.startswith(("GIT_", "PRE_COMMIT", "GITHUB_", "COMMITS_"))
]:
    os.environ.pop(inherited)

TOOLS = Path(__file__).resolve().parents[1]
ENV = {
    **os.environ,
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "Owner",
    "GIT_AUTHOR_EMAIL": "owner@example.com",
    "GIT_COMMITTER_NAME": "Owner",
    "GIT_COMMITTER_EMAIL": "owner@example.com",
}
EMAIL = "Write to person@" + "gmail.com\n"
ADDRESS = "The server is at 10.0.4" + ".7\n"


@unittest.skipUnless(shutil.which("gitleaks"), "gitleaks is not installed")
class Scan(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)
        (self.root / "tools").mkdir()
        for name in ("check-secrets.py", "trusted.py"):
            shutil.copy(TOOLS / name, self.root / "tools" / name)
        shutil.copy(TOOLS.parent / ".gitleaks.toml", self.root / ".gitleaks.toml")
        self.git("init", "-q", "-b", "main")
        self.commit("Start")

    def tearDown(self):
        self.folder.cleanup()

    def git(self, *args):
        subprocess.run(
            ["git", "-C", str(self.root), *args],
            env=ENV,
            check=True,
            capture_output=True,
        )

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)

    def link(self, target, name):
        try:
            os.symlink(target, self.root / name)
        except OSError:
            (self.root / name).write_text(target)
            blob = subprocess.run(
                ["git", "-C", str(self.root), "hash-object", "-w", name],
                env=ENV,
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip()
            self.git(
                "update-index", "--add", "--cacheinfo", "120000," + blob + "," + name
            )

    def scan(self, **extra):
        argv = [sys.executable, "tools/check-secrets.py"]
        result = subprocess.run(
            argv, cwd=self.root, env={**ENV, **extra}, check=False, capture_output=True
        )
        return result.returncode

    def test_clean_repository_passes(self):
        self.assertEqual(self.scan(), 0)

    def test_task_reference_in_a_file_fails(self):
        (self.root / "PROJECT.json").write_text('{"board": {"key": "KEY"}}')
        (self.root / "notes.md").write_text("The parser comes with KEY-12.\n")
        self.git("add", "-A")
        self.assertNotEqual(self.scan(), 0)

    def test_task_reference_in_a_path_fails(self):
        (self.root / "PROJECT.json").write_text('{"board": {"key": "KEY"}}')
        (self.root / "key-12-parser.md").write_text("The parser.\n")
        self.git("add", "-A")
        self.assertNotEqual(self.scan(), 0)

    def test_name_that_is_not_utf8_passes(self):
        try:
            (self.root / os.fsdecode(b"caf\xe9.md")).write_text("clean\n")
        except (OSError, UnicodeError):
            self.skipTest("The file system takes only UTF-8 names.")
        self.git("add", "-A")
        self.assertEqual(self.scan(), 0)

    def test_task_reference_in_a_link_target_fails(self):
        (self.root / "PROJECT.json").write_text('{"board": {"key": "KEY"}}')
        self.link("../board/tasks/KEY-3.md", "note")
        self.git("add", "-A")
        self.assertNotEqual(self.scan(), 0)

    def test_other_identifiers_in_a_file_pass(self):
        (self.root / "PROJECT.json").write_text('{"board": {"key": "KEY"}}')
        text = "Use SHA-256, UTF-8, and monkey-12.\n.key-2 { }\ny <- x[[i-1]]\n"
        (self.root / "notes.md").write_text(text)
        (self.root / "tasks").mkdir()
        (self.root / "tasks" / "step-1.md").write_text("mongodb-key-7\n")
        self.git("add", "-A")
        self.assertEqual(self.scan(), 0)

    def test_staged_private_data_fails(self):
        (self.root / "notes.md").write_text(EMAIL)
        self.git("add", "notes.md")
        self.assertNotEqual(self.scan(), 0)

    def test_inline_allow_marker_is_ignored(self):
        (self.root / "notes.md").write_text(EMAIL.strip() + " gitleaks:allow\n")
        self.git("add", "notes.md")
        self.assertNotEqual(self.scan(), 0)

    def test_removed_finding_stays_in_the_history(self):
        (self.root / "notes.md").write_text(ADDRESS)
        self.commit("Add notes")
        (self.root / "notes.md").write_text("clean\n")
        self.commit("Clean the notes")
        self.assertNotEqual(self.scan(), 0)

    def test_other_branches_are_not_scanned(self):
        self.git("switch", "-q", "-c", "side")
        (self.root / "notes.md").write_text(ADDRESS)
        self.commit("Add notes")
        self.git("switch", "-q", "main")
        self.assertEqual(self.scan(), 0)

    def test_rules_from_main_load_in_any_locale(self):
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.assertIn("\U0001f916", (self.root / ".gitleaks.toml").read_text("utf-8"))
        locale = {"LC_ALL": "C", "LANG": "C", "PYTHONUTF8": "0"}
        self.assertEqual(self.scan(**locale, PYTHONCOERCECLOCALE="0"), 0)

    def test_branch_cannot_widen_its_rules(self):
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        config = self.root / ".gitleaks.toml"
        config.write_text(config.read_text().replace("noreply", ".*"))
        (self.root / "notes.md").write_text(EMAIL)
        self.git("add", "-A")
        self.assertNotEqual(self.scan(), 0)


if __name__ == "__main__":
    unittest.main()
