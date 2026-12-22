import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
SPEC = importlib.util.spec_from_file_location("quality", TOOLS / "quality.py")
quality = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(quality)

PROBE = "QUALITY_RUN_PROBE"
CHECK_ENV = "import os, sys; sys.exit(os.environ.get('" + PROBE + "') != '1')"
ASCII_LOCALE = {
    "LC_ALL": "C",
    "LANG": "C",
    "PYTHONUTF8": "0",
    "PYTHONCOERCECLOCALE": "0",
}


def project(checks, **extra):
    return {
        "commands": {},
        "quality": {"pre_commit_version": "4.6.2", "checks": checks},
        **extra,
    }


def required_checks():
    return [{"id": name, "argv": ["x"]} for name in sorted(quality.REQUIRED)]


class Run(unittest.TestCase):
    def test_command_is_found_on_the_path(self):
        found = str(Path("bin", "npx.cmd"))
        which = mock.patch.object(quality.shutil, "which", return_value=found)
        with which, mock.patch.object(quality.subprocess, "run") as run:
            run.return_value.returncode = 0
            quality.run(["npx", "-y", "tool"])
        self.assertEqual(run.call_args.args[0], [found, "-y", "tool"])

    def test_command_is_found_on_the_path_of_the_check(self):
        search = mock.patch.object(quality.shutil, "which", return_value=None)
        with search as which, mock.patch.object(quality.subprocess, "run") as run:
            run.return_value.returncode = 0
            quality.run(["tool"], {"PATH": "only-here"})
        which.assert_called_once_with("tool", path="only-here")

    def test_command_with_a_folder_is_not_searched(self):
        search = mock.patch.object(quality.shutil, "which")
        with search as which, mock.patch.object(quality.subprocess, "run") as run:
            run.return_value.returncode = 0
            quality.run(["./gradlew", "check"])
        which.assert_not_called()
        self.assertEqual(run.call_args.args[0], ["./gradlew", "check"])

    def test_check_env_reaches_the_command(self):
        argv = [sys.executable, "-c", CHECK_ENV]
        with mock.patch.dict(os.environ):
            os.environ.pop(PROBE, None)
            self.assertEqual(quality.run(argv, {PROBE: "1"}), 0)
            self.assertNotEqual(quality.run(argv), 0)

    def test_env_with_a_number_is_refused(self):
        with self.assertRaises(ValueError):
            quality.run([sys.executable, "-c", "pass"], {PROBE: 1})


class Project(unittest.TestCase):
    def test_project_checks_need_no_env_program(self):
        checks = quality.load_project()["quality"]["checks"]
        found = [
            check["id"] for check in checks if Path(check["argv"][0]).name == "env"
        ]
        self.assertEqual(found, [])

    def test_project_with_a_list_as_env_is_refused(self):
        checks = required_checks()
        checks[0]["env"] = [PROBE + "=1"]
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "PROJECT.json").write_text(json.dumps(project(checks)))
            root = mock.patch.object(quality, "ROOT", Path(folder))
            with root, self.assertRaises(ValueError):
                quality.load_project()

    def test_project_is_read_as_utf8_in_any_locale(self):
        owner = {"name": "Zoë Ünal", "email": "owner@example.com"}
        commands = {"probe": [sys.executable, "-c", "pass"]}
        text = json.dumps(
            project(required_checks(), owner=owner) | {"commands": commands},
            ensure_ascii=False,
        )
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "tools").mkdir()
            for name in ("quality.py", "trusted.py"):
                shutil.copy(TOOLS / name, Path(folder, "tools", name))
            Path(folder, "PROJECT.json").write_text(text, encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "tools/quality.py", "probe"],
                cwd=folder,
                env={**os.environ, **ASCII_LOCALE},
                check=False,
                capture_output=True,
            )
        self.assertEqual(result.returncode, 0, result.stderr)


class Selection(unittest.TestCase):
    def selected(self, mine, main):
        base = None if main is None else project(main)
        with mock.patch.object(quality.trusted, "trusted_project", return_value=base):
            return quality.selected_checks(project(mine))

    def test_removed_check_still_runs(self):
        lint, test = {"id": "lint", "argv": ["x"]}, {"id": "test", "argv": ["y"]}
        self.assertEqual(self.selected([lint], [test, lint]), [lint, test])

    def test_branch_can_add_and_change_a_check(self):
        old, new = {"id": "lint", "argv": ["x"]}, {"id": "lint", "argv": ["x", "-a"]}
        added = {"id": "size", "argv": ["z"]}
        self.assertEqual(self.selected([new, added], [old]), [new, added])

    def test_project_without_checks_on_main_uses_its_own(self):
        lint = {"id": "lint", "argv": ["x"]}
        self.assertEqual(self.selected([lint], None), [lint])
        with mock.patch.object(quality.trusted, "trusted_project", return_value={}):
            self.assertEqual(quality.selected_checks(project([lint])), [lint])


if __name__ == "__main__":
    unittest.main()
