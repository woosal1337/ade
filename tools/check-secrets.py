import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import trusted

ROOT = Path(__file__).resolve().parents[1]
RULES = ".gitleaks.toml"
SCAN = ["gitleaks", "git", "--redact", "--no-banner", "--ignore-gitleaks-allow"]
SCOPES = (["--pre-commit", "--staged"], ["--log-opts=HEAD"])
SIZE_LIMIT = 2_000_000
TASK_HELP = "Keep task IDs on the task board. Read docs/quality.md."
NO_KEY = "PROJECT.json names no board key. Task IDs are not checked."


def trusted_rules(root, folder):
    base = trusted.base_ref(root)
    shown = trusted.git(root, "show", base + ":" + RULES) if base else None
    if shown is None or shown.returncode:
        return Path(root, RULES)
    path = Path(folder, RULES)
    path.write_text(shown.stdout, encoding="utf-8")
    return path


def task_files(root):
    pattern = trusted.task_pattern(root)
    found = []
    for name in trusted.paths(root):
        path = Path(root, name)
        if pattern.search(name):
            found.append(name)
        if path.is_symlink():
            found += [name] if pattern.search(os.readlink(path)) else []
            continue
        if not path.is_file() or path.stat().st_size > SIZE_LIMIT:
            continue
        lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
        found += [
            name + ":" + str(at)
            for at, line in enumerate(lines, 1)
            if pattern.search(line)
        ]
    return found


def main():
    if not shutil.which("gitleaks"):
        raise ValueError("Install gitleaks: brew install gitleaks")
    with tempfile.TemporaryDirectory() as folder:
        config = ["--config", str(trusted_rules(ROOT, folder))]
        for scope in SCOPES:
            found = subprocess.run([*SCAN, *config, *scope], cwd=ROOT, check=False)
            if found.returncode:
                return found.returncode
    if not trusted.board_key(ROOT):
        print(NO_KEY)
    places = task_files(ROOT)
    for place in places:
        print("Task reference: " + place, file=sys.stderr)
    if places:
        print(TASK_HELP, file=sys.stderr)
    return 1 if places else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        print("Secret scan failed: " + str(error), file=sys.stderr)
        sys.exit(1)
