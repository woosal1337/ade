# 0012: Follow the shared agent workflow

Date: 2026-12-22

Status: Accepted.

## Context

ade started from the first version of the [foundation template](https://github.com/woosal1337/foundation). That version had the ordered checks, two Git hooks, and CI. It had no secret scan, no check for unused code, no commit rules, and no check while an agent works.

## Decision

1. ade follows version 3 of the template. `AGENTS.md` and `REVIEW.md` hold its shared rules between the `foundation` markers.
2. Claude Code runs three hooks from `.claude/settings.json`: a guard before a tool call, the checks when the agent stops, and a clone check at the start of a session.
3. Each check from before stays, with the same command. The checks `spec`, `secrets`, `markdown`, `unused`, `verify`, and `commits` are new. The Python tools get their own checks.
4. `tools/source-policy.mjs` stays the source comment gate, because it parses TypeScript. The lexer of the template reports text in nested template literals as comments.
5. knip finds unused code. It runs through `npx` at a fixed version, so it adds no dependency.
6. The `verify` skill runs the CLI in a temporary home, and the accounts API and the site with a temporary database and a stand-in for the login service.

## Alternatives

- **Remove `export` from each symbol that only its own file uses.** knip then needs no setting for them, but the change touches about 50 source files and changes no behavior.
- **Replace Biome with the default tools of the template.** Biome already formats and lints the whole repository.

## Consequences

- A commit takes longer, because the hook runs more checks.
- The commit rules start after the last commit on `main` before this change.
- `.gitleaksignore` records the findings in the old history.

## Sources

- [The quality gates](../quality.md)
- [The code standards](../standards.md)
