import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ".agents/skills/verify/SKILL.md"
FLOW = re.compile(r"^### (\S+)\s*$", re.MULTILINE)
OPEN = "{fill in"


def problems(root):
    path = Path(root, SKILL)
    if not path.is_file():
        return [
            "Add " + SKILL + ". It says how to run this project and check a change."
        ]
    text = path.read_text(encoding="utf-8")
    capabilities = sorted(
        spec.parent.name for spec in Path(root).glob("openspec/specs/*/spec.md")
    )
    flows = set(FLOW.findall(text))
    found = [
        "Add the flow '### " + name + "' to " + SKILL + "."
        for name in capabilities
        if name not in flows
    ]
    if capabilities and OPEN in text:
        found.append("Complete each part of " + SKILL + " that starts with " + OPEN)
    return found


def main():
    found = problems(ROOT)
    for problem in found:
        print(problem, file=sys.stderr)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
