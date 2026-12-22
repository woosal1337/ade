## Change

Describe the new behavior, and why. Name anything left out on purpose.

- OpenSpec change: `openspec/changes/archive/<date>-<name>/`, or "none: small change"
- Issue: `#N`, or "none"

## Checks

List each check you ran and its result. A skipped check is not a pass.

- [ ] `python3 tools/quality.py check` passes.
- [ ] The product checks in `docs/quality.md` that this change touches pass. Name them.
- [ ] The product ran with the `verify` skill. Name each flow, and give the output or a screenshot.
- [ ] Each new or changed behavior has its flow in the `verify` skill.
- [ ] The acceptance tests that the user approved pass, and did not change after the approval.
- [ ] A fresh review of the diff with `REVIEW.md` found nothing left to fix.
- [ ] The code holds no comments. Any new entry in `quality.source_comments` was approved by the user.
- [ ] No AI agent is named in a commit, in this description, or in a changed file. The owner is the committer of every commit.
- [ ] No task ID or task status is in a commit, in the branch name, in this description, or in a changed file.
- [ ] The change holds no secret and no private data: no token, personal email address, real IP address, or home path.
- [ ] The OpenSpec change is archived in this branch, or the change is small.
- [ ] The docs and `docs/decisions/` match the change.
