# ade quality gates

Run `python3 tools/quality.py check` before completing a change.
The runner reads ordered command arrays from `PROJECT.json` and stops on the first failure.
It finds each command on `PATH`, so `npx` also runs where it is `npx.cmd`.
A check can set environment variables with an `env` object of text values, such as `{"DO_NOT_TRACK": "1"}`.
The checks `spec`, `secrets`, `format`, `source-comments`, `lint`, `markdown`, `unused`, `test`, `commits`, and `verify` must exist, with the IDs in `quality.required`. An absent required check fails the runner. A skipped check is not a pass.

## Gates

| Gate | Command |
| --- | --- |
| Spec | `openspec validate --all --strict` with OpenSpec 2.0.0, through `npx` |
| Secrets | `python3 tools/check-secrets.py`, with gitleaks 8.30.1 |
| Format | `npm run format:check` (Biome) |
| Source comments | `node tools/source-policy.mjs` |
| Lint | `npm run lint` (Biome, warnings fail the gate) |
| Markdown | `markdownlint-cli2` 0.24.1 with `.markdownlint-cli2.jsonc`, through `npx` |
| Unused code | knip 6.57.0 with `knip.json`, through `npx`, for the root, `site/`, and `server/` |
| Verify skill | `python3 tools/check-verify.py` |
| Python tools | `tools-format`, `tools-lint`, `tools-types`, `tools-unused`, and `tools-test`: Ruff 0.17.4, mypy 2.4.1, and vulture 2.16 through `uvx`, and the `unittest` tests in `tools/tests/` |
| Types | `npm run typecheck` (TypeScript 7) |
| Build | `npm run build` |
| Tests | `npm test` (Node.js test runner) |
| Site | `npm --prefix site run check`: the TypeScript check and the static build of the landing page |
| Server | `npm --prefix server run check`: the TypeScript check and the API tests with PGlite |
| Commits | `python3 tools/check-commits.py` |

Two settings limit a gate:

- knip accepts an export that only its own file uses. It still reports code that nothing uses.
- markdownlint skips `examples/single-file/ADE.md`, because ade writes that file and its digest covers each byte.

## Enforcement

| Layer | Runs | Effect |
| --- | --- | --- |
| Git `pre-commit` hook | Each commit | Runs `quality.py check`. |
| Git `commit-msg` hook | Each commit | Rejects attribution in the message, an identity other than the owner, and unsigned commits. |
| Git `pre-push` hook | Each push | Runs the project `test` command and the `commits` check. |
| CI `checks` job | Each push and each pull request | Runs `quality.py check`. |
| Branch ruleset `main` | Each push to `main` | Requires a passing `checks` job on the pushed commit, signed commits, and linear history. Blocks force pushes and deletion. |
| Claude Code `PreToolUse` | Each tool call | `agent_hooks.py guard` blocks hook bypass, force pushes, commits on `main`, pushes to a published `main`, GitHub merges, attribution in commits and pull requests, and task references. |
| Owner's approval hook | Before a command or an edit in Claude Code | Lives in the owner's user settings, not in this repository. It stops a command that deletes uncommitted work, an edit of a check file or an approved acceptance test, a merge with `--changed-checks`, and a public release. The owner's answer to a question lets it pass one time. |
| Claude Code `attribution` | Each commit and pull request | Turns off Claude Code's co-author trailer, pull request footer, and session link. |
| Claude Code `Stop` | Each time the agent finishes | `agent_hooks.py stop` runs `quality.py check` when the working tree changed since the last run. A failure makes the agent continue. Each failing state is reported once, so a turn without changes cannot loop. |
| Claude Code `SessionStart` | Each session | `agent_hooks.py session` reports missing Git hooks, and a missing or different OpenSpec CLI. |

The Git hooks, CI, and the ruleset apply to every agent and every person. The Claude Code hooks apply only to Claude Code.
The guard fails open: when it cannot run, Claude Code continues, and the Git hooks, CI, and ruleset still apply.
The first commit and the first push of `main` pass the guard, so a new repository can start.

Install the Git hooks after each clone with `python3 tools/quality.py hooks-install`.
Apply the ruleset once per repository: `gh api -X POST repos/<owner>/<name>/rulesets --input .github/rulesets/main.json`. The ruleset needs a public repository, or a paid GitHub plan for a private one.
Set the merge options once per repository: `gh repo edit --enable-squash-merge=false --enable-rebase-merge=false --delete-branch-on-merge`. Linear history already blocks the merge-commit button, and GitHub deletes each merged branch.

### Windows

The checks and the hooks run on Windows with these conditions:

- `python3` starts a real Python 3.12 or later. The `python3` alias of the Microsoft Store only opens the Store.
- `uv`, `node`, and gitleaks are on `PATH`.
- The tools read Git output and commit messages as UTF-8, in each locale. They read file names from Git as bytes, so a name that is not UTF-8 does not stop a check or the Stop hook.
- Without the right to make symbolic links, Git writes each link as a small file that holds the link target. The source comment check skips each path that the index records as a link.

## The check list comes from main

`quality.py check` runs the checks of the branch. It then runs each check that `main` has and the branch removed. So a branch cannot pass because it removed a check.

A branch can change the command of a check, because a new version of a tool needs that. `quality.py merge` then refuses the branch until the owner says yes and the command gets `--changed-checks`. It names each of these changes:

- a check, or any other value under `quality` in `PROJECT.json`
- the `test` command, and the `scripts` in `package.json`
- a new, changed or deleted file that runs or configures a check: the Python files and the tests in `tools/`, `.claude/settings.json`, the workflows, the rulesets, and the configuration of the hooks, gitleaks, and the format, lint, type and unused-code tools
- a changed or deleted acceptance test

The merge command does not name a change in `.gitleaksignore`, in `tools/source-policy.mjs`, or in the `scripts` of `site/package.json` and `server/package.json`. Read those in the diff.

To remove a check, merge a branch where its command does nothing. Then remove it on a second branch.

## Verify skill

`.agents/skills/verify/SKILL.md` says how to start the project, and holds one flow for each capability in `openspec/specs/`. Claude Code runs it before a commit and with `/verify`. `.claude/skills/verify` links to it.

`tools/check-verify.py` fails when a capability has no flow. It also fails when a part that starts with `{fill in` is still open after the first capability. So the skill grows with each feature. A tool cannot see if a flow is correct, so the review compares each changed behavior with its flow.

## Acceptance tests

Acceptance tests say what "done" means for a spec change. An agent writes them before the code, and the user reads each one. Keep the set small: one to five tests for a change.

- Put them in `tests/acceptance/`, and make the `test` command run them. That command reads only `test/` today, so the first acceptance test also changes the `test` script in `package.json`.
- Test from the outside, through the page, the API or the command line, so that each good solution passes.
- Aim at what can look right and still be wrong.

| Kind | Use it for |
| --- | --- |
| End to end | A real flow of a user or a client |
| Property | A rule that must hold for each input, checked with many generated inputs |
| Comparison | A migration or a rewrite. Send the same input to the old and the new code, and compare the results |

Show the user which tests fail today, and why. After the approval, commit the tests before the code. An approved test changes only after a new approval.

## Review

`REVIEW.md` tells the reviewer what counts as a failure in this project, which evidence a finding needs, and what to leave out. `/code-review` reads it. The first section belongs to the project. The block between the `foundation` markers is shared.

The review and the `verify` skill do different work. The reviewer reads the change. The skill runs the product.

## Secrets and private data

`tools/check-secrets.py` runs gitleaks with its default secret rules and the rules in `.gitleaks.toml`. It scans the staged changes, then every commit that `HEAD` reaches. It reads `.gitleaks.toml` from the default branch of `origin` once that branch holds the file, so a branch cannot loosen its own rules. It ignores `gitleaks:allow` marks.

| Rule | Finds | Passes |
| --- | --- | --- |
| Default rules | Tokens, keys, and credentials of known services | Nothing |
| `private-email` | An email address | `example.com`, `example.org`, `example.net`, and `.example` addresses, `noreply` addresses, the owner's commit address, and file names such as `logo@2x.png` |
| `private-ip-address` | An IPv4 address | The loopback and unspecified addresses, the documentation ranges `192.0.2.0/24`, `198.51.100.0/24`, and `203.0.113.0/24`, the resolvers `1.1.1.1` and `8.8.8.8`, and lines with a version number, a browser version, or SVG path data |
| `private-home-path` | A path under `/Users/` or `/home/` | Service accounts such as `runner` and `node` |
| `agent-attribution` | A line in a file that credits an AI agent | Nothing |

The privacy rules skip lockfiles. The secret rules still scan them. The tests and the specs of the rules themselves may name agents and email addresses.

The check also reads each tracked text file up to 2 MB, its path, and the target of each symbolic link, for a task ID of the board in `PROJECT.json`. `KEY-12` in capital letters matches at each place. `key-12-` in small letters matches as the start of a slug. The check reads `board.key` from the default branch of `origin`, or from the working tree when that branch has none. With no key, it prints a notice and finds no task ID. Decision 0009 in the foundation template records the rule. The task names the branch, the commits, and the pull request. The repository names no task.

- No rule finds a task ID of another board, or a task status in plain words. Read each diff for those.
- Only the user adds an allowlist entry, in a reviewed pull request. The entry takes effect after that pull request merges.
- No rule can find a private name or a hostname. Read each diff for those.
- A secret in an old commit fails the check until the history is rewritten. Rotate the secret in every case.
- `.gitleaksignore` records the 20 places that the first scan of the old history found: made-up tokens and paths in tests, sample paths in docs, icon path data that looks like an IP address, a public analytics key, and two old paths in `PROJECT.json`. Each line names one commit, file, rule, and line. Only the user adds a line.
- Install gitleaks with `brew install gitleaks`. CI installs version 8.30.1 and verifies its checksum. gitleaks takes security patches only. Betterleaks, from the same author, reads the same rule file.

## Commit identity

No AI agent is named in a commit, and the owner in `PROJECT.json` is the committer of every commit. Decisions 0003 and 0004 in the foundation template record the rule. `tools/check-commits.py` reads every commit from `HEAD`, or from the ref being pushed in the pre-push hook. It skips the commits up to `quality.commits.since` when that is set. It reads `owner` and `since` from the default branch of `origin`. A branch's own `since` counts only when it names a commit already on that branch. A commit fails when:

1. its author or its committer is an AI agent, by name or by email address;
2. its message names an AI agent: in a `Co-authored-by` or other trailer, in a line that starts "Generated", "Created", "Written", or "Made" with an agent's name, with a robot emoji, or with an agent's email address;
3. its committer is not the owner, by name and email;
4. it has more than one parent;
5. it has no good signature, on a machine with an SSH allowed signers file. In CI the GitHub ruleset checks signatures instead;
6. its subject is longer than 72 characters, starts with neither a capital letter nor a digit, ends with a period, or is followed by a line that is not empty. A `Revert` or a `Merge` subject may be longer. A `fixup!` or `squash!` commit fails: amend the commit, or squash it in a rebase;
7. it is new on its branch, and its message holds a task reference: a line that starts with `Task:`, or a task ID of the board in `PROJECT.json`. The commits that the default branch of `origin` already holds are not checked for this. The check also fails when the name of the current branch, or of the pull request branch in CI, holds a task ID.

A human contributor may be the author or a co-author of a commit.

With `--message FILE`, the `commit-msg` hook checks the new message, the identity that will commit, and `commit.gpgsign`. It also checks the branch. The name is one of `feat-`, `fix-`, `docs-`, `chore-`, `refactor-`, and `test-` with a slug, such as `feat-add-parser`. A name with a task ID fails. The default branch, named by `github.default_branch` in `PROJECT.json`, takes only the first commit of a project.

### Contributions

Rules 3 to 5 and the branch rules are skipped in contribution mode. The owner rebases a contributor's commits before the merge, which makes the owner their committer and signs them. The check is in contribution mode in a clone whose `origin` is not the project's repository, and in CI for a pull request from a fork. It prints a notice in that mode.

### Merging

GitHub has no fast-forward merge, and its merge, squash, and rebase methods each make GitHub the committer. Merge with `python3 tools/quality.py merge <branch>` on a clean `main`. The command:

1. fetches `origin`;
2. fast-forwards `main` to `origin/main`, then to `origin/<branch>`, and stops if either is not a fast-forward;
3. runs the `commits` check;
4. pushes `main`, which GitHub accepts only when the commit passed its `checks` job.

GitHub then marks the pull request as merged and deletes its branch. When `main` has moved on, rebase the branch, push it with `--force-with-lease`, and wait for CI again.

An adopting repository with older attribution sets `quality.commits.since` to its last commit before adoption.

### Known limits

- `git cherry-pick` and `--cleanup=verbatim` skip parts of the `commit-msg` hook. The pre-push hook and CI still read the commit.
- The required check accepts only the GitHub Actions app (ID 15368). But the workflow runs from the branch under test, so a branch can weaken it for its own CI run. The merge command then names each changed file, and needs `--changed-checks`.
- The merge command does not read tool settings inside `pyproject.toml`, because each new dependency changes that file. It cannot see that a branch weakened an acceptance test that it also added. Read both in the diff.
- GitHub cannot tell an agent's push from the owner's. Only `AGENTS.md` limits when an agent runs the merge command.
Read [pre-commit's hook documentation](https://pre-commit.com/) for hook installation and stages.

## Source comment policy

Do not add prose comments to authored source, tests, or configuration files.
Put explanations in names, types, small functions, and docs.
The `source-comments` gate must parse the selected languages and scan all authored file locations.
It must detect inline and block comments without flagging quoted URLs, regular expressions, or template text.
Record any mandatory directive, generated file, or third-party exclusion below.
Keep the exclusions narrow. Do not exclude a source directory merely because it contains one generated file.

`tools/source-policy.mjs` finds the authored files with `git ls-files --cached --others --exclude-standard`. It parses each file:

| Files | Parser |
| --- | --- |
| `.ts`, `.tsx`, `.mts`, `.cts`, `.js`, `.jsx`, `.mjs`, `.cjs` | TypeScript 6.0.3 compiler API |
| `.css` | A tokenizer that skips strings and finds `/*` |
| `.svg` | A search for `<!--` |
| `.json`, `.jsonc` | `JSON.parse` |
| `.yml`, `.yaml` | The `yaml` lexer |
| `.gitignore`, `.gitattributes`, `.editorconfig`, `.dockerignore`, `.gitleaks.toml`, `.gitleaksignore`, `Dockerfile` | A line rule: a line that starts with `#` or `;` |
| `.sh`, `.ps1` | A line rule: a line that starts with `#`, or `<#` in PowerShell. The first `#!` line of a script is a required directive |
| `.py` | The Python tokenizer, through `python3` |

Exceptions:

- `package-lock.json` is a generated file. The check skips it, also in `site/`.
- Fonts and images (`.woff2`, `.ttf`, `.png`, `.ico`, `.jpg`, `.webp`) are binary files. The check skips them.
- `site/public/fonts/OFL-*.txt` are third-party license texts. The check skips them.
- Next.js writes `site/next-env.d.ts` with comments. Git ignores the file.
- ade writes `ade.json`, `ade.lock.json`, and `ade.schema.json` in `examples/`. Biome does not format them. The source check parses them as JSON.
- Markdown files are documentation. The check skips them.
- The `#!/usr/bin/env node` line in `src/cli.ts` is a required directive. The TypeScript parser does not report it as a comment.
- `.gitkeep` files are empty, and OpenSpec generates `.agents/skills/.openspec-target`. The check skips them.
- The check skips symbolic links, because it reads each target as its own file.
- Any other file type fails the check until it has a parser rule.

The Biome rule `noTemplateCurlyInString` is off. ade profiles use the literal `${secret:NAME}` and `${home}` syntax in plain strings, so the rule reports correct code.

The Claude Code guard reads an edit with `tools/check-source-comments.py`, a lexer for many languages, before the file changes. It is not a gate here, because the gate above parses the code. The lexer reads `//` in a nested template literal as a comment. If the guard stops such a line, move the inner text into a variable. `quality.source_comments` in `PROJECT.json` holds the exceptions of the guard. It has none.

## Product validation

The `verify` skill holds the current flows of the CLI, the accounts API, and the site. The tests in `test/` run the engine against scratch home directories with fixture configs for each harness. They cover capture, plan, apply, a second plan with no changes, drift, revert, rollback, locks, secrets, Git and link skills, bundles, and the CLI. Tests that need symbolic links or POSIX file modes skip on Windows.

The manual acceptance check on 2026-10-11:

1. `ade capture` read the real home of this Mac into a scratch profile. It found 5 harnesses, 2 MCP servers, 13 skills, and 6 settings files.
2. `ade plan` against the real home showed 0 changes and 110 matching entries. It created no state directory.
3. `ade apply` to an empty scratch home made 108 changes. A second plan showed 0 changes.
4. `ade revert` emptied the scratch home. A revert of that revert restored the 108 entries.

The remote acceptance check on a Linux test machine with Node.js 24.13.0, on 2026-10-11:

1. `ade remote <host> plan` against the real home of the test machine showed 73 creates, 6 updates, and 33 matching entries. It left no file on the machine.
2. `ade remote <host> apply` to a scratch home made 112 changes. A second plan showed 0 changes, and status reported "In sync".
3. `ade remote <host> revert` emptied the scratch home.
4. `ade remote <host> capture` read the real home of the test machine: 4 harnesses, 3 MCP servers, 1 skill, and no secret value.

The first Windows CI run on 2026-10-11 failed one test. Git wrote CRLF line endings into a Git skill because the runner sets `core.autocrlf=true`. The checkout now sets `core.autocrlf=false` and `core.eol=lf`. A test sets `core.autocrlf=true` through the Git environment and fails without the fix.

The Git source check against GitHub on 2026-10-12:

1. The SSH URL with `//examples/starter` and the shorthand `woosal1337/ade/examples/starter` fetched commit `dd5a4e7`.
2. Apply without trust stopped with the `untrusted` error. Apply with `--trust` made 7 changes. A second plan showed 0 changes.
3. `ade remote <host> apply` with the same source made 4 changes in a scratch home on the Linux test machine. A second plan showed 0 changes, and revert restored the home.

A commit on 2026-10-12 failed in the commit hook, but the same tests passed outside it. Git sets `GIT_INDEX_FILE` for a hook. ade passed it to its own Git calls, so a skill checkout wrote into a foreign index. A test with a copy of the repository index lost 90 of 93 entries. ade now removes the variables from `git rev-parse --local-env-vars` before each Git call. The same test now keeps all 93 entries.

The coverage check on this Mac on 2026-10-12:

1. `ade inventory` listed 42 synced entries, 5 extra files, 2 other entries, 11 private entries, 134 runtime entries, and 0 unknown entries.
2. `ade capture` found 8 harnesses, 13 skills, 10 settings files, 11 file entries, and the plugins of Claude Code, Cursor, and Zed.
3. `ade plan` against the real home showed 0 changes and 140 matching entries.
4. `ade apply` to an empty scratch home made 139 changes, with `claude plugin marketplace add` in the scratch home. A second plan showed 0 changes.

The first scratch apply ran the plugin commands after the file writes. Claude Code then changed `model` from `opus` to `opus[1m]` at start, and the second plan showed drift. Apply now runs the plugin commands first.

The ADE.md check on 2026-10-12:

1. A capture of this Mac shared to one ADE.md: 74 files, 694 KB. `ade verify`, `ade import`, and `ade plan` read it.
2. A second `ade share` of the same profile wrote a byte-identical file.
3. An edit of one line in a file block failed `ade verify` with a hash error and a digest error.
4. `scripts/install.sh` installed a packed tarball into a scratch npm prefix and ran the plan for a local ADE.md.

CI runs `scripts/install.sh` on Ubuntu and macOS, and `scripts/install.ps1` on Windows, with a packed tarball.

The source comment probe on 2026-10-11 added `src/probe.ts` with a line comment. The installed commit hook failed with `src/probe.ts:1: Remove the source comment.` The hook passed after the probe file was removed.

Keep checks free of commits or pushes made only to test a hook.
Report device, integration, CI, and live checks separately.

## Continuous integration

The `checks` job runs on Ubuntu with Node.js 24 for each push and pull request. It runs `npm ci` and `python3 tools/quality.py check` on the full history, then it installs the packed CLI. The `server` job runs the API tests against PostgreSQL 17 and builds the image. The `platforms` job runs `npm test` on macOS and Windows with Node.js 24, and on Ubuntu with Node.js 22. It runs for pull requests and manual runs only, because macOS and Windows minutes cost more in a private repository.

Give CI only its required permissions.
Pin third-party actions to full commit hashes and record their selected releases in the stack research.
Read [GitHub's action security guide](https://docs.github.com/en/actions/reference/security/secure-use) for action pins.
