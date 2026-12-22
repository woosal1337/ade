# Code standards

These standards apply to every project that starts from the foundation template.
`AGENTS.md` holds the rules. This document holds the reasons, the default tools, and the sources.

The tools and versions below were read on 2026-11-13. They are a starting point, not a pin.
Check the current stable versions and the official guidance again before the first code of a project.

## Before the first code

1. **Confirm the stack.** Agree with the user on the architecture, the frameworks, the runtime, and the package manager. Write no product code before that.
2. **Research the stack.** Read the current official documentation and the style guide of each language and framework. Check the versions, the supported runtimes, and the recommended project layout.
3. **Record it.** Write `docs/stack.md`: each choice, its exact version, the date, the source links, and the alternatives. Record the architecture as decision 0001.
4. **Set up the checks.** Configure a formatter, a linter, a type checker where the language has one, an unused-code check, the tests, and the secret scan. Put the commands in `PROJECT.json`, and install the same toolchain in CI.
5. **Then write code.** Follow the framework's own conventions for layout and names.

Do the same steps again when a project adds a language or a framework.

## Predefined stacks

Each kind of project has one stack, so that the code, the layout, and the architecture of all projects agree.

| Kind | Stack | Start |
| --- | --- | --- |
| Backend | Python 3.14, FastAPI, MongoDB, uv, Ruff, ty, vulture, pytest | `python3 tools/new-project.py --stack backend <directory>` |
| Web | Next.js, React, TypeScript 6, Tailwind CSS, Bun, ESLint, Prettier, knip | `python3 tools/new-project.py --stack web <directory>` |
| Mobile | Expo, React Native, TypeScript 6, Bun, ESLint, Prettier, knip | `python3 tools/new-project.py --stack mobile <directory>` |

The command sets the checks and the CI steps of the stack, and writes `docs/stack.md` with the tools, the scaffold steps, the layout, and the rules. It also adds the environment module of the stack, its tests, and `.env.development`, as [the environment rules](environments.md) describe.
A project with a predefined stack starts at its `docs/stack.md`. The steps under "Before the first code" are for a project of another kind.
For a project with a predefined stack, `docs/stack.md` decides. It overrides the tables below, which hold the defaults for other projects.
The stacks live in `stacks/` in the foundation template. Each one passed every check in a scaffolded project on 2026-11-14.

A project with a second part, such as a mobile app beside a web app, keeps that part in a subfolder such as `mobile/`. Scaffold it there with the steps of its stack, and add its checks with a prefix, such as `mobile-lint`.

## Rules for all code

| Rule | Meaning | Check |
| --- | --- | --- |
| Purpose | Each file, type, and function exists for a requirement in a task or a spec. | The pull request names the spec, or the reason. |
| Reuse | Search the codebase before you write. Extend what exists. Add an abstraction at the second real use, not before. | Review |
| No dead code | No unused export, function, variable, import, dependency, file, or flag, and no code in comments. Delete code in the same change that makes it unused. | `unused`, `lint`, `source-comments` |
| Consistency | New code looks like the code around it: the same patterns, names, layout, and error handling. The formatter decides the style. | `format`, `lint` |
| Clarity | Small functions, exact names, and types at module boundaries explain the code. Comments do not. | `lint`, `types`, `source-comments` |
| Safe boundaries | Validate input at each trust boundary. Handle each error. Keep secrets and private data out of the repository. | Tests, `secrets` |
| Tested | Each behavior has a test, written from its spec scenario before the code. | `test` |
| Measured speed | Choose a suitable data structure and query first. Optimize after a measurement, and record the numbers in the pull request. | Review |

## Default toolchain per language

| Language | Format | Lint | Types | Unused code | Tests | Audit | Style guide |
| --- | --- | --- | --- | --- | --- | --- | --- |
| TypeScript, JavaScript | Prettier 3.10 | ESLint 10 with typescript-eslint 8 | `tsc`, TypeScript 6.0 | knip 6 | Vitest 5, or the runtime's own runner | `npm audit`, `pnpm audit` | [Google TypeScript guide](https://google.github.io/styleguide/tsguide.html) |
| Python | Ruff format 0.17 | Ruff check | mypy 2, or pyright | vulture 2 | pytest 9 | pip-audit, `uv audit` | [PEP 8](https://peps.python.org/pep-0008/) |
| Rust | rustfmt | clippy with `-D warnings` | `rustc` | cargo-machete, cargo-shear | cargo-nextest | cargo-deny, cargo-audit | [Rust style guide](https://doc.rust-lang.org/style-guide/) |
| Go | gofmt, gofumpt | golangci-lint 2, staticcheck | the compiler | `deadcode` | `go test` | govulncheck | [Effective Go](https://go.dev/doc/effective_go) |
| Swift | swift-format (`swift format`) | SwiftLint | `swiftc` | Periphery 3 | Swift Testing | osv-scanner on `Package.resolved` | [API design guidelines](https://www.swift.org/documentation/api-design-guidelines/) |
| Kotlin | ktlint, or ktfmt | detekt | `kotlinc` | detekt rules | JUnit 6, Kotest | osv-scanner on `gradle.lockfile` | [Kotlin conventions](https://kotlinlang.org/docs/coding-conventions.html) |
| Shell | shfmt | ShellCheck | none | none | bats-core | none | [Google shell guide](https://google.github.io/styleguide/shellguide.html) |
| SQL | sqlfluff | sqlfluff | none | none | none | none | [SQL style guide](https://www.sqlstyle.guide/) |
| Dockerfile | none | hadolint | none | none | none | Trivy, Grype | [Docker build practices](https://docs.docker.com/build/building/best-practices/) |
| GitHub Actions | none | actionlint, zizmor | none | none | none | zizmor, pinact | [Secure use](https://docs.github.com/en/actions/reference/security/secure-use) |
| Markdown | markdownlint-cli2 fixes | markdownlint-cli2 | none | none | none | none | [Writing guide](writing.md) |
| CSS | Prettier | stylelint | none | none | none | none | [Google HTML and CSS guide](https://google.github.io/styleguide/htmlcssguide.html) |

Notes from the research:

- **Python.** Ruff is the default formatter and linter. Its formatter is a drop-in replacement for Black, with small documented differences. Black 26 is the runner-up. Use one of them, never both. The type checkers have no single winner: mypy is the conservative choice, and pyright is the runner-up.
- **TypeScript.** ESLint with Prettier is still the most used pair, but typescript-eslint does not support TypeScript 7. Pin TypeScript 6.0 with that pair, or choose Biome 2 for TypeScript 7 or for one tool that formats and lints.
- **Swift.** `swift format` ships with the toolchain. SwiftFormat is the runner-up formatter.
- **Kotlin.** ktlint 2 and detekt 2 were still alpha on the research date.

## Tools for every project

| Need | Tool | Use |
| --- | --- | --- |
| Secrets and private data | gitleaks 8.30 with `.gitleaks.toml` | The required `secrets` check. gitleaks takes security patches only. Betterleaks 1, from the same author, reads the same config and takes the same flags. |
| Vulnerable dependencies | osv-scanner 2.7 | An `audit` check for each project with a lockfile. |
| Workflow files | actionlint, zizmor | Pin each action to a full commit hash. Give each job the least `permissions`. |
| Unused code | The tool in the table above | The required `unused` check. |
| Markdown | markdownlint-cli2 0.24 | The required `markdown` check. |

## Sample checks per stack

| Stack | `format`, `lint`, `types`, `unused`, and `test` | CI toolchain step |
| --- | --- | --- |
| Next.js, React, or Expo with Bun | `bun run format:check`, `bun run lint`, `bun run typecheck`, `bunx knip`, `bun test` | `oven-sh/setup-bun` pinned by hash, then `bun install --frozen-lockfile` |
| Vue, Svelte, or Astro | `npx prettier --check .`, `npx eslint .`, `npx vue-tsc --noEmit` or `npx svelte-check --fail-on-warnings` or `npx astro check`, `npx knip`, then the test runner | Bun or Node, then a frozen install |
| Python with uv | `uv run ruff format --check .`, `uv run ruff check .`, `uv run mypy src`, `uv run vulture src`, `uv run pytest` | `uv sync --locked` |
| Rust | `cargo fmt --check`, `cargo clippy --all-targets -- -D warnings`, `cargo machete`, `cargo nextest run` | The toolchain from `rust-toolchain.toml` |
| Go | `sh -c 'out=$(gofmt -l .) && test -z "$out"'`, `golangci-lint run`, `sh -c 'out=$(deadcode -test ./...) && test -z "$out"'`, `go test ./...` | `actions/setup-go` pinned by hash |
| Swift and iOS | `swift format lint --strict -r .`, `swiftlint --strict`, `periphery scan --strict`, then `swift test` or `xcodebuild test -scheme <App> -destination '<simulator>'` | A `macos-latest` runner |

Each command must exit with an error on a problem. Test that once with a planted problem.
`gofmt -l` and `deadcode` print their findings and still exit with 0, so wrap them as the Go row shows.
A repository with several parts lists the commands of each part, such as `lint` and `mobile-lint`.
Keep `tools/` checked: when the stack has other tools for these IDs, keep the Ruff, mypy, and vulture commands of `tools/` under the IDs `tools-format`, `tools-lint`, `tools-types`, `tools-unused`, and `tools-test`.
The required `unused` check runs the tool of the project's main language. A project in a language without such a tool keeps the vulture check of `tools/` as `unused`.
vulture matches by name, so it can miss an unused function that shares its name with a used one. Review still reads for dead code.

## Sources

Read on 2026-11-13. Versions came from npm, PyPI, crates.io, the Go module proxy, and GitHub releases.

- [Ruff formatter](https://docs.astral.sh/ruff/formatter/), [uv CLI](https://docs.astral.sh/uv/reference/cli/)
- [typescript-eslint and TypeScript 7](https://github.com/typescript-eslint/typescript-eslint/issues/12518), [State of JS 2025 tools](https://2025.stateofjs.com/en-US/other-tools/)
- [swift-format](https://github.com/swiftlang/swift-format), [ktfmt](https://github.com/Kotlin/ktfmt), [detekt releases](https://github.com/detekt/detekt/releases)
- [gitleaks](https://github.com/gitleaks/gitleaks), [Betterleaks](https://github.com/betterleaks/betterleaks), [osv-scanner lockfiles](https://google.github.io/osv-scanner/supported-languages-and-lockfiles/)
- [Git: submitting patches](https://git-scm.com/docs/SubmittingPatches), [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
- [GitHub community health files](https://docs.github.com/en/communities/setting-up-your-project-for-healthy-contributions/creating-a-default-community-health-file), [GitHub repository security quickstart](https://docs.github.com/en/code-security/getting-started/quickstart-for-securing-your-repository)
