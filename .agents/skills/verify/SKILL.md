---
name: verify
description: Run ade as a user does and check a change in it. Use it before each commit that changes what a user, the accounts API, the site or a stored file can observe, and each time someone asks if a change works. This skill is not the `ade verify` command.
---

# Verify a change

This skill says how to start ade and how to walk through each feature.
Tests show that the code does what the tests say. This skill shows that the product works.

CAUTION: Run ade only through the `ade` function below. A run against the real home changes the setup of every agent on this machine.

## Start the CLI

1. Install: `npm ci && npm ci --prefix site && npm ci --prefix server`
2. Build: `npm run build`
3. Make a temporary home with two agents and one server that ade does not own:

   ```bash
   W=$(mktemp -d); H=$W/home; P=./examples/starter
   mkdir -p "$H/.claude" "$H/.codex"
   printf '{ "mcpServers": { "own": { "command": "true" } }, "note": "keep" }\n' > "$H/.claude.json"
   printf 'model = "x"\n' > "$H/.codex/config.toml"
   cp -R "$H" "$W/before"
   ade() {
     env -i PATH="$PATH" HOME="$H" NO_COLOR=1 \
       ADE_API_URL=http://127.0.0.1:8790 ADE_SITE_URL=http://localhost:3197 \
       node "$PWD/dist/cli.js" "$@"
   }
   ```

4. Ready when: `ade harnesses` shows paths, and `ade --version` prints the version.
5. Stop: `rm -rf "$W"`

`env -i` matters. Variables such as `CLAUDE_CONFIG_DIR` and `CODEX_HOME` point to the real setup.
`PATH` stays, so ade can start a real `claude` or `codex` command for a profile with plugins. It then uses the temporary home.

## Start the accounts API and the site

This needs PostgreSQL on `PATH`, but no real key. The login stand-in signs each login in as the user Demo.

1. Make sure that the ports 5433, 4010, 8790, and 3197 are free: `lsof -nP -iTCP -sTCP:LISTEN`
2. Start a temporary database:

   ```bash
   initdb -D "$W/pg" -U ade -A trust -E UTF8
   pg_ctl -D "$W/pg" -l "$W/pg.log" -w start \
     -o "-p 5433 -c listen_addresses=127.0.0.1 -c unix_socket_directories=''"
   createdb -h 127.0.0.1 -p 5433 -U ade ade
   ```

3. Start the login stand-in, the API, and the site, each in its own terminal or in the background:

   ```bash
   FAKE_WORKOS_HOST=127.0.0.1 FAKE_WORKOS_URL=http://127.0.0.1:4010 node server/dev/workos.ts
   ```

   ```bash
   PORT=8790 DATABASE_URL=postgres://ade@127.0.0.1:5433/ade \
     ADE_SITE_URL=http://localhost:3197 ADE_PUBLIC_API_URL=http://localhost:3197/api \
     WORKOS_API_URL=http://127.0.0.1:4010 WORKOS_API_KEY=local-dev-api-key \
     WORKOS_CLIENT_ID=client_local WORKOS_COOKIE_PASSWORD=local-development-only-cookie-password \
     node server/src/main.ts
   ```

   ```bash
   ADE_API_ORIGIN=http://127.0.0.1:8790 npm --prefix site run dev -- -p 3197
   ```

4. Ready when: `curl -s http://localhost:3197/api/health` prints `"ok":true` and `"auth":true`.
5. Stop: end the three processes with Ctrl-C, then run `pg_ctl -D "$W/pg" stop`.

`server/dev/compose.yml` starts the same parts in Docker. Read `docs/development.md` for it.

## Check a change

1. Start the parts that the change touches.
2. Find each flow below that the change touches. Walk through it, step by step.
3. Try the case that must fail. Make sure that it fails in the right way.
4. Look at one flow near the change that must stay the same.
5. Show the evidence: the command output, the response, or a screenshot. A sentence that says "it works" is not evidence.
6. Report each step that you did not run, with the reason.

## Keep this skill current

Do this on the same branch as the change.

- A new capability in `openspec/specs/` gets a flow here with the same name. The `verify` check fails without it.
- A changed behavior changes its flow. The review checks this.
- A removed capability loses its flow.
- A step that failed for a reason outside the change gets the fix here, so the next run does not lose the time again.

## Flows

### plan-apply-revert

1. Run `ade plan --profile $P`. It shows 7 creates and exits with 0. `diff -r "$W/before" "$H"` shows nothing.
2. Run `ade apply --profile $P --yes`. It prints "Applied 7 changes" and a record ID.
3. Run `ade plan --profile $P` again. It prints "No changes" and "7 already match".
4. Open `$H/.claude.json`. It holds `context7`, and it still holds `own` and `note`.
5. Run `ade revert --yes`. The new files and links are gone, and `$H/.claude.json` has the same values as in `$W/before`. Its line breaks can differ, and `.local/state/ade` stays.
6. Must fail: run `ade apply --profile $P < /dev/null` without `--yes`. It exits with 2 and writes nothing.
7. Must fail: use `examples/starter` without `./`. ade says that the name is also a GitHub repository, and exits with 2.

### drift

1. Apply the profile. Then change the URL of `context7` in `$H/.claude.json`.
2. Run `ade status --profile $P`. It marks the entry with `!` and prints "1 managed entries changed outside ade."
3. Must fail: run `ade apply --profile $P --yes`. It exits with 1, names the entry, and asks for `--force`.
4. Run the same command with `--force`. The URL is right again.

### capture

1. Add `"env": { "DOCS_API_KEY": "made-up-value" }` to the server `own` in `$H/.claude.json`.
2. Run `ade capture --out "$W/captured"`. It lists the secret `DOCS_API_KEY`.
3. Run `grep -r made-up-value "$W/captured"`. It finds nothing. `ade.json` holds `${secret:DOCS_API_KEY}`.
4. Must fail: run the capture again with the same folder. It exits with 1, because the folder is not empty.

### share-and-trust

1. Run `ade share --profile "$W/captured" --repo example/setup --out "$W/ADE.md"`. It prints a digest.
2. Run `ade verify examples/single-file/ADE.md`. It prints "The ADE.md is valid: 3 files."
3. Must fail: run `sed 's/context7/context8/' examples/single-file/ADE.md > "$W/changed.md"`, then `ade verify "$W/changed.md"`. It exits with 1 and names the hash and the digest.
4. Must fail: run `ade apply ./examples/single-file/ADE.md --yes`. It shows what the file does, says that the source is not trusted, and exits with 1.
5. Run the same command with `--trust`. It applies the file. Then run `ade revert --yes`.

### accounts

1. Run `ade login`. The stand-in confirms the code without a click, and ade prints "Logged in as @demo."
2. Run `ade push --profile $P`. It prints 4 items, and all 4 are hidden.
3. Run `curl -s http://localhost:3197/api/v1/users/demo`. `items` is empty.
4. Log in as the owner, and show one item:

   ```bash
   S=http://localhost:3197
   curl -s -L -c "$W/jar" -b "$W/jar" -o /dev/null "$S/api/auth/login?returnTo=/dashboard"
   curl -s -b "$W/jar" -X PUT -H "origin: $S" -H 'content-type: application/json' \
     -d '{"items":{"mcp:context7":true}}' "$S/api/v1/me/visibility"
   ```

5. Repeat step 3. `items` holds `mcp:context7` only.
6. Run `ade apply @demo --yes`. It must fail with "is not trusted". With `--trust` it makes 2 changes. Then run `ade revert --yes`.
7. Must fail: repeat the `PUT` with `origin: https://other.example.com`. The API answers "The request did not come from the ade site."
8. Must fail: run `curl -s "$S/api/v1/me"` without the cookie file. The API answers "Log in first."
9. Run `ade logout`. `account.json` in `$H/.local/state/ade` is gone.

### api-configuration

1. Start the API with only `PORT` and `DATABASE_URL`. `/health` prints `"auth":false`, and `/auth/login` answers 503.
2. Must fail: start it with `WORKOS_CLIENT_ID` and without the other two WorkOS values. It stops, and names the three variables.

### site

Use a browser at 1280 pixels or more. Make sure that the console shows no page error.

1. Open `http://localhost:3197/`. The page shows "Own your agent setup" and the install command.
2. Open `/dashboard` without a login. It shows "Log in with GitHub".
3. Select it. The dashboard shows "Demo" and each item of the last push with a switch.
4. Switch on "Show Harnesses on your page", and select "Save changes". The count goes up by one, and `/api/v1/users/demo` holds the new item.
5. Open `/demo`. It shows only the items that are on. `/demo/og.png` is a PNG image.
6. Open `/community`. It lists Demo.
7. Must fail: open `/nobody-here`. It answers 404.

## Not run yet

- `ade remote <host>` needs a second machine with SSH and Node.js 22 or later. The tests in `test/remote.test.ts` cover the protocol without SSH.
- Plugin commands and patches need the real command of each agent. The tests cover them with stand-ins.
- The Cloudflare build of the site needs `npx opennextjs-cloudflare build`, and only a deploy proves it.
- The real WorkOS login and the real GitHub login need production keys.
- Windows runs only in CI.
