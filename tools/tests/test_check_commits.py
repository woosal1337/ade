import importlib.util
import json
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
sys.path.insert(0, str(TOOLS))
SPEC = importlib.util.spec_from_file_location(
    "check_commits", TOOLS / "check-commits.py"
)
commits = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(commits)

OWNER = ("Owner", "owner@example.com")
ISOLATED = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


def git(root, *args, author=OWNER, committer=OWNER):
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": author[0],
        "GIT_AUTHOR_EMAIL": author[1],
        "GIT_COMMITTER_NAME": committer[0],
        "GIT_COMMITTER_EMAIL": committer[1],
    }
    return subprocess.run(
        ["git", "-C", str(root), *args],
        env=env,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


class Repo(unittest.TestCase):
    def setUp(self):
        self.saved = {name: os.environ.get(name) for name in ISOLATED}
        os.environ.update(ISOLATED)
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)
        git(self.root, "init", "-q", "-b", "main")
        git(self.root, "config", "user.name", OWNER[0])
        git(self.root, "config", "user.email", OWNER[1])
        self.project({})

    def tearDown(self):
        self.folder.cleanup()
        for name, value in self.saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value

    def project(self, commit_rules, **extra):
        project = {
            "owner": {"name": OWNER[0], "email": OWNER[1]},
            "quality": {"commits": commit_rules},
            **extra,
        }
        (self.root / "PROJECT.json").write_text(json.dumps(project))

    def commit(self, message, **identity):
        git(self.root, "commit", "-q", "--allow-empty", "-m", message, **identity)
        return git(self.root, "rev-parse", "HEAD")

    def errors(self):
        return commits.check(self.root)


class History(Repo):
    def test_owner_commits_pass(self):
        self.commit("Start\n\nRefs: #317")
        self.commit("Add the parser")
        self.assertEqual(self.errors(), [])

    def test_task_references_fail(self):
        self.project({}, board={"key": "KEY"})
        for message in (
            "Add x\n\nTask: 12",
            "Add x\n\nIt closes KEY-12.",
            "Add x on key-12-parser",
            "Add x\n\nRead tasks/KEY-3.md",
            "Add x\n\nRead [[KEY-3]]",
        ):
            with self.subTest(message=message):
                self.commit(message)
                errors = self.errors()
                self.assertTrue(any("task reference" in error for error in errors))
                git(self.root, "update-ref", "-d", "HEAD")

    def test_other_identifiers_pass(self):
        self.project({}, board={"key": "KEY"})
        for message in (
            "Use SHA-256 and UTF-8",
            "Add x\n\nRefs: #12",
            "Add the task list\n\nThe task: one list for each user.",
            "Add x\n\nTasks: the worker retries each one.",
            "Add x\n\n  tasks: [install, start]",
            "Add the monkey-12 fixture",
            "Style .key-2 and mongodb-key-7",
            "Read x[[i-1]] and docs/tasks/step-1.md",
        ):
            with self.subTest(message=message):
                self.commit(message)
                self.assertEqual(self.errors(), [])
                git(self.root, "update-ref", "-d", "HEAD")

    def test_malformed_board_does_not_crash(self):
        for board in ("KEY", {"key": 12}, None):
            with self.subTest(board=board):
                self.project({}, board=board)
                self.commit("Add x for KEY-12")
                self.assertEqual(self.errors(), [])
                git(self.root, "update-ref", "-d", "HEAD")

    def test_empty_repository_passes(self):
        self.assertEqual(self.errors(), [])

    def test_other_author_fails(self):
        self.commit("Start", author=("Claude", "noreply@anthropic.com"))
        self.assertTrue(any("author" in error for error in self.errors()))

    def test_github_committer_fails(self):
        self.commit("Merge pull request #1", committer=("GitHub", "noreply@github.com"))
        self.assertTrue(any("committer" in error for error in self.errors()))

    def test_attribution_fails(self):
        for message in (
            "Start\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>",
            "Start\n\nCo-authored-by: Cursor Agent <cursoragent@cursor.com>",
            "Start\n\nCo-authored-by: Copilot <198982749+Copilot@users.noreply.github.com>",
            "Start\n\nCo-authored-by: Codex",
            "Start\n\nCo-authored-by: Codex CLI <codex@example.com>",
            "Start\n\nAmp-Thread-ID: https://ampcode.com/threads/T-1",
            "Start\n\nGenerated with Amp",
            "Start\n\nGenerated by Jules",
            "Start\n\n🤖 Generated with [Claude Code](https://claude.com/claude-code)",
            "Start\n\nGenerated by Codex",
            "Start\n\nGenerated-with: Claude Code",
            "Start\n\nGenerated using Claude Code",
            "Start\n\nCreated with Claude Code",
            "Start\n\nWritten by Claude",
            "Start\n\nMade with Cursor",
            "Start\n\nThanks to cursoragent@cursor.com",
            "Start\n\nClaude-Session: https://claude.ai/code/x",
        ):
            with self.subTest(message=message):
                self.commit(message)
                self.assertNotEqual(self.errors(), [])
                git(self.root, "update-ref", "-d", "HEAD")

    def test_ordinary_words_pass(self):
        for message in (
            "Remove the co-author trailer\n\nThe lockfile is generated by bun.",
            "Add the client\n\ngenerated by openapi-generator for the agents endpoint",
            "Add the encoder\n\ngenerated by the cursor encoder",
            "Add tokens\n\ngenerated by gpt-tokenizer",
            "Add docs\n\ngenerated with make, see docs/ai.md",
            "Add config\n\n    group-by: owner",
            "Reject Signed-off-by: trailers in review",
            "Keep the caret in view\n\ncursor: the caret stays visible",
            "Bump the SDK\n\nopenai: version 2",
            "Claude-code: add the adapter",
            "Add AMP pages\n\nBuilt with AMP and Next.js",
        ):
            with self.subTest(message=message):
                self.commit(message)
                self.assertEqual(self.errors(), [])
                git(self.root, "update-ref", "-d", "HEAD")

    def test_pushed_ref_is_checked(self):
        self.commit("Start")
        git(self.root, "switch", "-q", "-c", "side")
        bad = self.commit("Side\n\nCo-Authored-By: Claude <noreply@anthropic.com>")
        git(self.root, "switch", "-q", "main")
        self.assertEqual(self.errors(), [])
        self.assertNotEqual(commits.check(self.root, bad), [])

    def test_missing_ref_is_an_error(self):
        self.commit("Start")
        with self.assertRaises(ValueError):
            commits.check(self.root, "0123456789abcdef0123456789abcdef01234567")

    def test_merge_commit_fails(self):
        self.commit("Start")
        git(self.root, "switch", "-q", "-c", "side")
        self.commit("Side")
        git(self.root, "switch", "-q", "main")
        self.commit("Main")
        git(self.root, "merge", "-q", "--no-ff", "-m", "Merge side", "side")
        self.assertTrue(any("merge commit" in error for error in self.errors()))

    def test_commits_before_since_are_not_checked(self):
        old = self.commit("Start\n\nCo-Authored-By: Claude <noreply@anthropic.com>")
        self.commit("Next")
        self.project({"since": old})
        self.assertEqual(self.errors(), [])


class Structure(Repo):
    def test_bad_subjects_fail(self):
        for message in (
            "add the parser",
            "Add the parser.",
            "Add " + "a" * 69,
            "Add the parser\nwithout an empty line",
            "fixup! Add the parser",
        ):
            with self.subTest(message=message):
                self.commit(message)
                self.assertTrue(any("subject" in error for error in self.errors()))
                git(self.root, "update-ref", "-d", "HEAD")

    def test_good_subjects_pass(self):
        for message in (
            "Add the parser",
            "Add " + "a" * 68,
            "2 fixes for the parser\n\nThe parser lost the last line.\n\nRefs: #1",
            "Öğrenci listesini ekle",
            'Revert "Start new projects with the commit of the owner and rules from main"',
        ):
            with self.subTest(message=message):
                self.commit(message)
                self.assertEqual(self.errors(), [])
                git(self.root, "update-ref", "-d", "HEAD")

    def test_merge_subjects_have_no_length_limit(self):
        subject = "Merge remote-tracking branch 'upstream/develop' into improve-the-parser-docs"
        self.assertGreater(len(subject), 72)
        self.assertEqual(commits.subject_errors(subject), [])


SAM = ("Sam Lee", "sam@example.com")
AGENTS = (
    ("Claude", "noreply@anthropic.com"),
    ("Claude Opus 5.5", "claude@example.com"),
    ("Cursor Agent", "cursoragent@cursor.com"),
    ("Codex", "codex@openai.com"),
    ("copilot-swe-agent[bot]", "198982749+Copilot@users.noreply.github.com"),
    ("Devin AI", "158243242+devin-ai-integration[bot]@users.noreply.github.com"),
    ("Sam Lee (aider)", "sam@example.com"),
    ("Oz", "oz-agent@warp.dev"),
    ("Claude 4.5 Sonnet", "claude@example.com"),
)


class Contributors(Repo):
    def test_human_author_with_owner_committer_passes(self):
        self.commit("Add x", author=SAM)
        self.assertEqual(self.errors(), [])

    def test_human_at_an_agent_vendor_passes(self):
        self.commit("Add x", author=("Jane Doe", "jane@anthropic.com"))
        self.assertEqual(self.errors(), [])

    def test_local_origin_stays_strict(self):
        self.project({}, github={"url": "https://github.com/owner/app"})
        self.commit("Add x", author=SAM, committer=SAM)
        git(self.root, "update-ref", "refs/remotes/origin/main", "HEAD")
        git(self.root, "remote", "add", "origin", "/srv/git/app")
        self.assertNotEqual(self.errors(), [])

    def test_human_trailers_pass(self):
        trailers = "Co-authored-by: Claude Dupont <claude@dupont.example>"
        trailers += "\nSigned-off-by: Sam Lee <sam@example.com>"
        self.commit("Add x\n\n" + trailers)
        self.assertEqual(self.errors(), [])

    def test_agent_author_fails_when_the_owner_commits(self):
        for agent in AGENTS:
            with self.subTest(agent=agent):
                self.commit("Add x", author=agent)
                self.assertTrue(any("AI agent" in error for error in self.errors()))
                git(self.root, "update-ref", "-d", "HEAD")

    def test_human_committer_fails_in_the_project_clone(self):
        self.commit("Add x", author=SAM, committer=SAM)
        self.assertTrue(any("committer" in error for error in self.errors()))

    def test_fork_pull_request_skips_the_committer_rule(self):
        self.commit("Add x", author=SAM, committer=SAM)
        os.environ["COMMITS_FROM_FORK"] = "true"
        try:
            self.assertNotEqual(self.errors(), [])
            os.environ["GITHUB_ACTIONS"] = "true"
            self.assertEqual(self.errors(), [])
            self.commit("Add y", author=AGENTS[0], committer=SAM)
            self.assertNotEqual(self.errors(), [])
        finally:
            os.environ.pop("COMMITS_FROM_FORK")
            os.environ.pop("GITHUB_ACTIONS", None)

    def test_fork_clone_skips_the_committer_rule(self):
        self.project({}, github={"url": "https://github.com/owner/app"})
        self.commit("Add x", author=SAM, committer=SAM)
        git(self.root, "remote", "add", "origin", "git@github.com:owner/app.git")
        git(self.root, "update-ref", "refs/remotes/origin/main", "HEAD~0")
        self.assertNotEqual(self.errors(), [])
        git(self.root, "remote", "set-url", "origin", "https://github.com/sam/app.git")
        self.assertEqual(self.errors(), [])


class TrustedRules(Repo):
    def setUp(self):
        super().setUp()
        git(self.root, "add", "PROJECT.json")
        self.commit("Start")
        git(self.root, "update-ref", "refs/remotes/origin/main", "HEAD")
        git(self.root, "switch", "-q", "-c", "fix-x")

    def test_task_references_on_the_base_are_exempt(self):
        git(self.root, "switch", "-q", "main")
        self.commit("Add y\n\nTask: 7")
        git(self.root, "update-ref", "refs/remotes/origin/main", "HEAD")
        git(self.root, "switch", "-q", "-c", "fix-y")
        self.assertEqual(self.errors(), [])
        self.commit("Add z\n\nTask: 8")
        errors = self.errors()
        self.assertEqual(
            len([error for error in errors if "task reference" in error]), 1
        )

    def test_tag_cannot_replace_the_base(self):
        self.commit("Add z\n\nTask: 8")
        git(self.root, "tag", "origin/main", "HEAD")
        self.assertNotEqual(self.errors(), [])

    def test_renamed_branch_with_a_task_fails(self):
        self.project({}, board={"key": "KEY"})
        self.assertEqual(commits.branch_task_errors(self.root), [])
        git(self.root, "branch", "-m", "fix-key-12")
        self.assertNotEqual(commits.branch_task_errors(self.root), [])

    def test_branch_cannot_exempt_its_own_commits(self):
        bad = self.commit("Add x\n\nCo-Authored-By: Claude <noreply@anthropic.com>")
        self.project({"since": bad})
        git(self.root, "add", "PROJECT.json")
        self.commit("Skip the check")
        self.assertNotEqual(self.errors(), [])

    def test_branch_cannot_change_the_owner(self):
        agent = ("Agent", "agent@example.com")
        project = json.loads((self.root / "PROJECT.json").read_text())
        project["owner"] = {"name": agent[0], "email": agent[1]}
        (self.root / "PROJECT.json").write_text(json.dumps(project))
        git(self.root, "add", "PROJECT.json")
        self.commit("Take over", author=agent, committer=agent)
        self.assertNotEqual(self.errors(), [])

    def test_branch_cannot_pick_its_base(self):
        bad = self.commit("Add x\n\nCo-Authored-By: Claude <noreply@anthropic.com>")
        project = json.loads((self.root / "PROJECT.json").read_text())
        project["github"] = {"default_branch": "fix-x"}
        project["quality"] = {"commits": {"since": bad}}
        (self.root / "PROJECT.json").write_text(json.dumps(project))
        git(self.root, "add", "PROJECT.json")
        self.commit("Point the check at this branch")
        git(self.root, "update-ref", "refs/remotes/origin/fix-x", "HEAD")
        self.assertNotEqual(self.errors(), [])

    def remote(self, path):
        git(self.root, "update-ref", "-d", "refs/remotes/origin/main")
        git(self.root, "remote", "add", "origin", str(path))

    def test_empty_remote_has_no_base(self):
        empty = self.root / "empty.git"
        git(self.root, "init", "-q", "--bare", str(empty))
        self.remote(empty)
        self.assertIsNone(commits.trusted.base_ref(self.root))
        self.assertEqual(self.errors(), [])

    def test_remote_with_heads_but_no_local_base_is_an_error(self):
        filled = self.root / "filled.git"
        git(self.root, "init", "-q", "--bare", str(filled))
        git(self.root, "push", "-q", str(filled), "main")
        self.remote(filled)
        with self.assertRaises(ValueError):
            self.errors()

    def test_unreachable_remote_is_an_error(self):
        self.remote(self.root / "missing.git")
        with self.assertRaises(ValueError):
            self.errors()

    def test_since_on_main_is_honored(self):
        git(self.root, "switch", "-q", "main")
        old = self.commit("Old\n\nCo-Authored-By: Claude <noreply@anthropic.com>")
        git(self.root, "update-ref", "refs/remotes/origin/main", "HEAD")
        git(self.root, "switch", "-q", "fix-x")
        git(self.root, "rebase", "-q", "main")
        self.project({"since": old})
        git(self.root, "add", "PROJECT.json")
        self.commit("Start checking after the old commit")
        self.assertEqual(self.errors(), [])


class Message(Repo):
    def write(self, text):
        path = self.root / "MSG"
        path.write_text(text)
        return path

    def test_clean_message_with_signing_passes(self):
        git(self.root, "config", "commit.gpgsign", "true")
        self.assertEqual(
            commits.check_message(self.root, self.write("Add a parser\n")), []
        )

    def test_trailer_in_message_fails(self):
        git(self.root, "config", "commit.gpgsign", "true")
        text = "Add a parser\n\nCo-authored-by: Claude <noreply@anthropic.com>\n"
        self.assertNotEqual(commits.check_message(self.root, self.write(text)), [])

    def test_task_reference_in_message_fails(self):
        git(self.root, "config", "commit.gpgsign", "true")
        self.project({}, board={"key": "KEY"})
        for text in ("Add a parser\n\nTask: 12\n", "Add a parser for KEY-12\n"):
            with self.subTest(text=text):
                errors = commits.check_message(self.root, self.write(text))
                self.assertTrue(any("task reference" in error for error in errors))

    def test_git_comment_lines_are_ignored(self):
        git(self.root, "config", "commit.gpgsign", "true")
        text = "Add a parser\n# Co-authored-by: shown by the editor only\n"
        self.assertEqual(commits.check_message(self.root, self.write(text)), [])

    def test_unsigned_commit_fails(self):
        errors = commits.check_message(self.root, self.write("Add a parser\n"))
        self.assertTrue(any("sign" in error for error in errors))

    def test_wrong_identity_fails(self):
        git(self.root, "config", "commit.gpgsign", "true")
        git(self.root, "config", "user.email", "agent@example.com")
        errors = commits.check_message(self.root, self.write("Add a parser\n"))
        self.assertTrue(any("committer" in error for error in errors))

    def branch_errors(self, name):
        git(self.root, "switch", "-q", "-c", name)
        errors = commits.check_message(self.root, self.write("Add a parser\n"))
        return [error for error in errors if "branch" in error]

    def test_branch_names_follow_the_format(self):
        git(self.root, "config", "commit.gpgsign", "true")
        git(
            self.root,
            "-c",
            "commit.gpgsign=false",
            "commit",
            "-q",
            "--allow-empty",
            "-m",
            "Start",
        )
        self.project({}, board={"key": "KEY"})
        for name in (
            "Feature_Parser",
            "parser",
            "key-12-add-parser",
            "fix-key-12-parser",
        ):
            with self.subTest(name=name):
                self.assertNotEqual(self.branch_errors(name), [])
        for name in ("feat-add-parser", "fix-typo", "docs-readme", "fix-http-2"):
            with self.subTest(name=name):
                self.assertEqual(self.branch_errors(name), [])

    def test_default_branch_takes_only_the_first_commit(self):
        git(self.root, "config", "commit.gpgsign", "true")
        first = commits.check_message(self.root, self.write("Start\n"))
        self.assertEqual(first, [])
        git(
            self.root,
            "-c",
            "commit.gpgsign=false",
            "commit",
            "-q",
            "--allow-empty",
            "-m",
            "Start",
        )
        second = commits.check_message(self.root, self.write("Add a parser\n"))
        self.assertTrue(any("branch" in error for error in second))

    def test_default_branch_name_comes_from_the_project(self):
        self.project({}, github={"default_branch": "trunk"})
        git(self.root, "config", "commit.gpgsign", "true")
        git(self.root, "symbolic-ref", "HEAD", "refs/heads/trunk")
        first = commits.check_message(self.root, self.write("Start\n"))
        self.assertEqual(first, [])
        git(
            self.root,
            "-c",
            "commit.gpgsign=false",
            "commit",
            "-q",
            "--allow-empty",
            "-m",
            "Start",
        )
        second = commits.check_message(self.root, self.write("Add a parser\n"))
        self.assertTrue(any("not on trunk" in error for error in second))

    def test_contributor_clone_checks_only_for_agents(self):
        self.project({}, github={"url": "https://github.com/owner/app"})
        git(self.root, "commit", "-q", "--allow-empty", "-m", "Start")
        git(self.root, "update-ref", "refs/remotes/origin/main", "HEAD")
        git(self.root, "remote", "add", "origin", "https://github.com/sam/app.git")
        git(self.root, "config", "user.name", "Sam Lee")
        git(self.root, "config", "user.email", "sam@example.com")
        self.assertEqual(commits.check_message(self.root, self.write("Add x\n")), [])
        trailer = "Add x\n\nCo-authored-by: Claude <noreply@anthropic.com>\n"
        self.assertNotEqual(commits.check_message(self.root, self.write(trailer)), [])


class Encoding(Repo):
    def setUp(self):
        super().setUp()
        (self.root / "tools").mkdir()
        for name in ("check-commits.py", "trusted.py"):
            shutil.copy(TOOLS / name, self.root / "tools" / name)

    def run_in_ascii_locale(self, *args):
        env = {
            **os.environ,
            "LC_ALL": "C",
            "LANG": "C",
            "PYTHONUTF8": "0",
            "PYTHONCOERCECLOCALE": "0",
        }
        return subprocess.run(
            [sys.executable, "tools/check-commits.py", *args],
            cwd=self.root,
            env=env,
            check=False,
            capture_output=True,
        )

    def test_owner_with_a_non_ascii_name_passes_in_any_locale(self):
        owner = ("Zoë Ünal", OWNER[1])
        project = {"owner": {"name": owner[0], "email": owner[1]}}
        text = json.dumps(project, ensure_ascii=False)
        (self.root / "PROJECT.json").write_text(text, encoding="utf-8")
        self.commit("Start", author=owner, committer=owner)
        result = self.run_in_ascii_locale()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_attribution_is_found_in_any_locale(self):
        robot = "Start\n\n\U0001f916 Generated with [Claude Code](https://claude.com/claude-code)\n"
        message = self.root / ".git" / "MESSAGE"
        message.write_text(robot, encoding="utf-8")
        self.commit(robot)
        for args in ((), ("--message", str(message))):
            with self.subTest(args=args):
                result = self.run_in_ascii_locale(*args)
                self.assertIn(b"attribution: ", result.stderr)


@unittest.skipUnless(shutil.which("ssh-keygen"), "ssh-keygen is not installed")
class Signatures(Repo):
    def setUp(self):
        super().setUp()
        key = self.root / ".key"
        subprocess.run(
            ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True
        )
        signers = self.root / ".signers"
        signers.write_text(OWNER[1] + " " + key.with_suffix(".pub").read_text())
        (self.root / ".git" / "info" / "exclude").write_text(".key*\n.signers\n")
        git(self.root, "config", "gpg.format", "ssh")
        git(self.root, "config", "user.signingkey", str(key))
        git(self.root, "config", "gpg.ssh.allowedSignersFile", str(signers))

    def test_signed_commit_passes(self):
        git(self.root, "commit", "-q", "-S", "--allow-empty", "-m", "Start")
        self.assertEqual(self.errors(), [])

    def test_unsigned_commit_fails(self):
        self.commit("Start")
        self.assertTrue(any("signature" in error for error in self.errors()))


if __name__ == "__main__":
    unittest.main()
