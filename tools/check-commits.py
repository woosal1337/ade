import json
import os
import re
import subprocess
import sys
from pathlib import Path

import trusted

ROOT = Path(__file__).resolve().parents[1]
NAMED = "claude|codex|copilot|gemini|chatgpt|openai|anthropic|aider|devin|grok|windsurf|openhands"
BOTS = "copilot|claude|codex|cursor|devin|jules|sweep|openhands|gemini|amp"
AT_END = r"(?:cursor|amp|jules)(?:\s+(?:agent|ai|ide|code))?\W*$"
AGENT = r"\b(?:(?:" + NAMED + r")\b|" + AT_END + ")"
STRONG = re.compile(
    r"(?i)\b(?:claude code|codex|chatgpt|copilot|cursor agent|aider|openhands|windsurf"
    r"|devin ai|google jules|gemini cli|sweep ai)\b"
    r"|\bclaude[ -]?(?:\d[\d.]*[ -]?)?(?:opus|sonnet|haiku|fable)\b"
    r"|(?:" + BOTS + r")[\w-]*\[bot\]"
)
PRODUCT_ONLY = re.compile(r"(?i)cursor|gemini|grok")
FIRST_NAME = re.compile(r"(?i)claude|devin|jules|amp|oz")
AGENT_EMAIL = re.compile(
    r"(?i)\b(?:noreply|claude|codex|chatgpt)@(?:anthropic|openai)\.com\b|\bcursoragent@"
    r"|@aider\.chat\b|@ampcode\.com\b|\boz-agent@warp\.dev\b"
    r"|\+copilot@users\.noreply\.github\.com|(?:" + BOTS + r")[\w-]*\[bot\]@"
)
TRAILER = re.compile(r"(?im)^[a-z][\w-]*-(?:by|with|using)\s*:[ \t]*(.*)$")
PERSON = re.compile(r"^(.*?)\s*(?:<([^>]*)>)?\s*$")
AGENT_TRAILER = re.compile(
    r"(?im)^(?:claude|codex|cursor|amp|copilot|devin|gemini|aider|chatgpt)-[\w-]+\s*:"
)
CREDIT = re.compile(
    r"(?im)^\W*(?:generated|created|written|made|built|authored|assisted)"
    r"\s+(?:with|by|using|via|in)\b[^\n]*?" + AGENT
)
ROBOT = re.compile("\U0001f916")
SCISSORS = "# ------------------------ >8 ------------------------"
IDENTITY = re.compile(r"^(.*) <(.*)> \d+ [+-]\d{4}$")
REMOTE = re.compile(r"(?:https?://|ssh://|git@)")
SLUG = re.compile(r"[:/]([^/:]+/[^/]+?)(?:\.git)?/?$")
BRANCH = re.compile(r"(?:feat|fix|docs|chore|refactor|test)-[a-z0-9][a-z0-9-]*")
BRANCH_FORMAT = (
    "branch: name it feat-, fix-, docs-, chore-, refactor-, or test- "
    "with a slug, in lowercase"
)
BRANCH_TASK = "branch: name no task in a branch name"
TASK_LINE = re.compile(r"(?im)^task[ \t]*:[ \t]*\S.*$")
TASK = "task reference: "
SUBJECT_LIMIT = 72
NO_LIMIT = re.compile(r'(?:Revert|Reapply) "|Merge ')
ATTRIBUTION = "attribution: "
RELAXED = "Contribution mode: the committer and signature rules are skipped."


def is_agent(name, email):
    name, email = name.strip(), (email or "").strip()
    if AGENT_EMAIL.search(email) or STRONG.search(name) or PRODUCT_ONLY.fullmatch(name):
        return True
    return bool(FIRST_NAME.fullmatch(name)) and not email


def attribution(text):
    body = text.partition("\n")[2]
    found = [
        match.group().strip()
        for match in TRAILER.finditer(body)
        if is_agent(*PERSON.match(match.group(1)).groups())
    ]
    places = ((AGENT_TRAILER, body), (CREDIT, text), (ROBOT, text), (AGENT_EMAIL, text))
    matches = (pattern.search(where) for pattern, where in places)
    return found + [match.group().strip() for match in matches if match]


def task_rules(root):
    return (TASK_LINE, trusted.task_pattern(root))


def task_references(text, rules):
    matches = (rule.search(text) for rule in rules)
    return [match.group().strip() for match in matches if match]


def published_task(root, texts, command):
    loose = (TASK_LINE, trusted.task_pattern(root, loose=True))
    rules = task_rules(root)
    return bool(task_references(command, loose)) or any(
        task_references(text, rules) for text in texts
    )


def subject_errors(message):
    lines = message.split("\n")
    subject = lines[0]
    errors = []
    if len(subject) > SUBJECT_LIMIT and not NO_LIMIT.match(subject):
        errors.append("subject: use at most " + str(SUBJECT_LIMIT) + " characters")
    if not (subject[:1].isupper() or subject[:1].isdigit()):
        errors.append("subject: start with a capital letter")
    if subject.endswith("."):
        errors.append("subject: end without a period")
    if len(lines) > 1 and lines[1].strip():
        errors.append("subject: leave the second line empty")
    return errors


def git(root, *args):
    return subprocess.run(
        ["git", "-C", str(root), *args],
        check=False,
        capture_output=True,
        encoding="utf-8",
    )


def commits_since(project):
    return (project.get("quality") or {}).get("commits", {}).get("since") or ""


def slug(url):
    match = SLUG.search(url.strip())
    return (match.group(1) if match else url.strip()).lower()


def relaxed(root, project):
    fork = os.environ.get("COMMITS_FROM_FORK") == "true"
    if fork and os.environ.get("GITHUB_ACTIONS") == "true":
        return True
    origin = git(root, "remote", "get-url", "origin").stdout.strip()
    home = (project.get("github") or {}).get("url") or project.get("remote") or ""
    hosted = bool(REMOTE.match(origin)) and bool(home)
    return hosted and slug(origin) != slug(home)


def load_rules(root):
    local = trusted.local_project(root)
    base = trusted.base_ref(root)
    main = trusted.trusted_project(root)
    project = main or local
    owner = project.get("owner") or local["owner"]
    since = commits_since(local)
    if main is not None and since:
        on_base = git(root, "merge-base", "--is-ancestor", since, base).returncode == 0
        since = since if on_base else commits_since(main)
    return (owner["name"], owner["email"]), since, relaxed(root, project)


def can_verify(root):
    if git(root, "config", "--get", "gpg.format").stdout.strip() != "ssh":
        return False
    signers = git(root, "config", "--get", "gpg.ssh.allowedSignersFile").stdout.strip()
    return bool(signers) and Path(signers).expanduser().is_file()


def agent_errors(role, name, email):
    if not is_agent(name, email):
        return []
    return [role + " is an AI agent: " + name + " <" + email + ">"]


def owner_errors(name, email, owner):
    if (name, email) == owner:
        return []
    found = name + " <" + email + ">"
    return ["committer is " + found + ", not " + owner[0] + " <" + owner[1] + ">"]


def history(root, since, verify, tip):
    if git(root, "rev-parse", "-q", "--verify", tip + "^{commit}").returncode:
        if tip == "HEAD":
            return []
        raise ValueError("Cannot find " + tip + " to check.")
    signature = "%G?" if verify else "-"
    fields = "%H%x1f%P%x1f%an%x1f%ae%x1f%cn%x1f%ce%x1f" + signature + "%x1f%B"
    span = [since + ".." + tip] if since else [tip]
    listed = git(root, "log", "-z", "--format=" + fields, *span)
    if listed.returncode:
        raise ValueError("Cannot read the history: " + listed.stderr.strip())
    return [entry.split("\x1f") for entry in listed.stdout.split("\0") if entry.strip()]


def new_commits(root, tip):
    base = trusted.base_ref(root)
    if base is None:
        return None
    return set(git(root, "rev-list", base + ".." + tip).stdout.split())


def check(root, tip="HEAD"):
    owner, since, relax = load_rules(root)
    verify = can_verify(root) and not relax
    rules = task_rules(root)
    fresh = new_commits(root, tip)
    errors = []
    for sha, parents, an, ae, cn, ce, signature, message in history(
        root, since, verify, tip
    ):
        problems = agent_errors("author", an, ae) + agent_errors("committer", cn, ce)
        problems += [ATTRIBUTION + found for found in attribution(message)]
        problems += subject_errors(message)
        if fresh is None or sha in fresh:
            problems += [TASK + found for found in task_references(message, rules)]
        if not relax:
            problems += owner_errors(cn, ce, owner)
        if not relax and len(parents.split()) > 1:
            problems.append("merge commit: main moves only by fast-forward")
        if verify and signature != "G":
            problems.append("no good signature (status " + signature + ")")
        errors.extend(sha[:12] + " " + problem for problem in problems)
    return errors


def branch_errors(root):
    name = git(root, "branch", "--show-current").stdout.strip()
    project = trusted.trusted_project(root) or trusted.local_project(root)
    default = (project.get("github") or {}).get("default_branch") or "main"
    if not name:
        return []
    if name == default:
        started = git(root, "rev-parse", "-q", "--verify", "HEAD").returncode == 0
        return ["branch: commit on a branch, not on " + name] if started else []
    return branch_task_errors(root) if BRANCH.fullmatch(name) else [BRANCH_FORMAT]


def branch_task_errors(root):
    current = git(root, "branch", "--show-current").stdout
    names = (current, os.environ.get("GITHUB_HEAD_REF", ""))
    pattern = trusted.task_pattern(root, loose=True)
    return [BRANCH_TASK] if any(pattern.search(name) for name in names) else []


def current_identity(root, variable):
    ident = git(root, "var", variable).stdout.strip()
    match = IDENTITY.match(ident)
    return (match.group(1), match.group(2)) if match else (ident, "")


def check_message(root, path):
    owner, _, relax = load_rules(root)
    message = Path(path).read_text(encoding="utf-8")
    lines = message.split(SCISSORS)[0].splitlines()
    text = "\n".join(line for line in lines if not line.startswith("#"))
    errors = [ATTRIBUTION + found for found in attribution(text)]
    errors += subject_errors(text.lstrip("\n"))
    errors += [TASK + found for found in task_references(text, task_rules(root))]
    committer = current_identity(root, "GIT_COMMITTER_IDENT")
    errors += agent_errors("author", *current_identity(root, "GIT_AUTHOR_IDENT"))
    errors += agent_errors("committer", *committer)
    if relax:
        return errors
    errors += owner_errors(*committer, owner) + branch_errors(root)
    if git(root, "config", "--bool", "commit.gpgsign").stdout.strip() != "true":
        errors.append("commits must be signed: set commit.gpgsign to true")
    return errors


def main():
    arguments = sys.argv[1:]
    if arguments[:1] == ["--message"] and len(arguments) == 2:
        errors = check_message(ROOT, arguments[1])
    elif not arguments:
        pushed = os.environ.get("PRE_COMMIT_TO_REF", "")
        errors = check(ROOT, pushed if pushed.strip("0") else "HEAD")
        if load_rules(ROOT)[2]:
            print(RELAXED)
        else:
            errors += branch_task_errors(ROOT)
            if not can_verify(ROOT):
                print(
                    "Signatures are not verified on this machine. GitHub verifies them on push."
                )
    else:
        raise ValueError("Run with no arguments, or with --message FILE.")
    for error in errors:
        print(error, file=sys.stderr)
    if errors:
        print("Read the commit rules in docs/quality.md.", file=sys.stderr)
    return bool(errors)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, KeyError, OSError, json.JSONDecodeError) as error:
        print("Commit check failed: " + str(error), file=sys.stderr)
        sys.exit(1)
