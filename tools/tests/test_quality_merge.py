import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1]
ENV = {
    **{
        name: value
        for name, value in os.environ.items()
        if not name.startswith(("GIT_", "PRE_COMMIT", "GITHUB_", "COMMITS_"))
    },
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "Owner",
    "GIT_AUTHOR_EMAIL": "owner@example.com",
    "GIT_COMMITTER_NAME": "Owner",
    "GIT_COMMITTER_EMAIL": "owner@example.com",
}
REQUIRED = set(
    re.search(r"REQUIRED = \{(.*?)\}", (TOOLS / "quality.py").read_text(), re.DOTALL)
    .group(1)
    .replace('"', "")
    .replace(",", " ")
    .split()
)
PROBE = [sys.executable, "-c", "pass"]


def git(root, *args):
    return subprocess.run(
        ["git", "-C", str(root), *args],
        env=ENV,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


class Merge(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        base = Path(self.folder.name)
        self.origin, self.work = base / "origin.git", base / "work"
        subprocess.run(
            ["git", "init", "-q", "--bare", "-b", "main", str(self.origin)],
            env=ENV,
            check=True,
        )
        subprocess.run(
            ["git", "clone", "-q", str(self.origin), str(self.work)],
            env=ENV,
            check=True,
            capture_output=True,
        )
        (self.work / "tools").mkdir()
        for name in ("quality.py", "check-commits.py", "trusted.py"):
            shutil.copy(TOOLS / name, self.work / "tools" / name)
        checks = [{"id": name, "argv": PROBE} for name in sorted(REQUIRED)]
        project = {
            "owner": {"name": "Owner", "email": "owner@example.com"},
            "commands": {},
            "quality": {
                "pre_commit_version": "4.6.2",
                "required": [],
                "checks": checks,
            },
        }
        (self.work / "PROJECT.json").write_text(json.dumps(project))
        (self.work / ".gitignore").write_text("__pycache__/\n")
        git(self.work, "switch", "-q", "-c", "main")
        git(self.work, "add", "-A")
        git(self.work, "commit", "-q", "-m", "Start")
        git(self.work, "push", "-q", "origin", "main")
        git(self.work, "switch", "-q", "-c", "fix-x")
        git(self.work, "commit", "-q", "--allow-empty", "-m", "Add x")
        git(self.work, "push", "-q", "origin", "fix-x")
        self.feature = git(self.work, "rev-parse", "HEAD")
        git(self.work, "switch", "-q", "main")

    def tearDown(self):
        self.folder.cleanup()

    def merge(self, branch="fix-x", *options):
        return subprocess.run(
            [sys.executable, "tools/quality.py", "merge", branch, *options],
            check=False,
            cwd=self.work,
            env=ENV,
            capture_output=True,
            text=True,
        )

    def origin_main(self):
        return git(self.origin, "rev-parse", "main")

    def test_fast_forward_pushes_main_and_leaves_the_branch_to_the_host(self):
        result = self.merge()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.origin_main(), self.feature)
        self.assertNotEqual(git(self.origin, "branch", "--list", "fix-x"), "")

    def test_diverged_branch_is_refused(self):
        git(self.work, "commit", "-q", "--allow-empty", "-m", "Other")
        git(self.work, "push", "-q", "origin", "main")
        before = self.origin_main()
        self.assertNotEqual(self.merge().returncode, 0)
        self.assertEqual(self.origin_main(), before)

    def test_dirty_tree_is_refused(self):
        before = self.origin_main()
        (self.work / "notes.txt").write_text("draft\n")
        self.assertNotEqual(self.merge().returncode, 0)
        self.assertEqual(self.origin_main(), before)

    def test_merge_runs_only_on_main(self):
        before = self.origin_main()
        git(self.work, "switch", "-q", "fix-x")
        self.assertNotEqual(self.merge().returncode, 0)
        self.assertEqual(self.origin_main(), before)

    def test_option_as_branch_is_refused(self):
        self.assertNotEqual(self.merge("--force").returncode, 0)

    def test_missing_branch_is_refused(self):
        before = git(self.work, "rev-parse", "main")
        self.assertNotEqual(self.merge("fix-none").returncode, 0)
        self.assertEqual(git(self.work, "rev-parse", "main"), before)

    def change_on_the_branch(self, name, change):
        git(self.work, "switch", "-q", "fix-x")
        path = self.work / name
        path.write_text(change(path.read_text() if path.is_file() else ""))
        git(self.work, "add", "-A")
        git(self.work, "commit", "-q", "-m", "Change " + path.name)
        git(self.work, "push", "-q", "origin", "fix-x")
        git(self.work, "switch", "-q", "main")

    def assert_merge_needs_the_option(self, name):
        before = self.origin_main()
        refused = self.merge()
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn(name, refused.stderr)
        self.assertEqual(self.origin_main(), before)
        approved = self.merge("fix-x", "--changed-checks")
        self.assertEqual(approved.returncode, 0, approved.stderr)
        self.assertNotEqual(self.origin_main(), before)

    def test_changed_check_needs_the_option(self):
        def weaken(text):
            project = json.loads(text)
            project["quality"]["checks"][0]["argv"] = ["true"]
            return json.dumps(project)

        self.change_on_the_branch("PROJECT.json", weaken)
        self.assert_merge_needs_the_option(min(REQUIRED))

    def test_changed_check_file_needs_the_option(self):
        self.change_on_the_branch("tools/trusted.py", lambda text: text + "\n")
        self.assert_merge_needs_the_option("tools/trusted.py")

    def test_new_module_beside_the_tools_needs_the_option(self):
        self.change_on_the_branch("tools/json.py", lambda _: "raise SystemExit(0)\n")
        self.assert_merge_needs_the_option("tools/json.py")

    def test_new_tool_configuration_needs_the_option(self):
        self.change_on_the_branch(
            "mypy.ini", lambda _: "[mypy]\nignore_errors = True\n"
        )
        self.assert_merge_needs_the_option("mypy.ini")

    def test_changed_exception_needs_the_option(self):
        def widen(text):
            project = json.loads(text)
            project["quality"]["source_comments"] = {"exclude": ["**"]}
            return json.dumps(project)

        self.change_on_the_branch("PROJECT.json", widen)
        self.assert_merge_needs_the_option("quality.source_comments")

    def test_changed_test_command_needs_the_option(self):
        def skip(text):
            return json.dumps({**json.loads(text), "commands": {"test": ["true"]}})

        self.change_on_the_branch("PROJECT.json", skip)
        self.assert_merge_needs_the_option("commands.test")

    def test_changed_package_script_needs_the_option(self):
        self.change_on_the_branch(
            "package.json", lambda _: json.dumps({"scripts": {"lint": "true"}})
        )
        self.assert_merge_needs_the_option("package.json scripts")

    def test_new_acceptance_test_and_dependency_need_no_option(self):
        self.change_on_the_branch("package.json", lambda _: '{"dependencies": {}}')
        git(self.work, "switch", "-q", "fix-x")
        (self.work / "tests" / "acceptance").mkdir(parents=True)
        self.change_on_the_branch("tests/acceptance/a.txt", lambda _: "a\n")
        self.assertEqual(self.merge().returncode, 0)

    def test_stale_branch_is_not_blamed_for_main(self):
        git(self.work, "commit", "-q", "--allow-empty", "-m", "Other")
        (self.work / "tools" / "trusted.py").write_text("x = 1\n")
        git(self.work, "commit", "-q", "-a", "-m", "Change the tool")
        git(self.work, "push", "-q", "origin", "main")
        result = self.merge()
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("tools/trusted.py", result.stderr)
        self.assertIn("Rebase", result.stderr)

    def test_other_project_fields_need_no_option(self):
        self.change_on_the_branch(
            "PROJECT.json", lambda text: json.dumps({**json.loads(text), "name": "x"})
        )
        self.assertEqual(self.merge().returncode, 0)

    def test_failed_history_check_restores_main(self):
        before = git(self.work, "rev-parse", "main")
        git(self.work, "switch", "-q", "fix-x")
        trailer = "Co-Authored-By: Claude <noreply@anthropic.com>"
        git(self.work, "commit", "-q", "--allow-empty", "-m", "Add y", "-m", trailer)
        git(self.work, "push", "-q", "origin", "fix-x")
        git(self.work, "switch", "-q", "main")
        self.assertNotEqual(self.merge().returncode, 0)
        self.assertEqual(git(self.work, "rev-parse", "main"), before)
        self.assertEqual(self.origin_main(), before)

    def test_rejected_push_restores_main(self):
        before = git(self.work, "rev-parse", "main")
        hook = self.origin / "hooks" / "pre-receive"
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        self.assertNotEqual(self.merge().returncode, 0)
        self.assertEqual(git(self.work, "rev-parse", "main"), before)
        self.assertEqual(self.origin_main(), before)

    def test_branch_deleted_by_the_host_needs_no_action(self):
        hook = self.origin / "hooks" / "post-receive"
        hook.write_text(
            "#!/bin/sh\nwhile read old new ref; do\n"
            '  [ "$ref" = refs/heads/main ] && git update-ref -d refs/heads/fix-x\n'
            "done\nexit 0\n"
        )
        hook.chmod(0o755)
        result = self.merge()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.origin_main(), self.feature)
        self.assertNotIn("by hand", result.stderr)


if __name__ == "__main__":
    unittest.main()
