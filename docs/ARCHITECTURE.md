# Skat architecture

For an engineer about to change Skat; details live in module docstrings.

## 1. Context and Scope

Skat is a card table for a small circle of signed-in people and the fleet's agents, which play along through MCP tools. A table can sit on a HopIn call's stage, framed by its page.

Outside Skat: Keycloak signs people and agents in and says who belongs; Postgres holds everything durable; a Redis every pod shares carries what the pods must agree on but need not keep; hal composes the legal pages from Skat's part in `legal/`. Skat builds on FastAPI, Svelte and the fleet's libraries: webauth (sign-in), design (look, words), logline (logs), tandem (wakes, leases) and agents (MCP front).

```mermaid
flowchart LR
    person["Person's browser"] -->|"pages, /api, live streams"| skat["Skat pods"]
    call["HopIn call page"] -.->|"frames a table"| skat
    agent["Agent of the fleet"] -->|"MCP tools at /mcp, own token"| skat
    person -->|"sign in"| keycloak["Keycloak"]
    skat -->|"code exchange, groups"| keycloak
    skat -->|"tables, games, sessions, receipts"| postgres[("Postgres")]
    skat -->|"limits, wakes, presence leases, agent leases, listening agents, reactions, held answers"| redis[("Redis")]
    person -.->|"legal links"| legal["hallucinai.de legal pages"]
```

*Who is outside Skat and what crosses to them; from `skat.host.app` and `skat.store.redis_clients`.*

## 2. Building Block View

Each pod is one process serving the static SvelteKit build through webauth's page shell, the JSON routes, the server-sent-event streams and the MCP front. It refuses to start without the page build and the looks it announces, its settings, a subscription to the wakes and a database that lists its revision as served. It also serves the build's web manifest and its two icons, which make Skat installable: the page links the manifest with credentials, so they stay behind the session, and a build without them is refused. Skat installs without a service worker; it holds no offline copy.

```mermaid
flowchart TB
    pages["Browser: SvelteKit pages"] --> web
    subgraph pod["Skat pod"]
        host["host: settings, composition, server start"]
        web["web: sign-in gate, routes, MCP front, streams, presence, wakes"]
        store["store: Postgres adapter, migrations, Redis clients"]
        table["table: records, rules, views, TableService"]
        engine["engine: Skat's own rules"]
        host --> web
        host --> store
        web --> table
        store --> table
        table --> engine
    end
    store --> postgres[("Postgres")]
    store -->|"clients the host hands to web"| redis[("Redis")]
```

*The layers and their dependency direction; from the import-linter contracts in `pyproject.toml`.*

- **`skat.engine`**: Skat's own rules as pure code, from the deal to the valuation.
- **`skat.table`**: the table core. Records, the pure decision of every command, the views, and `TableService`, which runs each command as one transaction through a narrow port. Each receipted command is declared once beside its decision as a `CommandKind`, which `TableService.run` runs. The server's own steps (see Server steps below) are `ServerSteps`, which `TableService.server_steps` builds with the signals the service tells; the host reaches each through it.
- **`skat.store`**: those ports on Postgres, the migrations and the serving window, and the Redis clients.
- **`skat.web`**: the adapter: sign-in gate, routes, MCP front, streams, presence and wakes. Every route is marked as a tool or an exclusion with its reason; an undecided route stops the build. A receipted command's route is declared once as a mapping from its request to its command, and one owner builds its endpoint.
  The front also declares agents' skills extension and serves five skills, each the one file `SKILL.md` of a directory of `src/skat/web/skills/`, packaged with `skat.web`. `skat-rules` is the short core of the rules of Skat as this app plays them, read at join; it states facts of the rules, never strategy, and its size is held below a limit because it sits in every agent's history. `skat-scoring` holds the detail of value, Kontra and Re, Bock and the table options and no tool. `skat-endings`, `skat-ramsch` and `skat-series` hold the tools a table rarely needs together with the rules of their case (ending a game early, the Ramsch): each names its tools in its `metadata.tools`, so a runner that defers skill-named tools holds them only after a load. All four load on request. A skill file is the one owner of its group; the core is every seated tool no skill names, and the seated tool list is the same through every game moment whatever a group holds. An ask names the skills of its tools (`skills`), a group changes no right, and the lobby tools are in no group.
- **`skat.host`**: reads the settings, composes the app and starts uvicorn.
- **The frontend** (`frontend/`) builds into `src/skat/web/build` and decides no rule: it draws the server's view. Takt (`frontend/src/lib/takt/`) plays moments every seat sees alike from a seed; CSS owns where a card rests, Takt its seeded lie and travel, never a coordinate of the table. A look is one entry in `frontend/src/lib/looks/`, found through its registry, and reads the table only through the look-neutral contract in `frontend/src/lib/table/`: the scene it draws, with every accessible name, the intents a person's gestures become, the shared controls and the two live regions, the announcement of what the table says and the status line of a lost connection. It never reads a route, a store or the wire, not even for a type, and holds no live region of its own; ESLint holds both directions. Two kinds of look stand side by side. A whole-surface renderer draws the entire table from the scene, the room and the chairs included, and draws the room alone for a page without a running table (loading, a missing or ended table, a failed load); the composition in `lib/table/` builds the scene from the page's load, mounts the renderer and says what the page says aloud, so a new look is a new directory and nothing outside the layer changes. Such a look says where and never how: it marks the places and the parts a moment needs (the anchors, `lib/table/anchors.ts`), the moment layer of the composition (`lib/table/moments.ts` and the modules that call it) plays Takt's timelines on what is marked, and the look imports nothing of Takt and holds no duration. A moment that draws shapes of its own is an animation given as data: `lib/table/animation.ts` owns the format (closed shapes, roles and laws of motion with relative numbers) and compiles a spec to Takt's timelines in the motion set in force, `lib/table/shapes.ts` builds its shapes through the DOM API alone, and a look's built-in specs, one per emote, are typed data in its directory. The moments at a chair (the stamp's slam, the cowbell's swing, the coasters' hop) are specs of the same format that draw no shapes and move the parts the look marks there; the look's entry hands them to `lib/table/chairMoments.svelte.ts`. No fact and no key waits on a mark: a look that marks nothing still shows every fact and frees every key when the stage's timers end. Only `lib/table/anchors.ts` and `lib/table/moments.ts` hold a DOM element; ESLint keeps `partAt` inside that boundary while callers outside read plain boxes through `boxAt` and presence through `markedAt`. A table style's look announces its style and the objects it draws in its directory's `manifest.json`; the registry pairs each manifest with its entry by `import.meta.glob`, so a new look touches no registry line, and a manifest without an entry or a furnishing whose object its manifest lacks fails the build. The build writes the manifests' style and objects to `looks.json` at its root, which webauth's shell does not serve and Skat reads itself at its start (`skat.web.look_manifests`); the refusal names the file, the cause and `make frontend`. The style route admits the styles of `looks.json`, and the throw route and `throw_reaction` admit the emotes of `Reaction` and its objects; each stores or relays what it admitted as given, at every table whatever its style, and the throw route lists them in the tool's schema and names the objects in its text. Choosing a style is no agent tool. The registry decides which look a table is drawn in: a style id it knows, else the default the server names through the wire. A thrown id that is no emote is a tap on an object, drawn where a look draws one and otherwise silent and unnamed. „Unter der Lampe“ (`looks/lampe/`) is the first and is under construction: a device shows it in place of today's surface only after its person turned on the device switch in the style panel, a stopgap that goes when the look is complete. Today's surface is the frozen predecessor that goes with it: the table page's markup, the table's components in `lib/ui/` and the flat table in `looks/flat/`, whose two entries name an in-felt renderer and the furniture of a table style; the card back, the backdrop and the ambience still branch on the style there. It gets no new caller and no hardening.

## 3. Runtime View

```mermaid
sequenceDiagram
    participant C as Client
    participant W as web
    participant T as TableService
    participant P as Postgres
    participant R as Redis
    participant S as Streams, every pod
    C->>W: route or MCP tool call
    W->>T: command, actor, command id
    T->>P: lock row, look up receipt
    T->>T: decide purely
    T->>P: write, bump version, store receipt, commit
    W-->>C: outcome
    W->>R: publish wake table:id
    R-->>S: wake that table's streams
    S->>P: read each viewer's view
    S-->>C: new view if changed
```

*A command changing a table, the core flow; from `TableService`, `skat.web.wakes` and `skat.web.streams`.*

- **One locked transaction, then a publish.** A command locks the table's row, replays its receipt if one exists, decides purely, writes, bumps the version and stores the receipt. A move names the version the client saw; an old one is refused `stale-version`. Only a commit wakes streams.
- **A wake carries no data.** It names a topic, crosses pods on tandem's channel and makes a stream read again; a stream sends only a read whose digest changed. The 15-second heartbeat catches a lost wake, and a pod whose subscription returns after a break wakes every stream.
- **A wait and a nudge are stored.** The table keeps the time its version last changed, which the service stamps in the commit that moves the version, and a chair keeps the nudges made at one version. A nudge is decided under the table's row lock, moves no version and stores no receipt, so a stream compares the time of each chair's nudge beside the version and the turn statements, and every pod reads one wait and one count; the asks due, the agent's revision and whether a seat may nudge are derived from them on each read with the service's clock. The time the next ask's pulse falls due is stored beside the wait, on the same clock, and swept by every pod; it decides only who tells the agent and when, never what the agent reads.
- **An agent's call is an in-process request.** The front runs the marked route with the agent's token, so every middleware, limit and check applies as for a browser. An agent holding a chair is offered one fixed tool list that stays the same through a game, the lobby's list when it holds none; a route refuses a tool the table's rules do not allow now. The list leads every request, so a tool's description says what it does and points at the ask and the answers: the ask lists the legal choices, a refusal gives the reason, and only `read_table` names fields of the table answer; a test holds the list's size, and the size of the tools no skill names, below a limit.
- **Server steps** (a chair hold running out, the next deal after a hand, an empty table ending, an ask's pulse) run from every pod's sweeps over deadlines in Postgres and decide again under the table's row lock, so two pods or a repeat change nothing twice. A stream's leave, which stores a chair hold, takes that lock in share mode and reads only whether the account sits there, so the leaves of a closing pod run side by side and a command waits for them.

Sign-in is webauth's OIDC code flow. The app's start reads the issuer's endpoints once through webauth's discovery and refuses to start when it fails. A page asked for without a session goes straight to the start route with `next` naming it, and the person lands there after signing in. The issuer refuses to be framed, so a framed call-mode table signs in through a separate window (`frontend/src/lib/callSignIn.ts`) from the framed call sign-in page, which `/login` chooses for a call-mode `next` unless the request says `Sec-Fetch-Dest: document`: a missing or other value counts as a frame, so a frame is never left blank.

A framed table's listener for the call's `hello` stays for the page's life. The first `hello` drops the page's own bar and blocks the stage's taps for one second; every later `hello` leaves the bar alone, empties the placed set and asks for a full `seats`.

A framed table tells the call where each chair is. After the call's `hello` it posts `seats` to the call origin, never `*`: one entry per occupied chair, in seat order and at most three, each with the chair's person key and its tile's box, shape and corner radii (`frontend/src/lib/callSeats.ts`, `frontend/src/lib/ui/CallSeats.svelte`). The call answers with `placed`, the person keys whose video it places, and a chair is see-through only while its key is in the last `placed` and in the last posted entry and the chair still holds the occupant it held then, so a freed or taken-over chair never shows the previous video. A see-through chair has its box cut out of the page's backdrops by a `clip-path`; its marks, name and coaster lie on the video. The person key is the hex SHA-256 over `hallucinai/skat/person-key/v1`, the issuer, the occupant's account id and the table id, joined by NUL; `GET /api/tables/{id}/person-keys` answers it per occupied chair under the table read's admission, names no account and is no agent tool. While the keys are older than the view, the call keeps its last layout, so an ordinary table event never blinks a video shut; a failed read, an ended table or a gone table posts `seats: []`.

## 4. Deployment View

Skat runs from the image the `Release` workflow pushes to `ghcr.io/overnightworks/skat`. Any number of pods share one Postgres and one Redis. `skat migrate` alone changes the schema, under an advisory lock; `skat serve` never migrates.

A rolling update runs pods of two releases on one database, so shared data stays readable for the release before:

- **Expand, then contract.** A migration only adds. A step that drops or changes what an older release reads declares `CONTRACTS = True`, is the first migration of its release and drops only what the release before no longer reads; a list check on a column the same step adds, which holds the column's default or whose column has none, is an addition, because the release before never writes that column; so is a format check that replaces a list when every value of the list meets the format. `tests/store/test_migrations_expand.py` fails on an undeclared contraction, and `make lint` fails when the migrations since the newest release tag hold a contraction that is not their first or a second one.
- **Admit, then write.** A release writes no persisted value the release before cannot read. A new value of a closed column is admitted in one release (`one_of` lists it, a `<column> <> ALL (ARRAY[...])` check keeps it out) and written in the next; a column checked only for its form (`tables.style`) takes a new value in the release after the one whose reader takes any well-formed value; likewise a meaning an `UPDATE` rewrites, receipt payloads, wake addresses and Redis formats. `tests/store/test_schema_values_one_release.py` checks the CHECK lists against the newest release tag.
- **A hand lives in `hand_steps` and `hands`.** The steps of a table's latest hand and its standing state are read and written there alone (`store/hand_log.py`). `hands.stamp_version` is no longer written and no statement names it, as every statement on `hands` lists its columns, so a later release drops the column while this one still serves.
- **The serving window.** `serving_revisions` lists the revisions that may serve. `skat migrate` writes it with its steps: a run that only expands lists its starting revision beside the new head; a run whose contracting step is not its first lists the head alone. A pod starts only if its revision is listed and turns unready once it is not; `tests/host/test_main_serving_revisions.py` proves it with real processes.

Redis holds nothing durable: its restart resets the limit windows and each pod re-reads its streams. While it cannot answer, every request but `/health` and `/health/live` gets a 503. `/health` reads only the database and is the readiness probe; `/health/live` is the liveness probe and reads neither: it answers 503 only once the presence reports the pod dead, that is the agents' lease lapse service ended unexpectedly or the resource-change subscription failed for good, which only a restart cures; a probe that read the database or Redis would restart every pod for an outage no restart cures.

## 5. Crosscutting Concepts

### Trust

- **A person's browser** controls everything it sends. Skat trusts only the session, from which the acting account always comes; a state-changing request needs same-origin provenance; requests are rate-limited per address across pods. Without a session one reaches only `/health`, `/health/live`, the sign-in pages and routes, Keycloak's logout POST, the build's immutable bundle and version file and the MCP metadata document, the pages and files for `GET` and `HEAD` only.
- **Keycloak** decides membership: the group `/apps/skat` admits, and nothing makes anyone an admin. Skat trusts signed tokens from its one issuer and adds no rule on which clients may mint its audience.
- **An agent** is its own account, never its owner's. Its token needs the group `/agents` with an owner and a name, the group `/apps/skat/mcp` and the scope `mcp-skat`; it is valid at `/mcp` and the marked routes only, and `/mcp` refuses it with an Origin, so no browser reaches it. Only that agent reads its standing and table views.
- **Calling an agent** needs the group `/agent-adders`, read fresh from the issuer at the act; sending a seated agent away needs that group or being the owner its chair stores. The control's rows carry a derived key, never an account id.
- **A table's id** is an unguessable link, not a secret. A **rule set** is read only by the account that saved it.
- **A table's cards** reach a viewer only through the view built for that viewer's seat (`skat.table.views`), so no route or tool can leak a hidden card.
- **The call origin** (`SKAT_CALL_ORIGIN`) alone may frame Skat; framing grants it nothing, though a compromised one could trick people into clicks and misplace videos with `placed`, which controls only which chairs are see-through and reads nothing of the table. The person key is an unkeyed pseudonym: whoever holds the subjects (the call's server, the realm's admins) can derive and link it across tables; to anyone else it is opaque.
- **A web push address** is chosen by the client, and a server that posts to any address a client names can be aimed at its own network. So Skat stores an address only at the push services of the browsers' makers, listed in `skat.web.web_push_target`, and stores the form rebuilt from its parsed parts, which no second parser reads as another host.
- **The proxy hops** in `SKAT_TRUSTED_PROXIES` may state the client address.
- **The shared Redis** holds client addresses, table and account ids and agents' names and owners, each only briefly. Whoever reaches it can spend or clear limits and show a false agent name or owner, or end an agent's lease, but cannot seat an agent or grant a call.
- **The page build** is part of the image. The ids of its `looks.json` reach the style and throw routes' admission, `tables.style` and the MCP tool's text, bounded by `LOOK_ID_PATTERN`.
- **The operator's settings and secret files** are trusted fully. Secrets come from files, never the environment; a wrong setting is named, never echoed.

### Persistence

Postgres holds every table, its running hand as append-only step logs replayed through the engine, the finished games, receipts and sessions. A finished game is never deleted, and an ended table with games stays; one without games is forgotten after `SKAT_ENDED_TABLE_DAYS`. Every command a person or an agent sends stores a receipt under (account, command id), so a retry replays its first outcome. Sessions are stored under the SHA-256 of their id, so a dump yields no usable cookie.

About a device Postgres holds only what its browser hands over to be rung, one row per browser: the push address, the two keys a message is encrypted for, the language, the account and when the row was last stored. An account keeps the ten rows stored most recently and removes one of its own by id. Nothing is sent to them yet.

### Presence and Redis

Who is at a table lives in Redis, never in Postgres. Each open stream holds a tandem lease; a dead pod's people drop out when their leases lapse. An agent holds no stream: each admitted call at `/mcp` renews the agent's lease in Redis through agents' `MemberLeases` over the shared place store, the same lease that keeps its name and owner, so every pod counts the agent present where it sits. A call whose renewal fails answers 503 and runs nothing. A lease that lapses unrenewed is handed to exactly one pod, which stores the chair hold at each table the agent sat at and stamps the wait of an undealt table nobody is at; the lapse is handed again while that fails or the presence stopped. A lease that starts, an unseen generation, clears the agent's holds, since a hold stored for an earlier stay has no meaning once the agent is back. Every resync of the wake channel notes the undealt tables that have no wait started, since a lapse may have fallen into the gap of a lost subscription. A Redis restart leaves the agent roster unsettled for one lease span, in which the freeing of a hold drops it and keeps the chair for an agent the roster lists, and waits for one it does not list. Where presence decides something destructive, the roster is read under the table's row lock, and an unreadable roster frees and ends nothing. An away member's chair hold, the pause before the next deal and an empty table's wait are deadlines in Postgres on the database's clock, swept by every pod; the pulse that asks an awaited agent again is one on the service's clock, the one that stamps the wait.

The state of the pods that no database row holds sits in Redis under the prefix `skat`, each key with its own expiry and no fallback: a Redis that cannot answer fails the request that needs it, and a restart loses what the keys hold, which is shown or asked again.

| Key | Holds | Expiry | Failure |
| --- | --- | --- | --- |
| `skat:reactions:table:<table>` | The table's shown reactions, a sorted set by throw time, at most `REACTION_SHOWN_AT_MOST` | `REACTION_SHOWN_SECONDS` after the last throw; reads leave out older members | A throw fails its request, a read fails the request or stream that needs it |
| `skat:reactions:account:<account>` | The account's throws within `REACTION_WINDOW_SECONDS`, the per-person rate limit over all tables | `REACTION_WINDOW_SECONDS` | A throw fails the request, never passes unlimited |
| `skat:reactions:seq:<table>` | The table's last reaction number, so numbers only rise | A day after the last throw | Written in the throw's one atomic script on Redis's own clock, so it fails with the throw |
| `skat:calling:held:<session>` | Whether the session's person may call agents, as the issuer last said | The session cap for a read answer, `DISPLAY_REFUSAL_HOLD` for a refused read; a call's fresh read replaces it | A read or a write fails the control read or the call; the issuer is not asked in its place |

### Agents at the table

- **An agent acts like a person at a table, with one join condition:** a person not known yes to agents and an agent never share a table. `skat.table.sharing` asks agents' pure `agents.sharing` over the list platform serves, which the app reads through one callable and keeps no copy of: a person's sit is refused while an agent holds a chair, an agent's `sit_down` and accept are refused while a person who holds a chair or an open stream there is not known yes, and under no valid list both are refused too, since an unreadable list is unknown and never a person's no. The table knows its agents from how it seated them, so a missing list hides none. The refusals are decided under the table's row lock like every sit; they are no outcome, so no retry key keeps them, and an accept refused for a person's no ends its invitation while one refused under no list leaves it standing. A refused person's answer names the page at the issuer where she says yes, an agent's names nobody. `agents.calling` reads the same admission at the call and at the accept: where such a person sits or watches, the call is refused as not everyone agreed and writes nothing, while the agent's row stays available and a press answers the refusal.
A table is a member place: an agent is a member while it holds a chair there or an open invitation to it (`skat.table.member_place`). It reads `member://standing`, its tables' views and their windows of numbered acts, and is told when a commit changes one. A view rests at every version that waits for nothing from the agent: revision 0, `awaits_you` false, an empty state and no trace, the same after another seat's act. Where the table waits for the agent, the state is the ask alone (`skat.web.ask_answer`): the version every named tool takes, the waiting case, the tools that answer it, the choice they pick from (legal cards, the cards to put back, the next bid, the Kontra word, the request, or the series and result the next hand follows), the auction plan in force, the member that nudged it and the open cards of other seats; a card ask also holds the agent's whole remaining hand (`own_cards`) and the game in force (`game`: the declarer's seat and declaration as the table answer shows them, or `ramsch`); never chairs or options, which the window's lines and `read_table` tell. `read_table` at `/mcp` is the table answer without its null, false and empty members, and every refusal at `/mcp` leaves them out too, so only a sit into a taken chair names a `holder_name`; the page's routes answer them all. The answer to an agent's table move (`{done, version}`) and the refusal of one (`{reason}`) add the same ask under `ask` while the table waits for the agent, so an agent that was asked can act again without reading the view; a take adds the `skat` it showed and, while the hand runs on, a card that completes a trick the `trick_taker`. The revision of an ask follows the version, the asks due again and the nudges. A person calls an agent to a table or sends it away from the page; agents' pure `agents.calling` decides both, on the facts `skat.table.member_place` reads from the table and the member book, and also decides a row's offer and the state it is drawn in (an agent refused for the admission stays an available row, and a press answers the refusal's token), the ended call a book entry keeps and tells only its inviter, the control's `shown` and `full` (full exactly when no chair is free, whoever listens), the row key and the tokens of the answers; skat keeps how long it keeps an ended call (`ENDED_CALL_KEPT`), the whole-second count of an open invitation and the store, whose `member_book` row holds an invitation or an ended call. An open invitation ends when it expires, when the agent accepts, when the agent declines it as busy (at once, with no lease, the epoch kept; decided under the agent's book row lock), or as owner away when its owner leaves: a seated owner has left when their chair's hold falls due while they are away, an owner without a chair when their last stream at the table ends. The other ends are decided under the table's row lock, and every end tells the agents; a seated owner who resumes within the hold keeps the invitation, and an accept meanwhile is refused as owner away. The window's generation names the member's stay at the table: a stay runs from the commit that seats it, by an accept, `sit_down` or `open_table`, until the member stands up or is sent away. Its chair stores the table version its seating produced, which only grows, so no two stays of one account at a table share a generation, and reads, reconnects and restarts within a stay give the same one. A seated agent states its turn with `set_turn_state`, which its chair keeps until the holder changes. An accept that names `keep_days`, the days the agent's runner keeps what it remembers of its stay, has the chair keep them with the owner until the holder changes; an agent that sits by `sit_down` or `open_table` names none, and the table's view tells the period to every viewer, so the new look shows it beside the AI mark. It says once with `continue_after_every_result` that its chair continues after each result: the chair, which keeps the word through hands and series and until the holder changes, is ready in the commit that makes the result, so the view rests where the agent would only have said „Weiter“; the ask names the word as `continues` while it stands. A seated person says the same word with the „immer weiter“ switch of the new look's result card and takes it back with `stop-continuing`, which brings the chair's „Weiter“ back while a result stands; the own chair's answer carries it as `continues`, and it lapses with the chair's holder as an agent's does and, unlike an agent's, with the series it was said in: the deal of the next series clears it. A result that ends the series waits for „Neue Serie“, and a standing proposal to end it holds the next deal, word or none, until its answers or its minute end it; a result already pending when the word is said counts at once. The window tells each member only what an act showed it, by seat and position and never by a person's name, since the record keeps no names from the deal: the deal line names the dealer, every seat's position, the member's own seat and its ten dealt cards; the taker's take-skat and put-back lines, a Ramsch stage's too, name the two cards in the taker's own window alone; the line of a card that completes a trick names the seat that took it. A hand passed in at a table without Ramsch is over and the record drops its cards, so from then on its deal line names the seats and no cards. A seated agent also sets its auction plan with `auction_plan`, a limit held to, a pass ahead, a jump to one value said at once as its next bid, or null: the table steps it in the commit that would have woken the agent, one set off turn raises no version, and play refuses it.

An agent's standing at a table is `ACTIVE` or `PAUSED`; the fleet's runner counts only `ACTIVE` standings as busy and cancels a turn at a `PAUSED` place, so a table nobody plays at must not hold its agents busy. A dealt table keeps its chairs when everyone leaves, and is `PAUSED` while it cannot move without a person: no person seated there streams at it in the shared roster and a chair is open or held by a person. A table whose every chair is an agent's moves on its own and stays `ACTIVE`. Agent leases and viewers without a chair do not count (`waits_for_a_person` in `skat.table.rules`), and a roster that cannot be read or has not settled since a Redis restart leaves the standing `ACTIVE`, since a busy agent is harmless and a paused fleet is not. The `accept_invitation` reply takes its state from the same decision.

A `PAUSED` agent makes no calls, so its lease lapses and only a signal wakes it. Skat tells the agents seated at a dealt table that `member://standing` changed, without testing whether the state flipped, on every commit that changes who sits there, on every arrival of a seated person's stream, and on every end of one: the lapse tandem queues for each ended stream lease, handled on any pod, which raises when its read fails and is handed again. A Redis restart loses that queue, so a stream that dies during the outage leaves the agent `ACTIVE` until the next commit or arrival; a signal that cannot be published is logged only.

### Observability

logline owns the record: JSON lines on stdout, one per request. A timed step writes one `<noun>.ended` line with `duration_ms` and `outcome`. Skat logs ids and references, never contents; tandem's lease lines name the member. A table stores the `traceparent` of the request that moved it to its version and of each act of its latest hand, so an agent's view and window point to their request.

### Texts

`frontend/src/lib/catalogs/de.po` owns every visible text by key; further languages are catalogs beside it, translated by a model with no human gate. A varying text is one whole sentence with named gaps; no code joins texts.

### Proof strategy

Unit tests cover the logic, with a fake issuer for sign-in. Store and end-to-end tests run against a throwaway Postgres and Redis, never SQLite; end-to-end tests drive real Chromium against a real server. Branch coverage is judged at 100 % over all layers, the frontend's merged in.

## 6. Constraints and reasons

- **The layer rule.** `host` depends on `web` and `store`, which know nothing of each other; both depend on `table`, and `engine` sits below `table`; never the other way. import-linter enforces it, and a second contract keeps `skat.table` and `skat.engine` free of every framework, driver and adapter, except agents' pure `agents.calling` and `agents.member`, which decide calling for every app. So the rules stay pure and testable without a process.
- **A strict content security policy:** no inline script, style or handler; only the shell's bootstrap and the call sign-in page's script, admitted by hash.
- **The Python path constants, token enums and table answer models own the browser's paths, tokens and answer types, and the engine owns the trump order;** `make wire` generates the TypeScript, trumps and rank orders included, so a drifting path, token, answer shape or card order fails a check, not a page.
- **The test issuer** exists only in tests.

## 7. Not chosen

- **Skat's own sign-in:** webauth is the fleet's one implementation of sessions and admission; a need it cannot meet reopens it.
- **Another audio format for the voice than MP3:** every browser's Web Audio decodes MP3 ([MDN's audio codec guide](https://developer.mozilla.org/en-US/docs/Web/Media/Guides/Formats/Audio_codecs#mp3_mpeg-1_audio_layer_iii)); tests drive only Chromium, so Safari rests on that source.
- **Failing open while Redis is down:** it would change webauth's security default.

## 8. Risks and Technical Debt

- The expand and admit-then-write checks read the schema, not the meaning of data: review alone judges a column checked for its form only (`tables.style`), compound CHECKs (among them `played_open`, `abort_yes_seats`, the `give_up_*` relations on `hands` and an offer's relation to its ask, which only the writer holds, and the relations among a chair's nudge columns: all three set or none, the seats 1 to 3 without a NULL, never the chair's own), columns without a CHECK, a rewriting `UPDATE`, receipt payloads, wake addresses, Redis formats, and those of tandem, agents and webauth on a bump.
- Each presence read lists every open stream's lease, as tandem has no roster per table; tandem, not Skat, emits `lease_roster_read.ended`, which shows its growth.
- A Redis restart loses the queue of lapses, so a lease that lapses during the outage stamps its table only at the next resync of the wake channel or pod start. Two overlapping fresh group reads of one session rely on the issuer's refresh-token reuse: where the issuer refuses it, the second call answers `try-again` and writes nothing, and the first call's invitation stands.
- A session's refresh and ID tokens are stored in plain text, because encrypting them needs a third secret on the same pod; a dump of `sessions` with the client secret mints access tokens until expiry.
- Every agent call and sign-in entry takes one database-wide advisory lock, so they queue.
- The host passes no list of who said yes to agents yet, so the app has not adopted the join condition and seats as before.
- A person's sessions are bounded only by their expiry, and account rows are never removed; both are small.
- The table record, its views and the `tables` row hold the table and hand state in one type each; the seat count is stated in the engine, the table core and the store separately.
