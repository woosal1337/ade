import json
import os
import re
import subprocess
from pathlib import Path

BASES = tuple("refs/remotes/origin/" + name for name in ("main", "master", "HEAD"))


def git(root, *args):
    return subprocess.run(
        ["git", "-C", str(root), *args],
        check=False,
        capture_output=True,
        encoding="utf-8",
    )


def paths(root, *args):
    listed = subprocess.run(
        ["git", "-C", str(root), "ls-files", *args, "-z"],
        check=True,
        capture_output=True,
    ).stdout
    return [os.fsdecode(name) for name in listed.split(b"\0") if name]


def local_project(root):
    path = Path(root, "PROJECT.json")
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def base_ref(root):
    for ref in BASES:
        if git(root, "rev-parse", "-q", "--verify", ref + "^{commit}").returncode == 0:
            return ref
    if git(root, "remote", "get-url", "origin").returncode:
        return None
    heads = git(root, "ls-remote", "--heads", "origin")
    if heads.returncode == 0 and not heads.stdout.strip():
        return None
    raise ValueError("Cannot find the default branch of origin. Run: git fetch origin")


def trusted_project(root):
    ref = base_ref(root)
    if ref is None:
        return None
    shown = git(root, "show", ref + ":PROJECT.json")
    return json.loads(shown.stdout) if shown.returncode == 0 else None


def board_key(root):
    try:
        main = trusted_project(root)
    except ValueError:
        main = None
    for project in (main, local_project(root)):
        board = (project or {}).get("board")
        key = board.get("key") if isinstance(board, dict) else None
        if isinstance(key, str) and key.strip():
            return key.strip()
    return ""


def task_pattern(root, loose=False):
    key = board_key(root)
    if not key:
        return re.compile(r"(?!)")
    name = r"(?<![A-Za-z0-9.])" + re.escape(key.upper()) + r"-\d+(?![A-Za-z0-9])"
    slug = r"(?<![a-z0-9.])" + re.escape(key.lower()) + r"-\d+-[a-z]"
    return re.compile("(?i)" + name if loose else name + "|" + slug)
