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
  `409` conflict, `500` server error. `201` is not used.
- Payloads are JSON unless otherwise noted.
- Error bodies are `{"detail": "<message>"}`. The Studio layer raises
  typed `kohakuterrarium.errors` exceptions; a single adapter in
  `api/app.py` maps them (`NotFoundError` → 404, `ConflictError` → 409,
  `InvalidRequestError`/`ValueError` → 400, other `KTError` → 500).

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

## Terrariums

### `POST /api/terrariums`

Create and start a terrarium from a config path.

- Body: `TerrariumCreate` (`config_path`, optional `llm`, `pwd`, `watched`).
- Response: `{"terrarium_id": str, "status": "running"}`.
- Status: `200`, `400`.
- Side effects: terrarium spawned; privileged `root:` node initialised; creatures
  started; session store opened when configured.

### `GET /api/terrariums`

List all running terrariums as an array of status objects (same shape
as the single-terrarium GET below).

### `GET /api/terrariums/{terrarium_id}`

Return a `TerrariumStatus`: `terrarium_id`, `name`, `running`,
`creatures` (name → status dict), `channels` (list of channel names).

### `DELETE /api/terrariums/{terrarium_id}`

Stop and clean up a terrarium. Response: `{"status": "stopped"}`. Side
effects: all creatures stopped, channels cleaned, session store closed.

### `POST /api/terrariums/{terrarium_id}/channels`

Add a channel at runtime.

- Body: `ChannelAdd` (`name`, `description`; `channel_type` is accepted
  for legacy payload compatibility but ignored; every channel is
  broadcast).
- Response: `{"status": "created", "channel": <name>}`.

### `GET /api/terrariums/{terrarium_id}/channels`

List channels as `[{"name", "type", "description"}]`.

### `POST /api/terrariums/{terrarium_id}/channels/{channel_name}/send`

Inject a message into a channel.

- Body: `ChannelSend` (`content` as `str` or `list[ContentPartPayload]`,
  `sender` default `"human"`).
- Response: `{"message_id": str, "held_for"?: [str], "not_delivered_to"?: [str], "status": "sent"}`.
  `held_for` names the machines the message waits for, `not_delivered_to` those
  it did not reach; each is left out when there are none.
- Side effects: message written to history; listeners fire their
  `on_send` callbacks.

### `POST /api/terrariums/{terrarium_id}/chat/{target}`

Non-streaming chat. `target` is `"root"` or a creature name.

- Body: `AgentChat` (`message` or `content`).
- Response: `{"response": <full text>}`.

### `GET /api/terrariums/{terrarium_id}/history/{target}`

Read conversation and event log. `target` is `"root"`, a creature name,
or `"ch:<channel_name>"` for channel history. Prefers SessionStore,
falls back to the in-memory log.

- Response: `{"terrarium_id", "target", "messages": [...], "events": [...], "is_processing": bool}`. Channel-history targets return `messages` and set `is_processing` to `false`.

### `GET /api/terrariums/{terrarium_id}/scratchpad/{target}`

Return the target agent's scratchpad as `{key: value}`.

### `PATCH /api/terrariums/{terrarium_id}/scratchpad/{target}`

- Body: `ScratchpadPatch` (`updates: {key: value | null}`; `null`
  deletes).
- Response: updated scratchpad.

### `GET /api/terrariums/{terrarium_id}/triggers/{target}`

List active remote triggers:
`[{"trigger_id", "trigger_type", "running", "created_at"}]`.

### `GET /api/terrariums/{terrarium_id}/plugins/{target}`

List loaded plugins with enabled/disabled state.

### `POST /api/terrariums/{terrarium_id}/plugins/{target}/{plugin_name}/toggle`

Toggle a plugin. Response: `{"name", "enabled"}`. Calls
`load_pending()` when enabling.

### `GET /api/terrariums/{terrarium_id}/env/{target}`

Return `{"pwd", "env"}` with env keys containing `secret`, `key`,
`token`, `password`, `pass`, `private`, `auth`, `credential`
(case-insensitive) filtered out.

### `GET /api/terrariums/{terrarium_id}/system-prompt/{target}`

Return `{"text": <assembled system prompt>}`.

---

## Creatures (inside a terrarium)

### `GET /api/terrariums/{terrarium_id}/creatures`

Map of creature name to status dict.

### `POST /api/terrariums/{terrarium_id}/creatures`

Add a creature at runtime.

- Body: `CreatureAdd` (`name`, `config_path`, `listen_channels`,
  `send_channels`).
- Response: `{"creature": <name>, "status": "running"}`.

### `DELETE /api/terrariums/{terrarium_id}/creatures/{name}`

Remove a creature. Response: `{"status": "removed"}`.

### `POST /api/sessions/{session_id}/creatures/{creature_id}/interrupt`

Interrupt the creature's current turn without terminating it. Optional body:
`{"send_now": true}` says that the turn makes way for a message of the user, and
the model is told which requests were cut off. Without it the turn is only
stopped. Response: `{"status": "interrupted"}`.

### `GET /api/terrariums/{terrarium_id}/creatures/{name}/jobs`

Running and queued background jobs.

### `POST /api/terrariums/{terrarium_id}/creatures/{name}/tasks/{job_id}/stop`

Cancel a running background job. Response: `{"status": "cancelled", "job_id"}`.

### `POST /api/terrariums/{terrarium_id}/creatures/{name}/promote/{job_id}`

Promote a direct task to the background queue.

### `POST /api/terrariums/{terrarium_id}/creatures/{name}/model`

Switch the creature's LLM without restart.

- Body: `ModelSwitch` (`model`).
- Response: `{"status": "switched", "creature", "model"}`.

### `POST /api/terrariums/{terrarium_id}/creatures/{name}/wire`

Add a listen or send binding to a channel.

- Body: `WireChannel` (`channel`, `direction` = `"listen"` or `"send"`).
- Response: `{"status": "wired"}`.

---

## Standalone agents

### `POST /api/agents`

Create and start an agent outside of any terrarium.

- Body: `AgentCreate` (`config_path`, optional `llm`, `pwd`, `watched`).
- Response: `{"agent_id", "status": "running"}`.

### `GET /api/agents`

List running agents.

### `GET /api/agents/{agent_id}`

Return `{"agent_id", "name", "model", "running", "is_processing", ...}`. The status payload also includes tool/sub-agent and context details, and `capabilities: {"history_edit": bool}`: `false` means the creature cannot regenerate, edit, or rewind its history (for example an external harness creature). A missing field means supported.

### `DELETE /api/agents/{agent_id}`

Stop the agent. Response: `{"status": "stopped"}`.

### `POST /api/agents/{agent_id}/interrupt`

Interrupt current processing.

### `POST /api/agents/{agent_id}/regenerate`

Re-run the last assistant response using current model/settings. The new answer
starts where the old one began: the question, the messages that joined the turn
and the turn's earlier answers stay. The optional body fields `turn_index` and
`target` name an older turn; the same rule holds for it, and the turns after it
are not part of the new branch.
Response: `{"status": "regenerating"}`.

- Optional body field `on_busy`: `"reject"` (default) or `"clear"`. See the edit route below.

### `POST /api/agents/{agent_id}/messages/{msg_idx}/edit`

Mutate a user message and replay from that point.

- Body: `MessageEdit` (`content`, optional `on_busy`).
- Response: `{"status": "edited"}`.
- Side effects: truncates history at `msg_idx`, injects new message,
  replays.
- `on_busy: "reject"` (default) returns 409 while a turn, a compaction,
  queued input, or a background job is in progress. `on_busy: "clear"`
  (used by the web UI) stops the running turn, cancels a running
  compaction and the jobs started by the replaced turns, then reruns
  ahead of queued input; jobs from earlier turns keep running.
- In both modes, input that arrives while the rerun is being prepared waits
  until the rerun finishes, then runs in a later turn.
- A refused history mutation returns 409 with
  `detail: {"code", "message"}`; other conflicts keep a string `detail`.

### `POST /api/agents/{agent_id}/messages/{msg_idx}/rewind`

Truncate the conversation without re-running. Response:
`{"status": "rewound"}`.

### `POST /api/agents/{agent_id}/promote/{job_id}`

Promote a direct task to the background.

### `GET /api/agents/{agent_id}/plugins`

List plugins and state.

### `POST /api/agents/{agent_id}/plugins/{plugin_name}/toggle`

Enable/disable a plugin. Response: `{"name", "enabled"}`.

### `GET /api/agents/{agent_id}/jobs`

List background jobs.

### `POST /api/agents/{agent_id}/tasks/{job_id}/stop`

Cancel a background job.

### `GET /api/agents/{agent_id}/history`

Return `{"agent_id", "events": [...], "is_processing": bool}`. The event stream includes sibling branches; clients can replay the active branch locally or call `/branches` for a compact branch map.

### `GET /api/agents/{agent_id}/branches`

Return per-turn branch metadata for the branch navigator:
`{"agent_id": str, "turns": [{"turn_index": int, "branches": [int], "latest_branch": int}]}`.

### `POST /api/agents/{agent_id}/model`

Switch the agent's LLM.

- Body: `ModelSwitch` (`model`).
- Response: `{"status": "switched", "model"}`.

### `POST /api/agents/{agent_id}/command`

Execute a user slash command (e.g. `model`, `status`).

- Body: `SlashCommand` (`command`, optional `args`).
- Response: command-dependent result.

### `POST /api/agents/{agent_id}/chat`

Non-streaming chat.

- Body: `AgentChat`.
- Response: `{"response": <full text>}`.

### `GET /api/agents/{agent_id}/scratchpad`

Return scratchpad key-value map.

### `PATCH /api/agents/{agent_id}/scratchpad`

- Body: `ScratchpadPatch`.
- Response: updated scratchpad.

### `GET /api/agents/{agent_id}/triggers`

Active triggers as `[{trigger_id, trigger_type, running, created_at}]`.

### `GET /api/agents/{agent_id}/env`

Return `{"pwd", "env"}` with secrets filtered.

### `GET /api/agents/{agent_id}/system-prompt`

Return `{"text": <system prompt>}`.

---

## Config discovery

### `GET /api/configs/creatures`

List discoverable creature configs:
`[{"name", "path", "description"}]`. Paths may be absolute or package
references.

### `GET /api/configs/terrariums`

List discoverable terrarium configs (same shape as above).

### `GET /api/configs/server-info`

Return `{"cwd", "workdir", "platform"}`. `workdir` is where a new session starts
unless another folder is chosen: the account's own work folder with accounts on,
otherwise the same as `cwd`.

### `GET /api/configs/models`

List every configured LLM model/profile with availability.

### `GET /api/configs/commands`

List slash commands: `[{"name", "aliases", "description", "layer"}]`.

---

## Registry and package management

### `GET /api/registry`

Scan local directories and installed packages. Return
`[{"name", "type", "description", "model", "tools", "path", "source", ...}]`.
`source` is `"local"` or a package name.

### `GET /api/registry/remote`

Return `{"repos": [...]}` from the bundled `registry.json`.

### `POST /api/registry/install`

- Body: `InstallRequest` (`url`, optional `name`).
- Response: `{"status": "installed", "name"}`.

### `POST /api/registry/uninstall`

- Body: `UninstallRequest` (`name`).
- Response: `{"status": "uninstalled", "name"}`.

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
`/api/sessions/{session_name}/memory/search` is the former path and still works.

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
| `POST /api/sessions/topology/{session_id}/channels/{channel}/send` | Send a message: body `content`, `sender` (default `"human"`) and `reply_to`, the id of the message it answers. Returns `message_id`, with `held_for` / `not_delivered_to` naming machines that do not have it. |
| `GET /api/sessions/{session_id}/creatures/ch:{channel}/history` | A page of the channel's messages; `around=<message_id>` gives the page that shows that message. A message that answers another has `reply_to` and `quote` (`sender`, `sender_id` and the first 120 characters). |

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
Every change is a version, kept in the session. The base path is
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

---

## The node process

Requests about creatures wait while their process starts, and get `503` while it is stopped.

### `GET /api/node`

`{"separate": false, "state": "ready"}` when the creatures run in the server. Else
`state` is `starting`, `ready`, `busy`, `restarting` or `stopped`, with `since` (seconds),
`crashes`, `exit_code` and `left_out`, the sessions that were not opened again.
`WS /ws/changes` tells about it as the kind `node`.

### `POST /api/node/start`, `POST /api/node/restart`

Start a stopped process, or close its sessions and open them in a new one. Both answer
like `GET /api/node`, and `409` when the creatures run in the server.

### `POST /api/sessions/{session_id}/creatures/{creature_id}/go-on`

Have a creature go on with the turn that was cut off (its turn status has
`"cut_off": true`). Response: `{"going": bool}`, `false` when there is none.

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
- One sign-in runs at a time: a new one ends the earlier one, which gets an
  `error` event.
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

#### `DELETE /api/settings/profiles/{name}`

Response: `{"status": "deleted", "name"}`.

#### `GET /api/settings/default-model`

`{"default_model"}`.

#### `POST /api/settings/default-model`

- Body: `DefaultModelRequest` (`name`).
- Response: `{"status": "set", "default_model"}`.

#### `GET /api/settings/models`

Same as `GET /api/configs/models`.

### Tool and plugin defaults

#### `GET /api/settings/spawn`, `PUT /api/settings/spawn`

The [spawn limits](configuration.md#spawn-limits) of the whole KT:
`{"first": 16, "ratio": 0.5}`. The body holds the values to change; `null` brings
a default back. A change counts at once for running creatures. `PUT` needs the
admin token when one is set.

#### `GET /api/settings/node`, `PUT /api/settings/node`

[Where creatures run](configuration.md#node-process-nodejson): `{"process":
"same" | "separate", "can_separate", "from_environment"}`. `from_environment` is the
value of `KT_NODE_PROCESS`, which goes before the setting, or `null`. The body of `PUT`
is `{"process"}`; `null` brings the default back. The next server start reads it. `PUT`
needs the admin token when one is set.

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

---

## WebSocket endpoints

All WebSocket endpoints are bidirectional over a standard upgrade (no
custom headers or subprotocols). Clients receive a stream of JSON
frames and may send input frames. The server closes on error; there
is no auto-reconnect or heartbeat; the client is responsible.

### `WS /ws/terrariums/{terrarium_id}`

Unified event stream for an entire terrarium (root + creatures +
channels).

Inbound frames:

- `{"type": "input", "target": "root"|<creature>, "content": str|list[dict], "message"?: str}`:
  queues input for the target. Server acknowledges with
  `{"type": "idle", "source": <target>, "ts": float}`.
- Other message types are ignored.

Outbound frames:

- `{"type": "activity", "activity_type": ..., "source", "ts", ...}`:
  activity types include `session_info`, `tool_call`, `tool_result`,
  `token_usage`, `job_update`, `job_completed`, and more (see
  [Event types](#event-types)).
- `{"type": "text", "content", "source", "ts"}`: streaming text chunk.
- `{"type": "processing_start", "source", "ts"}`.
- `{"type": "processing_end", "source", "ts"}`.
- `{"type": "channel_message", "source": "channel", "channel", "sender", "sender_id", "content", "message_id", "reply_to", "quote", "timestamp", "ts", "history"?: bool}`:
  `history` is `true` for the replay of messages that pre-date the
  connection.
- `{"type": "error", "content", "source"?, "ts"}`.
- `{"type": "idle", "source"?, "ts"}`.

Lifecycle:

- Connection accepted immediately; terrarium missing → `404` before
  upgrade.
- Channel history is replayed first.
- Events stream in real time.
- Client close is graceful; cleanup detaches outputs and removes
  callbacks.

### `WS /ws/creatures/{agent_id}`

Event stream for a standalone agent.

Inbound frames: `{"type": "input", "content": str|list[dict], "message"?: str}`.

Outbound frames: same `activity` / `text` / `processing_*` / `error` /
`idle` families as the terrarium stream. The first event is always
`{"type": "activity", "activity_type": "session_info", "source", "model", "agent_name", "ts"}`.

### `WS /ws/agents/{agent_id}/chat`

Simpler request-response chat channel.

Inbound: `{"message": str}`.

Outbound: `{"type": "text", "content"}`, `{"type": "done"}`,
`{"type": "error", "content"}`.

Stays open across multiple turns.

### `WS /ws/terrariums/{terrarium_id}/channels`

Read-only channel feed for a terrarium.

Outbound: `{"type": "channel_message", "channel", "sender", "content", "message_id", "timestamp"}`.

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

### `WS /ws/terminal/{agent_id}`

Interactive PTY inside the agent's working directory.

Inbound:

- `{"type": "input", "data": str}`: shell input (include `\n` to submit).
- `{"type": "resize", "rows": int, "cols": int}`.

Outbound:

- `{"type": "output", "data": str}` (UTF-8; invalid sequences replaced).
- `{"type": "error", "data": str}`.

Implementation:

- Unix: `pty.openpty()` + fork + exec, with nonblocking reads and writes
  registered on the event loop. Input is retained across partial writes.
- Windows with `winpty`: ConPTY.
- Fallback: plain pipes without PTY.
- Initial `{"type": "output", "data": ""}` sent on connect.
- Unix cleanup cancels terminal I/O before closing its descriptor, then
  asynchronously terminates and reaps the shell (SIGTERM, followed by SIGKILL
  after a one-second grace period if needed). Disconnects, malformed input,
  and handler cancellation all use the same cleanup path. Closing an idle
  terminal must not block unrelated Studio requests.

### `WS /ws/terminal/terrariums/{terrarium_id}/{target}`

Same as the per-agent terminal, but resolves the creature or `"root"`
inside a terrarium.

---

## Schemas

Pydantic models used in request and response bodies.

### `TerrariumCreate`

| Field | Type | Required | Default |
|---|---|---|---|
| `config_path` | str | yes | |
| `llm` | str \| None | no | |
| `pwd` | str \| None | no | |
| `watched` | bool | no | A person sees the session and can be asked. |

### `TerrariumStatus`

| Field | Type | Required |
|---|---|---|
| `terrarium_id` | str | yes |
| `name` | str | yes |
| `running` | bool | yes |
| `creatures` | dict | yes |
| `channels` | list | yes |

### `CreatureAdd`

| Field | Type | Required | Default |
|---|---|---|---|
| `name` | str | yes | |
| `config_path` | str | yes | |
| `listen_channels` | list[str] | no | `[]` |
| `send_channels` | list[str] | no | `[]` |
| `watched` | bool | no | A person sees the session and can be asked. |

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

### `AgentCreate`

| Field | Type | Required | Default |
|---|---|---|---|
| `config_path` | str | yes | |
| `llm` | str \| None | no | |
| `pwd` | str \| None | no | |
| `watched` | bool | no | A person sees the session and can be asked. |

### `AgentChat`

| Field | Type | Required |
|---|---|---|
| `message` | str \| None | no |
| `content` | list[ContentPartPayload] \| None | no |

At least one of `message` or `content` must be provided.

### `MessageEdit`

| Field | Type | Required |
|---|---|---|
| `content` | str | yes |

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

- HTTP chat endpoints are non-streaming. For streaming, use the
  matching WebSocket.
- Channel history is included on WS connect for both
  `/ws/terrariums/{id}` and `/ws/terrariums/{id}/channels`; historical
  frames carry `"history": true`.
- `/ws/files/{agent_id}` requires the agent to have a working
  directory.
- Terminal clients must send a `resize` frame whenever the local
  terminal is resized.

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
