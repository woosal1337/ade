# Writing guide

This guide covers Markdown, the README, the docs, the changelog, and pull requests.
The `markdown` check enforces the rules that a tool can check: the heading levels, the list and code block styles, the spacing, bare links, and alt texts. The single title, sentence case, comments, and dead links are for the review.

## Language

- Write short, plain sentences in the active voice.
- Give one instruction in each sentence.
- Use the same word for the same thing.
- State facts and numbers. Leave out praise and marketing words.
- Name no AI agent as an author or a tool of the work.

## Markdown

- Start each file with one `#` title. Use sentence case in every heading, and do not skip a level.
- Put each sentence or each list item on its own line where that helps a diff.
- Use `-` for lists and `1.` for steps.
- Put code in a fenced block with its language, such as `bash` or `json`.
- Use a table for reference data, and a list for steps.
- Link to files in the repository with relative links. Give each link a text that says where it goes.
- Give each image an alt text.
- Use no raw HTML, except for a centered logo, a title, or a `<picture>` at the top of a README.
- Put no comment in Markdown. Text that a reader must not see does not belong in the file. The `foundation` markers in `AGENTS.md` and `REVIEW.md` are the one exception.

## README

A README answers these questions, in this order:

1. **Title and one sentence.** What the project is, and who uses it.
2. **Features.** What a user can do, as a short list. Add a screenshot for a product with a screen.
3. **Quick start.** The fewest commands from a clone to a running project.
4. **Documentation.** Links to the files in `docs/`.
5. **Requirements.** The runtimes and services that the project needs, with versions.
6. **Status.** What works, and what does not yet.
7. **License.** The license name, with a link to `LICENSE`.

Keep details in `docs/`, and link to them. A README longer than two screens is a sign that a section belongs in `docs/`.

## Docs

| File | Holds |
| --- | --- |
| `docs/stack.md` | The stack, with versions, dates, sources, and alternatives |
| `docs/architecture.md` | The modules, the data flow, and the boundaries |
| `docs/development.md` | The setup and the daily commands |
| `docs/quality.md` | The gates and how they are enforced |
| `docs/standards.md` | The code rules and the tools per language |
| `docs/decisions/NNNN-slug.md` | One lasting decision each |
| `CHANGELOG.md` | The changes that a user notices, for a project with releases |

A decision record has these sections: Context, Decision, Alternatives, Consequences. Number the files from `0001`. Do not rewrite an accepted decision. Add a new one that replaces it.

## Changelog

Follow [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and [Semantic Versioning](https://semver.org/).
Write each entry for the user: what changed for them, with the numbers when a change is about speed or size.
Group the entries under Added, Changed, Deprecated, Removed, Fixed, and Security.

## Commits and pull requests

- A commit subject is one imperative sentence of at most 72 characters, without a period, such as "Add the mileage chart".
- The body says why the change is needed. It names no task: no task ID and no `Task:` line.
- A pull request title follows the same rules as a commit subject.
- A pull request body follows `.github/pull_request_template.md`: the change and its reason, and each check with its result. It names no task.
