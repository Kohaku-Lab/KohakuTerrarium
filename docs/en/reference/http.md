---
title: HTTP API
summary: The kt serve REST endpoints and WebSocket channels, with request / response shapes.
tags:
  - reference
  - http
  - api
---

# HTTP and WebSocket API

Every REST endpoint and WebSocket channel exposed by the in-package
FastAPI server (`kt web`, `kt serve`, `python -m kohakuterrarium.api.main`).
The API drives the Vue SPA and is suitable for any client that wants
to control agents and terrariums from outside the process.

For the shape of the serving layer and session storage, read
[concepts/impl-notes/session-persistence](../concepts/impl-notes/session-persistence.md).
For task-oriented use, see
[guides/programmatic-usage](../guides/programmatic-usage.md) and
[guides/frontend-layout](../guides/frontend-layout.md).

## Server configuration

- Default host: `127.0.0.1` under `kt web` and `kt serve`; `0.0.0.0` (every
  network interface) under `python -m kohakuterrarium.api.main`, which warns
  when no login is set.
- Default port: `8001` (auto-increments if busy under `kt web`).
- Override via `python -m kohakuterrarium.api.main --host 127.0.0.1 --port 8080 [--reload]`.
- `KT_SESSION_DIR` overrides the default session directory.
- CORS is wide open: `allow_origins=["*"]`, all methods, all headers.
- No login by default: anyone who can reach the server can run commands on its
  computer. See [Authentication](../guides/authentication.md).
- Version string: `0.1.0`. No `/v1/` URL prefix.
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
- Payloads are JSON unless otherwise noted.
- Error bodies are `{"detail": "<message>"}`. The Studio layer raises
  typed `kohakuterrarium.errors` exceptions; a single adapter in
  `api/app.py` maps them (`NotFoundError` → 404, `ConflictError` → 409,
  `InvalidRequestError`/`ValueError` → 400, other `KTError` → 500).
- Starting, resuming, ending and importing a session can take long. Those routes
  take `wait=false`: the answer is then `202` with an `operation` id, and the
  same request with `operation=<id>` returns the progress or, at the end, the
  result. Without it the request waits.
- When an admin token is set, routes that change settings, packages, machines
  or the installation need the `X-Admin-Token` header; see
  [Authentication](../guides/authentication.md).

---

## Setup

Connecting a model from a screen. Without accounts whoever opens the server may
do it; with accounts it takes the admin role or the admin token. `lang` is `en`,
`zh-TW` or `zh-CN`.

| Route | What it does |
|---|---|
| `GET /api/setup` | What the setup screen shows; `fresh` until a first session has answered or setup was put off, `logins` lists the logins of other applications that KT reads, `practice` is the practice folder. A caller who may not set up gets `{audience: "guest", reason, needed, texts}` with `reason` `not_ready`, `admin_first`, `admin_token` or `sign_in`, and nothing about the host. Answers without a login. |
| `POST /api/setup/detect` | Look for logins, keys and model servers on the host, then the same view. |
| `POST /api/setup/connect` | Check one choice and save it once it answered. Body: `{kind, provider?, key?, base_url?, model?, same_computer?}`. Naming a login of another application allows KT to read it. Streams JSON lines: `attempt`, `ping`, `notice`, `check`, `sign_in`, `note`, and at the end `models`, `problem` or `done`. Closing the connection cancels. |
| `POST /api/setup/code` | Hand over the code a sign-in page showed: `{attempt, code}`. |
| `POST /api/setup/approvals` | Whether creatures ask before they change something: `{choice}` is `ask` or `free`. `free` also holds for running creatures. |
| `POST /api/setup/start` | Prepare the first creature: `{choice}` is `ready` or `own`; without it, the creature that setup connected. Returns `{creature, folder, message}`. |
| `GET /api/setup/tutorial` | The practice session and the current lesson: `{available, session_id, creature_id, demo, lesson, after, texts}`. |
| `POST /api/setup/tutorial` | One step of the tutorial: `{action, demo?, lesson?}`. `start` opens a practice session, `act` carries out the step of the lesson, `done` marks `lesson`, `next` goes on, `leave` ends it, `remove` deletes the practice folder. Returns the same view; after `act`, `todo` is `{session_id, send, open, card}`: the message to send to the creature, or what to show, with `card` as `{title, lines}`. |
| `POST /api/setup/answered` | The first question was answered. |
| `POST /api/setup/dismiss`, `POST /api/setup/reopen` | Stop or start offering setup. |
| `POST /api/setup/withdraw` | Stop using the login of another application: `{source}`. |

## What is open

The list of **Settings → Check**; with accounts it takes the admin role or the admin
token. Nothing is refused because of a finding.

| Route | |
|---|---|
| `GET /api/audit` | `{findings, silent}`. A finding is `{id, level, values, items, fix, title, meaning, node}`: `level` is `others` (other people can use it) or `owner`; `items` name where it holds; `node` is the connected machine, empty for the host. `silent` names machines that gave no answer. |
| `POST /api/audit/ask` | New sessions of `{node?}` ask before creatures change something. |
| `POST /api/audit/forget` | A session asks about a tool again that it always allows: `{node?, creature, tool}`. |
| `PUT /api/auth/admin/registration` | Who may make an account, kept in `config.toml`; takes the admin role: `{mode}` is `open`, `invite_only` or `admin_only`. |

## Running sessions

A session is one graph: one creature or a whole terrarium, started from a config
or a recipe. `{creature_id}` accepts a creature's id or its name.

### Start, list and end

| Method + path | Purpose |
|---|---|
| `POST /api/sessions/active/creature` | Start one creature. Body: [`SessionStart`](#sessionstart). Returns the session, with `status: "running"`. |
| `POST /api/sessions/active/terrarium` | Start a recipe, with the same body. |
| `GET /api/sessions/active` | All running sessions. Sessions of a machine that did not answer are listed as last known, and the header `X-KT-Unanswered-Nodes` names the machine. |
| `GET /api/sessions/active/{session_id}` | One session, by its id or the id of a creature in it. |
| `DELETE /api/sessions/active/{session_id}` | Stop the session. It stays saved and can be resumed. |
| `POST /api/sessions/active/{session_id}/end` | End the conversation: stop it and take it off the list of open ones. |
| `POST /api/sessions/open/{conversation_id}/end` | The same for a conversation that may not be running; it is not resumed for that. |
| `GET /api/sessions/active/{session_id}/creatures` | The creatures of a session. |
| `POST /api/sessions/active/{session_id}/creatures` | Add a creature. Body: [`CreatureAdd`](#creatureadd). |
| `POST /api/sessions/active/{session_id}/creatures/{creature_id}/rename` | Rename a creature: `{name}`. |
| `POST /api/sessions/active/{session_id}/recipes` | Apply a recipe to the running session: `{config_path}`. |
| `GET /api/sessions/restore-state` | What the server brought back after a restart, and what it could not. |
| `POST /api/sessions/restore-state/retry`, `POST /api/sessions/restore-state/dismiss` | Try one of those sessions again, or stop listing it: `{path}`. |

A session is `{"session_id", "name", "creatures", "channels", "created_at",
"config_path", "pwd", "pwd_exists", "has_root", "home_node"}`. `home_node` is the
machine it runs on, `_host` for the server's own.

The routes under `/api/sessions/active/agents` (sessions of one creature) and
`/api/sessions/active/terrariums` (sessions of several) return the same sessions
in the shape of older clients:

| Method + path | |
|---|---|
| `GET \| POST /api/sessions/active/agents` | List, or start: returns `{"agent_id", ...}`. |
| `GET \| DELETE /api/sessions/active/agents/{creature_id}` | Read or stop. |
| `POST /api/sessions/active/agents/{creature_id}/rename` | Rename. |
| `GET \| POST /api/sessions/active/terrariums` | List, or start: returns `{"terrarium_id", "status"}`. |
| `GET \| DELETE /api/sessions/active/terrariums/{session_id}` | Read or stop. |
| `POST /api/sessions/active/terrariums/{session_id}/rename` | Rename. |

### Channels and wires

`{topology}` stands for `/api/sessions/topology/{session_id}`, and `{wiring}`
stands for `/api/sessions/wiring/{session_id}/creatures/{creature_id}`.

| Method + path | Purpose |
|---|---|
| `GET {topology}/channels` | The channels of the session. |
| `POST {topology}/channels` | Add one. Body: [`ChannelAdd`](#channeladd). |
| `GET \| PATCH \| DELETE {topology}/channels/{channel}` | Read one; change its `description` or `closed`; remove it. Removing or cutting may split the session in two. |
| `POST {topology}/channels/{channel}/rename` | Rename it: `{name}`. |
| `POST {topology}/channels/{channel}/send` | Send a message. Body: [`ChannelSend`](#channelsend). Returns `{"message_id", "status": "sent"}`. `held_for` names machines that are away and get it when they are back, `not_delivered_to` those it did not reach. |
| `POST {topology}/creatures/{creature_id}/wire` | Let a creature listen to a channel or send on it. Body: [`WireChannel`](#wirechannel). |
| `DELETE {topology}/creatures/{creature_id}/wire` | Take that back, with the same body. |
| `POST {topology}/connect` | Connect two creatures: `{sender, receiver, channel?}`. Creatures of two sessions make one session of them. |
| `POST {topology}/disconnect` | Cut the connection, with the same body. |
| `POST /api/sessions/topology/{a_session_id}/merge/{b_session_id}` | Make one session of two. Query: `channel`, an existing channel to use. Returns `{"session_id", "merged"}`. |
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
| `POST {creature}/input` | Hand in a message without waiting for the answer: `{content, event_id, branch_view?}`. `waiting` in the answer is set when the creature's machine is away. |
| `GET {creature}/input`, `GET /api/sessions/{session_id}/input` | The messages that wait for a machine, of one creature or of the session. |
| `DELETE {creature}/input/{event_id}` | Withdraw one. `withdrawn` is false when it is on its way. |
| `POST {creature}/command` | Run a [slash command](builtins.md#user-commands). Body: [`SlashCommand`](#slashcommand). |
| `GET {creature}/command-inventory` | The commands and skills this creature has. |
| `POST {creature}/interrupt` | Stop the current turn; the creature stays. With `{"send_now": true}` the turn makes way for a message of the user, and the model is told which requests were cut off. Returns `{"status": "interrupted"}`. |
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
- The answer is that of `regenerate`, and the rules above hold there too. A creature whose `capabilities` say
  `history_edit: false`, such as an external harness, can do neither.

#### `POST {creature}/messages/{msg_idx}/rewind`

Cut the conversation off at a message without answering. Returns
`{"status": "rewound"}`.

### Read what happened

| Method + path | Purpose |
|---|---|
| `GET {creature}/history` | A page of the history. `{creature_id}` may be `ch:<channel>`. Query: `limit`, `before`, `after`, `stream`, `history_id`, `since_event_id`; `shared_paths=true` sends each branch path once. A request for the whole log at once is refused. |
| `GET {creature}/history/detail` | A value the page only previewed: `stream`, `ref`, `history_id`. |
| `GET {creature}/events/{event_id}` | One event in full, such as the whole output of a tool. |
| `GET {creature}/branches` | The branches of each turn: `{"turns": [{"turn_index", "branches", "latest_branch"}]}`. |
| `GET {creature}/subagents/conversation` | The conversation of a sub-agent, running or saved: `job_id`, or `name` and `run`. |
| `POST {creature}/subagents/{name}/send` | Write to a running sub-agent: `{content, job_id?}`. |
| `GET {creature}/jobs` | The running jobs. |
| `POST {creature}/tasks/{job_id}/stop` | Stop a job. |
| `POST {creature}/promote/{job_id}` | Let a running call go on in the background. |

### Settings of a running creature

| Method + path | Purpose |
|---|---|
| `POST {creature}/model` | Switch the model: `{model}`. |
| `GET \| PUT {creature}/working-dir` | The working directory: `{path}`. |
| `GET {creature}/plugins`, `POST {creature}/plugins/{plugin_name}/toggle` | The plugins, and turning one on or off: `{enabled}`. [Modules](#live-creature-modules) cover plugins and tools together. |
| `GET \| PUT {creature}/native-tool-options` | Options of the tools the provider runs: `{tool, values}`. |
| `GET {creature}/triggers` | The active triggers: `trigger_id`, `trigger_type`, `running`, `created_at`. |
| `GET {creature}/system-prompt` | The system prompt as the model gets it: `{"text"}`. |
| `GET {creature}/env` | `{"pwd", "env"}` of its machine, without values that look like credentials. Not for limited accounts. |
| `GET \| PATCH {creature}/scratchpad` | The [memory](#get--put-apisessionssession_idcreaturescreature_idmemory) as `{key: value}`; `null` deletes a key. |

---

## Catalog

What is installed and what can be started. A request for another machine names it
with `on_node`.

### Configs, models and commands

| Method + path | Purpose |
|---|---|
| `GET /api/catalog/creatures-scan` | Creatures that can be started: `[{"name", "path", "description"}]`. |
| `GET /api/catalog/terrariums-scan` | The same for terrariums. |
| `GET /api/catalog/models` | Every configured model, with its availability. |
| `GET /api/catalog/commands` | The slash commands: `[{"name", "aliases", "description", "layer"}]`. |
| `GET /api/catalog/server-info` | `{"cwd", "workdir", "platform"}`. `workdir` is where a new session starts unless another folder is chosen: the account's own folder with accounts on, otherwise `cwd`. |
| `GET /api/catalog/server-info/diagnostics` | Versions, paths and state of the server, to paste into a report. |

### Packages and marketplace

| Method + path | Purpose |
|---|---|
| `GET /api/catalog/packages` | Local and installed creatures, terrariums and modules. `source` is `local` or the package. |
| `POST /api/catalog/packages/install` | Install from a git address: `{url, name?}`. |
| `POST /api/catalog/packages/uninstall` | Remove: `{name}`. |
| `POST /api/catalog/packages/{name}/update`, `POST /api/catalog/packages/update-all` | Update one, or all that came from git. |
| `GET /api/catalog/packages/{name}/files` | The files of a package. |
| `GET \| PUT /api/catalog/packages/{name}/files/{path}` | Read or write one: `{content, sha256_expected?}`. With the hash, a file that changed since is not overwritten. |
| `GET /api/catalog/registry` | Repositories named in the bundled registry. |
| `GET /api/catalog/marketplace/packages`, `GET /api/catalog/marketplace/packages/{name}` | The packages of all [sources](../guides/packages.md), or one in detail. |
| `GET /api/catalog/marketplace/search` | Search: `q`, `tag`, `author`. |
| `POST /api/catalog/marketplace/install` | Install `{spec, name?, editable?}`, such as `@kt-biome`. |
| `POST /api/catalog/marketplace/refresh` | Read all sources again. |
| `GET \| POST \| DELETE /api/catalog/marketplace/sources` | List the sources, add one (`{url, alias?}`), or remove one (query `target`, its address or alias). |
| `GET /api/registry/extensions`, `GET /api/registry/extensions/{kind}/{name}` | The modules installed packages bring, or one of them. |

### What KT brings

| Method + path | Purpose |
|---|---|
| `GET /api/catalog/builtins/tools`, `GET /api/catalog/builtins/subagents`, `GET /api/catalog/builtins/triggers`, `GET /api/catalog/builtins/plugins` | Tools, sub-agents, triggers and plugins: built in, in the workspace and in packages. |
| `GET /api/catalog/builtins/inputs`, `GET /api/catalog/builtins/outputs` | Input and output modules. |
| `GET /api/catalog/builtins/tools/{name}/doc`, `GET /api/catalog/builtins/subagents/{name}/doc` | The documentation the model gets. |
| `GET /api/catalog/builtins/models`, `GET /api/catalog/builtins/embedding_presets` | Model profiles and embedding presets. |
| `GET /api/catalog/builtins/plugin_hooks` | The [hooks](plugin-hooks.md) a plugin can use. |
| `GET /api/catalog/skills`, `POST /api/catalog/skills/{name}/toggle` | The skills of the workspace, and turning one on or off. |

### Studio: creatures and modules of a workspace

[Studio](../guides/studio.md) works in one open workspace folder.

| Method + path | Purpose |
|---|---|
| `GET /api/catalog/workspace`, `GET /api/catalog/workspace/project` | The open workspace, and what belongs to it. |
| `POST /api/catalog/workspace/open`, `POST /api/catalog/workspace/close` | Open a folder (`{path}`), or close it. |
| `GET \| POST /api/catalog/creatures` | List the creatures, or make one: `{name, base_config?, description?, starter?, purpose?, model?, fork_from?}`. |
| `GET \| PUT \| DELETE /api/catalog/creatures/{name}` | Read, save (`{config, prompts}`) or delete it (`confirm=true`). |
| `GET \| PUT /api/catalog/creatures/{name}/prompts/{rel}` | One prompt file: `{content}`. |
| `GET /api/studio/starters`, `POST /api/studio/starters/preview` | What a new creature or module can begin from, and the files it would get. |
| `GET \| POST /api/catalog/modules/{kind}` | List the modules of a kind (`tools`, `plugins`, …), or make one: `{name, template?, plug_into?}`. |
| `GET \| PUT \| DELETE /api/catalog/modules/{kind}/{name}` | Read, save or delete it. |
| `POST /api/catalog/modules/{kind}/{name}/check` | Load the saved module as a creature would: `{"ok", "errors", "loaded"}`. |
| `GET /api/catalog/modules/{kind}/{name}/wiring` | How a creature names this module, and which creatures do. |
| `POST /api/catalog/modules/{kind}/{name}/plug`, `POST /api/catalog/modules/{kind}/{name}/unplug` | Put it into creatures or take it out: `{creatures: [...]}`. |
| `GET \| PUT /api/catalog/modules/{kind}/{name}/doc` | Its documentation: `{content}`. |
| `POST /api/catalog/schema` | The options of a module: `{kind, name?, type?, module?, class_name?}`. |
| `GET /api/catalog/templates`, `POST /api/catalog/templates/render` | The code templates, and one filled in: `{id, context}`. |
| `POST /api/catalog/validate/creature`, `POST /api/catalog/validate/module` | Check a config (`{config}`) or source code (`{kind, source}`) without saving. |
| `POST /api/catalog/manifest/sync` | Enter a module into the `kohaku.yaml` of the workspace: `{kind, name}`. |

`{pkg}` stands for `/api/studio/packages/{name}`.

| Method + path | Purpose |
|---|---|
| `GET /api/studio/packages`, `GET {pkg}` | The installed packages with what each contains. |
| `GET {pkg}/creatures`, `GET {pkg}/modules/{kind}`, `GET {pkg}/tools`, `GET {pkg}/plugins`, `GET {pkg}/triggers`, `GET {pkg}/io`, `GET {pkg}/skills` | One kind of its contents. |
| `GET /api/studio/meta/health`, `GET /api/studio/meta/version` | Whether Studio answers, and the versions of its parts. |

### Second addresses

Some families answer at a second address in the same way:

| Second address | Same as |
|---|---|
| `/api/configs/creatures`, `/api/configs/terrariums` | `/api/catalog/creatures-scan`, `/api/catalog/terrariums-scan` |
| `/api/configs/…` | `/api/catalog/…` for `models`, `commands` and `server-info` |
| `/api/registry/…` | `/api/catalog/packages/…`; `/api/registry/remote` is `/api/catalog/registry` |
| `/api/studio/catalog/…` | `/api/catalog/builtins/…` |
| `/api/studio/…` | `/api/catalog/…` for `creatures`, `modules`, `skills`, `templates`, `validate` and `workspace` |
| `/api/studio/module_schema`, `/api/studio/workspace/manifest/sync` | `/api/catalog/schema`, `/api/catalog/manifest/sync` |
| `/api/persistence/saved/…` | `/api/sessions/…` for the list, `stats`, `disk-usage` and deleting |
| `/api/persistence/{family}/{session_name}/…` | `/api/sessions/{session_name}/…`, with `artifacts`, `fork`, `history`, `resume` or `viewer` as family |
| `WS /ws/sessions/{session_name}/memory/build` | `WS /ws/sessions/{session_name}/search/build` |

---

## Sessions

### `GET /api/sessions`

List saved sessions.

Query params:

| Param | Type | Default | Description |
|---|---|---|---|
| `limit` | int | `20` | Max sessions. |
| `offset` | int | `0` | Skip N. |
| `search` | str | (none) | Filter by name, config, agents, preview (case-insensitive). |
| `refresh` | bool | `false` | Reconcile the index against disk before listing (incremental, fingerprint-diffed). Concurrent refreshes are single-flighted: a burst costs at most two scans, and each refresh reflects changes up to its own arrival. |
| `project` | str | (none) | Only sessions of this project id (see [Projects](#projects)); `none` = sessions without a working folder. |

Response:

```json
{
  "sessions": [
    {
      "name": "...", "filename": "...", "config_type": "agent|terrarium",
      "config_path": "...", "agents": [...], "terrarium_name": "...",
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

Each row also has `"project": {"id", "name"}` (the session's project, see
[Projects](#projects)) or `null`, and `"kept_by": {"kind": "gem", "id"}` for
the session a [Gem](../guides/gems.md) lives in, else `null`. Under multi-user auth
the list reads the calling user's session folder only.

### `GET /api/sessions/open`

The Conversations rail: live runtimes plus saved conversations still marked
open. Returns a JSON array; each row has `id`, `conversation_id`,
`runtime_id`, `saved_name`, `config_name`, `type`, `status`, `is_live`,
`pwd`, `node_id`, `creatures`, `last_active`, and `project`
(`{"id", "name"}` or `null`, by the same rule as `GET /api/sessions`), and
`kept_by` as there. A live
row also has `turn` (`state`, `started_at`, `ended_at`, `creature`, and `job`,
the name of the tool or sub-agent it runs now, or `null`; the whole is `null`
when unknown), `waiting`, the names of its creatures that wait for an answer
from the user, and `asks`, the question of each: `creature`, `id`, `tool` and
`subagent` (empty when it is not a tool approval), and `text`, the first line of
the call or of the question, at most 200 characters. It is the oldest open
question of that creature; `count` is how many it has.

### `DELETE /api/sessions/{session_name}`

Delete a session. Accepts stem or full filename. With `?artifacts=true` its
pictures, videos and other files are deleted too, unless another saved session
may show them; by default they stay. The copy on the machine that ran the session
is deleted as well, with its files under the same rule: at once, or when that
machine is back.

Response: `{"status": "deleted", "name", "files", "artifacts", "node",
"node_waits"}`. `artifacts` is `none` (there were none), `kept` or `deleted`;
`node` names the machine with a copy (empty without one), and `node_waits` says
that it still has to delete it.

### `GET /api/sessions/{session_name}/deletion`

What deleting a session concerns, for the question before it: `files` and `bytes`
(its pictures, videos and other files), `shown_elsewhere` (another saved session
may show them, so they stay), `pearls`, `node` and `node_away`.

### `POST /api/sessions/{session_name}/resume`

Resume a saved session.

- Response: `{"instance_id", "type": "agent"|"terrarium", "session_name"}`.
- Status codes: `200`, `400` (ambiguous prefix), `404`, `500`.

### `GET /api/sessions/{session_name}/history`

Session metadata and available targets.

- Response: `{"session_name", "meta", "targets"}` where targets contain
  agent names, `"root"`, and `"ch:<channel>"` entries.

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

Response: `{"session_name", "query", "mode", "k", "count", "results"}`.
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
`<session>.artifacts/` directory.

- `filepath` is relative to that artifacts root (for example
  `generated_images/cat.png`).
- Absolute paths and traversal (`..`) are rejected with `400`.
- Missing session artifacts or files return `404`.
- The MIME type is guessed from the filename; `Range` works as in
  `GET /api/files/raw`.
- An artifact of a session on another machine that is not copied yet is read there.

This is the HTTP surface used to read generated images persisted by
tools such as `image_gen`.

### Look into a saved session

| Method + path | Purpose |
|---|---|
| `GET /api/sessions/stats`, `GET /api/sessions/disk-usage` | Numbers over all sessions, and the space they and their files take. |
| `GET /api/sessions/{session_name}/summary` | What the session was about, with its numbers. Query: `agent`. |
| `POST /api/sessions/{session_name}/summary/refresh`, `PUT /api/sessions/{session_name}/summary/text` | Write the summary again, or put your own: `{text}`. |
| `PUT /api/sessions/{session_name}/title` | Name it: `{title}`. Empty text clears the name. |
| `PUT /api/sessions/{session_name}/project` | Move it to the folder of another project: `{project_id}`. `202` while the move goes on. |
| `GET /api/sessions/{session_name}/exchanges` | The last questions and answers. Query: `agent`, `limit`. |
| `GET /api/sessions/{session_name}/turns` | The turns with time and tokens. Query: `agent`, `from_turn`, `to_turn`, `limit`, `offset`, `aggregate`. |
| `GET /api/sessions/{session_name}/timeline` | When each event began and ended. |
| `GET /api/sessions/{session_name}/events` | The raw events. Query: `agent`, `turn_index`, `types`, `from_ts`, `to_ts`, `limit`, `cursor`. |
| `GET /api/sessions/{session_name}/history/{target}/detail` | A value a history page only previewed: `stream`, `ref`, `history_id`. |
| `GET /api/sessions/{session_name}/subagents`, `GET /api/sessions/{session_name}/subagents/conversation` | The runs of sub-agents, and the conversation of one. |
| `GET /api/sessions/{session_name}/tree` | The session it was copied from, the ones copied from it, and agents attached to it. |
| `GET /api/sessions/{session_name}/diff` | What differs from another session: `other`, `agent`. |
| `GET /api/sessions/{session_name}/export` | The transcript: `format` is `md`, `html` or `jsonl`. |
| `GET /api/sessions/{session_name}/artifact-path/{filepath}` | Where a file of the session lies on the server. |
| `POST /api/sessions/{session_name}/fork` | Copy it up to an event: `{at_event_id, mutate?, name?}`. `409` when that would cut a job in two. |
| `POST /api/sessions/{session_name}/resume/preflight` | Whether its working folders are still there, before you resume. |
| `GET /api/sessions/{session_name}/search/status` | Whether it has a vector index. |
| `POST /api/sessions/{session_name}/search/build` | Check a request for an index and return the address of the WebSocket that builds it: `{embedder?, model?, dimensions?, force?}`. |

---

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

Flip a module. For a plugin the response is `{"name", "enabled"}`. For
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
"where", "by", "at", "change_id", "secret", "after_web"}]}`. `by` is
`creature`, `user`, or `earlier` for a note of an older session; for a team or kept
note also `creature:<name>`, and `outside` when a kept note's file was edited by hand; `secret` is
`masked` when a key was replaced and `maybe` when the text may hold a password; `after_web` says it was written after
content from the web was read. `where` is `session`, `team` or `kept`. Beside the
notes, `kept` says who shares the kept ones and in which folder they lie:
`{"kind": "project" | "creature" | "folder", "name", "path"}`, or `null` when
nothing can be kept; `team` is true while others in the graph would see a team
note.

`PUT` takes `{"name", "text", "base", "where"}` and returns the notes; a note of
the session saved with `"where": "team"` or `"kept"` moves there; `text: null`
deletes the note. With `base`, the `change_id` you edited (`""` for a new
note), a note that changed since is left as it is and comes back in `conflict`;
without it the text is saved in any case. A name that cannot be used is a 400.
`GET` / `PATCH .../scratchpad` keep working as `{key: value}`.

#### Who made what, and spawn limits

Creatures carry `parent_creature_id` and `spawn`; channels carry `creator` and
`closed`. In `spawn`, `limit` is how many creatures may live below it and
`child_limit` below a new child of it, `generation` its place in the line (0:
privileged), `first` and `ratio` the rule of the line. `null` is unlimited.

| Method + path | Purpose |
|---|---|
| `DELETE /api/sessions/active/{session_id}/creatures/{creature_id}` | Remove a creature. Its children and channels go to its creator; with `?subtree=true` everything below it is removed too. |
| `PUT /api/sessions/active/{session_id}/creatures/{creature_id}/spawn` | Change its limits: body `limit` (this creature; 400 for a privileged one), `first` and/or `ratio` (its whole line). Counts are a number from 0 or `"unlimited"`, `ratio` is from 0 to 1, and `"default"` clears one. Returns `{"spawn"}`. |
| `PATCH /api/sessions/topology/{session_id}/channels/{channel}` | Change a channel: body `description` and/or `closed`. Returns the channel. |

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

A pearl is a page (`show_app`) or an image (`canvas_image`) a creature made.
Every change is a version, kept in the session. `{base}` stands for
`/api/sessions/{session_id}/creatures/{creature_id}/pearls`.

| Method + path | Purpose |
|---|---|
| `GET {base}` | `{"recorded", "pearls": [{"pearl_id", "kind", "title", "surface", "versions": [...]}]}`, oldest version first. `recorded` is `false` for a creature without a session. Query `branch_view`: a JSON object `{"<turn>": <branch>}`; without it the creature's selected branch. |
| `GET {base}/{pearl_id}/versions/{version_id}` | One version. A page carries `html`, `data`, `allowed_hosts` and `state`. |
| `GET {base}/{pearl_id}/versions/{version_id}/content` | The content file. It never changes, so it may be cached. |
| `GET /api/sessions/{session_id}/pearls` | The lists of all creatures of the session at once: `{"creatures": {"<creature_id>": <as GET {base}>}}`. A creature that cannot be read within a few seconds is left out. |
| `POST {base}/{pearl_id}/versions/{version_id}/restore` | Append that version as the newest one; returns the updated list. `409` when it already is the newest. |

A version has `version_id`, `number`, `title`, `media_type`, `size`, `made_by`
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

`node` is `null` for this host, else the worker node id. `name` defaults to
the last folder segment. `exists` is whether the folder exists on this host
(`null` for a remote node). `running_count` counts live sessions;
`session_count` / `last_active` come from the session index.

### `GET /api/projects`

- Query: `include_hidden` (bool, default `false`).
- Response: `{"projects": [P, ...], "unassigned": {"session_count",
  "running_count", "last_active"}}`. Order: pinned first, then most recent
  `last_active`, then name.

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

### Order of projects and sessions

| Method + path | Purpose |
|---|---|
| `PUT /api/projects/order` | The order of the projects of one machine: `{order, node?, pinned?, include_hidden?}`. |
| `GET \| PUT /api/projects/{project_id}/session-order` | The order of the saved sessions of a project: `{order: [...]}`. |

---

## Gems

The [Gems](../guides/gems.md) of the caller's account. With accounts on, a caller who is not
logged in gets 401.

| Method + path | Purpose |
|---|---|
| `GET /api/gems` | All Gems of the account: state, next wake, open entries, new results, and `ringing` (`id`, `at`, `text`), the unread results whose time to ring has come. |
| `POST /api/gems` | Set one up: `name`, `purpose`, `looks_after`, `creature`, `model`, `color`, `settings`. It wakes at once. |
| `GET /api/gems/options` | Rhythms, accepted time forms and the default settings. |
| `GET \| PATCH \| DELETE /api/gems/{gem_id}` | Read with all settings, change what is given, or remove. Sessions stay. |
| `POST /api/gems/{gem_id}/open` | Load its session; returns `session_id` and `creature_id` to talk to. |
| `POST /api/gems/{gem_id}/wake` | Wake it now. |
| `POST /api/gems/{gem_id}/rest` | Rest until the next morning, until `until`, or stop resting with `end: true`. |
| `GET /api/gems/{gem_id}/diary` | Its wakes, newest first. Query: `limit`, `before`. |
| `GET \| POST /api/gems/{gem_id}/work` | Its list, or a new entry: `what`, `state`, `note`, `wake`. |
| `PATCH \| DELETE /api/gems/{gem_id}/work/{item_id}` | Change or remove an entry; an empty `wake` ends its times. |
| `GET /api/gems/{gem_id}/results` | What it told the user, newest first. |
| `POST /api/gems/{gem_id}/results/{result_id}/opened` | Mark a result as read. |
| `GET /api/gems/{gem_id}/chat` | The chat apps that are installed with their steps, and the bots of this Gem with state, problems, places and who is heard. `pair` (`{code, url}`) is set until the owner has sent the code to the bot. |
| `POST /api/gems/{gem_id}/chat/links` | Connect a bot: `app`, `token`, `language`. 400 with a sentence that says what to click. |
| `POST /api/gems/{gem_id}/chat/links/{link_id}/check` · `DELETE /api/gems/{gem_id}/chat/links/{link_id}` | Ask the app again and reconnect; or remove the bot with its token. |
| `PATCH \| DELETE /api/gems/{gem_id}/chat/links/{link_id}/places/{place_id}` | Change `kind` (`mine`, `group`), `everybody`, `people` (`{id: name}`), `collect_seconds` (`null`: 2 in `mine`, 10 in `group`), `shows_typing`; or forget the place. |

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
  terminal proposal that waits for an approver, or is null. `status_change`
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

### `GET /api/files/browse`

Directory-browse view for filesystem UI. With accounts on, the caller's own work
folder is the first of the `roots`.

Query params: `path` (optional).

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

With `session` and `creature` the read is confined to that creature: `path` may
be relative to its working directory, or be an artifact URL of its session, and
anything outside (through `..`, links, network shares or URLs) is refused as
`outside`, and a text over 2 MB as `too_large`. The creature is looked up in the
requesting user's own engine, and the file is read on the machine that runs it.

### `GET /api/files/raw`

A file's bytes with its media type. Same query params, confinement and errors as
`GET /api/files/read`, with a 32 MB limit when confined, unless `download=true`. Responses carry
`X-Content-Type-Options: nosniff`; HTML, SVG and XML also carry a sandboxing
`Content-Security-Policy`, and a confined read returns HTML as `text/plain`.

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
- With `session` and `creature` the file is an attachment of a message, of any size:
  `path` is its name, it is saved in `attachments/` of that creature's working
  directory under a name not taken yet, on the machine that runs the creature, and the
  response carries the full `path` there.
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

---

## Settings and configuration

### API keys

#### `GET /api/settings/keys`

Return `{"providers": [{"provider", "backend_type", "env_var", "has_key", "masked_key", "available", "built_in"}]}`.

#### `POST /api/settings/keys`

- Body: `ApiKeyRequest` (`provider`, `key`).
- Response: `{"status": "saved", "provider"}`.

#### `DELETE /api/settings/keys/{provider}`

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
- Closing the connection ends the sign-in, except on a worker, where the code
  stays valid until it expires or a new sign-in begins.

#### `GET /api/settings/codex-status`

Return `{"authenticated", "expired"?}`.

#### `GET /api/settings/codex-usage`

Fetch Codex usage for the past 14 days. Status: `200`, `401` (token
refresh failed), `404` (no login).

### Backends

#### `GET /api/settings/backends`

`{"backends": [{"name", "backend_type", "base_url", "api_key_env", "provider_name", "provider_native_tools", "built_in", "has_token", "available"}]}`.

#### `GET /api/settings/native-tools`

Return metadata for every provider-native built-in tool:
`{"tools": [{"name", "provider_support", "description"}]}`.

#### `POST /api/settings/backends`

- Body: `BackendRequest` (`name`, `backend_type` default `"openai"`,
  `base_url`, `api_key_env`, `provider_name`, `provider_native_tools`).
- Response: `{"status": "saved", "name"}`.

#### `DELETE /api/settings/backends/{name}`

Response: `{"status": "deleted", "name"}`. Built-in backends cannot be
deleted (`400`).

### Profiles

#### `GET /api/settings/profiles`

`{"profiles": [...]}` with fields `name, model, provider, backend_type, base_url, api_key_env, max_context, max_output, temperature, reasoning_effort, service_tier, extra_body`.

#### `POST /api/settings/profiles`

- Body: `ProfileRequest`.
- Response: `{"status": "saved", "name"}`.

#### `DELETE /api/settings/profiles/{provider}/{name}`

Response: `{"status": "deleted", "name"}`.

#### `GET /api/settings/default-model`

`{"default_model"}`.

#### `POST /api/settings/default-model`

- Body: `DefaultModelRequest` (`name`).
- Response: `{"status": "set", "default_model"}`.

#### `GET /api/settings/models`

Same as `GET /api/catalog/models`.

### Tool and plugin defaults

#### `GET /api/settings/spawn`, `PUT /api/settings/spawn`

The [spawn limits](configuration.md#spawn-limits) of the whole KT:
`{"first": 16, "ratio": 0.5}`. The body holds the values to change; `null` brings
a default back. A change counts at once for running creatures. `PUT` needs the
admin token when one is set.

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

`{"values": {...}}`.

#### `POST /api/settings/ui-prefs`

- Body: `UIPrefsUpdateRequest` (`values`).
- Response: `{"values": <merged>}`.

### MCP

#### `GET /api/settings/mcp`

`{"servers": [...]}`: each entry as stored, with `${VAR}` markers left unexpanded.

#### `POST /api/settings/mcp`

- Body: `MCPServerRequest`.
- Response: `{"status": "saved", "name"}`.

#### `PATCH /api/settings/mcp/{name}`

Body `MCPServerPatch` (any subset of the `MCPServerRequest` fields except `name`). Response: `{"status": "saved", "name", "server"}`.

#### `POST /api/settings/mcp/{name}/test`

Connect, list tools, disconnect. Response `MCPTestResult`: `{"ok", "error", "tool_count", "elapsed_ms"}`; a failure is `ok: false` with the readable cause in `error` (for example `MCP server sandbox: HTTP 401 Unauthorized from http://host/mcp; check the headers/token`).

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

### Other settings

| Method + path | Purpose |
|---|---|
| `GET /api/settings/backend-types` | The kinds of provider a backend may have. |
| `POST /api/settings/backends/{name}/models` | The models the provider offers. Query: `refresh`, `revalidate`. `stale` is true when the provider did not answer and the list is an older one. |
| `POST /api/settings/codex-reset-consume` | Use a reset credit of the Codex subscription: `{idempotency_key?, credit_id?}`. |
| `GET /api/settings/grok-status`, `GET /api/settings/grok-usage` | Whether a Grok subscription is signed in, and what it has used. |
| `GET /api/settings/mcp/{name}/usage` | Which installed creatures and terrariums name this server. |
| `GET \| PUT /api/settings/session-summary` | How session summaries are written. |
| `GET /api/settings/config-files` | The config files that may be edited here. |
| `GET \| PUT /api/settings/config-files/{name}/content` | Read or write one: `{content, sha256_expected?}`. |
| `GET \| POST /api/app/secret-store` | Where API keys are kept, and moving them all: `{mode}` is the key file or the system keychain. |

`node=<id>` on the routes for keys, Codex and Grok asks another machine.

---

## Accounts and access

How the layers work: [Authentication](../guides/authentication.md).

| Method + path | Purpose |
|---|---|
| `GET /api/auth/capabilities` | What a client has to send. Answers without a login. |
| `GET /api/auth/host` | The name of this host, and whether the logins sent are valid. |
| `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/logout` | Make an account, sign in (`{username, password, client_kind?}`), sign out. |
| `GET /api/auth/me`, `POST /api/auth/me/password` | The account, and a new password: `{current_password, new_password}`. |
| `GET /api/auth/access` | Whether the account is limited, and the folders open to it. |
| `GET \| POST /api/auth/tokens`, `DELETE /api/auth/tokens/{token_id}` | The account's API tokens. |
| `POST /api/auth/socket-ticket` | A ticket that opens one WebSocket once: `{path}`. For clients that cannot send headers with it. |
| `GET \| POST /api/auth/users` | All accounts, or a new one: `{username, password, role?, kind?, folders?}`. Admin. |
| `PATCH \| DELETE /api/auth/users/{user_id}` | Change or delete an account. The creatures of an account that becomes limited stop; their sessions stay. Admin. |
| `GET \| POST /api/auth/invitations`, `DELETE /api/auth/invitations/{invite_id}` | Invitations to make an account. Admin. |
| `GET /api/auth/admin/token-status` | Which tokens are set, with their last characters. Admin. |
| `POST /api/auth/admin/rotate-host-token`, `POST /api/auth/admin/rotate-admin-token` | Make a new token; the old one stops working. Admin. |

### Use from other devices

| Method + path | Purpose |
|---|---|
| `GET /api/remote-access` | Whether KT is open to other devices, the code to scan, who waits and who is allowed. |
| `POST /api/remote-access/open`, `POST /api/remote-access/close` | Open one way (`{way}`), or close and cut off every device. |
| `POST /api/remote-access/code` | Show a code for one more device. |
| `POST /api/remote-access/pages/code` | Show a code that lets a page of another website in. |
| `POST /api/remote-access/requests/{request_id}` | Let the one who waits in or not: `{allow}`. |
| `DELETE /api/remote-access/devices/{device_id}` | Forget a device and end what it has open. |
| `POST /api/remote-access/public` | Whether requests from the internet may come in without a login: `{allow}`. |
| `POST \| DELETE /api/remote-access/ways/{way_id}/setup` | Set up a fixed address, or forget it here. A key is never returned. |
| `POST /api/remote-access/ways/{way_id}/download`, `POST /api/remote-access/ways/{way_id}/login` | Fetch the program a way needs, or open the login page of its company. |
| `GET /api/remote-access/self`, `POST /api/remote-access/self/leave` | How the asking page reaches KT, and giving up its pairing. |

### Agents outside KT as guests

An outside agent works in a session through [`kt-link`](../guides/symbionts.md).

| Method + path | Purpose |
|---|---|
| `GET /api/sessions/{session_id}/guests` | The guests, here or away, and open invitations. |
| `POST /api/sessions/{session_id}/guests/invitations` | A one-time code, given only in this answer: `{privileged?}`. |
| `DELETE /api/sessions/{session_id}/guests/{guest_id}` | Take back an invitation, or end a stay at once. |
| `GET /api/link/kt-link.py` | The program, for a machine without KT. |
| `POST /api/link/join`, `POST /api/link/call` | What the program itself uses. |

---

## Machines

Other computers that run creatures for this server; see
[Laboratory](../guides/laboratory.md).

| Method + path | Purpose |
|---|---|
| `GET /api/nodes` | This computer and the connected machines, with how many creatures run there. `404` while no machine may connect. |
| `GET /api/nodes/{node_id}/status` | One machine. |
| `POST /api/nodes/{node_id}/deploy/creature` | Copy a creature folder to a machine: `{workspace_path}`. Returns `{"target_path"}`, the path to start it from there. |
| `GET /api/lab/status` | Whether machines may connect, at which address, and which ones have. `lab_version` decides whether they fit; `kt_version` may differ. |
| `POST /api/lab/clients/{node_id}/disconnect` | Disconnect a machine. It may come back. |
| `POST /api/lab/clients/{node_id}/block` | Disconnect it and keep it out until the server restarts. |
| `GET /api/lab/clients/blocklist`, `DELETE /api/lab/clients/blocklist/{node_id}` | The machines kept out, and letting one in again. |
| `POST /api/lab/pairing-tokens/rotate` | A new token for machines that join. Connected ones stay. |

An admin may add `account=<id>` to act for another account.

---

## The installation

| Method + path | Purpose |
|---|---|
| `GET /api/app/state`, `GET /api/app/runtime` | The installed versions, the active one and the one that came with the app. |
| `GET \| PUT /api/app/settings` | Release channel and other settings of the updater. |
| `POST /api/app/check` | What an update would install. |
| `POST /api/app/feeds/probe` | The releases of the channel that fit, newest first. |
| `POST /api/app/update` | Start the update; returns the address of the WebSocket with its progress, `/ws/app/update`. |
| `POST /api/app/rollback` | Go back to the previous version. |
| `GET /api/app/shims`, `POST /api/app/shims/install`, `POST /api/app/shims/uninstall` | The terminal commands of the desktop app: `{add_to_path?}`, `{remove_from_path?}`. |
| `POST /api/app/open-session` | Take a `.kohakutr` file of the server's computer into the saved sessions: `{path}`. Returns `{"session_name"}`. |

---

## Interfaces of packages

See [UI extensions](../guides/ui-extensions.md).

| Method + path | Purpose |
|---|---|
| `GET /api/extensions/ui` | What installed packages add to the web interface, and whether it is on. |
| `PUT /api/extensions/ui/{package}` | Turn it on or off: `{enabled}`; `null` restores the default. |
| `POST /api/extensions/ui/asset-token` | A short-lived token for the files of a package: `{package}`. |
| `POST /api/extensions/owner/state`, `POST /api/extensions/owner/call` | Read the state of the module behind an interface, or call it: `{owner, session_id, creature_id, action, args}`. |

A package's own routes are under `/api/ext/<package>/`.

---

## Health and numbers

| Method + path | Purpose |
|---|---|
| `GET /healthz` | The process answers. |
| `GET /readyz` | It can take work; `503` until then. |
| `GET /api/metrics/snapshot` | Requests, tokens, tool calls and times since the server started, and what runs now. |
| `GET /api/runtime/graph` | All running graphs with creatures, channels and wires. |
| `GET /api/attach/policies/{creature_id}`, `GET /api/attach/session_policies/{session_id}` | In which ways a client can attach to a creature or a session. |

---

## WebSocket endpoints

Frames are JSON objects with a `type`. There is no heartbeat and the server does not
reconnect: when a connection closes, connect again. Close code `1012` says that the
creature's machine went away. A client that can send no headers opens a socket
with a [ticket](#accounts-and-access).

### `WS /ws/sessions/{session_id}/creatures/{creature_id}/chat`

Talk to a creature and see what its whole graph does. Every frame of the server
carries `source`, the name of the creature it is about, and `ts`. One connection is
enough for all creatures of a session: `target` in a frame of the client names
another one.

From the client:

- `{"type": "input", "content": str | [part], "target"?, "event_id"?, "branch_view"?}`:
  a message or a slash command. `event_id` is your own id for it.
- `{"type": "input_edit", "event_id", "content"}` and
  `{"type": "input_cancel", "event_id"}`: change or withdraw a message that
  waits. The answer (`input_edit_ack`, `input_cancel_ack`) has the `status`
  `edited`, `cancelled` or `already_sent`.
- `{"type": "ui_reply", "event_id", "action_id", "values"?}`: answer a question or
  an approval. The answer is `ui_reply_ack`.
- `client_hello` (`{renderers: {...}}`), `widget_msg`, `widget_state` and
  `inline_ui_state`: which [widgets](../guides/chat-widgets.md) the client draws,
  and what happens in them.

From the server:

- First the messages the channels already had (`history: true`), then an `activity`
  with `activity_type: "session_info"` for each creature: model, context size,
  tokens, `capabilities` and what waits.
- `user_input`: a message, also of another client. `input_queued`: it waits
  for the running turn. `input_waits`: it waits for a machine that is away.
- `processing_start`, `text` (a piece of the answer), `processing_end`, `idle`.
- `activity`: tool calls, results, tokens and more; see [Event types](#event-types).
- `channel_message`: `channel`, `sender`, `content`, `message_id`, `timestamp`.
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
route again instead of polling it. No content is sent.

- Inbound: `{watch: [kind, ...]}`, replacing the watched set. Kinds:
  `runtime_graph`, `active_sessions`, `open_sessions`, `projects`, `metrics`,
  `session:<id>`, `drives:<id>`. Unknown kinds are left out of the answer.
- Outbound: `{type: "watching", kinds}` once the kinds are watched, and
  again when a list that was slow to read joins them,
  `{type: "changed", kinds}` at most once every 4 seconds, `{type: "alive"}`
  after 20 seconds without another frame.
- The lists are read as the connected user, with the same access as the routes.

### `WS /ws/logs`

Live tail of the server process's log file.

Outbound:

- `{"type": "meta", "path", "pid"}`: sent on connect.
- `{"type": "line", "ts", "level", "module", "text"}`: streamed.
- `{"type": "error", "text"}`.

The server first replays the last ~200 lines, then streams new ones.

### `WS /ws/daemon/logs`

The log of the background server, as `kt serve logs --follow` shows it:
`{"line"}`. Query: `lines` (500, at most 5000), `follow` (true), `level` (`INFO`).
Not for limited accounts.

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
| `watched` | bool | no | `false`. A person sees the session and can be asked. |

### `CreatureAdd`

`config_path` or `config_yaml` says what the creature is.

| Field | Type | Required | Default |
|---|---|---|---|
| `name` | str | yes | |
| `config_path` | str \| None | no | |
| `config_yaml` | str \| None | no | The config itself. |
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
| `max_context` | int | no | `128000` |
| `max_output` | int | no | `16384` |
| `temperature` | float \| None | no | |
| `reasoning_effort` | str | no | `""` |
| `service_tier` | str | no | `""` |
| `extra_body` | dict \| None | no | |

### `BackendRequest`

| Field | Type | Required | Default |
|---|---|---|---|
| `name` | str | yes | |
| `backend_type` | str | no | `"openai"` |
| `base_url` | str | no | `""` |
| `api_key_env` | str | no | `""` |
| `provider_name` | str | no | `""` |
| `provider_native_tools` | list[str] | no | `[]` |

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

| Field | Type | Required |
|---|---|---|
| `name` | str | yes |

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
  `session_info`, `tool_call`, `tool_result`, `token_usage`,
  `job_update`, `job_completed`, `model_switch`, `interrupt`,
  `regenerate`, `edit`, `rewind`, `promote`, `background_result`,
  `memory_compact`, `memory_search`, `memory_save`,
  `assistant_message_edited`.
  - Additional fields depend on `activity_type`: `args`, `job_id`,
    `tools_used`, `result`, `output`, `turns`, `duration`, `task`,
    `trigger_id`, `event_type`, `channel`, `sender`, `content`,
    `prompt_tokens`, `completion_tokens`, `total_tokens`,
    `cached_tokens`, `reasoning_tokens` (only when the provider reports
    it), `round`, `summary`, `messages_compacted`,
    `session_id`, `model`, `agent_name`, `max_context`,
    `compact_threshold`, `error_type`, `error`, `messages_cleared`,
    `background`, `subagent`, `tool`, `interrupted`, `final_state`
    (`error`, `interrupted`, `cancelled` or `not_started`), `waiting_for`,
    `waiting_for_tool`, `waiting_for_about`.
- `processing_start`, `processing_end`.
- `user_input`: `content: str | list[dict]`.
- `channel_message`: `channel`, `sender`, `content`, `message_id`,
  `timestamp`.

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
  [frontend layout](../guides/frontend-layout.md),
  [sessions](../guides/sessions.md).
- Reference: [cli](cli.md), [python](python.md),
  [configuration](configuration.md).
