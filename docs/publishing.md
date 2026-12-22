# Publish a repository

Follow this checklist before a repository becomes public, and for a project that starts public.

## Before the first public push

1. Run `gitleaks git --redact --no-banner`. It must find nothing in the whole history. A finding in an old commit needs a rewritten history, because a deleted secret stays readable in Git. Rotate each secret that was ever committed.
2. Read `PROJECT.json`, `README.md`, and `docs/` as a stranger. Remove machine names, private paths, private task details, and names of private repositories.
3. Check that every commit names only people. Run `python3 tools/check-commits.py`.
4. Choose a license with the user, and add `LICENSE`. Name it in the README.
5. Copy the community files from `templates/public/` in the foundation template: `CONTRIBUTING.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`, `CHANGELOG.md`, and `.github/ISSUE_TEMPLATE/`. Fill in the security model and the project links.
6. Write the README for a new reader. Follow [the writing guide](writing.md).

## GitHub settings

1. Set the description, the topics, and the homepage when a real site exists.
2. Apply the branch ruleset and the merge options from [the quality gates](quality.md).
3. Turn on secret scanning and push protection, under Settings, then Advanced Security.
4. Turn on private vulnerability reporting.
5. Turn on Dependabot alerts and security updates. Add version updates for the package manager and for `github-actions`.
6. Under Actions settings, require actions to be pinned to a full commit hash. Keep the default `GITHUB_TOKEN` permissions read-only, and do not let Actions approve pull requests.

## Pull requests from other people

A contributor works on a fork. Their commits name them as author, which the rules allow.
The `commits` check on a fork pull request skips the committer and signature rules. It still rejects each AI agent.

To merge the pull request:

1. Fetch it into a branch with a slug: `git fetch origin pull/<number>/head:pr-<number>-<slug>`.
2. Rebase it: `git rebase --no-ff main pr-<number>-<slug>`. The `--no-ff` option writes each commit again, also when the branch is already on top of `main`. You become the committer and sign each commit. The contributor stays the author.
3. Run `python3 tools/quality.py check`.
4. Push the branch: `git push -u origin pr-<number>-<slug>`. Open a pull request from it that names the contributor's pull request.
5. Wait for CI. Then run `python3 tools/quality.py merge pr-<number>-<slug>` on `main`.
6. Close the contributor's pull request with a link to the merged one. Thank the contributor there, and in the changelog entry.

Never use GitHub's merge buttons. Each one makes GitHub the committer.
