# Security model

ade writes the setup of coding agents on your machine. A setup can start programs, change files, and send secrets to servers. This page states what ade protects and what it does not protect.

## Sources and trust

| Source | Example | Trust |
| --- | --- | --- |
| Your profile folder | `~/.config/ade`, `./team` | No prompt. ade treats it as your own work |
| Git source | `acme/agents`, `https://git.example.com/team/agents.git` | A prompt before the first import or apply |
| Shared file | `~/Downloads/ADE.md`, `bundle.json` | A prompt before the first import or apply |
| Remote capture | `ade remote devbox capture` | A prompt before ade writes the captured setup |

1. Before trust, ade shows a summary of the source. Items with `!` run programs, write files, read secrets, or change permissions.
2. You type `yes`, or you add `--trust`. ade records a hash of each entry that it writes or runs.
3. A new commit or a new file stays trusted only when each entry hash is equal. Any changed entry needs trust again, and ade lists the changed entries.
4. `ade trust <source> --remove` removes the trust. It does not undo an apply. Use `ade revert` for that.

`ade import` and `ade pack` write a local profile folder, so they ask for trust before they write. `ade remote <host> capture` shows the summary of the captured setup and asks before it writes. It removes file links and link skills that name paths on the other machine.

A source such as `acme/agents` can also be a local path. If both exist, ade stops and asks for `./acme/agents` or `github:acme/agents`, so a folder in the working directory cannot take the place of a repository.

A trusted profile can run programs as you. MCP servers, hooks, plugins, patches, and secret commands all run with your rights. Trust a source only when you would run its code.

## Before trust

`ade plan`, `ade status`, and `ade doctor` of an untrusted source do these things:

- They fetch the source with Git. They do not fetch the Git skills of the source, so ade contacts no host that the author names.
- They run `git apply --check` for patches and read the plugin lists of the harness CLIs.
- They use placeholder values for secrets. They run no secret command, and they read no secret file and no Keychain item.

ade refuses a shared profile that links a file or a skill to a local path, or that fetches a skill from a local repository.

## Git

- ade passes `--` before each URL and ref, and it refuses values that Git can read as an option.
- A ref matches only `HEAD`, `refs/heads/<ref>`, or `refs/tags/<ref>`. A ref that names both a branch and a tag fails.
- The cache key of a tree holds the repository URL and the commit.
- The risk summary names the ref and the locked commit of each Git skill. A change of the locked commit needs trust again.
- ade checks out trees with `core.symlinks=false`, so Git writes a symbolic link as a plain file with the link text. A source or skill folder that is itself a symbolic link fails.
- The cache folder has mode 700.

## Secrets

- A profile stores `${secret:NAME}` references. A secret comes from the environment, a file, a command, or the macOS Keychain.
- `ade capture` replaces values that look like secrets with references. In each harness folder, skill folder, and referenced file, it skips files with credential names, such as `.env` or `*.pem`, and text files that hold a token or a secret assignment. It prints a warning for each skipped file.
- `ade share`, `ade pack`, `ade export`, and `ade verify` refuse values that look like tokens or private keys, and files with credential names such as `.env` or `*.pem`. `ade export` writes the bundle with mode 600.
- Plan output masks each secret value before it cuts the text.
- ade gives mode 600 to a file that gets a secret, unless a file entry sets another mode.
- The state folder has mode 700. It holds the backups and the apply records. An apply record keeps the old value of each key that ade changed.

## Terminal output

In text output, ade escapes control characters and line breaks that come from data. Only ade itself adds color. Profile text and remote output cannot move the cursor, clear the screen, add color, add lines, or hide text. JSON output escapes them by the JSON rules.

## Remote machines

`ade remote` runs `ssh` with your SSH configuration. It sends the engine and the profile on standard input. It sends secret values only with `--send-secrets`. ade checks the envelope of each remote result before it uses it.

## Accounts

ade accounts are optional. Read [the accounts guide](accounts.md).

- `ade push` uploads the same bundle as `ade share`. The CLI and the API refuse token values, credential files, and local paths.
- The API keeps the last 5 uploads of each account, hidden items included. Only the owner can read hidden items.
- An item is public only after the owner approves it at its current content hash. A changed item is hidden again.
- The public profile holds secret names only. Each secret source becomes an environment source with the same name.
- `@<name>` sources need trust, like a Git source.
- The CLI keeps its WorkOS tokens in `account.json` in the state folder, with mode 600. `ade logout` deletes the file.
- The site session is a sealed WorkOS session in an HttpOnly cookie on `/api`. A request that changes data with this cookie must come from the site origin.
- A login that waits for an email code keeps the WorkOS pending token in an HttpOnly cookie on `/api` for 10 minutes. The code check needs the site origin, and it allows 5 tries for each login.
- The site keeps the last account view, with hidden items, in the local storage of the browser for 30 days. It shows this view at once, then checks it with the API. A logout, an account deletion, and an ended session delete it. On a shared computer, log out after use.
- The Community page shows only public items: the names of skills, MCP servers, and plugins, the harness list, and the counts. A new or changed item does not show until the owner switches it on.
- The preview image of a page loads the avatar only from `workoscdn.com`, `avatars.githubusercontent.com`, and `github.com`, over HTTPS, with up to 3 redirects to the same hosts, a 3-second limit, and a 2 MB limit. It accepts PNG and JPEG data only. Any other case shows the first letter of the name.
- Votes need a login. Each user has one vote for each person, and no vote for their own page. The API shows the counts, not the voters, and allows 60 votes for each user in a minute.
- Parallel requests with one expired session share one WorkOS refresh. The API keeps the result for 30 seconds.
- A web logout revokes the WorkOS session. The access token in a copied cookie stays valid until it expires, about 5 minutes later.
- Deleting the account deletes the account, the uploads, and the approvals.

## Limits

- ade does not control what a harness does with its configuration after the write.
- The SDK functions do not check trust. A host app must call `checkTrust` and show `riskSummary` before an apply. Read [the SDK guide](sdk.md).
- On Windows, ade does not set POSIX file modes.
- The install scripts install the newest commit of the ade repository. Set `ADE_PACKAGE` to a tag to pin a version.

## Audit

The maintainer audited the source two times on 2026-10-12 with the [security-audit skill](https://github.com/cloudflare/security-audit-skill).

1. Run 1 at commit `e3e8f0c` proposed 18 problems in the trust gate, the path checks, and the secret handling.
2. Run 2 at commit `3aecb52` checked the fixes. It confirmed 15 more problems: 4 medium and 11 low, none high or critical. Five more records need a fact outside the source, such as the behavior of a terminal or a harness CLI.

Version 0.1.0 fixes each problem of both runs. Each fix has a regression test in `test/hardening.test.ts`. Run 2 stopped its coverage loop after five critic rounds. One area, Git network contact before trust, has a fix and a test but no audit review yet.

Report a new problem through [SECURITY.md](../SECURITY.md).
