# Environments

Each project has two environments: development and production. The same code runs in both. Two values decide the difference.

| Variable | Values | When it is missing |
| --- | --- | --- |
| `APP_ENV` | `development` or `production` | Production |
| `DEV_SHORTCUTS` | `true` or `false` | On in development |

A mobile app reads `EXPO_PUBLIC_APP_ENV` and `EXPO_PUBLIC_DEV_SHORTCUTS`, because Expo puts only `EXPO_PUBLIC_` values into the app.

Decision 0010 in the foundation template records the reasons.

## Rules

These rules are strict.

1. A missing `APP_ENV` means production. An unknown value, such as `prod` or `staging`, stops the app at start.
2. Production refuses `DEV_SHORTCUTS` with any value. The backend and the mobile app stop at start. The web server answers each request with an error.
3. Only `true` and `false` are values of `DEV_SHORTCUTS`. A value such as `1` or `yes` stops the app. The names are case-sensitive, so `app_env` is not `APP_ENV`.
4. One module of each stack reads both values. Read `APP_ENV` and `DEV_SHORTCUTS` nowhere else.
5. Each shortcut asks the `shortcuts` value of that module. Do not ask `NODE_ENV`, a debug flag, or a host name. `next build` sets `NODE_ENV=production`, also for a development deployment.
6. The server decides each check. A shortcut in a web page or a mobile screen only changes the screen, for example it fills in the code. The server accepts a shortcut only in its own development environment.
7. The production path is the default path. A shortcut is one condition at the check, not a second copy of the code.
8. Write two tests for each shortcut: one where development skips the check, and one where production runs it.
9. Show the environment in the interface of a development build, for example with a "Development" label, so that nobody takes it for production.

| Stack | Module | When it reads the values |
| --- | --- | --- |
| Backend | `src/<package>/core/settings.py` | `create_app()`, when the server starts |
| Web | `src/lib/environment.ts` | `src/instrumentation.ts`, when the server starts |
| Mobile | `src/config/environment.ts` | `src/app/_layout.tsx`, when the app starts |

## Who gets a release

`audience` in `PROJECT.json` says who sees a release of this project.

| Value | Meaning | Before a release |
| --- | --- | --- |
| `public` | Anyone can reach it: a website, an app in a store, a published package, or a service for visitors or customers | The user says yes each time |
| `internal` | Only the owner or the team can reach it | No extra yes |
| `none` | A merge or a command releases nothing | No extra yes |
| Empty | Nobody decided yet | Ask the user, then write the value |

A merge to `main` is a release when it starts a deployment. When a project has a public and an internal part, use `public`.

## Shortcuts

Development skips these checks. Production runs each one.

| Check | Development | Production |
| --- | --- | --- |
| One-time code by SMS, email, or app | Accepts any code | Accepts only the code that it sent |
| Email or phone verification | Marks the account as verified | Requires the link or the code |
| Sign-in | A development sign-in route signs in a seed user without a password | Does not register that route, and requires the real sign-in |
| CAPTCHA and bot checks | Passes | Runs |
| Rate limits and account lockout | Off | On |
| Outgoing email and SMS | Writes the message to the log | Sends the message |

A payment provider is not a shortcut. Development uses the test keys of the provider, and production uses the live keys.

To try the real check in development, set `DEV_SHORTCUTS=false`.

## Values and files

| Place | In Git | Holds |
| --- | --- | --- |
| `.env.development` | Yes | `APP_ENV=development`, `DEV_SHORTCUTS=true`, and local addresses. Never a secret. |
| `.env.development.local` | No | Personal values for local web and mobile work |
| The deployment platform | No | Each production value and each secret |

- The dev command of each stack loads `.env.development`: `uv run --env-file`, `next dev`, and `expo start`. A production build or start does not load it.
- A value of the shell or of the platform wins over a value in a file.
- Keep each secret out of `.env.development`. Pass a development secret to the command from the secret store. Web and mobile can also read it from `.env.development.local`.
- Do not create `.env.local`. Next.js and Expo also load it for a production build.
- Git ignores `.env`, `.env.production`, and each `.local` file. The `secrets` check scans `.env.development`.
- A mobile `EXPO_PUBLIC_` value is visible in the app bundle. Never put a secret in it.

## Deployments

| Deployment | `APP_ENV` | `DEV_SHORTCUTS` | Data and keys |
| --- | --- | --- | --- |
| Local | `development`, from `.env.development` | `true`, or `false` to try the real check | A local database and test keys |
| Development server for testers | `development` | `true` or `false` | Its own database and keys |
| Production | `production` | Not set | The production database and the live keys |

- Set `APP_ENV=production` in each production deployment. Then a development file that reaches production makes the app refuse to serve.
- Bun loads `.env.development` on its own when it runs a file. The web and mobile stacks hold `bunfig.toml` with `env = false`, which stops that.
- Keep `.env.development` out of a production image, for example with `.dockerignore`.
- A development deployment never uses a production database or a production key. A shortcut on production data opens each production account.
- Web: set the values in the production environment of the host. A `NEXT_PUBLIC_` value is fixed when `next build` runs.
- Mobile: `eas build --profile development` builds the development app, and `eas build --profile production` builds the store app. `eas.json` sets the environment of each profile. Put the production values in the EAS production environment.

## Tests

- Tests run without `APP_ENV`, so they run the production path. A test of a shortcut sets `APP_ENV=development` itself.
- The environment module of each stack comes with its tests from the new-project command.

## Sources

Read on 2026-11-20.

- [The Twelve-Factor App: Config](https://12factor.net/config)
- [OWASP Top 10 2025, A07 Authentication Failures](https://top10.owasp.org/2025/A07_2025-Authentication_Failures) and [A02 Security Misconfiguration](https://top10.owasp.org/2025/A02_2025-Security_Misconfiguration)
- [FastAPI: Settings and environment variables](https://fastapi.tiangolo.com/advanced/settings/) and [pydantic-settings](https://pydantic.dev/docs/validation/latest/concepts/pydantic_settings/)
- [uv: environment files](https://docs.astral.sh/uv/concepts/configuration-files/)
- [Next.js: Environment variables](https://nextjs.org/docs/app/guides/environment-variables)
- [Expo: Environment variables](https://docs.expo.dev/guides/environment-variables/) and [EAS environment variables](https://docs.expo.dev/eas/environment-variables/)
