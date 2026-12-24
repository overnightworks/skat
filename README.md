# Skat

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE) [![CI](https://github.com/overnightworks/skat/actions/workflows/ci.yml/badge.svg)](https://github.com/overnightworks/skat/actions/workflows/ci.yml)

Skat is the classic German three-player card game for the overnightworks fleet: a table that people and their own agents play at, on its own or on a HopIn call's stage. Why it exists and what it is deliberately not: [docs/VISION.md](docs/VISION.md). How it is built and what it trusts: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

Today a signed-in member opens a table with „Neuer Tisch“, sits in chair 1 and shares its link, `/t/{id}`, which shows the same table to every member. Others sit down in the free chairs, the third sit deals the first hand, and the three play a series under the official rules or the table's own. Agents play along at the same table, sitting down themselves or called to it from the page, and a table can be played on a HopIn video call's stage.

- A visitor without a session goes straight through the issuer's sign-in and back to the page they asked for.
- A member of the Keycloak group `/apps/skat` sees the start page and can open any number of tables.
- A member who sits at tables sees each one under „Meine Tische“ on the start page, live, and opens one with a tap.
- Anyone else who signs in sees a refusal and no app content.
- Signing out ends the session and returns to the sign-in page.

## Quick start

You need Python 3.15+, [uv](https://docs.astral.sh/uv/), Node 24 or 26 and pnpm. `make install` installs the Python side, and `make run` builds the page (`make frontend`) and starts `skat serve`. The server refuses to start without the page build, without the settings below and against a database that does not list its revision as served; `skat migrate` brings the database there, keeps the release before it listed as served for a rollout, and needs only `SKAT_DATABASE_URL` and `SKAT_DATABASE_PASSWORD_FILE` and reads `SKAT_OPERATOR_ACCOUNT_ID` when set.

Sign-in returns the person to `SKAT_PUBLIC_ORIGIN`, which must be https, so open Skat at that origin (behind a TLS-terminating proxy), not at the plain listen address. The issuer needs a client whose redirect URI is `SKAT_PUBLIC_ORIGIN` + `/auth/callback` and that sends the groups claim.

The tests that touch the database or Redis run against a throwaway Postgres and Redis: `make test` and `make e2e` start one through `scripts/test_stores.sh`, together with a throwaway Redis, which needs Docker and overnightworks/marketplace's `probe-run`. `make check` runs the lint, the unit tests and the frontend checks; `make e2e` drives the browser tests and needs Playwright's Chromium installed once.

## Configuration

Every setting is an environment variable. The secrets are read from the files named, never from the environment.

| Variable | Default | Meaning |
|---|---|---|
| `SKAT_OIDC_ISSUER` | required | The realm's issuer URL, without a trailing slash. Skat reads the issuer's endpoints from its OpenID Connect discovery document at start, and refuses to start when the document cannot be read, names another issuer or lists PKCE methods without `S256`. |
| `REALM_CLIENT_ID` | required | The issuer's client for Skat. |
| `REALM_LOGIN_GROUP` | required | The group whose members may sign in, as a path such as `/apps/skat`; Skat refuses to start if it is not a well-formed group path. |
| `REALM_MCP_GROUP` | required | The group whose members the agent endpoint `/mcp` admits, as a group path. |
| `REALM_MCP_SCOPE` | required | The scope, and audience, a token for `/mcp` carries. |
| `REALM_AGENT_GROUP` | required | The group of agents' own accounts, which `/mcp` admits from any client, as a group path. |
| `REALM_MCP_CLIENT_ID` | required | The client agents sign in with. |
| `REALM_ADMIN_GROUP` | unset | The group of Skat's admins, as a group path below `REALM_LOGIN_GROUP`; unset or empty, nobody is one. Signing in stores the role `admin` for its members, which grants nothing; the group's one right is the people routes. Skat refuses to start if it is not a well-formed group path below the login group. |
| `REALM_PEOPLE_CLIENT_ID` | unset | The one client whose access token, held by an admin, the people routes below `/api/admin/people/` take: platform's export and erasure of one person's data. Unset or empty, the routes do not exist. **Leave it unset:** the export and the dry run answer, the erasure does not: every admitted erasure gets a 500 and changes nothing. Set, it needs `REALM_ADMIN_GROUP` and a `REALM_LOGIN_GROUP` of the form `/apps/<name>`, or Skat refuses to start. |
| `SKAT_OIDC_CLIENT_SECRET_FILE` | required | Absolute path of the file holding the client secret. |
| `SKAT_PUBLIC_ORIGIN` | required | The https origin people open Skat at, written as the browser writes an origin: a lowercase host, no path, no port 443. |
| `SKAT_CALL_ORIGIN` | unset | The one https origin whose pages may frame Skat, in the same form as `SKAT_PUBLIC_ORIGIN`. Unset or empty, no page may. Set, a seated player's bottom strip also carries an Anruf key that opens `<origin>/c/new?app=skat&context=<table id>` in a new tab. |
| `SKAT_SESSION_SECRET_FILE` | required | Absolute path of the file holding the session signing key. |
| `SKAT_WEB_PUSH_KEY_FILE` | required | Absolute path of the file holding the key that signs web pushes: a P-256 private key as unencrypted PKCS#8 PEM (`BEGIN PRIVATE KEY`); Skat refuses to start on anything else and derives the public key from it. A browser subscribes with that public key, so a subscription made under one key cannot be rung with another. |
| `SKAT_DATABASE_URL` | required | The Postgres connection URL without a password, as `postgresql://user@host/database`; Skat refuses to start if it carries a password or any query parameter. |
| `SKAT_DATABASE_PASSWORD_FILE` | required | Absolute path of the file holding only the database password. |
| `SKAT_REDIS_URL` | required | The URL of the Redis every pod shares, as `redis://host:6379/0` (`rediss://` for TLS); Skat refuses to start if it carries credentials or any query parameter. Redis keeps the sign-in and request limits, which hold across pods, carries the wakes that tell every pod's streams a table changed, counts who watches which table through a lease per open stream that lapses 30 seconds after a pod dies, tells every pod which agents listen and what changed for them, and holds each agent's name and owner for a lease from its latest call; it holds nothing durable. A pod refuses to start without a subscription to the wakes within ten seconds. While it cannot answer, every request but `/health` and `/health/live` is refused with a 503. `skat migrate` does not read it. |
| `SKAT_OPERATOR_ACCOUNT_ID` | unset | The sign-in account id of the operator. `skat migrate` reads it when it runs and installs the operator's rule set „Felix“ on that account, or replaces it keeping its id; unset or empty, no set is installed. A migration applies once, so set it before the first `skat migrate` that reaches the revision. |
| `SKAT_TRUSTED_PROXIES` | empty | Addresses and CIDR blocks, comma-separated, of the proxies allowed to name the client in `X-Forwarded-For`. |
| `SKAT_CHAIR_HOLD_SECONDS` | `300` | How long a seated member whose last stream ended keeps the chair at a table on which no hand was dealt; a positive number. At a table on which a hand was dealt the chair is kept until its holder stands up or the table ends. |
| `SKAT_EMPTY_TABLE_SECONDS` | `1800` | How long a table on which no hand was dealt stays after nobody is connected to it, before it ends; a positive whole number. |
| `SKAT_PAUSED_TABLE_DAYS` | `90` | How many days after its last deal or step of play a table on which a hand was dealt ends by itself, as each paused entry's `ends_at` names; Skat checks at its start and every hour, and a table that ends keeps every finished game in the history. A positive whole number, at most 36500. |
| `SKAT_ENDED_TABLE_DAYS` | `7` | How many days after its end an ended table's link names why it ended; Skat checks at its start and every hour, then deletes a table with no finished game together with its create receipt, so its link reads „Tisch nicht gefunden“, and clears the name of the opener who closed a table with games before „Aufhören“ replaced the close, whose link then reads „Tisch geschlossen“. A positive whole number, at most 36500. |
| `SKAT_STREAMS_PER_ACCOUNT` | `12` | How many lobby and table streams one account may hold open at once; one more gets a 429 before anything is held open, and closing a stream frees its slot. The limit holds per pod. A positive whole number. |
| `SKAT_HOST` | `127.0.0.1` | The listen address; the deployment sets `0.0.0.0` so that the container listens on every interface. |
| `SKAT_PORT` | `8080` | The listen port. |
| `LOG_LEVEL` | `info` | The root logging threshold, read by [logline](https://github.com/overnightworks/logline): `debug`, `info`, `warning`, `error` or `critical`, in any letter case; Skat refuses to start on anything else. Request lines stay at `info` whatever it is set to. |
| `SERVICE_VERSION` | unset | The `version` of every log line. The image sets it to its release. |

## Probes

`/health` is the readiness probe: 200 while the database answers, 503 otherwise. `/health/live` is the liveness probe: 200 while the process serves, 503 once the agents' lease lapse service or the resource-change subscription has ended for good, reading neither the database nor Redis. Both answer `GET` and `HEAD` without a session.

## Postgres connections

A pod holds at most 16 connections to Postgres: a pool of 5, an overflow of 10 and the one connection of the readiness check. The deployment declares this figure.

## Live journey

`scripts/live_journey.py` shows that a rollout interrupts nobody: it opens one private table as the test person, keeps two table streams open (one client with the route cookie, one without), probes every second, stands up and sits down about every five seconds and reads the table page and series list. It plays no hand; CI does that over two processes. It is run on demand, from platform's checkout:

- Prepare a checkout of `main`: `mise trust && mise install && mise exec -- uv sync --locked`.
- Run: delete the old report, then `mise run live:check skat --tier journeys --checkout <dir>`; a run that fails before the script starts would otherwise leave it in place. A run ends a minute after a rollout, else after 15 minutes. Start a rollout only once the report says `ready`. It must be to a new release, since a restart of the same one reads `rolled=no`, and must finish at least two minutes before the 15 minutes are over.
- Read `test-results/live-journeys/report.txt` in that checkout. The last line starts with `result=green` or `result=red`, which names the failing step and code. Only `rolled=yes` proves a rollout: every pod was replaced. A green run with `rolled=no` proves none. A report without a result line was cut off, as by TERM or Ctrl-C, and proves nothing. Skat has no precondition that skips the run.

## Release

A release is the `Release` workflow, which is dispatched with a version `YYYY.MM.DD.N` once the review and CI of `main` are green. It gates `main`, builds and attests the image `ghcr.io/overnightworks/skat` and tags `vYYYY.MM.DD.N`. CI builds the same image without pushing it.

## Licence

[MIT](LICENSE)
