---
title: HTTP API
summary: The kt serve REST endpoints and WebSocket channels, with request / response shapes.
tags:
  - reference
  - http
  - api
---

# HTTP and WebSocket API

How to use the in-package FastAPI server (`kt web`, `kt serve`,
`python -m kohakuterrarium.api.main`) from a program: conversations, answers, the
chat protocol. The list of all routes is on [its own page](http-routes.md).
The API drives the Vue SPA and is suitable for any client that wants
to control agents and terrariums from outside the process.

For the shape of the serving layer and session storage, read
[concepts/impl-notes/session-persistence](../concepts/impl-notes/session-persistence.md).
For task-oriented use, see
[guides/programmatic-usage](../guides/programmatic-usage.md) and
[guides/interface](../guides/interface.md).

## Server configuration

- Default host: `127.0.0.1`, however the server is started. `--host 0.0.0.0` opens
  it on every network interface; the start warns when no login is set.
- Default port: `8001` (auto-increments if busy under `kt web`).
- Override via `python -m kohakuterrarium.api.main --host 0.0.0.0 --port 8080 [--reload]`.
- `KT_SESSION_DIR` overrides the default session directory.
- CORS headers allow every origin, method and header. While no login protects the server, requests of pages
  of other websites are refused all the same, unless that page was
  [let in](../guides/authentication.md#pages-of-other-websites).
- No login by default: anyone who can reach the server can run commands on its
  computer. See [Authentication](../guides/authentication.md).
- The version in the schema is that of KT. No `/v1/` URL prefix.
- FastAPI auto-docs: `/docs` (Swagger UI), `/redoc` (ReDoc).

When `create_app(static_dir=Path)` is called with a valid built SPA
directory:

- `/assets/*`: hashed build assets.
- `/{path}`: SPA fallback, serves `index.html` for any unmatched path.
- `/api/*` and WebSocket routes take precedence.

## Response conventions

- Status codes: `200` success, `400` bad input, `404` missing resource,
  `409` conflict, `500` server error. Forking a session and making a creature
  or a module answer `201`, closing the workspace `204`.
- A `404` with the header `X-KT-Unknown-Route: <version>` says that this
  version of KT has no such route. A `404` without it is about the thing asked for.
- The routes of Studio work in the workspace that was opened last
  (`POST /api/studio/workspace/open`), one for each account. The header `X-KT-Folder`,
  a percent-encoded path, names another one for its request alone, so that several
  windows each stay in theirs.
- Payloads are JSON unless otherwise noted.
- Error bodies are `{"detail": "<message>"}`. The Studio layer raises
  typed `kohakuterrarium.errors` exceptions; a single adapter in
  `api/app.py` maps them (`NotFoundError` → 404, `ConflictError` → 409,
  `InvalidRequestError`/`ValueError` → 400, other `KTError` → 500).
- When the machine that has to do something gives no answer, the body is
  `{"code", "detail", "machine"}`, and nobody knows whether it was done:
  `machine_lost` (`502`, it is gone), `machine_slow` (`504`, it takes too long; it
  may still be done). `machine_starting` (`503`) says that nothing was done yet. For
  a start the codes are `start_cut_off` and `start_slow`, for a creature that joins
  a session `add_cut_off` and `add_slow`. The `machine` `_host` is the process that
  runs the creatures of this computer; KT starts it again by itself. While it is
  stopped after ending again and again, `503` with `{"code": "node_stopped",
  "detail", "time"}`; `time` is that of the next try.
- Starting, resuming, ending and importing a session can take long. Those routes
  take `wait=false`: the answer is then `202` with an `operation` id, and the
  same request with `operation=<id>` returns the progress or, at the end, the
  result. Without it the request waits.
- When an admin token is set, routes that change settings, packages, machines
  or the installation need the `X-Admin-Token` header; see
  [Authentication](../guides/authentication.md).

---

## A conversation, step by step

No client library is needed. These are the routes of a whole conversation;
[HTTP routes](http-routes.md) lists every other one.

```bash
KT=http://127.0.0.1:8001
post() { curl -s -X POST "$KT$1" -H 'Content-Type: application/json' -d "$2"; }

# What can be started: name, path and description of each creature
curl -s $KT/api/catalog/creatures-scan

# Start one in a folder; the answer has the session_id
post /api/sessions/active/creature \
  '{"config_path": "@kt-biome/creatures/general", "pwd": "/home/me/project"}'

# Ask, and wait for the answer: {"response": "..."}
post /api/sessions/$SESSION/creatures/general/chat '{"message": "What is in this folder?"}'

# Read what happened, tool calls included
curl -s "$KT/api/sessions/$SESSION/creatures/general/history?limit=50"

# Stop it; it stays saved
curl -s -X DELETE $KT/api/sessions/active/$SESSION

# Later: open conversations with their saved_name, and go on with one
curl -s $KT/api/sessions/open
post /api/sessions/$SAVED_NAME/resume '{}'
```

- To see the answer while it is written, and to answer questions and approvals,
  use the [chat WebSocket](#ws-wssessionssession_idcreaturescreature_idchat)
  instead of `chat`.
- With a login, send the host token as `Authorization: Bearer <token>`; an account
  has tokens of its own. See [Authentication](../guides/authentication.md).

A second creature joins the session, and a channel connects the two:

```bash
post /api/sessions/active/$SESSION/creatures \
  '{"name": "reviewer", "config_path": "@kt-biome/creatures/researcher"}'
post /api/sessions/topology/$SESSION/channels '{"name": "review"}'
post /api/sessions/topology/$SESSION/creatures/general/wire \
  '{"channel": "review", "direction": "send"}'
post /api/sessions/topology/$SESSION/creatures/reviewer/wire \
  '{"channel": "review", "direction": "listen"}'
post /api/sessions/topology/$SESSION/channels/review/send '{"content": "Look at the last change."}'
```

---

## Running sessions

A session is one graph: one creature or a whole terrarium, started from a config
or a recipe. `{creature_id}` accepts a creature's id or its name.

### Start, list and end

| Method + path | Purpose |
|---|---|
| `POST /api/sessions/active/creature` | Start one creature. Body: [`SessionStart`](#sessionstart). Returns the session, with `status: "running"`. Without an answer of the machine that starts it, the code is `start_cut_off` or `start_slow` (see [Response conventions](#response-conventions)): if it did start, it is in the list once the machine is back or done. |
| `POST /api/sessions/active/terrarium` | Start a recipe, with the same body. |
| `GET /api/sessions/active` | All running sessions: `[{"session_id", "name", "running", "creatures", "node_id", "machines", "last_known", "parts_away"}]`, with `creatures` as a number and `machines` all those the session is on. A machine that is late, does not answer or is away holds nobody up: what it ran last is listed, and `last_known` names it, `parts_away` too when it is away. The header `X-KT-Unanswered-Nodes` names those that gave no answer. |
| `GET /api/sessions/active/{session_id}` | One session, by its id or the id of a creature in it. |
| `DELETE /api/sessions/active/{session_id}` | Stop the session. It stays saved and can be resumed. |
| `POST /api/sessions/active/{session_id}/end` | End the conversation: stop it and take it off the list of open ones. |
| `POST /api/sessions/open/{conversation_id}/end` | The same for a conversation that may not be running; it is not resumed for that. |
| `GET /api/sessions/active/{session_id}/creatures` | The creatures of a session, on every machine. One whose machine is away has `away_since` (seconds since the epoch, 0 when not known) and `held`: what the machine does to it once it is back (`stop`, `kill`, `pause` or empty). One whose session did not come back to its machine has `return_failed`: `{error, again_at, path}`, with `again_at` in seconds since the epoch, `null` when it is not tried again by itself. The graph and the rows and `parts` of `GET /api/sessions` have it too. |
| `POST /api/sessions/active/{session_id}/creatures` | Add a creature. Body: [`CreatureAdd`](#creatureadd). Without an answer, `add_cut_off` or `add_slow` as for a start. |
| `POST /api/sessions/active/{session_id}/creatures/{creature_id}/rename` | Rename a creature: `{name}`. |
| `POST /api/sessions/active/{session_id}/creatures/{creature_id}/look` | Show a creature with another picture: `{look}`, the id of a look of KT or one of `GET /api/looks`. 400 names those there are. |
| `POST /api/sessions/active/{session_id}/recipes` | Apply a recipe to the running session: `{config_path}`. |
| `GET /api/sessions/restore-state` | What the server brought back after a restart, and what it could not. A row of `rows` with `failed`, the reason (`said`: in the languages of the page), did not come back, `title` names its session; one of another machine has `node_id`, the `names` of its creatures and `again_at` as well. |
| `POST /api/sessions/restore-state/retry`, `POST /api/sessions/restore-state/dismiss` | Try one of those sessions again, or stop listing it: `{path}`. |

A session is `{"session_id", "name", "creatures", "channels", "created_at",
"config_path", "pwd", "pwd_exists", "has_root", "home_node"}`. `home_node` is the
machine it runs on, `_host` for the server's own.

### Where a creature works

The places at which [the tools of a creature](../guides/work-elsewhere.md) work. With accounts each has
its own.

| Method + path | Purpose |
|---|---|
| `GET /api/places` | `{places, callers, image}`: the saved places, the machines that are connected by themselves, and the image of a new container. |
| `POST /api/places`, `DELETE /api/places/{name}` | Save a place: `{name, text, for_accounts?, made_here?}`; the query `was` names the entry to change. Take one off; with `clean=true` what KT left there goes first. |
| `POST /api/places/check` | Whether a place answers: `{text}` gives `{ok: true, about, ms}`, or `{ok: false, reason}` with `code`. For a server that is new here `reason.key` is its fingerprint. |
| `POST /api/places/know-host` | Accept that fingerprint: `{text, key}`; answers like `check`. A server that shows another key by now, or another one than before, is refused. |
| `GET \| POST /api/places/containers` | The containers of this computer; make one, a [job](#response-conventions) with `{image?}`. |
| `POST /api/places/calls`, `GET /api/places/calls/{code}`, `DELETE /api/places/callers/{name}` | The line to paste on a machine that connects by itself (`{name?, address?}`, `address` being the one of this KT that the machine reaches); whether it was used; let such a machine go. |
| `GET /api/places/package-tools` | The tools of a config (`config_path`) that are off elsewhere until `package_tools_here` is on. |
| `PUT /api/sessions/{session_id}/creatures/{creature_id}/place` | Send a running creature to a place: `{works_at, folder?, package_tools_here?}`; empty `works_at` brings it back. `POST …/place/again` connects anew. |

### Channels and wires

`{topology}` stands for `/api/sessions/topology/{session_id}`, and `{wiring}`
stands for `/api/sessions/wiring/{session_id}/creatures/{creature_id}`.

| Method + path | Purpose |
|---|---|
| `GET {topology}/channels` | The channels of the session. `attention` is what is set of [when its messages are read](configuration.md#when-a-channel-message-is-read), or `null`; its `members` are under their creature ids. `attendance` lists who joined and left each, oldest first: `{creature_id, name, ts, joined}`. |
| `POST {topology}/channels` | Add one. Body: [`ChannelAdd`](#channeladd). |
| `GET \| PATCH \| DELETE {topology}/channels/{channel}` | Read one; change its `description`, `closed` or `attention`; remove it. Removing or cutting may split the session in two. |
| `POST {topology}/channels/{channel}/rename` | Rename it: `{name}`, on every machine of the team; one that is away does it when it is back. 409 `name_taken` for a name of another channel or creature. |
| `POST {topology}/channels/{channel}/send` | Send a message. Body: [`ChannelSend`](#channelsend). Returns `{"message_id", "status": "sent"}`. `held_for` names machines that are away and get it when they are back, `not_delivered_to` those it did not reach. |
| `POST {topology}/creatures/{creature_id}/wire` | Let a creature listen to a channel or send on it. Body: [`WireChannel`](#wirechannel). |
| `DELETE {topology}/creatures/{creature_id}/wire` | Take that back, with the same body. The others on the channel go on as before; a creature that nothing else holds in the session goes on in one of its own. |
| `POST {topology}/connect` | Connect two creatures: `{sender, receiver, channel?}`. Creatures of two sessions make one session of them, which is called like the receiver's; a name that a person gave goes before one KT made. The answer to this, to a new wire and to a merge names under `not_heard_yet` a channel that a machine of the team does not hear yet; KT tries again by itself. |
| `POST {topology}/disconnect` | The receiver no longer hears the sender: the same body. The sender stays on a channel that others listen to. |
| `POST /api/sessions/topology/{a_session_id}/merge/{b_session_id}` | Make one session of two. Query: `channel`, an existing channel to use; with `creature` (one of session b) and `direction` (`send` or `listen`) only that creature is put on the channel of session a, and only that way. Without `creature` a creature of each session is connected. Returns `{"session_id", "merged"}`. |
| `GET \| POST {wiring}/outputs` | The [output wires](../guides/terrariums.md#output-wiring) of a creature, or a new one: `{to, with_content?, prompt?, prompt_format?, allow_self_trigger?}`. |
| `DELETE {wiring}/outputs/{edge_id}` | Remove a wire. |
| `GET {wiring}/sinks`, `DELETE {wiring}/sinks/{sink_id}` | Further outputs attached to the creature. The list is always empty. |

### Talk to a creature

`{creature}` stands for `/api/sessions/{session_id}/creatures/{creature_id}` in
the following tables. The [chat WebSocket](#ws-wssessionssession_idcreaturescreature_idchat)
streams; these routes do not.

| Method + path | Purpose |
|---|---|
| `POST {creature}/chat` | Send a message and wait for the whole answer. Body: [`AgentChat`](#agentchat). Returns `{"response"}`. |
| `POST /api/sessions/{session_id}/task` | Give one task to the creature a user would talk to, and wait until it and its team have done it. Answers with lines of JSON: `news`, `ping`, and last `done` with `answer` and `status`. While the machine of the creature is away (`news`: `away`, `back`) the answer waits for it. Closing the connection takes the task back. |
| `POST {creature}/input` | Hand in a message without waiting for the answer: `{content, event_id, branch_view?, answers?}`. `answers` are the `ui_reply` and `widget_msg` frames given before the message, which count before it. `waiting` in the answer is set when the creature's machine is away. |
| `POST {creature}/input/answers` | Hand in answers to questions without a message, also while the creature's machine is away: `{answers}`, the same frames. `waiting` lists those that wait for the machine: `{event_id, action_id, values, machine, ...}`. |
| `GET {creature}/input`, `GET /api/sessions/{session_id}/input` | What waits for a machine, of one creature or of the session: `inputs` are the messages, `answers` those that were given to questions. |
| `DELETE {creature}/input/{event_id}` | Withdraw one. `withdrawn` is false when it is on its way. |
| `DELETE {creature}/input/answers/{event_id}` | Take back the answer to the question `event_id` that waits. |
| `POST {creature}/command` | Run a [slash command](builtins.md#user-commands). Body: [`SlashCommand`](#slashcommand). |
| `GET {creature}/command-inventory` | The commands and skills this creature has, their descriptions also in other languages (`description_i18n`). |
| `POST {creature}/interrupt` | Stop the current turn; the creature stays. With `{"send_now": true}` the turn makes way for a message of the user, and the model is told which requests were cut off; with the `event_id` of a queued message instead of `true`, that one is sent alone and the others stay queued. Returns `{"status": "interrupted"}`. |
| `POST {creature}/start`, `POST {creature}/stop` | Start or stop the creature itself. |

### Answer again, edit, rewind

#### `POST {creature}/regenerate`

Answer again with the current model and settings, as a new branch. The new answer
starts where the old one began: the question, the messages that joined the turn and
the turn's earlier answers stay. `turn_index` or `target` name an older turn; the
turns after it are not part of the new branch. The answer comes when the turn is over:
`{"status": "completed", "turn_index", "branch_id", "parent_branch_path", "execution_error", "request_id"}`.

#### `POST {creature}/messages/{msg_idx}/edit`

Change a message of the user and answer it, as a new branch. Body:
[`MessageEdit`](#messageedit).

- `on_busy: "reject"` (default) returns 409 while a turn, a compaction, queued
  input or a background job is in progress. `on_busy: "clear"`, which the web
  interface uses, stops the running turn, a running compaction and the jobs of the
  replaced turns, then answers ahead of queued input. Jobs of earlier turns go on.
- Input that arrives meanwhile runs in a later turn.
- A refused change returns 409 with `detail: {"code", "message"}`.
- The answer is that of `regenerate`, and the rules above hold there too.
  A creature whose `capabilities` say `history_edit: false`, such as an external
  harness, can do neither. `become_two: false` there says that it cannot
  [become two](../guides/become-two.md).

#### `POST {creature}/messages/{msg_idx}/rewind`

Cut the conversation off at a message without answering. Returns
`{"status": "rewound"}`.

### Read what happened

| Method + path | Purpose |
|---|---|
| `GET {creature}/history` | A page of the history. `{creature_id}` may be `ch:<channel>`. Query: `limit`, `before`, `after`, `stream`, `history_id`, `since_event_id`; `shared_paths=true` sends each branch path once. `saving` is false while the session file cannot be written. A request for the whole log at once is refused. |
| `GET {creature}/calls/{job_id}` | One call whole: `{name, args, output, error, cut}`. `cut` is `{left_out, path, here}` when the tool left something out; with `here`, `?at=0` gives the file with all of it in pieces, `{text, next, size}`. `inside` (the id of a call) asks for a call of the sub-agent that is this job. A saved session has the same at `/api/sessions/{session_name}/calls/{job_id}?agent=`. |
| `GET {creature}/history/detail` | A value the page only previewed: `stream`, `ref`, `history_id`. |
| `GET {creature}/events/{event_id}` | One event in full, such as the whole output of a tool. |
| `GET {creature}/branches` | The branches of each turn: `{"turns": [{"turn_index", "branches", "latest_branch"}]}`. |
| `GET {creature}/subagents/conversation` | The conversation of a sub-agent, running or saved: `job_id`, or `name` and `run`. |
| `POST {creature}/subagents/{name}/send` | Write to a running sub-agent: `{content, job_id?}`. |
| `GET {creature}/jobs` | The running jobs. |
| `POST {creature}/tasks/{job_id}/stop` | Stop a job. |
| `GET /api/sessions/{id}/left-running` | What ended commands left running, such as a test server: `id`, `node`, `command`, `creature`, `since`, whether its creature is still `here` and its session `open`. Those of closed sessions are in every list, also when a KT that has ended left them. |
| `POST /api/sessions/{id}/left-running/{left_id}/end?node=` | End one of them. |
| `POST {creature}/promote/{job_id}` | Let a running call go on in the background. |
| `POST {creature}/shell-lines` | Run a shell line of the user in the creature's folder, on its machine: `{id, line}`, with an `id` of your own; the same `id` again runs nothing. Returns `machine` and `folder`. Not for limited accounts, like the two below. |
| `GET {creature}/shell-lines/{id}?after=` | Its output from character `after` on: `{start, text, cursor, running}`, at the end also `code`, `stopped` or `error`. Waits some seconds for something new. A line that nobody asks for during ten minutes is ended. |
| `DELETE {creature}/shell-lines/{id}` | End it and what it started. |

### Settings of a running creature

| Method + path | Purpose |
|---|---|
| `POST {creature}/model` | Switch the model: `{model}`. |
| `GET \| PUT {creature}/pictures` | [The model that draws](#get-apisettingspictures): `{model, last_pictures}`; `null` follows the config or the setting, and what is not named stays. Answers `{has}`, for a creature with the tool also `model`, `name`, `works`, `whose` (`here`, `creature`, `settings`, `nobody`), `last_pictures`, `last_whose` and `references`. |
| `GET \| PUT {creature}/working-dir` | The working directory: `{path, with_unused}`. `with_unused` takes along the creatures beside it in the same folder that have not worked yet. |
| `GET {creature}/plugins`, `POST {creature}/plugins/{plugin_name}/toggle` | The plugins, and turning one on or off: `{enabled}`. [Modules](#live-creature-modules) cover plugins and tools together. |
| `GET \| PUT {creature}/native-tool-options` | Options of the tools the provider runs: `{tool, values}`. |
| `GET {creature}/triggers` | The active triggers: `trigger_id`, `trigger_type`, `running`, `created_at`, `prompt`, `next_at` (seconds) and `time`: when it fires, as a config writes it, or `null` for one without a clock. |
| `POST {creature}/triggers` | A [timed check](../guides/creatures.md#timed-checks): `{prompt, every_minutes \| hourly_at \| daily_at, days}` · `{prompt, what, which, between, days}`. Answers `{id, when, at, prompt}`. |
| `PUT \| DELETE {creature}/triggers/{trigger_id}` | Another time or text for one of its times (same body), or none any more. |
| `GET {creature}/system-prompt` | The system prompt as the model gets it: `{"text"}`. |
| `GET {creature}/env` | `{"pwd", "env"}` of its machine, without values that look like credentials. Not for limited accounts. |
| `GET \| PATCH {creature}/scratchpad` | The [memory](#get--put-apisessionssession_idcreaturescreature_idmemory) as `{key: value}`; `null` deletes a key. |

---

## Setup

Adding a provider from a screen. Without accounts whoever opens the server may
do it; with accounts it takes the admin role or the admin token. `lang` is `en`,
`zh-TW`, `zh-CN`, `ja`, `ko` or `de`.

| Route | What it does |
|---|---|
| `GET /api/setup` | What the setup screen shows; `fresh` while a question of the first steps is open although a model answers, `beginning` while the start page offers the ways to begin, `logins` lists the logins of other applications that KT reads, `practice` is the practice folder, `lessons_over` says that the user has been through the lessons. A caller who may not set up gets `{audience: "guest", reason, needed, texts}` with `reason` `not_ready`, `admin_first`, `admin_token` or `sign_in`, and nothing about the host. Answers without a login. |
| `POST /api/setup/detect` | Look for logins, keys and model servers on the host, then the same view. |
| `POST /api/setup/connect` | Check one choice and save it once it answered. Body: `{kind, provider?, key?, base_url?, model?, api?, same_computer?, signed_in?, way?}`. Naming a login of another application allows KT to read it. Streams JSON lines: `attempt`, `ping`, `notice`, `check`, `sign_in`, `note`, and at the end `models`, `problem` or `done`. An action of a `problem`, and `models`, has in `set` the fields of the next request; `signed_in` goes on with the sign-in that is there, and `way` is `browser`, `code` or `paste`. `said` of a problem is what the service answered. `done` has the `model` that answered; When there was a default model or a creature to begin with that works, both stay and `stays` is true; `creature` is a new one that conversations begin with from now on. The attempt goes on when the connection is closed; a new one takes its place. `after` in the body is the `attempt` before it, whose key goes on. |
| `GET /api/setup/connect`, `DELETE /api/setup/connect` | The same lines of the attempt that is there, from its beginning on; 404 when there is none. `DELETE` stops it or puts away how it ended; `?attempt=` only that one. `attempt` in `GET /api/setup` is `{id, request}` without the key, or null. |
| `POST /api/setup/code` | Hand over the code a sign-in page showed, or the address at which it ended: `{attempt, code}`. |
| `POST /api/setup/approvals` | Whether creatures ask before they change something: `{choice}` is `ask`, `free`, or `later` to leave it as it is. `free` also holds for running creatures. |
| `POST /api/setup/start` | Prepare the first creature: `{choice}` is `ready` or `own`; without it, the creature that setup connected. Returns `{creature, folder, message, waits}`; `waits` names the package that is still being installed for it, or is empty. |
| `GET /api/setup/installs`, `POST`, `DELETE /api/setup/installs/{name}` | What KT installs for the user and what is not connected yet, also in `GET /api/setup`: `{installs}`, each `{id, name, package, state, stage, done, total, hidden, signing_in, signs_in_here, command, text, fault, problem}`. `state` is `installing`, `waiting`, `failed`, `sign_in` or `ready`; `name` is a program of `/api/programs` or `kt-biome`. `POST` installs it or goes on, `DELETE` stops. It needs no open page, and goes on after a restart. `starter` beside it is the offer of `kt-biome` as it is now. |
| `POST /api/setup/quiet` | Take a line off the start page: `{about}` is `begin` for the ways to begin, or the `id` of an installation. |
| `GET /api/setup/offers` | `{offers}`: the packages KT recommends that are missing here, are of use on this host and were not put away by this user, each `{package, program, kind, state, title, detail, button, ...}`. `kind` is `starter` or `program`, and `program` then its id in `/api/programs`; `state` is `missing`, or `ready` when the package came with KT. |
| `POST /api/setup/offers/{package}` | Install one of them: `{offer, problem}`, one of the two null. |
| `DELETE /api/setup/offers/{package}` | Do not mention it to this user again. |
| `GET /api/setup/tutorial` | The practice session and the current lesson: `{available, session_id, creature_id, demo, lesson, after, texts}`. |
| `POST /api/setup/tutorial` | One step of the tutorial: `{action, demo?, lesson?}`. `start` opens a practice session, `act` carries out the step of the lesson, `done` marks `lesson`, `next` goes on, `leave` ends it (its session is ended when the next one is started, `put_away` in the answer of that start, and does not come back after a restart; it stays in History), `remove` deletes the practice folder. Returns the same view; after `act`, `todo` is `{session_id, send, open, card}`: the message to send to the creature, or what to show, with `card` as `{title, lines}`. |
| `POST /api/setup/answered` | The first question was answered. |
| `POST /api/setup/dismiss`, `POST /api/setup/reopen` | Stop or start offering setup. |
| `GET /api/programs` | Claude Code, Codex and Antigravity as creatures, each `{id, name, detail, about, usable, asks_sign_in, installs, package, page, command, terms, button}`: whether it is on the machine and signed in. Query: `lang`, `node` (a connected machine). |
| `POST /api/programs/{program}/prepare` | Install the package when it is missing, check the program and return what a creature of it is started with: `{creature, models: [{id, name}], model}`; what the user has to do first comes as `{problem}`, as in setup. `program` is `claude-code`, `codex` or `agy`. No model is asked. Query: `lang`, `node`. |
| `GET`, `POST`, `DELETE /api/programs/{program}/kept`, `POST .../kept/stop` | In KT's app on a phone, for `claude-code` and `agy`: how far the program is; install it, bring it to its newest version or go on with either; delete it; break the download off. Each answers `{kept: {version, newer, size, stage, done, total, begun, fault, expects: {download, size}}, signing_in}`. `stage` is `asking`, `fetching`, `unpacking`, `trying`, `waiting` (for the network; `fault` says why) or empty. The rows of `GET /api/programs` carry the same `kept`, `null` on a computer; the routes then answer 404. |
| `DELETE /api/programs/{program}/sign-in` | There: end the program that waits for a login in its terminal, [`WS /ws/programs/{program}/sign-in`](#ws-wsprogramsprogramsign-in). The answer is the same. |
| `POST /api/setup/withdraw` | Stop using the login of another application: `{source}`. |
| `GET /api/lessons` | What the user has seen of the short lessons on the pages: `{new, way, seen}`. `new`: they had no saved session when KT first asked. `way`: `creature`, `gem` or empty, what they wanted first. `seen`: ids. |
| `POST /api/lessons/way` | What the user wants first: `{way}`. |
| `POST /api/lessons/{lesson}` | A lesson begins and counts as seen: `{by_itself}`. Returns `{begins}`, false when it wanted to open by itself and was seen before. |

## What is open

The list of **Settings → Security check**; with accounts it takes the admin role or the admin
token. Nothing is refused because of a finding.

| Route | |
|---|---|
| `GET /api/audit` | `{findings, silent, coming}`. A finding is `{id, level, values, items, fix, title, meaning, node}`: `level` is `others` (other people can use it) or `owner`; `items` name where it holds, a package that came with KohakuTerrarium unchanged as `brought`; `node` is the connected machine, empty for the host. `silent` names machines that gave no answer, `coming` those whose answer is still on its way: ask again for it. |
| `POST /api/audit/ask` | New sessions of `{node?}` ask before creatures change something. |
| `POST /api/audit/forget` | A session asks about a tool again that it always allows: `{node?, creature, tool}`. |
| `PUT /api/auth/admin/registration` | Who may make an account, kept in `config.toml`; takes the admin role: `{mode}` is `open`, `invite_only` or `admin_only`. |

## Sessions

### `GET /api/sessions`

List saved sessions.

Query params:

| Param | Type | Default | Description |
|---|---|---|---|
| `limit` | int | `20` | Max sessions. |
| `offset` | int | `0` | Skip N. |
| `search` | str | (none) | Words of the title, summary, paths, creatures and of what was said. |
| `read` | bool | `false` | With `search`: spend about a second on reading what was said in sessions that no search has seen yet. |
| `after`, `before` | str | (none) | ISO times: last active from `after` on and before `before`. |
| `creature` | str | (none) | Only sessions with a creature of this name. |
| `gems` | bool | `true` | `false` leaves out the sessions that Gems live in. |
| `refresh` | bool | `false` | Reconcile the index against disk before listing (incremental, fingerprint-diffed). Concurrent refreshes are single-flighted: a burst costs at most two scans, and each refresh reflects changes up to its own arrival. |
| `hidden` | bool | `true` | `false` leaves out the sessions that the user put away and that neither run nor ask anything. |
| `studio` | bool | `false` | `true` lists the sessions of Studio too, in which it raises creatures. |
| `pinned_first` | bool | `false` | The pinned sessions first, in the order asked for. |
| `project` | str | (none) | Only sessions of this project id (see [Projects](#projects)); `none` = sessions without a working folder. |

Response:

```json
{
  "sessions": [
    {
      "name": "...", "filename": "...", "config_type": "agent|terrarium",
      "config_path": "...", "agents": ["..."], "terrarium_name": "...",
      "status": "...", "created_at": "...", "last_active": "...",
      "preview": "...", "pwd": "...",
      "project": {"id": "p_1a2b3c4d5e6f", "name": "repo-x"}
    }
  ],
  "total": 123,
  "offset": 0,
  "limit": 20
}
```

Side effects: the index is rebuilt on first request or after 30 seconds.

Each row also has `"project": {"id", "name", "above"}` (the session's project, see
[Projects](#projects)) or `null`, and `"kept_by": {"kind": "gem", "id"}` for
the session a [Gems](../guides/gems.md) lives in, else `null`. A session in which Studio raises a
creature or a team has `"studio": {"creature", "folder", "part", "now", "team"}`: `part` is
`trial`, `keeper` or `compared`, `now` says that Studio goes on with it, and `team` that
`creature` is the name of a team; other rows have `null`. Under multi-user auth
the list reads the calling user's session folder only.

The answer to a `search` has `unread`: in how many sessions what was said is not read yet;
ask again with `read=true` until it is 0. A row found by what was said has `said`:
`{"text", "agent", "turn"}`, the place of it, else `null`.

`hidden` in the answer is how many sessions fit and were left out: those of Studio without
`studio=true`, and with `hidden=false` those that the user put away. The projects, `stats` and
`choices` never count the sessions of Studio.

### `GET`, `PUT /api/sessions/marks`

What the calling user pinned and archived (`hidden`), as session names: `{"pinned": [str, ...],
"hidden": [str, ...]}`. Both answer with it.

- Body of `PUT`: `{"names": [str, ...], "pinned": bool, "hidden": bool}`. Only sent flags
  change. A session with parts on several machines is meant by the names of all of them.

### `GET /api/sessions/choices`

What the list can be narrowed to: `{"oldest": "<ISO time>" or null, "creatures": [{"name", "count"}]}`,
the creatures in the most sessions first.

### `POST /api/sessions/import`

Save a session that somebody gave you. The body is the file itself: a session file, or the
zip archive that `GET .../file?whole=true` makes. Query: `name`, what the file was called.

- Response: `{"name"}`, the new session.
- Status codes: `200`, `400` (the file is no session).

### `GET /api/sessions/{session_name}/file`

The session as one file, also while it runs; a damaged one as it is. With `whole=true` it is
named after the title, and pictures and other files come along in a zip archive.

### `POST /api/sessions/{session_name}/fork`

Copy a session up to one place into a new one.

- Body: `at_turn` with `agent` (default: the primary creature) and `branch` (the version of
  the turn, when it has several), or `at_event_id`; optional `name` and `mutate`
  (`{"kind", "args"}`).
- Response: `{"session_id", "fork_point", "path", "name", "on_node", "missing", "machines_missing"}`;
  the new session is opened by `name`, on the machine `on_node` (empty for this one).
- A team on several machines is copied as a whole: each part on its machine, up to the same moment.
  `at_event_id` counts in the session that is asked. The answer is about the copy of that one.
- The new session has the team as it was at that place: who joined later is not in it, who left
  later is, and channels, wiring, names and creators are those of then.
- `missing` names creatures that were in the team then, or may have been, and are not in the new
  session because the first one, from an older KT, does not know enough of them.
  `machines_missing` names machines whose files of the team are gone. The new session says so too.
- Status codes: `201`, `400` (no such place), `404`, `409` (a job runs across that place, or what
  another machine wrote last has not arrived here yet).

### `GET /api/sessions/open`

The Conversations rail: live runtimes plus saved conversations still marked
open. Returns a JSON array; each row has `id`, `conversation_id`,
`runtime_id`, `saved_name`, `config_name`, `type`, `status`, `is_live`,
`pwd`, `node_id`, `creatures`, `last_active`, and `project`
(`{"id", "name", "above"}` or `null`, by the same rule as `GET /api/sessions`), and
`kept_by` as there. `also_in` has the ids of the other projects in which creatures of its team
on other machines work: such a project counts and lists the session no second time. A list calls the session by the first of `title`, `summary` and
`preview` (what was said first) that has text, as in `GET /api/sessions`, else by
`config_name`; without a title a running one may have only one of the other two. A live
row also has `turn` (`state`, `started_at`, `ended_at`, `creature`, and `job`,
the name of the tool or sub-agent it runs now, or `null`; the whole is `null`
when unknown), `waiting`, the names of its creatures that wait for an answer
from the user, and `asks`, the question of each: `creature`, `id`, `tool` and
`subagent` (empty when it is not a tool approval), and `text`, the first line of
the call or of the question, at most 200 characters; `args` (`{name, value}` each) names
the file, creature or channel of a call where there is one. It is the oldest open
question of that creature; `count` is how many it has. A question of a creature whose machine is
away has that machine in `away_at`; its answer waits here until the machine is back.
`parts_away` names the machines that are away with a part of a running team; `turn` tells
only of the other parts. `last_known` names the machines of a session that are connected and
say nothing now, so that their part is shown as it was.
A row that Studio keeps (`kept_by.kind` is `studio`) has `called`, the name to show for who
speaks there: `{"keeper": "tea-friend"}`. One of a comparison has `generation` as well, the
generation of the creature that speaks: `{"id", "at", "by", "why", "now"}`.

With `?since=<mark>` the answer is `{"mark", "whole", "rows", "gone"}`: the rows that
changed since the answer with that `mark`, and the `id` of each that is gone. For an empty
or unknown mark it is the whole list (`whole` is true). `?told=true` is for who was just
told of a change by `/ws/changes`: the list may be as old as that news.

### `GET /api/sidebar`

What the sidebar of the web page shows, in one answer: `{"open", "projects", "recent"}`,
as `GET /api/sessions/open?since=`, `GET /api/projects` and the `?recent=` (12) newest rows of
`GET /api/sessions?gems=false` give it. `projects` is `null` when it cannot be read.

### `DELETE /api/sessions/{session_name}`

Delete a session. Accepts stem or full filename. It is put aside with its
pictures, videos and other files, and can be [brought back](#get-apisessionsdeleted) by the id in `aside`
for the days that are set. With 0 days it is gone at once and `aside` is empty; its other files then
go only with `?artifacts=true`, and stay when another saved session may show them. The copies on every
machine that ran the session are deleted when it is gone for good, with their files under the same rule: at once, or when
the machine is back. A session that is just coming back to its machine is deleted all
the same: its return ends first. The sessions that were joined into it go with it;
`joined` has their names.

Response: `{"status": "deleted", "name", "files", "artifacts", "node",
"node_waits", "joined", "aside", "frees"}`. `frees` is the number of bytes that deleting it for good would
give, when less than 1 GB is free on the disk, else 0. `?for_good=true` deletes at once whatever days are set.
`artifacts` is `none` (there were none), `kept` or `deleted`;
`node` names the machines with a copy, separated by commas (empty without one).
With `node_waits` it names those that still have to delete theirs.

### `POST /api/sessions/delete`

Delete several sessions in one go: `{"names": [...], "artifacts": false}`. Each is
deleted as by `DELETE /api/sessions/{session_name}?team=true`; one that cannot be
deleted does not stop the others. Of pictures that several of them show, none is kept
for a session that is deleted with it.

Response: `{"deleted": [names], "joined": [names], "failed": [{"name", "error"}], "artifacts",
"desks_left", "node", "node_waits", "aside", "frees"}`, with a list of ids in `aside`. The body takes `for_good` too. `POST /api/sessions/deletion` with
`{"names": [...]}` answers the question before it: the sums of what
`GET /api/sessions/{session_name}/deletion` gives, where `files` and `bytes` count
only what goes and `shown_elsewhere` says that there are more files, which stay.

### `GET /api/sessions/{session_name}/deletion`

What deleting a session concerns, for the question before it: `files` and `bytes`
(its pictures, videos and other files), `shown_elsewhere` (another saved session
may show them, so they stay), `pearls`, `joined` (the titles of the sessions that
were joined into it and go too), `node` (the machines with a copy) and
`node_away` (then `node` names only those that are away), `days`, for how long it can be brought back, and `frees` as in the answer of `DELETE`.

### `GET /api/sessions/deleted`

The deleted sessions that can still come back, the last one first: `{"items", "total", "bytes", "days"}`.
`?limit=` (100, at most 10000) and `?offset=` choose the page; `total` and `bytes` count all. An item has
`id`, `name`, `title`, `joined` (how many sessions that were joined into it are with it), `bytes`, `deleted_at`
and `until` (seconds since 1970). `days` is how long a deleted session is kept.

### `POST /api/sessions/deleted/restore`

Bring back the items in `{"ids": [...]}`: `{"restored": [{"id", "name", "was", "title"}], "failed": [{"id", "title", "error"}]}`. `name`
is what the session is called now. It differs from what it `was` when that name was taken, and links to the old
name then open the other session. `404` when none of them is there.

### `POST /api/sessions/deleted/delete`

Delete the items in `{"ids": [...]}` for good, or all with `{"ids": null}`. The answer is the new list, with the
titles of those in use, which stay, in `failed`.

### `PUT /api/sessions/deleted/days`

`{"days": n}` from 0 to 3650: for how long deleted sessions are kept, those that are there included. With 0 a
session is gone at once. Only for the administrator; the answer is the new list.

### `GET /api/sessions/left-files`

The files that sessions left on the disk and no saved session shows as its own:
`{"items", "files", "bytes"}`, the largest item first. An item has `id`, `kind`,
`name`, `title` (the name of the session, else its summary or what was said first; empty
for a deleted one), `creature`, `files`, `bytes`, `last_changed`, `maybe_shown` and `samples` (up to
four pictures as `{"session", "artifact"}`). `kind` is `deleted_session`, or
`before_upgrade` for the older copies of a session that goes on in a newer file
while its first file is gone. With `maybe_shown` another saved session may still show
some of them.

### `POST /api/sessions/left-files/delete`

Delete the files of the items in `{"ids": [...]}`. The answer is the new list, with
the ids that could not be deleted in `kept`.

### `GET /api/sessions/old-files`

The old files of sessions that go on in a newer file beside them (`s.kohakutr` beside
`s.kohakutr-v4`): `{"items", "bytes"}`, the largest item first. An item has `id`,
`name`, `title` and `creature` (as above), `bytes` and `last_active` (of the session). KT 2.x needs the old file
to open the session, and KT mends a damaged newer file from it. A session whose old
file somebody wrote since is not listed.

### `POST /api/sessions/old-files/delete`

Delete the old files of the items in `{"ids": [...]}`; the sessions stay. Each newer
file is read through first. The answer is the new list, with `kept`:
`{"id", "name", "reason"}`, where `reason` is `in_use`, `changed` (an older KT wrote to
the old file) or `damaged` (the newer file is).

### `GET /api/sessions/bud-copies`

The copies of Git projects that [buds](../guides/become-two.md#what-becomes-of-its-copy) work in, on the
computer the server runs on: `{"items", "count", "bytes"}`, the largest item first. `count` and `bytes` are of all
copies, `items` has those in which no creature of an open session works. An item has `id`, `path`, `name`,
`project`, `branch`, `bytes`, `made` (seconds since 1970), `session` (a saved session goes on in it) and `title`
(what a list calls that session).

### `POST /api/sessions/bud-copies/delete`

Delete the copies in `{"ids": [...]}` with their branches. The answer is the new list, with `kept`: the ids of
those that have work which is not merged, or that a program uses.

### `GET /api/app/old-copies`

What KT itself can do without on this computer: `{"items", "bytes"}`. An item has `id`,
`kind`, `version`, `path` and `bytes`. `kind` is `kept` (a KT that stays after an update to go
back to), `release` (a KT from before apt or dnf installed it) or `libraries` (of packages, for another Python; `version` is that Python's).
For the administrator.

### `POST /api/app/old-copies/delete`

Delete the items in `{"ids": [...]}`. The answer is the new list, with the ids of those a
program still uses in `kept`.

### `POST /api/sessions/{session_name}/resume`

Resume a saved session, with those of its team whose machine is connected.

- Body: `on_node` is the machine you choose. Without it a member of a team resumes on
  its own machine, any other session on the host.
- Response: `{"instance_id", "type": "agent"|"terrarium", "session_name"}`. `absent`
  lists the creatures of the team whose machine is away, as rows of the session with
  `away_since`; they join when it is back.
- Status codes: `200`, `400` (ambiguous prefix), `404`, `500`.

### `GET /api/sessions/{session_name}/history`

Session metadata and available targets.

- Response: `{"session_name", "meta", "summary", "preview", "targets"}` where targets contain
  agent names, `"root"`, and `"ch:<channel>"` entries.
  `summary` is the summary of the session and
  `preview` what was said first in one without a name and a summary.

### `GET /api/sessions/{session_name}/history/{target}`

Read-only saved history. `target` is URL-encoded; accepts `"root"`,
creature name, or `"ch:<channel_name>"`.

- Query: `shared_paths=true` sends each branch path once, in
  `history_page.branch_paths` (see the Sessions guide).
- Response: `{"session_name", "target", "meta", "messages", "events"}`.

### `GET /api/sessions/{session_name}/search`

FTS5 / semantic / hybrid search over a saved session.

Query params:

| Param | Type | Default | Description |
|---|---|---|---|
| `q` | str | required | Query. |
| `mode` | `auto\|fts\|semantic\|hybrid` | `auto` | Search mode. |
| `k` | int | `10` | Max results. |
| `agent` | str | (none) | Filter by agent. |
| `type` | str, repeatable | (none) | Only these types of event: `user`, `text`, `tool_call`, `tool_result`, `trigger`, `channel`, `subagent`. Another value is a `400`. |
| `tool` | str | (none) | Only calls and results of this tool. |

Response: `{"session_name", "query", "mode", "k", "count", "results", "warning"?}`.
`warning` says why the search went by keywords only.
Each result: `{content, round, block, agent, block_type, score, ts, tool_name, channel}`.

Side effects: unindexed events get indexed (idempotent); uses the live
embedder when the agent is running, otherwise loads from config.

### `WS /ws/sessions/{session_name}/search/build`

Build the search index of a session and send the progress. Query params:
`embedder`, `model`, `dimensions`, `force`. A session takes one build at a time.
Each frame is `{"phase", "percent", "blocks_indexed", "blocks_total", "agent",
"job_id"}`; the last one is `{"status": "ok"|"failed"|"cancelled", "error",
"stats", "job_id"}`. The build goes on when the socket closes.

### `GET /api/jobs/{job_id}`

The state of long work, such as an index build: `{"job_id", "operation",
"state", "version", "progress", "started_at", "finished_at", "error",
"result"}`. `state` is `running`, `done`, `failed` or `cancelled`; `result` is
there when it is `done`. With `wait` (seconds, 20 at most) the answer comes when
the job is newer than version `seen`. A finished job stays readable for ten
minutes; an unknown one is a `404`.

### `DELETE /api/jobs/{job_id}`

Stop a running job. Returns its last state.

### `GET /api/sessions/{session_name}/artifacts/{filepath}`

Serve a binary artifact stored under the session's sibling
`<session>.artifacts/` directory. With `small=true` a still picture comes upright and
at most 720 px a side, as WebP, or as JPEG or PNG from a KT on a phone; what is small
already or cannot be made small comes as it is.

- `filepath` is relative to that artifacts root (for example
  `generated_images/cat.png`).
- Absolute paths and traversal (`..`) are rejected with `400`.
- Missing session artifacts or files return `404`.
- The MIME type is guessed from the filename; `Range` works as in
  `GET /api/files/raw`.
- An artifact of a session on another machine that is not copied yet is read there.

This is the HTTP surface used to read generated images persisted by
tools such as `image_gen`.

### Live creature modules

A module is a runtime-configurable part of a live creature: a plugin, a
provider-native tool (`native_tool`), or an ordinary tool (`tool`).
`{creature_id}` accepts the creature id, its display name, or an id the creature
had before its session was resumed.

#### `GET /api/sessions/{session_id}/creatures/{creature_id}/modules`

Returns `{"modules": [...]}`. Every registered tool is listed, also tools
without runtime options. Entry shape:

```json
{
  "type": "tool",
  "name": "lab_query",
  "description": "...",
  "schema": {},
  "options": {},
  "enabled": true,
  "origin": {"kind": "mcp", "name": "sandbox-lab", "label": "mcp:sandbox-lab"},
  "configured_options": {}
}
```

- `origin` is present on `tool` and `native_tool` entries. `kind` is one of
  `builtin`, `package`, `custom`, `plugin`, `mcp`, `runtime`; `label` is the
  display form (`builtin`, `package:kt-biome`, `plugin:ui.apps`, ...).
- `enabled` is a boolean for plugins, tools and native tools.
- Plugin entries also carry `priority` and `configured_enabled`.

#### `POST /api/sessions/{session_id}/creatures/{creature_id}/modules/{module_type}/{name}/toggle`

Turn a module on or off: `{"enabled": true}` or `{"enabled": false}` is the
state it shall have; without a body it is flipped. For a plugin the response is `{"name", "enabled"}`. For
`tool` / `native_tool` it turns the tool off or on for this creature (hidden
from the model, refused when called, saved with the session) and returns
`{"name": "lab_query", "enabled": false, "warning": ""}`; `warning` is
non-empty when a framework tool (`info`, `skill`, `send_channel`,
`group_send`) is turned off. 404 when no module of that type and name
exists (a provider-native tool must use `native_tool`).

#### `GET` / `PUT /api/sessions/{session_id}/creatures/{creature_id}/modules/{module_type}/{name}/options`

Read `{"type", "name", "schema", "options"}`, or apply
`{"values": {...}}`. A tool without runtime options has an empty `schema`.

#### `GET` / `PUT /api/sessions/{session_id}/creatures/{creature_id}/memory`

The notes in a creature's memory, newest first: `{"notes": [{"name", "text",
"where", "by", "at", "change_id", "secret", "after_web", "earlier"}]}`. `by` is
`creature`, `user`, or `earlier` for a note of an older session; for a team or kept
note also `creature:<name>`, and `outside` when a kept note's file was edited by hand; `secret` is
`masked` when a key was replaced and `maybe` when the text may hold a password; `after_web` says it was written after
content from the web was read. `where` is `session`, `team` or `kept`. Beside the
notes, `kept` says who shares the kept ones and in which folder they lie:
`{"kind": "project" | "creature" | "folder", "name", "path", "unread",
"former"}`, or `null` when nothing can be kept. `unread` names files that are no
readable note, `former` (`[{"name", "folder", "notes"}]`) projects beside this one whose folder
is gone, while this one has no kept notes; `POST .../memory/take-over` with
`{"folder"}` gives it theirs. `team` is true while others in the graph would see a team note.
`earlier` is true for a note that said something else before, and `gone`
(`[{"name", "where", "by", "at"}]`) names the deleted ones, with who deleted them when.
`GET .../memory/earlier?name=&where=` has the former texts of either, the newest first:
`{"texts": [...]}`, each like a note.

`PUT` takes `{"name", "text", "base", "where"}` and returns the notes; a note of
the session saved with `"where": "team"` or `"kept"` moves there, and one of these saved
with `"where": "session"` and its own `change_id` as `base` moves into the session;
`text: null` deletes the note. With `base`, the `change_id` you edited (`""` for a new
note), a note that changed since is left as it is and comes back in `conflict`;
without it the text is saved in any case. `stale` (`[{"words", "name", "where"}]`)
names the other notes that still say what the new text replaced. A name that cannot be used is a 400.
`GET` / `PATCH .../scratchpad` keep working as `{key: value}`.

#### Who made what, and spawn limits

Creatures carry `parent_creature_id` and `spawn`; channels carry `creator` and
`closed`. In `spawn`, `limit` is how many creatures may live below it and
`child_limit` below a new child of it, `generation` its place in the line (0:
privileged), `first` and `ratio` the rule of the line. `null` is unlimited.

| Method + path | Purpose |
|---|---|
| `DELETE /api/sessions/active/{session_id}/creatures/{creature_id}` | Remove a creature. Its children and channels go to its creator; with `?subtree=true` everything below it is removed too. `waiting` in the answer lists each one (`name`, `machine`) that goes only when its machine is back, `copies` each copy of a project (`name`, `folder`, `branch`) that stays because a bud left work in it. |
| `PUT /api/sessions/active/{session_id}/creatures/{creature_id}/spawn` | Change its limits: body `limit` (this creature; 400 for a privileged one), `first` and/or `ratio` (its whole line). Counts are a number from 0 or `"unlimited"`, `ratio` is from 0 to 1, and `"default"` clears one. Returns `{"spawn"}`. |
| `PATCH /api/sessions/topology/{session_id}/channels/{channel}` | Change a channel: body `description`, `closed` and/or `attention`. Of `attention` only the fields named change, of a member too; `null` takes one away. Returns the channel. |
| `POST /api/sessions/topology/{session_id}/channels/{channel}/send` | Send a message: body `content`, `sender` (default `"human"`) and `reply_to`, the id of the message it answers. With `message_id`, the id it shall have, a message that is sent again counts once. Returns `message_id`, with `held_for` / `not_delivered_to` naming machines that do not have it. |
| `GET /api/sessions/rooms` | Per running session and channel: the `last` message, how many are `new` to the user from `first_new` on, and how many `decisions` there are. `waits_for` names, by message, the machines that are away and get it once they are back. |
| `POST /api/sessions/rooms/{session_id}/{channel}/read` | The user has read up to `message_id`; without it, everything. |
| `POST /api/sessions/rooms/{session_id}/{channel}/read-now` | Creatures read now what waits for them in the channel: body `creatures`, their ids; without it everyone. Returns `readers`, the names of those who had something to read. |
| `POST /api/sessions/rooms/{session_id}/{channel}/stop` | Stop all members at once. What they told each other until then waits for the next message that is not a teammate's. |
| `GET /api/sessions/rooms/{session_id}/{channel}/decisions` | The messages that settled something, newest first. `PUT` or `DELETE` on `…/decisions/{message_id}` sets or takes the mark. |
| `GET /api/sessions/rooms/{session_id}/{channel}/find?q=` | The newest messages with every word of `q` in them or their sender; at most `limit`. |
| `GET /api/sessions/{session_id}/creatures/ch:{channel}/history` | A page of the channel's messages; `around=<message_id>` gives the page that shows that message. A message that answers another has `reply_to` and `quote` (`sender`, `sender_id` and the first 120 characters). `model` is the one that wrote it (`provider/name[@options]`), where that is known. |

### One creature becomes two

See the [guide](../guides/become-two.md) for what the second creature, the bud, has.
`{creature}` stands for `/api/sessions/{session_id}/creatures/{creature_id}`.

| Method + path | Purpose |
|---|---|
| `GET {creature}/bud` | What to know before: `{"cannot", "name", "folder", "same_folder"}`. `cannot` is empty or why it cannot: `outside`, `program`, `unsaved` or `older`. `name` is the one it would get, `folder` that of the creature. `same_folder` is empty or why there is no copy of the project: `not_a_repository`, `no_git`, `no_commit`, `sandbox` or `limited`. |
| `POST {creature}/bud` | Make it. All fields may be left out: `name`; `turn` and `branch`, the answer to begin after, else everything up to now; `folder`, `own` or `same`, else a copy where there can be one; `task`, said to the bud; `word`, said to the first one. Returns `{"creature_id", "session_id", "name", "bud_of", "folder", "branch", "carried", "left"}`. `carried` counts the files that came along uncommitted, `left` the new files that were too large. |
| `POST {creature}/give-back` | The bud writes down what the first one should know, gives it that text and leaves. Returns `{"creature_id", "name"}` of the first one at once, before it is done. |

The status of a creature that came out of another has `bud_of`: `{"creature_id", "name"}` of that one.
`creature_id` is empty when it is not in the team any more.

### Live creature jobs

#### `GET /api/sessions/{session_id}/creatures/{creature_id}/jobs/{job_id}/output`

What a running or finished job has written:
`{"job_id", "text", "start", "cursor", "live", "running", "state", "error", "duration"}`.
Without `after` it is the last 2,000 lines at most; pass the last `cursor` as `after`
to read on. `start` and `cursor` are byte positions, and a `start` beyond `after` means
output in between was left out. `live` is false for a job whose output appears only
when it ends (a sandboxed command, a tool that is no command). 404 for an unknown job.

---

### Pearls: what a creature made, with versions

A pearl is a page, document, code or image a creature made with `canvas`, a
picture it generated, or something the user kept.
Every change is a version, kept in the session. `{base}` stands for
`/api/sessions/{session_id}/creatures/{creature_id}/pearls`.

| Method + path | Purpose |
|---|---|
| `GET {base}` | `{"recorded", "pearls": [{"pearl_id", "kind", "title", "surface", "versions": [...]}]}`, oldest version first. `recorded` is `false` for a creature without a session. Query `branch_view`: a JSON object `{"<turn>": <branch>}`; without it the creature's selected branch. |
| `GET {base}/saved-as` | The `session` and `creature` these pearls have in `/api/pearls`. Each machine of a team has a file of its own. |
| `GET {base}/{pearl_id}/versions/{version_id}` | One version. A page carries `html`, `data`, `allowed_hosts` and `state`, a document or code `text`. |
| `GET {base}/{pearl_id}/versions/{version_id}/content` | The content file. It never changes, so it may be cached. |
| `POST {base}/{pearl_id}/versions/{version_id}/errors` | `{"errors": [{"message", "line"}]}`, script errors of a page the user has open (`version_id` may be `latest`; `line` 0 when unknown). The creature reads them with its next request. Returns `{"told"}`, `false` for an earlier version. |
| `GET /api/sessions/{session_id}/pearls` | The lists of all creatures of the session at once: `{"creatures": {"<creature_id>": <as GET {base}>}}`. A creature that cannot be read within a few seconds is left out. |
| `GET /api/pearls` | The newest version of every pearl of all saved sessions, changed last first: `{"pearls", "sessions", "projects", "total", "cut", "unread"}`. Unchanged copies in several sessions are one row, whose `in_sessions` names them all; `in_text` has the words of `search` that only the pearl's text holds, and `excerpt` then begins where they stand; those with the words in the title come first, and a word before a part of one; `title_only` searches just the titles. Of a page the words count that a reader sees. The first 200,000 characters of a text are searched; `cut` counts the longer ones that were not found. `projects` are those with pearls. Query `search`, `kind`, `project` (an id, or `none`), `limit` (default 60, at most 1000), `offset`, and `refresh`, which looks for new session files first. `unread` counts the sessions that did not fit into the time of this answer; asking again goes on with them. |
| `GET /api/pearls/{session_name}/{creature_name}/{pearl_id}` | One pearl by the `session` and `creature` of its row in `GET /api/pearls`, whether the session runs or not; nothing is started. `{"creature", "pearl", "state", "running", "machine", "away", "session"}`: `pearl` with its versions as in `GET {base}` below, `state` what a page keeps, `running` the `{session, creature}` to use the live routes with or `null`, `away` whether `machine`, which owns the session, is not connected, and `session` its row. |
| `GET /api/pearls/{session_name}/{creature_name}/{pearl_id}/versions/{version_id}`, `…/content` | One version and its content file, as `GET {base}/{pearl_id}/versions/{version_id}` below. |
| `POST /api/pearls/{session_name}/{creature_name}/{pearl_id}/versions` | Append the user's version: `{"based_on", "content", "title"}`. A running creature adds it itself; else it is written into the saved session, on the machine that owns it, and the creature learns of it with the next message. Returns the creature's list. `409` when a newer version exists, `503` while the machine is away, `423` while another program has the session open. |
| `POST /api/pearls/{session_name}/{creature_name}/{pearl_id}/versions/{version_id}/restore` | Append that version as the newest one, answered in the same way. |
| `POST /api/pearls/{session_name}/{creature_name}/{pearl_id}/state` | Merge `{"state": {...}}` into what the page keeps. |
| `POST /api/pearls/{session_name}/{creature_name}/{pearl_id}/messages` | Send `{"name", "data", "origin"}` from the page to its creature; `400` when the session does not run. |
| `DELETE /api/pearls/{session_name}/{creature_name}/{pearl_id}` | Delete it by those names, whether the session runs or not; `423` while another program has the session open. Returns `node` and `node_waits`: when true, the machines in `node` are away or did not answer, and delete it from their copies once they are back. |
| `POST {base}/{pearl_id}/versions/{version_id}/restore` | Append that version as the newest one; returns the updated list. `409` when it already is the newest. |
| `POST {base}/{pearl_id}/versions` | Append the user's own version. Body `{"based_on": "<version_id>", "content"?, "title"?}`; returns the updated list. `409`, and nothing is saved, when `based_on` is not the newest version. |
| `POST {base}` | Make a pearl. Body `{"kind", "title", "content"}`, or for an image `{"kind": "image", "artifact"}` with the path of a picture in the session's artifacts; returns the updated list with the new `pearl_id`. What a pearl of that kind already holds returns that pearl. |
| `DELETE {base}/{pearl_id}` | Delete the pearl with every version; returns the list that is left. In every list `deleted` maps a deleted `pearl_id` to the artifacts it had. The chat keeps its record, and the creature reads of it with its next request. `404` for a pearl that is not there. |

A version has `version_id`, `number`, `title`, `artifact`, `media_type`, `size`, `made_by`
(`creature` or `user`), `made_at` and `change` (`kind`: `made`, `edited`,
`replaced`, `updated`, `data` or `restored`). An unknown version is `404`.
Attached clients get a `pearl_version` frame for each new version.

---

## Projects

A project is a working folder on one node. Sessions belong to the deepest
project whose folder is their `pwd` or a parent of it on the same node; a
session with no `pwd` is *unassigned*. **Found** projects come from the
session history (every distinct `pwd` that is not inside a saved project or
inside another session folder). **Saved** projects are the ones the user
added or changed; they live in `projects.json` in the config folder
(`users/<id>/projects.json` per user with multi-user auth). A project `id`
is stable: a found project keeps its id after it is saved.

Project object (`P`):

```json
{
  "id": "p_1a2b3c4d5e6f", "path": "/home/me/repo-x", "node": null,
  "name": "repo-x", "pinned": false, "hidden": false, "saved": false,
  "exists": true, "session_count": 12, "running_count": 1,
  "last_active": "2026-11-20T10:00:00+00:00"
}
```

`mcp_servers` says how many MCP servers every session of the project has; it is there
only when there are some, and not for a project on another machine. `/api/projects/{id}/mcp` lists, adds, switches and removes them.

`node` is `null` for this host, else the worker node id. `name` defaults to
the last folder segment. `exists` is whether the folder exists on this host
(`null` for a remote node). `running_count` counts live sessions;
`session_count` / `last_active` come from the session index.

### `GET /api/projects`

- Query: `include_hidden` (bool, default `false`).
- Response: `{"projects": [P, ...], "unassigned": {"session_count",
  "running_count", "last_active"}}`. Order: pinned first; in each group the projects
  without a place of their own (most recent `last_active`, then name), then the others in
  the order that was saved. `above` of a project holds the folders around it that tell it
  from others of the same name (or its machine), and is empty when no other has the name.

### `PUT /api/projects/order`

- Body: `{"order": [{"id", "path", "node"}, ...], "node": str|null, "pinned": bool,
  "include_hidden": bool}`: all displayed projects of one node and one pin group. `path` and
  `node` of an entry are needed for a found project, which this saves.
- Response: as `GET /api/projects`. `400` when the list is not complete, `404` for an
  unknown id.

### `GET`, `PUT /api/projects/{id}/session-order`

The order of a project's saved sessions, as names: `{"order": [str, ...]}`. The first
`GET` makes it from the sessions, the last used first.

### `PUT /api/sessions/{name}/project`

Move a session to a project; its creatures work in that folder from then on.

- Body: `{"project_id": str}`.
- Response: `{"pwd", "project", "pwd_change_pending", "pwd_change_error"}`; `202` while the
  move waits for the end of a turn.

### `POST /api/projects`

- Body: `{"path": str, "node": str|null, "name": str|null}`.
- Response: `P` (saved). Adding a folder that is already saved returns that
  project (renamed if `name` is given, and shown again if it was hidden).
- `400` when a folder on this host is not an existing absolute directory.

### `PATCH /api/projects/{id}`

- Body: any of `{"name": str|null, "pinned": bool, "hidden": bool}`. Only
  sent fields change; `"name": null` restores the default name. Changing a
  found project saves it.
- Response: `P`. `404` for an unknown id.

### `DELETE /api/projects/{id}`

Forget a saved project. Its sessions are not touched; a folder that still
has sessions comes back as a found project.

- Response: `{"status": "forgotten", "id"}`. `404` when no saved project has
  this id.

All project routes follow the request's user under multi-user auth (no admin
token needed).

---

## The node process

Requests about creatures wait while their process starts, and get `503` while it is stopped.

### `GET /api/node`

`{"separate": false, "state": "ready"}` when the creatures run in the server. Else
`state` is `starting`, `ready`, `busy`, `restarting` or `stopped`, with `since` (seconds),
`crashes`, `exit_code`, `left_out`, the sessions that were not opened again, and
`next_try`, when KT starts a stopped one again (seconds since 1970, else `null`).
`hangs` is true for a `busy` one that has not answered for 10 seconds longer than
`KT_LOOP_END_SECONDS`; the page then offers a restart, which leaves its turns to the user.
In both cases `disk_full` tells whether the disk of KT is full, so that it only reads.
`replaced` is `null` until another KT was installed since the server started, and for who may
not change the server. Then it is `{"version", "harmed", "restarts"}`: the installed version, `""`
when KT was removed; whether files of the running one are gone or replaced; and whether
`POST /api/app/restart` starts the installed one. That route ends a server started by
`kt serve start` or at a login, and starts it again with the same options; `409` for others.
While creatures run the former code of updated packages, `old_code` has `packages`, `losses`, for
which their restart waits (rows as below), `at_next_start`, what needs a start of KT itself, and
`by_hand`, true where only `POST /api/node/restart` starts them again (the app on a phone).
`WS /ws/changes` tells about it as the kind `node`.

### `GET /api/node/losses`

What a restart of the creatures would end now, rows of `{kind, creature, name, why}`; their sessions
come back. `kind` is `turn`, `command`, `terminal`, `line` (a `!` command, its text in `name`),
`browser`, `computer`, `mcp`, `plugin`, `unsaved`, `time`, `job`, `others` or `unknown`.

### `POST /api/node/start`, `POST /api/node/restart`

Start a stopped process now, or close its sessions and open them in a new one. Both answer
like `GET /api/node`. `start` answers `409` when the creatures run in the server; `restart` then opens
the sessions of all accounts again and needs the admin role.

### `POST /api/sessions/{session_id}/creatures/{creature_id}/go-on`

Have a creature go on with the turn that was cut off (its turn status has
`"cut_off": true`). Response: `{"going": bool}`, `false` when there is none.

`{"more": true}` goes on beyond the limit that ended the turn, such as the `cost_budget` of the plugin `budget`; without such a limit it answers as when there is nothing to go on with.

### `POST /api/sessions/{session_id}/go-on`

Have every creature of the session go on that one restart of KT cut off. Body `{"id"}`: that of
an entry of `cut_off` (`{id, creatures, at, crashed, unexpected}`, `crashed` when only the process
of the creatures ended, `unexpected` when all of KT ended without being told to) in `GET /api/sessions/open`. Response:
`{"going": [names]}`, empty when nothing of it waits any more.

### `POST /api/sessions/{session_id}/creatures/{creature_id}/outage`

End the wait of a creature whose model's service does not answer. Body `{"stop": bool}`:
`false` (the default) asks the service now, `true` gives up. Response: `{"waited": bool}`,
`false` when nothing waited. During the wait the creature's `turn` has
`"outage": {"service", "at", "try", "of", "who"}`: the time of the next try, its number,
how many there are (0: no end) and the sub-agent that waits, or an empty text. `waits_since`
(or null) and `waited_s` say how much of the turn was no work. The chat socket sends the
same as a `service_outage` frame, with `null` when the wait is over.

A request that a service has had for 20 seconds without beginning to answer is no such wait. The
chat socket tells it as a `service_silence` frame, `"silence": [{"service", "waits_since", "how",
"job"}]`, whenever that list changes, empty once all have an answer; `session_info` carries it too.
`how` is `silent`, `works` (the service sends signs of life), `thinks`, or at once `again`: the
service did not answer and is asked again, with `try` and `of` as above. `job` is the job id of
the sub-agent that asks, or an empty text for the creature itself.

## Happenings

What the devices of the account say has happened. It wakes every creature of a session that runs, on any machine, and
every Gems that waits for it (`type: happening`, `wakes_on`).

| Request | |
|---|---|
| `POST /api/happenings` | `{source, what, which, at}`: `source` names the device, `what` is one word (`charging`, `unplugged`, `tag`, `arrived`, `left`), `which` the one of that kind, `at` seconds since 1970, now when left out. Answers `{status, woken}`: `status` is `taken`, `known` (the same less than a minute before or after; it wakes nobody again and gets the same answer) or `late` (older than twelve hours). `woken` has `name` and `place` (`session/<id>`, `gems/<id>`), which the page opens as `/?open=<place>`. Safe to send again after an error. |
| `GET /api/happenings` | `{happenings}`: the last 50, the newest first, with whom each has `woken`. |

## Gems

The [Gems](../guides/gems.md) of the caller's account. With accounts on, a caller who is not
logged in gets 401.

| Method + path | Purpose |
|---|---|
| `GET /api/gems` | All Gems of the account: state, next wake, open entries, new results, and `ringing` (`id`, `at`, `text`), the unread results whose time to ring has come. |
| `POST /api/gems` | Set one up: `name`, `purpose`, `looks_after`, `creature`, `model`, `look`, `settings`. It wakes at once. |
| `GET /api/gems/options` | Rhythms, accepted time forms and the default settings. |
| `GET /api/gems/options/month?model=&gem=` | What each rhythm uses in a month with `model`: `rhythms` has `tokens` and `usd` (null with a `subscription` or without a known price). `measured`: by what the Gems `gem` used in its last days, else a guess. |
| `GET \| PATCH \| DELETE /api/gems/{gem_id}` | Read with all settings, change what is given, or remove. Sessions stay. |
| `POST /api/gems/{gem_id}/open` | Load its session; returns `session_id` and `creature_id` to talk to. |
| `GET /api/gems/{gem_id}/used` | `days`, `tokens` and the cost of the last seven days: its own session and those it started. |
| `POST /api/gems/{gem_id}/wake` | Wake it now. |
| `POST /api/gems/{gem_id}/rest` | Rest until the next morning, until `until`, or stop resting with `end: true`. |
| `GET /api/gems/{gem_id}/diary` | Its wakes, newest first. Query: `limit`, `before`. |
| `GET \| POST /api/gems/{gem_id}/work` | Its list, or a new entry: `what`, `state`, `note`, `wake`. |
| `PATCH \| DELETE /api/gems/{gem_id}/work/{item_id}` | Change or remove an entry; an empty `wake` ends its times. |
| `GET /api/gems/{gem_id}/results` | What it told the user, newest first. |
| `POST /api/gems/{gem_id}/results/{result_id}/opened` | Mark a result as read. |
| `GET /api/gems/{gem_id}/chat` | The chat apps that are installed with their steps, and the bots of this Gems with state, problems, places and who is heard. `pair` (`{code, url}`) is set until the owner has sent the code to the bot. |
| `GET /api/gems/{gem_id}/chat/symbols` · `GET /api/gems/{gem_id}/chat/symbols/picture` | The emoji and stickers of its chat apps as `[{token, key}]`, and the picture of one (`key`) as it came. |
| `POST /api/gems/{gem_id}/chat/links` | Connect a bot: `app`, `token`, `language`. 400 with a sentence that says what to click. |
| `POST /api/gems/{gem_id}/chat/links/{link_id}/check` · `DELETE /api/gems/{gem_id}/chat/links/{link_id}` | Ask the app again and reconnect; or remove the bot with its token. |
| `PATCH \| DELETE /api/gems/{gem_id}/chat/links/{link_id}/places/{place_id}` | Change `kind` (`mine`, `group`), `everybody`, `people` (`{id: name}`), `collect_seconds` (`null`: 2 in `mine`, 10 in `group`), `shows_typing`; or forget the place. |
| `GET /api/looks` | The pictures the account made for its creatures and Gems, `{looks, limits}`: `id` (for `look`), `name`, `color`, `pictures`, `loops`, `version`, and how large files may be. |
| `POST /api/looks/drafts` | Begin one. The body is a zip file with the pictures, or empty. Every answer about a draft says all of it: `id`, `parts` (by picture `file`, `fault`, `notes`), `missing`, `unused`, `look`. `fault` (`code`, `text`) says why a zip file is of no use. |
| `PUT \| DELETE /api/looks/drafts/{draft}/{part}` | Take the body as one picture (`still`, `work`, `wait`, `idle`, `sleep`, `face`; `?name=` its file name), or take it out. |
| `POST /api/looks` | Keep a draft: `{draft, name}`. |
| `GET /api/looks/{look}/{picture}.webp` | One picture of a look or a draft, drawn anew by KT. |
| `DELETE /api/looks/{look}` | Delete one; `gems` names the new look of each Gems that had it. |

---

## Symbionts

Agents outside KT that manage the whole KT of the caller's account; see
[Symbionts](../guides/symbionts.md#the-whole-kt). Accounts and laboratory hosts: as for Gems.

| Method + path | Purpose |
|---|---|
| `GET /api/symbionts` | `symbionts`: `id`, `name`, `here`, `waiting`, `last_seen`, `left`, `unread`, `open_work`, those that left included; `invitations`: `guest_id`, `expires_at`. |
| `POST /api/symbionts/invitations` | A one-time `code`, given only in this answer, with `guest_id` and `expires_at`. |
| `DELETE /api/symbionts/{id}` | End its stay, or take back an invitation; the record is kept. |
| `DELETE /api/symbionts/{id}/record` | Delete the record of one that has left. |
| `GET /api/symbionts/{id}/timeline` | `entries`, newest first, and `more`. Query: `limit`, `before` (a `seq`). |
| `GET /api/symbionts/{id}/work` | Its list. |
| `POST /api/symbionts/{id}/messages` | Words of the user: `text`. |
| `POST /api/symbionts/{id}/read` | The user has seen everything up to the entry `seq`. |

---

## Drive records

Records for the [Drive runtime](../concepts/multi-agent/drive.md). A
*session* is a Terrarium graph, so `{session_id}` is the graph id the
operation runs against. The actor is derived from the authenticated
request (a single-tenant caller is the operator console; an L4 user acts
as itself, `admin` role granting graph-authority elevation) — never from
the body. List rows redact `spec`/`evidence`; detail is returned only to
an authorized caller. These endpoints exist only when the target
Terrarium was constructed with a Drive runtime.

| Method + path | Purpose |
|---|---|
| `GET /api/sessions/{session_id}/drives` | List redacted rows. Query: `status`, `kind`, `owner`, `assignee`, `mine` (bool), `include_terminal` (bool). |
| `POST /api/sessions/{session_id}/drives` | Create a Drive owned by the caller by default. |
| `GET /api/sessions/{session_id}/drives/{drive_id}` | Full detail (or a redacted row for an unauthorized caller). |
| `PATCH /api/sessions/{session_id}/drives/{drive_id}` | CAS-checked non-identity patch (title/spec/priority/…). |
| `POST /api/sessions/{session_id}/drives/{drive_id}/assign` | Assign/reassign to a graph member (graph authority). |
| `POST /api/sessions/{session_id}/drives/{drive_id}/unassign` | Unassign (graph authority). |
| `POST /api/sessions/{session_id}/drives/{drive_id}/owner` | Transfer the ownership boundary (audited). |
| `POST /api/sessions/{session_id}/drives/{drive_id}/transition` | Pause/resume/wait/block/cancel, or start a cancelled one again with `active`. |
| `POST /api/sessions/{session_id}/drives/{drive_id}/propose` | Propose a terminal transition (complete/fail) with evidence. |
| `POST /api/sessions/{session_id}/drives/{drive_id}/approve` | Approve a pending terminal proposal. |
| `POST /api/sessions/{session_id}/drives/{drive_id}/progress` | Append a progress observation (append-only). |
| `GET /api/sessions/{session_id}/drives/{drive_id}/deliveries` | Delivery history (retry / recovery / dead-letter). |
| `GET /api/sessions/{session_id}/drives/{drive_id}/progress` | Append-only progress observations. |
| `POST /api/sessions/{session_id}/drives/{drive_id}/wake` | Let the creature go on with it now. |
| `GET /api/sessions/{session_id}/drives/{drive_id}/audit` | Every change, with who made it. |
| `POST /api/sessions/{session_id}/drives/deliveries/{delivery_id}/replay` | Replay a dead-letter delivery (mints a new delivery). |

Bodies and semantics:

- Every mutating body carries `expected_revision` (except `progress`,
  which is append-only) and an optional `idempotency_key`. A stale
  revision is `409`; a reused idempotency key with different content is
  also `409`.
- Detail/response shapes are the service `DriveView` serialization
  (record + assignment + derived `availability`/`durability` +
  actor-scoped `allowed_actions`). `pending_proposal_id` names the
  terminal proposal that waits for an approver, or is null. `goes_on_at` is
  when a Drive goes on whose last turns got nothing done, or null. `waits_for`
  lists the work its creature gave away and that it waits for, each
  `{"kind", "name"}` with the kind `creature`, `subagent`, `tool`, `command`
  (without a name) or `machine` (one that cannot be asked); empty while it waits
  for nothing. `status_change`
  is `{"what", "by", "at"}`: what gave the Drive its status (`resumed`,
  `restarted`, `paused`, `interrupted`, `cancelled`, …), the actor and the time;
  null in records written before it was kept.
- `propose` returns the updated detail when policy accepts immediately,
  or `{"proposal_id": ..., "target_status": ..., "pending": true}` when
  a verifier or a distinct approver must finalize — then call `approve`
  with that `proposal_id`.
- Drive is delivered at least once with logical dedupe; there is no
  exactly-once guarantee, and a resumed attempt may surface a recovery
  warning (see [Drive](../concepts/multi-agent/drive.md#delivery-at-least-once-logically-deduplicated)).

### `GET /api/persistence/viewer/{session_name}/drives`

Read-only persisted Drive rows for a **saved** (non-live) session, read
straight from the session's Drive sidecar (`<name>.kohakutr.drives`)
without resuming it. Rows are redacted and carry no `allowed_actions`
(the viewer is read-only). `404` if the session file does not exist.

### Status codes for Drive endpoints

Beyond the generic table, Drive errors map through the `DriveError`
adapter in `api/app.py`:

| Status | When |
|---|---|
| `409` | revision conflict / idempotency conflict |
| `403` | permission denied (actor lacks the capability) |
| `422` | registration disabled / incompatible / not found, or an invalid transition |
| `404` | Drive / session not found |
| `400` | malformed body |
| `429` | backpressure (per-graph / per-creature limit exceeded) |

Error bodies are `{"detail": "<message>"}` like every other route.

---

## Files

Every route here except `browse` takes the query parameter `node`: the connected
machine whose files are meant. Without it they are the files of this server.
Uploads and downloads of another machine are streamed through this server.

The files of a place where a creature works are asked for with `place` instead: the text of the place, such as `dev@vps.example`; `node` then names the machine the connection starts from.

Errors carry `{"code", "detail"}`: `outside`, `denied` → `403`; `missing`,
`not_running` → `404`; `exists` → `409`; `remote` (the other machine runs a version
of KohakuTerrarium that is too old for this) → `409`; `too_large` → `413`;
`binary` → `415`; `no_space` → `507`; `invalid`, `directory`, `not_a_folder` →
`400`; `failed` → `500`. Some paths that are not open to an account get the `403`
described in [Authentication](../guides/authentication.md) instead.

### `GET /api/files/tree`

Nested file tree.

Query params: `root` (required), `depth` (default `3`, clamped `1..10`).

Response: recursive object
`{"name", "path", "type": "directory"|"file", "children": [...], "size"}`.

### `GET /api/files/find`

Files below a folder by a part of their name or path, at most 30, the best match
first. Hidden and git-ignored files are left out. The names of a folder are kept for
half a minute.

Query params: `root` (required), `query`.

Response: `{"children": [{"path", "name"}]}`; `name` is the path below `root`.

### `GET /api/files/browse`

Directory-browse view for filesystem UI. With accounts on, the caller's own work
folder is the first of the `roots`. `node` names a connected machine whose folders are
listed instead of this server's.

Query params: `path` (optional), `node` (optional).

Response:
`{"current": {...}, "parent": str|null, "roots": [...], "directories": [...]}`.

On Windows, `roots` are the assigned drives. Without `path`, each drive is
checked and gets up to one second to answer: a drive that is not ready or has no
medium is left out, and one that has not answered yet is still listed. With
`path`, only that directory is read, and `roots` reflects earlier checks.

### `GET /api/files/read`

Read a text file.

- Query params: `path` (required), `session` and `creature` (optional, together).
- Response: `{"path", "content", "size", "modified", "language"}`.

With `session` and `creature` the file is one that this creature names: `path` may
be relative to its working directory, or be an artifact URL of its session. It may
lie outside that directory, as far as the caller may read files there. A network
share outside it is refused as `outside`, a URL as `invalid`, and a text over 2 MB
as `too_large`. The creature is looked up in the
requesting user's own engine, and the file is read on the machine that runs it.

### `GET /api/files/raw`

A file's bytes with its media type. Same query params and errors as
`GET /api/files/read`, with a 32 MB limit for a file of a creature, unless `download=true`. Responses carry
`X-Content-Type-Options: nosniff`; HTML, SVG and XML also carry a sandboxing
`Content-Security-Policy`, and HTML of a creature is returned as `text/plain`.

- `conversation` and `speaker` name the session and creature that show the file. It
  is then read on the machine of that session; `503` with the code `away` when that
  machine is not connected.
- `Range` and `If-Range` work for files of this server and of other machines: `206`
  with the part, `416` when the file has none of it. A file of another machine
  answers several ranges at once with the whole file. When it changes on the way,
  the response breaks off.

### `GET /api/files/space`

How much room there is for a file; `path` need not exist yet.

- Query params: `path` (required).
- Response: `{"free"}`, in bytes.

### `POST /api/files/write`

- Body: `FileWrite` (`path`, `content`).
- Response: `{"success": true, "size"}`.
- Side effects: parent directories created.

### `POST /api/files/upload`

Save the request body, the bytes of one file. The file appears once it is
complete.

- Query params: `path` (required), `replace` (default `false`).
- Response: `{"success": true, "size"}`.
- With `session` and `creature` the file, of any size, goes into that creature's working
  directory on the machine that runs it: `path` is its name, `folder` the folder inside
  the directory (default `attachments`, `.` for the directory itself). It gets a name not
  taken yet, and the response carries the full `path` there. A `folder` outside the
  directory is refused.
- Errors: `path` exists and `replace` is not set → `409`. There is no size limit; a
  disk that fills up answers `507` and keeps nothing of the file.

### `POST /api/files/rename`

- Body: `FileRename` (`old_path`, `new_path`).
- Response: `{"success": true}`.

### `POST /api/files/delete`

Delete a file, or a directory with all it holds.

- Body: `FileDelete` (`path`).
- Response: `{"success": true}`.

### `POST /api/files/mkdir`

Recursive mkdir.

- Body: `FileMkdir` (`path`).
- Response: `{"success": true}`.

### `GET /api/sessions/{session_id}/creatures/{creature_id}/changes`

Files in the creature's working directory that differ from the last commit,
staged or not, new files included. Read on the machine that runs the creature;
nothing in the repository is changed, and no program its configuration names is
run.

Query params: `root` (optional): another repository from `repos`.

```json
{
  "working_dir": "/work", "root": "/work",
  "base": {"commit": "1a2b…", "branch": "main"}, "reason": null,
  "files": [{"path": "src/a.py", "status": "modified", "kind": "file",
             "added": 3, "removed": 1, "binary": false}],
  "truncated": false,
  "repos": [{"root": "/work", "kind": "main", "branch": "main"}]
}
```

- `status`: `added`, `deleted`, `modified`, `renamed` (with `old_path`) or
  `conflicted`. `kind`: `file`, `symlink` or `submodule`.
- `added` / `removed` are `null` for binary files and files over 5 MB.
- `mode_changed: true`: the file's mode changed. `readable: false`: the name is
  not valid text, so `diff` cannot be asked for it.
- `repos` also lists linked worktrees, submodules and nested repositories
  (`kind`: `main`, `worktree`, `submodule`, `nested`).
- When there is nothing to compare with, `base` is `null` and `reason` is
  `not_a_repository`, `no_git`, `no_working_dir`, `timeout`, `unsupported` or
  `failed`.
- Errors: a `root` outside the workspace → `400`; unknown creature → `404`.

### `GET /api/sessions/{session_id}/creatures/{creature_id}/diff`

One file's change, line by line.

Query params: `path` (required, relative to `root`), `old_path` (a renamed
file's earlier name), `root`, `context` (default `3`: unchanged lines around a
change).

Response: `{"path", "root", "reason", "status", "kind", "added", "removed",
"binary", "truncated", "hunks"}`. A hunk is `{"old_start", "old_lines",
"new_start", "new_lines", "header", "lines"}`, and a line
`{"kind": "context"|"added"|"removed", "old", "new", "text"}`, where `old` and
`new` are line numbers. A line may also carry `cr` (it ends in CRLF),
`no_newline` (the file ends without one) or `cut` (over 2000 characters). At most
5000 lines are sent; `truncated` says more were left out. `status` is `null` for
a file without changes. `reason` can also be `too_large`.

### `POST /api/sessions/{session_id}/creatures/{creature_id}/undo`

Take back lines that file tools of the creature changed, or make them again. Works while the creature runs, on
its machine; the creature learns of it with its next input.

Body: `{"changes": [...], "again": false, "texts": {}}`. `changes` are the `change` fields of tool results, oldest
first; each may have `only`, the numbers of the places meant (a new file is place `0`; to make it again,
`made` needs its `text`). `texts` maps paths to unsaved texts of open files.

Response: `{"done": ["<change id>:<number>"], "refused": [{"key", "path", "reason"}], "texts": {path: text}}`.
`texts` holds the unsaved texts after the undo. A `reason` is `changed` (the lines are different by now),
`unclear` (they stand there more than once), `unsaved`, `missing`, `exists`, `denied`, `elsewhere` (it was made on another
computer, named in `at`) or `lost` (the change
was not kept).

### `GET /api/sessions/{session_id}/creatures/{creature_id}/undone`

Response: `{"undone": ["<change id>:<number>"]}`, the places that are taken back now.

---

## Settings and configuration

### API keys

#### `GET /api/settings/keys`

Return `{"providers": [{"provider", "backend_type", "env_var", "has_key", "masked_key", "available", "built_in"}]}`.

Each row also has `keys`: `[{"id", "name", "masked", "source", "used", "state"}]` in the order of use, with
`source` `stored` or `env` and `state` null or `{"kind": "limited" | "spent" | "wrong", "left_s", "told"}`; and
`rotate`, whether KT goes on with the next key when one is refused.

#### `POST /api/settings/keys`

- Body: `ApiKeyRequest` (`provider`, `key`, optional `name`). Without `name` it is the first key, in place of
  the one before; with it, one more behind the others.
- Response: `{"status": "saved", "provider"}`, for an added key also its `id`.

#### `PATCH /api/settings/keys/{provider}`

- Body: `id` with a new `key` or `name`, `order` (a list of ids; those left out come behind), `rotate`.
- Response: `{"status": "saved", "provider"}`.

#### `DELETE /api/settings/keys/{provider}`

`?id=` removes that key; without it the first one goes, and the next takes its place.

Response: `{"status": "removed", "provider"}`.

### Codex

#### `POST /api/settings/codex-login`

Sign in to Codex on the computer that runs the server and answer once that is
done; the user sees the page or the code only there. Response:
`{"status": "ok", "expires_at"}`.

#### `POST /api/settings/codex-login-stream`

Sign in to Codex and show the user what to do, as one JSON object per line.

- Query: `way` = `code` (default) or `browser`; `node` = a worker, which always
  uses the code. `browser` is for a page on the same computer as the server,
  because the sign-in page comes back to port 1455 or 1457 there; when both are
  taken the stream gives a code.
- Events: `{"event": "browser_url", "url"}` or `{"event": "device_code",
  "verification_url", "user_code", "expires_in"}`, `{"event": "ping"}` while
  waiting, and at the end `{"event": "completed", "expires_at"}` or
  `{"event": "error", "message"}`.
- One sign-in runs at a time: a new one ends the earlier one, which gets an
  `error` event.
- Closing the connection ends the sign-in, except on a worker, where the code
  stays valid until it expires or a new sign-in begins.

#### `GET /api/settings/codex-status`

Return `{"authenticated", "expired"?}`.

#### `GET /api/settings/codex-usage`

Codex usage and what is left of its limits. Without a login `status` is `not_logged_in`, and
`auth_expired` when only a new sign-in helps. `401`: the login could not be renewed just now.

#### `GET /api/usage/plan?provider=NAME`

What is left of the subscription of a provider: `codex`, `grok-subscription`, `glm-coding`, or one
of a package with [`plan_windows`](../guides/packages.md#custom-llm-backends-llm_backends). `{"status",
"captured_at", "windows": [{"name", "minutes", "used_percent", "resets_at", "measured_at"}], "reset_cards"?}`. `status` is `ok`,
`no_data` when nothing is known, or `unavailable` when the provider did not answer. `measured_at` is
the time of the answer that told the figure, null when it was asked now. A GLM Coding Plan, also one of your
own provider at `https://api.z.ai/api/anthropic`, has `reset_cards`: `[{"id", "kind", "expires_at"}]`, the next to
expire first. A card of the `kind` `five_hour` refills the 5-hour limit, one of `week` both.

#### `POST /api/usage/plan/reset-card`

Use up one of the `reset_cards`, which cannot be undone. KT never does this by itself.

- Body: `{"provider", "card"}`, the `id` of the card. `?node` as above.
- Response: `{"outcome", "message"?}`. `outcome` is `used`; `gone` when the card is not there any more; `refused`
  by the service, with its `message`; `unavailable` when the service was not reached and the card is still there; or
  `unknown` when it did not say what happened. After `unknown` read the cards again before you use another one.

### Backends

#### `GET /api/settings/backends`

`{"backends": [{"name", "backend_type", "base_url", "api_key_env", "provider_name", "provider_native_tools", "built_in", "has_token", "available", "model_fields", "site"}]}`. `site` is `international` or `china` for a company with a site for each, and empty for any other. `model_fields` names which of `max_output`, `temperature`, `reasoning_effort` and `service_tier` a request to it carries; `codex` leaves out `max_output`, which it sends [only when somebody set it](configuration.md#the-output-limit-of-a-codex-backend).

#### `GET /api/settings/native-tools`

Return metadata for every provider-native built-in tool:
`{"tools": [{"name", "provider_support", "description"}]}`.

#### `POST /api/settings/backends`

- Body: `BackendRequest` (`name`, `backend_type` default `"openai"`,
  `base_url`, `api_key_env`, `provider_name`, `provider_native_tools`, `api_dialect`, `parallel`).
- Response: `{"status": "saved", "name"}`.

#### `PUT /api/settings/backends/{name}/outage`

Changes what happens [while the service of a provider does not
answer](configuration.md#while-a-service-does-not-answer). Admin.

- Body: any of `enabled`, `tries` (0 has no end) and `first_wait` (seconds); `{}` brings the
  defaults back.
- Response: `{"name", "outage": {"enabled", "tries", "first_wait"}}`. Each row of
  `GET /api/settings/backends` has the same `outage`.

#### `DELETE /api/settings/backends/{name}`

Deletes a provider of the user and its key. Built-in backends cannot be
deleted (`400`).

- Query: `presets` (default `false`). With `true` the provider's presets are
  deleted too, and with them the default model and the sub-agent and child
  models that named one of them. Without it the presets stay in the list with
  `provider_missing: true` and work again when a provider of that name is added.
- Response: `{"status": "deleted", "name", "presets": [], "kept_presets": [], "without_model": []}`.
  `presets` are the deleted ones and `kept_presets` those without a provider now,
  as `provider/name`. `without_model` lists every setting that named one of them
  and finds no model now, as `{"kind", "name", "model"}`; `kind` is `default`,
  `subagent`, `child`, `summary`, `plugin`, `tool` or `gem`.
- A running session keeps the model it has.

### Profiles

#### `GET /api/settings/profiles`

`{"profiles": [...]}` with fields `name, model, provider, backend_type, base_url, api_key_env, max_context, max_output, temperature, reasoning_effort, service_tier, extra_body, takes`.

#### `POST /api/settings/profiles`

- Body: `ProfileRequest`. `takes` is a list of `image`, `audio` and `video`, what the model gets
  beside text; `null`: KT finds out. `price` is what the user pays, `{input, output, cached?, cache_write?}` in
  US dollars per million tokens; `null`: the price KT knows. Left out, each stays as it is.
- Response: `{"status": "saved", "name"}`.

#### `DELETE /api/settings/profiles/{provider}/{name}`

Response: `{"status": "deleted", "name"}`.

#### `GET /api/settings/default-model`

`{"default_model"}`.

#### `POST /api/settings/default-model`

- Body: `DefaultModelRequest` (`name`).
- Response: `{"status": "set", "default_model"}`.

#### `GET /api/settings/compact-model`

`{"compact_model"}`. Empty: every creature's own model.

#### `POST /api/settings/compact-model`

- Body: `DefaultModelRequest` (`name`; empty for the creature's own model).
- Response: `{"status": "set", "compact_model"}`.

#### `GET /api/settings/compact-idle`

`{"tokens", "default"}`: from how many tokens on idle conversations are compacted, `0` for
never, and the number that the switch on the page sets.

#### `PUT /api/settings/compact-idle`

- Body: `{"tokens": 150000}`; `0` turns it off.
- Response: as from `GET`.
- 400 for what is no whole number from 0 on.

#### `GET /api/settings/pictures`

`{"model", "last_pictures", "usual", "models", "providers"}`. `model` is the default model that
draws, `provider/model`, empty while `usual` draws; `last_pictures` is `-1` while the creature
decides. `models` lists every one with `available`, `format` and what it can do.

#### `PUT /api/settings/pictures`

- Body: `{"model", "last_pictures"}`; what is not named stays, `null` takes it back.
- Response: as from `GET`. 400 for a provider that does not exist or a number over 16.

#### `POST /api/settings/pictures/models`

- Body: `{"provider", "model", "format"}`; `format` is `openai`, `gemini` or empty for the usual
  one of the provider.
- Response: the row of the model as in `models`.

#### `DELETE /api/settings/pictures/models`

Removes a model that was added: `?provider=&model=`.

#### `GET /api/settings/voice`

`{"model", "usual", "words", "models", "local", "offered", "providers"}`. `model` writes down what the user says,
`provider/model`, empty while `usual` does. `words` are those of the account. `local` are the models for this
computer, with `status` (`absent`, `fetching`, `ready`), `done` of `size` bytes, `licence` and `fault`; empty where
none runs. `offered` are services that need only a key.

#### `PUT /api/settings/voice`

- Body: `{"model"}`; `null` for the usual one. 400 for a provider that does not exist.
- `PUT /api/settings/voice/words` keeps `{"words"}` for the account.
- `POST | DELETE /api/settings/voice/models` add or remove a model of your own: `{"provider", "model"}`.
- `POST /api/settings/voice/services` keeps the key of an offered service: `{"service", "key"}`.
- `POST /api/settings/voice/local/{name}` begins a download, `DELETE` deletes the model, with `?stop=true` it only
  ends the download. `GET /api/settings/voice/local` tells how far it is.

#### `POST /api/voice/hear`

Writes a recording down. The body is one line of JSON, `{"names", "folder", "language"}`, all optional, and behind it
a WAV file: 16 kHz, one channel, 16 bit. The recording is not kept.

- Response: `{"text", "model", "name"}`.
- A failure has `detail: {"code", "message"}`: 409 `no_model`, `no_key`, `bad_key`, `failed`; 413 `too_long`; 422
  `silent`; 429 `too_many`; 502 `unreachable`.

`GET /api/voice/voices` lists the voices of packages, and `POST /api/voice/say` answers with a sound file for
`{"text", "voice", "language"}`.

#### `GET /api/settings/models`

Same as `GET /api/catalog/models`.

#### `GET /api/settings/prices`

- Query: `model`, a selector (`provider/preset@variation`) or a model id.
- Response: `{model, provider, subscription, price, own, long, long_above, source, read_on}`.
  `price` is `{input, cached, cache_write, output}` in US dollars per million
  tokens, or `null` when the price is not known. `own` says that the user gave it. `long` holds the rates of a
  request with more input than `long_above` tokens. `subscription` says that a
  flat plan pays. `source` is the price page and `read_on` the day it was read.

### Tool and plugin defaults

#### `GET /api/settings/spawn`, `PUT /api/settings/spawn`

The [spawn limits](configuration.md#spawn-limits) of the whole KT:
`{"first": 16, "ratio": 0.5}`. The body holds the values to change; `null` brings
a default back. A change counts at once for running creatures. `PUT` needs the
admin token when one is set.

#### `GET /api/settings/attention`, `PUT /api/settings/attention`

[When channel messages are read](configuration.md#when-a-channel-message-is-read) in the
whole KT: `{"mode", "quiet_seconds", "messages", "pause_seconds", "active_turns"}`. The
body holds the values to change; `null` brings a default back. `PUT` needs the admin
token when one is set.

#### `GET /api/settings/node`, `PUT /api/settings/node`

[Where creatures run](configuration.md#node-process-nodejson): `{"process":
"same" | "separate", "idle_minutes", "can_separate", "from_environment"}`. `from_environment` is the
value of `KT_NODE_PROCESS`, which goes before the setting, or `null`. The body of `PUT`
holds the values to change, `process` or `idle_minutes`; `null` brings a default back. The
next server start reads them. `PUT`
needs the admin token when one is set.

#### `GET /api/settings/logs`, `PUT /api/settings/logs`

After how many days KT deletes [its log files](configuration.md#log-files-logsjson):
`{"keep_days": 30}`, `0` for never. In the body of `PUT`, `null` brings the default back;
`400` for anything but a whole number from 0 on. `PUT` needs the admin token when one is set.

#### `GET /api/settings/module-defaults`

Returns `{"modules": [...]}`. Each entry includes `type`, `name`, `description`,
`schema`, `options`, and `enabled`; options combine built-in values with saved
defaults. This request does not change any session.

#### `PUT /api/settings/module-defaults/{module_type}/{name}`

Update defaults for one component. `module_type` is `tool`, `native_tool`, or
`plugin`. Body example for `plugin/budget`:

```json
{"values": {"walltime_budget": {"hard": 300}}, "enabled": false}
```

- `values` defaults to `{}` and updates only supplied option fields. Other
  fields and components are preserved; nested objects are replaced as a field.
- `enabled` is optional and supported only for plugins.
- Defaults apply only when creating new Studio sessions. Explicit creature
  configuration takes precedence; existing sessions are unchanged.
- When the admin gate is enabled, send the `X-Admin-Token` header.

Returns `{"options": {...}, "enabled": true | false | null}`. Invalid options
are rejected before saving. Errors: `400` invalid options or unsupported
enablement, `401` missing/invalid admin token, `404` unknown component,
`409` concurrent save (retry), `422` invalid request body.

### UI prefs

#### `GET /api/settings/ui-prefs`

`{"values": {...}, "is_new", "of_the_device"}`, as the device that asks has them: a paired
device, a browser by its cookie `kt_browser`, or this computer. What belongs to a device
(theme, sizes, layout, panels …) is kept for each one; `of_the_device` names it, and a name
with a dot at its end is a beginning. `is_new` says that nothing is kept for this device yet.
`screen` is `desktop` (default), `tablet` or `phone`: a phone or tablet that has an address of
this computer, through a cable or a tunnel, does not begin with the look of the computer.
With `known=true` a browser that showed KT before each device had its own look begins with
the common one. `kt.everywhere` holds the values a Gems or an outside agent set for every
device of the user: the key, and when it was set in milliseconds.

#### `POST /api/settings/ui-prefs`

- Body: `UIPrefsUpdateRequest` (`values`, `told`, `screen`). `told: true` says that the browser has
  these values and nobody chose them now: they only fill what is missing for this browser.
- Response: `{"values": <merged>}`. What belongs to a device is kept for the device that
  asks. `null` drops a choice.

### MCP

#### `GET /api/settings/mcp`

`{"servers": [...]}`: each entry as stored, with `${VAR}` markers left unexpanded. This and the
routes below take `node`, the name of a connected machine, for the servers of that machine.

#### `POST /api/settings/mcp/read`

Read what the README of a server gives for other programs. Body `{"text"}`; response
`{"servers": [...], "blanks": [{"server", "field", "key", "value"}]}`, where `blanks` are the places it
leaves to the user. Nothing is saved. A text without a server answers 400.

#### `POST /api/settings/mcp`

- Body: `MCPServerRequest`.
- Response: `{"status": "saved", "name"}`.

#### `PATCH /api/settings/mcp/{name}`

Body `MCPServerPatch` (any subset of the `MCPServerRequest` fields except `name`). `based_on` is the row of the list the change was made from: when the server is another one by now, the answer is 409 and nothing is saved. Response: `{"status": "saved", "name", "server"}`.

#### `POST /api/settings/mcp/{name}/test`

Connect, list tools, disconnect. The optional body has fields as in `PATCH`, which are tried without being saved. Without a `connect_timeout` a program has three minutes and an address 20 seconds. Response `MCPTestResult`: `{"ok", "error", "tool_count", "tools", "elapsed_ms"}`; a failure is `ok: false`. The first line of `error` says what it means (`sandbox (MCP) does not let KT in without a valid sign-in.`) when KT knows it, then comes the cause (for example `MCP server sandbox: HTTP 401 Unauthorized from http://host/mcp; check the headers/token`).

#### `DELETE /api/settings/mcp/{name}`

Response: `{"status": "removed", "name"}`.

### Drive runtime

Node-targeted [Drive](../concepts/multi-agent/drive.md) settings over the
Studio settings façade (never a raw file edit). Every endpoint takes an
optional `?node=<id>` query param (absent / `_host` = the host's own
config home; a connected worker id routes to that worker's settings
adapter). Reads are open; **save and apply are admin-gated** and are
deliberately separate operations. See the
[`drive-settings.yaml` schema](configuration.md#drive-settings-drive-settingsyaml).

| Method + path | Purpose |
|---|---|
| `GET /api/settings/drives` | Settings-file view: available/enabled registrations + load status. |
| `GET /api/settings/drives/config` | The raw validated settings + content-hash `revision`. |
| `GET /api/settings/drives/runtime-status` | The *running* Drive runtime snapshot on the node. |
| `POST /api/settings/drives/validate` | Validate a candidate settings mapping (`{settings}`). |
| `PUT /api/settings/drives` | Persist validated settings. Admin. Body `{settings, expected_revision}`; a stale `expected_revision` is `409`. |
| `POST /api/settings/drives/apply` | Apply persisted settings to the live runtime. Admin. |

- **Save ≠ apply.** `PUT` only writes the file (optimistic-concurrency
  checked). `POST .../apply` returns
  `{"result": "applied_live" | "restart_required" | "rejected", "desired_revision", "running_revision", "warnings"}`
  so a UI never claims a saved file is running.
- The registration catalog DTO (in the status payload) carries
  `option_schema` / `option_defaults` / `prompt_preview` for the Settings
  editor.
- Availability is node-specific because package installation is
  node-specific; a settings mutation is an operator/admin control-plane
  action, not an ordinary Drive permission.

---

## Everything else

[HTTP routes](http-routes.md) lists every route with its fields: catalog, packages and
Studio, looking into saved sessions, accounts, use from other devices, machines,
updates, health. The guides explain what they are for:
[Studio](../guides/studio.md), [Packages](../guides/packages.md),
[Authentication](../guides/authentication.md), [Several computers](../guides/laboratory.md),
[UI extensions](../guides/ui-extensions.md).

- A request that belongs to another machine names it with `on_node` or `node`.
- Some families answer at a second address in the same way. New clients use the
  first one:

| Second address | Same as |
|---|---|
| `/api/configs/creatures`, `/api/configs/terrariums` | `/api/catalog/creatures-scan`, `/api/catalog/terrariums-scan` |
| `/api/configs/…` | `/api/catalog/…` for `models`, `commands` and `server-info` |
| `/api/registry/…` | `/api/catalog/packages/…` |
| `/api/studio/catalog/…` | `/api/catalog/builtins/…` |
| `/api/studio/…` | `/api/catalog/…` for `creatures`, `deleted`, `modules`, `skills`, `teams`, `templates`, `validate` and `workspace` |
| `/api/studio/module_schema`, `/api/studio/workspace/manifest/sync` | `/api/catalog/schema`, `/api/catalog/manifest/sync` |
| `/api/persistence/saved/…` | `/api/sessions/…` for the list, `stats`, `disk-usage` and deleting |
| `/api/persistence/{family}/{session_name}/…` | `/api/sessions/{session_name}/…`, with `artifacts`, `fork`, `history`, `resume` or `viewer` as family |
| `WS /ws/sessions/{session_name}/memory/build` | `WS /ws/sessions/{session_name}/search/build` |

---

## WebSocket endpoints

Frames are JSON objects with a `type`. There is no heartbeat and the server does not
reconnect: when a connection closes, connect again. Close code `1012` says that the
creature's machine went away or, with the reason `team changed`, that its session got
or lost creatures on another machine. A client that can send no headers asks for a
ticket first: `POST /api/auth/socket-ticket` with `{"path": "/ws/..."}`, then opens the
socket with `?kt_ticket=<ticket>`. See [Authentication](../guides/authentication.md).

### `WS /ws/sessions/{session_id}/creatures/{creature_id}/chat`

Talk to a creature and see what its whole graph does. Every frame of the server
carries `source`, the name of the creature it is about, and `ts`. One connection is
enough for all creatures of a session: `target` in a frame of the client names
another one.

From the client:

- `{"type": "input", "content": str | [part], "target"?, "event_id"?, "branch_view"?, "language"?}`:
  a message or a slash command. `event_id` is your own id for it, a new one for
  every message. When the connection ends before you saw it as `user_input`, send
  it again with the same id: a creature takes each id once. A slash command
  answers in `language`, as [`SlashCommand`](#slashcommand) does.
- `{"type": "input_edit", "event_id", "content"}` and
  `{"type": "input_cancel", "event_id"}`: change or withdraw a message that
  waits. The answer (`input_edit_ack`, `input_cancel_ack`) has the `status`
  `edited`, `cancelled` or `already_sent`.
- `{"type": "input_send", "event_id"}`: send a message that has `unsent: true` among
  what waits. KT stopped before a turn took it. `input_cancel` takes it back.
- `{"type": "ui_reply", "event_id", "action_id", "values"?}`: answer a question or
  an approval. The answer is `ui_reply_ack` with the `status` `accepted`,
  `superseded` (answered elsewhere) or `unknown` (nobody waits for it any more).
- `client_hello` (`{renderers: {...}}`), `widget_msg`, `widget_state` and
  `inline_ui_state`: which [widgets](../guides/chat-widgets.md) the client draws,
  and what happens in them. With a `confirm` of your own a `widget_msg` is taken once, however
  often it comes, and each of them is answered by a `widget_ack` with the same `confirm` and a
  `status`.
- `{"type": "ping"}`: answered with `{"type": "pong"}`. A phone that lost its network
  for a while keeps a connection that carries nothing any more; this finds out.

The connection opens once you are attached: read the history then, and nothing is
missing between the two. When a machine does not answer for three seconds, the connection
opens without that, and the frame `{"type": "attached"}` comes later: read the history again.

With `?groups=1` the frames that are ready together come as one message,
`{"type": "frames", "frames": [...]}`, in their order; a single one comes as itself.
Without it every frame is a message of its own. Ask for it where several creatures write
at once: each message costs a client time.

From the server:

- First the messages the channels already had (`history: true`), then an `activity`
  with `activity_type: "session_info"` for each creature: model, context size,
  tokens, `capabilities`, what waits, and `given`: what the model gets of files: `pictures`
  (whether it sees them), `sound`, `video` (whether it gets the recording itself), `frames`
  (whether it gets pictures from a video), `converts` (whether every kind of recording can be
  opened; else `formats`, `played_bytes`: the sounds beside WAV and MP3 that it gets as they are, up to
  that size, and `converter_mb`: what to download for the rest, 0 where there is nothing), `whole_text`, `lines`, `line_chars` (up to so many bytes,
  lines and characters in a line it gets all of a text) and
  `read_bytes` (above it only the place of a file is told).
- `user_input`: a message, also of another client. `input_queued`: it waits
  for the running turn. `input_waits`: it waits for a machine that is away.
- `processing_start`, `text` (a piece of the answer: the first words at once, then what
  the model wrote in about 50 ms), `processing_end`, `idle`. `user_input` and
  `processing_start` have `parent_branch_path`: `[turn, branch]` of every earlier turn that
  this one goes on from.
- `work`: the creature began or stopped to work. `processing` says which: true while a turn
  runs, opens, or follows at once; false when it only waits for background jobs or is
  paused. `work_at` is a number that grows with every change, also over a restart: of two
  answers the one with the greater number holds. Both fields are on `session_info`,
  `processing_start`, `processing_end`, `idle` and `input_queued` too, and the history of
  the creature has them as `is_processing` and `work_at`.
- `activity`: tool calls, results, tokens and more; see [Event types](#event-types).
- `tool_args_progress`: a tool call the model still writes: `index`, `name`, `chars`.
  For `canvas` it has a `draft`: `kind`, `title`, `pearl` (the one it changes) and
  `text`, the part numbered `part` to add to the parts before; part 0 begins the
  text again. With `whole: true`, `text` is all of it, for a client that came later.
  These frames are not kept.
- `channel_message`: `channel`, `sender`, `content`, `message_id`, `reply_to`, `quote`, `model`, `timestamp`.
- `widget`, `widget_state`, `widget_close`, `widget_ack`, `ui_supersede`,
  `pearl_version`: interfaces and [pearls](#pearls-what-a-creature-made-with-versions).
- `error`: `content` says what is wrong.

A turn goes on when the client leaves.

### `WS /ws/sessions/{session_id}/creatures/{creature_id}/pty`

A terminal in the creature's working directory, on the creature's machine. Not for
limited accounts.

- From the client: `{"type": "input", "data": "ls\n"}` and
  `{"type": "resize", "rows", "cols"}`.
- From the server: `{"type": "output", "data"}` and `{"type": "error", "data"}`.

### `WS /ws/programs/{program}/sign-in`

In KT's app on a phone, for `claude-code` and `agy`: the terminal in which the program itself
asks for its login. The frames are those of the terminal of a creature, and at the end
`{"type": "ended", "code"}` with the exit code of the program: 0 after a sign-in. The program
goes on when the client leaves, for 30 minutes; the next client sees the question again. KT
stores nothing that is typed.

### `WS /ws/sessions/{session_id}/observer`

Only the channel messages of a session: `{"type": "channel_message", "channel",
"sender", "sender_id", "content", "message_id", "timestamp"}`. Names need not be
unique; `sender_id` is.

### `WS /ws/sessions/{session_name}/events`

The events of a running session as they are saved. Query: `agent`. The first frame is
`{"type": "subscribed"}`, then `{"type": "event", "key", "event"}`. A session that does
not run on this server gets an `error` with `reason: "not_live"`.

### `WS /ws/runtime/graph`

All running graphs: `subscribed`, a `snapshot` as from `GET /api/runtime/graph`, then
each change (`graph_id`, `creature_id`, `channel`, `payload`, `version`) and each
`channel_message` with a `content_preview`.

### `WS /ws/files/{agent_id}`

File-change watch on an agent's working directory.

Outbound:

- `{"type": "ready", "root"}`: watcher started.
- `{"type": "change", "changes": [{"path", "abs_path", "action": "added"|"modified"|"deleted"}]}`:
  batched every 1 second. Hidden/ignored directories (`.git`,
  `node_modules`, `__pycache__`, `.venv`, `.mypy_cache`, …) are
  filtered.
- `{"type": "error", "text"}`.

### `WS /ws/changes`

Says that one of the lists a page shows changed, so the page asks its normal
route again instead of polling it. No content is sent, only a stamp of each list. After a
gap a list with the same stamp as before does not have to be read again.

- Inbound: `{watch: [kind, ...]}`, replacing the watched set. Kinds:
  `runtime_graph`, `active_sessions`, `open_sessions`, `projects`, `metrics`,
  `session:<id>`, `drives:<id>`, `drive:<session>/<drive>`, `guests:<id>`, `pearl:<session>/<creature>/<pearl>` (by the names it is
  saved under, each URL-encoded), `modules:<session>/<creature>` (its tools and plugins, their settings
  and what they can do now), `triggers:<session>/<creature>`, `memory:<session>/<creature>`,
  `prefs` (values set for every browser of the user),
  `settings` (those of the whole KT, with keys and logins of services), `accounts` (what the caller sees of
  accounts, invitations and logins), `audit`, `returns` (sessions of other machines that did
  not come back), `packages` (the installed ones), `saved_sessions` (what the lists tell of
  saved sessions, other than when one was used last), `pearls` (those of all saved
  sessions), `node`, `nodes`, `remote_access`,
  `joining` (with the machines kept out), `gems`, `symbionts`, `gem:<id>` and `symbiont:<id>` (what the page of that one
  shows), `held` (messages and answers that wait here for a machine that is away). Unknown kinds are left out of the answer.
- Outbound: `{type: "watching", kinds, stamps, run}` (`run` is another one after each
  start of the server) once the kinds are watched, and again when a list that was slow to read joins them,
  `{type: "changed", kinds, stamps}` (`stamps`: `{kind: text}`), `{type: "alive"}` after 20 seconds without another
  frame. Every 4 to 16 seconds the server reads the lists of which something they are made of has changed, and
  about once a minute all of them; `projects` and `saved_sessions` also when a
  session begins, ends or gets another member. What the user can set (`modules`, `triggers`, `memory`,
  `accounts`, `audit`, `settings`, `packages`, `prefs`, `joining`, `projects`, `session:<id>`) is read when a request
  that changes something is done; the first five are otherwise read about once a minute. `open_sessions` and `session:<id>` are also read,
  at most every half second, when a turn on any machine begins, asks the user, goes on or ends.
- The lists are read as the connected user, with the same access as the routes.

### `WS /ws/page`

An open page tells the managers of the account (Gems, outside agents) where the user is,
and shows what they point at with `kt_point`. What the user types is not in it.

- Inbound: `{type: "here", place, layout, language, visible}` when one of them changes;
  `{type: "answer", ask, controls}` or `{type: "answer", ask, shown}`;
  `{type: "guide", guide, at, ended}` as the user goes on (`ended` is empty, `done` or
  `closed`); `{type: "take", guide}` for the guide of a link `/?open=PLACE&point=ID`.
- Outbound: `{type: "look", ask}` asks for the named controls in view;
  `{type: "point", ask?, guide, steps, lesson}` with steps `{control, text, done, unless?}`. After
  `take` it has no `ask`, and no steps when the guide is gone. A guide made while no page
  took it is sent to the first one that says `here` with `visible` within 30 seconds. `lesson`
  names a lesson of KT, whose words the page has itself; otherwise it is empty.

### `WS /ws/logs`

Log lines of the server and, with creatures [in a process of their
own](configuration.md#node-process-nodejson), of the caller's node process, in order of time.

Outbound:

- `{"type": "meta", "source", "path"}`: once for each file; `source` is `server` or
  `creatures`.
- `{"type": "line", "source", "ts", "level", "module", "text"}`: streamed.
- `{"type": "error", "text"}`.

The server first replays the last ~200 lines of each file, then streams new ones. The files
of the last three node processes are followed, so the end of one that crashed is there. A
file is made with its first line; until then only `meta` is sent. With accounts, the lines of
the server go to administrators only.

### `WS /ws/daemon/logs`

The log of the background server, as `kt serve logs --follow` shows it:
`{"line"}`. Query: `lines` (500, at most 5000), `follow` (true), `level` (`INFO`).
With accounts, for administrators only.

### `WS /ws/app/update`

The progress of an update started with `POST /api/app/update`.

### `WS /ws/extensions/owner`

Changes in the state of the module behind a package's interface.

---

## Schemas

Pydantic models used in request and response bodies.

### `SessionStart`

| Field | Type | Required | Default |
|---|---|---|---|
| `config_path` | str | yes | A path or `@package/...`. |
| `llm` | str \| None | no | The config's model. |
| `pwd` | str \| None | no | The working directory; without it `workdir` of the server. |
| `name` | str \| None | no | |
| `on_node` | str \| None | no | The machine; without it the server's own. |
| `name_suggested` | bool | no | `false`. The client made up `name`, nobody typed it. |
| `watched` | bool | no | `false`. A person sees the session and can be asked. |

### `CreatureAdd`

`config_path` or `config_yaml` says what the creature is.

| Field | Type | Required | Default |
|---|---|---|---|
| `name` | str | yes | |
| `config_path` | str \| None | no | |
| `config_yaml` | str \| None | no | The config itself. |
| `llm` | str | no | `""`. Another model than that of the config, `provider/name`. |
| `listen_channels` | list[str] | no | `[]` |
| `send_channels` | list[str] | no | `[]` |
| `watched` | bool | no | `false`. A person sees the session and can be asked. |

### `ChannelAdd`

| Field | Type | Required | Default |
|---|---|---|---|
| `name` | str | yes | |
| `channel_type` | str | no | accepted for legacy compatibility, ignored (channels are broadcast) |
| `description` | str | no | `""` |

### `ChannelSend`

| Field | Type | Required | Default |
|---|---|---|---|
| `content` | `str \| list[ContentPartPayload]` | yes | |
| `sender` | str | no | `"human"` |
| `reply_to` | `str \| None` | no | `null` |
| `message_id` | str | no | `""` |

### `WireChannel`

| Field | Type | Required |
|---|---|---|
| `channel` | str | yes |
| `direction` | `"listen" \| "send"` | yes |

### `AgentChat`

| Field | Type | Required |
|---|---|---|
| `message` | str \| None | no |
| `content` | list[ContentPartPayload] \| None | no |

At least one of `message` or `content` must be provided.

### `MessageEdit`

| Field | Type | Required | Default |
|---|---|---|---|
| `content` | `str \| list[ContentPartPayload]` | yes | |
| `turn_index` | int \| None | no | |
| `user_position` | int \| None | no | |
| `target` | object \| None | no | The saved message, when the index is not enough. |
| `branch_view` | dict \| None | no | The branch chosen in each turn. |
| `request_id` | str \| None | no | The same id is carried out once. |
| `on_busy` | `"reject" \| "clear"` | no | `"reject"` |

### `SlashCommand`

| Field | Type | Required | Default |
|---|---|---|---|
| `command` | str | yes | |
| `args` | str | no | `""` |
| `language` | str | no | `"en"` |

Built-in commands answer in `language`: `en`, `zh-TW`, `zh-CN`, `ja`, `de` or `ko`.
Another value means English.

### `ModelSwitch`

| Field | Type | Required |
|---|---|---|
| `model` | str | yes |

### `FileWrite`

| Field | Type | Required |
|---|---|---|
| `path` | str | yes |
| `content` | str | yes |

### `FileRename`

| Field | Type | Required |
|---|---|---|
| `old_path` | str | yes |
| `new_path` | str | yes |

### `FileDelete`

| Field | Type | Required |
|---|---|---|
| `path` | str | yes |

### `FileMkdir`

| Field | Type | Required |
|---|---|---|
| `path` | str | yes |

### Content parts

`ContentPartPayload` is a discriminated union of `TextPartPayload`,
`ImagePartPayload`, and `FilePartPayload`.

**`TextPartPayload`**

| Field | Type | Required |
|---|---|---|
| `type` | `"text"` | yes |
| `text` | str | yes |

**`ImageUrlPayload`**

| Field | Type | Required | Default |
|---|---|---|---|
| `url` | str | yes | |
| `detail` | `"auto" \| "low" \| "high"` | no | `"low"` |

**`ContentMetaPayload`**

| Field | Type | Required |
|---|---|---|
| `source_type` | str \| None | no |
| `source_name` | str \| None | no |

**`ImagePartPayload`**

| Field | Type | Required |
|---|---|---|
| `type` | `"image_url"` | yes |
| `image_url` | ImageUrlPayload | yes |
| `meta` | ContentMetaPayload \| None | no |

**`FilePayload`**

| Field | Type | Required | Default |
|---|---|---|---|
| `path` | str \| None | no | |
| `name` | str \| None | no | |
| `content` | str \| None | no | |
| `mime` | str \| None | no | |
| `data_base64` | str \| None | no | |
| `encoding` | `"utf-8" \| "base64" \| None` | no | |
| `is_inline` | bool | no | `False` |

**`FilePartPayload`**

| Field | Type | Required |
|---|---|---|
| `type` | `"file"` | yes |
| `file` | FilePayload | yes |

A file with the `mime` `application/vnd.kt.pointing+json` is a place the user
points at on the canvas. Its `content` is the JSON object
`{"pearl_id", "title", "kind", "version", "place": {"element", "text", "lines": [from, to], "box": [left, top, right, bottom], "of"}}`;
every field of `place` is optional, and `box` holds shares of the width and height
from 0 to 1 of what `of` names (`page`, `canvas`, `img` or `video`).

The same kind of part, first in the message, says which earlier message of the chat it answers:
`{"target": "message", "by": "creature"|"user", "turn", "text", "chosen", "name", "files", "tools", "after"}`.
`text` is how that message begins (160 characters are enough), or with `chosen: true` the part of it that is meant.
All but `target` and `by` are optional: `name` is another person who wrote it, `files` and `tools` name what is in one
without words, `after` is how the user's message before it begins. The model reads one line made of it.

### `ScratchpadPatch`

| Field | Type | Required |
|---|---|---|
| `updates` | dict[str, str \| None] | yes |

`null` values delete the key.

### `ApiKeyRequest`

| Field | Type | Required |
|---|---|---|
| `provider` | str | yes |
| `key` | str | yes |

### `ProfileRequest`

| Field | Type | Required | Default |
|---|---|---|---|
| `name` | str | yes | |
| `model` | str | yes | |
| `provider` | str | no | `""` |
| `create_only` | bool | no | `false`: an existing preset of the name is overwritten |
| `catalog_model_id` | str \| None | no | the original model ID of a `create_only` save from discovery |
| `max_context` | int | no | `128000` |
| `max_output` | int | no | `16384` |
| `context_window` | int \| None | no | |
| `temperature` | float \| None | no | |
| `reasoning_effort` | str | no | `""` |
| `service_tier` | str | no | `""` |
| `extra_body` | dict \| None | no | |
| `provider_native_tools` | list[str] \| None | no | |
| `api_dialect` | str \| None | no | left out: keeps what is saved; `null` or `""`: none of its own |
| `variation_groups` | dict | no | `{}` |
| `context_aliases` | dict[str, int] | no | `{}` |
| `background` | bool \| None | no | `null`: keeps what is saved |
| `takes` | list[str] \| None | no | what the model gets beside text; `null`: KT finds out; left out: keeps what is saved |
| `price` | dict \| None | no | US dollars for a million tokens (`input`, `output`, `cached`, `cache_write`); `null`: the price KT knows; left out: keeps what is saved |

### `BackendRequest`

| Field | Type | Required | Default |
|---|---|---|---|
| `name` | str | yes | |
| `backend_type` | str | no | `"openai"` |
| `base_url` | str | no | `""` |
| `api_key_env` | str or null | no | `null`: keeps what is saved, unless `backend_type` changes |
| `provider_name` | str | no | `""` |
| `provider_native_tools` | list[str] | no | `[]` |
| `api_dialect` | str \| None | no | left out: keeps what is saved; `null` or `""`: none of its own |
| `parallel` | bool \| None | no | `null`: keeps what is saved |

### `DefaultModelRequest`

| Field | Type | Required |
|---|---|---|
| `name` | str | yes |

### `UIPrefsUpdateRequest`

| Field | Type | Required | Default |
|---|---|---|---|
| `values` | dict[str, Any] | no | `{}` |

### `InstallRequest`

| Field | Type | Required |
|---|---|---|
| `url` | str | yes |
| `name` | str \| None | no |

### `UninstallRequest`

| Field | Type | Required | Default |
|---|---|---|---|
| `name` | str | yes | |
| `on_node` | str | no | `"_host"`, the host |

### `MCPServerRequest`

| Field | Type | Required | Default |
|---|---|---|---|
| `name` | str | yes | |
| `transport` | `"stdio"` \| `"streamable_http"` \| `"sse"` \| `"http"` (old name of `sse`); anything else is `422` | no | `"stdio"` |
| `command` | str | no | `""` |
| `args` | list[str] | no | `[]` |
| `env` | dict[str, str] | no | `{}` |
| `url` | str | no | `""` |
| `headers` | dict[str, str] | no | `{}` |
| `connect_timeout` | float \| None | no | `None` |

---

## Event types

Events are persisted to `SessionStore` and streamed over WebSockets.
Every event carries `type`, `source` (originating agent/creature name),
and `ts` (Unix seconds).

- `text`: streaming text chunk.
  - `content: str`.
- `activity: assistant_message_edited`: emitted when a `post_llm_call`
  plugin rewrites the final assistant message.
- `activity`: diverse type discriminated by `activity_type`, e.g.
  `session_info`, `tool_start`, `tool_done`, `tool_error`, `token_usage`,
  `subagent_start`, `subagent_done`, `trigger_fired`, `background_result`,
  `compact_start`, `compact_complete`, `processing_error`.
  - Additional fields depend on `activity_type`: `args`, `job_id`,
    `tools_used`, `result`, `output`, `turns`, `duration`, `task`,
    `trigger_id`, `event_type`, `channel`, `sender`, `content`,
    `prompt_tokens`, `completion_tokens`, `total_tokens`,
    `cached_tokens`, `reasoning_tokens` (only when the provider reports
    it), `round`, `summary`, `messages_compacted`, `notes_chars` (how many characters
    at the end of `summary` are the notes of the memory),
    `because` (`idle` for a compaction while the creature was idle),
    `session_id`, `model`, `agent_name`, `max_context`,
    `compact_threshold`, `error_type`, `error`, `messages_cleared`,
    `background`, `subagent`, `tool`, `interrupted`, `final_state`
    (`error`, `interrupted`, `cancelled` or `not_started`), `waiting_for`,
    `waiting_for_tool`, `waiting_for_about`, `returns_at`, `refusal`.
  - `refusal` is there when the model's service said no: `kind` (`key`, `sign_in`,
    `credit`, `limit`, `model`, `region`, `context`, `content`, `picture`, `size`,
    `address`, `busy`, `away` or `refused`), `service`, `provider`, `model`, `said`
    (its own words), `page` (where the account is paid) and `own` (the user entered
    its address). Empty fields are left out.
- `processing_start`, `processing_end`.
- `user_input`: `content: str | list[dict]`.
- `channel_message`: `channel`, `sender`, `content`, `message_id`,
  `reply_to`, `quote`, `model`, `timestamp`.

## Session storage

Sessions live in `~/.kohakuterrarium/sessions/` with extension
`.kohakutr` (legacy `.kt` still accepted). Binary artifacts may live in a
sibling `<session>.artifacts/` directory. See
[concepts/impl-notes/session-persistence](../concepts/impl-notes/session-persistence.md)
for the table layout and resume path.

## Notes for integrators

- HTTP chat waits for the whole answer. To stream, use the chat WebSocket.
- That socket sends the messages the channels already had first; they carry
  `"history": true`.
- `/ws/files/{agent_id}` needs a creature with a working directory.
- Send a `resize` frame whenever the size of your terminal changes.

## See also

- Concepts:
  [session persistence](../concepts/impl-notes/session-persistence.md),
  [boundaries](../concepts/boundaries.md).
- Guides:
  [programmatic usage](../guides/programmatic-usage.md),
  [the page](../guides/interface.md),
  [sessions](../guides/sessions.md).
- Reference: [cli](cli.md), [python](python.md),
  [configuration](configuration.md).
