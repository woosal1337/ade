import hashlib
import importlib.util
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tokenize
from collections import Counter
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
CHECKER = Path(__file__).with_name("check-source-comments.py")
COMMITS = Path(__file__).with_name("check-commits.py")
GITHUB_MERGE = re.compile(
    r"\bgh\b[^|;&\n]*\bpr\s+merge\b|pulls/[^/\s]+/merge\b"
    r"|mergePullRequest|enablePullRequestAutoMerge"
)
STATUS_FORGERY = re.compile(r"\bgh\s+api\b[^|;&\n]*/(?:statuses|check-runs)\b")
WRITE_FLAGS = re.compile(
    r"(?:-X|--method)\s*=?\s*(?:POST|PATCH|PUT)\b|\s-[fF]\s|--(?:raw-)?field\b|--input\b"
)
HOOKS_PATH = re.compile(r"(?i)core\.hookspath|COMMITS_FROM_FORK")
PUBLISHING = re.compile(
    r"\bgit\b[^|;&\n]*\b(?:commit|tag|notes)\b|\bgh\b[^|;&\n]*\b(?:pr|issue|release|api)\b"
)
NAMING = re.compile(r"\bgit\b[^|;&\n]*\b(?:push|branch|switch|checkout)\b")
MESSAGE_FLAGS = {"-m", "--message", "-t", "--title", "-b", "--body", "--notes"}
FILE_FLAGS = {"--file", "--body-file", "--notes-file", "--input"}
FIELD_FLAGS = {"-f", "-F", "--field", "--raw-field", *FILE_FLAGS}
PROTECTED = {"main", "master"}
HEREDOC = re.compile(r"<<-?\s*[\"']?(\w+)[\"']?[^\n]*\n.*?\n\s*\1\b", re.DOTALL)
BYPASS_MESSAGE = (
    "Do not bypass the Git hooks. Fix what they report, or stop and tell the user."
)
FORCE_MESSAGE = (
    "Do not force push. Use --force-with-lease, and only on your own branch."
)
MERGE_MESSAGE = (
    "Do not merge with GitHub: it makes GitHub the committer. "
    "Merge only when the user asks, with python3 tools/quality.py merge <branch>."
)
ATTRIBUTION_MESSAGE = (
    "Do not add co-author trailers, 'Generated with' lines, or any attribution. "
    "Commits and pull requests name only the owner."
)
TASK_MESSAGE = (
    "Do not write a task ID or a Task: line in a commit, a branch name, "
    "a tag, a pull request, an issue, or a release. Record the branch, the commit, "
    "and the pull request in the task. Run a task board command apart from "
    "a Git or GitHub command."
)
STATUS_MESSAGE = (
    "Do not set commit statuses or check runs by hand. Only CI reports the checks."
)
COMMENT_MESSAGE = (
    "Do not write comments in code files. Explain with names, types, small functions, "
    "tests, or docs. Remove these new comments:"
)
STOP_MESSAGE = (
    "The project checks fail on the current changes. Fix them before you finish, "
    "or tell the user why they cannot pass. Report a failure outside this task instead of fixing it."
)


def git(cwd, *args):
    return subprocess.run(
        ["git", "-C", str(cwd), *args],
        check=False,
        capture_output=True,
        encoding="utf-8",
    )


def branch(cwd):
    return git(cwd, "symbolic-ref", "--short", "-q", "HEAD").stdout.strip()


def exists(cwd, ref):
    return git(cwd, "rev-parse", "-q", "--verify", ref).returncode == 0


def segments(command):
    for part in re.split(r"&&|\|\||[;|\n]", command):
        try:
            words = shlex.split(part)
        except ValueError:
            words = part.split()
        while words and re.fullmatch(r"[A-Za-z_]\w*=\S*", words[0]):
            words = words[1:]
        if words:
            yield words


def git_call(words, cwd):
    if Path(words[0]).name != "git":
        return None
    args = list(words[1:])
    while args and args[0].startswith("-"):
        option = args.pop(0)
        if option in ("-C", "-c") and args:
            value = args.pop(0)
            if option == "-C":
                cwd = Path(cwd, os.path.expanduser(value))
    if not args:
        return None
    return args[0], args[1:], cwd


def commit_problem(args, cwd):
    if any(
        arg == "--no-verify" or re.fullmatch(r"-[a-zA-Z]*n[a-zA-Z]*", arg)
        for arg in args
    ):
        return BYPASS_MESSAGE
    current = branch(cwd)
    if current in PROTECTED and exists(cwd, "HEAD"):
        return (
            "Do not commit on "
            + current
            + ". Create a branch: git switch -c <type>-<slug>."
        )
    return None


def push_problem(args, cwd):
    if "--no-verify" in args:
        return BYPASS_MESSAGE
    if any(
        arg in ("--force", "--mirror") or re.fullmatch(r"-[a-zA-Z]*f[a-zA-Z]*", arg)
        for arg in args
    ):
        return FORCE_MESSAGE
    names = [arg for arg in args if not arg.startswith("-")]
    if any(name.startswith("+") for name in names[1:]):
        return FORCE_MESSAGE
    remote = names[0] if names else "origin"
    current = branch(cwd)
    for target in [name.split(":")[-1] for name in names[1:]] or [current]:
        target = current if target == "HEAD" else target.removeprefix("refs/heads/")
        if target in PROTECTED and exists(cwd, "refs/remotes/" + remote + "/" + target):
            return (
                "Do not push to " + target + ". Push a branch and open a pull request."
            )
    return None


def field_text(flag, value, cwd):
    named = flag in FILE_FLAGS or (flag in ("-F", "--field") and "=" not in value)
    text = value if named or "=" not in value else value.partition("=")[2]
    if named or text.startswith("@"):
        path = Path(cwd, os.path.expanduser(text.removeprefix("@")))
        if not path.is_file():
            return ""
        return path.read_text(encoding="utf-8", errors="replace")
    return text


def published_texts(command, cwd):
    try:
        words = shlex.split(command)
    except ValueError:
        return [command]
    texts = []
    for index, word in enumerate(words):
        flag, joined, inline = word.partition("=")
        following = words[index + 1] if index + 1 < len(words) else ""
        value = inline if joined else following
        if flag in MESSAGE_FLAGS:
            texts.append(value)
        elif flag in FIELD_FLAGS:
            texts.append(field_text(flag, value, cwd))
        elif re.fullmatch(r"-m.+", word):
            texts.append(word[2:])
    return texts


def bash_problem(command, cwd):
    if GITHUB_MERGE.search(command):
        return MERGE_MESSAGE
    if STATUS_FORGERY.search(command) and WRITE_FLAGS.search(command):
        return STATUS_MESSAGE
    if HOOKS_PATH.search(command) and re.search(r"\bgit\b", command):
        return BYPASS_MESSAGE
    publishing = PUBLISHING.search(command)
    if (publishing or NAMING.search(command)) and COMMITS.is_file():
        checker = load_tool(COMMITS, "check_commits")
        texts = published_texts(command, cwd) if publishing else []
        if any(checker.attribution("\n" + text) for text in texts):
            return ATTRIBUTION_MESSAGE
        if checker.published_task(PROJECT, texts, command):
            return TASK_MESSAGE
    text = HEREDOC.sub("", command)
    for words in segments(text):
        if words[0] == "cd" and len(words) > 1:
            cwd = Path(cwd, os.path.expanduser(words[1]))
            continue
        call = git_call(words, cwd)
        if call is None:
            continue
        name, args, where = call
        if name == "commit":
            problem = commit_problem(args, where)
        elif name == "push":
            problem = push_problem(args, where)
        else:
            problem = None
        if problem:
            return problem
    return None


def load_tool(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def edited(tool, data, before):
    if tool == "Write":
        return data.get("content")
    text = before
    edits = (data.get("edits") or []) if tool == "MultiEdit" else [data]
    for edit in edits:
        old, new = edit.get("old_string") or "", edit.get("new_string") or ""
        if not old and not text:
            text = new
            continue
        if not old or old not in text:
            return None
        text = (
            text.replace(old, new)
            if edit.get("replace_all")
            else text.replace(old, new, 1)
        )
    return text


def comment_problem(tool, data, root):
    if tool not in ("Write", "Edit", "MultiEdit") or not CHECKER.is_file():
        return None
    path = Path(os.path.expanduser(str(data.get("file_path") or "")))
    path = path if path.is_absolute() else Path(root, path)
    try:
        name = path.resolve().relative_to(Path(root).resolve()).as_posix()
    except ValueError:
        return None
    checker = load_tool(CHECKER, "check_source_comments")
    try:
        directives, exclude = checker.load_exceptions(root)
    except ValueError:
        directives, exclude = [], []
    unknown = checker.language(name) is None and Path(name).suffix
    if checker.exempt(name, exclude) or unknown:
        return None
    if git(root, "check-ignore", "-q", "--no-index", name).returncode == 0:
        return None
    try:
        before = path.read_text(encoding="utf-8-sig") if path.is_file() else ""
        after = edited(tool, data, before)
        if after is None:
            return None
        existing = checker.comments(name, before, directives) if before.strip() else []
        old = Counter(text for _, text in existing)
        added = []
        for line, text in checker.comments(name, after, directives):
            if old[text]:
                old[text] -= 1
            else:
                added.append("line " + str(line) + ": " + text.splitlines()[0])
    except (UnicodeDecodeError, SyntaxError, ValueError, tokenize.TokenError):
        return None
    return COMMENT_MESSAGE + "\n" + "\n".join(added) if added else None


def guard(payload):
    tool = payload.get("tool_name", "")
    data = payload.get("tool_input") or {}
    cwd = payload.get("cwd") or os.getcwd()
    if tool == "Bash":
        return bash_problem(str(data.get("command", "")), cwd)
    return comment_problem(tool, data, PROJECT)


def fingerprint(root):
    status = git(root, "status", "--porcelain=v1", "-uall")
    if status.returncode or not status.stdout.strip():
        return None
    digest = hashlib.sha256(status.stdout.encode())
    for args in (["diff", "--binary"], ["diff", "--cached", "--binary"]):
        digest.update(
            subprocess.run(
                ["git", "-C", str(root), *args], check=False, capture_output=True
            ).stdout
        )
    listed = subprocess.run(
        ["git", "-C", str(root), "ls-files", "-o", "--exclude-standard", "-z"],
        check=False,
        capture_output=True,
    ).stdout
    for name in filter(None, listed.split(b"\0")):
        path = Path(root, os.fsdecode(name))
        if path.is_file():
            digest.update(name + path.read_bytes())
    return digest.hexdigest()


def stop(root):
    if (
        not (root / "PROJECT.json").is_file()
        or not (root / "tools" / "quality.py").is_file()
    ):
        return None
    mark = fingerprint(root)
    if mark is None:
        return None
    state = Path(
        root, git(root, "rev-parse", "--git-path", "agent-check.json").stdout.strip()
    )
    try:
        if json.loads(state.read_text()).get("fingerprint") == mark:
            return None
    except (OSError, ValueError):
        pass
    result = subprocess.run(
        [sys.executable, str(root / "tools" / "quality.py"), "check"],
        check=False,
        cwd=root,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    )
    state.write_text(
        json.dumps({"fingerprint": mark, "passed": result.returncode == 0})
    )
    if result.returncode == 0:
        return None
    output = (result.stdout + result.stderr).strip().splitlines()[-40:]
    return STOP_MESSAGE + "\n" + "\n".join(output)


def session(root):
    if git(root, "rev-parse", "--git-dir").returncode:
        return None
    notes = []
    hooks = [
        git(root, "rev-parse", "--git-path", "hooks/" + name).stdout.strip()
        for name in ("pre-commit", "pre-push", "commit-msg")
    ]
    if not all(Path(root, hook).is_file() for hook in hooks):
        notes.append(
            "Git hooks are not installed in this clone. Run: python3 tools/quality.py hooks-install"
        )
    if not shutil.which("gitleaks"):
        notes.append("The secrets checks need gitleaks. Run: brew install gitleaks")
    try:
        project = json.loads((root / "PROJECT.json").read_text(encoding="utf-8"))
        version = project["spec"]["version"]
    except (OSError, ValueError, KeyError, TypeError):
        version = None
    if version:
        found = shutil.which("openspec")
        installed = (
            subprocess.run(
                [found, "--version"], check=False, capture_output=True, text=True
            ).stdout.strip()
            if found
            else ""
        )
        if installed != version:
            notes.append(
                "The OpenSpec skills need openspec CLI "
                + version
                + " (found: "
                + (installed or "none")
                + "). Run: npm install -g @fission-ai/openspec@"
                + version
            )
    return "\n".join(notes) or None


def main():
    action = sys.argv[1] if len(sys.argv) == 2 else ""
    payload = json.loads(sys.stdin.buffer.read() or b"{}")
    root = Path(
        os.environ.get("CLAUDE_PROJECT_DIR") or payload.get("cwd") or os.getcwd()
    )
    if action == "session":
        message = session(root)
        if message:
            print(message)
        return 0
    if action == "guard":
        message = guard(payload)
    elif action == "stop":
        message = stop(root)
    else:
        raise ValueError("Choose guard, stop, or session.")
    if message:
        print(message, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
