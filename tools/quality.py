import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import trusted

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = {
    "spec",
    "secrets",
    "format",
    "source-comments",
    "lint",
    "markdown",
    "unused",
    "test",
    "commits",
    "verify",
}
CHECK_FILES = (
    ":(glob)tools/*.py",
    ":(glob)tools/*/__init__.py",
    "tools/tests",
    ".claude/settings.json",
    ".github/workflows",
    ".github/rulesets",
    ".pre-commit-config.yaml",
    ".gitleaks.toml",
    ":(glob).markdownlint*",
    ":(glob)**/mypy.ini",
    ":(glob)**/*ruff.toml",
    ":(glob)**/eslint.config.*",
    ":(glob)**/biome.json*",
    ":(glob)**/knip.json*",
    ":(glob)**/tsconfig*.json",
    ":(glob)**/.prettierignore",
    ":(glob)**/bunfig.toml",
)
CHANGED = "--changed-checks"
HOOKS = ("pre-commit", "pre-push", "commit-msg")
BRANCH = re.compile(r"[A-Za-z0-9][\w./-]*")


def load_project():
    project = json.loads((ROOT / "PROJECT.json").read_text(encoding="utf-8"))
    checks = project["quality"]["checks"]
    names = [check["id"] for check in checks]
    required = REQUIRED | set(project["quality"].get("required", []))
    if len(set(names)) != len(names) or not required.issubset(names):
        raise ValueError("Configure each required quality check once.")
    for check in checks:
        command(check["argv"])
        variables(check.get("env", {}))
    for argv in project["commands"].values():
        command(argv)
    version = project["quality"]["pre_commit_version"]
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("Set an exact pre-commit version.")
    return project


def command(argv):
    if (
        not isinstance(argv, list)
        or not argv
        or any(not isinstance(x, str) or not x for x in argv)
    ):
        raise ValueError("Use a nonempty argument array for each command.")
    return argv


def variables(env):
    if not isinstance(env, dict) or any(
        not isinstance(name, str) or not name or not isinstance(value, str)
        for name, value in env.items()
    ):
        raise ValueError("Give the env of a check as an object of text values.")
    return env


def resolve(argv, path=None):
    name = argv[0]
    found = None if os.path.dirname(name) else shutil.which(name, path=path)
    return [found or name, *argv[1:]]


def run(argv, env=None):
    extra = variables(env or {})
    merged = {**os.environ, **extra} if extra else None
    search = merged.get("PATH") if merged else None
    return subprocess.run(
        resolve(command(argv), search), check=False, cwd=ROOT, env=merged
    ).returncode


def hooks_install(project):
    git_root = git_output("rev-parse", "--show-toplevel")
    if Path(git_root).resolve() != ROOT:
        raise ValueError("Initialize Git in this project before installing hooks.")
    version = project["quality"]["pre_commit_version"]
    argv = [
        "uvx",
        "--from",
        "pre-commit==" + version,
        "pre-commit",
        "install",
        "--install-hooks",
    ]
    argv += [part for hook in HOOKS for part in ("--hook-type", hook)]
    result = run(argv)
    if result:
        return result
    for hook in HOOKS:
        path = git_output("rev-parse", "--git-path", "hooks/" + hook)
        target = Path(path) if Path(path).is_absolute() else ROOT / path
        if not target.is_file() or not os.access(target, os.X_OK):
            raise ValueError("The required Git hook is absent or cannot run: " + hook)
    return 0


def git_output(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, encoding="utf-8").strip()


def checks_by_id(project):
    checks = (project or {}).get("quality", {}).get("checks", [])
    return {check["id"]: check for check in checks}


def selected_checks(project):
    mine = checks_by_id(project)
    main = checks_by_id(trusted.trusted_project(ROOT))
    return [*mine.values(), *(main[name] for name in main if name not in mine)]


def gates(ref):
    project = json.loads(git_output("show", ref + ":PROJECT.json"))
    quality = project.get("quality", {})
    package = "package.json"
    listed = git_output("ls-tree", "--name-only", ref, "--", package)
    scripts = json.loads(git_output("show", ref + ":" + package)) if listed else {}
    return {
        **checks_by_id(project),
        **{"quality." + key: quality[key] for key in quality if key != "checks"},
        "commands.test": project.get("commands", {}).get("test"),
        package + " scripts": scripts.get("scripts"),
    }


def changed_files(before, after, kinds, *names):
    changed = ["diff", "--name-only", "--no-renames", "--diff-filter=" + kinds]
    return git_output(*changed, before, after, "--", *names).splitlines()


def weakened(main, branch):
    before, after = "origin/" + main, "origin/" + branch
    old, new = gates(before), gates(after)
    return [
        *(name for name in old if new.get(name) != old[name]),
        *(name for name in new if name.startswith("quality.") and name not in old),
        *changed_files(before, after, "AMDT", *CHECK_FILES),
        *changed_files(before, after, "MDT", "tests/acceptance"),
    ]


def merge(project, branch, approved):
    main = project.get("github", {}).get("default_branch") or "main"
    if not BRANCH.fullmatch(branch) or branch == main:
        raise ValueError("Name the task branch to merge.")
    if git_output("status", "--porcelain"):
        raise ValueError("Commit or remove the changes before a merge.")
    if git_output("branch", "--show-current") != main:
        raise ValueError("Switch to " + main + " before a merge.")
    if run(["git", "fetch", "--prune", "origin"]):
        return 1
    if run(["git", "rev-parse", "-q", "--verify", "origin/" + branch + "^{commit}"]):
        raise ValueError("origin/" + branch + " does not exist.")
    ends = ["origin/" + main, "origin/" + branch]
    if run(["git", "merge-base", "--is-ancestor", *ends]):
        raise ValueError("Rebase " + branch + " on origin/" + main + ", then push it.")
    changes = [] if approved else weakened(main, branch)
    if changes:
        raise ValueError(
            "The branch changes these checks or check files: "
            + ", ".join(changes)
            + ". Ask the owner. After a yes, add "
            + CHANGED
            + "."
        )
    start = git_output("rev-parse", "HEAD")
    steps = [
        ["git", "merge", "--ff-only", "origin/" + main],
        ["git", "merge", "--ff-only", "origin/" + branch],
        [sys.executable, str(ROOT / "tools" / "check-commits.py")],
        ["git", "push", "origin", main],
    ]
    for argv in steps:
        if run(argv):
            run(["git", "reset", "-q", "--keep", start])
            print(
                "Merge stopped. " + main + " is back at " + start[:12] + ".",
                file=sys.stderr,
            )
            return 1
    return 0


def main():
    project = load_project()
    arguments = sys.argv[1:]
    if arguments[:1] == ["merge"] and arguments[2:] in ([], [CHANGED]):
        return merge(project, "".join(arguments[1:2]), CHANGED in arguments)
    action = arguments[0] if len(arguments) == 1 else ""
    if action == "hooks-install":
        return hooks_install(project)
    if action == "check":
        for check in selected_checks(project):
            print("Check: " + check["id"], flush=True)
            result = run(check["argv"], check.get("env"))
            if result:
                return result
        return 0
    if action in project["commands"]:
        return run(project["commands"][action])
    raise ValueError(
        "Choose check, hooks-install, merge BRANCH ["
        + CHANGED
        + "], or a command from PROJECT.json."
    )


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (
        ValueError,
        KeyError,
        OSError,
        json.JSONDecodeError,
        subprocess.CalledProcessError,
    ) as error:
        print("Project check failed: " + str(error), file=sys.stderr)
        sys.exit(1)
